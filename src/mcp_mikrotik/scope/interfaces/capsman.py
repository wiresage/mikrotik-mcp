"""CAPsMAN for the RouterOS 7 Wi-Fi package: the controller (/interface wifi capsman, configuration, provisioning,
capsman remote-cap) and the access point side (/interface wifi cap). Issue #260.

Only the `/interface wifi` menu of RouterOS 7.13 and later is handled. `wifiwave2` (its name before 7.13) and the
CAPsMAN of the legacy wireless package (`/caps-man`) are different menus.

RouterOS behaviour these tools rely on, checked on 7.24.7 and 7.25.2:
- A `set` with one invalid argument changes nothing at all, so a refusal never leaves half a change behind.
- `where` does not compare lists the same way on every release (`supported-bands="5ghz-ax,5ghz-ac"` matches on
  7.25.2, not on 7.24.7), and only 7.25.2 matches a lower-case MAC. Lists are read back with `get` and compared
  here, and MAC addresses are sent in upper case.
- `print` never shows a passphrase, also not one written into a configuration as `security.passphrase`.
- Removing a configuration that a provisioning rule names leaves the rule pointing at a dangling id, so
  remove_wifi_configuration refuses while a rule or an interface uses it.
"""

import re
from typing import Annotated, Dict, List, Literal, Optional

from mcp.server.mcpserver import Context
from pydantic import Field

from ...app import mcp, READ, WRITE, WRITE_IDEMPOTENT, DESTRUCTIVE, annotate
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import refused, is_missing
from .._shared.selectors import has_item_rows

_WIFI = "/interface wifi"
_CAPSMAN = f"{_WIFI} capsman"
_REMOTE_CAPS = f"{_CAPSMAN} remote-cap"
_CONFIG = f"{_WIFI} configuration"
_PROVISIONING = f"{_WIFI} provisioning"
_CAP = f"{_WIFI} cap"

_NO_WIFI = (
    "Error: this router has no RouterOS 7 Wi-Fi menu (/interface wifi, RouterOS 7.13 or later). "
    "The CAPsMAN of the legacy wireless package (/caps-man) is not supported."
)

Band = Literal[
    "2ghz-g", "2ghz-n", "2ghz-ax", "2ghz-be", "5ghz-a", "5ghz-n", "5ghz-ac", "5ghz-ax", "5ghz-be", "6ghz-ax", "6ghz-be"
]
Width = Literal[
    "20mhz", "20/40mhz", "20/40mhz-Ce", "20/40mhz-eC", "20/40/80mhz", "20/40/80+80mhz", "20/40/80/160mhz",
    "20/40/80/160/320mhz",
]

_ID_RE = re.compile(r"^\*[0-9A-Fa-f]+$")
_ID_ROW_RE = re.compile(r"^\s*\*[0-9A-Fa-f]+\s", re.MULTILINE)  # a `print detail show-ids` row
_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")
# An item of a list goes into a quoted comma list as it is: printable ASCII without the comma and the characters
# RouterOS reads as syntax inside quotes.
_NAME_ITEM_RE = re.compile(r'^[ -~]+$')
_FORBIDDEN_IN_ITEM = (",", '"', "\\", "$")
_HOST_RE = re.compile(r"^[A-Za-z0-9._:-]+$")  # an IPv4 or IPv6 address, or a DNS name
_RANGE_RE = re.compile(r"^[0-9A-Fa-f.:]+-[0-9A-Fa-f.:]+$")  # RouterOS takes ranges only, also for a single address
_FREQUENCY_RE = re.compile(r"^\d{3,5}(-\d{3,5}(:\d{1,3})?)?$")


def _no_wifi(result: str) -> bool:
    return "bad command name" in result.lower()


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _list_error(param: str, values: List[str], pattern: re.Pattern, example: str) -> Optional[str]:
    bad = [v for v in values if not pattern.match(v) or any(c in v for c in _FORBIDDEN_IN_ITEM)]
    if bad:
        return f"Error: {param} has values RouterOS cannot take as list items: {bad}. Give each one like {example}."
    return None


def _unique(values: List[str]) -> List[str]:
    return list(dict.fromkeys(values))


