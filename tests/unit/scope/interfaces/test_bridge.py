"""Unit tests for the bridge VLAN table and bridge-port PVID tools (issue #105).

RouterOS prints nothing for a successful set/remove and a set through a
[find] that matches nothing is silent too, so every write here is confirmed
rather than assumed. These tests pin that behaviour, observed on 7.21.4.
"""

import asyncio

import pytest

from tests.conftest import FakeExecutor


def _run(coro):
    return asyncio.run(coro)


def _patch(monkeypatch, fn):
    from mcp_mikrotik.scope.interfaces import bridge

    monkeypatch.setattr(bridge, "execute_mikrotik_command", fn, raising=True)
    return bridge


def _scripted(count="1", on_write="", on_put="*4", after_count=None):
    """An executor whose answers depend on the kind of command.

    count:       what `print count-only` returns before the write
    after_count: what it returns once a write has been sent (defaults to count)
    on_write:    output of set/remove (empty means success)
    on_put:      output of `:put [add ...]` (the new *id on success)
    """
    sent = []
    wrote = []

    async def run(command, _ctx, device=None):
        sent.append(command)
        if command.startswith(":put"):
            return on_put
        if "count-only" in command:
            return after_count if (wrote and after_count is not None) else count
        if " set " in command or " remove " in command:
            wrote.append(command)
            return on_write
        return "Flags: X - disabled, D - dynamic\n 0 bridge=br1 vlan-ids=10"

    run.sent = sent
    return run


# ---------------------------------------------------------------------------
# vlan_ids validation: the value lands in where/find clauses
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["10", "4094", "20,30", "100-199", "10,20,100-199"])
def test_valid_vlan_ids_are_accepted(ctx, monkeypatch, value):
    fake = FakeExecutor()
    b = _patch(monkeypatch, fake)

    _run(b.mikrotik_list_bridge_vlans(ctx, vlan_ids_filter=value))
    assert f"vlan-ids={value}" in fake.commands[0]


@pytest.mark.parametrize("value", ["10 disabled=no", "10;", "ten", "10,", "-5", "12345", ""])
def test_malformed_vlan_ids_never_reach_the_device(ctx, monkeypatch, value):
    """Unchecked, "10 disabled=no" widened a remove's [find] to another entry."""
    fake = FakeExecutor()
    b = _patch(monkeypatch, fake)

    out = _run(b.mikrotik_remove_bridge_vlan(ctx, bridge="br1", vlan_ids=value))
    assert out.startswith("Error: invalid vlan_ids")
    assert fake.commands == []


def test_new_vlan_ids_is_validated_too(ctx, monkeypatch):
    fake = FakeExecutor()
    b = _patch(monkeypatch, fake)

    out = _run(b.mikrotik_update_bridge_vlan(ctx, bridge="br1", vlan_ids="10", new_vlan_ids="11 x=1"))
    assert out.startswith("Error: invalid vlan_ids")
    assert fake.commands == []


# ---------------------------------------------------------------------------
# add_bridge_vlan
# ---------------------------------------------------------------------------

def test_add_echoes_the_new_id_and_prints_that_entry(ctx, monkeypatch):
    run = _scripted(on_put="*1F")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_add_bridge_vlan(ctx, bridge="br1", vlan_ids="10", tagged="ether2,ether3"))
    assert run.sent[0] == ':put [/interface bridge vlan add bridge="br1" vlan-ids=10 tagged="ether2,ether3"]'
    assert run.sent[1] == "/interface bridge vlan print detail where .id=*1F"
    assert out.startswith("Bridge VLAN entry added successfully")


@pytest.mark.parametrize("refusal", [
    "not enough permissions (9) (/interface/bridge/vlan/add; line 1)",
    "failure: vlan already added (/interface/bridge/vlan/add; line 1)",
    "invalid value for argument interface",
])
def test_add_reports_any_refusal(ctx, monkeypatch, refusal):
    run = _scripted(on_put=refusal)
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_add_bridge_vlan(ctx, bridge="br1", vlan_ids="10", tagged="ether2"))
    assert out == f"Failed to add bridge VLAN entry: {refusal}"
    assert len(run.sent) == 1


# ---------------------------------------------------------------------------
# update_bridge_vlan
# ---------------------------------------------------------------------------

def test_update_of_a_missing_entry_is_not_found_and_sends_no_set(ctx, monkeypatch):
    """A set through a [find] that matches nothing is silent on RouterOS."""
    run = _scripted(count="0")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_vlan(ctx, bridge="br1", vlan_ids="77", comment="x"))
    assert "not found" in out
    assert not any(" set " in c for c in run.sent)


