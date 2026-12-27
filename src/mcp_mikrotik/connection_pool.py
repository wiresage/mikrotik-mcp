"""Opt-in SSH connection reuse.

By default every command opens its own SSH connection and closes it when the command finishes. With
``MIKROTIK_CONNECTION_REUSE`` enabled, this module keeps up to ``pool_size`` connections per device instead:

* a connection is opened only when a command needs one;
* a reused connection is asked for a channel first, so a link that has gone silent is replaced before anything is sent;
* idle connections are closed after ``idle_timeout``, and every connection after ``MAX_CONNECTION_AGE``, so access
  revoked on the router does not last;
* a command that fails discards only its own connection, and is never replayed.

The pool is keyed by device title and terminal width, because a wider console is requested through the SSH login name
(``user+120w``) and is therefore a different login. See ``docs/getting-started/connection-reuse.md``.
"""

import logging
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Tuple

from . import config
from .inventory import Inventory, get_inventory
from .mikrotik_ssh_client import MikroTikSSHClient

logger = logging.getLogger(__name__)

PoolKey = Tuple[str, int]

# A connection is replaced after this long even if it is never idle, so that a disabled user or a lowered group on the
# router takes effect without restarting the server.
MAX_CONNECTION_AGE = 300.0
# How long a reused connection may take to open a channel before it is given up on.
PROBE_TIMEOUT = 5.0
# How often idle connections are checked for expiry.
REAP_INTERVAL = 1.0

# Set while a worker thread serves an async caller; the event is set when that caller gives up.
CALL_ABANDONED: ContextVar[Optional[threading.Event]] = ContextVar("mikrotik_call_abandoned", default=None)


@dataclass
class _Idle:
    """A connection waiting in the pool."""

    client: MikroTikSSHClient
    last_used: float


def _transport_alive(client: MikroTikSSHClient) -> bool:
    """Return whether the client's SSH transport is still open."""
    try:
        transport = client.client.get_transport() if client.client else None
    except Exception:  # pragma: no cover - defensive, paramiko is quiet here
        transport = None
    return bool(transport and transport.is_active())


def _responds(client: MikroTikSSHClient) -> bool:
    """Return whether the device still answers on this connection, by opening the channel for the next command.

    ``is_active()`` stays true on a link that has gone silent (power cycle, expired NAT entry), and SSH keepalives do
    not wait for a reply. Opening a channel does. Nothing has been sent yet, so replacing the connection is safe.
    """
    try:
        client.open_channel(PROBE_TIMEOUT)
    except Exception:
        return False
    return True


def _close_quietly(client: MikroTikSSHClient) -> None:
    try:
        client.disconnect()
    except Exception:
        logger.debug("Error closing pooled SSH connection", exc_info=True)


class DevicePool:
    """One bounded pool for a single device (and terminal width)."""

    def __init__(
        self,
        inventory: Inventory,
        title: str,
        terminal_width: Optional[int],
        size: int,
        idle_timeout: float,
        keepalive: int,
    ) -> None:
        self._inventory = inventory
        self._title = title
        self._terminal_width = terminal_width
        self._idle_timeout = idle_timeout
        self._keepalive = keepalive
        self._capacity = threading.BoundedSemaphore(size)
        self._idle: List[_Idle] = []
        self._lock = threading.Lock()

    def _connect(self) -> MikroTikSSHClient:
        client = self._inventory.connect(
            self._title, terminal_width=self._terminal_width
        )
        if self._keepalive:
            try:
                transport = client.client.get_transport() if client.client else None
                if transport is not None:
                    transport.set_keepalive(self._keepalive)
            except Exception:  # pragma: no cover - keepalive is best effort
                logger.debug("Could not enable SSH keepalive", exc_info=True)
        client.opened_at = time.monotonic()
        return client

    def _expired(self, entry: _Idle) -> bool:
        now = time.monotonic()
        if now - entry.client.opened_at > MAX_CONNECTION_AGE:
            return True
        return bool(self._idle_timeout) and now - entry.last_used > self._idle_timeout

    def acquire(self) -> MikroTikSSHClient:
        """Take a live connection, reusing an idle one when possible."""
        self._capacity.acquire()
        try:
            while True:
                with self._lock:
                    entry = self._idle.pop() if self._idle else None
                if entry is None:
                    break
                if not self._expired(entry) and _transport_alive(entry.client) and _responds(entry.client):
                    logger.debug("Reusing SSH connection to '%s'", self._title)
                    return entry.client
                _close_quietly(entry.client)
                logger.debug("Discarded a stale SSH connection to '%s'", self._title)

            logger.debug("Opening SSH connection to '%s'", self._title)
            return self._connect()
        except BaseException:
            self._capacity.release()
            raise

    def release(self, client: MikroTikSSHClient, *, healthy: bool) -> None:
        """Return a connection to the pool, or discard it."""
        try:
            if healthy and _transport_alive(client):
                client.close_channel()      # left over if the caller did not run a command
                with self._lock:
                    self._idle.append(_Idle(client, time.monotonic()))
            else:
                _close_quietly(client)
        finally:
            self._capacity.release()

    def close_expired(self) -> None:
        """Close the idle connections that have timed out or are too old."""
        with self._lock:
            expired = [entry for entry in self._idle if self._expired(entry)]
            self._idle = [entry for entry in self._idle if entry not in expired]
        for entry in expired:
            _close_quietly(entry.client)

    def close_all(self) -> None:
        """Close every idle connection; busy ones are left to their caller."""
        with self._lock:
            idle, self._idle = self._idle, []
        for entry in idle:
            _close_quietly(entry.client)


