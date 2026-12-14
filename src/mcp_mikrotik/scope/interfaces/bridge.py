import re
from typing import Annotated, Literal, Optional
from pydantic import Field
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from mcp.server.mcpserver import Context
from ...app import mcp, READ, WRITE, WRITE_IDEMPOTENT, DESTRUCTIVE, annotate

_VLAN = "/interface bridge vlan"
_PORT = "/interface bridge port"
_BRIDGE = "/interface bridge"
_ID_RE = re.compile(r"\*[0-9A-Fa-f]+")
_PRIORITY_RE = re.compile(r"^(?:0x[0-9a-fA-F]{1,4}|\d{1,5})$")
_DURATION_RE = re.compile(r"^\d+[smhdw]?$")
# A VLAN ID, a range, or a comma list of either: "10", "100-199", "10,20".
# Checked before the value reaches a where/find clause, where RouterOS would
# read anything after a space as a further condition.
_VLAN_IDS_RE = re.compile(r"\d{1,4}(?:-\d{1,4})?(?:,\d{1,4}(?:-\d{1,4})?)*")


def _bad_vlan_ids(value: str) -> Optional[str]:
    if _VLAN_IDS_RE.fullmatch(value):
        return None
    return (
        f"Error: invalid vlan_ids {value!r}: expected a VLAN ID, a range or a comma "
        'list of either, e.g. "10", "100-199", "10,20".'
    )


def _static(bridge: str, vlan_ids: str) -> str:
    # vlan-ids matches the stored list exactly: an entry holding "20,30" is
    # found by vlan-ids=20,30 and not by vlan-ids=20.
    return f'bridge="{ros_quoted(bridge)}" vlan-ids={vlan_ids} dynamic=no'


async def _count(menu: str, where: str, ctx: Context, device: Optional[str]) -> str:
    out = await execute_mikrotik_command(
        f"{menu} print count-only where {where}", ctx, device=device
    )
    return out.strip()


@mcp.tool(name="list_bridge_vlans", annotations=annotate(READ, "List Bridge VLANs"))
async def mikrotik_list_bridge_vlans(
    ctx: Context,
    bridge_filter: Optional[str] = None,
    vlan_ids_filter: Optional[str] = None,
    dynamic_only: bool = False,
    device: Optional[str] = None
) -> str:
    """Lists bridge VLAN table entries (tagged/untagged port membership per VLAN)."""
    if vlan_ids_filter and (error := _bad_vlan_ids(vlan_ids_filter)):
        return error

    await ctx.info(f"Listing bridge VLANs with filters: bridge={bridge_filter}, vlan_ids={vlan_ids_filter}")

    cmd = f"{_VLAN} print"

    filters = []
    if bridge_filter:
        filters.append(f'bridge="{ros_quoted(bridge_filter)}"')
    if vlan_ids_filter:
        filters.append(f"vlan-ids={vlan_ids_filter}")
    if dynamic_only:
        filters.append("dynamic=yes")

    if filters:
        cmd += " where " + " ".join(filters)

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or result.strip() == "" or result.strip() == "no such item":
        return "No bridge VLAN entries found matching the criteria."

    return f"BRIDGE VLAN ENTRIES:\n\n{result}"


@mcp.tool(name="add_bridge_vlan", annotations=annotate(WRITE, "Add Bridge VLAN"))
async def mikrotik_add_bridge_vlan(
    ctx: Context,
    bridge: str,
    vlan_ids: str,
    tagged: Optional[str] = None,
    untagged: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: bool = False,
    device: Optional[str] = None
) -> str:
    """Adds an entry to the bridge VLAN table defining tagged/untagged port membership.

    Notes:
        vlan_ids: single ID, comma list, or range e.g. "10", "10,20", "100-199"
        tagged: comma-separated ports carrying these VLANs tagged e.g. "ether1,ether2"
        untagged: comma-separated ports carrying these VLANs untagged
    """
    if error := _bad_vlan_ids(vlan_ids):
        return error

    await ctx.info(f"Adding bridge VLAN: bridge={bridge}, vlan_ids={vlan_ids}")

    cmd = f'{_VLAN} add bridge="{ros_quoted(bridge)}" vlan-ids={vlan_ids}'

    if tagged:
        cmd += f' tagged="{ros_quoted(tagged)}"'

    if untagged:
        cmd += f' untagged="{ros_quoted(untagged)}"'

    if comment:
        cmd += f' comment="{ros_quoted(comment)}"'

    if disabled:
        cmd += " disabled=yes"

    # :put echoes the new entry's *id. A refusal prints text instead, and not
    # every refusal says "failure:" -- a read-only account gets
    # "not enough permissions (9)", an unknown port "invalid value ...".
    result = await execute_mikrotik_command(f":put [{cmd}]", ctx, device=device)
    new_id = result.strip()
    if not _ID_RE.fullmatch(new_id):
        return f"Failed to add bridge VLAN entry: {new_id}"

    details = await execute_mikrotik_command(
        f"{_VLAN} print detail where .id={new_id}", ctx, device=device
    )
    return f"Bridge VLAN entry added successfully:\n\n{details}"


