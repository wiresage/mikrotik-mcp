"""Manage named RouterOS paths mounted into containers."""

from typing import Literal, Optional

from mcp.server.mcpserver import Context

from ...app import DESTRUCTIVE, READ, WRITE, WRITE_IDEMPOTENT, annotate, mcp
from ...connector import execute_mikrotik_command
from .._shared.results import is_missing, refused
from .._shared.selectors import has_item_rows
from ._common import mount_where, valid_container_path, valid_list, valid_path

_MENU = "/container/mounts"
MountMode = Literal["rw", "ro", "rw,noexec", "ro,noexec"]


@mcp.tool(name="list_container_mounts", annotations=annotate(READ, "List Container Mounts"))
async def mikrotik_list_container_mounts(
    ctx: Context,
    list_name: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Lists RouterOS directories mounted into containers."""
    if list_name is not None and not valid_list(list_name):
        return "Error: invalid mount list name."
    await ctx.info("Listing container mount definitions")
    cmd = f"{_MENU} print detail proplist=list,src,dst,mode"
    if list_name is not None:
        cmd += f' where list="{list_name}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if not has_item_rows(result):
        return f"No mounts found in list '{list_name}'." if list_name else "No container mounts found."
    return f"CONTAINER MOUNTS:\n\n{result}"


@mcp.tool(name="create_container_mount", annotations=annotate(WRITE, "Add Container Mount"))
async def mikrotik_create_container_mount(
    ctx: Context,
    list_name: str,
    src: str,
    dst: str,
    mode: MountMode = "rw",
    device: Optional[str] = None,
) -> str:
    """Adds a RouterOS directory mount to a container mount list."""
    if not valid_list(list_name) or not valid_path(src) or not valid_container_path(dst):
        return "Error: invalid mount list name or path."
    await ctx.info(f"Adding container mount: list={list_name}, destination={dst}")
    where = mount_where(list_name, dst)
    if not await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Mount destination '{dst}' already exists in list '{list_name}'."
    result = await execute_mikrotik_command(
        f'{_MENU} add list="{list_name}" src={src} dst="{dst}" mode="{mode}"', ctx, device=device
    )
    if refused(result):
        return f"Failed to add mount '{dst}': {result.strip()}"
    count = await execute_mikrotik_command(f"{_MENU} print count-only where {where}", ctx, device=device)
    if count.strip() == "0":
        return f"Creation of mount '{dst}' was not confirmed."
    return f"Mount '{dst}' added to list '{list_name}'. If the source path is absent, RouterOS may initialize it from the container image."


@mcp.tool(name="update_container_mount", annotations=annotate(WRITE_IDEMPOTENT, "Update Container Mount"))
async def mikrotik_update_container_mount(
    ctx: Context,
    list_name: str,
    dst: str,
    src: Optional[str] = None,
    new_dst: Optional[str] = None,
    mode: Optional[MountMode] = None,
    device: Optional[str] = None,
) -> str:
    """Updates a container mount source, destination, or access mode."""
    if not valid_list(list_name) or not valid_container_path(dst) or (src is not None and not valid_path(src)) or (new_dst is not None and not valid_container_path(new_dst)):
        return "Error: invalid mount list name or path."
    updates = []
    if src is not None:
        updates.append(f"src={src}")
    if new_dst is not None:
        updates.append(f'dst="{new_dst}"')
    if mode is not None:
        updates.append(f'mode="{mode}"')
    if not updates:
        return "Error: specify at least one mount property to update."
    await ctx.info(f"Updating container mount: list={list_name}, destination={dst}")
    where = mount_where(list_name, dst)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Mount '{dst}' was not found in list '{list_name}'."
    result = await execute_mikrotik_command(f"{_MENU} set [find where {where}] {' '.join(updates)}", ctx, device=device)
    if refused(result):
        return f"Failed to update mount '{dst}': {result.strip()}"
    verify_dst = new_dst or dst
    count = await execute_mikrotik_command(
        f"{_MENU} print count-only where {mount_where(list_name, verify_dst)}", ctx, device=device
    )
    if count.strip() == "0":
        return f"Update of mount '{dst}' was not confirmed."
    return f"Mount '{verify_dst}' updated in list '{list_name}'."


@mcp.tool(name="remove_container_mount", annotations=annotate(DESTRUCTIVE, "Remove Container Mount"))
async def mikrotik_remove_container_mount(
    ctx: Context,
    list_name: str,
    dst: str,
    device: Optional[str] = None,
) -> str:
    """Removes a mount definition from a container mount list."""
    if not valid_list(list_name) or not valid_container_path(dst):
        return "Error: invalid mount list name or destination path."
    await ctx.info(f"Removing container mount: list={list_name}, destination={dst}")
    where = mount_where(list_name, dst)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Mount '{dst}' was not found in list '{list_name}'."
    result = await execute_mikrotik_command(f"{_MENU} remove [find where {where}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove mount '{dst}': {result.strip()}"
    count = await execute_mikrotik_command(f"{_MENU} print count-only where {where}", ctx, device=device)
    if count.strip() != "0":
        return f"Removal of mount '{dst}' was not confirmed."
    return f"Mount '{dst}' removed from list '{list_name}'."
