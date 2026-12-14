"""Read and manage RouterOS containers by their configured names."""

import re
from ipaddress import IPv4Address, IPv4Network, ip_address, ip_network
from typing import Annotated, Dict, List, Literal, Optional

from mcp.server.mcpserver import Context
from pydantic import Field

from ...app import DANGEROUS, DESTRUCTIVE, READ, WRITE, WRITE_IDEMPOTENT, annotate, mcp
from ...connector import execute_mikrotik_command
from .._shared.quoting import ros_quoted
from .._shared.results import is_missing, refused
from .._shared.selectors import has_item_rows
from ._common import valid_list
from ...sensitive import redact_sensitive_text

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
_INTERFACE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,62}$")
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,254}$")
_PATH_RE = re.compile(r"^[A-Za-z0-9_./-]{1,255}$")
_HOST_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_DURATION_RE = re.compile(r"^[0-9]+(?:ms|s|m|h|d)$")
_CLOCK_DURATION_RE = re.compile(r"^\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?$")
_TMPFS_RE = re.compile(r"^[1-9][0-9]*(?:K|M|G)@/[A-Za-z0-9_./-]+$")
_CONTAINER_USER_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_SIGNAL = Literal[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31]
_MENU = "/container"
_MAX_CONTAINER_COMMAND_OUTPUT = 32_768
# Never dump `env-current` or `config-json`: both can contain image secrets.
_SAFE_PROPLIST = (
    "name,tag,os,arch,interface,root-dir,logging,start-on-boot,comment,hostname,domain-name,workdir,"
    "check-certificate,ignore-remote-image-change,"
    "layer-dir,dns,envlists,mountlists,user,cpu-list,memory-high,memory-max,swap-max,restart-policy,restart-interval,"
    "restart-max-count,stop-on-unhealthy,default-dns,shm-size,stop-signal,stop-time,"
    "memory-current,swap-current,cpu-usage,container-size,data-size,restart-count,image-id,devices"
)


def _valid_name(name: str) -> bool:
    return bool(_NAME_RE.fullmatch(name))


def _where(name: str) -> str:
    return f'name="{ros_quoted(name)}"'


def _valid_path(path: str) -> bool:
    return bool(_PATH_RE.fullmatch(path)) and ".." not in path.split("/")


def _environment_property(values: Optional[Dict[str, str]]) -> tuple[Optional[str], list[str], Optional[str]]:
    if values is None:
        return None, [], None
    if not values or len(values) > 64:
        return None, [], "Error: environment must contain between one and 64 entries."
    pairs = []
    redactions = []
    total_length = 0
    for key, value in values.items():
        if not _ENV_KEY_RE.fullmatch(key) or len(value) > 4096:
            return None, [], "Error: environment keys must be valid names and values cannot exceed 4096 characters."
        escaped = ros_quoted(value)
        pairs.append(f'{key}="{escaped}"')
        if value:
            redactions.extend((value, escaped))
            total_length += len(escaped)
    if total_length > 16384:
        return None, [], "Error: combined environment values cannot exceed 16384 escaped characters."
    return f"env={','.join(pairs)}", redactions, None


def _direct_mount_property(value: Optional[Dict[str, str]]) -> tuple[Optional[str], Optional[str]]:
    if value is None:
        return None, None
    if set(value) - {"src", "dst", "mode"} or not value.get("src") or not value.get("dst"):
        return None, "Error: mount_entry must include src and dst, with optional mode."
    src = value["src"]
    dst = value["dst"]
    mode = value.get("mode", "rw")
    if not _valid_path(src) or not _valid_path(dst) or not dst.startswith("/"):
        return None, "Error: mount source must be a valid RouterOS path and destination an absolute container path."
    if mode not in {"rw", "ro", "rw,noexec", "ro,noexec"}:
        return None, "Error: mount mode must be rw, ro, rw,noexec or ro,noexec."
    return f"mount=src={src},dst={dst},mode={mode}", None


def _count_result(result: str) -> Optional[int]:
    value = result.strip()
    return int(value) if value.isdigit() else None


@mcp.tool(name="plan_container_networking", annotations=annotate(READ, "Plan Container Networking"))
async def mikrotik_plan_container_networking(
    ctx: Context,
    veth_name: str,
    bridge_name: str,
    container_address: str,
    router_address: str,
    masquerade: bool = True,
    device: Optional[str] = None,
) -> str:
    """Builds a RouterOS bridge and optional IPv4 NAT configuration preview without applying it."""
    if not _INTERFACE_RE.fullmatch(veth_name) or not _INTERFACE_RE.fullmatch(bridge_name):
        return "Error: veth_name and bridge_name must be valid RouterOS interface names."
    if "/" not in container_address or "/" not in router_address:
        return "Error: container_address and router_address must include an IPv4 CIDR prefix."
    try:
        container_interface = IPv4Address(container_address.split("/", 1)[0])
        router_interface = IPv4Address(router_address.split("/", 1)[0])
        container_network = IPv4Network(container_address, strict=False)
        router_network = IPv4Network(router_address, strict=False)
    except ValueError:
        return "Error: container_address and router_address must be IPv4 addresses with a CIDR prefix."
    if container_network != router_network:
        return "Error: container_address and router_address must belong to the same IPv4 subnet."
    if container_interface == router_interface:
        return "Error: container_address and router_address must be different IP addresses."
    if container_interface not in container_network.hosts() or router_interface not in router_network.hosts():
        return "Error: both addresses must be usable host addresses, not the network or broadcast address."
    if container_network.prefixlen == 32:
        return "Error: a /32 subnet cannot provide a separate bridge gateway and container address."

    await ctx.info("Preparing a read-only RouterOS container network preview")
    lines = [
        f"/interface/veth/add name={veth_name} address={container_interface}/{container_network.prefixlen} gateway={router_interface}",
        f"/interface/bridge/add name={bridge_name}",
        f"/ip/address/add address={router_interface}/{router_network.prefixlen} interface={bridge_name}",
        f"/interface/bridge/port/add bridge={bridge_name} interface={veth_name}",
    ]
    if masquerade:
        lines.append(
            f"/ip/firewall/nat/add chain=srcnat action=masquerade src-address={container_network}"
        )
    return (
        "CONTAINER NETWORK PREVIEW (not applied):\n"
        + "\n".join(lines)
        + "\n\nReview existing interface names, address/route overlap, bridge membership, firewall policy, and rule order before applying. "
        + "This preview does not configure inbound port forwarding or prove reachability."
    )


