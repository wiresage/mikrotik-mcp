from typing import Optional, List

from mcp.server.mcpserver import Context

from ...connector import execute_mikrotik_command
from ...security import V, validate_field
from ...app import mcp, READ, WRITE, WRITE_IDEMPOTENT, DESTRUCTIVE, annotate
from .._shared.quoting import ros_quoted
from .._shared.selectors import _ID_RE, has_item_rows, resolve_item_id, item_count
from .._shared.results import refused, no_such_item

@mcp.tool(name="set_dns_servers", annotations=annotate(WRITE, "Set DNS Servers"))
async def mikrotik_set_dns_servers(
    ctx: Context,
    servers: List[str],
    allow_remote_requests: Optional[bool] = None,
    max_udp_packet_size: Optional[int] = None,
    max_concurrent_queries: Optional[int] = None,
    cache_size: Optional[int] = None,
    cache_max_ttl: Optional[str] = None,
    use_doh: bool = False,
    doh_server: Optional[str] = None,
    verify_doh_cert: bool = True,
    device: Optional[str] = None
) -> str:
    """Sets DNS server configuration."""
    for s in servers:
        validate_field(s, V.HOSTNAME, "servers")
    validate_field(doh_server, V.HOSTNAME, "doh_server")
    await ctx.info(f"Setting DNS servers: {', '.join(servers)}")

    # An empty list clears the servers, and it has to be written as an empty string: a bare `servers=` is read as the start of
    # the next argument and changes nothing.
    cmd = '/ip dns set servers=' + (",".join(servers) if servers else '""')

    # Only what the caller asked for: the old default wrote allow-remote-requests=no on every call, which silently
    # stopped a router from answering the DNS queries of its own clients.
    if allow_remote_requests is not None:
        cmd += f" allow-remote-requests={'yes' if allow_remote_requests else 'no'}"

    if max_udp_packet_size:
        cmd += f" max-udp-packet-size={max_udp_packet_size}"

    if max_concurrent_queries:
        cmd += f" max-concurrent-queries={max_concurrent_queries}"

    if cache_size:
        cmd += f" cache-size={cache_size}"

    if cache_max_ttl:
        cmd += f" cache-max-ttl={cache_max_ttl}"

    if use_doh and doh_server:
        cmd += f' use-doh-server="{doh_server}"'
        cmd += f' verify-doh-cert={"yes" if verify_doh_cert else "no"}'

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    # A set prints nothing when it works; "invalid value for argument", "input does not match" and the like are refusals too.
    if result.strip():
        return f"Failed to update DNS settings: {result.strip()}"

    details_cmd = "/ip dns print"
    details = await execute_mikrotik_command(details_cmd, ctx, device=device)
    return f"DNS settings updated successfully:\n\n{details}"

@mcp.tool(name="get_dns_settings", annotations=annotate(READ, "DNS Settings"))
async def mikrotik_get_dns_settings(ctx: Context, device: Optional[str] = None) -> str:
    """Gets current DNS configuration."""
    await ctx.info("Getting DNS settings")

    cmd = "/ip dns print"
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result:
        return "Unable to retrieve DNS settings."

    return f"DNS SETTINGS:\n\n{result}"

