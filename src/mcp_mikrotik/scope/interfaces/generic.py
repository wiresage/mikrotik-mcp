import re
from typing import Literal, Optional
from ...connector import execute_mikrotik_command
from ...security import V, validate_field
from mcp.server.mcpserver import Context
from ...app import mcp, READ, WRITE_IDEMPOTENT, annotate
from .._shared.quoting import ros_quoted
from .._shared.selectors import has_item_rows
from .._shared.results import refused, is_missing

# Both monitor commands answer with "key: value" lines that start with the name;
# anything else is the router refusing, not data.
_MONITOR_OUTPUT = re.compile(r"^\s*name:", re.MULTILINE)
# print stats lays its counters out for 80 columns and drops what does not fit.
_STATS_WIDTH = 250


@mcp.tool(name="list_interfaces", annotations=annotate(READ, "List Interfaces"))
async def mikrotik_list_interfaces(
    ctx: Context,
    type_filter: Optional[Literal[
        "ether", "wg", "bridge", "vlan", "pppoe-out", "pppoe-server",
        "wifi", "wireless", "lte", "loopback", "sfp", "sfp-sfpplus"
    ]] = None,
    name_filter: Optional[str] = None,
    running_only: bool = False,
    disabled_only: bool = False,
    stats: bool = False,
    device: Optional[str] = None,
) -> str:
    """Lists all interfaces on the MikroTik device with optional filtering and cumulative statistics.

    Notes:
        type_filter: RouterOS interface type e.g. "ether", "bridge", "vlan", "wg", "pppoe-out", "wifi", "lte", "loopback"
        name_filter: partial name match e.g. "ether" matches ether1, ether2 …
        stats: when True, prints cumulative byte and packet counters (RX-BYTE, TX-BYTE, RX-PACKET, TX-PACKET)
    """
    validate_field(name_filter, V.INTERFACE_NAME, "name_filter")
    await ctx.info("Listing all interfaces")

    cmd = "/interface print stats" if stats else "/interface print"

    filters = []
    if type_filter:
        filters.append(f'type="{ros_quoted(type_filter)}"')
    if name_filter:
        filters.append(f'name~"{ros_quoted(name_filter)}"')
    if running_only:
        filters.append("running=yes")
    if disabled_only:
        filters.append("disabled=yes")

    if filters:
        cmd += " where " + " ".join(filters)

    extra = {"terminal_width": _STATS_WIDTH} if stats else {}
    result = await execute_mikrotik_command(cmd, ctx, device=device, **extra)

    if not result or result.strip() == "":
        return "No interfaces found matching the criteria."

    return f"INTERFACES:\n\n{result}"


@mcp.tool(name="get_interface", annotations=annotate(READ, "Get Interface"))
async def mikrotik_get_interface(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Gets detailed information about a specific interface by name.

    Notes:
        name: exact interface name e.g. "ether1", "bridge", "pppoe-out1", "wg0"
    """
    validate_field(name, V.INTERFACE_NAME, "name")
    await ctx.info(f"Getting interface details: name={name}")

    cmd = f'/interface print detail where name="{ros_quoted(name)}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not has_item_rows(result):
        return f"Interface '{name}' not found."

    return f"INTERFACE DETAILS:\n\n{result}"


@mcp.tool(name="monitor_interface_traffic", annotations=annotate(READ, "Monitor Interface Traffic"))
async def mikrotik_monitor_interface_traffic(
    ctx: Context,
    name: str,
    device: Optional[str] = None,
) -> str:
    """Takes a single snapshot of real-time traffic statistics (bps, pps, drops, errors) on an interface."""
    await ctx.info(f"Measuring traffic snapshot on interface: name={name}")

    # interface="..." also takes a unique prefix of a name and would answer for another interface.
    cmd = f'/interface monitor-traffic [find name="{ros_quoted(name)}"] once'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result.strip():
        return f"Interface '{name}' not found."
    if not _MONITOR_OUTPUT.search(result):
        return f"Failed to monitor interface '{name}': {result.strip()}"

    return f"INTERFACE TRAFFIC ({name}):\n\n{result}"


@mcp.tool(name="monitor_ethernet_interface", annotations=annotate(READ, "Monitor Ethernet Interface"))
async def mikrotik_monitor_ethernet_interface(
    ctx: Context,
    name: str,
    device: Optional[str] = None,
) -> str:
    """Monitors the physical Ethernet port link status, negotiated speed, duplex mode, and capabilities."""
    await ctx.info(f"Monitoring physical Ethernet link status: name={name}")

    cmd = f'/interface ethernet monitor [find name="{ros_quoted(name)}"] once'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    # A find that matches no Ethernet port prints nothing at all.
    if not result.strip():
        return f"Ethernet interface '{name}' not found."
    if not _MONITOR_OUTPUT.search(result):
        return f"Failed to monitor Ethernet interface '{name}': {result.strip()}"

    return f"ETHERNET INTERFACE MONITOR ({name}):\n\n{result}"


@mcp.tool(name="enable_interface", annotations=annotate(WRITE_IDEMPOTENT, "Enable Interface"))
async def mikrotik_enable_interface(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Enables an interface on the MikroTik device.

    Notes:
        name: exact interface name e.g. "ether1", "bridge", "pppoe-out1"
    """
    validate_field(name, V.INTERFACE_NAME, "name")
    await ctx.info(f"Enabling interface: name={name}")
    if await is_missing("/interface", f'name="{ros_quoted(name)}"', ctx, device, execute_mikrotik_command):
        return f"Interface '{name}' not found."

    cmd = f'/interface enable [find name="{ros_quoted(name)}"]'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to enable interface '{name}': {result.strip()}"

    # Verify the change
    check_cmd = f'/interface print detail where name="{ros_quoted(name)}"'
    details = await execute_mikrotik_command(check_cmd, ctx, device=device)

    if not details.strip():
        return f"Interface '{name}' not found."

    return f"Interface '{name}' enabled successfully:\n\n{details}"


@mcp.tool(name="disable_interface", annotations=annotate(WRITE_IDEMPOTENT, "Disable Interface"))
async def mikrotik_disable_interface(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Disables an interface on the MikroTik device.

    Notes:
        name: exact interface name e.g. "ether1", "bridge", "pppoe-out1"
    """
    validate_field(name, V.INTERFACE_NAME, "name")
    await ctx.info(f"Disabling interface: name={name}")
    if await is_missing("/interface", f'name="{ros_quoted(name)}"', ctx, device, execute_mikrotik_command):
        return f"Interface '{name}' not found."

    cmd = f'/interface disable [find name="{ros_quoted(name)}"]'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to disable interface '{name}': {result.strip()}"

    # Verify the change
    check_cmd = f'/interface print detail where name="{ros_quoted(name)}"'
    details = await execute_mikrotik_command(check_cmd, ctx, device=device)

    if not details.strip():
        return f"Interface '{name}' not found."

    return f"Interface '{name}' disabled successfully:\n\n{details}"
