"""Unit tests for the IPv4 firewall filter scope (issue #137)."""

import asyncio

from tests.conftest import FakeExecutor


def _run(coro):
    return asyncio.run(coro)


def test_create_jump_carries_target(ctx, monkeypatch):
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    _run(m.mikrotik_create_filter_rule(ctx, chain="forward", action="jump", jump_target="probe-chain"))
    assert any('action=jump jump-target="probe-chain"' in c for c in fake.commands)


def test_create_jump_requires_target(ctx, monkeypatch):
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    res = _run(m.mikrotik_create_filter_rule(ctx, chain="forward", action="jump"))
    assert "jump_target is required" in res
    assert not fake.commands


def test_create_jump_target_is_quoted_like_any_free_text(ctx, monkeypatch):
    """RouterOS drops what follows a `$` and every non-ASCII byte, and a backslash is a syntax error."""
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    _run(m.mikrotik_create_filter_rule(ctx, chain="forward", action="jump", jump_target='a"b$c\\d \u00e9'))
    assert any('jump-target="a\\"b\\$c\\\\d \\C3\\A9"' in c for c in fake.commands), fake.commands


def test_create_jump_target_needs_a_jump_action(ctx, monkeypatch):
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    res = _run(m.mikrotik_create_filter_rule(ctx, chain="forward", action="accept", jump_target="probe-chain"))
    assert "only applies to action='jump'" in res
    assert not fake.commands


def test_update_cannot_clear_a_jump_target(ctx, monkeypatch):
    """`set ... !jump-target` is a syntax error on RouterOS 7.24 and 7.25."""
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    res = _run(m.mikrotik_update_filter_rule(ctx, rule_id="*1", jump_target=""))
    assert "cannot be left without a target" in res
    assert not any(" set " in c for c in fake.commands)


def test_update_jump_target(ctx, monkeypatch):
    from mcp_mikrotik.scope.firewall import filter as m

    fake = FakeExecutor()
    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    _run(m.mikrotik_update_filter_rule(ctx, rule_id="*1", action="jump", jump_target="my-target"))
    assert any('/ip firewall filter set *1' in c and 'jump-target="my-target"' in c for c in fake.commands)
