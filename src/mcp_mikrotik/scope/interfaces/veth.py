"""Create and manage virtual Ethernet interfaces used by RouterOS containers."""

import re
from ipaddress import ip_address, ip_interface
from typing import List, Optional

from mcp.server.mcpserver import Context

from ...app import DESTRUCTIVE, READ, WRITE, WRITE_IDEMPOTENT, annotate, mcp
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import refused
from .._shared.selectors import has_item_rows

_MENU = "/interface/veth"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,62}$")
_MAC_RE = re.compile(r"^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
_PROPLIST = "name,mac-address,container-mac-address,address,gateway,gateway6,dhcp,dhcp-address,disabled,comment"


def _count(value: str) -> Optional[int]:
    value = value.strip()
    return int(value) if value.isdigit() else None


def _valid_name(value: str) -> bool:
    return bool(_NAME_RE.fullmatch(value))


def _network_settings(
    addresses: Optional[List[str]], gateway: Optional[str], gateway6: Optional[str], dhcp: Optional[bool]
) -> tuple[list[str], Optional[str]]:
    settings = []
    parsed_addresses = []
    if addresses is not None:
        if not addresses:
            return [], "Error: addresses cannot be empty; omit it to leave the veth unchanged."
        try:
            parsed_addresses = [ip_interface(value) for value in addresses]
        except ValueError:
            return [], "Error: addresses must contain IPv4 or IPv6 interface addresses with valid prefixes."
        if len({str(value) for value in parsed_addresses}) != len(parsed_addresses):
            return [], "Error: addresses must be unique."
        settings.append("address=" + ",".join(str(value) for value in parsed_addresses))
    if gateway is not None:
        try:
            parsed_gateway = ip_address(gateway)
        except ValueError:
            return [], "Error: gateway must be an IPv4 address."
        if parsed_gateway.version != 4:
            return [], "Error: gateway must be an IPv4 address."
        if parsed_addresses and not any(value.version == 4 for value in parsed_addresses):
            return [], "Error: an IPv4 gateway requires at least one IPv4 veth address."
        settings.append(f"gateway={parsed_gateway}")
    if gateway6 is not None:
        try:
            parsed_gateway6 = ip_address(gateway6)
        except ValueError:
            return [], "Error: gateway6 must be an IPv6 address."
        if parsed_gateway6.version != 6:
            return [], "Error: gateway6 must be an IPv6 address."
        if parsed_addresses and not any(value.version == 6 for value in parsed_addresses):
            return [], "Error: an IPv6 gateway requires at least one IPv6 veth address."
        settings.append(f"gateway6={parsed_gateway6}")
    if dhcp is True and parsed_addresses:
        return [], "Error: DHCP and static addresses cannot be configured together."
    if dhcp is not None:
        settings.append(f"dhcp={'yes' if dhcp else 'no'}")
    return settings, None


@mcp.tool(name="list_veth_interfaces", annotations=annotate(READ, "List VETH Interfaces"))
async def mikrotik_list_veth_interfaces(
    ctx: Context,
    name: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Lists virtual Ethernet interfaces and their container network settings."""
    if name is not None and not _valid_name(name):
        return "Error: invalid veth interface name."
    await ctx.info("Listing virtual Ethernet interfaces")
    command = f"{_MENU} print detail proplist={_PROPLIST}"
    if name:
        command += f' where name="{name}"'
    result = await execute_mikrotik_command(command, ctx, device=device)
    if not has_item_rows(result):
        return "No veth interfaces found." if name is None else f"Veth interface '{name}' not found."
    return f"VETH INTERFACES:\n\n{result}"


@mcp.tool(name="create_veth_interface", annotations=annotate(WRITE, "Create VETH Interface"))
async def mikrotik_create_veth_interface(
    ctx: Context,
    name: str,
    addresses: Optional[List[str]] = None,
    gateway: Optional[str] = None,
    gateway6: Optional[str] = None,
    dhcp: Optional[bool] = None,
    mac_address: Optional[str] = None,
    container_mac_address: Optional[str] = None,
    comment: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Creates a veth interface for a RouterOS container."""
    if not _valid_name(name):
        return "Error: invalid veth interface name."
    settings, error = _network_settings(addresses, gateway, gateway6, dhcp)
    if error:
        return error
    for label, value in (("mac_address", mac_address), ("container_mac_address", container_mac_address)):
        if value is not None:
            if not _MAC_RE.fullmatch(value):
                return f"Error: {label} must be a six-byte MAC address."
            settings.append(f"{'mac-address' if label == 'mac_address' else 'container-mac-address'}={value.lower()}")
    if comment is not None:
        settings.append(f'comment="{ros_quoted(comment)}"')
    await ctx.info(f"Creating veth interface: name={name}")
    existing = _count(await execute_mikrotik_command(f'{_MENU} print count-only where name="{name}"', ctx, device=device))
    if existing is None:
        return f"Could not confirm whether veth interface '{name}' already exists."
    if existing:
        return f"Veth interface '{name}' already exists."
    command = f"{_MENU} add name={name}"
    if settings:
        command += " " + " ".join(settings)
    result = await execute_mikrotik_command(command, ctx, device=device)
    if refused(result):
        return f"Failed to create veth interface '{name}': {result.strip()}"
    verify = await execute_mikrotik_command(f'{_MENU} print detail proplist={_PROPLIST} where name="{name}"', ctx, device=device)
    if not has_item_rows(verify):
        return f"Veth creation was not confirmed for '{name}'."
    return f"Veth interface '{name}' created:\n\n{verify}"


@mcp.tool(name="update_veth_interface", annotations=annotate(WRITE_IDEMPOTENT, "Update VETH Interface"))
async def mikrotik_update_veth_interface(
    ctx: Context,
    name: str,
    new_name: Optional[str] = None,
    addresses: Optional[List[str]] = None,
    gateway: Optional[str] = None,
    gateway6: Optional[str] = None,
    dhcp: Optional[bool] = None,
    mac_address: Optional[str] = None,
    container_mac_address: Optional[str] = None,
    disabled: Optional[bool] = None,
    comment: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Updates a veth interface's name, addresses, gateways, DHCP or MAC settings."""
    if not _valid_name(name) or (new_name is not None and not _valid_name(new_name)):
        return "Error: invalid veth interface name."
    settings, error = _network_settings(addresses, gateway, gateway6, dhcp)
    if error:
        return error
    for label, value in (("mac_address", mac_address), ("container_mac_address", container_mac_address)):
        if value is not None:
            if not _MAC_RE.fullmatch(value):
                return f"Error: {label} must be a six-byte MAC address."
            settings.append(f"{'mac-address' if label == 'mac_address' else 'container-mac-address'}={value.lower()}")
    if new_name is not None:
        settings.append(f"name={new_name}")
    if disabled is not None:
        settings.append(f"disabled={'yes' if disabled else 'no'}")
    if comment is not None:
        settings.append(f'comment="{ros_quoted(comment)}"')
    if not settings:
        return "Error: specify at least one veth setting to update."
    await ctx.info(f"Updating veth interface: name={name}")
    existing = _count(await execute_mikrotik_command(f'{_MENU} print count-only where name="{name}"', ctx, device=device))
    if existing is None:
        return f"Could not confirm whether veth interface '{name}' exists."
    if existing == 0:
        return f"Veth interface '{name}' not found."
    if new_name is not None:
        collision = _count(await execute_mikrotik_command(f'{_MENU} print count-only where name="{new_name}"', ctx, device=device))
        if collision is None:
            return f"Could not confirm whether veth interface '{new_name}' already exists."
        if collision and new_name != name:
            return f"Veth interface '{new_name}' already exists."
    command = f'{_MENU} set [find where name="{name}"] ' + " ".join(settings)
    result = await execute_mikrotik_command(command, ctx, device=device)
    if refused(result):
        return f"Failed to update veth interface '{name}': {result.strip()}"
    target = new_name or name
    verify = await execute_mikrotik_command(f'{_MENU} print detail proplist={_PROPLIST} where name="{target}"', ctx, device=device)
    if not has_item_rows(verify):
        return f"Veth update was not confirmed for '{target}'."
    return f"Veth interface '{target}' updated:\n\n{verify}"


@mcp.tool(name="remove_veth_interface", annotations=annotate(DESTRUCTIVE, "Remove VETH Interface"))
async def mikrotik_remove_veth_interface(
    ctx: Context,
    name: str,
    device: Optional[str] = None,
) -> str:
    """Removes an unused veth interface that is not attached to a container or bridge."""
    if not _valid_name(name):
        return "Error: invalid veth interface name."
    await ctx.info(f"Removing veth interface: name={name}")
    count = _count(await execute_mikrotik_command(f'{_MENU} print count-only where name="{name}"', ctx, device=device))
    if count is None:
        return f"Could not confirm whether veth interface '{name}' exists."
    if count == 0:
        return f"Veth interface '{name}' not found."
    container_refs = _count(await execute_mikrotik_command(
        f'/container print count-only where interface="{name}"', ctx, device=device
    ))
    if container_refs is None:
        return "Could not confirm whether any containers use this veth; no changes were made."
    if container_refs:
        return f"Veth interface '{name}' is assigned to a container; remove that reference first."
    bridge_refs = _count(await execute_mikrotik_command(
        f'/interface/bridge/port print count-only where interface="{name}"', ctx, device=device
    ))
    if bridge_refs is None:
        return "Could not confirm whether this veth is attached to a bridge; no changes were made."
    if bridge_refs:
        return f"Veth interface '{name}' is attached to a bridge; remove that bridge port first."
    result = await execute_mikrotik_command(f'{_MENU} remove [find where name="{name}"]', ctx, device=device)
    if refused(result):
        return f"Failed to remove veth interface '{name}': {result.strip()}"
    remaining = _count(await execute_mikrotik_command(f'{_MENU} print count-only where name="{name}"', ctx, device=device))
    if remaining != 0:
        return f"Removal of veth interface '{name}' was not confirmed."
    return f"Veth interface '{name}' removed."
