import asyncio
from collections import deque

import pytest

from mcp_mikrotik.scope.container import mounts as module


class Executor:
    def __init__(self, *answers):
        self.answers = deque(answers)
        self.calls = []

    async def __call__(self, command, _ctx, device=None, **kwargs):
        self.calls.append((command, device))
        return self.answers.popleft() if self.answers else ""


def call(fn, ctx, **kwargs):
    return asyncio.run(fn(ctx, **kwargs))


def test_list_mounts(ctx, monkeypatch):
    executor = Executor('Flags: X\n 0 list="APP" src=disk1/app dst=/var/lib/app mode=rw\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_list_container_mounts, ctx)
    assert "disk1/app" in result
    assert executor.calls[0][0] == "/container/mounts print detail proplist=list,src,dst,mode"


def test_create_mount_and_mentions_routeros_source_initialization(ctx, monkeypatch):
    executor = Executor("0", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container_mount, ctx, list_name="APP", src="disk1/app", dst="/var/lib/app", mode="ro")
    assert "initialize it" in result
    assert executor.calls[1][0] == '/container/mounts add list="APP" src=disk1/app dst="/var/lib/app" mode="ro"'


def test_update_mount_verifies_new_destination(ctx, monkeypatch):
    executor = Executor("1", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_container_mount, ctx, list_name="APP", dst="/old", new_dst="/new", mode="ro")
    assert "updated" in result
    assert executor.calls[1][0] == '/container/mounts set [find where list="APP" and dst="/old"] dst="/new" mode="ro"'
    assert executor.calls[2][0] == '/container/mounts print count-only where list="APP" and dst="/new"'


def test_remove_mount_missing_is_reported(ctx, monkeypatch):
    executor = Executor("0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_remove_container_mount, ctx, list_name="APP", dst="/missing")
    assert "not found" in result
    assert len(executor.calls) == 1


def test_mount_paths_reject_command_syntax(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container_mount, ctx, list_name="APP", src="disk1/;reboot", dst="/app")
    assert result.startswith("Error:")
    assert executor.calls == []


def test_mount_write_refusal(ctx, monkeypatch):
    executor = Executor("0", "input does not match any value of mode")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container_mount, ctx, list_name="APP", src="disk1/app", dst="/app")
    assert "input does not match" in result
