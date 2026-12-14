"""Manage named environment variable lists used by RouterOS containers."""

from typing import Optional

from mcp.server.mcpserver import Context

from ...app import DESTRUCTIVE, READ, WRITE, WRITE_IDEMPOTENT, annotate, mcp
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import is_missing, refused
from .._shared.selectors import has_item_rows
from ._common import env_where, valid_key, valid_list
from ...sensitive import redact_sensitive_text

_MENU = "/container/envs"


@mcp.tool(name="list_container_envs", annotations=annotate(READ, "List Container Variables"))
async def mikrotik_list_container_envs(
    ctx: Context,
    list_name: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Lists container environment variable names without exposing their values."""
    if list_name is not None and not valid_list(list_name):
        return "Error: invalid environment list name."
    await ctx.info("Listing container environment variable names")
    cmd = f"{_MENU} print detail proplist=list,key"
    if list_name is not None:
        cmd += f' where list="{list_name}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if not has_item_rows(result):
        return f"No environment variables found in list '{list_name}'." if list_name else "No container environment variables found."
    return f"CONTAINER ENVIRONMENT VARIABLES (values omitted):\n\n{result}"


@mcp.tool(name="create_container_env", annotations=annotate(WRITE, "Add Container Variable"))
async def mikrotik_create_container_env(
    ctx: Context,
    list_name: str,
    key: str,
    env_value: str,
    device: Optional[str] = None,
) -> str:
    """Adds a variable to a container environment list without returning or logging its value."""
    if not valid_list(list_name) or not valid_key(key):
        return "Error: invalid environment list name or variable key."
    if any(ord(ch) < 32 for ch in env_value):
        return "Error: variable values cannot contain control characters."
    await ctx.info(f"Adding container variable: list={list_name}, key={key}")
    where = env_where(list_name, key)
    if not await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Environment variable '{key}' already exists in list '{list_name}'."
    escaped = ros_quoted(env_value)
    result = await execute_mikrotik_command(
        f'{_MENU} add list="{list_name}" key="{key}" value="{escaped}"',
        ctx, device=device, redact=[env_value, escaped],
    )
    if refused(result):
        detail = redact_sensitive_text(result.strip(), [env_value, escaped])
        return f"Failed to add environment variable '{key}': {detail}"
    count = await execute_mikrotik_command(f"{_MENU} print count-only where {where}", ctx, device=device)
    if count.strip() == "0":
        return f"Creation of environment variable '{key}' was not confirmed."
    return f"Environment variable '{key}' added to list '{list_name}'; its value is hidden."


@mcp.tool(name="update_container_env", annotations=annotate(WRITE_IDEMPOTENT, "Update Container Variable"))
async def mikrotik_update_container_env(
    ctx: Context,
    list_name: str,
    key: str,
    env_value: str,
    device: Optional[str] = None,
) -> str:
    """Changes a container environment variable without returning or logging its value."""
    if not valid_list(list_name) or not valid_key(key):
        return "Error: invalid environment list name or variable key."
    if any(ord(ch) < 32 for ch in env_value):
        return "Error: variable values cannot contain control characters."
    await ctx.info(f"Updating container variable: list={list_name}, key={key}")
    where = env_where(list_name, key)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Environment variable '{key}' was not found in list '{list_name}'."
    escaped = ros_quoted(env_value)
    result = await execute_mikrotik_command(
        f'{_MENU} set [find where {where}] value="{escaped}"',
        ctx, device=device, redact=[env_value, escaped],
    )
    if refused(result):
        detail = redact_sensitive_text(result.strip(), [env_value, escaped])
        return f"Failed to update environment variable '{key}': {detail}"
    count = await execute_mikrotik_command(f"{_MENU} print count-only where {where}", ctx, device=device)
    if count.strip() == "0":
        return f"Update of environment variable '{key}' was not confirmed."
    return f"Environment variable '{key}' updated; its value is hidden."


@mcp.tool(name="remove_container_env", annotations=annotate(DESTRUCTIVE, "Remove Container Variable"))
async def mikrotik_remove_container_env(
    ctx: Context,
    list_name: str,
    key: str,
    device: Optional[str] = None,
) -> str:
    """Removes a variable from a container environment list."""
    if not valid_list(list_name) or not valid_key(key):
        return "Error: invalid environment list name or variable key."
    await ctx.info(f"Removing container variable: list={list_name}, key={key}")
    where = env_where(list_name, key)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Environment variable '{key}' was not found in list '{list_name}'."
    result = await execute_mikrotik_command(f"{_MENU} remove [find where {where}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove environment variable '{key}': {result.strip()}"
    count = await execute_mikrotik_command(f"{_MENU} print count-only where {where}", ctx, device=device)
    if count.strip() != "0":
        return f"Removal of environment variable '{key}' was not confirmed."
    return f"Environment variable '{key}' removed from list '{list_name}'."
