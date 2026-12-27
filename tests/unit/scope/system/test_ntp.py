"""Unit tests for the NTP client, NTP server and clock tools. The router answers below are copied from RouterOS 7.25.3 and 7.24.8."""

import asyncio
import re
from unittest.mock import AsyncMock

import pytest


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def ctx():
    class DummyContext:
        info = AsyncMock()
        warning = AsyncMock()
        error = AsyncMock()

    return DummyContext()


class FakeExecutor:
    """Answers by the part of the command it contains (the longest match wins); a list gives one answer per call."""

    def __init__(self, responses=None):
        self.commands = []
        self.devices = []
        self.responses = responses or {}
        self.default_response = ""

    async def __call__(self, command, ctx, device=None, redact=None, **kwargs):
        self.commands.append(command)
        self.devices.append(device)
        for pattern in sorted(self.responses.keys(), key=len, reverse=True):
            if pattern in command:
                answer = self.responses[pattern]
                return answer.pop(0) if isinstance(answer, list) else answer
        return self.default_response


class Router:
    """A router that keeps an NTP server list. `swallow_add` and `swallow_remove`: the write prints nothing and changes nothing."""

    def __init__(self, servers=(), swallow_add=False, swallow_remove=False):
        self.servers = list(servers)
        self.swallow_add, self.swallow_remove = swallow_add, swallow_remove
        self.commands = []

    async def __call__(self, command, ctx, device=None, redact=None, **kwargs):
        self.commands.append(command)
        wanted = re.findall(r'address="([^"]*)"', command)
        if " add " in command:
            if not self.swallow_add:
                self.servers.append(wanted[0])
            return ""
        if " remove " in command:
            if not self.swallow_remove:
                self.servers = [s for s in self.servers if s != wanted[0]]
            return ""
        if "count-only" in command:
            return str(sum(1 for s in self.servers if s == wanted[0]))
        if "print where" in command:
            return "".join(f"{i}  address={s} min-poll=6 max-poll=10 iburst=yes auth-key=none\n" for i, s in enumerate(self.servers) if s == wanted[0])
        return ""


MOCK_NTP_CLIENT = """\
enabled: yes
            mode: unicast
         servers: 161.53.123.5
                  1.1.1.1
             vrf: main
      freq-drift: 10.081 PPM
          status: synchronized
   synced-server: 161.53.123.5
  synced-stratum: 1
   system-offset: -1.129 ms
"""

MOCK_NTP_CLIENT_OFF = """\
enabled: no
            mode: unicast
         servers:
             vrf: main
      freq-drift: 0 PPM
          status: stopped
"""

MOCK_CLOCK = """\
time: 21:30:00
                  date: 2026-11-04
  time-zone-autodetect: no
        time-zone-name: Europe/Zagreb
            gmt-offset: +01:00
            dst-active: no
"""

MOCK_NTP_SERVERS = """\
 0  address=161.53.123.5 min-poll=6 max-poll=10 iburst=yes auth-key=none
 1  address=1.1.1.1 min-poll=6 max-poll=10 iburst=yes auth-key=none
"""

MOCK_NTP_SERVER_DAEMON = """\
enabled: yes
            broadcast: yes
            multicast: yes
             manycast: yes
  broadcast-addresses:
                  vrf: main
      use-local-clock: no
  local-clock-stratum: 5
             auth-key: none
"""

def _wire(text):
    """What the router sends: every line ends with CR LF and carries trailing blanks (this broke a read-back that had only seen LF)."""
    return "".join(line + "   \r\n" for line in text.splitlines())


MOCK_NTP_CLIENT, MOCK_NTP_CLIENT_OFF, MOCK_CLOCK, MOCK_NTP_SERVERS, MOCK_NTP_SERVER_DAEMON = (
    _wire(text) for text in (MOCK_NTP_CLIENT, MOCK_NTP_CLIENT_OFF, MOCK_CLOCK, MOCK_NTP_SERVERS, MOCK_NTP_SERVER_DAEMON)
)

UNKNOWN_DEVICE = "Error: Unknown device 'edge'. Available devices: RouterA, RouterB."


