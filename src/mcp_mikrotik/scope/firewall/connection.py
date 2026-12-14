"""IPv4 connection tracking: the tracked connections (/ip firewall connection) and the tracking settings."""

import ipaddress
import re
from typing import Annotated, Literal, Optional

from mcp.server.mcpserver import Context
from pydantic import Field

from ...app import mcp, READ, DESTRUCTIVE, DANGEROUS, annotate
from ...connector import execute_mikrotik_command
from .._shared.results import refused

_CONNECTION = "/ip firewall connection"
_TRACKING = "/ip firewall connection tracking"
# RouterOS time values: "30s", "1d12h", "00:10:00", "1d00:00:00" or bare seconds.
_DURATION_RE = re.compile(r"(?:\d+(?:ms|w|d|h|m|s))+|(?:\d+[wd])?\d{1,2}:\d{2}:\d{2}|\d+")

Protocol = Literal["tcp", "udp", "icmp", "gre", "ipsec-esp"]
TcpState = Literal["established", "time-wait", "close", "syn-sent", "syn-received", "fin-wait", "close-wait", "last-ack"]
Port = Annotated[int, Field(ge=1, le=65535)]


def _address_condition(prop: str, value: str) -> str:
    """One address, or a subnet matched with `in`. Never `~`: it would take 10.0.0.10 along with 10.0.0.1."""
    try:
        if "/" in value:
            return f"{prop} in {ipaddress.IPv4Network(value, strict=False)}"
        return f"{prop}={ipaddress.IPv4Address(value)}"
    except ValueError:
        raise ValueError(
            f"Invalid {prop.replace('-', '_')} {value!r}: expected an IPv4 address or subnet, "
            'e.g. "192.168.88.10" or "192.168.88.0/24".'
        ) from None


def _conditions(
    protocol: Optional[str] = None,
    tcp_state: Optional[str] = None,
    src_address: Optional[str] = None,
    dst_address: Optional[str] = None,
    src_port: Optional[int] = None,
    dst_port: Optional[int] = None,
) -> str:
    conditions = []
    if protocol:
        conditions.append(f'protocol="{protocol}"')
    if tcp_state:
        conditions.append(f'tcp-state="{tcp_state}"')
    if src_address:
        conditions.append(_address_condition("src-address", src_address))
    if dst_address:
        conditions.append(_address_condition("dst-address", dst_address))
    if src_port is not None:
        conditions.append(f"src-port={src_port}")
    if dst_port is not None:
        conditions.append(f"dst-port={dst_port}")
    return " ".join(conditions)


def _find(where: str) -> str:
    return f"{_CONNECTION} find where {where}" if where else f"{_CONNECTION} find"


def _fields(line: str) -> dict:
    """One `:put [... get $i]` line: "key=value;key=value;..."."""
    return dict(part.split("=", 1) for part in line.strip().split(";") if "=" in part)


def _endpoint(fields: dict, side: str) -> str:
    address = fields.get(f"{side}-address", "?")
    port = fields.get(f"{side}-port")
    return f"{address}:{port}" if port else address


def _describe(fields: dict) -> str:
    """A connection on one line; `get` returns some thirty fields, most of them zero."""
    parts = [fields["protocol"], _endpoint(fields, "src"), "->", _endpoint(fields, "dst")]
    if "tcp-state" in fields:
        parts.append(fields["tcp-state"])
    if "icmp-type" in fields:
        parts.append(f"type={fields['icmp-type']} code={fields.get('icmp-code')}")
    parts.append(f"timeout={fields.get('timeout')}")
    parts.append(f"sent={fields.get('orig-bytes')}B/{fields.get('orig-packets')}p")
    parts.append(f"received={fields.get('repl-bytes')}B/{fields.get('repl-packets')}p")
    if (fields.get("orig-rate", "0"), fields.get("repl-rate", "0")) != ("0", "0"):
        parts.append(f"rate={fields.get('orig-rate')}/{fields.get('repl-rate')}bps")
    if "true" in (fields.get("srcnat"), fields.get("dstnat")):
        parts.append(f"nat-reply={_endpoint(fields, 'reply-src')} -> {_endpoint(fields, 'reply-dst')}")
    if fields.get("seen-reply") == "false":
        parts.append("unreplied")
    parts += [flag for flag in ("fasttrack", "hw-offload", "expected", "dying") if fields.get(flag) == "true"]
    return " ".join(parts)


