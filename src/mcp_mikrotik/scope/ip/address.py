import ipaddress
from typing import Optional

from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from mcp.server.mcpserver import Context
from ...app import mcp, READ, WRITE, WRITE_IDEMPOTENT, DESTRUCTIVE, annotate
from .._shared.selectors import has_item_rows, resolve_item_id, item_count
from .._shared.results import is_missing, no_such_item, refused

@mcp.tool(name="add_ip_address", annotations=annotate(WRITE, "Add IP Address"))
async def mikrotik_add_ip_address(
    ctx: Context,
    address: str,
    interface: str,
    network: Optional[str] = None,
    broadcast: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: bool = False,
    device: Optional[str] = None
) -> str:
    """Adds an IP address to an interface on the MikroTik device."""
    await ctx.info(f"Adding IP address: address={address}, interface={interface}")

    # Build the command
    cmd = f"/ip address add address={address} interface={interface}"

    # Add optional parameters
    if network:
        cmd += f" network={network}"

    if broadcast:
        cmd += f" broadcast={broadcast}"

    if comment:
        cmd += f' comment="{ros_quoted(comment)}"'

    if disabled:
        cmd += " disabled=yes"

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to add IP address: {result.strip()}"

    # Get the created address details
    details_cmd = f'/ip address print detail where address="{address}"'
    details = await execute_mikrotik_command(details_cmd, ctx, device=device)

    return f"IP address added successfully:\n\n{details}"

@mcp.tool(name="list_ip_addresses", annotations=annotate(READ, "List IP Addresses"))
async def mikrotik_list_ip_addresses(
    ctx: Context,
    interface_filter: Optional[str] = None,
    address_filter: Optional[str] = None,
    network_filter: Optional[str] = None,
    disabled_only: bool = False,
    dynamic_only: bool = False,
    device: Optional[str] = None
) -> str:
    """Lists IP addresses on the MikroTik device."""
    await ctx.info(f"Listing IP addresses with filters: interface={interface_filter}, address={address_filter}")

    # Build the command
    cmd = "/ip address print"

    # Add filters
    filters = []
    if interface_filter:
        filters.append(f'interface="{interface_filter}"')
    if address_filter:
        filters.append(f'address~"{address_filter}"')
    if network_filter:
        filters.append(f'network="{network_filter}"')
    if disabled_only:
        filters.append("disabled=yes")
    if dynamic_only:
        filters.append("dynamic=yes")

    if filters:
        cmd += " where " + " ".join(filters)

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or result.strip() == "":
        return "No IP addresses found matching the criteria."

    return f"IP ADDRESSES:\n\n{result}"

@mcp.tool(name="get_ip_address", annotations=annotate(READ, "Get IP Address"))
async def mikrotik_get_ip_address(ctx: Context, address_id: str, device: Optional[str] = None) -> str:
    """Gets detailed information about a specific IP address by ID or address value."""
    await ctx.info(f"Getting IP address details: address_id={address_id}")

    # Try to find by ID first, then by address
    cmd = f'/ip address print detail where .id="{address_id}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not has_item_rows(result):
        # Try finding by address value
        cmd = f'/ip address print detail where address="{address_id}"'
        result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not has_item_rows(result):
        return f"IP address '{address_id}' not found."

    return f"IP ADDRESS DETAILS:\n\n{result}"

