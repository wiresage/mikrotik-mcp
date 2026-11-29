import re
from typing import Annotated, List, Literal, Optional, Dict, Any

from pydantic import Field

from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from ...app import mcp, READ, WRITE, WRITE_IDEMPOTENT, DESTRUCTIVE, annotate
from .._shared.selectors import has_item_rows
from .._shared.results import refused, is_missing, raise_if_routeros_error

_INTERFACE_NAME_RE = re.compile(r"^[a-zA-Z0-9_./-]+$")
_INTERFACE_NAME_VALUE_RE = re.compile(r'name="([^"]+)"')


async def mikrotik_detect_wireless_interface_type(ctx: Context, device: Optional[str] = None) -> Optional[str]:
    """
    Detects the wireless interface type based on RouterOS version.

    Returns:
        The appropriate wireless interface command path or None if not supported
    """
    await ctx.info("Detecting wireless interface type")

    # Try different wireless interface types in order of preference
    interface_types = [
        "/interface wifi",  # RouterOS v7.x (newest)
        "/interface wifiwave2",  # RouterOS v7.x (alternative)
        "/interface wireless",  # RouterOS v6.x
        "/interface wlan"  # Older versions
    ]

    # A menu can exist but be empty (the v7 ``wifi`` menu answers ``0`` on routers
    # that still run the legacy ``wireless`` package), so prefer a menu that
    # actually has interfaces and keep the first supported one as a fallback.
    fallback: Optional[str] = None

    for interface_type in interface_types:
        try:
            await ctx.debug(f"Testing interface type: {interface_type}")

            # Use a simpler test command that's less likely to hang
            test_cmd = f"{interface_type} print count-only"
            result = await execute_mikrotik_command(test_cmd, ctx, device=device)

            await ctx.debug(f"Result for {interface_type}: {result}")

            # Check for specific error patterns
            if result and isinstance(result, str):
                result_lower = result.lower()
                if ("bad command name" in result_lower or
                        "failure:" in result_lower or
                        "no such command prefix" in result_lower or
                        "invalid command name" in result_lower):
                    await ctx.debug(f"Interface type {interface_type} not supported")
                    continue
                else:
                    # If we get a numeric result or no error, this type is supported
                    stripped = result.strip()
                    if stripped.isdigit() and int(stripped) == 0:
                        if fallback is None:
                            fallback = interface_type
                        continue
                    await ctx.info(f"Detected wireless interface type: {interface_type}")
                    return interface_type

        except ToolError:
            raise  # device selection / connection failure: not a missing package
        except Exception as e:
            await ctx.debug(f"Interface type {interface_type} failed with exception: {e}")
            continue

    if fallback:
        await ctx.info(f"No wireless interfaces found, using: {fallback}")
        return fallback

    # If none work, return None
    await ctx.warning("No wireless interface type detected")
    return None


