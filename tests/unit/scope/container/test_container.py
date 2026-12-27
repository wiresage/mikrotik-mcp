import asyncio
from collections import deque

import pytest

from mcp_mikrotik.app import mcp
from mcp_mikrotik.scope.container import container as module


class Executor:
    def __init__(self, *answers):
        self.answers = deque(answers)
        self.commands = []
        self.options = []

    async def __call__(self, command, _ctx, device=None, **kwargs):
        self.commands.append((command, device))
        self.options.append(kwargs)
        if self.answers:
            return self.answers.popleft()
        return ""


def call(fn, ctx, **kwargs):
    return asyncio.run(fn(ctx, **kwargs))


def test_container_tools_are_registered():
    names = {tool.name for tool in mcp._tool_manager.list_tools()}
    assert {
        "list_containers", "create_container", "update_container",
        "remove_container", "start_container", "stop_container", "restart_container",
        "kill_container", "repull_container", "update_container_image", "save_container_image",
        "check_container_prerequisites", "run_container_command",
        "check_container_networking",
        "inspect_container_firewall",
        "plan_container_networking",
        "set_container_serial_passthrough",
    } <= names


def test_list_containers_uses_detail_and_handles_flags_only(ctx, monkeypatch):
    executor = Executor("Flags: X - DISABLED\n")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_list_containers, ctx) == "No containers found."
    assert executor.commands == [
        (f"/container print detail proplist={module._SAFE_PROPLIST}", None)
    ]
    assert all(field in module._SAFE_PROPLIST for field in (
        "memory-current", "swap-current", "cpu-usage", "container-size", "data-size", "restart-count", "image-id",
    ))


def test_list_containers_filters_by_exact_name(ctx, monkeypatch):
    executor = Executor(
        'Flags: X - DISABLED\n 0  name="dns" status=running memory-current=1048576 '
        'cpu-usage=2.1 restart-count=3 image-id="sha256:abc"\n'
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_list_containers, ctx, name="dns", device="edge")
    assert "status=running" in result
    assert "memory-current=1048576" in result
    assert "cpu-usage=2.1" in result
    assert "image-id=\"sha256:abc\"" in result
    assert executor.commands == [
        (f'/container print detail proplist={module._SAFE_PROPLIST} where name="dns"', "edge")
    ]


@pytest.mark.parametrize("image_args,expected", [
    ({"remote_image": "docker.io/library/alpine:latest"}, "remote-image=docker.io/library/alpine:latest"),
    ({"image_file": "disk1/images/alpine.tar"}, "file=disk1/images/alpine.tar"),
])
def test_create_container_verifies_creation(ctx, monkeypatch, image_args, expected):
    answers = ("0", "1", "", "1") if "image_file" in image_args else ("0", "", "1")
    executor = Executor(*answers)
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container, ctx, name="alpine", interfaces=["veth1"], **image_args)
    assert "was created" in result
    assert executor.commands[0] == ('/container print count-only where name="alpine"', None)
    expected_command_index = 2 if "image_file" in image_args else 1
    assert expected in executor.commands[expected_command_index][0]
    assert executor.commands[-1] == ('/container print count-only where name="alpine"', None)


def test_create_container_sets_runtime_properties(ctx, monkeypatch):
    executor = Executor("0", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx,
        name="web", interfaces=["veth1", "veth2"], remote_image="nginx:alpine",
        hostname="web", domain_name="example.test", workdir="/srv/app",
        dns_servers=["192.0.2.53", "2001:db8::53"], env_lists=["APP"],
        default_dns_servers=["192.0.2.1", "2001:db8::1"],
        mount_lists=["DATA"], user="1000:1000", cpu_list=[0, 2],
        memory_high=100_000_000, memory_max=200_000_000, swap_max=300_000_000,
        layer_dir="disk1/layers",
        restart_policy="on-failure", restart_interval="2m", restart_max_count=3,
        stop_on_unhealthy=True, stop_signal=9, stop_time="00:00:15", shm_size=64_000_000,
        entrypoint="/bin/sh", cmd="-c 'run app'",
        healthcheck_cmd="curl -fsS localhost/health", healthcheck_interval="00:00:30",
        healthcheck_retries=4, hosts=["service.example=192.0.2.20"], tmpfs=["64M@/tmp"],
    )
    assert "was created" in result
    command = executor.commands[1][0]
    assert 'dns=192.0.2.53,2001:db8::53' in command
    assert 'default-dns=192.0.2.1,2001:db8::1' in command
    assert "envlists=APP mountlists=DATA" in command
    assert "interface=veth1,veth2" in command
    assert "layer-dir=disk1/layers" in command
    assert "memory-high=100000000 memory-max=200000000 swap-max=300000000" in command
    assert "restart-policy=on-failure restart-interval=2m restart-max-count=3" in command
    assert 'entrypoint="/bin/sh"' in command
    assert 'cmd="-c \'run app\'"' in command
    assert 'healthcheck-cmd="curl -fsS localhost/health"' in command
    assert 'healthcheck-interval="00:00:30"' in command
    assert "healthcheck-retries=4" in command
    assert "hosts=service.example=192.0.2.20" in command
    assert "tmpfs=64M@/tmp" in command
    assert "shm-size=64000000" in command
    assert 'stop-signal=9 stop-time="00:00:15"' in command