@mcp.tool(name="update_bridge_vlan", annotations=annotate(WRITE_IDEMPOTENT, "Update Bridge VLAN"))
async def mikrotik_update_bridge_vlan(
    ctx: Context,
    bridge: str,
    vlan_ids: str,
    new_vlan_ids: Optional[str] = None,
    tagged: Optional[str] = None,
    untagged: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: Optional[bool] = None,
    device: Optional[str] = None
) -> str:
    """Updates an existing bridge VLAN table entry.

    Notes:
        vlan_ids: must match the stored value exactly (it is a list property)
            e.g. an entry created with "100-199" is matched by "100-199", not "150"
        tagged/untagged: comma-separated port lists; pass "" to clear the list
        Dynamic (D-flag) entries auto-created from PVIDs cannot be updated.
        A change is confirmed on the device before success is reported.
    """
    for value in (vlan_ids, new_vlan_ids):
        if value and (error := _bad_vlan_ids(value)):
            return error

    await ctx.info(f"Updating bridge VLAN: bridge={bridge}, vlan_ids={vlan_ids}")

    # Port lists are not asserted afterwards: RouterOS may store them in its
    # own order, so an exact-match check could fail a change that landed.
    updates, assertions = [], []
    if new_vlan_ids:
        updates.append(f"vlan-ids={new_vlan_ids}")
    if tagged is not None:
        updates.append(f'tagged="{ros_quoted(tagged)}"')
    if untagged is not None:
        updates.append(f'untagged="{ros_quoted(untagged)}"')
    if comment is not None:
        updates.append(f'comment="{ros_quoted(comment)}"')
        if comment:
            assertions.append(f'comment="{ros_quoted(comment)}"')
    if disabled is not None:
        state = "yes" if disabled else "no"
        updates.append(f"disabled={state}")
        assertions.append(f"disabled={state}")

    if not updates:
        return "No updates specified."

    where = _static(bridge, vlan_ids)
    # A set through a [find] that matches nothing succeeds silently.
    if await _count(_VLAN, where, ctx, device) == "0":
        return (
            f"Bridge VLAN entry bridge={bridge} vlan-ids={vlan_ids} not found "
            "(dynamic entries cannot be updated)."
        )

    result = await execute_mikrotik_command(
        f"{_VLAN} set [find {where}] " + " ".join(updates), ctx, device=device
    )

    # A successful set prints nothing; any output is the device refusing it.
    if result.strip():
        return f"Failed to update bridge VLAN entry: {result.strip()}"

    lookup = _static(bridge, new_vlan_ids or vlan_ids)
    if await _count(_VLAN, " ".join([lookup, *assertions]), ctx, device) == "0":
        return (
            "Failed to update bridge VLAN entry: the device reported no error but the "
            f"change is not present on bridge={bridge} vlan-ids={new_vlan_ids or vlan_ids}."
        )

    details = await execute_mikrotik_command(
        f"{_VLAN} print detail where {lookup}", ctx, device=device
    )
    return f"Bridge VLAN entry updated successfully:\n\n{details}"


@mcp.tool(name="remove_bridge_vlan", annotations=annotate(DESTRUCTIVE, "Remove Bridge VLAN"))
async def mikrotik_remove_bridge_vlan(
    ctx: Context,
    bridge: str,
    vlan_ids: str,
    device: Optional[str] = None
) -> str:
    """Removes an entry from the bridge VLAN table.

    Notes:
        vlan_ids: must match the stored value exactly (it is a list property)
    """
    if error := _bad_vlan_ids(vlan_ids):
        return error

    await ctx.info(f"Removing bridge VLAN: bridge={bridge}, vlan_ids={vlan_ids}")

    where = _static(bridge, vlan_ids)
    if await _count(_VLAN, where, ctx, device) == "0":
        return f"Bridge VLAN entry bridge={bridge} vlan-ids={vlan_ids} not found (dynamic entries cannot be removed)."

    result = await execute_mikrotik_command(f"{_VLAN} remove [find {where}]", ctx, device=device)

    if result.strip():
        return f"Failed to remove bridge VLAN entry: {result.strip()}"

    if await _count(_VLAN, where, ctx, device) != "0":
        return (
            "Failed to remove bridge VLAN entry: the device reported no error but "
            f"bridge={bridge} vlan-ids={vlan_ids} is still present."
        )

    return f"Bridge VLAN entry bridge={bridge} vlan-ids={vlan_ids} removed successfully."