@mcp.tool(name="create_wireless_interface", annotations=annotate(WRITE, "Create Wireless Interface"))
async def mikrotik_create_wireless_interface(
        ctx: Context,
        name: str,
        ssid: Optional[str] = None,
        disabled: bool = False,
        comment: Optional[str] = None,
        radio_name: Optional[str] = None,
        mode: Optional[Literal["ap-bridge", "bridge", "station", "station-pseudobridge", "station-bridge", "station-wds", "ap-bridge-wds", "alignment-only"]] = None,
        frequency: Optional[str] = None,
        band: Optional[Literal["2ghz-b", "2ghz-b/g", "2ghz-b/g/n", "5ghz-a", "5ghz-a/n", "5ghz-a/n/ac", "2ghz-g", "2ghz-n", "5ghz-n", "5ghz-ac"]] = None,
        channel_width: Optional[Literal["20mhz", "40mhz", "80mhz", "160mhz", "20/40mhz-eC", "20/40mhz-Ce"]] = None,
        security_profile: Optional[str] = None,
        master_interface: Optional[str] = None,
        device: Optional[str] = None,
) -> str:
    """Creates a wireless interface on the MikroTik device (auto-detects RouterOS v6/v7 syntax).

    Notes:
        RouterOS 7 (/interface wifi): creates a virtual AP on master_interface (required, e.g. "wifi1");
            security_profile names a profile from create_wireless_security_profile; mode, frequency,
            band and channel_width apply to legacy wireless only and are refused here.
        Legacy wireless: radio_name is required.
    """
    await ctx.info(f"Creating wireless interface: name={name}, ssid={ssid}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    # Build the command based on interface type
    if interface_type in ("/interface wifi", "/interface wifiwave2"):
        # RouterOS 7: an added interface is a virtual AP on a radio (RouterOS demands master-interface,
        # radio-mac or mld-name), the SSID lives under configuration.* and the security profile is `security`.
        # A plain `ssid=` is "bad parameter ssid" (issue #255).
        legacy_only = [n for n, v in (("mode", mode), ("frequency", frequency), ("band", band),
                                      ("channel_width", channel_width)) if v]
        if legacy_only:
            return (
                f"Error: {', '.join(legacy_only)} only apply to legacy wireless; on {interface_type} "
                "the radio's channel settings are not set by this tool."
            )
        if not master_interface:
            return (
                f"Error: master_interface is required on {interface_type}: name the radio interface "
                "the new virtual AP runs on (e.g. 'wifi1'); list_wireless_interfaces shows them."
            )
        cmd = (f'{interface_type} add name="{ros_quoted(name)}" '
               f'master-interface="{ros_quoted(master_interface)}"')
        if ssid:
            cmd += f' configuration.ssid="{ros_quoted(ssid)}"'
        if security_profile:
            cmd += f' security="{ros_quoted(security_profile)}"'
        if disabled:
            cmd += " disabled=yes"
        if comment:
            cmd += f' comment="{ros_quoted(comment)}"'

    else:
        # Legacy wireless syntax (RouterOS v6.x and older)
        if not radio_name:
            return "Error: radio_name is required for legacy wireless systems. Please specify the radio interface (e.g., 'wlan1')."

        cmd = f"{interface_type} add name={name} radio-name={radio_name} mode={mode or 'ap-bridge'}"

        if ssid:
            cmd += f' ssid="{ros_quoted(ssid)}"'
        if disabled:
            cmd += " disabled=yes"
        if comment:
            cmd += f' comment="{ros_quoted(comment)}"'

        # Add other legacy parameters if provided
        for param_name, param_value in [
            ('frequency', frequency), ('band', band),
            ('channel-width', channel_width), ('security-profile', security_profile),
        ]:
            if param_value:
                cmd += f" {param_name}={param_value}"

    await ctx.info(f"Executing command: {cmd}")
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to create wireless interface: {result.strip()}"

    if await is_missing(interface_type, f'name="{ros_quoted(name)}"', ctx, device, execute_mikrotik_command):
        return f"Failed to create wireless interface: the device reported no error but '{name}' does not exist."

    # Get the created interface details
    details_cmd = f'{interface_type} print detail where name="{ros_quoted(name)}"'
    details = await execute_mikrotik_command(details_cmd, ctx, device=device)

    return f"Wireless interface created successfully using {interface_type}:\n\n{details}"


@mcp.tool(name="list_wireless_interfaces", annotations=annotate(READ, "List Wireless Interfaces"))
async def mikrotik_list_wireless_interfaces(
        ctx: Context,
        name_filter: Optional[str] = None,
        disabled_only: bool = False,
        running_only: bool = False,
        device: Optional[str] = None
) -> str:
    """Lists wireless interfaces on the MikroTik device."""
    await ctx.info(f"Listing wireless interfaces with filters: name={name_filter}")

    # Try multiple interface types to ensure we find all wireless interfaces
    interface_types_to_try = [
        "/interface wifi",
        "/interface wifiwave2",
        "/interface wireless",
        "/interface wlan"
    ]

    all_results = []
    working_types = []

    for interface_type in interface_types_to_try:
        try:
            # Build the command
            cmd = f"{interface_type} print"

            # Add filters
            filters = []
            if name_filter:
                filters.append(f'name~"{ros_quoted(name_filter)}"')
            if disabled_only:
                filters.append("disabled=yes")
            if running_only:
                filters.append("running=yes")

            if filters:
                cmd += " where " + " and ".join(filters)

            result = await execute_mikrotik_command(cmd, ctx, device=device)

            # Check if command worked and has results
            if (result and
                    result.strip() != "" and
                    "bad command name" not in result.lower() and
                    "failure:" not in result.lower() and
                    "no such command prefix" not in result.lower()):
                working_types.append(interface_type)

                # Annotate auto frequency with the active channel when running
                if interface_type in ("/interface wireless", "/interface wlan") and "frequency=auto" in result:
                    try:
                        auto_check_cmd = f'{interface_type} print proplist=name where frequency=auto and running=yes'
                        if name_filter:
                            auto_check_cmd += f' and name~"{ros_quoted(name_filter)}"'
                        if disabled_only:
                            auto_check_cmd += " and disabled=yes"
                        auto_res = await execute_mikrotik_command(auto_check_cmd, ctx, device=device)
                        names = _INTERFACE_NAME_VALUE_RE.findall(auto_res or "")
                        for iface_name in names:
                            try:
                                chan_cmd = f':put ([{interface_type} monitor "{ros_quoted(iface_name)}" once as-value]->"channel")'
                                chan_out = await execute_mikrotik_command(chan_cmd, ctx, device=device)
                                active_chan = chan_out.strip() if chan_out else ""
                                # A channel starts with its frequency (5180/20-Ceee/ac/P(23dBm)); anything else is an
                                # error from the router or the connection, not a channel.
                                if active_chan[:1].isdigit():
                                    # Only this interface's own record: from its name to the first frequency=auto
                                    # before the next record. RouterOS prints name first, so a match that starts at
                                    # frequency=auto would belong to the record above.
                                    pattern = re.compile(
                                        rf'name="{re.escape(iface_name)}"(?:(?!name=).)*?\bfrequency=auto\b',
                                        re.DOTALL,
                                    )
                                    def _replace_auto(m):
                                        return m.group(0).replace("frequency=auto", f"frequency=auto (active: {active_chan})")
                                    result = pattern.sub(_replace_auto, result, count=1)
                            except Exception as chan_err:
                                await ctx.debug(f"Failed to query active channel for {iface_name}: {chan_err}")
                    except Exception as auto_err:
                        await ctx.debug(f"Auto frequency lookup failed: {auto_err}")

                all_results.append(f"=== {interface_type.upper()} ===\n{result}")

        except ToolError:
            raise  # device selection / connection failure: not a missing package
        except Exception as e:
            await ctx.debug(f"Interface type {interface_type} failed: {e}")
            continue

    # If we found results, return them
    if all_results:
        return f"WIRELESS INTERFACES:\n\n" + "\n\n".join(all_results)

    # If no results found, try to show all interfaces to help debug
    try:
        all_interfaces_cmd = "/interface print"
        all_interfaces = await execute_mikrotik_command(all_interfaces_cmd, ctx, device=device)
        return f"""No wireless interfaces found matching the criteria.

DEBUGGING INFO:
Working interface types: {', '.join(working_types) if working_types else 'None detected'}

ALL INTERFACES ON DEVICE:
{all_interfaces}

NOTE: If you see wireless interfaces above, they might be using a different command structure."""

    except ToolError:
        raise
    except Exception:
        return "No wireless interfaces found matching the criteria."


@mcp.tool(name="get_wireless_interface", annotations=annotate(READ, "Get Wireless Interface"))
async def mikrotik_get_wireless_interface(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Gets detailed information about a specific wireless interface."""
    await ctx.info(f"Getting wireless interface details: name={name}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    cmd = f'{interface_type} print detail where name="{name}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not has_item_rows(result):
        raise_if_routeros_error(result)
        return f"Wireless interface '{name}' not found."

    return f"WIRELESS INTERFACE DETAILS:\n\n{result}"


@mcp.tool(name="remove_wireless_interface", annotations=annotate(DESTRUCTIVE, "Remove Wireless Interface"))
async def mikrotik_remove_wireless_interface(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Removes a wireless interface from the MikroTik device."""
    await ctx.info(f"Removing wireless interface: name={name}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    # Check if interface exists
    check_cmd = f'{interface_type} print count-only where name="{ros_quoted(name)}"'
    count = await execute_mikrotik_command(check_cmd, ctx, device=device)

    if count.strip() == "0":
        return f"Wireless interface '{name}' not found."

    # Remove the interface
    cmd = f'{interface_type} remove [find name="{name}"]'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to remove wireless interface: {result.strip()}"

    return f"Wireless interface '{name}' removed successfully."


@mcp.tool(name="enable_wireless_interface", annotations=annotate(WRITE_IDEMPOTENT, "Enable Wireless Interface"))
async def mikrotik_enable_wireless_interface(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Enables a wireless interface."""
    await ctx.info(f"Enabling wireless interface: {name}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    if await is_missing(interface_type, f'name="{name}"', ctx, device, execute_mikrotik_command):
        return f"Wireless interface '{name}' not found."
    cmd = f'{interface_type} enable [find name="{name}"]'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to enable wireless interface: {result.strip()}"

    return f"Wireless interface '{name}' enabled successfully."


@mcp.tool(name="disable_wireless_interface", annotations=annotate(WRITE_IDEMPOTENT, "Disable Wireless Interface"))
async def mikrotik_disable_wireless_interface(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Disables a wireless interface."""
    await ctx.info(f"Disabling wireless interface: {name}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    if await is_missing(interface_type, f'name="{name}"', ctx, device, execute_mikrotik_command):
        return f"Wireless interface '{name}' not found."
    cmd = f'{interface_type} disable [find name="{name}"]'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to disable wireless interface: {result.strip()}"

    return f"Wireless interface '{name}' disabled successfully."


@mcp.tool(name="scan_wireless_networks", annotations=annotate(READ, "Scan Wireless Networks"))
async def mikrotik_scan_wireless_networks(
        ctx: Context,
        interface: str,
        duration: int = 5,
        device: Optional[str] = None
) -> str:
    """Scans for nearby wireless networks using the specified interface."""
    await ctx.info(f"Scanning wireless networks on interface: {interface}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    # Different scan commands for different versions
    scan_cmd = f'{interface_type} scan {interface} duration={duration}'

    result = await execute_mikrotik_command(scan_cmd, ctx, device=device)

    if "failure:" in result.lower() or "error" in result.lower():
        return f"Failed to scan wireless networks: {result}"

    return f"WIRELESS NETWORK SCAN RESULTS:\n\n{result}"


@mcp.tool(name="get_wireless_registration_table", annotations=annotate(READ, "Wireless Registration Table"))
async def mikrotik_get_wireless_registration_table(
        ctx: Context,
        interface: Optional[str] = None,
        device: Optional[str] = None
) -> str:
    """Gets the wireless registration table (connected clients) from the MikroTik device."""
    await ctx.info(f"Getting wireless registration table for interface: {interface}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    # Build command
    cmd = f"{interface_type} registration-table print"

    if interface:
        cmd += f' where interface="{interface}"'

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or result.strip() == "":
        return "No wireless clients registered."

    return f"WIRELESS REGISTRATION TABLE:\n\n{result}"


@mcp.tool(name="monitor_wireless_interface", annotations=annotate(READ, "Monitor Wireless Interface"))
async def mikrotik_monitor_wireless_interface(
        ctx: Context,
        interface: str,
        device: Optional[str] = None,
) -> str:
    """Monitors real-time wireless status, frequency, CCQ, noise floor and client counts for an interface."""
    await ctx.info(f"Monitoring wireless interface: {interface}")

    interface = interface.strip()
    if not interface or not _INTERFACE_NAME_RE.fullmatch(interface):
        return f"Error: Invalid or empty interface name '{interface}'."

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    # `once` is required — without it the monitor streams continuously and hangs the session.
    cmd = f'{interface_type} monitor "{interface}" once'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or not result.strip():
        return f"No monitor data returned for wireless interface '{interface}'."

    result_lower = result.lower()
    if "no such item" in result_lower:
        return f"Error: Wireless interface '{interface}' not found."
    if "failure:" in result_lower or "syntax error" in result_lower or "bad command name" in result_lower:
        return f"Failed to monitor wireless interface: {result.strip()}"

    return f"WIRELESS MONITOR ({interface}):\n\n{result.strip()}"


@mcp.tool(name="monitor_wireless_frequency", annotations=annotate(READ, "Monitor Wireless Frequency"))
async def mikrotik_monitor_wireless_frequency(
        ctx: Context,
        interface: str,
        duration: Annotated[int, Field(ge=1, le=30)] = 5,
        device: Optional[str] = None,
) -> str:
    """Monitors wireless frequency usage and noise floor across channels on legacy wireless interfaces.

    Note: Running frequency-monitor briefly interrupts connected clients on the monitored radio during the scan.
    """
    await ctx.info(f"Monitoring frequencies on interface {interface} for {duration}s")

    interface = interface.strip()
    if not interface or not _INTERFACE_NAME_RE.fullmatch(interface):
        return f"Error: Invalid or empty interface name '{interface}'."

    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    if interface_type in ("/interface wifi", "/interface wifiwave2"):
        return f"monitor_wireless_frequency is only supported on legacy wireless interfaces (/interface wireless), but this device uses {interface_type}."

    cmd = f'{interface_type} frequency-monitor "{interface}" duration={duration}'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or not result.strip():
        return f"No frequency monitor data returned for wireless interface '{interface}'."

    result_lower = result.lower()
    if "no such item" in result_lower:
        return f"Error: Wireless interface '{interface}' not found."
    if "failure:" in result_lower or "syntax error" in result_lower or "bad command name" in result_lower:
        return f"Failed to monitor frequency: {result.strip()}"

    # Extract last frame if terminal redrew multiple frames
    lines = result.replace("\r", "").split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("Columns:")]
    if not starts:
        header = next((line for line in lines if line.strip()), None)
        if header is not None:
            starts = [i for i, line in enumerate(lines) if line == header]
    final_lines = lines[starts[-1]:] if starts and len(starts) > 1 else lines
    clean_output = "\n".join(final_lines).strip("\n")

    return f"FREQUENCY MONITOR ({interface}):\n\n{clean_output}"


@mcp.tool(name="check_wireless_support", annotations=annotate(READ, "Check Wireless Support"))
async def mikrotik_check_wireless_support(ctx: Context, device: Optional[str] = None) -> str:
    """Checks if the device supports wireless and reports the RouterOS version and wireless interface type."""
    await ctx.info("Checking wireless support")

    # Check RouterOS version
    version_cmd = "/system resource print"
    version_result = await execute_mikrotik_command(version_cmd, ctx, device=device)

    # Check installed packages
    package_cmd = "/system package print"
    package_result = await execute_mikrotik_command(package_cmd, ctx, device=device)

    # Check available interfaces
    interface_cmd = "/interface print"
    interface_result = await execute_mikrotik_command(interface_cmd, ctx, device=device)

    # Detect wireless interface type
    wireless_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    report = f"""WIRELESS SUPPORT CHECK:

RouterOS Version:
{version_result}

Installed Packages:
{package_result}

Available Interfaces:
{interface_result}

Detected Wireless Interface Type: {wireless_type if wireless_type else 'None detected'}

Compatibility Notes:
- RouterOS v7.x uses '/interface wifi' (newest system)
- RouterOS v7.x also supports '/interface wifiwave2' (alternative)
- RouterOS v6.x uses '/interface wireless' (legacy system)
- Older versions may use '/interface wlan'

USAGE EXAMPLES:
For RouterOS v7.x:
  mikrotik_create_wireless_interface(name="wlan1", ssid="MyNetwork")

For legacy systems:
  mikrotik_create_wireless_interface(name="wlan1", radio_name="wlan1", ssid="MyNetwork")
"""

    return report


# Security profiles and the access list. RouterOS 7 keeps them in /interface wifi security and
# /interface wifi access-list. The legacy /interface wireless package (RouterOS 6, and RouterOS 7 boards
# that still run it) has its own menus, which these tools do not handle yet: they say so instead of
# pretending. Issue #255: these tools used to be stubs that told RouterOS 7 users security profiles
# and access lists did not exist there.
_V7_MENUS = ("/interface wifi", "/interface wifiwave2")
_AUTH_TYPES = ("wpa-psk", "wpa2-psk", "wpa3-psk", "owe", "wpa-eap", "wpa2-eap", "wpa3-eap", "wpa3-eap-192")
AuthType = Literal["wpa-psk", "wpa2-psk", "wpa3-psk", "owe", "wpa-eap", "wpa2-eap", "wpa3-eap", "wpa3-eap-192"]
_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")
_ITEM_ID_RE = re.compile(r"^\*[0-9A-Fa-f]+$")
# never print the passphrase: list and read with an explicit property list
_SEC_PROPS = "proplist=name,authentication-types,comment"


async def _v7_menu(ctx: Context, device: Optional[str], what: str) -> tuple[Optional[str], Optional[str]]:
    """The RouterOS 7 Wi-Fi menu, or an error text for routers without one."""
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)
    if not interface_type:
        return None, "Error: No wireless interface support detected on this device."
    if interface_type not in _V7_MENUS:
        return None, (
            f"Error: {what} is only supported on the RouterOS 7 Wi-Fi menu (/interface wifi); this device "
            f"uses {interface_type}. Configure it there under security-profiles or access-list."
        )
    return interface_type, None


def _auth_types_error(value: str) -> Optional[str]:
    unknown = [t for t in value.split(",") if t not in _AUTH_TYPES]
    if unknown or not value:
        return f"Error: unknown authentication type(s) {unknown or [value]}; use a comma list of {', '.join(_AUTH_TYPES)}."
    return None


@mcp.tool(name="create_wireless_security_profile", annotations=annotate(WRITE, "Create Wireless Security Profile"))
async def mikrotik_create_wireless_security_profile(
        ctx: Context,
        name: str,
        authentication_types: Optional[List[AuthType]] = None,
        passphrase: Optional[str] = None,
        comment: Optional[str] = None,
        device: Optional[str] = None,
) -> str:
    """Creates a RouterOS 7 Wi-Fi security profile (/interface wifi security) that interfaces can use.

    Notes:
        Assign it with set_wireless_security_profile; the passphrase is never printed back.
    """
    await ctx.info(f"Creating wireless security profile: {name}")
    if passphrase is not None and not _PSK_MIN <= len(passphrase) <= _PSK_MAX:
        return f"Error: passphrase must be {_PSK_MIN}-{_PSK_MAX} characters for WPA-PSK (got {len(passphrase)})."
    menu, error = await _v7_menu(ctx, device, "creating a security profile")
    if error:
        return error
    sec = f"{menu} security"
    where = f'name="{ros_quoted(name)}"'
    # a duplicate name is refused by RouterOS itself ("must use unique name")
    cmd = f'{sec} add name="{ros_quoted(name)}"'
    if authentication_types:
        cmd += f" authentication-types={','.join(authentication_types)}"
    if passphrase is not None:
        cmd += f' passphrase="{ros_quoted(passphrase)}"'
    if comment:
        cmd += f' comment="{ros_quoted(comment)}"'
    redact = [ros_quoted(passphrase), passphrase] if passphrase else None
    result = await execute_mikrotik_command(cmd, ctx, device=device, redact=redact)
    if refused(result):
        detail = result.strip().replace(passphrase, "***") if passphrase else result.strip()
        return f"Failed to create security profile: {detail}"
    if await is_missing(sec, where, ctx, device, execute_mikrotik_command):
        return f"Failed to create security profile: the device reported no error but '{name}' does not exist."
    details = await execute_mikrotik_command(f"{sec} print detail {_SEC_PROPS} where {where}", ctx, device=device)
    return f"Security profile created successfully:\n\n{details}"


@mcp.tool(name="list_wireless_security_profiles", annotations=annotate(READ, "List Wireless Security Profiles"))
async def mikrotik_list_wireless_security_profiles(ctx: Context, device: Optional[str] = None) -> str:
    """Lists RouterOS 7 Wi-Fi security profiles (passphrases are not shown)."""
    menu, error = await _v7_menu(ctx, device, "listing security profiles")
    if error:
        return error
    result = await execute_mikrotik_command(f"{menu} security print detail {_SEC_PROPS}", ctx, device=device)
    if not has_item_rows(result):
        return "No wireless security profiles found."
    return f"WIRELESS SECURITY PROFILES:\n\n{result}"


@mcp.tool(name="get_wireless_security_profile", annotations=annotate(READ, "Get Wireless Security Profile"))
async def mikrotik_get_wireless_security_profile(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Shows one RouterOS 7 Wi-Fi security profile (the passphrase is not shown)."""
    menu, error = await _v7_menu(ctx, device, "reading a security profile")
    if error:
        return error
    where = f'name="{ros_quoted(name)}"'
    if await is_missing(f"{menu} security", where, ctx, device, execute_mikrotik_command):
        return f"Security profile '{name}' not found."
    result = await execute_mikrotik_command(f"{menu} security print detail {_SEC_PROPS} where {where}", ctx, device=device)
    return f"WIRELESS SECURITY PROFILE:\n\n{result}"


@mcp.tool(name="remove_wireless_security_profile", annotations=annotate(DESTRUCTIVE, "Remove Wireless Security Profile"))
async def mikrotik_remove_wireless_security_profile(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Removes a RouterOS 7 Wi-Fi security profile."""
    menu, error = await _v7_menu(ctx, device, "removing a security profile")
    if error:
        return error
    sec = f"{menu} security"
    where = f'name="{ros_quoted(name)}"'
    if await is_missing(sec, where, ctx, device, execute_mikrotik_command):
        return f"Security profile '{name}' not found."
    result = await execute_mikrotik_command(f"{sec} remove [find {where}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove security profile: {result.strip()}"
    if not await is_missing(sec, where, ctx, device, execute_mikrotik_command):
        return f"Failed to remove security profile: the device reported no error but '{name}' is still there."
    return f"Security profile '{name}' removed successfully."


@mcp.tool(name="set_wireless_security_profile", annotations=annotate(WRITE, "Set Wireless Security Profile"))
async def mikrotik_set_wireless_security_profile(
        ctx: Context, interface_name: str, security_profile: str, device: Optional[str] = None
) -> str:
    """Assigns a RouterOS 7 Wi-Fi security profile to a wireless interface."""
    menu, error = await _v7_menu(ctx, device, "assigning a security profile")
    if error:
        return error
    iface = f'name="{ros_quoted(interface_name)}"'
    profile = ros_quoted(security_profile)
    if await is_missing(menu, iface, ctx, device, execute_mikrotik_command):
        return f"Wireless interface '{interface_name}' not found."
    if await is_missing(f"{menu} security", f'name="{profile}"', ctx, device, execute_mikrotik_command):
        return f"Security profile '{security_profile}' not found."
    result = await execute_mikrotik_command(f'{menu} set [find {iface}] security="{profile}"', ctx, device=device)
    if refused(result):
        return f"Failed to set security profile: {result.strip()}"
    if await is_missing(menu, f'{iface} security="{profile}"', ctx, device, execute_mikrotik_command):
        return (
            "Failed to set security profile: the device reported no error but "
            f"'{interface_name}' does not use '{security_profile}'."
        )
    return f"Security profile '{security_profile}' assigned to '{interface_name}'."


@mcp.tool(name="create_wireless_access_list", annotations=annotate(WRITE, "Create Wireless Access List"))
async def mikrotik_create_wireless_access_list(
        ctx: Context,
        mac_address: Optional[str] = None,
        action: Literal["accept", "reject"] = "accept",
        interface: Optional[str] = None,
        comment: Optional[str] = None,
        device: Optional[str] = None,
) -> str:
    """Adds a RouterOS 7 Wi-Fi access-list rule (/interface wifi access-list) that accepts or rejects clients.

    Notes:
        A rule with neither mac_address nor interface matches every client.
    """
    if mac_address is not None and not _MAC_RE.match(mac_address):
        return f"Error: mac_address must look like AA:BB:CC:DD:EE:FF (got '{mac_address}')."
    menu, error = await _v7_menu(ctx, device, "the access list")
    if error:
        return error
    cmd = f"{menu} access-list add action={action}"
    if mac_address:
        cmd += f" mac-address={mac_address}"
    if interface:
        cmd += f' interface="{ros_quoted(interface)}"'
    if comment:
        cmd += f' comment="{ros_quoted(comment)}"'
    # :put [add] prints the new item's id; anything else is RouterOS refusing the rule
    result = (await execute_mikrotik_command(f":put [{cmd}]", ctx, device=device)).strip()
    if not _ITEM_ID_RE.match(result):
        return f"Failed to create access-list rule: {result or 'the device returned no id'}"
    details = await execute_mikrotik_command(f"{menu} access-list print detail where .id={result}", ctx, device=device)
    return f"Access-list rule {result} created successfully:\n\n{details}"


@mcp.tool(name="list_wireless_access_list", annotations=annotate(READ, "List Wireless Access List"))
async def mikrotik_list_wireless_access_list(ctx: Context, device: Optional[str] = None) -> str:
    """Lists RouterOS 7 Wi-Fi access-list rules, with the ids remove_wireless_access_list_entry takes."""
    menu, error = await _v7_menu(ctx, device, "the access list")
    if error:
        return error
    result = await execute_mikrotik_command(
        f':foreach i in=[{menu} access-list find] do={{:put ("id=" . $i)}}; {menu} access-list print detail',
        ctx, device=device,
    )
    if not has_item_rows(result):
        return "No wireless access-list rules found."
    return f"WIRELESS ACCESS LIST:\n\n{result}"


@mcp.tool(name="remove_wireless_access_list_entry", annotations=annotate(DESTRUCTIVE, "Remove Wireless Access List Entry"))
async def mikrotik_remove_wireless_access_list_entry(ctx: Context, entry_id: str, device: Optional[str] = None) -> str:
    """Removes a RouterOS 7 Wi-Fi access-list rule by its id (e.g. "*1")."""
    if not _ITEM_ID_RE.match(entry_id):
        return f"Error: entry_id must be an item id like '*1' (got '{entry_id}')."
    menu, error = await _v7_menu(ctx, device, "the access list")
    if error:
        return error
    acl = f"{menu} access-list"
    if await is_missing(acl, f".id={entry_id}", ctx, device, execute_mikrotik_command):
        return f"Access-list rule '{entry_id}' not found."
    result = await execute_mikrotik_command(f"{acl} remove {entry_id}", ctx, device=device)
    if refused(result):
        return f"Failed to remove access-list rule: {result.strip()}"
    if not await is_missing(acl, f".id={entry_id}", ctx, device, execute_mikrotik_command):
        return f"Failed to remove access-list rule: the device reported no error but '{entry_id}' is still there."
    return f"Access-list rule '{entry_id}' removed successfully."


@mcp.tool(name="update_wireless_interface", annotations=annotate(WRITE_IDEMPOTENT, "Update Wireless Interface"))
async def mikrotik_update_wireless_interface(
        ctx: Context,
        name: str,
        new_name: Optional[str] = None,
        ssid: Optional[str] = None,
        disabled: Optional[bool] = None,
        comment: Optional[str] = None,
        configuration: Optional[str] = None,
        configuration_manager: Optional[Literal["local", "capsman", "capsman-or-local"]] = None,
        device: Optional[str] = None,
) -> str:
    """Updates an existing wireless interface's settings (name, SSID, enabled state, etc.).

    Notes:
        configuration, configuration_manager: RouterOS 7 only. configuration assigns a profile from
            create_wifi_configuration; a CAP's radios need configuration_manager capsman or capsman-or-local
    """
    await ctx.info(f"Updating wireless interface: name={name}")

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."
    if (configuration is not None or configuration_manager) and interface_type not in _V7_MENUS:
        return (
            f"Error: configuration and configuration_manager exist only on the RouterOS 7 Wi-Fi menu "
            f"(/interface wifi); this device uses {interface_type}."
        )

    # Check if interface exists
    check_cmd = f'{interface_type} print count-only where name="{ros_quoted(name)}"'
    count = await execute_mikrotik_command(check_cmd, ctx, device=device)

    if count.strip() == "0":
        return f"Wireless interface '{name}' not found."

    # Build update command
    updates = []

    if new_name:
        updates.append(f"name={new_name}")
    if ssid:
        # v7 wifi/wifiwave2 has no top-level ssid property; it lives under
        # configuration.ssid (and setting it inline overrides any profile)
        if interface_type in ("/interface wifi", "/interface wifiwave2"):
            updates.append(f'configuration.ssid="{ros_quoted(ssid)}"')
        else:
            updates.append(f'ssid="{ros_quoted(ssid)}"')
    if disabled is not None:
        updates.append(f"disabled={'yes' if disabled else 'no'}")
    if comment:
        updates.append(f'comment="{ros_quoted(comment)}"')
    # CAPsMAN (issue #260): which profile a radio uses, and who configures it
    managed = []
    if configuration is not None:
        managed.append(f'configuration="{ros_quoted(configuration)}"')
    if configuration_manager:
        managed.append(f'configuration.manager="{configuration_manager}"')
    updates += managed

    if not updates:
        return "No updates specified."

    cmd = f'{interface_type} set [find name="{name}"] {" ".join(updates)}'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to update wireless interface: {result.strip()}"

    # Get updated details
    target_name = new_name or name
    if managed and await is_missing(
        interface_type, " ".join([f'name="{ros_quoted(target_name)}"', *managed]), ctx, device, execute_mikrotik_command
    ):
        return (
            "Failed to update wireless interface: the device reported no error but "
            f"'{target_name}' does not hold the new configuration settings."
        )
    details_cmd = f'{interface_type} print detail where name="{target_name}"'
    details = await execute_mikrotik_command(details_cmd, ctx, device=device)

    return f"Wireless interface updated successfully:\n\n{details}"


# WPA-PSK accepts any printable ASCII, 8-63 characters.
_PSK_MIN, _PSK_MAX = 8, 63


@mcp.tool(name="set_wireless_passphrase", annotations=annotate(WRITE_IDEMPOTENT, "Set Wireless Passphrase"))
async def mikrotik_set_wireless_passphrase(
        ctx: Context,
        name: str,
        passphrase: str,
        authentication_types: Optional[str] = None,
        device: Optional[str] = None,
) -> str:
    """Sets the WiFi passphrase directly on a RouterOS v7 wireless interface (/interface wifi or wifiwave2).

    Notes:
        authentication_types: comma-separated RouterOS auth types, e.g. "wpa2-psk,wpa3-psk"; unset keeps the current setting.
    """
    # Deliberately do not log the passphrase. Note the connector still logs the
    # command it runs, so the passphrase reaches the server log and the client
    # until that is redacted centrally.
    await ctx.info(f"Setting wireless passphrase on interface: {name}")

    if not _PSK_MIN <= len(passphrase) <= _PSK_MAX:
        return (
            f"Passphrase must be {_PSK_MIN}-{_PSK_MAX} characters for WPA-PSK "
            f"(got {len(passphrase)})."
        )
    # the value lands unquoted on the command line: only known types, or a ';' could start a second command
    if authentication_types is not None and (bad := _auth_types_error(authentication_types)):
        return bad

    # Detect wireless interface type
    interface_type = await mikrotik_detect_wireless_interface_type(ctx, device=device)

    if not interface_type:
        return "Error: No wireless interface support detected on this device."

    if interface_type not in ["/interface wifi", "/interface wifiwave2"]:
        return "Legacy /interface wireless stores passphrases in security profiles and is not supported by this tool. Use RouterOS v7 (/interface wifi or wifiwave2)."

    # Check if interface exists
    check_cmd = f'{interface_type} print count-only where name="{ros_quoted(name)}"'
    count = await execute_mikrotik_command(check_cmd, ctx, device=device)

    if count.strip() == "0":
        return f"Wireless interface '{name}' not found."

    # Inline dotted security.* settings override any assigned security profile
    cmd = (
        f'{interface_type} set [find name="{ros_quoted(name)}"] '
        f'security.passphrase="{ros_quoted(passphrase)}"'
    )
    if authentication_types:
        cmd += f" security.authentication-types={authentication_types}"

    # The command carries the passphrase and the connector logs every
    # command, so redact both forms: the escaped one is what reaches the
    # command line, the raw one is what a result might echo back.
    result = await execute_mikrotik_command(
        cmd, ctx, device=device, redact=[ros_quoted(passphrase), passphrase]
    )

    # A successful `set` prints nothing, so ANY output means the write did not
    # happen. Matching on "failure:"/"error" missed the two refusals that
    # actually occur here -- "not enough permissions (9)" and "expected end of
    # command" -- and reported an unchanged passphrase as updated.
    if result.strip():
        # Never echo the passphrase back, even if RouterOS quoted it.
        detail = result.strip().replace(passphrase, "***")
        return f"Failed to set wireless passphrase on '{name}': {detail}"

    # Do not print details afterwards: detail output can include security.passphrase in plaintext
    return f"Wireless passphrase updated successfully on '{name}' using {interface_type}."
