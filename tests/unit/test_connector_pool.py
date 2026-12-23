"""Connector integration with the opt-in connection pool."""

import pytest
from pydantic import ValidationError

from mcp_mikrotik import config, connection_pool, connector
from mcp_mikrotik.config import MikrotikConfig
from tests.unit.test_connection_pool import FakeClient, FakeInventory


class TransferClient(FakeClient):
    """Fake client that also speaks the SFTP methods the tools use."""

    def __init__(self):
        super().__init__()
        self.downloaded = []
        self.uploaded = []

    def download_file(self, filename):
        self.downloaded.append(filename)
        return b"payload"

    def upload_file(self, filename, data):
        self.uploaded.append((filename, data))


class TransferInventory(FakeInventory):
    def connect(self, title=None, terminal_width=None):
        client = TransferClient()
        self.opened.append(client)
        self.widths.append(terminal_width)
        return client


@pytest.fixture()
def reuse(monkeypatch):
    monkeypatch.setattr(config.mikrotik_config, "connection_reuse", True)
    connection_pool.reset_connection_pool()
    yield
    connection_pool.reset_connection_pool()


@pytest.fixture()
def inventory(monkeypatch):
    inv = TransferInventory()
    monkeypatch.setattr(connector, "get_inventory", lambda: inv)
    monkeypatch.setattr(connection_pool, "get_inventory", lambda: inv)
    return inv


def test_pooled_execution_reuses_the_connection(reuse, inventory):
    assert connector._execute_sync("a") == "ran a"
    assert connector._execute_sync("b") == "ran b"

    assert len(inventory.opened) == 1
    assert inventory.opened[0].commands == ["a", "b"]


def test_pooled_execution_discards_on_failure(reuse, inventory):
    assert connector._execute_sync("warmup") == "ran warmup"
    client = inventory.opened[0]
    client.fail = RuntimeError("router said no")

    with pytest.raises(RuntimeError):
        connector._execute_sync("boom")

    assert client.disconnected is True

    # The next call starts on a fresh connection and the failed command is not replayed.
    client.fail = None
    assert connector._execute_sync("after") == "ran after"
    assert len(inventory.opened) == 2
    assert inventory.opened[1].commands == ["after"]


def test_pre_send_retry_replaces_a_dead_transport(monkeypatch):
    class StubPool:
        def __init__(self):
            self.checkouts = []
            self.checkins = []
            self.dead = FakeClient()
            self.dead.client.transport.active = False
            self.live = FakeClient()

        def checkout(self, title, terminal_width=None):
            self.checkouts.append((title, terminal_width))
            return ("pool", self.dead if len(self.checkouts) == 1 else self.live)

        def checkin(self, pool, client, *, healthy):
            self.checkins.append((client, healthy))

        def is_alive(self, client):
            return client.client.transport.active

    stub = StubPool()
    monkeypatch.setattr(config.mikrotik_config, "connection_reuse", True)
    monkeypatch.setattr(connector, "get_connection_pool", lambda: stub)
    monkeypatch.setattr(connector, "get_inventory", lambda: FakeInventory())

    assert connector._execute_sync("a") == "ran a"
    assert len(stub.checkouts) == 2
    assert stub.checkins[0] == (stub.dead, False)
    assert stub.live.commands == ["a"]
    assert stub.dead.commands == []


def test_download_and_upload_use_the_pool(reuse, inventory):
    assert connector.download_file_sync("backup.backup") == b"payload"
    connector.upload_file_sync("remote.txt", b"data")

    assert len(inventory.opened) == 1
    client = inventory.opened[0]
    assert client.downloaded == ["backup.backup"]
    assert client.uploaded == [("remote.txt", b"data")]


def test_reuse_is_off_by_default():
    settings = MikrotikConfig()
    assert settings.connection_reuse is False
    assert settings.pool_size == 1
    assert settings.idle_timeout == 300.0
    assert settings.keepalive == 30


@pytest.mark.parametrize(
    "field,value",
    [
        ("pool_size", 0),
        ("pool_size", 9),
        ("idle_timeout", -1),
        ("keepalive", -1),
        ("keepalive", 4000),
    ],
)
def test_pool_settings_are_validated(field, value):
    with pytest.raises(ValidationError):
        MikrotikConfig(**{field: value})
