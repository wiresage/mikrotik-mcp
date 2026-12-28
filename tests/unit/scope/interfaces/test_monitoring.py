import asyncio
import pytest

from tests.conftest import FakeExecutor


def _run(coro):
    return asyncio.run(coro)


class InterfacesFake(FakeExecutor):
    def __init__(self):
        super().__init__()
        self.widths = []

    async def __call__(self, command, _ctx, device=None, terminal_width=None):
        await super().__call__(command, _ctx, device)
        self.widths.append(terminal_width)
        if "monitor-traffic" in command:
            if "nonexistent" in command:
                return ""
            return "name: eth1\nrx-bits-per-second: 0bps\ntx-bits-per-second: 1000bps"
        if "ethernet monitor" in command:
            if "nonexistent" in command or "bridge" in command:
                return ""
            return "name: eth1\nstatus: link-ok\nrate: 1Gbps\nfull-duplex: yes"
        if "print detail" in command:
            if "nonexistent" in command:
                return "Flags: X - disabled, R - running\n"
            return " 0  R  name=\"eth1\" type=\"ether\" mtu=1500"
        if "print stats" in command:
            return "Flags: D - DYNAMIC\n # NAME RX-BYTE TX-BYTE\n 0 eth1 100 200"
        if "print" in command:
            return "Flags: D - DYNAMIC\n # NAME TYPE\n 0 eth1 ether"
        return ""


def test_list_interfaces_plain_and_stats(ctx, monkeypatch):
    from mcp_mikrotik.scope.interfaces import generic as interfaces

    fake = InterfacesFake()
    monkeypatch.setattr(interfaces, "execute_mikrotik_command", fake, raising=True)

    # Plain list
    res_plain = _run(interfaces.mikrotik_list_interfaces(ctx, device="r1"))
    assert "INTERFACES:" in res_plain
    assert fake.commands[-1] == "/interface print"
    assert fake.devices[-1] == "r1"
    assert fake.widths[-1] is None

    # With stats=True
    res_stats = _run(interfaces.mikrotik_list_interfaces(ctx, stats=True, type_filter="ether", running_only=True))
    assert "INTERFACES:" in res_stats
    assert fake.commands[-1] == '/interface print stats where type="ether" running=yes'
    # at 80 columns RouterOS drops the counters that do not fit
    assert fake.widths[-1] == interfaces._STATS_WIDTH


def test_get_interface_found_and_missing(ctx, monkeypatch):
    from mcp_mikrotik.scope.interfaces import generic as interfaces

    fake = InterfacesFake()
    monkeypatch.setattr(interfaces, "execute_mikrotik_command", fake, raising=True)

    # Found
    res = _run(interfaces.mikrotik_get_interface(ctx, name="eth1"))
    assert "INTERFACE DETAILS:" in res
    assert 'where name="eth1"' in fake.commands[-1]

    # Missing
    res_missing = _run(interfaces.mikrotik_get_interface(ctx, name="nonexistent"))
    assert "Interface 'nonexistent' not found." in res_missing


def test_monitor_interface_traffic(ctx, monkeypatch):
    from mcp_mikrotik.scope.interfaces import generic as interfaces

    fake = InterfacesFake()
    monkeypatch.setattr(interfaces, "execute_mikrotik_command", fake, raising=True)

    # Success
    res = _run(interfaces.mikrotik_monitor_interface_traffic(ctx, name="eth1", device="core"))
    assert "INTERFACE TRAFFIC (eth1):" in res
    assert "rx-bits-per-second: 0bps" in res
    # an exact find: interface="eth" would answer for eth1
    assert fake.commands[-1] == '/interface monitor-traffic [find name="eth1"] once'
    assert fake.devices[-1] == "core"

    # Missing interface
    res_missing = _run(interfaces.mikrotik_monitor_interface_traffic(ctx, name="nonexistent"))
    assert "Interface 'nonexistent' not found." in res_missing

    # A quote in the name stays part of the name
    _run(interfaces.mikrotik_monitor_interface_traffic(ctx, name='eth1" once; /system reboot; "'))
    assert fake.commands[-1] == '/interface monitor-traffic [find name="eth1\\" once; /system reboot; \\""] once'


def test_monitor_ethernet_interface(ctx, monkeypatch):
    from mcp_mikrotik.scope.interfaces import generic as interfaces

    fake = InterfacesFake()
    monkeypatch.setattr(interfaces, "execute_mikrotik_command", fake, raising=True)

    # Success
    res = _run(interfaces.mikrotik_monitor_ethernet_interface(ctx, name="eth1", device="edge"))
    assert "ETHERNET INTERFACE MONITOR (eth1):" in res
    assert "status: link-ok" in res
    assert "rate: 1Gbps" in res
    assert fake.commands[-1] == '/interface ethernet monitor [find name="eth1"] once'
    assert fake.devices[-1] == "edge"

    # Missing / non-ethernet
    res_missing = _run(interfaces.mikrotik_monitor_ethernet_interface(ctx, name="bridge-LAN"))
    assert "Ethernet interface 'bridge-LAN' not found." in res_missing



@pytest.mark.parametrize("name", ["ether1 - WAN", "Bridge LAN", "<pppoe-john@isp.example>", "vlan10 (guest)"])
def test_names_routeros_allows_are_accepted(ctx, monkeypatch, name):
    from mcp_mikrotik.scope.interfaces import generic as interfaces

    fake = InterfacesFake()
    monkeypatch.setattr(interfaces, "execute_mikrotik_command", fake, raising=True)

    _run(interfaces.mikrotik_monitor_interface_traffic(ctx, name=name))
    assert fake.commands[-1] == f'/interface monitor-traffic [find name="{name}"] once'

    _run(interfaces.mikrotik_monitor_ethernet_interface(ctx, name=name))
    assert fake.commands[-1] == f'/interface ethernet monitor [find name="{name}"] once'

    for tool, verb in ((interfaces.mikrotik_disable_interface, "disable"), (interfaces.mikrotik_enable_interface, "enable")):
        out = _run(tool(ctx, name=name))
        assert "successfully" in out
        assert f'/interface {verb} [find name="{name}"]' in fake.commands


@pytest.mark.parametrize("tool", ["mikrotik_enable_interface", "mikrotik_disable_interface"])
def test_existence_check_rejects_injection_in_the_name(ctx, monkeypatch, tool):
    from mcp_mikrotik.scope.interfaces import generic as interfaces
    from mcp_mikrotik.security import SecurityError

    fake = InterfacesFake()
    monkeypatch.setattr(interfaces, "execute_mikrotik_command", fake, raising=True)

    with pytest.raises(SecurityError):
        _run(getattr(interfaces, tool)(ctx, name='x" ; /system reboot ; "'))
    assert fake.commands == []


@pytest.mark.parametrize("tool", ["mikrotik_monitor_interface_traffic", "mikrotik_monitor_ethernet_interface"])
def test_a_refusal_is_not_reported_as_data(ctx, monkeypatch, tool):
    from mcp_mikrotik.scope.interfaces import generic as interfaces

    async def refuse(command, _ctx, device=None):
        return "not enough permissions (9)"

    monkeypatch.setattr(interfaces, "execute_mikrotik_command", refuse, raising=True)

    out = _run(getattr(interfaces, tool)(ctx, name="ether1"))
    assert out.startswith("Failed to monitor")
    assert "not enough permissions (9)" in out
