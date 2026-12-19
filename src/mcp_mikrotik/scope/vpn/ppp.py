"""Tools for PPP accounts, active PPP sessions and the VPN tunnels that run on them (SSTP, OpenVPN, L2TP).

What the code relies on, checked on RouterOS 7.24.8 and 7.25.3:

* A secret is unique by name AND service: `alice` for sstp and `alice` for any can both exist, so a change or removal by name
  alone would touch both. The tools count first and ask for the service when the name is not enough.
* `print` never shows a password, but `where password="..."` matches it, so a password change can be read back.
* A new client interface (`sstp-client`, `l2tp-client`, `ovpn-client`) is created DISABLED unless `disabled=no` is sent.
* The SSTP and L2TP servers are one settings block each; on RouterOS 7 the OpenVPN server is a list of named servers that are
  enabled with `disabled=no`. The L2TP server and client have no `port`, and the L2TP server no `certificate`.
* A client that was removed from `/ppp active` dials in again by itself, as a new session with a new id.
"""

import re
from typing import Annotated, Literal, Optional

from mcp.server.mcpserver import Context
from pydantic import Field

from ...app import mcp, READ, WRITE, WRITE_IDEMPOTENT, DESTRUCTIVE, annotate
from ...connector import execute_mikrotik_command
from ...sensitive import redact_sensitive_text
from .._shared.quoting import ros_quoted
from .._shared.results import refused
from .._shared.selectors import has_item_rows

Service = Literal["any", "sstp", "ovpn", "l2tp", "pptp", "pppoe"]
VpnType = Literal["sstp", "ovpn", "l2tp"]

# A host name, an IPv4 address or an IPv6 address. Used with fullmatch: `$` would let a trailing newline through.
_HOST_RE = re.compile(r"[A-Za-z0-9_.:\-]+")
_ID_RE = re.compile(r"\*[0-9A-Fa-f]+")

_SECRET = "/ppp secret"
_ACTIVE = "/ppp active"
_SERVER = {
    "sstp": "/interface sstp-server server",
    "ovpn": "/interface ovpn-server server",
    "l2tp": "/interface l2tp-server server",
}

# Everything a secret has except the password (print does not show it, but the list must not depend on that).
_SECRET_METADATA = (
    "name,service,profile,local-address,remote-address,comment,disabled,last-logged-out"
)


class _Word(str):
    """A value taken from a Literal: bare in an add or set, quoted in a where (an unquoted enum can match nothing)."""


def _q(value: str) -> str:
    return f'"{ros_quoted(value)}"'


def _term(key: str, value, match: bool) -> str:
    """`key=value` for a command (match=False) or for a where clause (match=True)."""
    if isinstance(value, bool):
        return f"{key}={'yes' if value else 'no'}"
    if isinstance(value, int):
        return f"{key}={value}"
    if isinstance(value, _Word) and not match:
        return f"{key}={value}"
    return f"{key}={_q(str(value))}"


def _terms(pairs, match: bool) -> str:
    return " ".join(_term(key, value, match) for key, value in pairs)


def _hide(password: Optional[str]) -> Optional[list]:
    """Both forms of a secret for `redact=`: the command carries ros_quoted(password), not what the caller typed."""
    if not password:
        return None
    return list(dict.fromkeys([password, ros_quoted(password)]))


async def _count(menu: str, where: str, ctx, device, redact=None) -> str:
    out = await execute_mikrotik_command(f"{menu} print count-only where {where}", ctx, device=device, redact=redact)
    return out.strip()


async def _missing(menu: str, where: str, ctx, device, redact=None) -> bool:
    """True when RouterOS counts nothing that matches. Any other answer is not 'missing': the write reports its own refusal."""
    return await _count(menu, where, ctx, device, redact) == "0"


async def _ids(menu: str, where: str, ctx, device):
    """The internal ids of the items that match, and RouterOS's own words when it answered with anything else."""
    text = (await execute_mikrotik_command(f":put [{menu} find where {where}]", ctx, device=device)).strip()
    if not text:
        return [], ""
    found = [i for i in text.replace(",", ";").split(";") if i]
    if all(_ID_RE.fullmatch(i) for i in found):
        return found, ""
    return [], text


