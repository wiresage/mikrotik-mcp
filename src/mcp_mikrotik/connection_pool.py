"""Opt-in persistent SSH connection reuse.

By default this server follows the upstream model: every command opens its own
SSH connection and closes it when the command finishes. That is deliberate — it
keeps concurrent clients fully isolated, at the cost of one login per command,
which on a small router fills the memory log with ``account`` lines and adds a
handshake to every call.

When ``MIKROTIK_CONNECTION_REUSE`` is enabled, this module keeps one (or a few)
connections per device and hands them out through a bounded pool:

* lazy — nothing opens until the first command;
* single-flight — a four-call burst produces one login, not four;
* liveness-checked — a dead transport is discarded before it is used, and the
  caller may retry once *before* sending;
* failure-scoped — an exception during a command discards only that connection,
  so the next call starts clean.

The pool is keyed by device title and terminal width, because a wider console is
requested through the SSH login name (``user+120w``) and is therefore a
different login.
"""

import logging
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Tuple

from . import config
from .inventory import Inventory, get_inventory
from .mikrotik_ssh_client import MikroTikSSHClient

logger = logging.getLogger(__name__)

PoolKey = Tuple[str, int]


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
        return client

    def _expired(self, entry: _Idle) -> bool:
        if not self._idle_timeout:
            return False
        return (time.monotonic() - entry.last_used) > self._idle_timeout

    def acquire(self) -> MikroTikSSHClient:
        """Take a live connection, reusing an idle one when possible."""
        self._capacity.acquire()
        try:
            while True:
                with self._lock:
                    entry = self._idle.pop() if self._idle else None
                if entry is None:
                    break
                if _transport_alive(entry.client) and not self._expired(entry):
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
                with self._lock:
                    self._idle.append(_Idle(client, time.monotonic()))
            else:
                _close_quietly(client)
        finally:
            self._capacity.release()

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

    @staticmethod
    def is_alive(client: MikroTikSSHClient) -> bool:
        """Public liveness check, used for the pre-send retry."""
        return _transport_alive(client)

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

    def checkout(
        self, title: Optional[str] = None, terminal_width: Optional[int] = None
    ) -> Tuple[DevicePool, MikroTikSSHClient]:
        """Reserve a connection and return it with the pool that owns it."""
        pool = self._pool(title, terminal_width)
        return pool, pool.acquire()

    def checkin(
        self, pool: DevicePool, client: MikroTikSSHClient, *, healthy: bool
    ) -> None:
        pool.release(client, healthy=healthy)

    @contextmanager
    def session(
        self, title: Optional[str] = None, terminal_width: Optional[int] = None
    ) -> Iterator[MikroTikSSHClient]:
        """Yield a pooled connection; discard it if the block raises."""
        pool, client = self.checkout(title, terminal_width=terminal_width)
        try:
            yield client
        except BaseException:
            pool.release(client, healthy=False)
            raise
        else:
            pool.release(client, healthy=True)

    def close_all(self) -> None:
        with self._lock:
            pools = list(self._pools.values())
        for pool in pools:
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
