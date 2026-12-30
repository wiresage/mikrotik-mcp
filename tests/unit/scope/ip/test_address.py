"""Unit tests for the IPv4 address scope (issue #154)."""

import asyncio

from tests.conftest import FakeExecutor


def _run(coro):
    return asyncio.run(coro)


def test_remove_by_positional_number(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if "pick" in cmd:
            return "*3B"
        if "count-only where .id=*3B" in cmd:
            return "1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_remove_ip_address(ctx, address_id="1"))
    assert "/ip address remove *3B" in seen
    assert "removed successfully" in out.lower()


def test_remove_by_internal_id(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if "count-only where .id=*1" in cmd:
            return "1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_remove_ip_address(ctx, address_id="*1"))
    assert "/ip address remove *1" in seen
    assert "removed successfully" in out.lower()


def test_remove_by_address_value(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if 'count-only where address="192.168.88.1/24"' in cmd:
            return "1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_remove_ip_address(ctx, address_id="192.168.88.1/24"))
    assert '/ip address remove [find address="192.168.88.1/24"]' in seen
    assert "removed successfully" in out.lower()


def test_update_by_internal_id(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if "count-only where .id=*1" in cmd:
            return "1"
        if "print detail where .id=*1" in cmd:
            return " 0    address=192.168.88.1/24 interface=ether1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(
        m.mikrotik_update_ip_address(
            ctx,
            address_id="*1",
            address="192.168.88.2/24",
            interface="ether1",
            network="192.168.88.0",
            broadcast="192.168.88.255",
            comment="LAN gateway",
            disabled=False,
        )
    )
    assert (
        '/ip address set *1 address=192.168.88.2/24 interface="ether1" network=192.168.88.0 '
        'broadcast=192.168.88.255 comment="LAN gateway" disabled=no'
    ) in seen
    assert "updated successfully" in out.lower()


def test_update_by_address_value(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if 'count-only where address="192.168.88.1/24"' in cmd:
            return "1"
        if 'print detail where address="192.168.88.1/24"' in cmd:
            return " 0    address=192.168.88.1/24 interface=ether2"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="192.168.88.1/24", interface="ether2"))
    assert '/ip address set [find address="192.168.88.1/24"] interface="ether2"' in seen
    assert "updated successfully" in out.lower()


def test_update_by_positional_index(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if "pick" in cmd:
            return "*3B"
        if "count-only where .id=*3B" in cmd:
            return "1"
        if "print detail where .id=*3B" in cmd:
            return " 1    address=10.0.0.1/24 interface=ether1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="1", comment="updated"))
    assert '/ip address set *3B comment="updated"' in seen
    assert "updated successfully" in out.lower()


def test_update_no_updates_specified(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="*1"))
    assert out == "No updates specified."
    assert seen == []


def test_update_not_found_by_id(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    async def fake(cmd, _ctx, device=None):
        if "count-only" in cmd:
            return "0"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="*99", comment="x"))
    assert "not found" in out.lower()


def test_update_not_found_by_address(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    async def fake(cmd, _ctx, device=None):
        if "count-only" in cmd:
            return "0"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="10.99.99.1/24", comment="x"))
    assert "not found" in out.lower()


def test_update_no_such_item(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    async def fake(cmd, _ctx, device=None):
        if "count-only" in cmd:
            return "1"
        if cmd.startswith("/ip address set"):
            return "no such item (4)"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="*1", comment="x"))
    assert "not found" in out.lower()


def test_update_refused(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    async def fake(cmd, _ctx, device=None):
        if "count-only" in cmd:
            return "1"
        if cmd.startswith("/ip address set"):
            return "input does not match any value of interface"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="*1", interface="bad0"))
    assert "failed to update ip address" in out.lower()
    assert "input does not match any value of interface" in out


def test_update_comment_quoting(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if "count-only" in cmd:
            return "1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    _run(m.mikrotik_update_ip_address(ctx, address_id="*1", comment='say "hi" $5\\x'))
    assert r'/ip address set *1 comment="say \"hi\" \$5\\x"' in seen


def test_enable_ip_address(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if "count-only" in cmd:
            return "1"
        if "print detail" in cmd:
            return " 0    address=192.168.88.1/24 interface=ether1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_enable_ip_address(ctx, address_id="*1"))
    assert "/ip address set *1 disabled=no" in seen
    assert "updated successfully" in out.lower()


def test_disable_ip_address(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        if "count-only" in cmd:
            return "1"
        if "print detail" in cmd:
            return " 0 X  address=192.168.88.1/24 interface=ether1"
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_disable_ip_address(ctx, address_id="*1"))
    assert "/ip address set *1 disabled=yes" in seen
    assert "updated successfully" in out.lower()


def test_update_rejects_invalid_address_injection(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="*1", address="10.0.0.1/24 comment=pwned"))
    assert "invalid ipv4 address" in out.lower()
    assert seen == []


def test_update_rejects_invalid_network_injection(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="*1", network="10.0.0.0 comment=pwned"))
    assert "invalid network address" in out.lower()
    assert seen == []


def test_update_rejects_invalid_broadcast_injection(ctx, monkeypatch):
    from mcp_mikrotik.scope.ip import address as m

    seen = []

    async def fake(cmd, _ctx, device=None):
        seen.append(cmd)
        return ""

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)
    out = _run(m.mikrotik_update_ip_address(ctx, address_id="*1", broadcast="10.0.0.255 comment=pwned"))
    assert "invalid broadcast address" in out.lower()
    assert seen == []
