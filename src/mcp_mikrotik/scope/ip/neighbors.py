"""Tools for ARP, IPv6 neighbors, and LLDP/CDP/MNDP neighbor discovery."""

import re
from typing import Literal, Optional

from mcp.server.mcpserver import Context

from ...app import mcp, READ, WRITE_IDEMPOTENT, annotate
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import refused
from .._shared.selectors import has_item_rows, resolve_item_id

_DISCOVERED = "/ip neighbor"
_SETTINGS = "/ip neighbor discovery-settings"
_PROTOCOLS = ("cdp", "lldp", "mndp")
_MAC_RE = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
_ID_RE = re.compile(r"\*[0-9A-Fa-f]+")
_INTERVAL_RE = re.compile(r"[0-9:smhdw]+")
_REGEX_SPECIAL = re.compile(r"([.^$*+?()\[\]{}|\\])")


def _literal(text: str) -> str:
    """Escape `text` so that a RouterOS `~` (a regular expression) matches it as it is, not as a pattern."""
    return _REGEX_SPECIAL.sub(r"\\\1", text)


async def _list_neighbors(
    ctx: Context,
    command: str,
    heading: str,
    empty_message: str,
    address_filter: Optional[str],
    mac_filter: Optional[str],
    interface_filter: Optional[str],
    status_filter: Optional[str],
    device: Optional[str],
) -> str:
    filters = []
    if address_filter:
        filters.append(f'address~"{address_filter}"')
    if mac_filter:
        filters.append(f'mac-address~"{mac_filter}"')
    if interface_filter:
        filters.append(f'interface="{interface_filter}"')
    if status_filter:
        filters.append(f'status="{status_filter}"')
    if filters:
        command += " where " + " ".join(filters)

    result = await execute_mikrotik_command(command, ctx, device=device)
    # `print detail` returns the Flags legend (non-empty) even when no row
    # matches, so we check for real entry data instead of non-emptiness.
    if not result or "address=" not in result:
        return empty_message
    return f"{heading}:\n\n{result}"


@mcp.tool(name="list_arp_entries", annotations=annotate(READ, "List ARP Entries"))
async def mikrotik_list_arp_entries(
    ctx: Context,
    address_filter: Optional[str] = None,
    mac_filter: Optional[str] = None,
    interface_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    device: Optional[str] = None
) -> str:
    """Lists detailed IPv4 ARP entries.

    Notes:
        Address and MAC filters are substring matches. Interface and status
        filters are exact matches.
    """
    await ctx.info("Listing detailed IPv4 ARP entries")
    return await _list_neighbors(
        ctx, "/ip arp print detail", "ARP ENTRIES",
        "No ARP entries found matching the criteria.",
        address_filter, mac_filter, interface_filter, status_filter, device,
    )


@mcp.tool(name="list_ipv6_neighbors", annotations=annotate(READ, "List IPv6 Neighbors"))
async def mikrotik_list_ipv6_neighbors(
    ctx: Context,
    address_filter: Optional[str] = None,
    mac_filter: Optional[str] = None,
    interface_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    device: Optional[str] = None
) -> str:
    """Lists detailed IPv6 neighbor-discovery entries.

    Notes:
        Address and MAC filters are substring matches. Interface and status
        filters are exact matches.
    """
    await ctx.info("Listing detailed IPv6 neighbor-discovery entries")
    return await _list_neighbors(
        ctx, "/ipv6 neighbor print detail", "IPV6 NEIGHBORS",
        "No IPv6 neighbors found matching the criteria.",
        address_filter, mac_filter, interface_filter, status_filter, device,
    )


# ---------------------------------------------------------------------------
# LLDP / CDP / MNDP Neighbor Discovery
# ---------------------------------------------------------------------------

def _without_legend(result: str) -> str:
    """What is left of a `print` answer once empty lines and the Flags legend are gone."""
    return "\n".join(line for line in result.splitlines() if line.strip() and not line.strip().startswith("Flags:"))


