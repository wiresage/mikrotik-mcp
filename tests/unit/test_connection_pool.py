"""Connection-reuse pool tests.

The pool is deliberately opt-in, so these tests exercise it directly with a fake
inventory; the upstream per-call path is covered by test_connector.py.
"""

import threading
import time
from contextlib import contextmanager

import pytest

from mcp_mikrotik.config import DeviceConfig
from mcp_mikrotik.connection_pool import ConnectionPoolManager, DevicePool


class FakeTransport:
    def __init__(self):
        self.active = True
        self.silent = False       # a link that went quiet: still "active", never answers
        self.keepalive = None

    def is_active(self):
        return self.active

    def set_keepalive(self, seconds):
        self.keepalive = seconds

    def open_session(self, timeout=None):
        if self.silent:
            raise TimeoutError("Timeout opening channel.")
        return type("Channel", (), {"close": lambda self: None})()


class FakeParamikoClient:
    def __init__(self):
        self.transport = FakeTransport()

    def get_transport(self):
        return self.transport

    def close(self):
        self.transport.active = False


class FakeClient:
    def __init__(self):
        self.client = FakeParamikoClient()
        self.commands = []
        self.disconnected = False
        self.fail = None
        self.channel = None

    def open_channel(self, timeout):
        self.channel = self.client.transport.open_session(timeout)

    def close_channel(self):
        self.channel = None

    def execute_command(self, command):
        self.commands.append(command)
        if self.fail:
            raise self.fail
        return f"ran {command}"

    def disconnect(self):
        self.disconnected = True
        self.client.transport.active = False


class FakeInventory:
    def __init__(self, titles=("hapAX3",)):
        self._devices = {
            t.casefold(): DeviceConfig(title=t, host=f"10.0.0.{i + 1}")
            for i, t in enumerate(titles)
        }
        self.opened = []          # FakeClient per connect() call
        self.widths = []          # terminal_width per connect() call

    def resolve(self, title=None):
        if title is None:
            return next(iter(self._devices.values()))
        return self._devices[str(title).casefold()]

    def connect(self, title=None, terminal_width=None):
        client = FakeClient()
        self.opened.append(client)
        self.widths.append(terminal_width)
        return client


@pytest.fixture()
def inventory():
    return FakeInventory()


@pytest.fixture()
def manager():
    return ConnectionPoolManager(size=1, idle_timeout=300.0, keepalive=30)


def test_reuses_one_connection_across_calls(inventory, manager, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )

    # Take/release through the context manager so the pool sees the lifecycle.
    with manager.session("hapAX3") as first:
        first.execute_command("a")
    with manager.session("hapAX3") as client:
        assert client is first
        client.execute_command("b")

    assert len(inventory.opened) == 1
    assert inventory.opened[0].commands == ["a", "b"]


def test_dead_transport_is_replaced(inventory, manager, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )

    with manager.session("hapAX3") as client:
        client.execute_command("a")
    # The router dropped the session while it sat idle in the pool.
    client.client.transport.active = False

    with manager.session("hapAX3") as client:
        client.execute_command("b")

    assert len(inventory.opened) == 2
    assert inventory.opened[1].commands == ["b"]


def test_idle_timeout_expires_a_connection(inventory, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )
    manager = ConnectionPoolManager(size=1, idle_timeout=0.01, keepalive=30)

    with manager.session("hapAX3") as client:
        client.execute_command("a")
    time.sleep(0.02)
    with manager.session("hapAX3") as client:
        client.execute_command("b")

    assert len(inventory.opened) == 2
    assert inventory.opened[0].disconnected is True


def test_failure_discards_the_connection(inventory, manager, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )

    with pytest.raises(RuntimeError):
        with manager.session("hapAX3") as client:
            assert client is inventory.opened[0]
            raise RuntimeError("command blew up")

    assert inventory.opened[0].disconnected is True
    with manager.session("hapAX3") as client:
        client.execute_command("next")

    assert len(inventory.opened) == 2


