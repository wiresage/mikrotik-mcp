"""Certificates (/certificate): inspect, create, sign, import, export, ACME (Let's Encrypt), CRL and global settings."""

import asyncio
import re
from typing import Annotated, List, Literal, Optional, Tuple

from mcp.server.mcpserver import Context
from pydantic import Field

from ...app import DANGEROUS, DESTRUCTIVE, READ, WRITE, WRITE_IDEMPOTENT, annotate, mcp
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import is_missing, refused
from .._shared.selectors import has_item_rows

_MENU = "/certificate"
_WORDS_RE = re.compile(r"^[a-z0-9-]+(,[a-z0-9-]+)*$")  # key usages, trust store services
_DOMAIN_RE = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z][A-Za-z0-9-]{0,61}[A-Za-z0-9]$")
_FINGERPRINT_RE = re.compile(r"^[0-9a-f]+$")
_IMPORT_COUNT_RE = re.compile(r"([a-z-]+): (\d+)")
_ACME_POLLS = 10
_ACME_POLL_SECONDS = 3


def _named(name: str) -> str:
    return f'name="{ros_quoted(name)}"'


def _secrets(passphrase: Optional[str]) -> Optional[list]:
    # the command carries the escaped form, so both forms are kept out of the logs
    return [passphrase, ros_quoted(passphrase)] if passphrase else None


async def _get(name: str, prop: str, ctx: Context, device: Optional[str]) -> str:
    """One property of a certificate as RouterOS prints it; a flag is `true` or empty."""
    result = await execute_mikrotik_command(f":put [{_MENU} get [find {_named(name)}] {prop}]", ctx, device=device)
    return result.strip()


async def _missing(name: str, ctx: Context, device: Optional[str]) -> bool:
    return await is_missing(_MENU, _named(name), ctx, device, execute_mikrotik_command)


async def _issued_by(name: str, ctx: Context, device: Optional[str]) -> Tuple[List[str], str]:
    """The certificates RouterOS deletes together with `name`: those it signed on this router, and those they signed.

    Returns their names and an empty string, or what RouterOS answered when it could not be asked.
    """
    issued, ask = [], [name]
    while ask:
        result = await execute_mikrotik_command(
            f':foreach i in=[{_MENU} find where ca="{ros_quoted(ask.pop(0))}"] do={{:put ("issued=" . [{_MENU} get $i name])}}',
            ctx, device=device,
        )
        for line in result.splitlines():
            if not line.strip():
                continue
            marker, found, child = line.strip().partition("=")
            if marker != "issued" or not found:
                return [], result.strip()
            if child != name and child not in issued:
                issued.append(child)
                ask.append(child)
    return issued, ""


def _rows_or_nothing(result: str, heading: str, empty: str) -> str:
    if has_item_rows(result):
        return f"{heading}:\n\n{result}"
    if result.strip() and not result.startswith("Flags:"):
        return f"Failed to read certificates: {result.strip()}"
    return empty


@mcp.tool(name="list_certificates", annotations=annotate(READ, "List Certificates"))
async def mikrotik_list_certificates(
    ctx: Context,
    name_filter: Optional[str] = None,
    expired_only: bool = False,
    trusted_only: bool = False,
    ca_only: bool = False,
    device: Optional[str] = None,
) -> str:
    """Lists certificates with their flags, names, validity and fingerprints.

    Notes:
        name_filter is a RouterOS regular expression matched against the name.
    """
    await ctx.info("Listing certificates")
    filters = []
    if name_filter:
        filters.append(f'name~"{ros_quoted(name_filter)}"')
    if expired_only:
        filters.append("expired=yes")
    if trusted_only:
        filters.append("trusted=yes")
    if ca_only:
        filters.append("authority=yes")

    cmd = f"{_MENU} print detail"
    if filters:
        cmd += " where " + " ".join(filters)
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    return _rows_or_nothing(result, "CERTIFICATES", "No certificates found.")


