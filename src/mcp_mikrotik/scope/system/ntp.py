"""Tools for managing RouterOS Network Time Protocol (NTP/SNTP) client, server, and clock synchronization."""

import ipaddress
import re
from typing import Annotated, Literal, Optional
from pydantic import Field

from mcp.server.mcpserver import Context

from ...app import mcp, READ, WRITE, WRITE_IDEMPOTENT, DESTRUCTIVE, annotate
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.selectors import has_item_rows

_SERVERS = "/system ntp client servers"

_HOST_RE = re.compile(r"[a-zA-Z0-9_.\-]+")
_IPV6_RE = re.compile(r"[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*")
_TZ_RE = re.compile(r"^[a-zA-Z0-9_/.\-+]+$")
_VRF_RE = re.compile(r"^[a-zA-Z0-9_.\-]+$")
# One `key: value` line of a settings print. The lines that carry on a long value (the servers list) are not keys.
_SETTING_RE = re.compile(r"\s*([a-z][a-z0-9-]*):\s*(.*?)\s*$")


def _valid_address(value: str) -> bool:
    """A host name or IPv4 address, or an IPv6 address: nothing RouterOS could read as more command."""
    if _HOST_RE.fullmatch(value):
        return True
    if _IPV6_RE.fullmatch(value):
        try:
            ipaddress.IPv6Address(value)
        except ValueError:
            return False
        return True
    return False


def _settings(answer: str) -> dict[str, str]:
    """The `key: value` lines of a settings print. RouterOS ends each line with CR LF and pads it with blanks."""
    shown: dict[str, str] = {}
    for line in answer.splitlines():
        if found := _SETTING_RE.match(line):
            shown.setdefault(found.group(1), found.group(2))
    return shown


def _unreadable(answer: str, marker: str, what: str) -> Optional[str]:
    """The reason a settings print gave no data, or None when it did.

    A device that cannot be reached, an unknown device title and a refused print all answer with a text of their own
    ("Error: ..."). Reporting that as a disabled clock or an empty server list would be a verdict nobody read.
    """
    if marker in answer:
        return None
    return f"Failed to read {what}: {answer.strip() or 'the router returned nothing'}"


# ---------------------------------------------------------------------------
# NTP Status & Clock Diagnostics
# ---------------------------------------------------------------------------

@mcp.tool(name="get_ntp_status", annotations=annotate(READ, "Get NTP Status"))
async def mikrotik_get_ntp_status(
    ctx: Context,
    device: Optional[str] = None,
) -> str:
    """Retrieves current NTP client synchronization status, active peer, offset, and frequency drift."""
    await ctx.info("Retrieving NTP synchronization status")

    cmd = "/system ntp client print"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if failed := _unreadable(result, "enabled:", "the NTP client status"):
        return failed

    return f"NTP CLIENT STATUS:\n\n{result}"


@mcp.tool(name="check_clock_sync", annotations=annotate(READ, "Check Clock Sync"))
async def mikrotik_check_clock_sync(
    ctx: Context,
    device: Optional[str] = None,
) -> str:
    """Performs a healthcheck on router clock synchronization and reports current time, timezone, and offset."""
    await ctx.info("Checking system clock synchronization health")

    ntp_res = await execute_mikrotik_command("/system ntp client print", ctx, device=device)
    clock_res = await execute_mikrotik_command("/system clock print", ctx, device=device)
    if failed := _unreadable(ntp_res, "enabled:", "the NTP client") or _unreadable(clock_res, "time:", "the system clock"):
        return failed

    # Parse NTP state
    is_synced = "status: synchronized" in ntp_res.lower()
    is_enabled = "enabled: yes" in ntp_res.lower()

    synced_server = "unknown"
    offset = "unknown"
    stratum = "unknown"
    for line in ntp_res.splitlines():
        line_clean = line.strip()
        if line_clean.startswith("synced-server:"):
            synced_server = line_clean.split(":", 1)[1].strip()
        elif line_clean.startswith("system-offset:"):
            offset = line_clean.split(":", 1)[1].strip()
        elif line_clean.startswith("synced-stratum:"):
            stratum = line_clean.split(":", 1)[1].strip()

    # Parse Clock state
    cur_time = "unknown"
    cur_date = "unknown"
    tz = "unknown"
    for line in clock_res.splitlines():
        line_clean = line.strip()
        if line_clean.startswith("time:"):
            cur_time = line_clean.split(":", 1)[1].strip()
        elif line_clean.startswith("date:"):
            cur_date = line_clean.split(":", 1)[1].strip()
        elif line_clean.startswith("time-zone-name:"):
            tz = line_clean.split(":", 1)[1].strip()

    if is_synced:
        summary = (
            f"[SYNCED] Router clock is accurately synchronized via NTP.\n"
            f"- Date & Time: {cur_date} {cur_time} ({tz})\n"
            f"- Synced Peer: {synced_server} (Stratum {stratum})\n"
            f"- System Offset: {offset}"
        )
    elif not is_enabled:
        summary = (
            f"[DISABLED] NTP client is currently disabled on this router.\n"
            f"- Local Time: {cur_date} {cur_time} ({tz})"
        )
    else:
        summary = (
            f"[UNSYNCHRONIZED] NTP client is enabled but not synchronized.\n"
            f"- Local Time: {cur_date} {cur_time} ({tz})\n"
            f"- NTP Raw Status:\n{ntp_res.strip()}"
        )

    return summary


