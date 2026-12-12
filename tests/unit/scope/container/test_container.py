import asyncio
from collections import deque

import pytest

from mcp_mikrotik.app import mcp
from mcp_mikrotik.scope.container import container as module


class Executor:
    def __init__(self, *answers):
        self.answers = deque(answers)
        self.commands = []

    async def __call__(self, command, _ctx, device=None, **kwargs):
        self.commands.append((command, device))
        if self.answers:
            return self.answers.popleft()
        return ""


def call(fn, ctx, **kwargs):
    return asyncio.run(fn(ctx, **kwargs))


def test_container_tools_are_registered():
    names = {tool.name for tool in mcp._tool_manager.list_tools()}
    assert {
        "list_containers", "create_container", "update_container",
        "remove_container", "start_container", "stop_container",
    } <= names


def test_list_containers_uses_detail_and_handles_flags_only(ctx, monkeypatch):
    executor = Executor("Flags: X - DISABLED\n")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_list_containers, ctx) == "No containers found."
    assert executor.commands == [
        ("/container print detail proplist=name,tag,os,arch,interface,root-dir,logging,start-on-boot,comment", None)
    ]


def test_list_containers_filters_by_exact_name(ctx, monkeypatch):
    executor = Executor('Flags: X - DISABLED\n 0  name="dns" status=running\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_list_containers, ctx, name="dns", device="edge")
    assert "status=running" in result
    assert executor.commands == [
        ('/container print detail proplist=name,tag,os,arch,interface,root-dir,logging,start-on-boot,comment where name="dns"', "edge")
    ]


@pytest.mark.parametrize("image_args,expected", [
    ({"remote_image": "docker.io/library/alpine:latest"}, "remote-image=docker.io/library/alpine:latest"),
    ({"image_file": "disk1/images/alpine.tar"}, "file=disk1/images/alpine.tar"),
])
def test_create_container_verifies_creation(ctx, monkeypatch, image_args, expected):
    executor = Executor("0", "")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container, ctx, name="alpine", interface="veth1", **image_args)
    assert "was created" in result
    assert executor.commands[0] == ('/container print count-only where name="alpine"', None)
    assert expected in executor.commands[1][0]
    assert executor.commands[-1] == ('/container print count-only where name="alpine"', None)


def test_create_container_reports_routeros_refusal(ctx, monkeypatch):
    executor = Executor("0", "not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container, ctx, name="alpine", interface="veth1", remote_image="alpine")
    assert "Failed to create" in result
    assert "not enough permissions" in result
    assert len(executor.commands) == 2


@pytest.mark.parametrize("kwargs", [
    {"remote_image": "alpine", "image_file": "disk1/alpine.tar"},
    {"remote_image": "alpine; /system reboot"},
    {"image_file": "disk1/../secret.tar"},
])
def test_create_container_rejects_unsafe_or_ambiguous_inputs(ctx, monkeypatch, kwargs):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container, ctx, name="alpine", interface="veth1", **kwargs)
    assert result.startswith("Error:")
    assert executor.commands == []


def test_update_container_quotes_comment_and_verifies(ctx, monkeypatch):
    executor = Executor("1", "", 'Flags: X\n 0  name="dns" comment="say \\\"hi\\\""\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_container, ctx, name="dns", comment='say "hi"')
    assert "settings updated" in result
    assert executor.commands[1][0] == '/container set [find where name="dns"] comment="say \\\"hi\\\""'


def test_update_container_says_not_found(ctx, monkeypatch):
    executor = Executor("0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_update_container, ctx, name="missing", logging=True) == "Container 'missing' not found."
    assert len(executor.commands) == 1


def test_remove_requires_confirmed_stopped_state(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 R name="dns" status=running\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_remove_container, ctx, name="dns")
    assert "not confirmed stopped" in result
    assert len(executor.commands) == 2


def test_remove_container_checks_absence_after_success(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 S name="dns" status=stopped\n', "", "0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_remove_container, ctx, name="dns") == "Container 'dns' removed."
    assert executor.commands[-1][0] == '/container print count-only where name="dns"'


def test_start_reports_state_without_claiming_running(ctx, monkeypatch):
    executor = Executor("1", "", 'Flags: X\n 0 N name="dns" status=starting\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_start_container, ctx, name="dns")
    assert "Start request accepted" in result
    assert "status=starting" in result
    assert "running successfully" not in result


def test_lifecycle_reports_refusal(ctx, monkeypatch):
    executor = Executor("1", "not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_stop_container, ctx, name="dns")
    assert "Failed to stop" in result