def test_update_reports_a_refusal(ctx, monkeypatch):
    run = _scripted(on_write="not enough permissions (9)")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_vlan(ctx, bridge="br1", vlan_ids="10", disabled=True))
    assert out == "Failed to update bridge VLAN entry: not enough permissions (9)"


def test_update_rejects_a_silent_no_op(ctx, monkeypatch):
    run = _scripted(count="1", after_count="0")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_vlan(ctx, bridge="br1", vlan_ids="10", comment="AFTER"))
    assert out.startswith("Failed to update bridge VLAN entry: the device reported no error")


def test_update_asserts_scalars_and_the_new_vlan_ids(ctx, monkeypatch):
    run = _scripted()
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_vlan(
        ctx, bridge="br1", vlan_ids="100-199", new_vlan_ids="200-299",
        comment="range", disabled=False, tagged="ether2"))
    assert out.startswith("Bridge VLAN entry updated successfully")
    set_cmd = next(c for c in run.sent if " set " in c)
    assert set_cmd == (
        '/interface bridge vlan set [find bridge="br1" vlan-ids=100-199 dynamic=no] '
        'vlan-ids=200-299 tagged="ether2" comment="range" disabled=no'
    )
    check = [c for c in run.sent if "count-only" in c][-1]
    assert 'vlan-ids=200-299 dynamic=no comment="range" disabled=no' in check
    # port lists are not asserted: RouterOS may reorder them
    assert "tagged" not in check


def test_clearing_a_port_list_sends_an_empty_quoted_value(ctx, monkeypatch):
    """Unquoted, `tagged=` left the list as it was while reporting success."""
    run = _scripted()
    b = _patch(monkeypatch, run)

    _run(b.mikrotik_update_bridge_vlan(ctx, bridge="br1", vlan_ids="10", tagged=""))
    assert next(c for c in run.sent if " set " in c).endswith(' tagged=""')


def test_update_with_nothing_to_change_touches_nothing(ctx, monkeypatch):
    run = _scripted()
    b = _patch(monkeypatch, run)

    assert _run(b.mikrotik_update_bridge_vlan(ctx, bridge="br1", vlan_ids="10")) == "No updates specified."
    assert run.sent == []


# ---------------------------------------------------------------------------
# remove_bridge_vlan
# ---------------------------------------------------------------------------

def test_remove_reports_a_refusal(ctx, monkeypatch):
    run = _scripted(on_write="not enough permissions (9)")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_remove_bridge_vlan(ctx, bridge="br1", vlan_ids="10"))
    assert out == "Failed to remove bridge VLAN entry: not enough permissions (9)"


def test_remove_confirms_the_entry_is_gone(ctx, monkeypatch):
    run = _scripted(count="1", after_count="1")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_remove_bridge_vlan(ctx, bridge="br1", vlan_ids="10"))
    assert out.startswith("Failed to remove bridge VLAN entry: the device reported no error")


def test_remove_success(ctx, monkeypatch):
    run = _scripted(count="1", after_count="0")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_remove_bridge_vlan(ctx, bridge="br1", vlan_ids="20,30"))
    assert out == "Bridge VLAN entry bridge=br1 vlan-ids=20,30 removed successfully."
    assert '/interface bridge vlan remove [find bridge="br1" vlan-ids=20,30 dynamic=no]' in run.sent


# ---------------------------------------------------------------------------
# update_bridge_port
# ---------------------------------------------------------------------------

def test_port_update_of_a_missing_interface_sends_no_set(ctx, monkeypatch):
    run = _scripted(count="0")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_port(ctx, interface="ghost", pvid=20))
    assert out == "Bridge port for interface 'ghost' not found."
    assert not any(" set " in c for c in run.sent)


def test_port_update_reports_a_refusal(ctx, monkeypatch):
    run = _scripted(on_write="not enough permissions (9)")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_port(ctx, interface="ether2", pvid=30))
    assert out == "Failed to update bridge port: not enough permissions (9)"


def test_port_update_asserts_every_field(ctx, monkeypatch):
    run = _scripted()
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_port(
        ctx, interface="ether2", pvid=10, frame_types="admit-only-vlan-tagged", ingress_filtering=True))
    assert out.startswith("Bridge port updated successfully")
    check = [c for c in run.sent if "count-only" in c][-1]
    assert check == (
        '/interface bridge port print count-only where interface="ether2" '
        "pvid=10 frame-types=admit-only-vlan-tagged ingress-filtering=yes"
    )


def test_port_update_rejects_a_silent_no_op(ctx, monkeypatch):
    run = _scripted(count="1", after_count="0")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_port(ctx, interface="ether2", pvid=10))
    assert out.startswith("Failed to update bridge port: the device reported no error")