def _cli_error(result: str) -> bool:
    return bool(re.search(
        r"(?i)(not enough permissions|failure:|error:|expected end of command|bad command name|"
        r"bad parameter|input does not match any value|no such item)",
        result,
    ))


def _runtime_properties(
    *,
    hostname: Optional[str],
    domain_name: Optional[str],
    workdir: Optional[str],
    dns_servers: Optional[List[str]],
    default_dns_servers: Optional[List[str]],
    env_lists: Optional[List[str]],
    mount_lists: Optional[List[str]],
    user: Optional[str],
    cpu_list: Optional[List[int]],
    memory_high: Optional[Annotated[int, Field(ge=1)]],
    memory_max: Optional[Annotated[int, Field(ge=1_000_000)]],
    swap_max: Optional[Annotated[int, Field(ge=1)]],
    shm_size: Optional[Annotated[int, Field(ge=1)]],
    layer_dir: Optional[str],
    restart_policy: Optional[Literal["no", "on-failure", "always"]],
    restart_interval: Optional[str],
    restart_max_count: Optional[Annotated[int, Field(ge=0, le=1000)]],
    stop_on_unhealthy: Optional[bool],
    stop_signal: Optional[_SIGNAL],
    stop_time: Optional[str],
    entrypoint: Optional[str],
    cmd: Optional[str],
    healthcheck_cmd: Optional[str],
    healthcheck_interval: Optional[str],
    healthcheck_timeout: Optional[str],
    healthcheck_start_period: Optional[str],
    healthcheck_start_interval: Optional[str],
    healthcheck_retries: Optional[Annotated[int, Field(ge=1, le=1000)]],
    hosts: Optional[List[str]],
    tmpfs: Optional[List[str]],
) -> tuple[list[str], Optional[str]]:
    properties = []
    for field, value in (("hostname", hostname), ("domain-name", domain_name)):
        if value is not None:
            if not _HOST_RE.fullmatch(value):
                return [], f"Error: invalid {field} value."
            properties.append(f'{field}="{ros_quoted(value)}"')
    if workdir is not None:
        if not workdir.startswith("/") or any(ord(ch) < 32 for ch in workdir):
            return [], "Error: workdir must be an absolute container path without control characters."
        properties.append(f'workdir="{ros_quoted(workdir)}"')
    if dns_servers is not None:
        try:
            parsed_dns = [str(ip_address(item)) for item in dns_servers]
        except ValueError:
            return [], "Error: dns_servers must contain valid IPv4 or IPv6 addresses."
        if not parsed_dns:
            return [], "Error: dns_servers cannot be empty; omit it to use router DNS."
        properties.append(f"dns={','.join(parsed_dns)}")
    if default_dns_servers is not None:
        try:
            parsed_default_dns = [str(ip_address(item)) for item in default_dns_servers]
        except ValueError:
            return [], "Error: default_dns_servers must contain valid IPv4 or IPv6 addresses."
        if not parsed_default_dns:
            return [], "Error: default_dns_servers cannot be empty; omit it to inherit system DNS."
        properties.append(f"default-dns={','.join(parsed_default_dns)}")
    for field, values in (("envlists", env_lists), ("mountlists", mount_lists)):
        if values is not None:
            if not values or any(not valid_list(item) for item in values) or len(set(values)) != len(values):
                return [], f"Error: {field} must contain unique valid list names."
            properties.append(f"{field}={','.join(values)}")
    if user is not None:
        if not user or len(user) > 128 or any(ord(ch) < 32 for ch in user):
            return [], "Error: user must be 1 to 128 printable characters."
        properties.append(f'user="{ros_quoted(user)}"')
    if cpu_list is not None:
        if not cpu_list or any(core < 0 for core in cpu_list) or len(set(cpu_list)) != len(cpu_list):
            return [], "Error: cpu_list must contain unique non-negative core numbers."
        properties.append(f"cpu-list={','.join(str(core) for core in cpu_list)}")
    if memory_high is not None:
        properties.append(f"memory-high={memory_high}")
    if memory_max is not None:
        properties.append(f"memory-max={memory_max}")
    if swap_max is not None:
        properties.append(f"swap-max={swap_max}")
    if shm_size is not None:
        properties.append(f"shm-size={shm_size}")
    if layer_dir is not None:
        if not _valid_path(layer_dir):
            return [], "Error: invalid shared image layer directory path."
        properties.append(f"layer-dir={layer_dir}")
    if restart_policy is not None:
        properties.append(f"restart-policy={restart_policy}")
    if restart_interval is not None:
        if not (_DURATION_RE.fullmatch(restart_interval) or _CLOCK_DURATION_RE.fullmatch(restart_interval)):
            return [], "Error: invalid restart-interval; use a duration such as 10s or 2m."
        properties.append(f"restart-interval={restart_interval}")
    if restart_max_count is not None:
        properties.append(f"restart-max-count={restart_max_count}")
    if stop_on_unhealthy is not None:
        properties.append(f"stop-on-unhealthy={'yes' if stop_on_unhealthy else 'no'}")
    if stop_signal is not None:
        properties.append(f"stop-signal={stop_signal}")
    if stop_time is not None:
        if not _CLOCK_DURATION_RE.fullmatch(stop_time):
            return [], "Error: stop_time must use HH:MM:SS format."
        properties.append(f'stop-time="{stop_time}"')
    for field, value in (("entrypoint", entrypoint), ("cmd", cmd)):
        if value is not None:
            if any(ord(ch) < 32 for ch in value):
                return [], f"Error: {field} cannot contain control characters."
            properties.append(f'{field}="{ros_quoted(value)}"')
    for field, value in (
        ("healthcheck-interval", healthcheck_interval),
        ("healthcheck-timeout", healthcheck_timeout),
        ("healthcheck-start-period", healthcheck_start_period),
        ("healthcheck-start-interval", healthcheck_start_interval),
    ):
        if value is not None:
            if not _CLOCK_DURATION_RE.fullmatch(value):
                return [], f"Error: {field} must use HH:MM:SS format."
            properties.append(f'{field}="{value}"')
    if healthcheck_cmd is not None:
        if not healthcheck_cmd or any(ord(ch) < 32 for ch in healthcheck_cmd):
            return [], "Error: healthcheck_cmd must be non-empty and cannot contain control characters."
        properties.append(f'healthcheck-cmd="{ros_quoted(healthcheck_cmd)}"')
    if healthcheck_retries is not None:
        properties.append(f"healthcheck-retries={healthcheck_retries}")
    if hosts is not None:
        entries = []
        for item in hosts:
            if "=" not in item:
                return [], "Error: hosts entries must use hostname=IP format."
            host, address = item.split("=", 1)
            try:
                parsed = str(ip_address(address))
            except ValueError:
                return [], "Error: hosts entries must use hostname=valid IP format."
            if not _HOST_RE.fullmatch(host):
                return [], "Error: hosts entries contain an invalid hostname."
            entries.append(f"{host}={parsed}")
        if not entries or len(set(entries)) != len(entries):
            return [], "Error: hosts must contain unique hostname=IP entries."
        properties.append(f"hosts={','.join(entries)}")
    if tmpfs is not None:
        if not tmpfs or any(not _TMPFS_RE.fullmatch(item) or ".." in item.split("@", 1)[1].split("/") for item in tmpfs):
            return [], "Error: tmpfs entries must use SIZE@/absolute/path format (for example 64M@/tmp)."
        if len(set(tmpfs)) != len(tmpfs):
            return [], "Error: tmpfs entries must be unique."
        properties.append(f"tmpfs={','.join(tmpfs)}")
    return properties, None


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