@mcp.tool(name="list_bridges", annotations=annotate(READ, "List Bridges"))
async def mikrotik_list_bridges(
    ctx: Context,
    name_filter: Optional[str] = None,
    device: Optional[str] = None
) -> str:
    """Lists bridge interfaces and their STP/RSTP and VLAN filtering settings."""
    await ctx.info(f"Listing bridges with filter: name={name_filter}")

    cmd = f"{_BRIDGE} print detail"
    if name_filter:
        cmd += f' where name="{ros_quoted(name_filter)}"'

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or "name=" not in result:
        return "No bridges found matching the criteria."

    return f"BRIDGES:\n\n{result}"


@mcp.tool(name="update_bridge", annotations=annotate(WRITE_IDEMPOTENT, "Update Bridge"))
async def mikrotik_update_bridge(
    ctx: Context,
    name: str,
    protocol_mode: Optional[Literal["none", "stp", "rstp", "mstp"]] = None,
    priority: Optional[str] = None,
    vlan_filtering: Optional[bool] = None,
    igmp_snooping: Optional[bool] = None,
    dhcp_snooping: Optional[bool] = None,
    fast_forward: Optional[bool] = None,
    forward_delay: Optional[str] = None,
    max_message_age: Optional[str] = None,
    port_cost_mode: Optional[Literal["short", "long"]] = None,
    comment: Optional[str] = None,
    disabled: Optional[bool] = None,
    device: Optional[str] = None
) -> str:
    """Updates STP/RSTP, VLAN filtering and snooping settings on an existing bridge.

    Notes:
        priority: hex or decimal bridge priority e.g. "0x1000" or "4096"
        A change is confirmed on the device before success is reported.
    """
    await ctx.info(f"Updating bridge: name={name}")

    if priority is not None and not _PRIORITY_RE.fullmatch(priority):
        return f"Failed to update bridge: invalid priority {priority!r}."
    if forward_delay is not None and not _DURATION_RE.fullmatch(forward_delay):
        return f"Failed to update bridge: invalid forward_delay {forward_delay!r}."
    if max_message_age is not None and not _DURATION_RE.fullmatch(max_message_age):
        return f"Failed to update bridge: invalid max_message_age {max_message_age!r}."

    updates = []
    checks = []
    if protocol_mode:
        updates.append(f"protocol-mode={protocol_mode}")
        checks.append(f"protocol-mode={protocol_mode}")
    if priority is not None:
        updates.append(f"priority={priority}")
    if vlan_filtering is not None:
        val = "yes" if vlan_filtering else "no"
        updates.append(f"vlan-filtering={val}")
        checks.append(f"vlan-filtering={val}")
    if igmp_snooping is not None:
        val = "yes" if igmp_snooping else "no"
        updates.append(f"igmp-snooping={val}")
        checks.append(f"igmp-snooping={val}")
    if dhcp_snooping is not None:
        val = "yes" if dhcp_snooping else "no"
        updates.append(f"dhcp-snooping={val}")
        checks.append(f"dhcp-snooping={val}")
    if fast_forward is not None:
        val = "yes" if fast_forward else "no"
        updates.append(f"fast-forward={val}")
        checks.append(f"fast-forward={val}")
    if forward_delay is not None:
        updates.append(f"forward-delay={forward_delay}")
    if max_message_age is not None:
        updates.append(f"max-message-age={max_message_age}")
    if port_cost_mode:
        updates.append(f"port-cost-mode={port_cost_mode}")
        # RouterOS 7.24 matches port-cost-mode in a where clause only when the value is quoted
        checks.append(f'port-cost-mode="{port_cost_mode}"')
    if comment is not None:
        updates.append(f'comment="{ros_quoted(comment)}"')
    if disabled is not None:
        val = "yes" if disabled else "no"
        updates.append(f"disabled={val}")
        checks.append(f"disabled={val}")

    if not updates:
        return "No updates specified."

    where = f'name="{ros_quoted(name)}"'
    if await _count(_BRIDGE, where, ctx, device) == "0":
        return f"Bridge '{name}' not found."

    result = await execute_mikrotik_command(
        f"{_BRIDGE} set [find {where}] " + " ".join(updates), ctx, device=device
    )
    if result.strip():
        return f"Failed to update bridge: {result.strip()}"

    if checks and await _count(_BRIDGE, " ".join([where, *checks]), ctx, device) == "0":
        return (
            "Failed to update bridge: the device reported no error but the new "
            f"values are not present on '{name}'."
        )

    details = await execute_mikrotik_command(f"{_BRIDGE} print detail where {where}", ctx, device=device)
    return f"Bridge updated successfully:\n\n{details}"