def test_port_update_rstp_parameters(ctx, monkeypatch):
    run = _scripted()
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge_port(
        ctx,
        interface="ether1",
        path_cost=500,
        internal_path_cost=500,
        edge="no",
        point_to_point="auto",
        restricted_tcn=True,
        bpdu_guard=False,
        trusted=False,
    ))
    assert out.startswith("Bridge port updated successfully")
    set_cmd = [c for c in run.sent if " set " in c][0]
    assert set_cmd == (
        '/interface bridge port set [find interface="ether1"] '
        "path-cost=500 internal-path-cost=500 edge=no point-to-point=auto "
        "restricted-tcn=yes bpdu-guard=no trusted=no"
    )
    check = [c for c in run.sent if "count-only" in c][-1]
    assert check == (
        '/interface bridge port print count-only where interface="ether1" '
        "path-cost=500 internal-path-cost=500 edge=no point-to-point=auto "
        "restricted-tcn=yes bpdu-guard=no trusted=no"
    )


# ---------------------------------------------------------------------------
# list_bridges & update_bridge
# ---------------------------------------------------------------------------

def test_list_bridges_empty_legend_is_reported_as_no_bridges(ctx, monkeypatch):
    sent = []

    async def fake(command, _ctx, device=None):
        sent.append(command)
        return "Flags: R - RUNNING"

    b = _patch(monkeypatch, fake)

    out = _run(b.mikrotik_list_bridges(ctx))
    assert out == "No bridges found matching the criteria."
    assert sent == ["/interface bridge print detail"]


def test_list_bridges_filters_by_name(ctx, monkeypatch):
    sent = []

    async def fake(command, _ctx, device=None):
        sent.append(command)
        return '0 R name="bridge1" protocol-mode=rstp'

    b = _patch(monkeypatch, fake)

    out = _run(b.mikrotik_list_bridges(ctx, name_filter="bridge1"))
    assert out.startswith("BRIDGES:")
    assert 'name="bridge1"' in out
    assert sent == ['/interface bridge print detail where name="bridge1"']


def test_update_bridge_missing_sends_no_set(ctx, monkeypatch):
    run = _scripted(count="0")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge(ctx, name="ghost", protocol_mode="rstp"))
    assert out == "Bridge 'ghost' not found."
    assert not any(" set " in c for c in run.sent)


def test_update_bridge_reports_refusal(ctx, monkeypatch):
    run = _scripted(on_write="not enough permissions (9)")
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge(ctx, name="bridge1", priority="0x1000"))
    assert out == "Failed to update bridge: not enough permissions (9)"


def test_update_bridge_rejects_invalid_priority_and_duration(ctx, monkeypatch):
    run = _scripted()
    b = _patch(monkeypatch, run)

    assert "invalid priority" in _run(b.mikrotik_update_bridge(ctx, name="bridge1", priority="0x1000; /quit"))
    assert "invalid forward_delay" in _run(b.mikrotik_update_bridge(ctx, name="bridge1", forward_delay="15s;"))
    assert not run.sent


def test_update_bridge_success_and_silent_no_op(ctx, monkeypatch):
    run = _scripted()
    b = _patch(monkeypatch, run)

    out = _run(b.mikrotik_update_bridge(
        ctx,
        name="bridge1",
        protocol_mode="rstp",
        priority="0x1000",
        vlan_filtering=True,
        dhcp_snooping=True,
        port_cost_mode="short",
    ))
    assert out.startswith("Bridge updated successfully")
    assert '/interface bridge set [find name="bridge1"] protocol-mode=rstp priority=0x1000 vlan-filtering=yes dhcp-snooping=yes port-cost-mode=short' in run.sent

    # unquoted, RouterOS 7.24 counts 0 and the tool reports a change that landed as failed
    assert any("count-only" in c and 'port-cost-mode="short"' in c for c in run.sent)

    run2 = _scripted(count="1", after_count="0")
    b2 = _patch(monkeypatch, run2)
    out2 = _run(b2.mikrotik_update_bridge(ctx, name="bridge1", protocol_mode="rstp"))
    assert out2.startswith("Failed to update bridge: the device reported no error")


# ---------------------------------------------------------------------------
# list_bridge_ports (had no test of its own)
# ---------------------------------------------------------------------------

def test_list_bridge_ports_without_filters(ctx, monkeypatch):
    fake = _scripted()
    b = _patch(monkeypatch, fake)

    out = _run(b.mikrotik_list_bridge_ports(ctx))
    assert fake.sent == ["/interface bridge port print"]
    assert out.startswith("BRIDGE PORTS:")