# ---------------------------------------------------------------------------
# NTP Client Configuration & Servers
# ---------------------------------------------------------------------------

@mcp.tool(name="get_ntp_client_settings", annotations=annotate(READ, "Get NTP Client Settings"))
async def mikrotik_get_ntp_client_settings(
    ctx: Context,
    device: Optional[str] = None,
) -> str:
    """Retrieves NTP client configuration and configured upstream NTP servers."""
    await ctx.info("Retrieving NTP client configuration and server list")

    client_res = await execute_mikrotik_command("/system ntp client print", ctx, device=device)
    if failed := _unreadable(client_res, "enabled:", "the NTP client settings"):
        return failed
    servers_res = await execute_mikrotik_command(f"{_SERVERS} print detail", ctx, device=device)

    out = ["NTP CLIENT CONFIGURATION:\n", client_res.strip(), "\nCONFIGURED NTP SERVERS:\n"]
    if has_item_rows(servers_res):
        out.append(servers_res.strip())
    elif not servers_res.strip() or servers_res.lstrip().startswith("Flags:"):
        out.append("No upstream NTP servers configured.")
    else:
        return f"Failed to read the NTP server list: {servers_res.strip()}"

    return "\n".join(out)


async def _verify_settings_update(
    print_cmd: str,
    wanted: dict[str, str],
    label: str,
    ctx: Context,
    device: Optional[str],
) -> Optional[str]:
    """Read back singleton settings after `set` to verify the router applied them."""
    verify = await execute_mikrotik_command(print_cmd, ctx, device=device)
    shown = _settings(verify)
    if not shown:
        return f"Failed to verify {label} update: {verify.strip() or 'router returned empty response'}."
    for key, val in wanted.items():
        # A setting the print does not show cannot be confirmed either: that is not a pass.
        if shown.get(key) != val:
            return f"Failed to verify {label} update: '{key}' did not reflect '{val}'."
    return None


