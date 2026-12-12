import asyncio
from collections import deque

import pytest

from mcp_mikrotik.app import mcp
from mcp_mikrotik.scope.interfaces import veth as module


class Executor:
    def __init__(self, *answers):
        self.answers = deque(answers)
        self.commands = []

    async def __call__(self, command, _ctx, device=None, **kwargs):
        self.commands.append((command, device))
        return self.answers.popleft() if self.answers else ""


def call(fn, ctx, **kwargs):
    return asyncio.run(fn(ctx, **kwargs))


def test_veth_tools_are_registered():
    names = {tool.name for tool in mcp._tool_manager.list_tools()}
    assert {
        "list_veth_interfaces", "create_veth_interface", "update_veth_interface", "remove_veth_interface",
    } <= names


def test_list_veth_interfaces_reads_detail_and_filters_exact_name(ctx, monkeypatch):
    executor = Executor('Flags: X\n 0 name="veth-app" address=172.17.0.2/24\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_list_veth_interfaces, ctx, name="veth-app", device="router-a")
    assert "VETH INTERFACES" in result
    assert executor.commands == [
        ('/interface/veth print detail proplist=name,mac-address,container-mac-address,address,gateway,gateway6,dhcp,dhcp-address,disabled,comment where name="veth-app"', "router-a")
    ]


def test_create_veth_interface_with_dual_stack_and_mac_verifies(ctx, monkeypatch):
    executor = Executor(
        "0", "", 'Flags: X\n 0 name="veth-app" address=172.17.0.2/24,2001:db8:17::2/64\n'
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_veth_interface, ctx, name="veth-app",
        addresses=["172.17.0.2/24", "2001:db8:17::2/64"],
        gateway="172.17.0.1", gateway6="2001:db8:17::1",
        mac_address="02:00:00:00:00:01", container_mac_address="02:00:00:00:00:02",
        comment='app says "hello"',
    )
    assert "created" in result
    assert executor.commands[1][0] == (
        "/interface/veth add name=veth-app address=172.17.0.2/24,2001:db8:17::2/64 "
        "gateway=172.17.0.1 gateway6=2001:db8:17::1 mac-address=02:00:00:00:00:01 "
        "container-mac-address=02:00:00:00:00:02 comment=\"app says \\\"hello\\\"\""
    )


@pytest.mark.parametrize("kwargs", [
    {"addresses": ["bad"]},
    {"addresses": ["172.17.0.2/24"], "gateway6": "2001:db8::1"},
    {"addresses": ["2001:db8::2/64"], "gateway": "172.17.0.1"},
    {"addresses": ["172.17.0.2/24"], "dhcp": True},
    {"mac_address": "not-a-mac"},
])
def test_create_veth_interface_rejects_invalid_settings_before_router_io(ctx, monkeypatch, kwargs):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_veth_interface, ctx, name="veth-app", **kwargs)
    assert result.startswith("Error:")
    assert executor.commands == []


def test_create_veth_interface_reports_refusal_and_name_collision(ctx, monkeypatch):
    executor = Executor("0", "not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_veth_interface, ctx, name="veth-app")
    assert "Failed to create" in result
    assert "not enough permissions" in result
    executor = Executor("1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_create_veth_interface, ctx, name="veth-app") == "Veth interface 'veth-app' already exists."


def test_update_veth_checks_name_and_verifies_changed_settings(ctx, monkeypatch):
    executor = Executor(
        "1", "0", "", 'Flags: X\n 0 name="veth-new" dhcp=yes\n'
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_veth_interface, ctx, name="veth-app", new_name="veth-new", dhcp=True)
    assert "updated" in result
    assert executor.commands[2][0] == '/interface/veth set [find where name="veth-app"] dhcp=yes name=veth-new'


def test_update_veth_rejects_missing_and_noop(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_update_veth_interface, ctx, name="veth-app") == "Error: specify at least one veth setting to update."
    executor = Executor("0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_update_veth_interface, ctx, name="veth-app", dhcp=True) == "Veth interface 'veth-app' not found."


def test_remove_veth_requires_no_container_or_bridge_references(ctx, monkeypatch):
    executor = Executor("1", "0", "0", "", "0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_remove_veth_interface, ctx, name="veth-app")
    assert "removed" in result
    assert executor.commands[3][0] == '/interface/veth remove [find where name="veth-app"]'

    executor = Executor("1", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_remove_veth_interface, ctx, name="veth-app")
    assert "assigned to a container" in result
    assert len(executor.commands) == 2