def test_create_container_supports_documented_transfer_controls_and_comment(ctx, monkeypatch):
    executor = Executor("0", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="image", interfaces=["veth1"],
        remote_image="example/app:latest", comment='built for "router"',
        check_certificate=True, ignore_remote_image_change=False,
    )
    command = executor.commands[1][0]
    assert "was created" in result
    assert 'comment="built for \\\"router\\\""' in command
    assert "check-certificate=yes" in command
    assert "ignore-remote-image-change=no" in command


def test_create_container_quotes_and_redacts_direct_environment_values(ctx, monkeypatch):
    executor = Executor("0", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="image", interfaces=["veth1"],
        remote_image="example/app:latest", environment={"APP_MODE": "prod", "API_TOKEN": "cost $5"},
    )
    command = executor.commands[1][0]
    assert "was created" in result
    assert 'env=APP_MODE="prod",API_TOKEN="cost \\$5"' in command
    assert "cost $5" in executor.options[1]["redact"]
    assert "cost \\$5" in executor.options[1]["redact"]
    assert "cost $5" not in str(ctx.messages)


@pytest.mark.parametrize("environment", [{}, {"BAD;KEY": "value"}, {"TOKEN": "x" * 5000}])
def test_create_container_rejects_invalid_direct_environment(ctx, monkeypatch, environment):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="image", interfaces=["veth1"],
        remote_image="example/app:latest", environment=environment,
    )
    assert result.startswith("Error:")
    assert executor.commands == []


def test_create_container_redacts_direct_environment_on_routeros_refusal(ctx, monkeypatch):
    executor = Executor("0", "not enough permissions (9): rejected cost $5")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="image", interfaces=["veth1"],
        remote_image="example/app:latest", environment={"API_TOKEN": "cost $5"},
    )
    assert "Failed to create" in result
    assert "cost $5" not in result
    ctx.info.assert_awaited_once()
    assert "cost $5" not in str(ctx.info.await_args)


def test_create_container_accepts_one_direct_mount_entry(ctx, monkeypatch):
    executor = Executor("0", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="image", interfaces=["veth1"],
        remote_image="example/app:latest", mount_entry={"src": "disk1/config", "dst": "/etc/app", "mode": "ro"},
    )
    assert "was created" in result
    assert "mount=src=disk1/config,dst=/etc/app,mode=ro" in executor.commands[1][0]


@pytest.mark.parametrize("mount_entry", [
    {"src": "disk1/config"},
    {"src": "disk1/config", "dst": "relative"},
    {"src": "disk1/../secret", "dst": "/etc/app"},
    {"src": "disk1/config", "dst": "/etc/app", "mode": "rw; /system reboot"},
    {"src": "disk1/config", "dst": "/etc/app", "extra": "nope"},
])
def test_create_container_rejects_invalid_direct_mount(ctx, monkeypatch, mount_entry):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="image", interfaces=["veth1"],
        remote_image="example/app:latest", mount_entry=mount_entry,
    )
    assert result.startswith("Error:")
    assert executor.commands == []


def test_runtime_property_validation_prevents_command_execution(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx,
        name="web", interfaces=["veth1"], remote_image="nginx", dns_servers=["not-an-ip"],
    )
    assert result.startswith("Error:")
    assert executor.commands == []


@pytest.mark.parametrize("kwargs", [
    {"healthcheck_interval": "30s"},
    {"hosts": ["bad-host=not-an-ip"]},
    {"tmpfs": ["64M@/tmp; /system reboot"]},
    {"default_dns_servers": ["invalid"]},
    {"stop_time": "15s"},
])
def test_advanced_runtime_property_validation_prevents_command_execution(ctx, monkeypatch, kwargs):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="web", interfaces=["veth1"],
        remote_image="nginx", **kwargs,
    )
    assert result.startswith("Error:")
    assert executor.commands == []