@mcp.tool(name="update_ntp_client", annotations=annotate(WRITE_IDEMPOTENT, "Update NTP Client"))
async def mikrotik_update_ntp_client(
    ctx: Context,
    enabled: Optional[bool] = None,
    mode: Optional[Literal["unicast", "broadcast", "multicast", "manycast"]] = None,
    vrf: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Configures NTP client operation mode, administrative state, and VRF binding."""
    await ctx.info("Updating NTP client settings")

    params = []
    wanted = {}
    if enabled is not None:
        val = "yes" if enabled else "no"
        params.append(f"enabled={val}")
        wanted["enabled"] = val
    if mode is not None:
        params.append(f"mode={mode}")
        wanted["mode"] = mode
    if vrf is not None:
        if not _VRF_RE.fullmatch(vrf):
            return f"Invalid VRF name: '{vrf}'"
        params.append(f"vrf={vrf}")
        wanted["vrf"] = vrf

    if not params:
        return "No NTP client settings provided to update."

    cmd = f"/system ntp client set {' '.join(params)}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if result.strip():
        return f"Error updating NTP client: {result.strip()}"

    if err := await _verify_settings_update("/system ntp client print", wanted, "NTP client", ctx, device):
        return err

    return "NTP client updated successfully."


@mcp.tool(name="add_ntp_server", annotations=annotate(WRITE, "Add NTP Server"))
async def mikrotik_add_ntp_server(
    ctx: Context,
    address: str,
    iburst: bool = True,
    min_poll: Optional[Annotated[int, Field(ge=4, le=17)]] = None,
    max_poll: Optional[Annotated[int, Field(ge=4, le=17)]] = None,
    device: Optional[str] = None,
) -> str:
    """Adds an upstream NTP server address with optional polling intervals and iburst acceleration."""
    await ctx.info(f"Adding NTP upstream server: address='{address}'")

    address = address.strip()
    if not _valid_address(address):
        return f"Invalid NTP server address or hostname: '{address}'"

    # Check if already present
    check_cmd = f'{_SERVERS} print where address="{ros_quoted(address)}"'
    check_res = await execute_mikrotik_command(check_cmd, ctx, device=device)
    if has_item_rows(check_res):
        return f"NTP server '{address}' is already configured."

    params = [f'address="{ros_quoted(address)}"', f"iburst={'yes' if iburst else 'no'}"]
    if min_poll is not None:
        params.append(f"min-poll={min_poll}")
    if max_poll is not None:
        params.append(f"max-poll={max_poll}")

    cmd = f"{_SERVERS} add {' '.join(params)}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if result.strip():
        return f"Error adding NTP server: {result.strip()}"

    # What was asked for, as the router now lists it. A write that printed nothing is not yet a write that happened.
    count = await execute_mikrotik_command(f"{_SERVERS} print count-only where {' '.join(params)}", ctx, device=device)
    if count.strip() != "1":
        return (
            f"Failed to add NTP server '{address}': the device reported no error but the new entry is not in its "
            f"server list ({count.strip() or 'no answer'})."
        )

    return f"NTP server '{address}' added successfully."


@mcp.tool(name="remove_ntp_server", annotations=annotate(DESTRUCTIVE, "Remove NTP Server"))
async def mikrotik_remove_ntp_server(
    ctx: Context,
    address: str,
    device: Optional[str] = None,
) -> str:
    """Removes an upstream NTP server by its hostname or IP address."""
    await ctx.info(f"Removing NTP server: address='{address}'")

    address = address.strip()
    if not _valid_address(address):
        return f"Invalid NTP server address or hostname: '{address}'"

    check_cmd = f'{_SERVERS} print where address="{ros_quoted(address)}"'
    check_res = await execute_mikrotik_command(check_cmd, ctx, device=device)
    if not has_item_rows(check_res):
        return f"NTP server '{address}' not found."

    cmd = f'{_SERVERS} remove [find address="{ros_quoted(address)}"]'
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if result.strip():
        return f"Error removing NTP server: {result.strip()}"

    left = await execute_mikrotik_command(
        f'{_SERVERS} print count-only where address="{ros_quoted(address)}"', ctx, device=device
    )
    if left.strip() != "0":
        return (
            f"Failed to remove NTP server '{address}': the device reported no error but it is still in its "
            f"server list ({left.strip() or 'no answer'})."
        )

    return f"NTP server '{address}' removed successfully."


# ---------------------------------------------------------------------------
# NTP Server & System Clock
# ---------------------------------------------------------------------------

@mcp.tool(name="get_ntp_server_settings", annotations=annotate(READ, "Get NTP Server Settings"))
async def mikrotik_get_ntp_server_settings(
    ctx: Context,
    device: Optional[str] = None,
) -> str:
    """Retrieves local NTP server settings for serving time to LAN clients."""
    await ctx.info("Retrieving local NTP server settings")

    cmd = "/system ntp server print"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if failed := _unreadable(result, "enabled:", "the NTP server settings"):
        return failed

    return f"NTP SERVER SETTINGS:\n\n{result}"


@mcp.tool(name="update_ntp_server", annotations=annotate(WRITE_IDEMPOTENT, "Update NTP Server"))
async def mikrotik_update_ntp_server(
    ctx: Context,
    enabled: Optional[bool] = None,
    broadcast: Optional[bool] = None,
    multicast: Optional[bool] = None,
    manycast: Optional[bool] = None,
    use_local_clock: Optional[bool] = None,
    local_clock_stratum: Optional[Annotated[int, Field(ge=1, le=15)]] = None,
    device: Optional[str] = None,
) -> str:
    """Configures the local NTP server daemon to distribute time across the network.

    Notes:
        enabled=True answers NTP requests on every interface the firewall lets through, the WAN included.
    """
    await ctx.info("Updating local NTP server settings")

    params = []
    wanted = {}
    for prop, flag in (
        ("enabled", enabled),
        ("broadcast", broadcast),
        ("multicast", multicast),
        ("manycast", manycast),
        ("use-local-clock", use_local_clock),
    ):
        if flag is not None:
            val = "yes" if flag else "no"
            params.append(f"{prop}={val}")
            wanted[prop] = val
    if local_clock_stratum is not None:
        params.append(f"local-clock-stratum={local_clock_stratum}")
        wanted["local-clock-stratum"] = str(local_clock_stratum)

    if not params:
        return "No NTP server settings provided to update."

    cmd = f"/system ntp server set {' '.join(params)}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if result.strip():
        return f"Error updating NTP server: {result.strip()}"

    if err := await _verify_settings_update("/system ntp server print", wanted, "NTP server settings", ctx, device):
        return err

    return "NTP server settings updated successfully."


@mcp.tool(name="update_system_clock", annotations=annotate(WRITE_IDEMPOTENT, "Update System Clock"))
async def mikrotik_update_system_clock(
    ctx: Context,
    time_zone_name: Optional[str] = None,
    time_zone_autodetect: Optional[bool] = None,
    device: Optional[str] = None,
) -> str:
    """Configures router timezone name and automatic timezone detection."""
    await ctx.info("Updating system clock timezone settings")

    params = []
    wanted = {}
    if time_zone_name is not None:
        if not _TZ_RE.fullmatch(time_zone_name):
            return f"Invalid timezone name: '{time_zone_name}'"
        params.append(f'time-zone-name="{ros_quoted(time_zone_name)}"')
        wanted["time-zone-name"] = time_zone_name

    if time_zone_autodetect is not None:
        val = "yes" if time_zone_autodetect else "no"
        params.append(f"time-zone-autodetect={val}")
        wanted["time-zone-autodetect"] = val

    if not params:
        return "No clock settings provided to update."

    cmd = f"/system clock set {' '.join(params)}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if result.strip():
        return f"Error updating system clock: {result.strip()}"

    if err := await _verify_settings_update("/system clock print", wanted, "system clock settings", ctx, device):
        return err

    return "System clock settings updated successfully."