def test_burst_opens_one_connection(inventory, manager, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )
    barrier = threading.Barrier(8)
    errors = []

    def call(index):
        try:
            barrier.wait(timeout=5)
            with manager.session("hapAX3") as client:
                client.execute_command(f"cmd{index}")
        except Exception as exc:  # pragma: no cover - assertion below reports
            errors.append(exc)

    threads = [threading.Thread(target=call, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert not errors
    assert len(inventory.opened) == 1
    assert len(inventory.opened[0].commands) == 8


def test_pool_size_allows_parallel_connections(inventory, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )
    manager = ConnectionPoolManager(size=2, idle_timeout=300, keepalive=30)
    held = threading.Event()
    released = threading.Event()

    def hold():
        with manager.session("hapAX3"):
            held.set()
            released.wait(timeout=5)

    worker = threading.Thread(target=hold, daemon=True)
    worker.start()
    assert held.wait(timeout=5)

    # With one connection busy, a second caller gets its own connection.
    with manager.session("hapAX3") as second:
        assert second is inventory.opened[1]

    released.set()
    worker.join(timeout=5)
    assert len(inventory.opened) == 2


def test_terminal_width_is_a_separate_login(inventory, manager, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )

    with manager.session("hapAX3") as narrow:
        narrow.execute_command("a")
    with manager.session("hapAX3", terminal_width=120) as wide:
        wide.execute_command("b")

    assert inventory.widths == [None, 120]
    assert len(inventory.opened) == 2


def test_keepalive_is_applied(inventory, manager, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )

    with manager.session("hapAX3"):
        pass

    assert inventory.opened[0].client.transport.keepalive == 30


def test_close_all_only_closes_idle_connections(inventory, manager, monkeypatch):
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )

    with manager.session("hapAX3"):
        pass
    manager.close_all()

    assert inventory.opened[0].disconnected is True


def test_device_pool_is_per_device(inventory, monkeypatch):
    inventory = FakeInventory(("hapAX3", "hEX"))
    monkeypatch.setattr(
        "mcp_mikrotik.connection_pool.get_inventory", lambda: inventory
    )
    manager = ConnectionPoolManager(size=1, idle_timeout=300, keepalive=30)

    with manager.session("hapAX3") as first:
        first.execute_command("a")
    with manager.session("hEX") as second:
        second.execute_command("b")

    assert len(inventory.opened) == 2
    assert first is not second


def test_silent_connection_is_replaced_before_anything_is_sent(inventory, manager, monkeypatch):
    monkeypatch.setattr("mcp_mikrotik.connection_pool.get_inventory", lambda: inventory)

    with manager.session("hapAX3") as client:
        client.execute_command("a")
    client.client.transport.silent = True

    with manager.session("hapAX3") as client:
        client.execute_command("b")

    assert [c.commands for c in inventory.opened] == [["a"], ["b"]]
    assert inventory.opened[0].disconnected is True


def test_old_connection_is_replaced_even_if_never_idle(inventory, manager, monkeypatch):
    """A disabled or downgraded router user must not keep its access for as long as calls keep coming."""
    monkeypatch.setattr("mcp_mikrotik.connection_pool.get_inventory", lambda: inventory)
    monkeypatch.setattr("mcp_mikrotik.connection_pool.MAX_CONNECTION_AGE", 0.05)

    with manager.session("hapAX3"):
        pass
    time.sleep(0.1)
    with manager.session("hapAX3"):
        pass

    assert len(inventory.opened) == 2


def test_idle_connection_is_closed_without_another_call(inventory, monkeypatch):
    monkeypatch.setattr("mcp_mikrotik.connection_pool.get_inventory", lambda: inventory)
    monkeypatch.setattr("mcp_mikrotik.connection_pool.REAP_INTERVAL", 0.01)
    manager = ConnectionPoolManager(size=1, idle_timeout=0.05, keepalive=0)

    with manager.session("hapAX3"):
        pass
    deadline = time.monotonic() + 5
    while not inventory.opened[0].disconnected and time.monotonic() < deadline:
        time.sleep(0.01)
    manager.close_all()

    assert inventory.opened[0].disconnected is True
