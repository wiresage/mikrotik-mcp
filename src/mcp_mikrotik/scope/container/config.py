"""Read and update global RouterOS container registry and storage settings."""

from typing import Annotated, Optional
from urllib.parse import urlsplit

from mcp.server.mcpserver import Context
from pydantic import Field

from ...app import READ, WRITE_IDEMPOTENT, annotate, mcp
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import refused
from ...sensitive import redact_sensitive_text
from ._common import valid_path

_MENU = "/container/config"
_SAFE_PROPLIST = "registry-url,tmpdir,layer-dir,memory-high,memory-max,swap-max,username"


def _valid_registry_url(value: str) -> bool:
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment


@mcp.tool(name="get_container_config", annotations=annotate(READ, "Get Container Settings"))
async def mikrotik_get_container_config(ctx: Context, device: Optional[str] = None) -> str:
    """Reads global container registry, extraction directory, and memory settings."""
    await ctx.info("Reading global container settings")
    result = await execute_mikrotik_command(f"{_MENU} print detail proplist={_SAFE_PROPLIST}", ctx, device=device)
    if not result.strip():
        return "No container settings were returned."
    return f"CONTAINER SETTINGS (registry password omitted):\n\n{result}"


@mcp.tool(name="update_container_config", annotations=annotate(WRITE_IDEMPOTENT, "Update Container Settings"))
async def mikrotik_update_container_config(
    ctx: Context,
    registry_url: Optional[str] = None,
    tmpdir: Optional[str] = None,
    layer_dir: Optional[str] = None,
    memory_high: Optional[Annotated[int, Field(ge=1)]] = None,
    memory_max: Optional[Annotated[int, Field(ge=1_000_000)]] = None,
    swap_max: Optional[Annotated[int, Field(ge=1)]] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Updates global container registry, extraction directory, memory limit, or credentials."""
    updates = []
    secrets = []
    if registry_url is not None:
        if not _valid_registry_url(registry_url):
            return "Error: registry_url must be an HTTPS URL without embedded credentials, query, or fragment."
        updates.append(f'registry-url="{ros_quoted(registry_url)}"')
    if tmpdir is not None:
        if not valid_path(tmpdir):
            return "Error: invalid extraction directory path."
        updates.append(f"tmpdir={tmpdir}")
    if layer_dir is not None:
        if not valid_path(layer_dir):
            return "Error: invalid image layer directory path."
        updates.append(f"layer-dir={layer_dir}")
    if memory_high is not None:
        updates.append(f"memory-high={memory_high}")
    if memory_max is not None:
        updates.append(f"memory-max={memory_max}")
    if swap_max is not None:
        updates.append(f"swap-max={swap_max}")
    if username is not None:
        if not username or len(username) > 128 or any(ord(ch) < 32 for ch in username):
            return "Error: username must be 1 to 128 printable characters."
        updates.append(f'username="{ros_quoted(username)}"')
    if password is not None:
        if not password or any(ord(ch) < 32 for ch in password):
            return "Error: password must be non-empty and contain no control characters."
        updates.append(f'password="{ros_quoted(password)}"')
        secrets = [password, ros_quoted(password)]
    if registry_url is not None:
        secrets.extend([registry_url, ros_quoted(registry_url)])
    if not updates:
        return "Error: specify at least one container setting to update."

    await ctx.info("Updating global container settings")
    result = await execute_mikrotik_command(
        f"{_MENU} set {' '.join(updates)}", ctx, device=device, redact=secrets or None
    )
    if refused(result):
        return f"Failed to update container settings: {redact_sensitive_text(result.strip(), secrets)}"
    current = await execute_mikrotik_command(
        f"{_MENU} print detail proplist={_SAFE_PROPLIST}", ctx, device=device
    )
    if not current.strip():
        return "Update command completed, but global container settings could not be verified."
    if password is not None and len(updates) == 1 and registry_url is None:
        return "Registry password update command completed; the password is intentionally not read back."
    return f"Container settings updated. Registry password omitted from readback:\n\n{current}"
