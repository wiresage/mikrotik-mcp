"""Unit tests for reject_with on the IPv4 firewall filter tools (issue #138)."""

import asyncio

from tests.conftest import FakeExecutor

V4_VALUES = {
    "icmp-network-unreachable", "icmp-host-unreachable", "icmp-port-unreachable", "icmp-protocol-unreachable",
    "icmp-net-prohibited", "icmp-host-prohibited", "icmp-admin-prohibited", "tcp-reset",
}


def _run(coro):
    return asyncio.run(coro)


class _Router(FakeExecutor):
    """FakeExecutor that also answers `print detail` with a rule the way RouterOS does."""

    async def __call__(self, command, _ctx, device=None, **_):
        answer = await super().__call__(command, _ctx, device)
        return "chain=forward action=reject reject-with=tcp-reset" if "print detail" in command else answer


def _offered(tool_name):
    """The values a client is told reject_with takes (the tool's JSON schema)."""
    from mcp_mikrotik.app import mcp

    tool = next(t for t in _run(mcp.list_tools()) if t.name == tool_name)
    schema = tool.input_schema["properties"]["reject_with"]
    return {value for part in schema.get("anyOf", [schema]) for value in part.get("enum", [])}


def test_reject_with_offers_what_routeros_accepts():
    """Checked on RouterOS 7.24.8 and 7.25.3: these eight are accepted, everything else is refused."""
    assert _offered("create_filter_rule") == V4_VALUES
    assert _offered("update_filter_rule") == V4_VALUES


def test_create_reject_carries_reject_with(ctx, monkeypatch):
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    _run(m.mikrotik_create_filter_rule(ctx, chain="forward", action="reject", reject_with="icmp-admin-prohibited"))
    assert any("action=reject reject-with=icmp-admin-prohibited" in c for c in fake.commands)


def test_create_reject_with_needs_a_reject_action(ctx, monkeypatch):
    """RouterOS takes reject-with on any action and hides it, so the argument would be dropped silently."""
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    res = _run(m.mikrotik_create_filter_rule(ctx, chain="forward", action="accept", reject_with="tcp-reset"))
    assert "only applies to action='reject'" in res
    assert not fake.commands


def test_update_reject_with_is_sent_and_checked(ctx, monkeypatch):
    from mcp_mikrotik.scope.firewall import filter as m

    fake = _Router()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    out = _run(m.mikrotik_update_filter_rule(ctx, rule_id="*1", action="reject", reject_with="tcp-reset"))
    assert out.startswith("Firewall filter rule updated successfully")
    assert any("/ip firewall filter set *1" in c and "reject-with=tcp-reset" in c for c in fake.commands)
    assert any("count-only" in c and 'reject-with="tcp-reset"' in c for c in fake.commands)


def test_update_reject_with_on_a_rule_that_does_not_reject_is_not_a_success(ctx, monkeypatch):
    """RouterOS accepts the set and hides the value, so the rule does not hold it afterwards."""
    from mcp_mikrotik.scope.firewall import filter as m

    async def router(command, _ctx, device=None, **_):
        if "count-only" in command and "reject-with" in command:
            return "0"
        return "1" if "count-only" in command else ""

    monkeypatch.setattr(m, "execute_mikrotik_command", router, raising=True)
    out = _run(m.mikrotik_update_filter_rule(ctx, rule_id="*1", reject_with="tcp-reset"))
    assert out.startswith("Failed to update firewall filter rule: reject_with only applies")