def test_serial_passthrough_can_be_enabled_and_verified(ctx, monkeypatch):
    executor = Executor(
        "1", 'Flags: X\n 0 name="console" status=stopped\n', "",
        'Flags: X\n 0 name="console" devices=serial0:""\n',
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_set_container_serial_passthrough, ctx, name="console", enabled=True)
    assert "Serial0 passthrough enabled" in result
    assert executor.commands[2][0] == '/container set [find where name="console"] devices=serial0:""'


def test_serial_passthrough_can_be_cleared_and_verified(ctx, monkeypatch):
    executor = Executor(
        "1", 'Flags: X\n 0 name="console" status=stopped devices=serial0:""\n', "",
        'Flags: X\n 0 name="console"\n',
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_set_container_serial_passthrough, ctx, name="console", enabled=False)
    assert "Serial0 passthrough cleared" in result
    assert executor.commands[2][0] == '/container set [find where name="console"] devices=""'


def test_serial_passthrough_refuses_unknown_device_mappings(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 name="console" status=stopped devices=kvm:""\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_set_container_serial_passthrough, ctx, name="console", enabled=False)
    assert "unsupported devices mapping" in result
    assert len(executor.commands) == 2


def test_serial_passthrough_requires_stopped_container(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 R name="console" status=running\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_set_container_serial_passthrough, ctx, name="console", enabled=True)
    assert "not confirmed stopped" in result
    assert len(executor.commands) == 2