@mcp.tool(name="get_connection_tracking_settings", annotations=annotate(READ, "Connection Tracking Settings"))
async def mikrotik_get_connection_tracking_settings(
    ctx: Context,
    device: Optional[str] = None,
) -> str:
    """Reports the connection tracking settings, timeouts, and table capacity."""
    await ctx.info("Reading connection tracking settings")

    result = await execute_mikrotik_command(f"{_TRACKING} print", ctx, device=device)
    if "enabled" not in result:
        return f"Failed to read connection tracking settings: {result.strip() or 'no answer from the device'}"

    return f"CONNECTION TRACKING SETTINGS:\n\n{result}"


@mcp.tool(name="update_connection_tracking_settings", annotations=annotate(DANGEROUS, "Update Connection Tracking Settings"))
async def mikrotik_update_connection_tracking_settings(
    ctx: Context,
    enabled: Optional[Literal["yes", "no", "auto"]] = None,
    loose_tcp_tracking: Optional[bool] = None,
    tcp_established_timeout: Optional[str] = None,
    tcp_syn_sent_timeout: Optional[str] = None,
    tcp_close_wait_timeout: Optional[str] = None,
    udp_timeout: Optional[str] = None,
    udp_stream_timeout: Optional[str] = None,
    icmp_timeout: Optional[str] = None,
    generic_timeout: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Changes connection tracking: on or off, loose TCP tracking, and timeouts.

    Notes:
        enabled="no" stops NAT and connection-state firewall rules, which can cut access to the router.
        Timeouts are RouterOS durations, e.g. "30s", "10m", "1d".
    """
    await ctx.info("Updating connection tracking settings")

    timeouts = {
        "tcp-established-timeout": tcp_established_timeout,
        "tcp-syn-sent-timeout": tcp_syn_sent_timeout,
        "tcp-close-wait-timeout": tcp_close_wait_timeout,
        "udp-timeout": udp_timeout,
        "udp-stream-timeout": udp_stream_timeout,
        "icmp-timeout": icmp_timeout,
        "generic-timeout": generic_timeout,
    }
    # property, value to send, console expression that is true once the router holds it
    changes = []
    if enabled is not None:
        changes.append(("enabled", enabled, f'[{_TRACKING} get enabled] = "{enabled}"'))
    if loose_tcp_tracking is not None:
        changes.append((
            "loose-tcp-tracking",
            "yes" if loose_tcp_tracking else "no",
            f'[:tostr [{_TRACKING} get loose-tcp-tracking]] = "{str(loose_tcp_tracking).lower()}"',
        ))
    for prop, value in timeouts.items():
        if value is None:
            continue
        if not _DURATION_RE.fullmatch(value):
            return f"Failed to update connection tracking settings: invalid {prop.replace('-', '_')} {value!r}."
        changes.append((prop, value, f'[{_TRACKING} get {prop}] = [:totime "{value}"]'))

    if not changes:
        return "No updates specified."

    command = f"{_TRACKING} set " + " ".join(f"{prop}={value}" for prop, value, _ in changes)
    result = await execute_mikrotik_command(command, ctx, device=device)
    if refused(result):
        return f"Failed to update connection tracking settings: {result.strip()}"

    check = "; ".join(f':put ("{prop}=" . ({holds}))' for prop, _, holds in changes)
    answer = await execute_mikrotik_command(check, ctx, device=device)
    confirmed = _fields(";".join(line.strip() for line in answer.splitlines()))
    unconfirmed = [prop for prop, _, _ in changes if confirmed.get(prop) != "true"]
    if unconfirmed:
        return (
            f"Failed to confirm the new {', '.join(unconfirmed)} on the device: "
            f"{answer.strip() or 'no answer from the device'}"
        )

    details = await execute_mikrotik_command(f"{_TRACKING} print", ctx, device=device)
    return f"Connection tracking settings updated successfully:\n\n{details}"


@mcp.tool(name="get_connection_tracking_count", annotations=annotate(READ, "Connection Tracking Count"))
async def mikrotik_get_connection_tracking_count(
    ctx: Context,
    protocol: Optional[Protocol] = None,
    tcp_state: Optional[TcpState] = None,
    src_address: Optional[str] = None,
    dst_address: Optional[str] = None,
    src_port: Optional[Port] = None,
    dst_port: Optional[Port] = None,
    device: Optional[str] = None,
) -> str:
    """Counts the tracked IPv4 connections that match the filters.

    Notes:
        src_address, dst_address: one IPv4 address or a subnet like "192.168.88.0/24"
    """
    await ctx.info("Counting tracked firewall connections")

    try:
        where = _conditions(protocol, tcp_state, src_address, dst_address, src_port, dst_port)
    except ValueError as exc:
        return str(exc)

    command = f"{_CONNECTION} print count-only" + (f" where {where}" if where else "")
    result = (await execute_mikrotik_command(command, ctx, device=device)).strip()
    if not result.isdigit():
        return f"Failed to count connections: {result or 'no answer from the device'}"

    return f"FIREWALL CONNECTION COUNT:\n\n{result}"


@mcp.tool(name="list_firewall_connections", annotations=annotate(READ, "List Firewall Connections"))
async def mikrotik_list_firewall_connections(
    ctx: Context,
    protocol: Optional[Protocol] = None,
    tcp_state: Optional[TcpState] = None,
    src_address: Optional[str] = None,
    dst_address: Optional[str] = None,
    src_port: Optional[Port] = None,
    dst_port: Optional[Port] = None,
    limit: Annotated[int, Field(ge=1, le=200)] = 50,
    device: Optional[str] = None,
) -> str:
    """Lists tracked IPv4 connections with addresses, ports, state, and byte counters.

    Notes:
        src_address, dst_address: one IPv4 address or a subnet like "192.168.88.0/24"
    """
    await ctx.info("Listing tracked firewall connections")

    try:
        where = _conditions(protocol, tcp_state, src_address, dst_address, src_port, dst_port)
    except ValueError as exc:
        return str(exc)

    # The limit is applied on the router, and each connection is read on its own: with `print from=`,
    # one connection ending between find and print leaves the whole listing empty.
    command = (
        f":local ids [{_find(where)}]; :put [:len $ids]; "
        f":foreach i in=[:pick $ids 0 {limit}] do={{:put [{_CONNECTION} get $i]}}"
    )
    result = await execute_mikrotik_command(command, ctx, device=device)
    total, *lines = result.strip().splitlines() or [""]
    total = total.strip()
    if not total.isdigit():
        return f"Failed to list connections: {result.strip() or 'no answer from the device'}"
    if total == "0":
        return "No firewall connections found matching the criteria."

    # a connection that ended in the meantime answers with its id only
    rows = [_describe(fields) for fields in map(_fields, lines) if "protocol" in fields]
    shown = f"{len(rows)} of {total} shown" + ("" if len(rows) == int(total) else ", narrow the filters for others")
    return f"FIREWALL CONNECTIONS ({shown}):\n\n" + "\n".join(rows)


@mcp.tool(name="remove_firewall_connections", annotations=annotate(DESTRUCTIVE, "Remove Firewall Connections"))
async def mikrotik_remove_firewall_connections(
    ctx: Context,
    src_address: Optional[str] = None,
    dst_address: Optional[str] = None,
    src_port: Optional[Port] = None,
    dst_port: Optional[Port] = None,
    protocol: Optional[Protocol] = None,
    device: Optional[str] = None,
) -> str:
    """Terminates tracked IPv4 connections that match an address or a port.

    Notes:
        src_address, dst_address: one IPv4 address or a subnet like "192.168.88.0/24"
        protocol only narrows the match and is not enough on its own
    """
    if not (src_address or dst_address or src_port or dst_port):
        return "Give an address or a port: protocol alone would drop every connection of that kind, NAT sessions included."

    await ctx.info("Terminating tracked firewall connections")

    try:
        where = _conditions(protocol, None, src_address, dst_address, src_port, dst_port)
    except ValueError as exc:
        return str(exc)

    # One remove per connection: a single `remove` of the list stops at "no such item" and removes nothing
    # when one of them has just ended. RouterOS drops removed entries within about a second.
    command = (
        f":local ids [{_find(where)}]; :put [:len $ids]; :if ([:len $ids] > 0) do={{"
        f":foreach i in=$ids do={{:do {{{_CONNECTION} remove $i}} on-error={{}}}}; :delay 2s; :local left 0; "
        f':foreach i in=[{_find(where)}] do={{:if ([:typeof [:find $ids $i]] = "num") do={{:set left ($left + 1)}}}}; '
        f":put $left}}"
    )
    result = await execute_mikrotik_command(command, ctx, device=device)
    answer = result.split()
    if answer == ["0"]:
        return "No firewall connections match; nothing to remove."
    if len(answer) != 2 or not all(part.isdigit() for part in answer):
        return f"Failed to remove connections: {result.strip() or 'no answer from the device'}"

    matched, left = int(answer[0]), int(answer[1])
    if left:
        return f"Failed to remove {left} of {matched} matching connections: the device still lists them."
    return f"Removed {matched} matching connections. Traffic that is still flowing is tracked again as new connections."