@mcp.tool(name="check_container_prerequisites", annotations=annotate(READ, "Check Container Prerequisites"))
async def mikrotik_check_container_prerequisites(
    ctx: Context,
    interfaces: List[str],
    env_lists: Optional[List[str]] = None,
    mount_lists: Optional[List[str]] = None,
    image_file: Optional[str] = None,
    device: Optional[str] = None,
) -> str:
    """Checks RouterOS container prerequisites without changing device configuration."""
    if not interfaces or any(not _INTERFACE_RE.fullmatch(value) for value in interfaces):
        return "Error: provide one or more valid veth interface names."
    if len(set(interfaces)) != len(interfaces):
        return "Error: veth interface names must be unique."
    for field, values in (("env_lists", env_lists), ("mount_lists", mount_lists)):
        if values is not None and (not values or any(not valid_list(value) for value in values) or len(set(values)) != len(values)):
            return f"Error: {field} must contain unique valid list names."
    if image_file is not None and not _valid_path(image_file):
        return "Error: invalid RouterOS image archive path."

    await ctx.info("Checking RouterOS container prerequisites")
    results = []

    package = await execute_mikrotik_command(
        '/system/package print detail proplist=name,version where name="container"', ctx, device=device
    )
    if _cli_error(package):
        results.append("container package: unable to read status")
    elif not re.search(r'\bname="?container"?', package):
        results.append("container package: not installed")
    else:
        package_row = next((line for line in package.splitlines() if re.search(r'\bname="?container"?', line)), "")
        if re.search(r"^\s*\d+\s+X(?:\s|$)", package_row):
            results.append("container package: installed but disabled")
        elif re.search(r"^\s*\d+\s+A(?:\s|$)", package_row):
            results.append("container package: available but not installed")
        else:
            results.append("container package: installed")

    mode = await execute_mikrotik_command("/system/device-mode print", ctx, device=device)
    mode_match = re.search(r"(?i)\bcontainer\s*[:=]\s*(yes|no)\b", mode)
    if mode_match:
        results.append(f"device-mode container: {'enabled' if mode_match.group(1).lower() == 'yes' else 'disabled'}")
    else:
        results.append("device-mode container: unable to determine")

    for interface in interfaces:
        count_result = await execute_mikrotik_command(
            f'/interface/veth print count-only where name="{ros_quoted(interface)}"', ctx, device=device
        )
        count = _count_result(count_result)
        if count is None:
            results.append(f"veth {interface}: unable to determine")
        elif count == 0:
            results.append(f"veth {interface}: not found")
        else:
            results.append(f"veth {interface}: present")

    if image_file is not None:
        archive_result = await execute_mikrotik_command(
            f'/file print count-only where name="{ros_quoted(image_file)}"', ctx, device=device
        )
        archive_count = _count_result(archive_result)
        if archive_count is None:
            results.append(f"image archive {image_file}: unable to determine")
        elif archive_count == 0:
            results.append(f"image archive {image_file}: not found; upload it before container creation")
        else:
            results.append(f"image archive {image_file}: present")
        resource = await execute_mikrotik_command(
            "/system resource print proplist=architecture-name", ctx, device=device
        )
        architecture = re.search(r"(?i)architecture-name=([^\s]+)", resource)
        results.append(
            f"device architecture: {architecture.group(1) if architecture else 'unable to determine'}; "
            "ensure the uploaded image archive was built for this architecture"
        )

    for menu, values in (("/container/envs", env_lists), ("/container/mounts", mount_lists)):
        if values is None:
            continue
        selector = "list"
        for value in values:
            count_result = await execute_mikrotik_command(
                f'{menu} print count-only where {selector}="{ros_quoted(value)}"', ctx, device=device
            )
            count = _count_result(count_result)
            label = "env list" if menu.endswith("envs") else "mount list"
            if count is None:
                results.append(f"{label} {value}: unable to determine")
            elif count == 0:
                results.append(f"{label} {value}: not found")
            else:
                results.append(f"{label} {value}: present")

    return "CONTAINER PREREQUISITES:\n- " + "\n- ".join(results) + (
        "\n\nThis check is read-only. Container mode may require physical confirmation; enable it manually on the device."
    )