def _list_arg(prop: str, values: List[str]) -> str:
    """The argument that sets a list property; an empty list unsets it."""
    return f'{prop}="{",".join(_unique(values))}"' if values else f"!{prop}"


async def _read(menu: str, item: str, props: List[str], ctx: Context, device: Optional[str]) -> Dict[str, str]:
    """Reads properties with `get` in one command. A list comes back joined with ';', a boolean as true/false and
    an unset property as ''. ``item`` is empty for a settings menu such as /interface wifi capsman."""
    target = f" {item}" if item else ""
    script = "; ".join(f':put ("{prop}=" . [:tostr [{menu} get{target} {prop}]])' for prop in props)
    output = await execute_mikrotik_command(script, ctx, device=device)
    values: Dict[str, str] = {}
    for line in output.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key in props:
            values[key] = value.strip()
    return values


def _not_applied(values: Dict[str, str], scalars: Dict[str, str], lists: Dict[str, List[str]]) -> List[str]:
    """The properties whose value on the device is not the one that was set."""
    wrong = [prop for prop, wanted in scalars.items() if values.get(prop) != wanted]
    for prop, wanted in lists.items():
        held = [v for v in values.get(prop, "").split(";") if v]
        if sorted(held) != sorted(_unique(wanted)):
            wrong.append(prop)
    return wrong


# --------------------------------------------------------------------------------------------- the controller