@mcp.tool(name="list_discovered_neighbors", annotations=annotate(READ, "List Discovered Neighbors"))
async def mikrotik_list_discovered_neighbors(
    ctx: Context,
    interface_filter: Optional[str] = None,
    identity_filter: Optional[str] = None,
    mac_filter: Optional[str] = None,
    protocol_filter: Optional[Literal["cdp", "lldp", "mndp"]] = None,
    device: Optional[str] = None,
) -> str:
    """Lists neighbor devices discovered via MNDP, CDP and LLDP. The interface name is matched exactly; identity and MAC address match any part of the value (identity is case-sensitive)."""
    await ctx.info("Listing discovered neighbors (MNDP/CDP/LLDP)")

    filters = []
    if interface_filter:
        filters.append(f'interface="{ros_quoted(interface_filter)}"')
    if identity_filter:
        filters.append(f'identity~"{ros_quoted(_literal(identity_filter))}"')
    if mac_filter:
        filters.append(f'mac-address~"{ros_quoted(_literal(mac_filter.upper()))}"')
    if protocol_filter:
        filters.append(f'discovered-by~"{protocol_filter}"')

    cmd = f"{_DISCOVERED} print detail"
    if filters:
        cmd += " where " + " and ".join(filters)

    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if has_item_rows(result):
        return f"DISCOVERED NEIGHBORS:\n\n{result}"
    # `print detail` prints nothing (or only the Flags legend) when no row matches; anything else is RouterOS refusing.
    if _without_legend(result):
        return f"Failed to list discovered neighbors: {_without_legend(result)}"
    return "No discovered neighbors found matching the criteria."


@mcp.tool(name="get_discovered_neighbor", annotations=annotate(READ, "Get Discovered Neighbor"))
async def mikrotik_get_discovered_neighbor(
    ctx: Context,
    identifier: str,
    device: Optional[str] = None,
) -> str:
    """Retrieves full details for a discovered neighbor identified by MAC address, identity (exact), internal id (`*1F`) or position in the list."""
    await ctx.info(f"Retrieving discovered neighbor details: identifier='{identifier}'")

    identifier = identifier.strip()
    if not identifier:
        return "Failed to get a discovered neighbor: identifier is required."

    where = None
    if _MAC_RE.fullmatch(identifier):
        # RouterOS prints MAC addresses in upper case and matches them case-sensitively, on 7.24 and 7.25 alike.
        where = f'mac-address="{identifier.upper()}"'
    elif _ID_RE.fullmatch(identifier) or (identifier.isascii() and identifier.isdecimal()):
        item_id = await resolve_item_id(_DISCOVERED, identifier, ctx, device, execute_mikrotik_command)
        if item_id:
            where = f".id={item_id}"
    if where is None:  # also a device whose identity is a number, or one that starts with `*`
        where = f'identity="{ros_quoted(identifier)}"'

    result = await execute_mikrotik_command(f"{_DISCOVERED} print detail where {where}", ctx, device=device)
    if has_item_rows(result):
        return f"DISCOVERED NEIGHBOR DETAILS:\n\n{result}"
    if _without_legend(result):
        return f"Failed to get a discovered neighbor: {_without_legend(result)}"
    return f"No discovered neighbor found matching: '{identifier}'"


@mcp.tool(name="get_neighbor_discovery_settings", annotations=annotate(READ, "Get Neighbor Discovery Settings"))
async def mikrotik_get_neighbor_discovery_settings(
    ctx: Context,
    device: Optional[str] = None,
) -> str:
    """Retrieves neighbor discovery protocol configuration including interface list, interval, protocols, mode and LLDP-MED."""
    await ctx.info("Retrieving neighbor discovery settings")

    result = await execute_mikrotik_command(f"{_SETTINGS} print", ctx, device=device)
    if "discover-interface-list" not in result:
        return f"Failed to retrieve neighbor discovery settings: {result.strip() or 'RouterOS returned nothing'}"
    return f"NEIGHBOR DISCOVERY SETTINGS:\n\n{result}"