@mcp.tool(name="check_container_networking", annotations=annotate(READ, "Check Container Networking"))
async def mikrotik_check_container_networking(
    ctx: Context,
    interfaces: List[str],
    device: Optional[str] = None,
) -> str:
    """Inspects veth, bridge-port, IPv4 and IPv6 configuration for container interfaces."""
    if not interfaces or any(not _INTERFACE_RE.fullmatch(value) for value in interfaces):
        return "Error: provide one or more valid veth interface names."
    if len(set(interfaces)) != len(interfaces):
        return "Error: veth interface names must be unique."
    await ctx.info("Checking container network configuration")
    sections = []
    for interface in interfaces:
        sections.append(f"INTERFACE {interface}")
        queries = (
            ("veth", f'/interface/veth print detail proplist=name,address,gateway,gateway6,dhcp,dhcp-address where name="{ros_quoted(interface)}"'),
            ("bridge ports", f'/interface/bridge/port print detail proplist=bridge,interface where interface="{ros_quoted(interface)}"'),
            ("IPv4 addresses", f'/ip/address print detail proplist=address,interface where interface="{ros_quoted(interface)}"'),
            ("IPv6 addresses", f'/ipv6/address print detail proplist=address,interface where interface="{ros_quoted(interface)}"'),
        )
        for title, command in queries:
            result = await execute_mikrotik_command(command, ctx, device=device)
            if _cli_error(result):
                detail = result.strip()
                sections.append(f"{title}: unable to read ({detail})")
            elif has_item_rows(result):
                sections.append(f"{title}:\n{result.strip()}")
            else:
                sections.append(f"{title}: no matching entries")
    return "CONTAINER NETWORK CHECK (read-only):\n\n" + "\n\n".join(sections) + (
        "\n\nThis check does not validate NAT/firewall policy and does not change network configuration."
    )


@mcp.tool(name="inspect_container_firewall", annotations=annotate(READ, "Inspect Container Firewall Rules"))
async def mikrotik_inspect_container_firewall(
    ctx: Context,
    interfaces: Optional[List[str]] = None,
    addresses: Optional[List[str]] = None,
    device: Optional[str] = None,
) -> str:
    """Lists IPv4 and IPv6 firewall rules matching the supplied container interfaces or addresses."""
    interfaces = interfaces or []
    addresses = addresses or []
    if not interfaces and not addresses:
        return "Error: provide at least one interface or IP address/network."
    if len(interfaces) > 8 or any(not _INTERFACE_RE.fullmatch(value) for value in interfaces):
        return "Error: interfaces must contain at most eight valid interface names."
    if len(set(interfaces)) != len(interfaces):
        return "Error: interface names must be unique."
    if len(addresses) > 8:
        return "Error: provide at most eight IP addresses or networks."
    try:
        normalized_addresses = list(dict.fromkeys(str(ip_network(value, strict=False)) for value in addresses))
    except ValueError:
        return "Error: addresses must be valid IPv4/IPv6 addresses or CIDR networks."
    await ctx.info("Inspecting firewall rules for container networking")

    menus = (
        ("IPv4 NAT", "/ip/firewall/nat", "chain,action,protocol,src-address,dst-address,in-interface,out-interface,dst-port,to-addresses,to-ports,disabled,comment", ("src-address", "dst-address", "to-addresses")),
        ("IPv4 filter", "/ip/firewall/filter", "chain,action,protocol,src-address,dst-address,in-interface,out-interface,dst-port,connection-state,disabled,comment", ("src-address", "dst-address")),
        ("IPv6 NAT", "/ipv6/firewall/nat", "chain,action,protocol,src-address,dst-address,in-interface,out-interface,dst-port,to-address,to-ports,disabled,comment", ("src-address", "dst-address", "to-address")),
        ("IPv6 filter", "/ipv6/firewall/filter", "chain,action,protocol,src-address,dst-address,in-interface,out-interface,dst-port,connection-state,disabled,comment", ("src-address", "dst-address")),
    )
    sections = []
    for title, menu, proplist, address_properties in menus:
        selectors = []
        for interface in interfaces:
            for property_name in ("in-interface", "out-interface"):
                selectors.append((f'{property_name}="{ros_quoted(interface)}"', f"{property_name} {interface}"))
        for address in normalized_addresses:
            for property_name in address_properties:
                selectors.append((f'{property_name}="{address}"', f"{property_name} {address}"))
        where = " or ".join(selector for selector, _ in selectors)
        labels = ", ".join(label for _, label in selectors)
        command = f"{menu} print detail proplist={proplist} where ({where})"
        result = await execute_mikrotik_command(command, ctx, device=device)
        if _cli_error(result):
            sections.append(f"{title} ({labels}): unable to read ({result.strip()})")
        elif has_item_rows(result):
            sections.append(f"{title} ({labels}):\n{result.strip()}")
        else:
            sections.append(f"{title} ({labels}): no matching rules")
    return "CONTAINER FIREWALL RULE INSPECTION (read-only):\n\n" + "\n\n".join(sections) + (
        "\n\nThese are exact configured-address and interface matches only. This does not evaluate rule order, "
        "address-lists, jumps, negated matchers, bridge firewall settings, or end-to-end reachability; it makes no changes."
    )


