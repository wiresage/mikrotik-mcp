"""Unit tests for connection tracking (/ip firewall connection)."""

import asyncio

import pytest

from mcp_mikrotik.scope.firewall import connection


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def device(monkeypatch):
    """Records every command; `answers` maps a part of a command to what the router prints."""

    class Device:
        def __init__(self):
            self.commands, self.answers = [], {}

        async def __call__(self, command, _ctx, device=None):
            self.commands.append(command)
            return next((answer for part, answer in self.answers.items() if part in command), "")

    fake = Device()
    monkeypatch.setattr(connection, "execute_mikrotik_command", fake, raising=True)
    return fake


ENTRY = (
    ".id=*E0;assured=false;confirmed=true;dst-address=198.51.100.1;dst-port=53;dstnat=false;dying=false;"
    "expected=false;fasttrack=false;hw-offload=false;orig-bytes=61;orig-packets=1;orig-rate=0;protocol=udp;"
    "repl-bytes=0;repl-packets=0;repl-rate=0;reply-dst-address=10.0.2.15;reply-dst-port=38605;"
    "reply-src-address=198.51.100.1;reply-src-port=53;seen-reply=false;src-address=10.0.2.15;src-port=38605;"
    "srcnat=false;timeout=00:03:30;uses-helper=false"
)
NAT_ENTRY = (
    ".id=*E1;assured=true;dst-address=1.1.1.1;dst-port=443;dstnat=false;fasttrack=true;orig-bytes=900;"
    "orig-packets=9;orig-rate=4600;protocol=tcp;repl-bytes=800;repl-packets=8;repl-rate=4900;"
    "reply-dst-address=100.64.0.2;reply-dst-port=50000;reply-src-address=1.1.1.1;reply-src-port=443;"
    "seen-reply=true;src-address=192.168.88.10;src-port=50000;srcnat=true;tcp-state=established;timeout=1d00:00:00"
)


# --- filters -----------------------------------------------------------------

@pytest.mark.parametrize("value, condition", [
    ("10.0.0.1", "src-address=10.0.0.1"),
    ("192.168.88.0/24", "src-address in 192.168.88.0/24"),
    ("192.168.88.7/24", "src-address in 192.168.88.0/24"),
])
def test_addresses_match_exactly_or_as_a_subnet(ctx, device, value, condition):
    device.answers["count-only"] = "3"
    out = _run(connection.mikrotik_get_connection_tracking_count(ctx, src_address=value))
    assert out == "FIREWALL CONNECTION COUNT:\n\n3"
    # `~` would let 10.0.0.1 match 10.0.0.10, and never matches a subnet
    assert device.commands == [f"/ip firewall connection print count-only where {condition}"]


@pytest.mark.parametrize("value", [".", "10.0.0", "10.0.0.1/33", "2001:db8::1", '10.0.0.1" or 1=1'])
@pytest.mark.parametrize("tool", [
    "mikrotik_get_connection_tracking_count",
    "mikrotik_list_firewall_connections",
    "mikrotik_remove_firewall_connections",
])
def test_anything_but_an_ipv4_address_or_subnet_is_refused(ctx, device, tool, value):
    out = _run(getattr(connection, tool)(ctx, dst_address=value))
    assert out.startswith("Invalid dst_address")
    assert device.commands == []


def test_count_reports_a_router_error(ctx, device):
    device.answers["count-only"] = "not enough permissions (9)"
    out = _run(connection.mikrotik_get_connection_tracking_count(ctx))
    assert out == "Failed to count connections: not enough permissions (9)"


# --- listing ------------------------------------------------------------------

def test_list_limits_on_the_router_and_reads_each_connection(ctx, device):
    device.answers["get $i"] = f"3\r\n{ENTRY}\r\n.id=*DB\r\n{NAT_ENTRY}"
    out = _run(connection.mikrotik_list_firewall_connections(ctx, protocol="udp", dst_port=53, limit=5))
    assert device.commands == [
        ':local ids [/ip firewall connection find where protocol="udp" dst-port=53]; :put [:len $ids]; '
        ":foreach i in=[:pick $ids 0 5] do={:put [/ip firewall connection get $i]}"
    ]
    # the ended connection (*DB, id only) is left out
    assert out.splitlines() == [
        "FIREWALL CONNECTIONS (2 of 3 shown, narrow the filters for others):",
        "",
        "udp 10.0.2.15:38605 -> 198.51.100.1:53 timeout=00:03:30 sent=61B/1p received=0B/0p unreplied",
        "tcp 192.168.88.10:50000 -> 1.1.1.1:443 established timeout=1d00:00:00 sent=900B/9p received=800B/8p "
        "rate=4600/4900bps nat-reply=1.1.1.1:443 -> 100.64.0.2:50000 fasttrack",
    ]


def test_list_without_filters_and_nothing_tracked(ctx, device):
    device.answers["get $i"] = "0"
    out = _run(connection.mikrotik_list_firewall_connections(ctx))
    assert out == "No firewall connections found matching the criteria."
    assert device.commands[0].startswith(":local ids [/ip firewall connection find]; ")


def test_list_reports_a_router_error(ctx, device):
    device.answers["get $i"] = "not enough permissions (9)"
    out = _run(connection.mikrotik_list_firewall_connections(ctx))
    assert out == "Failed to list connections: not enough permissions (9)"


