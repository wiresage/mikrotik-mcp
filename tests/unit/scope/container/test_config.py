import asyncio
from collections import deque

import pytest

from mcp_mikrotik.scope.container import config as module


class Executor:
    def __init__(self, *answers):
        self.answers = deque(answers)
        self.calls = []

    async def __call__(self, command, _ctx, device=None, **kwargs):
        self.calls.append((command, device, kwargs))
        return self.answers.popleft() if self.answers else ""


def call(fn, ctx, **kwargs):
    return asyncio.run(fn(ctx, **kwargs))


def test_get_config_omits_registry_password(ctx, monkeypatch):
    executor = Executor(' 0 registry-url="https://registry.example" username="robot"\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_get_container_config, ctx)
    assert "registry password omitted" in result
    assert "secret" not in result
    assert executor.calls[0][0] == "/container/config print detail proplist=registry-url,tmpdir,layer-dir,memory-high,memory-max,swap-max,username"


def test_update_config_settings_and_reads_them_back(ctx, monkeypatch):
    executor = Executor("", ' 0 registry-url="https://registry.example" memory-high=200000000\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_update_container_config,
        ctx,
        registry_url="https://registry.example",
        tmpdir="disk1/tmp",
        layer_dir="disk1/layers",
        memory_high=200000000,
        memory_max=300000000,
        swap_max=400000000,
        username="robot",
        device="router-a",
    )
    assert "settings updated" in result
    assert executor.calls[0][0] == (
        '/container/config set registry-url="https://registry.example" tmpdir=disk1/tmp '
        'layer-dir=disk1/layers memory-high=200000000 memory-max=300000000 '
        'swap-max=400000000 username="robot"'
    )
    assert executor.calls[1][1] == "router-a"


def test_registry_password_is_redacted_and_never_returned(ctx, monkeypatch):
    executor = Executor("", ' 0 registry-url="https://registry.example"\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_container_config, ctx, password='cost $5 "secret"')
    assert "secret" not in result
    assert executor.calls[0][2]["redact"] == ['cost $5 "secret"', 'cost \\$5 \\"secret\\"']


@pytest.mark.parametrize("registry_url", ["http://insecure.example", "https://user:pass@example.test", "https://host.test/?token=secret"])
def test_rejects_unsafe_registry_urls(ctx, monkeypatch, registry_url):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_update_container_config, ctx, registry_url=registry_url).startswith("Error:")
    assert executor.calls == []


def test_config_refusal_is_reported(ctx, monkeypatch):
    executor = Executor("not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_container_config, ctx, tmpdir="disk1/tmp")
    assert "Failed to update" in result


def test_password_refusal_does_not_echo_credential(ctx, monkeypatch):
    executor = Executor('password="top-secret-value" was rejected')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_container_config, ctx, password="top-secret-value")
    assert "Failed to update" in result
    assert "top-secret-value" not in result
