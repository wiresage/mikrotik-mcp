"""Unit tests for the discovered-neighbor and neighbor-discovery-settings tools.

The router answers are copied from RouterOS 7.25.3 and 7.24.8: a neighbor row is wrapped over several lines, `protocol` is
printed one value per line, `get` prints a list as `a;b`, a time as `00:01:00` and a boolean as `true`.
"""

import asyncio
import re
from unittest.mock import AsyncMock

import pytest

from mcp_mikrotik.scope.ip import neighbors


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def ctx():
    class DummyContext:
        info = AsyncMock()
        warning = AsyncMock()
        error = AsyncMock()

    return DummyContext()


ROW = (
    ' 0  interface=ether2 address=fe80::3843:faff:fe55:465\r\n'
    '   address6=fe80::3843:faff:fe55:465 mac-address=3A:43:FA:55:04:65\r\n'
    '   identity="R1(lab).x" platform="MikroTik" version="7.25.3 2026-12-07 12:09:26"\r\n'
    '   unpack=none age=25s uptime=35s software-id="YuE8/8YjuxE" board="CHR"\r\n'
    '   ipv6=yes interface-name="ether2" system-caps="" system-caps-enabled=""\r\n'
    '   discovered-by=cdp,mndp\r\n'
)

SETTINGS_PRINT = (
    "   discover-interface-list: static   \r\n"
    "         discover-interval: 30s      \r\n"
    "                  lldp-med: yes      \r\n"
    "  lldp-med-net-policy-vlan: disabled \r\n"
    "                  protocol: cdp      \r\n"
    "                            lldp     \r\n"
    "                            mndp     \r\n"
    "                      mode: tx-and-rx\r\n"
)


class Recorder:
    """Answers by the part of the command it contains (the longest match wins)."""

    def __init__(self, responses=None):
        self.commands = []
        self.devices = []
        self.responses = responses or {}

    async def __call__(self, command, ctx, device=None, redact=None, **kwargs):
        self.commands.append(command)
        self.devices.append(device)
        for pattern in sorted(self.responses, key=len, reverse=True):
            if pattern in command:
                return self.responses[pattern]
        return ""


def _install(monkeypatch, executor):
    monkeypatch.setattr(neighbors, "execute_mikrotik_command", executor)
    return executor


# ---------------------------------------------------------------------------
# list_discovered_neighbors
# ---------------------------------------------------------------------------

def test_list_without_filter(ctx, monkeypatch):
    ex = _install(monkeypatch, Recorder({"print detail": ROW}))
    answer = _run(neighbors.mikrotik_list_discovered_neighbors(ctx, device="RouterB"))
    assert ex.commands == ["/ip neighbor print detail"]
    assert ex.devices == ["RouterB"]
    assert answer.startswith("DISCOVERED NEIGHBORS:") and "R1(lab).x" in answer


def test_list_filters_are_exact_for_the_interface_and_escaped_for_the_rest(ctx, monkeypatch):
    ex = _install(monkeypatch, Recorder({"print detail": ROW}))
    _run(neighbors.mikrotik_list_discovered_neighbors(
        ctx, interface_filter="bridge LAN", identity_filter="R1(lab).x", mac_filter="3a:43:fa", protocol_filter="mndp"))
    cmd = ex.commands[-1]
    assert 'interface="bridge LAN"' in cmd  # a name with a space is a valid name; it is quoted, not refused
    assert r'identity~"R1\\(lab\\)\\.x"' in cmd  # a regular expression, so the text is escaped to match itself
    assert 'mac-address~"3A:43:FA"' in cmd  # RouterOS prints and matches MAC addresses in upper case
    assert 'discovered-by~"mndp"' in cmd
    assert cmd.count(" and ") == 3


def test_list_filter_text_cannot_end_the_string(ctx, monkeypatch):
    ex = _install(monkeypatch, Recorder({"print detail": ROW}))
    _run(neighbors.mikrotik_list_discovered_neighbors(ctx, identity_filter='a"b $x \\ ;/system reboot caf\u00e9'))
    cmd = ex.commands[-1]
    assert r'identity~"a\"b \\\$x \\\\ ;/system reboot caf\C3\A9"' in cmd
    assert cmd.count('"') == 3  # the two around the value and the one escaped inside it


@pytest.mark.parametrize("answer", ["", "Flags: X - disabled\r\n"])
def test_list_with_no_match(ctx, monkeypatch, answer):
    _install(monkeypatch, Recorder({"print detail": answer}))
    assert "No discovered neighbors found" in _run(neighbors.mikrotik_list_discovered_neighbors(ctx))


def test_list_reports_a_refusal_instead_of_none_found(ctx, monkeypatch):
    _install(monkeypatch, Recorder({"print detail": "not enough permissions (9)\r\n"}))
    answer = _run(neighbors.mikrotik_list_discovered_neighbors(ctx))
    assert answer.startswith("Failed to list discovered neighbors") and "not enough permissions" in answer