# --- removing -----------------------------------------------------------------

@pytest.mark.parametrize("args", [{}, {"protocol": "tcp"}])
def test_remove_needs_an_address_or_a_port(ctx, device, args):
    out = _run(connection.mikrotik_remove_firewall_connections(ctx, **args))
    assert out.startswith("Give an address or a port")
    assert device.commands == []


def test_remove_takes_connections_one_by_one_and_checks_them(ctx, device):
    device.answers["remove $i"] = "4\r\n0"
    out = _run(connection.mikrotik_remove_firewall_connections(ctx, src_address="192.168.88.10", protocol="udp"))
    where = 'protocol="udp" src-address=192.168.88.10'
    assert device.commands == [
        f":local ids [/ip firewall connection find where {where}]; :put [:len $ids]; :if ([:len $ids] > 0) do={{"
        ":foreach i in=$ids do={:do {/ip firewall connection remove $i} on-error={}}; :delay 2s; :local left 0; "
        f':foreach i in=[/ip firewall connection find where {where}] do={{:if ([:typeof [:find $ids $i]] = "num") '
        "do={:set left ($left + 1)}}; :put $left}"
    ]
    assert out.startswith("Removed 4 matching connections.")


@pytest.mark.parametrize("answer, expected", [
    ("0", "No firewall connections match; nothing to remove."),
    ("4\r\n4", "Failed to remove 4 of 4 matching connections: the device still lists them."),
    ("not enough permissions (9)", "Failed to remove connections: not enough permissions (9)"),
    ("", "Failed to remove connections: no answer from the device"),
])
def test_remove_reports_what_happened(ctx, device, answer, expected):
    device.answers["remove $i"] = answer
    out = _run(connection.mikrotik_remove_firewall_connections(ctx, dst_port=8080))
    assert out == expected


# --- settings -------------------------------------------------------------------

def test_get_settings(ctx, device):
    device.answers["tracking print"] = "enabled: auto\r\ntotal-entries: 2"
    out = _run(connection.mikrotik_get_connection_tracking_settings(ctx))
    assert out.startswith("CONNECTION TRACKING SETTINGS:")
    assert device.commands == ["/ip firewall connection tracking print"]


def test_get_settings_reports_a_router_error(ctx, device):
    device.answers["tracking print"] = "bad command name tracking"
    out = _run(connection.mikrotik_get_connection_tracking_settings(ctx))
    assert out == "Failed to read connection tracking settings: bad command name tracking"


def test_update_settings_reads_every_value_back(ctx, device):
    device.answers[":put ("] = "enabled=true\r\nloose-tcp-tracking=true\r\nudp-timeout=true"
    device.answers["tracking print"] = "enabled: auto"
    out = _run(connection.mikrotik_update_connection_tracking_settings(
        ctx, enabled="auto", loose_tcp_tracking=False, udp_timeout="1m30s"))
    tracking = "/ip firewall connection tracking"
    assert device.commands[0] == f"{tracking} set enabled=auto loose-tcp-tracking=no udp-timeout=1m30s"
    assert device.commands[1] == (
        f':put ("enabled=" . ([{tracking} get enabled] = "auto")); '
        f':put ("loose-tcp-tracking=" . ([:tostr [{tracking} get loose-tcp-tracking]] = "false")); '
        f':put ("udp-timeout=" . ([{tracking} get udp-timeout] = [:totime "1m30s"]))'
    )
    assert out.startswith("Connection tracking settings updated successfully:")


def test_update_settings_reports_a_refusal_whatever_it_says(ctx, device):
    device.answers["tracking set"] = "bad parameter udp-timeout (line 1 column 56)"
    out = _run(connection.mikrotik_update_connection_tracking_settings(ctx, udp_timeout="30s"))
    assert out == "Failed to update connection tracking settings: bad parameter udp-timeout (line 1 column 56)"
    assert len(device.commands) == 1


def test_update_settings_reports_a_value_that_did_not_land(ctx, device):
    device.answers[":put ("] = "udp-timeout=false"
    out = _run(connection.mikrotik_update_connection_tracking_settings(ctx, udp_timeout="30s"))
    assert out == "Failed to confirm the new udp-timeout on the device: udp-timeout=false"


@pytest.mark.parametrize("value", ["30 s", "12xyz", "1d; /system reboot", ""])
def test_update_settings_refuses_a_bad_duration_before_sending(ctx, device, value):
    out = _run(connection.mikrotik_update_connection_tracking_settings(ctx, tcp_established_timeout=value))
    assert "invalid tcp_established_timeout" in out
    assert device.commands == []


@pytest.mark.parametrize("value", ["30s", "1d12h", "00:10:00", "1d00:00:00", "600"])
def test_update_settings_accepts_routeros_durations(ctx, device, value):
    device.answers[":put ("] = "icmp-timeout=true"
    _run(connection.mikrotik_update_connection_tracking_settings(ctx, icmp_timeout=value))
    assert device.commands[0] == f"/ip firewall connection tracking set icmp-timeout={value}"


def test_update_settings_with_nothing_to_change(ctx, device):
    assert _run(connection.mikrotik_update_connection_tracking_settings(ctx)) == "No updates specified."
    assert device.commands == []