@mcp.tool(name="create_container", annotations=annotate(WRITE, "Create Container"))
async def mikrotik_create_container(
    ctx: Context,
    name: str,
    interfaces: List[str],
    remote_image: Optional[str] = None,
    image_file: Optional[str] = None,
    root_dir: Optional[str] = None,
    start_on_boot: bool = False,
    logging: bool = False,
    comment: Optional[str] = None,
    check_certificate: Optional[bool] = None,
    ignore_remote_image_change: Optional[bool] = None,
    environment: Optional[Dict[str, str]] = None,
    mount_entry: Optional[Dict[str, str]] = None,
    hostname: Optional[str] = None,
    domain_name: Optional[str] = None,
    workdir: Optional[str] = None,
    dns_servers: Optional[List[str]] = None,
    default_dns_servers: Optional[List[str]] = None,
    env_lists: Optional[List[str]] = None,
    mount_lists: Optional[List[str]] = None,
    user: Optional[str] = None,
    cpu_list: Optional[List[int]] = None,
    memory_high: Optional[Annotated[int, Field(ge=1)]] = None,
    memory_max: Optional[Annotated[int, Field(ge=1_000_000)]] = None,
    swap_max: Optional[Annotated[int, Field(ge=1)]] = None,
    shm_size: Optional[Annotated[int, Field(ge=1)]] = None,
    layer_dir: Optional[str] = None,
    restart_policy: Optional[Literal["no", "on-failure", "always"]] = None,
    restart_interval: Optional[str] = None,
    restart_max_count: Optional[Annotated[int, Field(ge=0, le=1000)]] = None,
    stop_on_unhealthy: Optional[bool] = None,
    stop_signal: Optional[_SIGNAL] = None,
    stop_time: Optional[str] = None,
    entrypoint: Optional[str] = None,
    cmd: Optional[str] = None,
    healthcheck_cmd: Optional[str] = None,
    healthcheck_interval: Optional[str] = None,
    healthcheck_timeout: Optional[str] = None,
    healthcheck_start_period: Optional[str] = None,
    healthcheck_start_interval: Optional[str] = None,
    healthcheck_retries: Optional[Annotated[int, Field(ge=1, le=1000)]] = None,
    hosts: Optional[List[str]] = None,
    tmpfs: Optional[List[str]] = None,
    device: Optional[str] = None,
) -> str:
    """Creates a container from a registry image or a RouterOS image archive."""
    if not _valid_name(name):
        return "Error: invalid container name. Use letters, numbers, dot, underscore, or hyphen."
    if not interfaces or any(not _INTERFACE_RE.fullmatch(value) for value in interfaces):
        return "Error: provide one or more valid veth interface names."
    if len(set(interfaces)) != len(interfaces):
        return "Error: veth interface names must be unique."
    if bool(remote_image) == bool(image_file):
        return "Error: provide exactly one of remote_image or image_file."
    if remote_image and not _IMAGE_RE.fullmatch(remote_image):
        return "Error: invalid registry image reference."
    if image_file and not _valid_path(image_file):
        return "Error: invalid RouterOS image archive path."
    if root_dir and not _valid_path(root_dir):
        return "Error: invalid container root directory path."
    runtime, error = _runtime_properties(
        hostname=hostname, domain_name=domain_name, workdir=workdir, dns_servers=dns_servers,
        default_dns_servers=default_dns_servers,
        env_lists=env_lists, mount_lists=mount_lists, user=user, cpu_list=cpu_list,
        memory_high=memory_high, memory_max=memory_max, swap_max=swap_max, shm_size=shm_size,
        layer_dir=layer_dir,
        restart_policy=restart_policy,
        restart_interval=restart_interval, restart_max_count=restart_max_count,
        stop_on_unhealthy=stop_on_unhealthy,
        stop_signal=stop_signal, stop_time=stop_time,
        entrypoint=entrypoint, cmd=cmd,
        healthcheck_cmd=healthcheck_cmd, healthcheck_interval=healthcheck_interval,
        healthcheck_timeout=healthcheck_timeout, healthcheck_start_period=healthcheck_start_period,
        healthcheck_start_interval=healthcheck_start_interval, healthcheck_retries=healthcheck_retries,
        hosts=hosts, tmpfs=tmpfs,
    )
    if error:
        return error
    environment_property, environment_redactions, environment_error = _environment_property(environment)
    if environment_error:
        return environment_error
    direct_mount_property, mount_error = _direct_mount_property(mount_entry)
    if mount_error:
        return mount_error

    await ctx.info(f"Creating container: name={name}, interfaces={','.join(interfaces)}")
    where = _where(name)
    if not await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' already exists."

    if image_file:
        archive_count = await execute_mikrotik_command(
            f'/file print count-only where name="{ros_quoted(image_file)}"', ctx, device=device
        )
        count = _count_result(archive_count)
        if count is None:
            return f"Could not confirm that image archive '{image_file}' exists on the RouterOS device."
        if count == 0:
            return f"Image archive '{image_file}' not found on the RouterOS device; upload it before creating the container."

    image_property = f"remote-image={remote_image}" if remote_image else f"file={image_file}"
    command = f"{_MENU} add name={name} interface={','.join(interfaces)} {image_property}"
    if root_dir:
        command += f" root-dir={root_dir}"
    command += f" start-on-boot={'yes' if start_on_boot else 'no'}"
    command += f" logging={'yes' if logging else 'no'}"
    if comment is not None:
        command += f' comment="{ros_quoted(comment)}"'
    if check_certificate is not None:
        command += f" check-certificate={'yes' if check_certificate else 'no'}"
    if ignore_remote_image_change is not None:
        command += f" ignore-remote-image-change={'yes' if ignore_remote_image_change else 'no'}"
    if environment_property:
        command += f" {environment_property}"
    if direct_mount_property:
        command += f" {direct_mount_property}"
    if runtime:
        command += " " + " ".join(runtime)
    redact = [value for value in (entrypoint, cmd, healthcheck_cmd) if value]
    redact.extend(ros_quoted(value) for value in (entrypoint, cmd, healthcheck_cmd) if value)
    redact.extend(environment_redactions)
    result = await execute_mikrotik_command(command, ctx, device=device, redact=redact or None)
    if refused(result):
        detail = redact_sensitive_text(result.strip(), redact)
        return f"Failed to create container '{name}': {detail}"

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
    interfaces: Optional[List[str]] = None,
    check_certificate: Optional[bool] = None,
    ignore_remote_image_change: Optional[bool] = None,
    environment: Optional[Dict[str, str]] = None,
    mount_entry: Optional[Dict[str, str]] = None,
    hostname: Optional[str] = None,
    domain_name: Optional[str] = None,
    workdir: Optional[str] = None,
    dns_servers: Optional[List[str]] = None,
    default_dns_servers: Optional[List[str]] = None,
    env_lists: Optional[List[str]] = None,
    mount_lists: Optional[List[str]] = None,
    user: Optional[str] = None,
    cpu_list: Optional[List[int]] = None,
    memory_high: Optional[Annotated[int, Field(ge=1)]] = None,
    memory_max: Optional[Annotated[int, Field(ge=1_000_000)]] = None,
    swap_max: Optional[Annotated[int, Field(ge=1)]] = None,
    shm_size: Optional[Annotated[int, Field(ge=1)]] = None,
    layer_dir: Optional[str] = None,
    restart_policy: Optional[Literal["no", "on-failure", "always"]] = None,
    restart_interval: Optional[str] = None,
    restart_max_count: Optional[Annotated[int, Field(ge=0, le=1000)]] = None,
    stop_on_unhealthy: Optional[bool] = None,
    stop_signal: Optional[_SIGNAL] = None,
    stop_time: Optional[str] = None,
    entrypoint: Optional[str] = None,
    cmd: Optional[str] = None,
    healthcheck_cmd: Optional[str] = None,
    healthcheck_interval: Optional[str] = None,
    healthcheck_timeout: Optional[str] = None,
    healthcheck_start_period: Optional[str] = None,
    healthcheck_start_interval: Optional[str] = None,
    healthcheck_retries: Optional[Annotated[int, Field(ge=1, le=1000)]] = None,
    hosts: Optional[List[str]] = None,
    tmpfs: Optional[List[str]] = None,
    device: Optional[str] = None,
) -> str:
    """Updates a container's startup, runtime, network, resource, or process settings."""
    if not _valid_name(name):
        return "Error: invalid container name."
    updates = []
    if start_on_boot is not None:
        updates.append(f"start-on-boot={'yes' if start_on_boot else 'no'}")
    if logging is not None:
        updates.append(f"logging={'yes' if logging else 'no'}")
    if comment is not None:
        updates.append(f'comment="{ros_quoted(comment)}"')
    if check_certificate is not None:
        updates.append(f"check-certificate={'yes' if check_certificate else 'no'}")
    if ignore_remote_image_change is not None:
        updates.append(f"ignore-remote-image-change={'yes' if ignore_remote_image_change else 'no'}")
    environment_property, environment_redactions, environment_error = _environment_property(environment)
    if environment_error:
        return environment_error
    if environment_property:
        updates.append(environment_property)
    direct_mount_property, mount_error = _direct_mount_property(mount_entry)
    if mount_error:
        return mount_error
    if direct_mount_property:
        updates.append(direct_mount_property)
    if interfaces is not None:
        if not interfaces or any(not _INTERFACE_RE.fullmatch(value) for value in interfaces):
            return "Error: provide one or more valid veth interface names."
        if len(set(interfaces)) != len(interfaces):
            return "Error: veth interface names must be unique."
        updates.append(f"interface={','.join(interfaces)}")
    runtime, error = _runtime_properties(
        hostname=hostname, domain_name=domain_name, workdir=workdir, dns_servers=dns_servers,
        default_dns_servers=default_dns_servers,
        env_lists=env_lists, mount_lists=mount_lists, user=user, cpu_list=cpu_list,
        memory_high=memory_high, memory_max=memory_max, swap_max=swap_max, shm_size=shm_size,
        layer_dir=layer_dir,
        restart_policy=restart_policy,
        restart_interval=restart_interval, restart_max_count=restart_max_count,
        stop_on_unhealthy=stop_on_unhealthy,
        stop_signal=stop_signal, stop_time=stop_time,
        entrypoint=entrypoint, cmd=cmd,
        healthcheck_cmd=healthcheck_cmd, healthcheck_interval=healthcheck_interval,
        healthcheck_timeout=healthcheck_timeout, healthcheck_start_period=healthcheck_start_period,
        healthcheck_start_interval=healthcheck_start_interval, healthcheck_retries=healthcheck_retries,
        hosts=hosts, tmpfs=tmpfs,
    )
    if error:
        return error
    updates.extend(runtime)
    if not updates:
        return "Error: specify at least one container setting to update."

    await ctx.info(f"Updating container settings: name={name}")
    where = _where(name)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    command = f"{_MENU} set [find where {where}] {' '.join(updates)}"
    redact = [value for value in (entrypoint, cmd, healthcheck_cmd) if value]
    redact.extend(ros_quoted(value) for value in (entrypoint, cmd, healthcheck_cmd) if value)
    redact.extend(environment_redactions)
    result = await execute_mikrotik_command(command, ctx, device=device, redact=redact or None)
    if refused(result):
        detail = redact_sensitive_text(result.strip(), redact)
        return f"Failed to update container '{name}': {detail}"
    verify = await execute_mikrotik_command(
        f"{_MENU} print detail proplist={_SAFE_PROPLIST} where {where}", ctx, device=device
    )
    if not has_item_rows(verify):
        return f"Update command completed, but container '{name}' could not be verified."
    return f"Container '{name}' settings updated:\n\n{verify}"


