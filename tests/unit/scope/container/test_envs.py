import asyncio
from collections import deque

import pytest

from mcp_mikrotik.scope.container import envs as module


class Executor:
    def __init__(self, *answers):
        self.answers = deque(answers)
        self.calls = []

    async def __call__(self, command, _ctx, device=None, **kwargs):
        self.calls.append((command, device, kwargs))
        return self.answers.popleft() if self.answers else ""


def call(fn, ctx, **kwargs):
    return asyncio.run(fn(ctx, **kwargs))


def test_list_envs_never_requests_values(ctx, monkeypatch):
    executor = Executor('Flags: X\n 0 list="APP" key="API_TOKEN"\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_list_container_envs, ctx, list_name="APP")
    assert "API_TOKEN" in result
    assert "value" not in executor.calls[0][0]
    assert "env-current" not in result


def test_create_env_redacts_value_and_confirms_key(ctx, monkeypatch):
    value = 'say "hi" $TOKEN'
    executor = Executor("0", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container_env, ctx, list_name="APP", key="API_TOKEN", env_value=value)
    assert value not in result
    assert "added" in result
    assert executor.calls[1][2]["redact"] == [value, 'say \\"hi\\" \\$TOKEN']
    assert executor.calls[2][0] == '/container/envs print count-only where list="APP" and key="API_TOKEN"'


def test_create_env_refuses_duplicate_key(ctx, monkeypatch):
    executor = Executor("1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container_env, ctx, list_name="APP", key="TOKEN", env_value="secret")
    assert "already exists" in result
    assert len(executor.calls) == 1


def test_update_env_missing_entry_is_not_silent_success(ctx, monkeypatch):
    executor = Executor("0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_container_env, ctx, list_name="APP", key="TOKEN", env_value="secret")
    assert "not found" in result
    assert len(executor.calls) == 1


def test_env_write_refusal_is_reported(ctx, monkeypatch):
    executor = Executor("0", 'not enough permissions (9): value="secret"')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container_env, ctx, list_name="APP", key="TOKEN", env_value="secret")
    assert "not enough permissions" in result
    assert "secret" not in result


@pytest.mark.parametrize("list_name,key", [("bad name", "TOKEN"), ("APP", "bad-key")])
def test_env_names_are_validated_before_commands(ctx, monkeypatch, list_name, key):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_create_container_env, ctx, list_name=list_name, key=key, env_value="x").startswith("Error:")
    assert executor.calls == []
