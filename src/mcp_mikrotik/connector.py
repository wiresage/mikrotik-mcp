import asyncio
import logging
from typing import Optional, Sequence

from mcp.server.mcpserver import Context

from . import config
from .connection_pool import get_connection_pool
from .inventory import DeviceNotFoundError, get_inventory
from .sensitive import REDACTED, redact_if_enabled

logger = logging.getLogger(__name__)


def _redacted(text: str, secrets: Optional[Sequence[str]]) -> str:
    """Blank out secret values before anything is logged.

    Commands are logged to the server log and sent to the client as a log
    notification, so a tool carrying a credential has no way to keep it out
    of either sink on its own (issue #151). Longest first, so one secret
    that contains another cannot leave a fragment behind.
    """
    if not secrets:
        return text
    for secret in sorted((s for s in secrets if s), key=len, reverse=True):
        text = text.replace(secret, REDACTED)
    return text


def _shown(text: str, secrets: Optional[Sequence[str]]) -> str:
    """What the logs and client notifications may show of ``text``.

    Values a tool declared are always blanked, whatever the server mode.
    Sensitive-hiding mode then also blanks anything that looks like a
    credential. Declared values go first: a secret containing a quote or a
    comma is gone before the pattern pass could split it and leave its tail.
    """
    return redact_if_enabled(_redacted(text, secrets), secrets or ())


def _execute_pooled(
    command: str, title: str, terminal_width: Optional[int] = None
) -> str:
    """Run a command on a reused connection.

    The connection is checked immediately before the command is sent. If the
    transport died while the connection sat in the pool, it is discarded and a
    fresh one is taken — a retry before sending cannot duplicate a write. A
    failure after sending is reported, never replayed.
    """
    manager = get_connection_pool()
    pool, client = manager.checkout(title, terminal_width=terminal_width)
    try:
        if not manager.is_alive(client):
            manager.checkin(pool, client, healthy=False)
            pool, client = manager.checkout(title, terminal_width=terminal_width)
        result = client.execute_command(command)
    except BaseException:
        manager.checkin(pool, client, healthy=False)
        raise
    else:
        manager.checkin(pool, client, healthy=True)
        return result


def _execute_sync(
    command: str,
    device: Optional[str] = None,
    redact: Optional[Sequence[str]] = None,
    terminal_width: Optional[int] = None,
) -> str:
    """Execute a MikroTik command over SSH (blocking).

    By default each call opens its own connection and closes it again, so
    concurrent sessions never share a client. With ``MIKROTIK_CONNECTION_REUSE``
    enabled the call takes a pooled connection instead, which keeps the router's
    login log to one entry per reconnect rather than one per command.
    """
    inventory = get_inventory()
    target = inventory.resolve(device)
    logger.info("Executing MikroTik command on '%s': %s", target.title, _shown(command, redact))

    if config.mikrotik_config.connection_reuse:
        result = _execute_pooled(command, target.title, terminal_width)
    else:
        extra = {"terminal_width": terminal_width} if terminal_width else {}
        with inventory.session(target.title, **extra) as client:
            result = client.execute_command(command)

    logger.info("Command result: %r", _shown(result, redact))
    return result


def download_file_sync(filename: str, device: Optional[str] = None) -> bytes:
    """Download a file from the target device over SFTP and return its bytes."""
    inventory = get_inventory()
    target = inventory.resolve(device)
    logger.info(f"Downloading file from '{target.title}': {filename}")

    if config.mikrotik_config.connection_reuse:
        with get_connection_pool().session(target.title) as client:
            return client.download_file(filename)
    with inventory.session(target.title) as client:
        return client.download_file(filename)


def upload_file_sync(filename: str, data: bytes, device: Optional[str] = None) -> None:
    """Upload bytes to a file on the target device over SFTP."""
    inventory = get_inventory()
    target = inventory.resolve(device)
    logger.info(f"Uploading file to '{target.title}': {filename} ({len(data)} bytes)")

    if config.mikrotik_config.connection_reuse:
        with get_connection_pool().session(target.title) as client:
            client.upload_file(filename, data)
        return
    with inventory.session(target.title) as client:
        client.upload_file(filename, data)


async def execute_mikrotik_command(
    command: str,
    ctx: Context,
    device: Optional[str] = None,
    redact: Optional[Sequence[str]] = None,
    terminal_width: Optional[int] = None,
) -> str:
    """Execute a MikroTik command on the selected device and return the output.

    ``device`` is the inventory title of the target. It may be omitted when the
    inventory holds exactly one device.

    ``redact`` lists values that must not reach the logs: each is replaced
    with ``***`` in the server log and in the notification sent to the
    client, in every server mode. The command itself is sent to the device
    unchanged, and the result is returned to the caller unchanged.

    ``terminal_width`` asks RouterOS for a wider console on this connection
    (login option ``<user>+<n>w``). Without a terminal RouterOS lays tables out
    for 80 columns and drops the columns that do not fit, which empties
    commands such as torch of their rates. It is ignored in Safe Mode, whose
    shell is already open.

    When Safe Mode is active *for that device* the command is routed through
    that device's persistent interactive shell so it runs inside the safe-mode
    context.
    """
    from .safe_mode import get_safe_mode_manager

    # Resolve the target first so a bad/missing device is reported clearly and
    # never silently executed somewhere else.
    try:
        target = get_inventory().resolve(device)
    except DeviceNotFoundError as exc:
        msg = f"Error: {exc}"
        await ctx.error(msg)
        return msg

    safe_mgr = get_safe_mode_manager(target.title)
    if safe_mgr.is_active:
        await ctx.info(_shown(f"Executing on '{target.title}' (safe mode): {command}", redact))
        try:
            result = await asyncio.to_thread(safe_mgr.execute, command)
        except Exception as e:
            result = f"Error executing command in safe mode session: {str(e)}"
    else:
        await ctx.info(_shown(f"Executing on '{target.title}': {command}", redact))
        try:
            extra = {"terminal_width": terminal_width} if terminal_width else {}
            result = await asyncio.to_thread(_execute_sync, command, target.title, redact, **extra)
        except ConnectionError as e:
            result = f"Error: {str(e)}"
        except Exception as e:
            result = f"Error executing command: {str(e)}"

    logger.info("Command result: %r", _shown(result, redact))
    if result.startswith("Error"):
        await ctx.error(_shown(result, redact))
    return result