@mcp.tool(name="list_bridge_ports", annotations=annotate(READ, "List Bridge Ports"))
async def mikrotik_list_bridge_ports(
    ctx: Context,
    bridge_filter: Optional[str] = None,
    interface_filter: Optional[str] = None,
    device: Optional[str] = None
) -> str:
    """Lists bridge ports on the MikroTik device, including each port's PVID."""
    await ctx.info(f"Listing bridge ports with filters: bridge={bridge_filter}, interface={interface_filter}")

    cmd = f"{_PORT} print"

    filters = []
    if bridge_filter:
        filters.append(f'bridge="{ros_quoted(bridge_filter)}"')
    if interface_filter:
        filters.append(f'interface="{ros_quoted(interface_filter)}"')

    if filters:
        cmd += " where " + " ".join(filters)

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or result.strip() == "" or result.strip() == "no such item":
        return "No bridge ports found matching the criteria."

    return f"BRIDGE PORTS:\n\n{result}"


@mcp.tool(name="update_bridge_port", annotations=annotate(WRITE_IDEMPOTENT, "Update Bridge Port"))
async def mikrotik_update_bridge_port(
    ctx: Context,
    interface: str,
    pvid: Optional[Annotated[int, Field(ge=1, le=4094)]] = None,
    frame_types: Optional[Literal["admit-all", "admit-only-untagged-and-priority-tagged", "admit-only-vlan-tagged"]] = None,
    ingress_filtering: Optional[bool] = None,
    path_cost: Optional[Annotated[int, Field(ge=1, le=200000000)]] = None,
    internal_path_cost: Optional[Annotated[int, Field(ge=1, le=200000000)]] = None,
    edge: Optional[Literal["auto", "no", "no-discover", "yes", "yes-discover"]] = None,
    point_to_point: Optional[Literal["auto", "no", "yes"]] = None,
    restricted_tcn: Optional[bool] = None,
    bpdu_guard: Optional[bool] = None,
    trusted: Optional[bool] = None,
    device: Optional[str] = None
) -> str:
    """Updates per-port VLAN, STP/RSTP and DHCP snooping settings on a bridge port.

    Notes:
        trusted: DHCP snooping trust, DHCP server replies received on this port are
            forwarded; only acts when the bridge has dhcp-snooping=yes
        interface: the port's interface name e.g. "ether2"; an interface can only
            belong to one bridge, so it uniquely identifies the bridge port
        pvid: VLAN ID assigned to untagged ingress traffic on this port
        A change is confirmed on the device before success is reported.
    """
    await ctx.info(f"Updating bridge port: interface={interface}")

    updates = []
    if pvid is not None:
        updates.append(f"pvid={pvid}")
    if frame_types:
        updates.append(f"frame-types={frame_types}")
    if ingress_filtering is not None:
        updates.append(f'ingress-filtering={"yes" if ingress_filtering else "no"}')
    if path_cost is not None:
        updates.append(f"path-cost={path_cost}")
    if internal_path_cost is not None:
        updates.append(f"internal-path-cost={internal_path_cost}")
    if edge:
        updates.append(f"edge={edge}")
    if point_to_point:
        updates.append(f"point-to-point={point_to_point}")
    if restricted_tcn is not None:
        updates.append(f'restricted-tcn={"yes" if restricted_tcn else "no"}')
    if bpdu_guard is not None:
        updates.append(f'bpdu-guard={"yes" if bpdu_guard else "no"}')
    if trusted is not None:
        updates.append(f'trusted={"yes" if trusted else "no"}')

    if not updates:
        return "No updates specified."

    where = f'interface="{ros_quoted(interface)}"'
    # A set through a [find] that matches nothing succeeds silently.
    if await _count(_PORT, where, ctx, device) == "0":
        return f"Bridge port for interface '{interface}' not found."

    result = await execute_mikrotik_command(
        f"{_PORT} set [find {where}] " + " ".join(updates), ctx, device=device
    )

    # A successful set prints nothing; any output is the device refusing it.
    if result.strip():
        return f"Failed to update bridge port: {result.strip()}"

    # Every field here is a scalar, so all of them can be asserted.
    if await _count(_PORT, " ".join([where, *updates]), ctx, device) == "0":
        return (
            "Failed to update bridge port: the device reported no error but the new "
            f"values are not present on '{interface}'."
        )

    details = await execute_mikrotik_command(f"{_PORT} print detail where {where}", ctx, device=device)
    return f"Bridge port updated successfully:\n\n{details}"