@mcp.tool(name="set_container_serial_passthrough", annotations=annotate(DANGEROUS, "Set Container Serial Passthrough"))
async def mikrotik_set_container_serial_passthrough(
    ctx: Context,
    name: str,
    enabled: bool,
    device: Optional[str] = None,
) -> str:
    """Enables or clears RouterOS serial0 device passthrough for a named container."""
    if not _valid_name(name):
        return "Error: invalid container name."
    await ctx.info(f"Updating serial device passthrough: name={name}, enabled={enabled}")
    where = _where(name)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    current = await execute_mikrotik_command(
        f'{_MENU} print detail proplist=name,status,devices where {where}', ctx, device=device
    )
    if not has_item_rows(current):
        return f"Container '{name}' not found."
    stopped = "status=stopped" in current.lower() or bool(re.search(r"^\s*\d+\s+S(?:\s|$)", current, re.MULTILINE))
    if not stopped:
        return f"Container '{name}' is not confirmed stopped; stop it before changing serial passthrough."
    existing_devices = re.search(r'(?<!\S)devices=(?:""|serial0:""|serial0)(?:\s|$)', current)
    if "devices=" in current and not existing_devices:
        return f"Container '{name}' has an unsupported devices mapping; no changes were made."
    device_setting = 'devices=serial0:""' if enabled else 'devices=""'
    command = f"{_MENU} set [find where {where}] {device_setting}"
    result = await execute_mikrotik_command(command, ctx, device=device)
    if refused(result):
        return f"Failed to update serial passthrough for '{name}': {result.strip()}"
    verify = await execute_mikrotik_command(
        f'{_MENU} print detail proplist=name,devices where {where}', ctx, device=device
    )
    if not has_item_rows(verify):
        return f"Update command completed, but serial passthrough for '{name}' could not be verified."
    serial_device_present = 'devices=serial0:""' in verify or 'devices=serial0 ' in verify
    other_devices_present = bool(re.search(r'(?<!\S)devices=(?!"")\S+', verify)) and not serial_device_present
    if (enabled and not serial_device_present) or (not enabled and (serial_device_present or other_devices_present)):
        return f"Serial passthrough update for '{name}' could not be confirmed; observed state:\n\n{verify}"
    return f"Serial0 passthrough {'enabled' if enabled else 'cleared'} for container '{name}':\n\n{verify}"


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
    failed = "status=failed" in state.lower() or bool(re.search(r"^\s*\d+\s+F(?:\s|$)", state, re.MULTILINE))
    active = bool(re.search(r"^\s*\d+\s+[RNTCEH](?:\s|$)", state, re.MULTILINE))
    if active or not (stopped or failed):
        return f"Container '{name}' is not confirmed stopped or failed. Stop it before removing it."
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