@mcp.tool(name="add_dns_static", annotations=annotate(WRITE, "Add DNS Static Entry"))
async def mikrotik_add_dns_static(
    ctx: Context,
    name: str,
    address: Optional[str] = None,
    cname: Optional[str] = None,
    mx_preference: Optional[int] = None,
    mx_exchange: Optional[str] = None,
    text: Optional[str] = None,
    srv_priority: Optional[int] = None,
    srv_weight: Optional[int] = None,
    srv_port: Optional[int] = None,
    srv_target: Optional[str] = None,
    ttl: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: bool = False,
    regexp: Optional[str] = None,
    device: Optional[str] = None
) -> str:
    """Adds a static DNS entry.

    Notes:
        regexp: a regular expression the name must match. A regexp entry has no name, so ``name`` is
            ignored when ``regexp`` is given (RouterOS refuses both: "only name or regexp allowed").
    """
    validate_field(name, V.HOSTNAME, "name")
    validate_field(address, V.IP_CIDR, "address")
    validate_field(cname, V.HOSTNAME, "cname")
    validate_field(srv_target, V.HOSTNAME, "srv_target")
    validate_field(comment, V.COMMENT, "comment")
    await ctx.info(f"Adding static DNS entry: name={name}")

    cmd = "/ip dns static add" if regexp else f'/ip dns static add name="{name}"'

    if address:
        cmd += f" address={address}"

    if cname:
        cmd += f' cname="{cname}"'

    if mx_preference is not None and mx_exchange:
        cmd += f' mx-preference={mx_preference} mx-exchange="{mx_exchange}"'

    if text:
        cmd += f' text="{ros_quoted(text)}"'

    if srv_priority is not None and srv_weight is not None and srv_port is not None and srv_target:
        cmd += f" srv-priority={srv_priority} srv-weight={srv_weight} srv-port={srv_port}"
        cmd += f' srv-target="{srv_target}"'

    if ttl:
        cmd += f" ttl={ttl}"

    if comment:
        cmd += f' comment="{ros_quoted(comment)}"'

    if disabled:
        cmd += " disabled=yes"

    if regexp:
        cmd += f' regexp="{ros_quoted(regexp)}"'

    # `:put [...]` makes the router echo the new internal id (RouterOS 7 prints nothing for a plain
    # add). The id is proof that the entry exists, and the only way to find a regexp entry, which has
    # no name to look it up by.
    result = await execute_mikrotik_command(f":put [{cmd}]", ctx, device=device)

    entry_id = result.strip()
    if not _ID_RE.fullmatch(entry_id):
        return f"Failed to add static DNS entry: {entry_id or 'no entry ID returned'}"

    details = await execute_mikrotik_command(f"/ip dns static print detail where .id={entry_id}", ctx, device=device)
    if details.strip():
        return f"Static DNS entry added successfully:\n\n{details}"
    return f"Static DNS entry added with ID: {entry_id}"

@mcp.tool(name="list_dns_static", annotations=annotate(READ, "List DNS Static Entries"))
async def mikrotik_list_dns_static(
    ctx: Context,
    name_filter: Optional[str] = None,
    address_filter: Optional[str] = None,
    type_filter: Optional[str] = None,
    disabled_only: bool = False,
    regexp_only: bool = False,
    device: Optional[str] = None
) -> str:
    """Lists static DNS entries."""
    validate_field(name_filter, V.HOSTNAME, "name_filter")
    validate_field(address_filter, V.IP_CIDR, "address_filter")
    await ctx.info(f"Listing static DNS entries with filters: name={name_filter}")

    cmd = "/ip dns static print detail"

    filters = []
    if name_filter:
        filters.append(f'name~"{name_filter}"')
    if address_filter:
        filters.append(f'address~"{address_filter}"')
    if type_filter:
        filters.append(f'type="{type_filter}"')
    if disabled_only:
        filters.append("disabled=yes")
    if regexp_only:
        filters.append("regexp!=\"\"")

    if filters:
        cmd += " where " + " ".join(filters)

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not has_item_rows(result):
        return "No static DNS entries found matching the criteria."

    return f"STATIC DNS ENTRIES:\n\n{result}"

@mcp.tool(name="get_dns_static", annotations=annotate(READ, "Get DNS Static Entry"))
async def mikrotik_get_dns_static(ctx: Context, entry_id: str, device: Optional[str] = None) -> str:
    """Gets details of a specific static DNS entry."""
    validate_field(entry_id, V.ROUTEROS_ID, "entry_id")
    await ctx.info(f"Getting static DNS entry details: entry_id={entry_id}")

    cmd = f"/ip dns static print detail where .id={entry_id}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not has_item_rows(result):
        return f"Static DNS entry with ID '{entry_id}' not found."

    return f"STATIC DNS ENTRY DETAILS:\n\n{result}"