def test_get_ntp_status_and_clock_sync(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    executor = FakeExecutor({
        "/system ntp client print": MOCK_NTP_CLIENT,
        "/system clock print": MOCK_CLOCK,
    })
    monkeypatch.setattr(ntp, "execute_mikrotik_command", executor)

    # Status
    status = _run(ntp.mikrotik_get_ntp_status(ctx))
    assert "NTP CLIENT STATUS:" in status
    assert "status: synchronized" in status

    # Clock sync: Synced
    sync_check = _run(ntp.mikrotik_check_clock_sync(ctx))
    assert "[SYNCED]" in sync_check
    assert "Europe/Zagreb" in sync_check
    assert "161.53.123.5" in sync_check
    assert "-1.129 ms" in sync_check

    # Clock sync: Disabled
    exec_dis = FakeExecutor({
        "/system ntp client print": MOCK_NTP_CLIENT_OFF,
        "/system clock print": MOCK_CLOCK,
    })
    monkeypatch.setattr(ntp, "execute_mikrotik_command", exec_dis)
    dis_check = _run(ntp.mikrotik_check_clock_sync(ctx))
    assert "[DISABLED]" in dis_check

    # Clock sync: Unsynchronized
    exec_unsync = FakeExecutor({
        "/system ntp client print": MOCK_NTP_CLIENT.replace("status: synchronized", "status: waiting"),
        "/system clock print": MOCK_CLOCK,
    })
    monkeypatch.setattr(ntp, "execute_mikrotik_command", exec_unsync)
    unsync_check = _run(ntp.mikrotik_check_clock_sync(ctx))
    assert "[UNSYNCHRONIZED]" in unsync_check


def test_a_router_that_cannot_be_read_is_an_error_not_a_verdict(ctx, monkeypatch):
    """An unknown device or an unreachable router used to be reported as a disabled client and an empty server list."""
    from mcp_mikrotik.scope.system import ntp

    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({"print": UNKNOWN_DEVICE}))
    for call in (ntp.mikrotik_check_clock_sync, ntp.mikrotik_get_ntp_status, ntp.mikrotik_get_ntp_client_settings,
                 ntp.mikrotik_get_ntp_server_settings):
        out = _run(call(ctx, device="edge"))
        assert out.startswith("Failed to read"), call.__name__
        assert UNKNOWN_DEVICE in out
        for verdict in ("[DISABLED]", "[SYNCED]", "[UNSYNCHRONIZED]", "No upstream NTP servers"):
            assert verdict not in out

    # the clock readable, the NTP client not
    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({
        "/system ntp client print": "not enough permissions (9)",
        "/system clock print": MOCK_CLOCK,
    }))
    assert _run(ntp.mikrotik_check_clock_sync(ctx)).startswith("Failed to read the NTP client: not enough permissions (9)")

    # the client readable, its server list not
    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({
        "/system ntp client print": MOCK_NTP_CLIENT_OFF,
        "servers print detail": "not enough permissions (9)",
    }))
    out = _run(ntp.mikrotik_get_ntp_client_settings(ctx))
    assert out == "Failed to read the NTP server list: not enough permissions (9)"


def test_no_servers_is_said_for_an_empty_list_and_for_the_legend_alone(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    for listing in ("", "Flags: X - DISABLED\n"):
        monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({
            "/system ntp client print": MOCK_NTP_CLIENT_OFF,
            "servers print detail": listing,
        }))
        out = _run(ntp.mikrotik_get_ntp_client_settings(ctx))
        assert out.endswith("No upstream NTP servers configured.")


def test_ntp_client_settings_and_update(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    executor = FakeExecutor({
        "/system ntp client print": MOCK_NTP_CLIENT,
        "/system ntp client servers print detail": MOCK_NTP_SERVERS,
        "/system ntp client set": "",
    })
    monkeypatch.setattr(ntp, "execute_mikrotik_command", executor)

    # Get settings
    settings = _run(ntp.mikrotik_get_ntp_client_settings(ctx))
    assert "NTP CLIENT CONFIGURATION:" in settings
    assert "161.53.123.5" in settings

    # Update client
    upd = _run(ntp.mikrotik_update_ntp_client(ctx, enabled=True, mode="unicast", vrf="main"))
    assert "NTP client updated successfully." in upd
    set_cmd = [c for c in executor.commands if "/system ntp client set" in c][-1]
    assert "enabled=yes" in set_cmd
    assert "mode=unicast" in set_cmd
    assert "vrf=main" in set_cmd

    # Error handling
    err_vrf = _run(ntp.mikrotik_update_ntp_client(ctx, vrf="bad;vrf"))
    assert "Invalid VRF name" in err_vrf

    err_empty = _run(ntp.mikrotik_update_ntp_client(ctx))
    assert "No NTP client settings provided" in err_empty


def test_manycast_is_a_client_mode(ctx, monkeypatch):
    """RouterOS 7.24 and 7.25 take unicast, broadcast, multicast and manycast; the schema is what a client is held to."""
    import json

    from mcp_mikrotik.app import mcp
    from mcp_mikrotik.scope.system import ntp

    tool = next(t for t in asyncio.run(mcp.list_tools()) if t.name == "update_ntp_client")
    assert set(re.findall(r'"(unicast|broadcast|multicast|manycast)"', json.dumps(tool.input_schema["properties"]["mode"]))) == {
        "unicast", "broadcast", "multicast", "manycast"
    }

    executor = FakeExecutor({
        "/system ntp client print": MOCK_NTP_CLIENT.replace("mode: unicast", "mode: manycast"),
    })
    monkeypatch.setattr(ntp, "execute_mikrotik_command", executor)
    assert "updated successfully" in _run(ntp.mikrotik_update_ntp_client(ctx, mode="manycast"))
    assert executor.commands[0] == "/system ntp client set mode=manycast"


def test_a_setting_the_router_does_not_show_is_not_reported_as_updated(ctx, monkeypatch):
    """The read-back compares the printed value exactly; a setting that is not printed cannot be confirmed."""
    from mcp_mikrotik.scope.system import ntp

    # the router keeps the old mode
    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({"/system ntp client print": MOCK_NTP_CLIENT}))
    out = _run(ntp.mikrotik_update_ntp_client(ctx, mode="broadcast"))
    assert out == "Failed to verify NTP client update: 'mode' did not reflect 'broadcast'."

    # the printed value only starts with the one that was asked for
    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({"/system clock print": MOCK_CLOCK.replace("Europe/Zagreb", "Europe/Zagreb2")}))
    out = _run(ntp.mikrotik_update_system_clock(ctx, time_zone_name="Europe/Zagreb"))
    assert out.startswith("Failed to verify system clock settings update: 'time-zone-name' did not reflect")

    # the print does not show the setting at all
    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({"/system ntp client print": "enabled: yes\n mode: unicast\n"}))
    assert "'vrf' did not reflect 'main'" in _run(ntp.mikrotik_update_ntp_client(ctx, vrf="main"))

    # the router's refusal is the answer, whatever it says
    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({"/system ntp client set": "input does not match any value of vrf"}))
    assert _run(ntp.mikrotik_update_ntp_client(ctx, vrf="nosuchvrf")) == "Error updating NTP client: input does not match any value of vrf"