async def _targeted_operation(
    action: str, name: str, ctx: Context, device: Optional[str], argument: Optional[str] = None
) -> str:
    if not _valid_name(name):
        return "Error: invalid container name."
    await ctx.info(f"{action.capitalize()} container: name={name}")
    where = _where(name)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    suffix = f" {argument}" if argument else ""
    result = await execute_mikrotik_command(
        f"{_MENU}/{action} [find where {where}]{suffix}", ctx, device=device
    )
    if refused(result):
        return f"Failed to {action} container '{name}': {result.strip()}"
    state = await execute_mikrotik_command(
        f"{_MENU} print detail proplist={_SAFE_PROPLIST} where {where}", ctx, device=device
    )
    if not has_item_rows(state):
        return f"{action.capitalize()} request accepted, but container '{name}' could not be verified."
    return f"{action.capitalize()} request accepted for '{name}'. Current RouterOS state:\n\n{state}"


@mcp.tool(name="restart_container", annotations=annotate(WRITE_IDEMPOTENT, "Restart Container"))
async def mikrotik_restart_container(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Restarts a running container and reports its current RouterOS state."""
    return await _targeted_operation("restart", name, ctx, device)


@mcp.tool(name="kill_container", annotations=annotate(DESTRUCTIVE, "Kill Container"))
async def mikrotik_kill_container(
    ctx: Context,
    name: str,
    signal: Literal[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31],
    device: Optional[str] = None,
) -> str:
    """Sends a selected Unix signal to the container process."""
    return await _targeted_operation("kill", name, ctx, device, f"signal={signal}")


@mcp.tool(name="repull_container", annotations=annotate(DESTRUCTIVE, "Repull Container Image"))
async def mikrotik_repull_container(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Re-pulls and extracts the configured container image."""
    return await _targeted_operation("repull", name, ctx, device)


@mcp.tool(name="update_container_image", annotations=annotate(DESTRUCTIVE, "Update Container Image"))
async def mikrotik_update_container_image(ctx: Context, name: str, device: Optional[str] = None) -> str:
    """Replaces the configured container image with the repository version."""
    return await _targeted_operation("update", name, ctx, device)


@mcp.tool(name="save_container_image", annotations=annotate(WRITE, "Save Container Image"))
async def mikrotik_save_container_image(
    ctx: Context,
    name: str,
    file: str,
    image_name: Optional[str] = None,
    commit_changes: bool = False,
    device: Optional[str] = None,
) -> str:
    """Saves a container as an OCI archive on the RouterOS device."""
    if not _valid_name(name):
        return "Error: invalid container name."
    if not _valid_path(file):
        return "Error: file must be a safe RouterOS archive path."
    if image_name is not None and not _IMAGE_RE.fullmatch(image_name):
        return "Error: invalid OCI image name."
    await ctx.info(f"Saving container image: name={name}, file={file}")
    where = _where(name)
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    existing = await execute_mikrotik_command(
        f'/file print count-only where name="{ros_quoted(file)}"', ctx, device=device
    )
    if existing.strip() != "0":
        return f"File '{file}' already exists or its absence could not be confirmed; choose a new path."
    command = f"{_MENU}/save [find where {where}] file={file}"
    if image_name is not None:
        command += f" name={image_name}"
    if commit_changes:
        command += " commit"
    result = await execute_mikrotik_command(command, ctx, device=device)
    if refused(result):
        return f"Failed to save container '{name}': {result.strip()}"
    count = await execute_mikrotik_command(
        f'/file print count-only where name="{ros_quoted(file)}"', ctx, device=device
    )
    if count.strip() == "0":
        return f"Save was not confirmed; archive '{file}' was not found."
    return (
        f"Container '{name}' was saved to '{file}'. The archive may contain environment values and container data; "
        "protect the file accordingly."
    )


@mcp.tool(name="run_container_command", annotations=annotate(DANGEROUS, "Run Container Command"))
async def mikrotik_run_container_command(
    ctx: Context,
    name: str,
    command: str,
    timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 30,
    user: Optional[str] = None,
    no_sh: bool = True,
    device: Optional[str] = None,
) -> str:
    """Runs one bounded command in a running container and caps returned output."""
    if not _valid_name(name):
        return "Error: invalid container name."
    if not command or len(command) > 1024 or any(ord(ch) < 32 for ch in command):
        return "Error: command must be 1 to 1024 characters without control characters."
    if user is not None and not _CONTAINER_USER_RE.fullmatch(user):
        return "Error: invalid container user."
    where = _where(name)
    await ctx.info(f"Running bounded command in container '{name}' (timeout={timeout_seconds}s)")
    if await is_missing(_MENU, where, ctx, device, execute_mikrotik_command):
        return f"Container '{name}' not found."
    state = await execute_mikrotik_command(
        f"{_MENU} print detail proplist={_SAFE_PROPLIST} where {where}", ctx, device=device
    )
    if not has_item_rows(state):
        return f"Container '{name}' not found."
    running = "status=running" in state.lower() or "status=healthy" in state.lower() or bool(
        re.search(r"^\s*\d+\s+[RCHU](?:\s|$)", state, re.MULTILINE)
    )
    if not running:
        return f"Container '{name}' is not confirmed running."
    command_args = [f'timeout={timeout_seconds}', f'cmd="{ros_quoted(command)}"']
    if user is not None:
        command_args.append(f'user="{ros_quoted(user)}"')
    if no_sh:
        command_args.append("no-sh")
    redact = [command, ros_quoted(command)]
    result = await execute_mikrotik_command(
        f"{_MENU}/shell [find where {where}] {' '.join(command_args)}",
        ctx,
        device=device,
        redact=redact,
        max_output_bytes=_MAX_CONTAINER_COMMAND_OUTPUT,
    )
    signal_exit = re.search(r"(?i)\bexited with signal\s+(\d+)\b", result)
    if signal_exit:
        detail = redact_sensitive_text(result.strip(), redact)
        return (
            f"Container command terminated before normal completion (signal {signal_exit.group(1)}, "
            f"timeout={timeout_seconds}s, output limit={_MAX_CONTAINER_COMMAND_OUTPUT} bytes).\n\n{detail}"
        )
    if result.startswith("Error") or _cli_error(result):
        detail = redact_sensitive_text(result.strip(), redact)
        return f"Container command failed: {detail}"
    output = redact_sensitive_text(result.strip(), redact)
    return f"Container command finished (timeout={timeout_seconds}s, output limit={_MAX_CONTAINER_COMMAND_OUTPUT} bytes).\n\n{output or '[no output]'}"