@mcp.tool(name="update_neighbor_discovery_settings", annotations=annotate(WRITE_IDEMPOTENT, "Update Neighbor Discovery Settings"))
async def mikrotik_update_neighbor_discovery_settings(
    ctx: Context,
    discover_interface_list: Optional[str] = None,
    protocol: Optional[str] = None,
    mode: Optional[Literal["tx-and-rx", "rx-only", "tx-only"]] = None,
    discover_interval: Optional[str] = None,
    lldp_med: Optional[bool] = None,
    device: Optional[str] = None,
) -> str:
    """Configures neighbor discovery: the interface list discovery runs on (`all`, `none`, `static`, `dynamic` or a list name), the protocols (comma-separated `cdp,lldp,mndp`; an empty string turns them all off), the mode, the interval (`30s`, `1m`) and LLDP-MED. Discovery on interfaces that face the internet is how a router announces itself to it."""
    await ctx.info("Updating neighbor discovery settings")

    params = []
    wanted = {}  # property -> the value to find again, in the form `get` prints it

    if discover_interface_list is not None:
        if not discover_interface_list.strip():
            return "Failed to update neighbor discovery settings: discover_interface_list is empty."
        params.append(f'discover-interface-list="{ros_quoted(discover_interface_list)}"')
        wanted["discover-interface-list"] = discover_interface_list

    if protocol is not None:
        chosen = [p.strip().lower() for p in protocol.split(",")] if protocol.strip() else []
        unknown = [p for p in chosen if p not in _PROTOCOLS]
        if unknown:
            return f"Failed to update neighbor discovery settings: unknown protocol {', '.join(repr(p) for p in unknown)} (use cdp, lldp, mndp)."
        chosen = list(dict.fromkeys(chosen))
        params.append(f'protocol="{",".join(chosen)}"')
        wanted["protocol"] = ";".join(sorted(chosen))

    if mode is not None:
        params.append(f"mode={mode}")
        wanted["mode"] = mode

    if discover_interval is not None:
        if not _INTERVAL_RE.fullmatch(discover_interval):
            return f"Failed to update neighbor discovery settings: invalid discover_interval '{discover_interval}' (for example 30s or 1m)."
        params.append(f"discover-interval={discover_interval}")
        wanted["discover-interval"] = discover_interval

    if lldp_med is not None:
        params.append(f"lldp-med={'yes' if lldp_med else 'no'}")
        wanted["lldp-med"] = "true" if lldp_med else "false"

    if not params:
        return "No discovery settings provided to update."

    result = await execute_mikrotik_command(f"{_SETTINGS} set {' '.join(params)}", ctx, device=device)
    if refused(result):
        return f"Failed to update neighbor discovery settings: {result.strip()}"

    # Read every setting back. `get` prints a list as `a;b` and a time as `00:01:00`, so a time is turned into
    # the same form by the router (`:totime`) and the protocols are compared as a set.
    reads = [f':put ("{key}=" . [:tostr [{_SETTINGS} get {key}]])' for key in wanted]
    if "discover-interval" in wanted:
        reads.append(f':put ("interval-wanted=" . [:totime "{wanted["discover-interval"]}"])')
    answer = await execute_mikrotik_command("; ".join(reads), ctx, device=device)
    seen = {}
    for line in answer.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep:
            seen[key] = value
    if not all(key in seen for key in wanted):
        return f"Failed to verify neighbor discovery settings update: RouterOS answered {answer.strip() or 'nothing'}."

    for key, value in wanted.items():
        got = seen[key]
        if key == "protocol":
            same = sorted(p for p in got.split(";") if p) == sorted(p for p in value.split(";") if p)
        elif key == "discover-interval":
            same = got == seen.get("interval-wanted")
        else:
            same = got == value
        if not same:
            return f"Failed to verify neighbor discovery settings update: {key} is '{got}', not '{value}'."

    return "Neighbor discovery settings updated successfully."