def test_list_bridge_ports_filters_by_bridge_and_interface(ctx, monkeypatch):
    fake = _scripted()
    b = _patch(monkeypatch, fake)

    _run(b.mikrotik_list_bridge_ports(ctx, bridge_filter="br1", interface_filter="ether2"))
    assert fake.sent == ['/interface bridge port print where bridge="br1" interface="ether2"']


@pytest.mark.parametrize("reply", ["", "   ", "no such item"])
def test_list_bridge_ports_reports_when_nothing_matches(ctx, monkeypatch, reply):
    async def empty(command, _ctx, device=None):
        return reply

    b = _patch(monkeypatch, empty)
    out = _run(b.mikrotik_list_bridge_ports(ctx, interface_filter="nope"))
    assert out == "No bridge ports found matching the criteria."


# ---------------------------------------------------------------------------
# Free text and names reach RouterOS as data, never as syntax
# ---------------------------------------------------------------------------

BS = chr(92)  # one backslash, written this way so the tests do not depend on how a backslash is escaped here
EVIL = 'x" ; :log info INJECTED ; "'


def _outside_quotes(command):
    """What RouterOS would read as commands: the text outside double-quoted strings."""
    outside, quoted, i = [], False, 0
    while i < len(command):
        char = command[i]
        if quoted and char == BS:
            i += 2  # the escaped character belongs to the string
            continue
        if char == '"':
            quoted = not quoted
        elif not quoted:
            outside.append(char)
        i += 1
    return "".join(outside)


INJECTION_CASES = [
    ("mikrotik_list_bridge_vlans", {"bridge_filter": EVIL}),
    ("mikrotik_list_bridge_ports", {"bridge_filter": EVIL}),
    ("mikrotik_list_bridge_ports", {"interface_filter": EVIL}),
    ("mikrotik_add_bridge_vlan", {"bridge": EVIL, "vlan_ids": "10"}),
    ("mikrotik_add_bridge_vlan", {"bridge": "br1", "vlan_ids": "10", "tagged": EVIL}),
    ("mikrotik_add_bridge_vlan", {"bridge": "br1", "vlan_ids": "10", "untagged": EVIL}),
    ("mikrotik_add_bridge_vlan", {"bridge": "br1", "vlan_ids": "10", "comment": EVIL}),
    ("mikrotik_update_bridge_vlan", {"bridge": EVIL, "vlan_ids": "10", "comment": "c"}),
    ("mikrotik_update_bridge_vlan", {"bridge": "br1", "vlan_ids": "10", "tagged": EVIL}),
    ("mikrotik_update_bridge_vlan", {"bridge": "br1", "vlan_ids": "10", "untagged": EVIL}),
    ("mikrotik_update_bridge_vlan", {"bridge": "br1", "vlan_ids": "10", "comment": EVIL}),
    ("mikrotik_remove_bridge_vlan", {"bridge": EVIL, "vlan_ids": "10"}),
    ("mikrotik_update_bridge_port", {"interface": EVIL, "pvid": 5}),
]


@pytest.mark.parametrize("tool,kwargs", INJECTION_CASES, ids=[f"{t}-{'-'.join(k)}" for t, k in INJECTION_CASES])
def test_a_value_cannot_close_its_quotes_and_run_a_second_command(ctx, monkeypatch, tool, kwargs):
    """The two list tools are read-only: a filter that ran a second command would get round --read-only."""
    fake = _scripted()
    b = _patch(monkeypatch, fake)

    _run(getattr(b, tool)(ctx, **kwargs))

    assert fake.sent, "the tool sent nothing, so the test proves nothing"
    for command in fake.sent:
        assert "INJECTED" not in _outside_quotes(command), command


def test_a_comment_with_quotes_dollar_and_backslash_is_escaped(ctx, monkeypatch):
    fake = _scripted()
    b = _patch(monkeypatch, fake)

    _run(b.mikrotik_add_bridge_vlan(ctx, bridge="br1", vlan_ids="10", comment=f'say "hi" $5 {BS}b'))

    add = next(c for c in fake.sent if c.startswith(":put"))
    assert f'comment="say {BS}"hi{BS}" {BS}$5 {BS}{BS}b"' in add


def test_the_comment_check_after_an_update_uses_the_same_escaping(ctx, monkeypatch):
    fake = _scripted()
    b = _patch(monkeypatch, fake)

    _run(b.mikrotik_update_bridge_vlan(ctx, bridge="br1", vlan_ids="10", comment='a "b" $c'))

    expected = f'comment="a {BS}"b{BS}" {BS}$c"'
    set_cmd = next(c for c in fake.sent if " set " in c)
    check = [c for c in fake.sent if "count-only" in c][-1]
    assert expected in set_cmd
    assert expected in check