# ---------------------------------------------------------------------------
# get_discovered_neighbor
# ---------------------------------------------------------------------------

def test_get_by_mac_in_any_case(ctx, monkeypatch):
    ex = _install(monkeypatch, Recorder({"print detail": ROW}))
    answer = _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier="3a:43:fa:55:04:65"))
    assert ex.commands == ['/ip neighbor print detail where mac-address="3A:43:FA:55:04:65"']
    assert answer.startswith("DISCOVERED NEIGHBOR DETAILS:")


def test_get_by_identity_is_exact_and_quoted(ctx, monkeypatch):
    ex = _install(monkeypatch, Recorder({"print detail": ROW}))
    _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier='R1 "lab" $1'))
    assert ex.commands == [r'/ip neighbor print detail where identity="R1 \"lab\" \$1"']


def test_get_by_internal_id_and_by_position(ctx, monkeypatch):
    ex = _install(monkeypatch, Recorder({"print detail": ROW, ":pick [/ip neighbor find] 1": "*A2\r\n"}))
    _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier="*FF"))
    _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier="1"))
    assert ex.commands[0] == "/ip neighbor print detail where .id=*FF"
    assert ex.commands[-1] == "/ip neighbor print detail where .id=*A2"


def test_get_by_a_number_that_is_a_name(ctx, monkeypatch):
    """A device called `12345` has no position 12345; it is looked up by identity instead of reported missing."""
    ex = _install(monkeypatch, Recorder({"print detail": ROW, ":pick": ""}))
    answer = _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier="12345"))
    assert ex.commands[-1] == '/ip neighbor print detail where identity="12345"'
    assert answer.startswith("DISCOVERED NEIGHBOR DETAILS:")


def test_get_not_found_and_refused(ctx, monkeypatch):
    _install(monkeypatch, Recorder({"print detail": ""}))
    assert "No discovered neighbor found matching: 'nobody'" in _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier="nobody"))
    _install(monkeypatch, Recorder({"print detail": "not enough permissions (9)"}))
    assert _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier="nobody")).startswith("Failed to get a discovered neighbor")
    ex = _install(monkeypatch, Recorder())
    assert _run(neighbors.mikrotik_get_discovered_neighbor(ctx, identifier="  ")).startswith("Failed to get a discovered neighbor")
    assert ex.commands == []


# ---------------------------------------------------------------------------
# get_neighbor_discovery_settings
# ---------------------------------------------------------------------------

def test_get_settings(ctx, monkeypatch):
    ex = _install(monkeypatch, Recorder({"discovery-settings print": SETTINGS_PRINT}))
    answer = _run(neighbors.mikrotik_get_neighbor_discovery_settings(ctx))
    assert ex.commands == ["/ip neighbor discovery-settings print"]
    assert answer.startswith("NEIGHBOR DISCOVERY SETTINGS:") and "mndp" in answer


@pytest.mark.parametrize("answer", ["", "not enough permissions (9)"])
def test_get_settings_failure_is_not_shown_as_settings(ctx, monkeypatch, answer):
    _install(monkeypatch, Recorder({"discovery-settings print": answer}))
    assert _run(neighbors.mikrotik_get_neighbor_discovery_settings(ctx)).startswith("Failed to retrieve neighbor discovery settings")


# ---------------------------------------------------------------------------
# update_neighbor_discovery_settings, against a router that stores what RouterOS stores
# ---------------------------------------------------------------------------

def _totime(text):
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    if ":" in text:
        h, m, s = (int(part) for part in text.split(":"))
        seconds = h * 3600 + m * 60 + s
    else:
        seconds = sum(int(n) * units[u or "s"] for n, u in re.findall(r"(\d+)([smhdw]?)", text))
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


class Router:
    """Keeps the discovery settings. `refuse` answers every set with that text; `swallow` prints nothing and changes nothing."""

    def __init__(self, refuse=None, swallow=False, read_answer=None):
        self.settings = {"discover-interface-list": "static", "discover-interval": "00:00:30", "protocol": "cdp;lldp;mndp",
                         "mode": "tx-and-rx", "lldp-med": "true"}
        self.refuse, self.swallow, self.read_answer = refuse, swallow, read_answer
        self.commands = []

    async def __call__(self, command, ctx, device=None, redact=None, **kwargs):
        self.commands.append(command)
        if " set " in command:
            if self.refuse:
                return self.refuse
            if not self.swallow:
                for key, value in re.findall(r'([a-z-]+)=("(?:[^"\\]|\\.)*"|\S+)', command.split(" set ", 1)[1]):
                    value = re.sub(r"\\(.)", r"\1", value[1:-1] if value.startswith('"') else value)
                    if key == "protocol":
                        value = ";".join(value.split(",")) if value else ""
                    elif key == "discover-interval":
                        value = _totime(value)
                    elif key == "lldp-med":
                        value = "true" if value == "yes" else "false"
                    self.settings[key] = value
            return ""
        if self.read_answer is not None:
            return self.read_answer
        lines = []
        for key in re.findall(r':put \("([a-z-]+)=" \. \[:tostr', command):
            lines.append(f"{key}={self.settings[key]}")
        for value in re.findall(r':put \("interval-wanted=" \. \[:totime "([^"]+)"\]', command):
            lines.append(f"interval-wanted={_totime(value)}")
        return "\r\n".join(lines) + "\r\n"