def test_add_and_remove_ntp_server(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    router = Router(servers=["161.53.123.5"])
    monkeypatch.setattr(ntp, "execute_mikrotik_command", router)

    # Add new server
    add_res = _run(ntp.mikrotik_add_ntp_server(ctx, address="time.cloudflare.com", iburst=True, min_poll=6, max_poll=10))
    assert "NTP server 'time.cloudflare.com' added successfully." in add_res
    add_cmd = [c for c in router.commands if " add " in c][-1]
    assert add_cmd == '/system ntp client servers add address="time.cloudflare.com" iburst=yes min-poll=6 max-poll=10'
    # confirmed with every field that was sent
    assert router.commands[-1] == (
        '/system ntp client servers print count-only where address="time.cloudflare.com" iburst=yes min-poll=6 max-poll=10'
    )
    assert router.servers == ["161.53.123.5", "time.cloudflare.com"]

    # Add already existing server
    dup_res = _run(ntp.mikrotik_add_ntp_server(ctx, address="161.53.123.5"))
    assert "already configured" in dup_res

    # Remove server
    rem_res = _run(ntp.mikrotik_remove_ntp_server(ctx, address="161.53.123.5"))
    assert "NTP server '161.53.123.5' removed successfully." in rem_res
    assert 'remove [find address="161.53.123.5"]' in [c for c in router.commands if " remove " in c][-1]
    assert router.servers == ["time.cloudflare.com"]

    # Remove non-existent server
    rem_missing = _run(ntp.mikrotik_remove_ntp_server(ctx, address="161.53.123.5"))
    assert "not found" in rem_missing

    # Invalid address format
    err_addr = _run(ntp.mikrotik_add_ntp_server(ctx, address="bad;address!"))
    assert "Invalid NTP server address" in err_addr


def test_a_server_the_router_did_not_take_is_not_reported_as_added(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    router = Router(swallow_add=True)
    monkeypatch.setattr(ntp, "execute_mikrotik_command", router)
    out = _run(ntp.mikrotik_add_ntp_server(ctx, address="192.0.2.1", iburst=False, min_poll=5, max_poll=9))
    assert out.startswith("Failed to add NTP server '192.0.2.1': the device reported no error but the new entry is not in its server list")
    assert "added successfully" not in out
    assert router.commands[-1] == '/system ntp client servers print count-only where address="192.0.2.1" iburst=no min-poll=5 max-poll=9'

    # and RouterOS's own refusal is passed on
    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({
        "servers add": "failure: min-poll must be smaller than max-poll (/system/ntp/client/servers/add; line 1)",
    }))
    out = _run(ntp.mikrotik_add_ntp_server(ctx, address="192.0.2.1", min_poll=10, max_poll=5))
    assert out.startswith("Error adding NTP server: failure: min-poll must be smaller than max-poll")


def test_a_server_that_is_still_listed_is_not_reported_as_removed(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    router = Router(servers=["192.0.2.1"], swallow_remove=True)
    monkeypatch.setattr(ntp, "execute_mikrotik_command", router)
    out = _run(ntp.mikrotik_remove_ntp_server(ctx, address="192.0.2.1"))
    assert out.startswith("Failed to remove NTP server '192.0.2.1': the device reported no error but it is still in its server list (1)")
    assert "removed successfully" not in out


@pytest.mark.parametrize("address", ["2001:db8::1", "fe80::1", "::1", "::ffff:192.0.2.1", "2606:4700:f1::1", "time.cloudflare.com", "192.0.2.1", "ntp_1.example"])
def test_hosts_and_ip_addresses_of_both_families_are_accepted(ctx, monkeypatch, address):
    from mcp_mikrotik.scope.system import ntp

    router = Router()
    monkeypatch.setattr(ntp, "execute_mikrotik_command", router)
    assert "added successfully" in _run(ntp.mikrotik_add_ntp_server(ctx, address=address))
    assert f'add address="{address}"' in [c for c in router.commands if " add " in c][0]
    assert "removed successfully" in _run(ntp.mikrotik_remove_ntp_server(ctx, address=address))


@pytest.mark.parametrize("address", [
    "", " ", "bad host", "x;y", "192.0.2.5 min-poll=3", 'a"b', "a\nb", "fe80::1%eth0", "fe80::1%x\"; /system reboot", "12345::", "1:2:3", ":::",
    "::1/64", "[::1]", "host:123",
])
def test_an_address_that_could_be_more_command_is_refused_before_the_router_hears_of_it(ctx, monkeypatch, address):
    from mcp_mikrotik.scope.system import ntp

    router = Router()
    monkeypatch.setattr(ntp, "execute_mikrotik_command", router)
    assert "Invalid NTP server address" in _run(ntp.mikrotik_add_ntp_server(ctx, address=address))
    assert "Invalid NTP server address" in _run(ntp.mikrotik_remove_ntp_server(ctx, address=address))
    assert router.commands == []


def test_ntp_server_and_system_clock(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    executor = FakeExecutor({
        "/system ntp server print": MOCK_NTP_SERVER_DAEMON,
        "/system ntp server set": "",
        "/system clock print": MOCK_CLOCK,
        "/system clock set": "",
    })
    monkeypatch.setattr(ntp, "execute_mikrotik_command", executor)

    # Get NTP server daemon settings
    server_settings = _run(ntp.mikrotik_get_ntp_server_settings(ctx))
    assert "NTP SERVER SETTINGS:" in server_settings
    assert "broadcast: yes" in server_settings

    # Update NTP server daemon
    upd_server = _run(ntp.mikrotik_update_ntp_server(ctx, enabled=True, broadcast=True, manycast=True, local_clock_stratum=5))
    assert "NTP server settings updated successfully." in upd_server
    srv_cmd = [c for c in executor.commands if "/system ntp server set" in c][-1]
    assert "enabled=yes" in srv_cmd
    assert "broadcast=yes" in srv_cmd
    assert "local-clock-stratum=5" in srv_cmd

    # Update system clock
    upd_clock = _run(ntp.mikrotik_update_system_clock(ctx, time_zone_name="Europe/Zagreb", time_zone_autodetect=False))
    assert "System clock settings updated successfully." in upd_clock
    clk_cmd = [c for c in executor.commands if "/system clock set" in c][-1]
    assert 'time-zone-name="Europe/Zagreb"' in clk_cmd
    assert "time-zone-autodetect=no" in clk_cmd

    # Invalid timezone
    err_tz = _run(ntp.mikrotik_update_system_clock(ctx, time_zone_name="bad;zone!"))
    assert "Invalid timezone name" in err_tz


def test_a_server_setting_the_router_did_not_keep_is_not_reported_as_updated(ctx, monkeypatch):
    from mcp_mikrotik.scope.system import ntp

    monkeypatch.setattr(ntp, "execute_mikrotik_command", FakeExecutor({"/system ntp server print": MOCK_NTP_SERVER_DAEMON}))
    out = _run(ntp.mikrotik_update_ntp_server(ctx, use_local_clock=True, local_clock_stratum=7))
    assert out == "Failed to verify NTP server settings update: 'use-local-clock' did not reflect 'yes'."


def test_adding_a_server_is_not_idempotent_and_the_readers_are_read_only():
    from mcp_mikrotik.app import mcp

    tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
    assert tools["add_ntp_server"].annotations.idempotent_hint is False
    assert tools["add_ntp_server"].annotations.read_only_hint is False
    assert tools["remove_ntp_server"].annotations.destructive_hint is True
    for name in ("get_ntp_status", "check_clock_sync", "get_ntp_client_settings", "get_ntp_server_settings"):
        assert tools[name].annotations.read_only_hint is True, name
    for name in ("update_ntp_client", "update_ntp_server", "update_system_clock"):
        assert tools[name].annotations.read_only_hint is False and tools[name].annotations.idempotent_hint is True, name