@mcp.tool(name="get_certificate", annotations=annotate(READ, "Get Certificate"))
async def mikrotik_get_certificate(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Shows one certificate: flags, subject, key usage, validity and fingerprint."""
    await ctx.info(f"Getting certificate: {name}")
    result = await execute_mikrotik_command(f"{_MENU} print detail where {_named(name)}", ctx, device=device)
    return _rows_or_nothing(result, f"CERTIFICATE DETAILS ({name})", f"Certificate '{name}' not found.")


@mcp.tool(name="check_certificate_expiry", annotations=annotate(READ, "Check Certificate Expiry"))
async def mikrotik_check_certificate_expiry(
    ctx: Context,
    days: Annotated[int, Field(ge=1, le=3650)] = 30,
    device: Optional[str] = None,
) -> str:
    """Reports certificates that are expired, expire within `days` days, or fail ACME renewal."""
    await ctx.info("Checking certificate expiry")
    # the router decides what is expired and what expires soon; the name goes last because it can hold any character
    columns = (
        f"[{_MENU} get $c expired]",
        f"[:len [{_MENU} get $c fingerprint]]",
        f'([:typeof $e] = "time" && $e <= {days}d)',
        "$e",
        f"[{_MENU} get $c invalid-after]",
        f"[{_MENU} get $c acme-status]",
        f"[{_MENU} get $c name]",
    )
    cmd = (
        f":foreach c in=[{_MENU} find] do={{:local e [{_MENU} get $c expires-after]; "
        ":put (" + ' . "|" . '.join(columns) + ")}"
    )
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    rows = [line.split("|", len(columns) - 1) for line in result.splitlines() if line.strip()]
    if any(len(row) != len(columns) for row in rows):
        return f"Failed to check certificate expiry: {result.strip()}"
    if not rows:
        return "No certificates found on the device."

    expired, soon, failing, valid, unsigned = [], [], [], [], []
    for is_expired, fingerprint, is_soon, left, until, acme, name in rows:
        signed = fingerprint != "0"
        line = f"- {name}"
        if signed:
            line += f": valid until {until}" + (f", {left} left" if left else "")
        if acme:
            line += f" [ACME: {acme}]"
        acme_failing = "fail" in acme or "error" in acme
        if signed and is_expired == "true":
            expired.append(line)
        elif acme_failing:
            failing.append(line)
        elif not signed:
            unsigned.append(line)
        elif is_soon == "true":
            soon.append(line)
        else:
            valid.append(line)

    report = [f"CERTIFICATE EXPIRY REPORT (warning window: {days} days)"]
    if not (expired or soon or failing):
        report.append(f"No certificate is expired, expiring within {days} days or failing ACME renewal.")
    for title, lines in (
        ("EXPIRED", expired),
        (f"EXPIRING within {days} days", soon),
        ("ACME FAILING", failing),
        ("Valid", valid),
        ("Not signed (templates and requests)", unsigned),
    ):
        if lines:
            report += ["", f"{title} ({len(lines)}):", *lines]
    return "\n".join(report)


@mcp.tool(name="create_certificate", annotations=annotate(WRITE, "Create Certificate Template"))
async def mikrotik_create_certificate(
    ctx: Context,
    name: str,
    common_name: str,
    key_size: Literal[1024, 2048, 4096] = 2048,
    days_valid: Annotated[int, Field(ge=1)] = 365,
    key_usage: Optional[str] = None,
    subject_alt_name: Optional[str] = None,
    trusted: bool = False,
    device: Optional[str] = None,
) -> str:
    """Creates a certificate template, which sign_certificate then turns into a certificate.

    Notes:
        key_usage is a comma-separated list such as "tls-server", or "key-cert-sign,crl-sign" for a CA.
        subject_alt_name looks like "DNS:router.lan,IP:192.168.88.1".
    """
    if key_usage and not _WORDS_RE.match(key_usage):
        return f"Invalid key_usage: '{key_usage}'. Use a comma-separated list such as \"tls-server\"."

    await ctx.info(f"Creating certificate template: {name}")
    cmd = (
        f'{_MENU} add {_named(name)} common-name="{ros_quoted(common_name)}" '
        f"key-size={key_size} days-valid={days_valid}"
    )
    if key_usage:
        cmd += f" key-usage={key_usage}"
    if subject_alt_name:
        cmd += f' subject-alt-name="{ros_quoted(subject_alt_name)}"'
    if trusted:
        cmd += " trusted=yes"

    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if refused(result):
        return f"Failed to create certificate: {result.strip()}"
    if await _missing(name, ctx, device):
        return f"Failed to create certificate: '{name}' is not on the router."
    return f"Certificate template '{name}' created successfully. Sign it with sign_certificate."


@mcp.tool(name="sign_certificate", annotations=annotate(WRITE, "Sign Certificate"))
async def mikrotik_sign_certificate(
    ctx: Context,
    name: str,
    ca: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Signs a certificate template, self-signed or with the CA certificate named in `ca`."""
    await ctx.info(f"Signing certificate: {name}")
    if await _missing(name, ctx, device):
        return f"Certificate '{name}' not found."

    cmd = f"{_MENU} sign [find {_named(name)}]"
    if ca:
        cmd += f' ca="{ros_quoted(ca)}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device)

    # signing prints progress lines; anything else is a refusal
    lines = (line.strip() for line in result.splitlines())
    refusal = " ".join(line for line in lines if line and not line.startswith("progress:"))
    signed = bool(_FINGERPRINT_RE.match(await _get(name, "fingerprint", ctx, device)))
    if refusal:
        return f"Failed to sign certificate: {refusal}" + (f" ('{name}' is already signed)" if signed else "")
    if not signed:
        return f"Failed to sign certificate: the router did not sign '{name}'."
    return f"Certificate '{name}' signed successfully."


@mcp.tool(name="update_certificate", annotations=annotate(WRITE_IDEMPOTENT, "Update Certificate"))
async def mikrotik_update_certificate(
    ctx: Context,
    name: str,
    trusted: Optional[bool] = None,
    new_name: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Renames a certificate or changes whether the router trusts it."""
    updates = []
    if trusted is not None:
        updates.append(f"trusted={'yes' if trusted else 'no'}")
    if new_name:
        updates.append(_named(new_name))
    if not updates:
        return "No updates specified."

    await ctx.info(f"Updating certificate: {name}")
    if await _missing(name, ctx, device):
        return f"Certificate '{name}' not found."

    result = await execute_mikrotik_command(
        f"{_MENU} set [find {_named(name)}] " + " ".join(updates), ctx, device=device
    )
    if refused(result):
        return f"Failed to update certificate: {result.strip()}"

    current = new_name or name
    if new_name and await _missing(new_name, ctx, device):
        return f"Failed to update certificate: '{name}' was not renamed."
    if trusted is not None and (await _get(current, "trusted", ctx, device) == "true") != trusted:
        return f"Failed to update certificate: trusted did not change on '{current}'."
    return f"Certificate '{current}' updated successfully."


@mcp.tool(name="remove_certificate", annotations=annotate(DESTRUCTIVE, "Remove Certificate"))
async def mikrotik_remove_certificate(
    ctx: Context, name: str, remove_issued: bool = False, device: Optional[str] = None
) -> str:
    """Removes a certificate together with its private key.

    Notes:
        When RouterOS removes a CA it signed with, it also deletes every certificate that CA issued, with their private
        keys. Such a CA is only removed with remove_issued=true.
    """
    await ctx.info(f"Removing certificate: {name}")
    if await _missing(name, ctx, device):
        return f"Certificate '{name}' not found."

    issued, problem = await _issued_by(name, ctx, device)
    if problem:
        return (f"Failed to remove certificate: could not check which certificates '{name}' issued, "
                f"so nothing was removed: {problem}")
    listed = ", ".join(f"'{n}'" for n in issued)
    if issued and not remove_issued:
        return (f"Failed to remove certificate: '{name}' issued {listed}. RouterOS deletes what a CA issued, private "
                "keys included, together with the CA, so nothing was removed. To remove all of them, call again with "
                "remove_issued=true.")

    result = await execute_mikrotik_command(f"{_MENU} remove [find {_named(name)}]", ctx, device=device)
    if refused(result):
        return f"Failed to remove certificate: {result.strip()}"
    if not await _missing(name, ctx, device):
        return f"Failed to remove certificate: '{name}' is still on the router."

    gone = [f"'{n}'" for n in issued if await _missing(n, ctx, device)]
    also = f" RouterOS also removed what it had issued: {', '.join(gone)}." if gone else ""
    return f"Certificate '{name}' removed successfully.{also}"


@mcp.tool(name="request_acme_certificate", annotations=annotate(WRITE, "Request ACME Certificate"))
async def mikrotik_request_acme_certificate(
    ctx: Context,
    domain_names: List[str],
    name: Optional[str] = None,
    directory_url: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Requests a certificate from Let's Encrypt (or `directory_url`) for names that point at this router.

    Notes:
        The router must be reachable from the internet on port 80. It accepts the ACME server's terms of service,
        and the names become public in certificate transparency logs.
    """
    if not domain_names:
        return "No domain names given."
    for domain in domain_names:
        if not _DOMAIN_RE.match(domain):
            return f"Invalid domain name: '{domain}'"
    if directory_url and not directory_url.startswith(("https://", "http://")):
        return f"Invalid directory_url: '{directory_url}'"

    name = name or f"acme_cert_{domain_names[0]}"  # the name RouterOS itself would pick
    await ctx.info(f"Requesting ACME certificate: {name}")
    cmd = f'{_MENU} add-acme domain-names="{",".join(domain_names)}" {_named(name)}'
    if directory_url:
        cmd += f' directory-url="{ros_quoted(directory_url)}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device)
    if refused(result):
        return f"Failed to request ACME certificate: {result.strip()}"

    # the request runs in the background on the router, so follow its status
    prop = f"[{_MENU} get $c "
    state_cmd = (
        f":local c [{_MENU} find {_named(name)}]; "
        f':put ({prop}expired] . "|" . {prop}fingerprint] . "|" . {prop}invalid-after] . "|" . {prop}acme-status])'
    )
    status = ""
    for _ in range(_ACME_POLLS):
        await asyncio.sleep(_ACME_POLL_SECONDS)
        state = (await execute_mikrotik_command(state_cmd, ctx, device=device)).strip()
        parts = state.split("|", 3)
        if len(parts) != 4:
            return f"Failed to read the ACME request '{name}': {state}"
        is_expired, fingerprint, until, status = parts
        if _FINGERPRINT_RE.match(fingerprint) and is_expired != "true":
            return f"ACME certificate '{name}' issued successfully, valid until {until}."
        if "fail" in status or "error" in status:
            return (
                f"ACME request failed: {status}. The entry '{name}' is still on the router; "
                "remove it before trying again."
            )
    return (
        f"ACME request '{name}' is still in progress (status: {status or 'unknown'}). "
        "Check it with get_certificate."
    )


@mcp.tool(name="import_certificate", annotations=annotate(DANGEROUS, "Import Certificate"))
async def mikrotik_import_certificate(
    ctx: Context,
    file_name: str,
    passphrase: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Imports a certificate or private key from a file on the router.

    Notes:
        Imported certificates are trusted, and RouterOS deletes the file once it has taken it in.
    """
    await ctx.info(f"Importing certificate from file: {file_name}")
    cmd = f'{_MENU} import file-name="{ros_quoted(file_name)}" passphrase="{ros_quoted(passphrase or "")}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device, redact=_secrets(passphrase))

    # the answer is a set of counters; a wrong passphrase or a file that holds nothing new only shows zeros
    counts = {key: int(value) for key, value in _IMPORT_COUNT_RE.findall(result)}
    if "certificates-imported" not in counts:
        return f"Failed to import '{file_name}': {result.strip() or 'no answer from the router'}"
    certificates, keys = counts["certificates-imported"], counts.get("private-keys-imported", 0)
    if certificates or keys:
        return f"Imported successfully from '{file_name}': {certificates} certificate(s), {keys} private key(s)."
    if counts.get("decryption-failures"):
        return f"Failed to import '{file_name}': wrong passphrase."
    return (
        f"Failed to import '{file_name}': RouterOS took in nothing (already on the router, a wrong or missing "
        "passphrase, or not a certificate or key file)."
    )


@mcp.tool(name="export_certificate", annotations=annotate(WRITE_IDEMPOTENT, "Export Certificate"))
async def mikrotik_export_certificate(
    ctx: Context,
    name: str,
    file_name: str,
    export_passphrase: Optional[str] = None,
    type: Literal["pem", "pkcs12"] = "pem",
    device: Optional[str] = None,
) -> str:
    """Exports a certificate to files on the router.

    Notes:
        The private key is included only with export_passphrase (at least 8 characters).
        Existing files of the same name are overwritten.
    """
    await ctx.info(f"Exporting certificate '{name}' to '{file_name}'")
    # exporting a certificate that does not exist is silent
    if await _missing(name, ctx, device):
        return f"Certificate '{name}' not found."
    has_key = await _get(name, "private-key", ctx, device) == "true"

    cmd = f'{_MENU} export-certificate [find {_named(name)}] file-name="{ros_quoted(file_name)}" type={type}'
    if export_passphrase:
        cmd += f' export-passphrase="{ros_quoted(export_passphrase)}"'
    result = await execute_mikrotik_command(cmd, ctx, device=device, redact=_secrets(export_passphrase))
    if refused(result):
        return f"Failed to export certificate: {result.strip()}"

    with_key = bool(export_passphrase) and has_key
    if type == "pkcs12":
        files = [f"{file_name}.p12"]
    else:
        files = [f"{file_name}.crt"] + ([f"{file_name}.key"] if with_key else [])
    for written in files:
        quoted = ros_quoted(written)
        count = await execute_mikrotik_command(
            f':put [:len [/file find where name="{quoted}" or name="flash/{quoted}"]]', ctx, device=device
        )
        if not count.strip().isdigit() or int(count) == 0:
            return f"Failed to export certificate: RouterOS wrote no file '{written}'."

    if with_key:
        key = "with its private key"
    elif export_passphrase:
        key = "without a private key (the router has none for this certificate)"
    else:
        key = "without the private key (give export_passphrase to include it)"
    return f"Certificate '{name}' exported successfully to {', '.join(files)}, {key}."


@mcp.tool(name="list_crl", annotations=annotate(READ, "List CRL Entries"))
async def mikrotik_list_crl(ctx: Context, device: Optional[str] = None) -> str:
    """Lists certificate revocation lists and when they were last updated."""
    await ctx.info("Listing CRL entries")
    result = await execute_mikrotik_command(f"{_MENU} crl print detail", ctx, device=device)
    return _rows_or_nothing(result, "CERTIFICATE REVOCATION LISTS", "No CRL entries found.")


@mcp.tool(name="get_certificate_settings", annotations=annotate(READ, "Get Certificate Settings"))
async def mikrotik_get_certificate_settings(ctx: Context, device: Optional[str] = None) -> str:
    """Shows the global certificate settings: CRL use and the built-in trust store."""
    await ctx.info("Getting certificate settings")
    result = await execute_mikrotik_command(f"{_MENU} settings print", ctx, device=device)
    if "crl-use" not in result:
        return f"Failed to read certificate settings: {result.strip()}"
    return f"CERTIFICATE SETTINGS:\n\n{result.strip()}"


@mcp.tool(name="update_certificate_settings", annotations=annotate(WRITE_IDEMPOTENT, "Update Certificate Settings"))
async def mikrotik_update_certificate_settings(
    ctx: Context,
    crl_download: Optional[bool] = None,
    crl_use: Optional[bool] = None,
    crl_store: Optional[Literal["ram", "system"]] = None,
    builtin_trust_store: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Changes how revocation lists are used and which services trust the built-in certificate authorities.

    Notes:
        builtin_trust_store is "default", "all" or a comma-separated list of services such as "fetch,dns".
    """
    if builtin_trust_store is not None and not _WORDS_RE.match(builtin_trust_store):
        return f"Invalid builtin_trust_store: '{builtin_trust_store}'. Use \"default\", \"all\" or \"fetch,dns\"."

    updates, wanted = [], {}  # wanted: the value each property must read back as
    for prop, value in (("crl-download", crl_download), ("crl-use", crl_use)):
        if value is not None:
            updates.append(f"{prop}={'yes' if value else 'no'}")
            wanted[prop] = "true" if value else "false"
    for prop, value in (("crl-store", crl_store), ("builtin-trust-store", builtin_trust_store)):
        if value is not None:
            updates.append(f"{prop}={value}")
            wanted[prop] = value
    if not updates:
        return "No updates specified."

    await ctx.info("Updating certificate settings")
    result = await execute_mikrotik_command(f"{_MENU} settings set " + " ".join(updates), ctx, device=device)
    if refused(result):
        return f"Failed to update certificate settings: {result.strip()}"

    read = ' . "|" . '.join(f"[:tostr [{_MENU} settings get {prop}]]" for prop in wanted)
    values = (await execute_mikrotik_command(f":put ({read})", ctx, device=device)).strip().split("|")
    if len(values) != len(wanted) or any(
        set(re.split(r"[,;]", now)) != set(value.split(",")) for now, value in zip(values, wanted.values())
    ):
        return f"Failed to update certificate settings: they did not change (read back {'|'.join(values)!r})."
    return "Certificate settings updated successfully."