@mcp.tool(name="remove_ip_address", annotations=annotate(DESTRUCTIVE, "Remove IP Address"))
async def mikrotik_remove_ip_address(ctx: Context, address_id: str, device: Optional[str] = None) -> str:
    """Removes an IP address from the MikroTik device by ID or address value."""
    await ctx.info(f"Removing IP address: address_id={address_id}")

    menu = "/ip address"
    resolved = await resolve_item_id(menu, address_id, ctx, device, execute_mikrotik_command)
    if resolved:
        if await item_count(menu, resolved, ctx, device, execute_mikrotik_command) != "1":
            return f"IP address '{address_id}' not found."
        cmd = f"{menu} remove {resolved}"
    else:
        check_cmd = f'{menu} print count-only where address="{address_id}"'
        count = await execute_mikrotik_command(check_cmd, ctx, device=device)
        if count.strip() == "0":
            return f"IP address '{address_id}' not found."
        cmd = f'{menu} remove [find address="{address_id}"]'

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if refused(result):
        return f"Failed to remove IP address: {result.strip()}"

    return f"IP address '{address_id}' removed successfully."


@mcp.tool(name="update_ip_address", annotations=annotate(WRITE_IDEMPOTENT, "Update IP Address"))
async def mikrotik_update_ip_address(
    ctx: Context,
    address_id: str,
    address: Optional[str] = None,
    interface: Optional[str] = None,
    network: Optional[str] = None,
    broadcast: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: Optional[bool] = None,
    device: Optional[str] = None,
) -> str:
    """Updates an existing IP address on the MikroTik device."""
    await ctx.info(f"Updating IP address: address_id={address_id}")

    updates = []
    if address is not None:
        try:
            ipaddress.IPv4Interface(address)
        except ValueError:
            return f"Invalid IPv4 address '{address}'."
        updates.append(f"address={address}")
    if interface is not None:
        updates.append(f'interface="{ros_quoted(interface)}"')
    if network is not None:
        try:
            ipaddress.IPv4Address(network)
        except ValueError:
            return f"Invalid network address '{network}'."
        updates.append(f"network={network}")
    if broadcast is not None:
        try:
            ipaddress.IPv4Address(broadcast)
        except ValueError:
            return f"Invalid broadcast address '{broadcast}'."
        updates.append(f"broadcast={broadcast}")
    if comment is not None:
        updates.append(f'comment="{ros_quoted(comment)}"')
    if disabled is not None:
        updates.append(f'disabled={"yes" if disabled else "no"}')

    if not updates:
        return "No updates specified."

    menu = "/ip address"
    resolved = await resolve_item_id(menu, address_id, ctx, device, execute_mikrotik_command)
    if resolved:
        if await item_count(menu, resolved, ctx, device, execute_mikrotik_command) != "1":
            return f"IP address '{address_id}' not found."
        target = resolved
        details_where = f".id={resolved}"
    else:
        quoted_id = ros_quoted(address_id)
        if await is_missing(menu, f'address="{quoted_id}"', ctx, device, execute_mikrotik_command):
            return f"IP address '{address_id}' not found."
        target = f'[find address="{quoted_id}"]'
        lookup_addr = ros_quoted(address) if address is not None else quoted_id
        details_where = f'address="{lookup_addr}"'

    cmd = f"{menu} set {target} " + " ".join(updates)
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if no_such_item(result):
        return f"IP address '{address_id}' not found."
    if refused(result):
        return f"Failed to update IP address: {result.strip()}"

    details_cmd = f"{menu} print detail where {details_where}"
    details = await execute_mikrotik_command(details_cmd, ctx, device=device)

    return f"IP address updated successfully:\n\n{details}"


@mcp.tool(name="enable_ip_address", annotations=annotate(WRITE_IDEMPOTENT, "Enable IP Address"))
async def mikrotik_enable_ip_address(ctx: Context, address_id: str, device: Optional[str] = None) -> str:
    """Enables an IP address on the MikroTik device."""
    return await mikrotik_update_ip_address(ctx, address_id, disabled=False, device=device)


@mcp.tool(name="disable_ip_address", annotations=annotate(WRITE_IDEMPOTENT, "Disable IP Address"))
async def mikrotik_disable_ip_address(ctx: Context, address_id: str, device: Optional[str] = None) -> str:
    """Disables an IP address on the MikroTik device."""
    return await mikrotik_update_ip_address(ctx, address_id, disabled=True, device=device)
