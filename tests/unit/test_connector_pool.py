"""Connector integration with the opt-in connection pool."""

import asyncio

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


def test_failed_login_does_not_use_up_or_add_pool_slots(reuse, inventory, monkeypatch):
    connect = inventory.connect

    def refused(title=None, terminal_width=None):
        raise ConnectionError("refused")

    monkeypatch.setattr(inventory, "connect", refused)
    for _ in range(3):
        with pytest.raises(ConnectionError, match="refused"):
            connector._execute_sync("a")
    monkeypatch.setattr(inventory, "connect", connect)

    assert connector._execute_sync("b") == "ran b"


@pytest.mark.parametrize("call", ["command", "upload"])
def test_call_cancelled_while_waiting_is_never_sent(reuse, inventory, call):
    async def scenario():
        pool = connection_pool.get_connection_pool()
        with pool.session():                    # the only connection is busy
            if call == "command":
                waiting = connector.run_blocking(connector._execute_sync, "write")
            else:
                waiting = connector.run_blocking(connector.upload_file_sync, "remote.txt", b"data")
            task = asyncio.create_task(waiting)
            await asyncio.sleep(0.1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        await asyncio.sleep(0.2)               # its thread now gets the connection

    asyncio.run(scenario())

    assert len(inventory.opened) == 1
    assert inventory.opened[0].commands == []
    assert inventory.opened[0].uploaded == []
    assert connector._execute_sync("next") == "ran next"
    assert len(inventory.opened) == 1           # the untouched connection went back into the pool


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