@mcp.tool(name="update_dns_static", annotations=annotate(WRITE_IDEMPOTENT, "Update DNS Static Entry"))
async def mikrotik_update_dns_static(
    ctx: Context,
    entry_id: str,
    name: Optional[str] = None,
    address: Optional[str] = None,
    cname: Optional[str] = None,
    mx_preference: Optional[int] = None,
    mx_exchange: Optional[str] = None,
    text: Optional[str] = None,
    srv_priority: Optional[int] = None,
    srv_weight: Optional[int] = None,
    srv_port: Optional[int] = None,
    srv_target: Optional[str] = None,
    ttl: Optional[str] = None,
    comment: Optional[str] = None,
    disabled: Optional[bool] = None,
    regexp: Optional[str] = None,
    device: Optional[str] = None
) -> str:
    """Updates a static DNS entry."""
    validate_field(entry_id, V.ROUTEROS_ID, "entry_id")
    validate_field(name, V.HOSTNAME, "name")
    validate_field(address, V.IP_CIDR, "address")
    validate_field(cname, V.HOSTNAME, "cname")
    validate_field(srv_target, V.HOSTNAME, "srv_target")
    validate_field(comment, V.COMMENT, "comment")
    await ctx.info(f"Updating static DNS entry: entry_id={entry_id}")

    cmd = f"/ip dns static set {entry_id}"

    updates = []
    if name:
        updates.append(f'name="{name}"')
    if address is not None:
        if address == "":
            updates.append("!address")
        else:
            updates.append(f"address={address}")
    if cname is not None:
        if cname == "":
            updates.append("!cname")
        else:
            updates.append(f'cname="{cname}"')
    if mx_preference is not None:
        updates.append(f"mx-preference={mx_preference}")
    if mx_exchange is not None:
        if mx_exchange == "":
            updates.append("!mx-exchange")
        else:
            updates.append(f'mx-exchange="{mx_exchange}"')
    if text is not None:
        if text == "":
            updates.append("!text")
        else:
            updates.append(f'text="{ros_quoted(text)}"')
    if srv_priority is not None:
        updates.append(f"srv-priority={srv_priority}")
    if srv_weight is not None:
        updates.append(f"srv-weight={srv_weight}")
    if srv_port is not None:
        updates.append(f"srv-port={srv_port}")
    if srv_target is not None:
        if srv_target == "":
            updates.append("!srv-target")
        else:
            updates.append(f'srv-target="{srv_target}"')
    if ttl is not None:
        if ttl == "":
            updates.append("!ttl")
        else:
            updates.append(f"ttl={ttl}")
    if comment is not None:
        updates.append(f'comment="{ros_quoted(comment)}"')
    if disabled is not None:
        updates.append(f'disabled={"yes" if disabled else "no"}')
    if regexp is not None:
        if regexp == "":
            updates.append("!regexp")
        else:
            updates.append(f'regexp="{ros_quoted(regexp)}"')

    if not updates:
        return "No updates specified."

    cmd += " " + " ".join(updates)

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if no_such_item(result):
        return f"Static DNS entry '{entry_id}' not found."
    if refused(result):
        return f"Failed to update static DNS entry: {result.strip()}"

    details_cmd = f"/ip dns static print detail where .id={entry_id}"
    details = await execute_mikrotik_command(details_cmd, ctx, device=device)

    return f"Static DNS entry updated successfully:\n\n{details}"

@mcp.tool(name="remove_dns_static", annotations=annotate(DESTRUCTIVE, "Remove DNS Static Entry"))
async def mikrotik_remove_dns_static(ctx: Context, entry_id: str, device: Optional[str] = None) -> str:
    """Removes a static DNS entry."""
    await ctx.info(f"Removing static DNS entry: entry_id={entry_id}")

    menu = "/ip dns static"
    resolved = await resolve_item_id(menu, entry_id, ctx, device, execute_mikrotik_command)
    if resolved is None:
        return f"Static DNS entry with ID '{entry_id}' not found."
    if await item_count(menu, resolved, ctx, device, execute_mikrotik_command) != "1":
        return f"Static DNS entry with ID '{entry_id}' not found."
    cmd = f"{menu} remove {resolved}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if "no such item" in result.lower():
        return f"Static DNS entry with ID '{entry_id}' not found."
    if result.strip():
        return f"Failed to remove static DNS entry: {result}"
    if await item_count(menu, resolved, ctx, device, execute_mikrotik_command) != "0":
        return f"Failed to remove static DNS entry: entry '{entry_id}' is still present."

    return f"Static DNS entry with ID '{entry_id}' removed successfully."

@mcp.tool(name="enable_dns_static", annotations=annotate(WRITE_IDEMPOTENT, "Enable DNS Static Entry"))
async def mikrotik_enable_dns_static(ctx: Context, entry_id: str, device: Optional[str] = None) -> str:
    """Enables a static DNS entry."""
    return await mikrotik_update_dns_static(ctx, entry_id, disabled=False, device=device)

@mcp.tool(name="disable_dns_static", annotations=annotate(WRITE_IDEMPOTENT, "Disable DNS Static Entry"))
async def mikrotik_disable_dns_static(ctx: Context, entry_id: str, device: Optional[str] = None) -> str:
    """Disables a static DNS entry."""
    return await mikrotik_update_dns_static(ctx, entry_id, disabled=True, device=device)

@mcp.tool(name="get_dns_cache", annotations=annotate(READ, "DNS Cache"))
async def mikrotik_get_dns_cache(ctx: Context, device: Optional[str] = None) -> str:
    """Gets the current DNS cache."""
    await ctx.info("Getting DNS cache")

    cmd = "/ip dns cache print"
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result or result.strip() == "":
        return "DNS cache is empty."

    return f"DNS CACHE:\n\n{result}"