def _update(ctx, monkeypatch, router, **kwargs):
    _install(monkeypatch, router)
    return _run(neighbors.mikrotik_update_neighbor_discovery_settings(ctx, **kwargs))


def test_update_every_setting(ctx, monkeypatch):
    router = Router()
    answer = _update(ctx, monkeypatch, router, discover_interface_list="LAN", protocol="LLDP, mndp,lldp", mode="rx-only",
                     discover_interval="1m", lldp_med=False)
    assert answer == "Neighbor discovery settings updated successfully."
    assert router.commands[0] == ('/ip neighbor discovery-settings set discover-interface-list="LAN" protocol="lldp,mndp" '
                                  "mode=rx-only discover-interval=1m lldp-med=no")
    assert router.settings["protocol"] == "lldp;mndp" and router.settings["lldp-med"] == "false"


def test_update_with_a_list_name_that_has_a_space_and_a_quote(ctx, monkeypatch):
    router = Router()
    answer = _update(ctx, monkeypatch, router, discover_interface_list='my "lan" $1')
    assert answer == "Neighbor discovery settings updated successfully."
    assert router.commands[0] == r'/ip neighbor discovery-settings set discover-interface-list="my \"lan\" \$1"'


@pytest.mark.parametrize("protocol, stored", [("cdp,lldp,mndp", "cdp;lldp;mndp"), ("mndp,cdp", "mndp;cdp"), ("cdp", "cdp"), ("", "")])
def test_update_protocol_is_confirmed_whatever_the_order_and_count(ctx, monkeypatch, protocol, stored):
    """RouterOS prints the protocols one per line and `get` joins them with `;`; the old read-back could never find them."""
    router = Router()
    assert _update(ctx, monkeypatch, router, protocol=protocol) == "Neighbor discovery settings updated successfully."
    assert router.settings["protocol"] == stored


@pytest.mark.parametrize("interval", ["30s", "1m", "60", "00:00:20", "2h", "1d"])
def test_update_interval_is_confirmed_in_any_spelling(ctx, monkeypatch, interval):
    router = Router()
    assert _update(ctx, monkeypatch, router, discover_interval=interval) == "Neighbor discovery settings updated successfully."
    assert router.settings["discover-interval"] == _totime(interval)


def test_update_refuses_what_it_cannot_send(ctx, monkeypatch):
    for kwargs, text in [
        ({"protocol": "cdp,bogus"}, "unknown protocol 'bogus'"),
        ({"discover_interval": "never"}, "invalid discover_interval"),
        ({"discover_interface_list": " "}, "discover_interface_list is empty"),
    ]:
        router = Router()
        answer = _update(ctx, monkeypatch, router, **kwargs)
        assert answer.startswith("Failed to update neighbor discovery settings") and text in answer
        assert router.commands == []
    assert _update(ctx, monkeypatch, Router()) == "No discovery settings provided to update."


def test_update_reports_a_refusal(ctx, monkeypatch):
    router = Router(refuse="input does not match any value of discover-interface-list")
    answer = _update(ctx, monkeypatch, router, discover_interface_list="nosuch")
    assert answer.startswith("Failed to update neighbor discovery settings") and "does not match any value" in answer
    assert len(router.commands) == 1  # nothing is read back after a refusal


def test_update_that_changed_nothing_is_not_reported_as_done(ctx, monkeypatch):
    router = Router(swallow=True)
    answer = _update(ctx, monkeypatch, router, mode="rx-only")
    assert answer == "Failed to verify neighbor discovery settings update: mode is 'tx-and-rx', not 'rx-only'."


def test_update_that_changed_only_part(ctx, monkeypatch):
    router = Router()
    original = router.__call__

    async def only_the_mode(command, ctx, device=None, **kwargs):
        if " set " in command:
            command = command.replace(" protocol=\"lldp\"", "")
        return await original(command, ctx, device=device, **kwargs)

    answer = _update(ctx, monkeypatch, only_the_mode, protocol="lldp", mode="rx-only")
    assert answer == "Failed to verify neighbor discovery settings update: protocol is 'cdp;lldp;mndp', not 'lldp'."


@pytest.mark.parametrize("read_answer", ["", "not enough permissions (9)\r\n", "mode=rx-only\r\n"])
def test_update_read_back_that_is_missing_or_refused(ctx, monkeypatch, read_answer):
    router = Router(read_answer=read_answer)
    answer = _update(ctx, monkeypatch, router, mode="rx-only", lldp_med=True)
    assert answer.startswith("Failed to verify neighbor discovery settings update")
