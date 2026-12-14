"""Unit tests for listing WireGuard peers."""

import asyncio

from tests.conftest import FakeExecutor


def _run(coro):
    return asyncio.run(coro)


def test_list_peers_asks_for_detail_and_quotes_the_filter(ctx, monkeypatch):
    """The table form dropped allowed-address on RouterOS 7.24 and 7.25."""
    from mcp_mikrotik.scope.interfaces import wireguard

    fake = FakeExecutor()
    monkeypatch.setattr(wireguard, "execute_mikrotik_command", fake, raising=True)

    _run(wireguard.mikrotik_list_wireguard_peers(ctx, interface_filter='wg"1', disabled_only=True))

    assert fake.commands == [
        '/interface wireguard peers print detail where interface="wg\\"1" disabled=yes'
    ]


def test_list_peers_legend_alone_means_none(ctx, monkeypatch):
    from mcp_mikrotik.scope.interfaces import wireguard

    async def fake(cmd, _ctx, device=None):
        return "Flags: X - DISABLED, D - DYNAMIC"

    monkeypatch.setattr(wireguard, "execute_mikrotik_command", fake, raising=True)
    assert _run(wireguard.mikrotik_list_wireguard_peers(ctx)) == "No WireGuard peers found."