@mcp.tool(name="get_wifi_capsman", annotations=annotate(READ, "Get CAPsMAN Settings"))
async def mikrotik_get_wifi_capsman(ctx: Context, device: Optional[str] = None) -> str:
    """Shows the RouterOS 7 Wi-Fi controller (CAPsMAN) settings: whether it runs, where it listens and its certificates."""
    await ctx.info("Reading CAPsMAN settings")
    result = await execute_mikrotik_command(f"{_CAPSMAN} print", ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    return f"CAPSMAN SETTINGS:\n\n{result.strip()}"


@mcp.tool(name="set_wifi_capsman", annotations=annotate(WRITE_IDEMPOTENT, "Set CAPsMAN Settings"))
async def mikrotik_set_wifi_capsman(
    ctx: Context,
    enabled: Optional[bool] = None,
    interfaces: Optional[List[str]] = None,
    ca_certificate: Optional[str] = None,
    certificate: Optional[str] = None,
    require_peer_certificate: Optional[bool] = None,
    upgrade_policy: Optional[Literal["none", "suggest-same-version", "require-same-version"]] = None,
    device: Optional[str] = None,
) -> str:
    """Turns the RouterOS 7 Wi-Fi controller (CAPsMAN) on or off and sets where it listens and how CAPs authenticate.

    Notes:
        interfaces: interfaces or interface lists to listen on, e.g. ["bridge1"] or ["all"]; [] unsets it
        ca_certificate, certificate: "auto" lets CAPsMAN create them, needed before CAPs can lock to it
    """
    await ctx.info("Updating CAPsMAN settings")
    args: List[str] = []
    scalars: Dict[str, str] = {}
    lists: Dict[str, List[str]] = {}
    if enabled is not None:
        args.append(f"enabled={_yes_no(enabled)}")
        scalars["enabled"] = _yes_no(enabled)
    if interfaces is not None:
        error = _list_error("interfaces", interfaces, _NAME_ITEM_RE, '"bridge1"')
        if error:
            return error
        args.append(_list_arg("interfaces", interfaces))
        lists["interfaces"] = interfaces
    if ca_certificate is not None:
        args.append(f'ca-certificate="{ros_quoted(ca_certificate)}"')
        scalars["ca-certificate"] = ca_certificate
    if certificate is not None:
        args.append(f'certificate="{ros_quoted(certificate)}"')
        scalars["certificate"] = certificate
    if require_peer_certificate is not None:
        args.append(f"require-peer-certificate={_yes_no(require_peer_certificate)}")
        scalars["require-peer-certificate"] = str(require_peer_certificate).lower()
    if upgrade_policy:
        args.append(f"upgrade-policy={upgrade_policy}")
        scalars["upgrade-policy"] = upgrade_policy
    if not args:
        return "No updates specified."

    result = await execute_mikrotik_command(f"{_CAPSMAN} set " + " ".join(args), ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    if refused(result):
        return f"Failed to update CAPsMAN settings: {result.strip()}"

    values = await _read(_CAPSMAN, "", [*scalars, *lists], ctx, device)
    wrong = _not_applied(values, scalars, lists)
    if wrong:
        return (
            "Failed to update CAPsMAN settings: the device reported no error but does not hold the new value of "
            f"{', '.join(wrong)}."
        )
    details = await execute_mikrotik_command(f"{_CAPSMAN} print", ctx, device=device)
    return f"CAPsMAN settings updated successfully:\n\n{details.strip()}"


@mcp.tool(name="list_wifi_remote_caps", annotations=annotate(READ, "List CAPsMAN Access Points"))
async def mikrotik_list_wifi_remote_caps(ctx: Context, device: Optional[str] = None) -> str:
    """Lists the access points (CAPs) registered with this router's CAPsMAN: address, identity, board, version and state."""
    await ctx.info("Listing CAPsMAN access points")
    result = await execute_mikrotik_command(f"{_REMOTE_CAPS} print detail", ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    if has_item_rows(result):
        return f"CAPSMAN ACCESS POINTS:\n\n{result.strip()}"
    enabled = (await execute_mikrotik_command(f":put [{_CAPSMAN} get enabled]", ctx, device=device)).strip()
    if enabled == "no":
        return "No access points are registered: CAPsMAN is disabled on this router (set_wifi_capsman enabled=true)."
    return "No access points are registered with this CAPsMAN."


# ------------------------------------------------------------------------------------- configuration profiles


def _configuration_fields(
    ssid: Optional[str],
    country: Optional[str],
    mode: Optional[str],
    manager: Optional[str],
    security: Optional[str],
    channel_band: Optional[str],
    channel_width: Optional[str],
    channel_frequency: Optional[List[str]],
    datapath_bridge: Optional[str],
    datapath_vlan_id: Optional[int],
    hide_ssid: Optional[bool],
    comment: Optional[str],
):
    """The arguments to send, the `where` conditions that confirm the scalar ones, and the lists to read back."""
    args: List[str] = []
    where: List[str] = []
    lists: Dict[str, List[str]] = {}

    def same(arg: str) -> None:  # the argument also serves as its own check
        args.append(arg)
        where.append(arg)

    for prop, value in (("ssid", ssid), ("country", country), ("security", security),
                        ("datapath.bridge", datapath_bridge), ("comment", comment)):
        if value is not None:
            same(f'{prop}="{ros_quoted(value)}"')
    for prop, value in (("mode", mode), ("manager", manager), ("channel.band", channel_band),
                        ("channel.width", channel_width)):
        if value:
            same(f'{prop}="{value}"')
    if channel_frequency is not None:
        error = _list_error("channel_frequency", channel_frequency, _FREQUENCY_RE, '"5180" or "5200-5240"')
        if error:
            return None, None, None, error
        args.append(_list_arg("channel.frequency", channel_frequency))
        lists["channel.frequency"] = channel_frequency
    if datapath_vlan_id is not None:
        same(f"datapath.vlan-id={datapath_vlan_id}")
    if hide_ssid is not None:
        same(f"hide-ssid={_yes_no(hide_ssid)}")
    return args, where, lists, None


async def _configuration_not_applied(
    name: str, where: List[str], lists: Dict[str, List[str]], ctx: Context, device: Optional[str]
) -> Optional[str]:
    """None when the profile holds every value, else what is missing."""
    selector = f'name="{ros_quoted(name)}"'
    count = await execute_mikrotik_command(
        f"{_CONFIG} print count-only where " + " ".join([selector, *where]), ctx, device=device
    )
    if count.strip() != "1":
        return "the new values are not all present"
    if lists:
        values = await _read(_CONFIG, f"[find where {selector}]", list(lists), ctx, device)
        wrong = _not_applied(values, {}, lists)
        if wrong:
            return f"it does not hold the new value of {', '.join(wrong)}"
    return None


@mcp.tool(name="create_wifi_configuration", annotations=annotate(WRITE, "Create Wi-Fi Configuration"))
async def mikrotik_create_wifi_configuration(
    ctx: Context,
    name: str,
    ssid: Optional[str] = None,
    country: Optional[str] = None,
    mode: Optional[Literal["ap", "station", "station-bridge", "station-pseudobridge"]] = None,
    manager: Optional[Literal["capsman", "local", "capsman-or-local"]] = None,
    security: Optional[str] = None,
    channel_band: Optional[Band] = None,
    channel_width: Optional[Width] = None,
    channel_frequency: Optional[List[str]] = None,
    datapath_bridge: Optional[str] = None,
    datapath_vlan_id: Optional[Annotated[int, Field(ge=1, le=4095)]] = None,
    hide_ssid: Optional[bool] = None,
    comment: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Creates a RouterOS 7 Wi-Fi configuration profile (/interface wifi configuration) for CAPsMAN or local radios.

    Notes:
        country: as RouterOS spells it, case-sensitive, e.g. "Netherlands" or "United States"
        security: the name of a security profile (create_wireless_security_profile); the passphrase stays there
        channel_frequency: MHz values or ranges, e.g. ["5180", "5200-5240"]
    """
    await ctx.info(f"Creating Wi-Fi configuration: {name}")
    args, where, lists, error = _configuration_fields(
        ssid, country, mode, manager, security, channel_band, channel_width,
        channel_frequency or None,  # an empty list unsets, and a new profile has nothing to unset
        datapath_bridge, datapath_vlan_id, hide_ssid, comment,
    )
    if error:
        return error

    # a name that is taken is refused by RouterOS itself ("failure: must use unique name")
    result = await execute_mikrotik_command(
        f'{_CONFIG} add name="{ros_quoted(name)}"' + "".join(f" {a}" for a in args), ctx, device=device
    )
    if _no_wifi(result):
        return _NO_WIFI
    if refused(result):
        return f"Failed to create Wi-Fi configuration: {result.strip()}"
    problem = await _configuration_not_applied(name, where, lists, ctx, device)
    if problem:
        return f"Failed to create Wi-Fi configuration '{name}': the device reported no error but {problem}."
    details = await execute_mikrotik_command(f'{_CONFIG} print detail where name="{ros_quoted(name)}"', ctx, device=device)
    return f"Wi-Fi configuration '{name}' created successfully:\n\n{details.strip()}"


@mcp.tool(name="list_wifi_configurations", annotations=annotate(READ, "List Wi-Fi Configurations"))
async def mikrotik_list_wifi_configurations(ctx: Context, device: Optional[str] = None) -> str:
    """Lists the RouterOS 7 Wi-Fi configuration profiles (passphrases are never shown)."""
    await ctx.info("Listing Wi-Fi configurations")
    result = await execute_mikrotik_command(f"{_CONFIG} print detail", ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    if not has_item_rows(result):
        return "No Wi-Fi configuration profiles found."
    return f"WI-FI CONFIGURATIONS:\n\n{result.strip()}"


@mcp.tool(name="update_wifi_configuration", annotations=annotate(WRITE_IDEMPOTENT, "Update Wi-Fi Configuration"))
async def mikrotik_update_wifi_configuration(
    ctx: Context,
    name: str,
    new_name: Optional[str] = None,
    ssid: Optional[str] = None,
    country: Optional[str] = None,
    mode: Optional[Literal["ap", "station", "station-bridge", "station-pseudobridge"]] = None,
    manager: Optional[Literal["capsman", "local", "capsman-or-local"]] = None,
    security: Optional[str] = None,
    channel_band: Optional[Band] = None,
    channel_width: Optional[Width] = None,
    channel_frequency: Optional[List[str]] = None,
    datapath_bridge: Optional[str] = None,
    datapath_vlan_id: Optional[Annotated[int, Field(ge=1, le=4095)]] = None,
    hide_ssid: Optional[bool] = None,
    comment: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Changes a RouterOS 7 Wi-Fi configuration profile; CAPsMAN pushes the change to the radios that use it.

    Notes:
        channel_frequency: [] unsets it; the other fields take the same values as in create_wifi_configuration
    """
    await ctx.info(f"Updating Wi-Fi configuration: {name}")
    args, where, lists, error = _configuration_fields(
        ssid, country, mode, manager, security, channel_band, channel_width, channel_frequency,
        datapath_bridge, datapath_vlan_id, hide_ssid, comment,
    )
    if error:
        return error
    if new_name:
        args.insert(0, f'name="{ros_quoted(new_name)}"')
    if not args:
        return "No updates specified."

    selector = f'name="{ros_quoted(name)}"'
    if await is_missing(_CONFIG, selector, ctx, device, execute_mikrotik_command):
        return f"Wi-Fi configuration '{name}' not found."
    result = await execute_mikrotik_command(f"{_CONFIG} set [find where {selector}] " + " ".join(args), ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    if refused(result):
        return f"Failed to update Wi-Fi configuration: {result.strip()}"
    current = new_name or name
    problem = await _configuration_not_applied(current, where, lists, ctx, device)
    if problem:
        return f"Failed to update Wi-Fi configuration '{name}': the device reported no error but {problem}."
    details = await execute_mikrotik_command(f'{_CONFIG} print detail where name="{ros_quoted(current)}"', ctx, device=device)
    return f"Wi-Fi configuration '{current}' updated successfully:\n\n{details.strip()}"


@mcp.tool(name="remove_wifi_configuration", annotations=annotate(DESTRUCTIVE, "Remove Wi-Fi Configuration"))
async def mikrotik_remove_wifi_configuration(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Removes a RouterOS 7 Wi-Fi configuration profile that no provisioning rule or interface uses."""
    await ctx.info(f"Removing Wi-Fi configuration: {name}")
    quoted = ros_quoted(name)
    selector = f'name="{quoted}"'
    if await is_missing(_CONFIG, selector, ctx, device, execute_mikrotik_command):
        return f"Wi-Fi configuration '{name}' not found."

    # RouterOS removes a profile that a provisioning rule names and leaves the rule pointing at a dangling id
    users = await execute_mikrotik_command(
        f':foreach i in=[{_PROVISIONING} find where master-configuration="{quoted}"] do={{:put ("rule " . $i)}}; '
        f':foreach i in=[{_PROVISIONING} find] do={{:local s [{_PROVISIONING} get $i slave-configurations]; '
        f':if ([:typeof [:find $s "{quoted}"]] != "nil") do={{:put ("rule " . $i)}}}}; '
        f':foreach i in=[{_WIFI} find where configuration="{quoted}"] do={{:put ("interface " . [{_WIFI} get $i name])}}',
        ctx, device=device,
    )
    lines = [line.strip() for line in users.splitlines() if line.strip()]
    if any(not line.startswith(("rule *", "interface ")) for line in lines):
        return f"Failed to check what uses Wi-Fi configuration '{name}': {users.strip()}"
    if lines:
        return (
            f"Cannot remove Wi-Fi configuration '{name}': it is used by {', '.join(_unique(lines))}. "
            "Change or remove those first (remove_wifi_provisioning_rule)."
        )

    result = await execute_mikrotik_command(f"{_CONFIG} remove [find where {selector}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove Wi-Fi configuration: {result.strip()}"
    if not await is_missing(_CONFIG, selector, ctx, device, execute_mikrotik_command):
        return f"Failed to remove Wi-Fi configuration: the device reported no error but '{name}' is still there."
    return f"Wi-Fi configuration '{name}' removed successfully."


# ---------------------------------------------------------------------------------------- provisioning rules


@mcp.tool(name="create_wifi_provisioning_rule", annotations=annotate(WRITE, "Create CAPsMAN Provisioning Rule"))
async def mikrotik_create_wifi_provisioning_rule(
    ctx: Context,
    action: Literal["create-dynamic-enabled", "create-enabled", "create-disabled", "use-network-config", "none"],
    master_configuration: Optional[str] = None,
    slave_configurations: Optional[List[str]] = None,
    supported_bands: Optional[List[Band]] = None,
    radio_mac: Optional[str] = None,
    identity_regexp: Optional[str] = None,
    address_ranges: Optional[List[str]] = None,
    name_format: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: bool = False,
    device: Optional[str] = None,
) -> str:
    """Adds a CAPsMAN provisioning rule (/interface wifi provisioning) that gives matching access point radios a configuration.

    Notes:
        Rules are checked in order and the first match wins; a new rule goes last. A rule without radio_mac,
            identity_regexp, address_ranges or supported_bands matches every radio.
        slave_configurations: extra virtual APs (e.g. a guest SSID) created next to the master configuration
        address_ranges: the CAP's address, always as a range, e.g. ["10.0.0.10-10.0.0.50"]
    """
    await ctx.info(f"Creating Wi-Fi provisioning rule: action={action}")
    args: List[str] = [f'action="{action}"']
    where: List[str] = [f'action="{action}"']
    lists: Dict[str, List[str]] = {}
    if radio_mac is not None:
        if not _MAC_RE.match(radio_mac):
            return f"Error: radio_mac must look like AA:BB:CC:DD:EE:FF (got '{radio_mac}')."
        mac = radio_mac.upper()  # RouterOS 7.24 matches only the stored upper-case form in a where clause
        args.append(f"radio-mac={mac}")
        where.append(f"radio-mac={mac}")
    for param, prop, values, pattern, example in (
        ("slave_configurations", "slave-configurations", slave_configurations, _NAME_ITEM_RE, '"guest"'),
        ("supported_bands", "supported-bands", supported_bands, _NAME_ITEM_RE, '"5ghz-ax"'),
        ("address_ranges", "address-ranges", address_ranges, _RANGE_RE, '"10.0.0.10-10.0.0.50"'),
    ):
        if values:
            error = _list_error(param, list(values), pattern, example)
            if error:
                return error
            args.append(_list_arg(prop, list(values)))
            lists[prop] = list(values)
    for prop, value in (("master-configuration", master_configuration), ("identity-regexp", identity_regexp),
                        ("name-format", name_format), ("comment", comment)):
        if value is not None:
            arg = f'{prop}="{ros_quoted(value)}"'
            args.append(arg)
            where.append(arg)
    if disabled:
        args.append("disabled=yes")
    # the disabled flag of a rule matches only in its bare form: `where disabled=no` counts 0 for an enabled rule
    where.append("disabled" if disabled else "!disabled")

    # :put [add] prints the new rule's id; anything else is RouterOS refusing the rule
    result = (await execute_mikrotik_command(f":put [{_PROVISIONING} add {' '.join(args)}]", ctx, device=device)).strip()
    if _no_wifi(result):
        return _NO_WIFI
    if not _ID_RE.match(result):
        return f"Failed to create provisioning rule: {result or 'the device returned no id'}"
    rule_id = result
    count = await execute_mikrotik_command(
        f"{_PROVISIONING} print count-only where .id={rule_id} " + " ".join(where), ctx, device=device
    )
    problem = None if count.strip() == "1" else "the new values are not all present"
    if problem is None and lists:
        wrong = _not_applied(await _read(_PROVISIONING, rule_id, list(lists), ctx, device), {}, lists)
        problem = f"it does not hold the new value of {', '.join(wrong)}" if wrong else None
    if problem:
        return f"Failed to create provisioning rule {rule_id}: the device reported no error but {problem}."
    details = await execute_mikrotik_command(f"{_PROVISIONING} print detail show-ids where .id={rule_id}", ctx, device=device)
    return f"Provisioning rule {rule_id} created successfully:\n\n{details.strip()}"


@mcp.tool(name="list_wifi_provisioning_rules", annotations=annotate(READ, "List CAPsMAN Provisioning Rules"))
async def mikrotik_list_wifi_provisioning_rules(ctx: Context, device: Optional[str] = None) -> str:
    """Lists the CAPsMAN provisioning rules in the order they are checked, each with the id remove_wifi_provisioning_rule takes."""
    await ctx.info("Listing Wi-Fi provisioning rules")
    result = await execute_mikrotik_command(f"{_PROVISIONING} print detail show-ids", ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    if not _ID_ROW_RE.search(result):
        return "No CAPsMAN provisioning rules found."
    return f"CAPSMAN PROVISIONING RULES (first match wins):\n\n{result.strip()}"


@mcp.tool(name="remove_wifi_provisioning_rule", annotations=annotate(DESTRUCTIVE, "Remove CAPsMAN Provisioning Rule"))
async def mikrotik_remove_wifi_provisioning_rule(ctx: Context, rule_id: str, device: Optional[str] = None) -> str:
    """Removes a CAPsMAN provisioning rule by its id (e.g. "*1", from list_wifi_provisioning_rules)."""
    await ctx.info(f"Removing Wi-Fi provisioning rule: {rule_id}")
    if not _ID_RE.match(rule_id):
        return f"Error: rule_id must be an item id like '*1' (got '{rule_id}')."
    if await is_missing(_PROVISIONING, f".id={rule_id}", ctx, device, execute_mikrotik_command):
        return f"Provisioning rule '{rule_id}' not found."
    result = await execute_mikrotik_command(f"{_PROVISIONING} remove {rule_id}", ctx, device=device)
    if refused(result):
        return f"Failed to remove provisioning rule: {result.strip()}"
    if not await is_missing(_PROVISIONING, f".id={rule_id}", ctx, device, execute_mikrotik_command):
        return f"Failed to remove provisioning rule: the device reported no error but '{rule_id}' is still there."
    return f"Provisioning rule '{rule_id}' removed successfully."


# ------------------------------------------------------------------------------------- the access point side


@mcp.tool(name="get_wifi_cap", annotations=annotate(READ, "Get CAP Settings"))
async def mikrotik_get_wifi_cap(ctx: Context, device: Optional[str] = None) -> str:
    """Shows this router's CAP settings (RouterOS 7 Wi-Fi): whether a controller manages it and which one it uses."""
    await ctx.info("Reading CAP settings")
    result = await execute_mikrotik_command(f"{_CAP} print", ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    return f"CAP SETTINGS:\n\n{result.strip()}"


@mcp.tool(name="set_wifi_cap", annotations=annotate(WRITE_IDEMPOTENT, "Set CAP Settings"))
async def mikrotik_set_wifi_cap(
    ctx: Context,
    enabled: Optional[bool] = None,
    discovery_interfaces: Optional[List[str]] = None,
    caps_man_addresses: Optional[List[str]] = None,
    certificate: Optional[str] = None,
    lock_to_caps_man: Optional[bool] = None,
    device: Optional[str] = None,
) -> str:
    """Makes this router a CAP of a RouterOS 7 Wi-Fi controller (CAPsMAN), or stops it being one.

    Notes:
        discovery_interfaces: where to look for the controller, e.g. ["bridge1"]; [] unsets it, like caps_man_addresses
        caps_man_addresses: controller addresses or DNS names, for a controller outside the local network
        lock_to_caps_man: needs certificate="request" (or a certificate name)
    """
    await ctx.info("Updating CAP settings")
    args: List[str] = []
    scalars: Dict[str, str] = {}
    lists: Dict[str, List[str]] = {}
    if enabled is not None:
        args.append(f"enabled={_yes_no(enabled)}")
        scalars["enabled"] = _yes_no(enabled)
    for param, prop, values, pattern, example in (
        ("discovery_interfaces", "discovery-interfaces", discovery_interfaces, _NAME_ITEM_RE, '"bridge1"'),
        ("caps_man_addresses", "caps-man-addresses", caps_man_addresses, _HOST_RE, '"192.168.88.1"'),
    ):
        if values is not None:
            error = _list_error(param, values, pattern, example)
            if error:
                return error
            args.append(_list_arg(prop, values))
            lists[prop] = values
    if certificate is not None:
        args.append(f'certificate="{ros_quoted(certificate)}"')
        scalars["certificate"] = certificate
    if lock_to_caps_man is not None:
        args.append(f"lock-to-caps-man={_yes_no(lock_to_caps_man)}")
        scalars["lock-to-caps-man"] = str(lock_to_caps_man).lower()
    if not args:
        return "No updates specified."

    result = await execute_mikrotik_command(f"{_CAP} set " + " ".join(args), ctx, device=device)
    if _no_wifi(result):
        return _NO_WIFI
    if refused(result):
        return f"Failed to update CAP settings: {result.strip()}"
    values = await _read(_CAP, "", [*scalars, *lists], ctx, device)
    wrong = _not_applied(values, scalars, lists)
    if wrong:
        return (
            "Failed to update CAP settings: the device reported no error but does not hold the new value of "
            f"{', '.join(wrong)}."
        )
    details = await execute_mikrotik_command(f"{_CAP} print", ctx, device=device)
    return f"CAP settings updated successfully:\n\n{details.strip()}"