def test_serial_passthrough_reports_routeros_refusal(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 name="console" status=stopped\n', "not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_set_container_serial_passthrough, ctx, name="console", enabled=True)
    assert "Failed to update serial passthrough" in result
    assert "not enough permissions" in result


def test_create_container_reports_routeros_refusal(ctx, monkeypatch):
    executor = Executor("0", "not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container, ctx, name="alpine", interfaces=["veth1"], remote_image="alpine")
    assert "Failed to create" in result
    assert "not enough permissions" in result
    assert len(executor.commands) == 2


def test_create_container_requires_uploaded_archive(ctx, monkeypatch):
    executor = Executor("0", "0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_create_container, ctx, name="alpine", interfaces=["veth1"],
        image_file="disk1/images/alpine.tar",
    )
    assert "upload it before creating" in result
    assert len(executor.commands) == 2


@pytest.mark.parametrize("kwargs", [
    {"remote_image": "alpine", "image_file": "disk1/alpine.tar"},
    {"remote_image": "alpine; /system reboot"},
    {"image_file": "disk1/../secret.tar"},
])
def test_create_container_rejects_unsafe_or_ambiguous_inputs(ctx, monkeypatch, kwargs):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_create_container, ctx, name="alpine", interfaces=["veth1"], **kwargs)
    assert result.startswith("Error:")
    assert executor.commands == []


def test_update_container_quotes_comment_and_verifies(ctx, monkeypatch):
    executor = Executor("1", "", 'Flags: X\n 0  name="dns" comment="say \\\"hi\\\""\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_update_container, ctx, name="dns", comment='say "hi"')
    assert "settings updated" in result
    assert executor.commands[1][0] == '/container set [find where name="dns"] comment="say \\\"hi\\\""'


def test_update_container_says_not_found(ctx, monkeypatch):
    executor = Executor("0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_update_container, ctx, name="missing", logging=True) == "Container 'missing' not found."
    assert len(executor.commands) == 1


def test_update_container_supports_runtime_and_resource_settings(ctx, monkeypatch):
    executor = Executor("1", "", 'Flags: X\n 0  name="dns" hostname="resolver" memory-high=100000000\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_update_container, ctx, name="dns", hostname="resolver",
        interfaces=["veth1", "veth2"], memory_high=100_000_000,
        restart_policy="always", stop_on_unhealthy=False,
    )
    assert "settings updated" in result
    assert executor.commands[1][0] == (
        '/container set [find where name="dns"] interface=veth1,veth2 hostname="resolver" memory-high=100000000 '
        'restart-policy=always stop-on-unhealthy=no'
    )


def test_update_container_supports_documented_transfer_controls(ctx, monkeypatch):
    executor = Executor("1", "", 'Flags: X\n 0 name="image" check-certificate=yes\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_update_container, ctx, name="image",
        check_certificate=True, ignore_remote_image_change=True, environment={"MODE": "test"},
        mount_entry={"src": "disk1/config", "dst": "/etc/app", "mode": "ro,noexec"},
    )
    assert "settings updated" in result
    assert executor.commands[1][0] == (
        '/container set [find where name="image"] check-certificate=yes ignore-remote-image-change=yes '
        'env=MODE="test" mount=src=disk1/config,dst=/etc/app,mode=ro,noexec'
    )


def test_remove_requires_confirmed_stopped_state(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 R name="dns" status=running\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_remove_container, ctx, name="dns")
    assert "not confirmed stopped" in result
    assert len(executor.commands) == 2


def test_remove_container_checks_absence_after_success(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 S name="dns" status=stopped\n', "", "0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_remove_container, ctx, name="dns") == "Container 'dns' removed."
    assert executor.commands[-1][0] == '/container print count-only where name="dns"'


def test_remove_container_allows_routeros_download_extract_failed_state(ctx, monkeypatch):
    executor = Executor("1", 'Flags: F - DOWNLOAD/EXTRACT FAILED\n 0 F name="dns" status=failed\n', "", "0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_remove_container, ctx, name="dns") == "Container 'dns' removed."
    assert executor.commands[2][0] == '/container remove [find where name="dns"]'


def test_start_reports_state_without_claiming_running(ctx, monkeypatch):
    executor = Executor("1", "", 'Flags: X\n 0 N name="dns" status=starting\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_start_container, ctx, name="dns")
    assert "Start request accepted" in result
    assert "status=starting" in result
    assert "running successfully" not in result


def test_lifecycle_reports_refusal(ctx, monkeypatch):
    executor = Executor("1", "not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_stop_container, ctx, name="dns")
    assert "Failed to stop" in result


@pytest.mark.parametrize("tool,action", [
    (module.mikrotik_restart_container, "restart"),
    (module.mikrotik_repull_container, "repull"),
    (module.mikrotik_update_container_image, "update"),
])
def test_targeted_image_operations_verify_state(ctx, monkeypatch, tool, action):
    executor = Executor("1", "", 'Flags: X\n 0 S name="dns" status=stopped\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(tool, ctx, name="dns")
    assert f"{action.capitalize()} request accepted" in result
    assert executor.commands[1][0] == f'/container/{action} [find where name="dns"]'


def test_kill_container_requires_named_signal_and_reports_state(ctx, monkeypatch):
    executor = Executor("1", "", 'Flags: X\n 0 S name="dns" status=stopped\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_kill_container, ctx, name="dns", signal=9)
    assert "Kill request accepted" in result
    assert executor.commands[1][0] == '/container/kill [find where name="dns"] signal=9'


def test_targeted_operation_reports_refusal_and_missing_name(ctx, monkeypatch):
    executor = Executor("1", "not enough permissions (9)")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert "Failed to repull" in call(module.mikrotik_repull_container, ctx, name="dns")
    executor = Executor("0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    assert call(module.mikrotik_update_container_image, ctx, name="missing") == "Container 'missing' not found."


def test_save_container_archive_verifies_output_and_supports_commit(ctx, monkeypatch):
    executor = Executor("1", "0", "", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_save_container_image, ctx, name="dns", file="disk1/dns.tar",
        image_name="local/dns:backup", commit_changes=True,
    )
    assert "was saved" in result
    assert "environment values" in result
    assert executor.commands == [
        ('/container print count-only where name="dns"', None),
        ('/file print count-only where name="disk1/dns.tar"', None),
        ('/container/save [find where name="dns"] file=disk1/dns.tar name=local/dns:backup commit', None),
        ('/file print count-only where name="disk1/dns.tar"', None),
    ]


def test_save_container_refuses_overwrite_or_unconfirmed_archive(ctx, monkeypatch):
    executor = Executor("1", "1")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_save_container_image, ctx, name="dns", file="disk1/dns.tar")
    assert "already exists" in result
    assert len(executor.commands) == 2
    executor = Executor("1", "0", "", "0")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_save_container_image, ctx, name="dns", file="disk1/dns.tar")
    assert "was not confirmed" in result


def test_save_container_validates_archive_path_before_router_command(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_save_container_image, ctx, name="dns", file="disk1/../secret.tar")
    assert result.startswith("Error:")
    assert executor.commands == []


def test_prerequisite_check_reads_package_mode_interfaces_and_lists(ctx, monkeypatch):
    executor = Executor(
        'Flags: X - DISABLED\n 0 name="container" version="7.25.3"\n',
        'container=yes\n', "1", "0", "2",
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_check_container_prerequisites, ctx, interfaces=["veth-app"],
        env_lists=["APP"], mount_lists=["DATA"], device="router-a",
    )
    assert "container package: installed" in result
    assert "device-mode container: enabled" in result
    assert "veth veth-app: present" in result
    assert "env list APP: not found" in result
    assert "mount list DATA: present" in result
    assert "read-only" in result
    assert executor.commands == [
        ('/system/package print detail proplist=name,version where name="container"', "router-a"),
        ("/system/device-mode print", "router-a"),
        ('/interface/veth print count-only where name="veth-app"', "router-a"),
        ('/container/envs print count-only where list="APP"', "router-a"),
        ('/container/mounts print count-only where list="DATA"', "router-a"),
    ]


def test_prerequisite_check_accepts_device_mode_colon_format(ctx, monkeypatch):
    executor = Executor(
        ' 0 name="container" version="7.25.3"\n',
        "container: yes\n", "0",
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_check_container_prerequisites, ctx, interfaces=["veth-app"])
    assert "device-mode container: enabled" in result


def test_prerequisite_check_reports_missing_and_unreadable_state(ctx, monkeypatch):
    executor = Executor(
        "Flags: X - DISABLED\n", "not enough permissions (9)", "0",
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_check_container_prerequisites, ctx, interfaces=["veth-app"])
    assert "container package: not installed" in result
    assert "device-mode container: unable to determine" in result
    assert "veth veth-app: not found" in result


def test_prerequisite_check_validates_names_before_reading(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_check_container_prerequisites, ctx, interfaces=["veth; reboot"])
    assert result.startswith("Error:")
    assert executor.commands == []


def test_prerequisite_check_reports_archive_and_device_architecture(ctx, monkeypatch):
    executor = Executor(
        'Flags: X\n 0 name="container" version="7.25.3"\n', "container=yes", "1", "1", "architecture-name=arm64"
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_check_container_prerequisites, ctx, interfaces=["veth1"],
        image_file="disk1/images/app.tar",
    )
    assert "image archive disk1/images/app.tar: present" in result
    assert "device architecture: arm64" in result
    assert executor.commands[-2][0] == '/file print count-only where name="disk1/images/app.tar"'
    assert executor.commands[-1][0] == "/system resource print proplist=architecture-name"


def test_network_check_reads_veth_bridge_and_ip_configuration(ctx, monkeypatch):
    executor = Executor(
        'Flags: X\n 0 name="veth-app" address=172.17.0.2/24 gateway=172.17.0.1\n',
        'Flags: X\n 0 bridge="br-containers" interface="veth-app"\n',
        'Flags: X\n 0 address=172.17.0.1/24 interface="veth-app"\n',
        "Flags: X\n",
    )
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_check_container_networking, ctx, interfaces=["veth-app"], device="router-a")
    assert "gateway=172.17.0.1" in result
    assert 'bridge="br-containers"' in result
    assert "172.17.0.1/24" in result
    assert "IPv6 addresses: no matching entries" in result
    assert "does not change network configuration" in result
    assert [command for command, _ in executor.commands] == [
        '/interface/veth print detail proplist=name,address,gateway,gateway6,dhcp,dhcp-address where name="veth-app"',
        '/interface/bridge/port print detail proplist=bridge,interface where interface="veth-app"',
        '/ip/address print detail proplist=address,interface where interface="veth-app"',
        '/ipv6/address print detail proplist=address,interface where interface="veth-app"',
    ]
    assert all(target == "router-a" for _, target in executor.commands)


def test_network_check_validates_interfaces_before_queries(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_check_container_networking, ctx, interfaces=["veth-app; reboot"])
    assert result.startswith("Error:")
    assert executor.commands == []


def test_network_plan_generates_official_bridge_and_nat_preview_without_device_writes(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_plan_container_networking,
        ctx,
        veth_name="veth-app",
        bridge_name="containers",
        container_address="172.17.0.2/24",
        router_address="172.17.0.1/24",
    )
    assert "CONTAINER NETWORK PREVIEW (not applied)" in result
    assert "/interface/veth/add name=veth-app address=172.17.0.2/24 gateway=172.17.0.1" in result
    assert "/interface/bridge/add name=containers" in result
    assert "/ip/address/add address=172.17.0.1/24 interface=containers" in result
    assert "/interface/bridge/port/add bridge=containers interface=veth-app" in result
    assert "/ip/firewall/nat/add chain=srcnat action=masquerade src-address=172.17.0.0/24" in result
    assert executor.commands == []


def test_network_plan_can_omit_nat_and_rejects_invalid_topologies(ctx, monkeypatch):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_plan_container_networking,
        ctx,
        veth_name="veth-app",
        bridge_name="containers",
        container_address="172.17.0.2/24",
        router_address="172.17.0.1/24",
        masquerade=False,
    )
    assert "/ip/firewall/nat/add" not in result
    for container_address, router_address in (
        ("172.17.0.2/24", "172.18.0.1/24"),
        ("172.17.0.1/24", "172.17.0.1/24"),
        ("172.17.0.0/24", "172.17.0.1/24"),
        ("172.17.0.2", "172.17.0.1/24"),
        ("not-an-ip/24", "172.17.0.1/24"),
    ):
        result = call(
            module.mikrotik_plan_container_networking,
            ctx,
            veth_name="veth-app",
            bridge_name="containers",
            container_address=container_address,
            router_address=router_address,
        )
        assert result.startswith("Error:")
    assert executor.commands == []


def test_firewall_inspection_queries_exact_interface_and_address_matches(ctx, monkeypatch):
    executor = Executor(*(["Flags: X\n"] * 4))
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_inspect_container_firewall, ctx,
        interfaces=["veth-app"], addresses=["172.17.0.2/24"], device="router-a",
    )
    assert "CONTAINER FIREWALL RULE INSPECTION (read-only)" in result
    assert "exact configured-address and interface matches only" in result
    commands = [command for command, _ in executor.commands]
    assert '/ip/firewall/nat print detail' in commands[0]
    assert 'in-interface="veth-app"' in commands[0]
    assert 'src-address="172.17.0.0/24"' in commands[0]
    assert " or " in commands[0]
    ipv6_nat = next(command for command in commands if '/ipv6/firewall/nat print detail' in command)
    assert 'to-address,' in ipv6_nat
    assert 'to-addresses' not in ipv6_nat
    assert any('/ipv6/firewall/filter print detail' in command for command in commands)
    assert len(commands) == 4
    assert all(target == "router-a" for _, target in executor.commands)


def test_firewall_inspection_reports_routeros_value_name_errors(ctx, monkeypatch):
    executor = Executor("", "", "input does not match any value of value-name\\n", "")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_inspect_container_firewall, ctx, interfaces=["veth-app"])
    ipv6_nat_result = result.split("IPv6 NAT (", 1)[1].split("\n\n", 1)[0]
    assert "unable to read" in ipv6_nat_result
    assert "no matching rules" not in ipv6_nat_result


@pytest.mark.parametrize("kwargs", [
    {},
    {"interfaces": ["veth; /system reboot"]},
    {"addresses": ["not-an-ip"]},
    {"interfaces": ["veth-app"] * 9},
])
def test_firewall_inspection_validates_selectors_before_queries(ctx, monkeypatch, kwargs):
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_inspect_container_firewall, ctx, **kwargs)
    assert result.startswith("Error:")
    assert executor.commands == []


def test_run_container_command_requires_running_target_and_caps_output(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 R name="app" status=running\n', "hello")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_run_container_command, ctx, name="app", command="printf hello",
        timeout_seconds=12, user="1000:1000",
    )
    assert "Container command finished" in result
    assert "hello" in result
    assert executor.commands[-1][0] == (
        '/container/shell [find where name="app"] timeout=12 cmd="printf hello" user="1000:1000" no-sh'
    )
    assert executor.options[-1]["max_output_bytes"] == module._MAX_CONTAINER_COMMAND_OUTPUT


def test_run_container_command_refuses_stopped_container_and_invalid_input(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 S name="app" status=stopped\n')
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_run_container_command, ctx, name="app", command="id")
    assert "not confirmed running" in result
    assert len(executor.commands) == 2
    executor = Executor()
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(module.mikrotik_run_container_command, ctx, name="app", command="id\n/system reboot")
    assert result.startswith("Error:")
    assert executor.commands == []


def test_run_container_command_reports_routeros_timeout_termination(ctx, monkeypatch):
    executor = Executor("1", 'Flags: X\n 0 R name="app" status=running\n', "exited with signal 9")
    monkeypatch.setattr(module, "execute_mikrotik_command", executor)
    result = call(
        module.mikrotik_run_container_command,
        ctx,
        name="app",
        command="sleep 30",
        timeout_seconds=2,
    )
    assert "terminated before normal completion" in result
    assert "signal 9" in result and "timeout=2s" in result
    assert "command finished" not in result.lower()
