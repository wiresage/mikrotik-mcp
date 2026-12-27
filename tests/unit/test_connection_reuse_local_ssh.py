"""Connection reuse against a real local SSH server.

No router and no credentials are involved: a throwaway paramiko server implements
just enough SSH to accept a password login and answer an exec request. It counts
the logins, which is exactly what the router's ``account`` log counts. It needs
no Docker, so it runs with the unit suite and guards the behaviour in CI.
"""

import queue
import socket
import threading

import paramiko
import pytest

from mcp_mikrotik import config, connection_pool, connector
from mcp_mikrotik.config import DeviceConfig
from mcp_mikrotik.inventory import Inventory


class _Handler(paramiko.ServerInterface):
    def __init__(self):
        self.commands = []
        self.pending = queue.Queue()

    def check_auth_password(self, username, password):
        return paramiko.AUTH_SUCCESSFUL

    def get_allowed_auths(self, username):
        return "password"

    def check_channel_request(self, kind, chanid):
        if kind == "session":
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_channel_exec_request(self, channel, command):
        # Record the request and hand the channel to the server thread, which
        # answers it. Closing the channel here would race the client's
        # exec_command() handshake and surface as "Channel closed".
        self.commands.append(command.decode())
        self.pending.put(channel)
        return True


class FakeRouter:
    """Minimal SSH server that logs in every connection."""

    def __init__(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(16)
        self.port = self._sock.getsockname()[1]
        self._host_key = paramiko.RSAKey.generate(2048)
        self.connections = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while not self._stop.is_set():
            try:
                self._sock.settimeout(0.2)
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        transport = paramiko.Transport(conn)
        handler = _Handler()
        self.connections.append(handler)
        try:
            transport.add_server_key(self._host_key)
            transport.start_server(server=handler)
            # Answer every exec request on this transport until the client goes
            # away. The transport stays up between commands, as on a router.
            while transport.is_active():
                try:
                    channel = handler.pending.get(timeout=0.5)
                except queue.Empty:
                    continue
                try:
                    channel.sendall(b"mikrotik-output\r\n")
                    channel.send_exit_status(0)
                    channel.close()
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            transport.close()

    def close(self):
        self._stop.set()
        self._sock.close()


@pytest.fixture()
def router():
    server = FakeRouter()
    yield server
    server.close()


@pytest.fixture()
def inventory(router, monkeypatch):
    inv = Inventory(
        [
            DeviceConfig(
                title="lab",
                host="127.0.0.1",
                port=router.port,
                username="mcp",
                password="not-a-real-secret",
            )
        ]
    )
    monkeypatch.setattr(connector, "get_inventory", lambda: inv)
    monkeypatch.setattr(connection_pool, "get_inventory", lambda: inv)
    yield inv
    connection_pool.reset_connection_pool()


def test_per_call_connections_without_reuse(monkeypatch, inventory, router):
    monkeypatch.setattr(config.mikrotik_config, "connection_reuse", False)

    assert connector._execute_sync("a") == "mikrotik-output\r\n"
    assert connector._execute_sync("b") == "mikrotik-output\r\n"

    assert len(router.connections) == 2


def test_one_login_with_reuse(monkeypatch, inventory, router):
    monkeypatch.setattr(config.mikrotik_config, "connection_reuse", True)
    connection_pool.reset_connection_pool()

    assert connector._execute_sync("a") == "mikrotik-output\r\n"
    assert connector._execute_sync("b") == "mikrotik-output\r\n"

    assert len(router.connections) == 1
    assert router.connections[0].commands == ["a", "b"]


def test_concurrent_burst_keeps_one_login(monkeypatch, inventory, router):
    monkeypatch.setattr(config.mikrotik_config, "connection_reuse", True)
    connection_pool.reset_connection_pool()

    barrier = threading.Barrier(4)
    results = []
    errors = []

    def call(index):
        try:
            barrier.wait(timeout=5)
            results.append(connector._execute_sync(f"cmd{index}"))
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=call, args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert not errors
    assert results == ["mikrotik-output\r\n"] * 4
    assert len(router.connections) == 1


def test_reused_connection_runs_each_command_on_one_channel(monkeypatch, inventory, router):
    """The channel opened to check the connection is the one the command runs on."""
    monkeypatch.setattr(config.mikrotik_config, "connection_reuse", True)
    connection_pool.reset_connection_pool()
    opened = []
    original = paramiko.Transport.open_session
    monkeypatch.setattr(
        paramiko.Transport, "open_session",
        lambda self, *args, **kwargs: opened.append(1) or original(self, *args, **kwargs),
    )

    for command in ("a", "b", "c"):
        assert connector._execute_sync(command) == "mikrotik-output\r\n"

    assert len(opened) == 3
    assert router.connections[0].commands == ["a", "b", "c"]
