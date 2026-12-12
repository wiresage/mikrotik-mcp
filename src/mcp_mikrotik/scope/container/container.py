"""Read and manage RouterOS containers by their configured names."""

import re
from typing import Optional

from mcp.server.mcpserver import Context

from ...app import DESTRUCTIVE, READ, WRITE, WRITE_IDEMPOTENT, annotate, mcp
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import is_missing, refused
from .._shared.selectors import has_item_rows

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
_INTERFACE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,62}$")
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,254}$")
_PATH_RE = re.compile(r"^[A-Za-z0-9_./-]{1,255}$")
_MENU = "/container"
# Never dump `env-current` or `config-json`: both can contain image secrets.
_SAFE_PROPLIST = "name,tag,os,arch,interface,root-dir,logging,start-on-boot,comment"


def _valid_name(name: str) -> bool:
    return bool(_NAME_RE.fullmatch(name))


def _where(name: str) -> str:
    return f'name="{ros_quoted(name)}"'


def _valid_path(path: str) -> bool:
    return bool(_PATH_RE.fullmatch(path)) and ".." not in path.split("/")


@mcp.tool(name="list_containers", annotations=annotate(READ, "List Containers"))
async def mikrotik_list_containers(
    ctx: Context,
    name: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Lists RouterOS containers and their current state."""
    if name is not None and not _valid_name(name):
        return "Error: container name must use letters, numbers, dot, underscore, or hyphen."
    await ctx.info("Listing RouterOS containers")
    cmd = f"{_MENU} print detail proplist={_SAFE_PROPLIST}"
    if name is not None:
        cmd += f" where {_where(name)}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if not has_item_rows(result):
        return f"Container '{name}' not found." if name else "No containers found."
    return f"CONTAINERS:\n\n{result}"


@mcp.tool(name="create_container", annotations=annotate(WRITE, "Create Container"))
async def mikrotik_create_container(
    ctx: Context,
    name: str,
    interface: str,
    remote_image: Optional[str] = None,
    image_file: Optional[str] = None,
    root_dir: Optional[str] = None,
    start_on_boot: bool = False,
    logging: bool = False,
    device: Optional[str] = None,
) -> str:
    """Creates a container from a registry image or a RouterOS image archive."""
    if not _valid_name(name):
        return "Error: invalid container name. Use letters, numbers, dot, underscore, or hyphen."
    if not _INTERFACE_RE.fullmatch(interface):
        return "Error: invalid veth interface name."
    if bool(remote_image) == bool(image_file):
        return "Error: provide exactly one of remote_image or image_file."
    if remote_image and not _IMAGE_RE.fullmatch(remote_image):
        return "Error: invalid registry image reference."
    if image_file and not _valid_path(image_file):
        return "Error: invalid RouterOS image archive path."
    if root_dir and not _valid_path(root_dir):
        return "Error: invalid container root directory path."

    await ctx.info(f"Creating container: name={name}, interface={interface}")
    where = _where(name)
    if not await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' already exists."

    image_property = f"remote-image={remote_image}" if remote_image else f"file={image_file}"
    cmd = f"{_MENU} add name={name} interface={interface} {image_property}"
    if root_dir:
        cmd += f" root-dir={root_dir}"
    cmd += f" start-on-boot={'yes' if start_on_boot else 'no'}"
    cmd += f" logging={'yes' if logging else 'no'}"
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if refused(result):
        return f"Failed to create container '{name}': {result.strip()}"

    count = await execute_mikrotik_command(f'{_MENU} print count-only where {where}', ctx, device=device)
    if count.strip() == "0":
        return f"Container creation was not confirmed for '{name}'."
    return f"Container '{name}' was created. Image download or extraction may still be in progress; use list_containers to check status."


@mcp.tool(name="update_container", annotations=annotate(WRITE_IDEMPOTENT, "Update Container"))
async def mikrotik_update_container(
    ctx: Context,
    name: str,
    start_on_boot: Optional[bool] = None,
    logging: Optional[bool] = None,
    comment: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Updates a container's startup policy, logging, or comment."""
    if not _valid_name(name):
        return "Error: invalid container name."
    updates = []
    if start_on_boot is not None:
        updates.append(f"start-on-boot={'yes' if start_on_boot else 'no'}")
    if logging is not None:
        updates.append(f"logging={'yes' if logging else 'no'}")
    if comment is not None:
        updates.append(f'comment="{ros_quoted(comment)}"')
    if not updates:
        return "Error: specify at least one container setting to update."

    await ctx.info(f"Updating container settings: name={name}")
    where = _where(name)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    result = await execute_mikrotik_command(f"{_MENU} set [find where {where}] {' '.join(updates)}", ctx, device=device)
    if refused(result):
        return f"Failed to update container '{name}': {result.strip()}"
    verify = await execute_mikrotik_command(
        f"{_MENU} print detail proplist={_SAFE_PROPLIST} where {where}", ctx, device=device
    )
    if not has_item_rows(verify):
        return f"Update command completed, but container '{name}' could not be verified."
    return f"Container '{name}' settings updated:\n\n{verify}"


@mcp.tool(name="remove_container", annotations=annotate(DESTRUCTIVE, "Remove Container"))
async def mikrotik_remove_container(
    ctx: Context,
    name: str,
    device: Optional[str] = None,
) -> str:
    """Removes a stopped RouterOS container entry by name."""
    if not _valid_name(name):
        return "Error: invalid container name."
    await ctx.info(f"Removing container: name={name}")
    where = _where(name)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    state = await execute_mikrotik_command(
        f"{_MENU} print detail proplist={_SAFE_PROPLIST} where {where}", ctx, device=device
    )
    if not has_item_rows(state):
        return f"Container '{name}' not found."
    stopped = "status=stopped" in state.lower() or bool(re.search(r"^\s*\d+\s+S(?:\s|$)", state, re.MULTILINE))
    active = bool(re.search(r"^\s*\d+\s+[RNTCEH](?:\s|$)", state, re.MULTILINE))
    if active or not stopped:
        return f"Container '{name}' is not confirmed stopped. Stop it before removing it."
    result = await execute_mikrotik_command(f"{_MENU} remove [find where {where}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove container '{name}': {result.strip()}"
    remaining = await execute_mikrotik_command(f'{_MENU} print count-only where {where}', ctx, device=device)
    if remaining.strip() != "0":
        return f"Removal of container '{name}' was not confirmed."
    return f"Container '{name}' removed."


async def _lifecycle(action: str, name: str, ctx: Context, device: Optional[str]) -> str:
    if not _valid_name(name):
        return "Error: invalid container name."
    await ctx.info(f"{action.capitalize()} container: name={name}")
    where = _where(name)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    result = await execute_mikrotik_command(f"{_MENU}/{action} [find where {where}]", ctx, device=device)
    if refused(result):
        return f"Failed to {action} container '{name}': {result.strip()}"
    state = await execute_mikrotik_command(
        f"{_MENU} print detail proplist={_SAFE_PROPLIST} where {where}", ctx, device=device
    )
    if not has_item_rows(state):
        return f"{action.capitalize()} request accepted, but container '{name}' could not be verified."
    return f"{action.capitalize()} request accepted for '{name}'. Current RouterOS state:\n\n{state}"


@mcp.tool(name="start_container", annotations=annotate(WRITE_IDEMPOTENT, "Start Container"))
async def mikrotik_start_container(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Starts a container and reports its current RouterOS state."""
    return await _lifecycle("start", name, ctx, device)


@mcp.tool(name="stop_container", annotations=annotate(WRITE_IDEMPOTENT, "Stop Container"))
async def mikrotik_stop_container(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Stops a container and reports its current RouterOS state."""
    return await _lifecycle("stop", name, ctx, device)