class ConnectionPoolManager:
    """Hands out pooled connections per device."""

    def __init__(self, size: int, idle_timeout: float, keepalive: int) -> None:
        self._size = size
        self._idle_timeout = idle_timeout
        self._keepalive = keepalive
        self._pools: Dict[PoolKey, DevicePool] = {}
        self._lock = threading.Lock()
        self._closed = threading.Event()
        threading.Thread(target=self._reap, name="mikrotik-pool-reaper", daemon=True).start()

    def _all_pools(self) -> List[DevicePool]:
        with self._lock:
            return list(self._pools.values())

    def _reap(self) -> None:
        # Without this, expiry is noticed only by the next call, and an unused connection stays logged in.
        while not self._closed.wait(REAP_INTERVAL):
            for pool in self._all_pools():
                pool.close_expired()

    def _pool(
        self, title: Optional[str], terminal_width: Optional[int]
    ) -> DevicePool:
        inventory = get_inventory()
        device = inventory.resolve(title)
        key: PoolKey = (device.title.casefold(), int(terminal_width or 0))
        with self._lock:
            pool = self._pools.get(key)
            if pool is None:
                pool = DevicePool(
                    inventory,
                    device.title,
                    terminal_width,
                    self._size,
                    self._idle_timeout,
                    self._keepalive,
                )
                self._pools[key] = pool
            return pool

    @contextmanager
    def session(
        self, title: Optional[str] = None, terminal_width: Optional[int] = None
    ) -> Iterator[MikroTikSSHClient]:
        """Yield a pooled connection; discard it if the block raises."""
        pool = self._pool(title, terminal_width)
        client = pool.acquire()
        abandoned = CALL_ABANDONED.get()
        if abandoned is not None and abandoned.is_set():
            pool.release(client, healthy=True)
            raise RuntimeError("The caller cancelled while waiting for a connection; nothing was sent.")
        try:
            yield client
        except BaseException:
            pool.release(client, healthy=False)
            raise
        else:
            pool.release(client, healthy=True)

    def close_all(self) -> None:
        self._closed.set()
        for pool in self._all_pools():
            pool.close_all()


# ---------------------------------------------------------------------------
# Module-level pool
# ---------------------------------------------------------------------------

_pool: Optional[ConnectionPoolManager] = None
_pool_lock = threading.Lock()


def get_connection_pool() -> ConnectionPoolManager:
    """Return the process-wide pool, built from the current configuration."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                cfg = config.mikrotik_config
                _pool = ConnectionPoolManager(
                    size=cfg.pool_size,
                    idle_timeout=cfg.idle_timeout,
                    keepalive=cfg.keepalive,
                )
    return _pool


def reset_connection_pool() -> None:
    """Close and drop the pool (tests, and after a configuration reload)."""
    global _pool
    with _pool_lock:
        current, _pool = _pool, None
    if current is not None:
        current.close_all()