@mcp.tool(name="flush_dns_cache", annotations=annotate(DESTRUCTIVE, "Flush DNS Cache"))
async def mikrotik_flush_dns_cache(ctx: Context, device: Optional[str] = None) -> str:
    """Flushes the DNS cache."""
    await ctx.info("Flushing DNS cache")

    cmd = "/ip dns cache flush"
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result.strip():
        return "DNS cache flushed successfully."
    else:
        return f"Flush result: {result}"

@mcp.tool(name="get_dns_cache_statistics", annotations=annotate(READ, "DNS Cache Statistics"))
async def mikrotik_get_dns_cache_statistics(ctx: Context, device: Optional[str] = None) -> str:
    """Gets DNS cache statistics."""
    await ctx.info("Getting DNS cache statistics")

    # "/ip dns cache print stats" does not exist on RouterOS 7 ("expected end of command").
    # The cache size, usage and maximum TTL are settings of /ip dns; the number of cached
    # records is the count of /ip dns cache.
    settings = await execute_mikrotik_command("/ip dns print", ctx, device=device)
    entries = (await execute_mikrotik_command("/ip dns cache print count-only", ctx, device=device)).strip()

    if not settings.strip() or settings.lstrip().lower().startswith(("error", "failed")):
        return "Unable to retrieve DNS cache statistics."

    wanted = ("cache-size", "cache-used", "cache-max-ttl")
    lines = []
    for line in settings.splitlines():
        key, _, value = line.partition(":")
        if key.strip() in wanted:
            lines.append(f"{key.strip()}: {value.strip()}")
    if entries.isdigit():
        lines.insert(0, f"cached-records: {entries}")

    if not lines:
        return "Unable to retrieve DNS cache statistics."

    return "DNS CACHE STATISTICS:\n\n" + "\n".join(lines)

@mcp.tool(name="add_dns_regexp", annotations=annotate(WRITE, "Add DNS Regexp Entry"))
async def mikrotik_add_dns_regexp(
    ctx: Context,
    regexp: str,
    address: str,
    ttl: str = "1d",
    comment: Optional[str] = None,
    disabled: bool = False,
    device: Optional[str] = None
) -> str:
    """Adds a DNS regexp entry."""
    await ctx.info(f"Adding DNS regexp entry: regexp={regexp}")

    # A regexp entry is nameless: passing a name makes RouterOS refuse it ("only name or regexp allowed").
    return await mikrotik_add_dns_static(
        name="",
        address=address,
        regexp=regexp,
        ttl=ttl,
        comment=comment,
        disabled=disabled,
        ctx=ctx,
        device=device
    )

@mcp.tool(name="test_dns_query", annotations=annotate(READ, "Test DNS Query"))
async def mikrotik_test_dns_query(
    ctx: Context,
    name: str,
    server: Optional[str] = None,
    type: str = "A",
    device: Optional[str] = None
) -> str:
    """Tests a DNS query.

    Notes:
        type: accepted values are A/ipv4, AAAA/ipv6, any, any6
    """
    validate_field(name, V.HOSTNAME, "name")
    validate_field(server, V.HOSTNAME, "server")
    await ctx.info(f"Testing DNS query: name={name}, type={type}")

    t = {"a": "ipv4", "aaaa": "ipv6"}.get(type.strip().lower(), type.strip().lower())
    if t not in ("ipv4", "ipv6", "any", "any6"):
        return (f"Invalid type '{type}': RouterOS :resolve supports A/ipv4, AAAA/ipv6, any, any6 "
                "(record-type queries such as MX/TXT are not supported).")

    resolve = f':resolve domain-name="{name}"'

    if server:
        resolve += f" server={server}"

    if t != "ipv4":
        resolve += f" type={t}"

    cmd = f":put [{resolve}]"

    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result.strip() or "failure" in result.lower() or result.startswith("Error"):
        return f"Failed to resolve {name}: {result.strip() or 'no response'}"

    return f"DNS QUERY RESULT for {name}:\n\n{result}"

@mcp.tool(name="export_dns_config", annotations=annotate(WRITE, "Export DNS Config"))
async def mikrotik_export_dns_config(ctx: Context, filename: Optional[str] = None, device: Optional[str] = None) -> str:
    """Exports DNS configuration to a file."""
    await ctx.info("Exporting DNS configuration")

    if not filename:
        filename = "dns_config"

    cmd = f"/ip dns export file={filename}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    if not result.strip():
        return f"DNS configuration exported to {filename}.rsc"
    else:
        return f"Export result: {result}"