async def _find_secret(name: str, service: Optional[str], parameter: str, ctx, device):
    """The where clause of the one secret to change, or what to tell the caller when there is not exactly one."""
    where = f"name={_q(name)}" + (f" service={_q(service)}" if service else "")
    count = await _count(_SECRET, where, ctx, device)
    if count == "0":
        return where, f"PPP secret '{name}'" + (f" for service '{service}'" if service else "") + " not found."
    if service is None and count.isdigit() and int(count) > 1:
        listing = await execute_mikrotik_command(
            f":foreach i in=[{_SECRET} find where {where}] do={{:put [{_SECRET} get $i service]}}", ctx, device=device
        )
        services = ", ".join(line.strip() for line in listing.splitlines() if line.strip())
        return where, f"{count} PPP secrets are named '{name}' (services: {services}); pass {parameter} to choose one."
    return where, None


# ---------------------------------------------------------------------------
# Active PPP Sessions (/ppp active)
# ---------------------------------------------------------------------------

@mcp.tool(name="list_ppp_active", annotations=annotate(READ, "List Active PPP Sessions"))
async def mikrotik_list_ppp_active(
    ctx: Context,
    service: Optional[Service] = None,
    name: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Lists active PPP and VPN sessions with usernames, IPs, uptime and encoding."""
    await ctx.info("Listing active PPP sessions")

    filters = []
    if service and service != "any":
        filters.append(f"service={_q(service)}")
    if name:
        filters.append(f"name~{_q(name)}")

    cmd = f"{_ACTIVE} print detail"
    if filters:
        cmd += " where " + " ".join(filters)

    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if not has_item_rows(result):
        return "No active PPP sessions found matching the criteria."

    return f"ACTIVE PPP SESSIONS:\n\n{result}"


@mcp.tool(name="get_ppp_active", annotations=annotate(READ, "Get Active PPP Session"))
async def mikrotik_get_ppp_active(
    ctx: Context,
    name: str,
    device: Optional[str] = None,
) -> str:
    """Gets detailed connection status and counters for the active PPP/VPN sessions of a user."""
    await ctx.info(f"Getting active PPP session: {name}")
    result = await execute_mikrotik_command(f"{_ACTIVE} print detail where name={_q(name)}", ctx, device=device)

    if not has_item_rows(result):
        return f"Active session for user '{name}' not found."

    return f"ACTIVE PPP SESSION ({name}):\n\n{result}"


@mcp.tool(name="disconnect_ppp_session", annotations=annotate(DESTRUCTIVE, "Disconnect PPP Session"))
async def mikrotik_disconnect_ppp_session(
    ctx: Context,
    name: str,
    device: Optional[str] = None,
) -> str:
    """Terminates every active PPP/VPN session of a user; the client may dial in again by itself."""
    await ctx.info(f"Disconnecting PPP session: {name}")
    where = f"name={_q(name)}"
    ids, refusal = await _ids(_ACTIVE, where, ctx, device)
    if refusal:
        return f"Failed to disconnect PPP session: {refusal}"
    if not ids:
        return f"Active session for user '{name}' not found."

    result = await execute_mikrotik_command(f"{_ACTIVE} remove {','.join(ids)}", ctx, device=device)
    if refused(result):
        return f"Failed to disconnect PPP session: {result.strip()}"

    # A client that dials in again is a new session with a new id, so only the ids that were there count.
    left, _ = await _ids(_ACTIVE, where, ctx, device)
    if set(ids) & set(left):
        return f"Failed to disconnect PPP session: the device reported no error but the session of '{name}' is still active."

    return f"PPP session '{name}' disconnected successfully ({len(ids)} session{'s' if len(ids) != 1 else ''})."


# ---------------------------------------------------------------------------
# PPP User Accounts (/ppp secret)
# ---------------------------------------------------------------------------

@mcp.tool(name="list_ppp_secrets", annotations=annotate(READ, "List PPP Secrets"))
async def mikrotik_list_ppp_secrets(
    ctx: Context,
    service: Optional[Service] = None,
    device: Optional[str] = None,
) -> str:
    """Lists configured PPP/VPN user accounts and assigned address configurations, without passwords."""
    await ctx.info("Listing PPP secrets")

    cmd = f"{_SECRET} print detail proplist={_SECRET_METADATA}"
    if service and service != "any":
        cmd += f" where service={_q(service)}"

    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if not has_item_rows(result):
        return "No PPP secrets found."

    return f"PPP SECRETS:\n\n{redact_sensitive_text(result)}"


@mcp.tool(name="get_ppp_secret", annotations=annotate(READ, "Get PPP Secret"))
async def mikrotik_get_ppp_secret(
    ctx: Context,
    name: str,
    device: Optional[str] = None,
) -> str:
    """Gets the configuration of the PPP/VPN user accounts with that name (one per service)."""
    await ctx.info(f"Getting PPP secret: {name}")
    result = await execute_mikrotik_command(f"{_SECRET} print detail where name={_q(name)}", ctx, device=device)

    if not has_item_rows(result):
        return f"PPP secret for user '{name}' not found."

    return f"PPP SECRET ({name}):\n\n{redact_sensitive_text(result)}"


@mcp.tool(name="create_ppp_secret", annotations=annotate(WRITE, "Create PPP Secret"))
async def mikrotik_create_ppp_secret(
    ctx: Context,
    name: str,
    password: str,
    service: Service = "any",
    profile: Optional[str] = None,
    local_address: Optional[str] = None,
    remote_address: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: bool = False,
    device: Optional[str] = None,
) -> str:
    """Creates a PPP/VPN user account; its password is stored on the router and never shown again.

    Notes:
        An account is unique by name and service, so one name can exist for two services.
        local_address, remote_address: one IP address each (RouterOS refuses subnets and pool names here).
    """
    await ctx.info(f"Creating PPP secret: name={name}, service={service}")

    pairs = [("name", name), ("password", password), ("service", _Word(service))]
    if profile:
        pairs.append(("profile", profile))
    if local_address:
        pairs.append(("local-address", local_address))
    if remote_address:
        pairs.append(("remote-address", remote_address))
    if comment:
        pairs.append(("comment", comment))
    pairs.append(("disabled", disabled))

    hide = _hide(password)
    result = await execute_mikrotik_command(f"{_SECRET} add {_terms(pairs, False)}", ctx, device=device, redact=hide)
    if refused(result):
        return f"Failed to create PPP secret: {result.strip()}"

    if await _missing(_SECRET, _terms(pairs, True), ctx, device, hide):
        return (
            "Failed to create PPP secret: the device reported no error but the account "
            f"'{name}' with these values is not there."
        )

    return f"PPP secret '{name}' created successfully."


@mcp.tool(name="update_ppp_secret", annotations=annotate(WRITE_IDEMPOTENT, "Update PPP Secret"))
async def mikrotik_update_ppp_secret(
    ctx: Context,
    name: str,
    password: Optional[str] = None,
    service: Optional[Service] = None,
    profile: Optional[str] = None,
    local_address: Optional[str] = None,
    remote_address: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: Optional[bool] = None,
    current_service: Optional[Service] = None,
    device: Optional[str] = None,
) -> str:
    """Updates an existing PPP/VPN user account's credentials, profile or addresses.

    Notes:
        service: the new service. current_service picks the account when several share the name.
        local_address, remote_address: "" removes the address.
    """
    assign, check = [], []
    if password is not None:
        assign.append(_term("password", password, False))
        check.append(_term("password", password, True))
    if service is not None:
        assign.append(_term("service", _Word(service), False))
    if profile is not None:
        assign.append(_term("profile", profile, False))
        check.append(_term("profile", profile, True))
    for key, value in (("local-address", local_address), ("remote-address", remote_address)):
        if value is None:
            continue
        if value == "":
            assign.append(f"!{key}")
            check.append(f"!{key}")
        else:
            assign.append(_term(key, value, False))
            check.append(_term(key, value, True))
    if comment is not None:
        assign.append(_term("comment", comment, False))
        if comment:  # `where comment=""` does not match an item without a comment
            check.append(_term("comment", comment, True))
    if disabled is not None:
        assign.append(_term("disabled", disabled, False))
        check.append(_term("disabled", disabled, True))

    if not assign:
        return "No updates specified."

    await ctx.info(f"Updating PPP secret: {name}")
    where, problem = await _find_secret(name, current_service, "current_service", ctx, device)
    if problem:
        return problem

    hide = _hide(password)
    result = await execute_mikrotik_command(
        f"{_SECRET} set [find where {where}] {' '.join(assign)}", ctx, device=device, redact=hide
    )
    if refused(result):
        return f"Failed to update PPP secret: {result.strip()}"

    # The secret may have changed its service: look for it under the new one.
    confirm = f"name={_q(name)}" + (f" service={_q(service)}" if service else (f" service={_q(current_service)}" if current_service else ""))
    if await _missing(_SECRET, " ".join([confirm, *check]), ctx, device, hide):
        return f"Failed to update PPP secret: the device reported no error but the new values are not present on '{name}'."

    return f"PPP secret '{name}' updated successfully."


@mcp.tool(name="remove_ppp_secret", annotations=annotate(DESTRUCTIVE, "Remove PPP Secret"))
async def mikrotik_remove_ppp_secret(
    ctx: Context,
    name: str,
    service: Optional[Service] = None,
    device: Optional[str] = None,
) -> str:
    """Removes a configured PPP/VPN user account by name (and service, when several accounts share the name)."""
    await ctx.info(f"Removing PPP secret: {name}")
    where, problem = await _find_secret(name, service, "service", ctx, device)
    if problem:
        return problem

    result = await execute_mikrotik_command(f"{_SECRET} remove [find where {where}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove PPP secret: {result.strip()}"

    if not await _missing(_SECRET, where, ctx, device):
        return f"Failed to remove PPP secret: the device reported no error but '{name}' is still there."

    return f"PPP secret '{name}' removed successfully."


@mcp.tool(name="list_ppp_profiles", annotations=annotate(READ, "List PPP Profiles"))
async def mikrotik_list_ppp_profiles(
    ctx: Context,
    device: Optional[str] = None,
) -> str:
    """Lists PPP/VPN profiles specifying encryption, DNS, limits and bridge assignments."""
    await ctx.info("Listing PPP profiles")
    result = await execute_mikrotik_command("/ppp profile print detail", ctx, device=device)

    if not has_item_rows(result):
        return "No PPP profiles found."

    return f"PPP PROFILES:\n\n{result}"


# ---------------------------------------------------------------------------
# Outgoing VPN Client Interfaces (/interface sstp/ovpn/l2tp-client)
# ---------------------------------------------------------------------------

def _no_l2tp_port(vpn_type: str, port) -> Optional[str]:
    if vpn_type == "l2tp" and port is not None:
        return "L2TP clients have no port setting (they use UDP 1701); port is for SSTP and OpenVPN."
    return None


@mcp.tool(name="list_vpn_clients", annotations=annotate(READ, "List VPN Clients"))
async def mikrotik_list_vpn_clients(
    ctx: Context,
    vpn_type: VpnType = "sstp",
    device: Optional[str] = None,
) -> str:
    """Lists configured outgoing VPN client tunnel interfaces of the specified protocol."""
    await ctx.info(f"Listing {vpn_type.upper()} client interfaces")
    result = await execute_mikrotik_command(f"/interface {vpn_type}-client print detail", ctx, device=device)

    if not has_item_rows(result):
        return f"No {vpn_type.upper()} client interfaces found."

    return f"{vpn_type.upper()} CLIENT INTERFACES:\n\n{redact_sensitive_text(result)}"


@mcp.tool(name="monitor_vpn_client", annotations=annotate(READ, "Monitor VPN Client"))
async def mikrotik_monitor_vpn_client(
    ctx: Context,
    name: str,
    vpn_type: VpnType = "sstp",
    device: Optional[str] = None,
) -> str:
    """Takes a real-time status snapshot of an outgoing VPN client connection."""
    await ctx.info(f"Monitoring {vpn_type.upper()} client: {name}")
    menu = f"/interface {vpn_type}-client"
    if await _missing(menu, f"name={_q(name)}", ctx, device):
        return f"{vpn_type.upper()} client '{name}' not found."

    result = await execute_mikrotik_command(f"{menu} monitor [find name={_q(name)}] once", ctx, device=device)
    stripped = result.strip()
    if "status:" not in stripped:
        return f"{vpn_type.upper()} client '{name}': the monitor returned no status."

    return f"{vpn_type.upper()} CLIENT STATUS ({name}):\n\n{stripped}"


@mcp.tool(name="create_vpn_client", annotations=annotate(WRITE, "Create VPN Client"))
async def mikrotik_create_vpn_client(
    ctx: Context,
    name: str,
    connect_to: str,
    user: str,
    password: str,
    vpn_type: VpnType = "sstp",
    port: Optional[Annotated[int, Field(ge=1, le=65535)]] = None,
    profile: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: bool = False,
    device: Optional[str] = None,
) -> str:
    """Creates an outgoing VPN client tunnel interface for SSTP, OpenVPN or L2TP; it dials as soon as it is enabled.

    Notes:
        port: SSTP and OpenVPN only. Certificates and cipher settings are not exposed.
    """
    if not _HOST_RE.fullmatch(connect_to):
        return f"Invalid connect_to host: '{connect_to}'"
    if problem := _no_l2tp_port(vpn_type, port):
        return problem

    await ctx.info(f"Creating {vpn_type.upper()} client: name={name}, connect-to={connect_to}")
    pairs = [("name", name), ("connect-to", connect_to), ("user", user), ("password", password)]
    if port is not None:
        pairs.append(("port", port))
    if profile:
        pairs.append(("profile", profile))
    if comment:
        pairs.append(("comment", comment))
    # Sent in both cases: RouterOS creates a client interface disabled unless it is told otherwise.
    pairs.append(("disabled", disabled))

    menu = f"/interface {vpn_type}-client"
    hide = _hide(password)
    result = await execute_mikrotik_command(f"{menu} add {_terms(pairs, False)}", ctx, device=device, redact=hide)
    if refused(result):
        return f"Failed to create {vpn_type.upper()} client: {result.strip()}"

    if await _missing(menu, _terms(pairs, True), ctx, device, hide):
        return (
            f"Failed to create {vpn_type.upper()} client: the device reported no error but "
            f"'{name}' with these values is not there."
        )

    return f"{vpn_type.upper()} client '{name}' created successfully."


@mcp.tool(name="update_vpn_client", annotations=annotate(WRITE_IDEMPOTENT, "Update VPN Client"))
async def mikrotik_update_vpn_client(
    ctx: Context,
    name: str,
    vpn_type: VpnType = "sstp",
    connect_to: Optional[str] = None,
    user: Optional[str] = None,
    password: Optional[str] = None,
    port: Optional[Annotated[int, Field(ge=1, le=65535)]] = None,
    profile: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: Optional[bool] = None,
    device: Optional[str] = None,
) -> str:
    """Updates an existing outgoing VPN client tunnel interface settings."""
    if connect_to and not _HOST_RE.fullmatch(connect_to):
        return f"Invalid connect_to host: '{connect_to}'"
    if problem := _no_l2tp_port(vpn_type, port):
        return problem

    pairs = []
    for key, value in (("connect-to", connect_to), ("user", user), ("password", password), ("port", port),
                       ("profile", profile)):
        if value is not None:
            pairs.append((key, value))
    if comment:
        pairs.append(("comment", comment))
    if disabled is not None:
        pairs.append(("disabled", disabled))
    # An empty comment clears it; `where comment=""` does not match, so it is set but not read back.
    assign = _terms(pairs, False) + (" comment=\"\"" if comment == "" else "")

    if not assign.strip():
        return "No updates specified."

    await ctx.info(f"Updating {vpn_type.upper()} client: {name}")
    menu = f"/interface {vpn_type}-client"
    target = f"name={_q(name)}"
    if await _missing(menu, target, ctx, device):
        return f"{vpn_type.upper()} client '{name}' not found."

    hide = _hide(password)
    result = await execute_mikrotik_command(f"{menu} set [find where {target}] {assign.strip()}", ctx, device=device, redact=hide)
    if refused(result):
        return f"Failed to update {vpn_type.upper()} client: {result.strip()}"

    if pairs and await _missing(menu, f"{target} {_terms(pairs, True)}", ctx, device, hide):
        return (
            f"Failed to update {vpn_type.upper()} client: the device reported no error but "
            f"the new values are not present on '{name}'."
        )

    return f"{vpn_type.upper()} client '{name}' updated successfully."


@mcp.tool(name="remove_vpn_client", annotations=annotate(DESTRUCTIVE, "Remove VPN Client"))
async def mikrotik_remove_vpn_client(
    ctx: Context,
    name: str,
    vpn_type: VpnType = "sstp",
    device: Optional[str] = None,
) -> str:
    """Removes an outgoing VPN client tunnel interface by name."""
    await ctx.info(f"Removing {vpn_type.upper()} client: {name}")
    menu = f"/interface {vpn_type}-client"
    target = f"name={_q(name)}"
    if await _missing(menu, target, ctx, device):
        return f"{vpn_type.upper()} client '{name}' not found."

    result = await execute_mikrotik_command(f"{menu} remove [find where {target}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove {vpn_type.upper()} client: {result.strip()}"

    if not await _missing(menu, target, ctx, device):
        return f"Failed to remove {vpn_type.upper()} client: the device reported no error but '{name}' is still there."

    return f"{vpn_type.upper()} client '{name}' removed successfully."


# ---------------------------------------------------------------------------
# VPN Server Settings (/interface sstp/ovpn/l2tp-server server)
# ---------------------------------------------------------------------------

@mcp.tool(name="get_vpn_server_settings", annotations=annotate(READ, "Get VPN Server Settings"))
async def mikrotik_get_vpn_server_settings(
    ctx: Context,
    vpn_type: VpnType = "sstp",
    name: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Inspects the VPN server listening configuration, ciphers and status; OpenVPN has one entry per named server."""
    await ctx.info(f"Getting {vpn_type.upper()} server settings")

    cmd = f"{_SERVER[vpn_type]} print"
    if name and vpn_type == "ovpn":
        cmd += f" where name={_q(name)}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result.strip() or (vpn_type == "ovpn" and not has_item_rows(result)):
        return f"No {vpn_type.upper()} server configuration found."

    return f"{vpn_type.upper()} SERVER SETTINGS:\n\n{redact_sensitive_text(result.strip())}"


@mcp.tool(name="update_vpn_server_settings", annotations=annotate(WRITE_IDEMPOTENT, "Update VPN Server Settings"))
async def mikrotik_update_vpn_server_settings(
    ctx: Context,
    vpn_type: VpnType = "sstp",
    name: Optional[str] = None,
    enabled: Optional[bool] = None,
    port: Optional[Annotated[int, Field(ge=1, le=65535)]] = None,
    default_profile: Optional[str] = None,
    certificate: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Updates VPN server listening properties, enabled status and default profile; enabling opens its port.

    Notes:
        name: required for OpenVPN (RouterOS 7 has named OpenVPN servers; they are not created here), not for SSTP or L2TP.
        L2TP has no port or certificate setting.
    """
    label = f"{vpn_type.upper()} server"
    if vpn_type == "ovpn" and not name:
        return f"Failed to update {label} settings: OpenVPN servers are named entries on RouterOS 7, pass name (see get_vpn_server_settings)."
    if vpn_type != "ovpn" and name:
        return f"Failed to update {label} settings: name is only for OpenVPN; {vpn_type.upper()} has a single server."
    if vpn_type == "l2tp" and (port is not None or certificate is not None):
        return f"Failed to update {label} settings: the L2TP server has no port or certificate setting (it listens on UDP 1701)."

    assign, expect = [], {}
    if enabled is not None:
        if vpn_type == "ovpn":  # a named OpenVPN server is switched with `disabled`
            assign.append(f"disabled={'no' if enabled else 'yes'}")
        else:
            assign.append(f"enabled={'yes' if enabled else 'no'}")
        expect["enabled"] = "true" if enabled else "false"
    if port is not None:
        assign.append(f"port={port}")
        expect["port"] = str(port)
    if default_profile is not None:
        assign.append(f"default-profile={_q(default_profile)}")
        expect["default-profile"] = default_profile
    if certificate is not None:
        assign.append(f"certificate={_q(certificate)}")
        expect["certificate"] = certificate

    if not assign:
        return "No updates specified."

    await ctx.info(f"Updating {label} settings")
    menu = _SERVER[vpn_type]
    target = f"name={_q(name)}" if vpn_type == "ovpn" else None
    if target and await _missing(menu, target, ctx, device):
        return f"OVPN server '{name}' not found."

    selector = f"[find where {target}] " if target else ""
    result = await execute_mikrotik_command(f"{menu} set {selector}{' '.join(assign)}", ctx, device=device)
    if refused(result):
        return f"Failed to update {label} settings: {result.strip()}"

    if target:
        checks = [target]
        if "enabled" in expect:
            checks.append(f"disabled={'no' if enabled else 'yes'}")
        if port is not None:
            checks.append(f"port={port}")
        if default_profile is not None:
            checks.append(f"default-profile={_q(default_profile)}")
        if certificate is not None:
            checks.append(f"certificate={_q(certificate)}")
        landed = not await _missing(menu, " ".join(checks), ctx, device)
    else:
        script = "; ".join(f':put ("{prop}=" . [:tostr [{menu} get {prop}]])' for prop in expect)
        answer = await execute_mikrotik_command(script, ctx, device=device)
        held = dict(line.strip().split("=", 1) for line in answer.splitlines() if "=" in line)
        landed = all(held.get(prop) == value for prop, value in expect.items())
    if not landed:
        return f"Failed to update {label} settings: the device reported no error but the new values are not present."

    return f"{label} settings updated successfully."
