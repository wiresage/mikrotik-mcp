"""Integration tests for MikroTik user, veth, and container management."""

import asyncio
import base64
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import time
import tarfile
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

pytest.importorskip("testcontainers.core.container")
from testcontainers.core.container import DockerContainer

from mcp_mikrotik import config as mikrotik_config_module
from mcp_mikrotik.scope.users.users import mikrotik_add_user, mikrotik_list_users, mikrotik_remove_user
from mcp_mikrotik.scope.interfaces.veth import (
    mikrotik_create_veth_interface,
    mikrotik_list_veth_interfaces,
    mikrotik_remove_veth_interface,
    mikrotik_update_veth_interface,
)
from mcp_mikrotik.scope.container.container import (
    mikrotik_create_container,
    mikrotik_list_containers,
    mikrotik_remove_container,
    mikrotik_repull_container,
    mikrotik_run_container_command,
    mikrotik_save_container_image,
    mikrotik_start_container,
    mikrotik_stop_container,
    mikrotik_update_container_image,
)
from mcp_mikrotik.scope.container.envs import (
    mikrotik_create_container_env,
    mikrotik_list_container_envs,
    mikrotik_remove_container_env,
    mikrotik_update_container_env,
)
from mcp_mikrotik.scope.container.mounts import (
    mikrotik_create_container_mount,
    mikrotik_list_container_mounts,
    mikrotik_remove_container_mount,
)
from mcp_mikrotik.connector import execute_mikrotik_command
from mcp_mikrotik.scope.system.backup import mikrotik_upload_file
from mcp_mikrotik.scope.system.backup import mikrotik_download_file


def _make_ctx():
    """Create a mock FastMCP Context for direct tool function calls."""
    ctx = MagicMock()
    ctx.info = AsyncMock()
    ctx.debug = AsyncMock()
    ctx.warning = AsyncMock()
    ctx.error = AsyncMock()
    return ctx


def _wait_for_container_state(ctx, name: str, expected: str, timeout_seconds: int) -> str:
    deadline = time.monotonic() + timeout_seconds
    observed = ""
    while time.monotonic() < deadline:
        observed = asyncio.run(mikrotik_list_containers(ctx, name=name))
        if expected == "running":
            matches = re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
            )
        elif expected == "stopped":
            matches = re.search(r"(?i)status=stopped", observed) or re.search(
                r"(?m)^\s*\d+\s+S(?:\s|$)", observed
            )
        else:
            raise ValueError(f"Unsupported container state: {expected}")
        if matches:
            return observed
        if re.search(r"(?i)status=(?:error|failed)", observed) or re.search(
            r"(?m)^\s*\d+\s+F(?:\s|$)", observed
        ):
            pytest.fail(f"Container '{name}' entered a failed state while waiting for {expected}:\n{observed}")
        time.sleep(5)
    pytest.fail(f"Container '{name}' did not reach {expected} within {timeout_seconds}s:\n{observed}")


def _wait_for_image_operation(ctx, name: str, timeout_seconds: int = 300) -> str:
    """Wait for repull/update to settle in stopped state or report a download failure."""
    deadline = time.monotonic() + timeout_seconds
    observed = ""
    stopped_observations = 0
    while time.monotonic() < deadline:
        observed = asyncio.run(mikrotik_list_containers(ctx, name=name))
        if re.search(r"(?i)status=(?:error|failed)", observed) or re.search(
            r"(?m)^\s*\d+\s+F(?:\s|$)", observed
        ):
            pytest.fail(f"Image operation failed for container '{name}':\n{observed}")
        if re.search(r"(?i)status=stopped", observed) or re.search(
            r"(?m)^\s*\d+\s+S(?:\s|$)", observed
        ):
            stopped_observations += 1
            if stopped_observations >= 3:
                return observed
        else:
            stopped_observations = 0
        time.sleep(2)
    pytest.fail(f"Image operation did not settle for '{name}' within {timeout_seconds}s:\n{observed}")


def _docker_available() -> bool:
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode == 0
    except Exception:
        return False


def _convert_oci_to_docker_archive(source: str, destination: str) -> None:
    """Write a single-platform Docker archive from Docker 29's OCI image-store export."""
    with tarfile.open(source, "r:*") as oci_archive:
        index = json.load(oci_archive.extractfile("index.json"))
        descriptor = next(
            item for item in index["manifests"]
            if item.get("platform", {}).get("os") == "linux"
            and item.get("platform", {}).get("architecture") == "amd64"
            and item.get("annotations", {}).get("vnd.docker.reference.type") != "attestation-manifest"
        )
        manifest_path = f"blobs/sha256/{descriptor['digest'].split(':', 1)[1]}"
        image_manifest = json.load(oci_archive.extractfile(manifest_path))
        config_digest = image_manifest["config"]["digest"].split(":", 1)[1]
        config_name = f"{config_digest}.json"
        config_bytes = oci_archive.extractfile(f"blobs/sha256/{config_digest}").read()
        docker_layers = []
        layer_bytes = []
        for number, layer in enumerate(image_manifest["layers"]):
            blob_digest = layer["digest"].split(":", 1)[1]
            blob = oci_archive.extractfile(f"blobs/sha256/{blob_digest}").read()
            if layer["mediaType"].endswith("+gzip"):
                blob = gzip.decompress(blob)
            expected_diff_id = json.loads(config_bytes)["rootfs"]["diff_ids"][number].split(":", 1)[1]
            if hashlib.sha256(blob).hexdigest() != expected_diff_id:
                raise ValueError("OCI layer content does not match its image config")
            layer_path = f"layer-{number}/layer.tar"
            docker_layers.append(layer_path)
            layer_bytes.append((layer_path, blob))

    image = [{"Config": config_name, "RepoTags": ["busybox:1.36"], "Layers": docker_layers}]
    repositories = {"busybox": {"1.36": config_digest}}
    with tarfile.open(destination, "w") as docker_archive:
        for name, content in (
            ("manifest.json", json.dumps(image).encode()),
            ("repositories", json.dumps(repositories).encode()),
            (config_name, config_bytes),
            *layer_bytes,
        ):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            docker_archive.addfile(info, io.BytesIO(content))


# One boot attempt is given BOOT_WAIT_ATTEMPTS polls of about ten seconds each; a healthy RouterOS under
# QEMU emulation answers within one to two minutes.
BOOT_ATTEMPTS = 3
BOOT_WAIT_ATTEMPTS = 15
ROUTEROS_TEST_IMAGE = os.environ.get("MIKROTIK_TEST_ROUTEROS_IMAGE", "evilfreelancer/docker-routeros:latest")


@pytest.fixture(scope="class")
def mikrotik_container():
    """Start a MikroTik RouterOS container."""
    if not _docker_available():
        pytest.skip("Docker is not available/running; skipping integration tests.")

    # with_kwargs REPLACES earlier kwargs rather than merging them, so
    # everything must go in a single call — a second call silently dropped
    # privileged/cap_add, and the entrypoint died in ~5s without them.
    # (The ROUTEROS_* env vars are gone: the image never reads them.)
    #
    # The entrypoint of the image sacrifices one container interface to its QEMU bridge. On a
    # container with a single network that is eth0, and it then enables NO port forwarding, so
    # the published SSH port never reaches the router (issue #143, "breaks the test fixture
    # always"). When eth1 exists it sacrifices eth1 instead, keeps the IP on eth0 and turns the
    # forwarding on. testcontainers attaches only one network, so create a dummy eth1 first.
    kwargs = {
        "privileged": True,
        "cap_add": ["NET_ADMIN", "NET_RAW"],
        "entrypoint": [
            "/bin/bash",
            "-c",
            "ip link add eth1 type dummy && ip addr add 10.99.0.2/24 dev eth1 && ip link set eth1 up; "
            "exec /routeros_source/entrypoint.sh",
        ],
    }
    if os.name != "nt":
        kwargs["devices"] = ["/dev/net/tun:/dev/net/tun"]

    # About one boot in five wedges after RouterOS prints its version banner and never answers on
    # SSH (issue #143, "residual ~20%"). Waiting longer does not help, so give each container a
    # fixed time to come up and start a fresh one if it does not.
    container = None
    for attempt in range(1, BOOT_ATTEMPTS + 1):
        candidate = (
            DockerContainer(ROUTEROS_TEST_IMAGE)
            .with_exposed_ports(22)
            .with_kwargs(**kwargs)
        )
        candidate.start()
        try:
            host = candidate.get_container_host_ip()
            if host == "localhost":
                host = "127.0.0.1"
            port = int(candidate.get_exposed_port(22))
            _wait_for_mikrotik_ready(host, port, max_attempts=BOOT_WAIT_ATTEMPTS)
            container = candidate
            break
        except Exception as boot_error:
            print(f"RouterOS container did not boot (attempt {attempt} of {BOOT_ATTEMPTS}): {boot_error}")
            try:
                candidate.stop()
            except Exception as cleanup_error:
                print(f"Warning: Cleanup failed: {cleanup_error}")
    if container is None:
        pytest.fail(f"The RouterOS container did not boot in {BOOT_ATTEMPTS} attempts (see issue #143).")

    try:
        _ensure_mikrotik_password(host, port, "mikrotik123")

        yield {
            "host": host,
            "port": port,
            "username": "admin",
            "password": "mikrotik123",
        }
    finally:
        try:
            container.stop()
        except Exception as cleanup_error:
            print(f"Warning: Cleanup failed: {cleanup_error}")


def _wait_for_mikrotik_ready(host: str, port: int, max_attempts: int = 60, delay: int = 5):
    """Wait for the guest's SSH banner — a bare TCP accept proves nothing.

    QEMU's hostfwd listener accepts connections the moment QEMU starts, long
    before RouterOS inside has booted, so connect_ex()==0 was permanently
    true against dead routers. Only the "SSH-..." greeting comes from the
    actual guest.
    """
    import socket
    for attempt in range(max_attempts):
        try:
            sock = socket.create_connection((host, port), timeout=5)
            sock.settimeout(5)
            banner = sock.recv(64)
            sock.close()
            if banner.startswith(b"SSH-"):
                print(f"MikroTik SSH banner received after {attempt + 1} attempts")
                return True
        except Exception as e:
            print(f"Attempt {attempt + 1}: not ready - {e}")
        time.sleep(delay)
    raise Exception("MikroTik container failed to become ready within timeout period")


def _try_set_mikrotik_password(host: str, port: int, new_password: str) -> bool:
    import paramiko
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(
            hostname=host,
            port=port,
            username="admin",
            password="",
            timeout=20,
            look_for_keys=False,
            allow_agent=False,
        )
        # "/password set ..." is not a RouterOS command; the router answers
        # "expected end of command" on stdout with a zero exit status, so the
        # old fire-and-forget call silently did nothing. Use the real command
        # and read the reply back: any output at all means it was rejected.
        stdin, stdout, stderr = ssh.exec_command(f'/user set 0 password={new_password}')
        reply = (stdout.read() + stderr.read()).decode(errors="replace").strip()
        ssh.close()
        if reply:
            print(f"Password set rejected by RouterOS: {reply[:120]}")
            return False
        print("MikroTik password set from the empty factory default.")
        return True
    except Exception:
        return False


def _verify_ssh_auth(host: str, port: int, password: str, max_attempts: int = 10, delay: int = 10) -> bool:
    import paramiko
    for attempt in range(max_attempts):
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            ssh.connect(
                hostname=host,
                port=port,
                username="admin",
                password=password,
                timeout=10,
                look_for_keys=False,
                allow_agent=False,
            )
            stdin, stdout, stderr = ssh.exec_command('/system identity print')
            result = stdout.read().decode()
            ssh.close()
            if result:
                print(f"SSH authentication verified after {attempt + 1} attempts")
                return True
        except Exception as e:
            print(f"SSH auth attempt {attempt + 1}: {e}")
        time.sleep(delay)
    return False


@pytest.fixture(autouse=True)
def setup_mikrotik_config(mikrotik_container, monkeypatch):
    """Point the library config at the integration-test container."""
    monkeypatch.setattr(mikrotik_config_module.mikrotik_config, "host", mikrotik_container["host"], raising=False)
    monkeypatch.setattr(mikrotik_config_module.mikrotik_config, "port", mikrotik_container["port"], raising=False)
    monkeypatch.setattr(mikrotik_config_module.mikrotik_config, "username", mikrotik_container["username"], raising=False)
    monkeypatch.setattr(mikrotik_config_module.mikrotik_config, "password", mikrotik_container["password"], raising=False)
    monkeypatch.setattr(mikrotik_config_module.mikrotik_config, "key_filename", None, raising=False)


def _ensure_mikrotik_password(host: str, port: int, password: str) -> None:
    # A fresh RouterOS always boots as admin with an EMPTY password (the
    # ROUTEROS_PASS env var was never implemented by the image), so set the
    # password from that state first. Trying the target password first burned
    # the whole 60s retry budget on guaranteed failures.
    if _try_set_mikrotik_password(host, port, password):
        if _verify_ssh_auth(host, port, password, max_attempts=6, delay=5):
            return
    # Fall back for a reused container that already has the password.
    if _verify_ssh_auth(host, port, password, max_attempts=6, delay=5):
        return
    raise Exception("Unable to authenticate to MikroTik container over SSH")


# RouterOS boots under QEMU emulation (no KVM in most Docker setups), and the fixture may have to start
# a second or third container (see BOOT_ATTEMPTS). The default 300 s in pytest.ini would cut that off.
@pytest.mark.timeout(1200)
@pytest.mark.integration
class TestMikroTikUserIntegration:
    test_username = "integration_test_user"
    test_password = "test_password_123"

    def test_01_create_user(self, mikrotik_container):
        print(f"\n=== Testing user creation ===")
        ctx = _make_ctx()
        result = asyncio.run(mikrotik_add_user(
            name=self.test_username,
            password=self.test_password,
            ctx=ctx,
            group="read",
            comment="Integration test user"
        ))
        assert "failed" not in result.lower()
        assert self.test_username in result

    def test_02_list_users(self, mikrotik_container):
        print(f"\n=== Testing user listing ===")
        ctx = _make_ctx()
        result = asyncio.run(mikrotik_list_users(ctx=ctx))
        print(result)
        assert "admin" in result
        assert self.test_username in result

    def test_03_delete_user(self, mikrotik_container):
        print(f"\n=== Testing user deletion ===")
        ctx = _make_ctx()
        result = asyncio.run(mikrotik_remove_user(ctx=ctx, name=self.test_username))
        assert "removed successfully" in result.lower()

        # confirm it's gone
        result = asyncio.run(mikrotik_list_users(ctx=ctx))
        assert self.test_username not in result


    def test_04_veth_lifecycle_and_network_properties(self, mikrotik_container):
        ctx = _make_ctx()
        package_count = ""
        for _attempt in range(6):
            package_count = asyncio.run(execute_mikrotik_command(
                '/system/package print count-only where name="container" and disabled=no', ctx
            ))
            if package_count.strip() == "1":
                break
            time.sleep(5)
        if package_count.strip() != "1":
            pytest.skip(f"RouterOS test image does not have the enabled container package (count={package_count.strip()!r}).")
        mode = asyncio.run(execute_mikrotik_command("/system/device-mode print", ctx))
        if not re.search(r"(?im)^\s*container:\s*yes\b", mode):
            pytest.skip(f"RouterOS container device-mode is disabled in the test image: {mode.strip()!r}.")

        name = "mcp-veth-" + uuid.uuid4().hex[:10]
        try:
            created = asyncio.run(mikrotik_create_veth_interface(ctx, name=name, comment="MCP veth integration"))
            assert "created" in created.lower(), created
            listed = asyncio.run(mikrotik_list_veth_interfaces(ctx, name=name))
            assert name in listed
            updated = asyncio.run(mikrotik_update_veth_interface(
                ctx, name=name, addresses=["192.0.2.2/24"], gateway="192.0.2.1", dhcp=False,
            ))
            assert "updated" in updated.lower(), updated
            assert "192.0.2.2/24" in updated
        finally:
            current = asyncio.run(mikrotik_list_veth_interfaces(ctx, name=name))
            if name in current:
                removed = asyncio.run(mikrotik_remove_veth_interface(ctx, name=name))
                assert "removed" in removed.lower(), removed

    def test_05_container_remote_image_lifecycle_and_bounded_command(self, mikrotik_container):
        """Exercise remote image pull, start/stop, and one-shot execution on RouterOS 7.25.3."""
        ctx = _make_ctx()
        package_count = asyncio.run(execute_mikrotik_command(
            '/system/package print count-only where name="container" and disabled=no', ctx
        ))
        if package_count.strip() != "1":
            pytest.skip("RouterOS test image does not have the enabled container package.")
        mode = asyncio.run(execute_mikrotik_command("/system/device-mode print", ctx))
        if not re.search(r"(?im)^\s*container:\s*yes\b", mode):
            pytest.skip("RouterOS container device-mode is disabled in the test image.")

        suffix = uuid.uuid4().hex[:10]
        veth_name = f"mcp-ct-{suffix}"
        container_name = f"mcp-ct-{suffix}"
        veth_created = False
        container_created = False
        try:
            created_veth = asyncio.run(mikrotik_create_veth_interface(
                ctx, name=veth_name, comment="MCP container lifecycle integration"
            ))
            assert "created" in created_veth.lower(), created_veth
            veth_created = True

            created = asyncio.run(mikrotik_create_container(
                ctx,
                name=container_name,
                interfaces=[veth_name],
                remote_image="docker.io/library/busybox:1.36",
                start_on_boot=False,
                logging=True,
                cmd="sleep 600",
            ))
            assert "was created" in created.lower(), created
            container_created = True

            deadline = time.monotonic() + 300
            observed = ""
            while time.monotonic() < deadline:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=stopped", observed) or re.search(
                    r"(?m)^\s*\d+\s+S(?:\s|$)", observed
                ):
                    break
                if re.search(r"(?i)status=(?:error|failed)", observed) or re.search(
                    r"(?m)^\s*\d+\s+F(?:\s|$)", observed
                ):
                    pytest.fail(f"RouterOS failed to pull the test image:\n{observed}")
                time.sleep(5)
            else:
                pytest.fail(f"RouterOS did not finish pulling the image within five minutes:\n{observed}")

            started = asyncio.run(mikrotik_start_container(ctx, name=container_name))
            assert "request accepted" in started.lower(), started

            deadline = time.monotonic() + 300
            observed = ""
            while time.monotonic() < deadline:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                    r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
                ):
                    break
                if re.search(r"(?i)status=(?:error|failed)", observed):
                    pytest.fail(f"RouterOS failed to start the test container:\n{observed}")
                time.sleep(5)
            else:
                pytest.fail(f"Container did not become running within five minutes:\n{observed}")

            command_result = asyncio.run(mikrotik_run_container_command(
                ctx, name=container_name, command="echo integration-ok", timeout_seconds=10
            ))
            assert "integration-ok" in command_result, command_result

            stopped = asyncio.run(mikrotik_stop_container(ctx, name=container_name))
            assert "request accepted" in stopped.lower(), stopped
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=stopped", observed) or re.search(
                    r"(?m)^\s*\d+\s+S(?:\s|$)", observed
                ):
                    break
                time.sleep(2)
            else:
                pytest.fail(f"Container did not stop within one minute:\n{observed}")
        finally:
            if container_created:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                    r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
                ):
                    asyncio.run(mikrotik_stop_container(ctx, name=container_name))
                current = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if container_name in current:
                    removed = asyncio.run(mikrotik_remove_container(ctx, name=container_name))
                    assert "removed" in removed.lower(), removed
            if veth_created:
                current = asyncio.run(mikrotik_list_veth_interfaces(ctx, name=veth_name))
                if veth_name in current:
                    removed = asyncio.run(mikrotik_remove_veth_interface(ctx, name=veth_name))
                    assert "removed" in removed.lower(), removed

    def test_06_container_archive_upload_import_and_run(self, mikrotik_container):
        """Upload a Docker archive over SFTP and import it with the RouterOS file property."""
        ctx = _make_ctx()
        package_count = asyncio.run(execute_mikrotik_command(
            '/system/package print count-only where name="container" and disabled=no', ctx
        ))
        if package_count.strip() != "1":
            pytest.skip("RouterOS test image does not have the enabled container package.")
        mode = asyncio.run(execute_mikrotik_command("/system/device-mode print", ctx))
        if not re.search(r"(?im)^\s*container:\s*yes\b", mode):
            pytest.skip("RouterOS container device-mode is disabled in the test image.")

        suffix = uuid.uuid4().hex[:10]
        veth_name = f"mcp-file-{suffix}"
        container_name = f"mcp-file-{suffix}"
        archive_name = f"mcp-file-{suffix}.tar"
        veth_created = False
        container_created = False
        archive_uploaded = False
        try:
            with tempfile.TemporaryDirectory(prefix="mikrotik-container-image-") as directory:
                archive_path = os.path.join(directory, archive_name)
                oci_path = os.path.join(directory, f"oci-{archive_name}")
                subprocess.run(
                    ["docker", "pull", "--platform", "linux/amd64", "busybox:1.36"],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                subprocess.run(
                    ["docker", "save", "--platform", "linux/amd64", "--output", oci_path, "busybox:1.36"],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                _convert_oci_to_docker_archive(oci_path, archive_path)
                with open(archive_path, "rb") as archive_file:
                    archive = archive_file.read()

            uploaded = asyncio.run(mikrotik_upload_file(
                ctx,
                filename=archive_name,
                content_base64=base64.b64encode(archive).decode("ascii"),
            ))
            assert "uploaded successfully" in uploaded.lower(), uploaded
            archive_uploaded = True

            created_veth = asyncio.run(mikrotik_create_veth_interface(
                ctx, name=veth_name, comment="MCP container archive integration"
            ))
            assert "created" in created_veth.lower(), created_veth
            veth_created = True

            created = asyncio.run(mikrotik_create_container(
                ctx,
                name=container_name,
                interfaces=[veth_name],
                image_file=archive_name,
                start_on_boot=False,
                logging=True,
                cmd="sleep 600",
            ))
            assert "was created" in created.lower(), created
            container_created = True

            deadline = time.monotonic() + 300
            observed = ""
            while time.monotonic() < deadline:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=stopped", observed) or re.search(
                    r"(?m)^\s*\d+\s+S(?:\s|$)", observed
                ):
                    break
                if re.search(r"(?i)status=(?:error|failed)", observed) or re.search(
                    r"(?m)^\s*\d+\s+F(?:\s|$)", observed
                ):
                    pytest.fail(f"RouterOS failed to import the test archive:\n{observed}")
                time.sleep(5)
            else:
                pytest.fail(f"RouterOS did not finish importing the archive within five minutes:\n{observed}")

            started = asyncio.run(mikrotik_start_container(ctx, name=container_name))
            assert "request accepted" in started.lower(), started

            deadline = time.monotonic() + 300
            observed = ""
            while time.monotonic() < deadline:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                    r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
                ):
                    break
                if re.search(r"(?i)status=(?:error|failed)", observed):
                    pytest.fail(f"RouterOS failed to start the imported test container:\n{observed}")
                time.sleep(5)
            else:
                pytest.fail(f"Imported container did not become running within five minutes:\n{observed}")

            command_result = asyncio.run(mikrotik_run_container_command(
                ctx, name=container_name, command="echo archive-import-ok", timeout_seconds=10
            ))
            assert "archive-import-ok" in command_result, command_result
        finally:
            if container_created:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                    r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
                ):
                    stopped = asyncio.run(mikrotik_stop_container(ctx, name=container_name))
                    if "failed to stop" in stopped.lower():
                        print(f"Warning: Container cleanup stop failed: {stopped}")
                deadline = time.monotonic() + 60
                confirmed_stopped = False
                confirmed_failed = False
                while time.monotonic() < deadline:
                    observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                    if re.search(r"(?i)status=stopped", observed) or re.search(
                        r"(?m)^\s*\d+\s+S(?:\s|$)", observed
                    ):
                        confirmed_stopped = True
                        break
                    if re.search(r"(?i)status=failed", observed) or re.search(
                        r"(?m)^\s*\d+\s+F(?:\s|$)", observed
                    ):
                        confirmed_failed = True
                        break
                    time.sleep(2)
                if confirmed_stopped or confirmed_failed:
                    removed = asyncio.run(mikrotik_remove_container(ctx, name=container_name))
                    if "removed" not in removed.lower():
                        print(f"Warning: Container cleanup removal failed: {removed}")
            if veth_created:
                current = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if container_name not in current:
                    current = asyncio.run(mikrotik_list_veth_interfaces(ctx, name=veth_name))
                if container_name not in current and veth_name in current:
                    removed = asyncio.run(mikrotik_remove_veth_interface(ctx, name=veth_name))
                    assert "removed" in removed.lower(), removed
            if archive_uploaded:
                result = asyncio.run(execute_mikrotik_command(
                    f'/file remove [find where name="{archive_name}"]', ctx
                ))
                assert not result.strip(), result

    def test_07_container_environment_and_mount_lists_survive_recreate(self, mikrotik_container):
        """Verify env-list changes and mounted files persist across container removal and recreation."""
        ctx = _make_ctx()
        package_count = asyncio.run(execute_mikrotik_command(
            '/system/package print count-only where name="container" and disabled=no', ctx
        ))
        if package_count.strip() != "1":
            pytest.skip("RouterOS test image does not have the enabled container package.")
        mode = asyncio.run(execute_mikrotik_command("/system/device-mode print", ctx))
        if not re.search(r"(?im)^\s*container:\s*yes\b", mode):
            pytest.skip("RouterOS container device-mode is disabled in the test image.")

        suffix = uuid.uuid4().hex[:10]
        env_list = f"MCPENV{suffix}"
        mount_list = f"MCPMOUNT{suffix}"
        source_dir = f"mcp-persist-{suffix}"
        veth_name = f"mcp-env-{suffix}"
        container_names = [f"mcp-env-{suffix}-a", f"mcp-env-{suffix}-b"]
        directory_created = False
        env_created = False
        mount_created = False
        veth_created = False
        created_containers = []
        try:
            env_result = asyncio.run(mikrotik_create_container_env(
                ctx, list_name=env_list, key="APP_MODE", env_value="phase-one"
            ))
            assert "added" in env_result.lower(), env_result
            assert "phase-one" not in env_result
            env_created = True

            envs = asyncio.run(mikrotik_list_container_envs(ctx, list_name=env_list))
            assert "APP_MODE" in envs and "phase-one" not in envs

            directory_result = asyncio.run(execute_mikrotik_command(
                f'/file add name="{source_dir}" type=directory', ctx
            ))
            assert not directory_result.strip(), directory_result
            directory_count = asyncio.run(execute_mikrotik_command(
                f'/file print count-only where name="{source_dir}"', ctx
            ))
            assert directory_count.strip() == "1", directory_count
            directory_created = True

            mount_result = asyncio.run(mikrotik_create_container_mount(
                ctx, list_name=mount_list, src=source_dir, dst="/state", mode="rw"
            ))
            assert "added" in mount_result.lower(), mount_result
            mount_created = True
            mounts = asyncio.run(mikrotik_list_container_mounts(ctx, list_name=mount_list))
            assert source_dir in mounts and "/state" in mounts

            veth_result = asyncio.run(mikrotik_create_veth_interface(
                ctx, name=veth_name, comment="MCP env and mount persistence integration"
            ))
            assert "created" in veth_result.lower(), veth_result
            veth_created = True

            first_name = container_names[0]
            create_first = asyncio.run(mikrotik_create_container(
                ctx,
                name=first_name,
                interfaces=[veth_name],
                remote_image="docker.io/library/busybox:1.36",
                env_lists=[env_list],
                mount_lists=[mount_list],
                start_on_boot=False,
                logging=True,
                cmd="sleep 600",
            ))
            assert "was created" in create_first.lower(), create_first
            created_containers.append(first_name)
            _wait_for_container_state(ctx, first_name, "stopped", timeout_seconds=300)
            started = asyncio.run(mikrotik_start_container(ctx, name=first_name))
            assert "request accepted" in started.lower(), started
            _wait_for_container_state(ctx, first_name, "running", timeout_seconds=300)

            env_value = asyncio.run(mikrotik_run_container_command(
                ctx, name=first_name, command="printenv APP_MODE", timeout_seconds=10
            ))
            assert "phase-one" in env_value, env_value
            write_result = asyncio.run(mikrotik_run_container_command(
                ctx,
                name=first_name,
                command="echo mount-persistence-marker > /state/state.txt",
                timeout_seconds=10,
                no_sh=False,
            ))
            assert "command failed" not in write_result.lower(), write_result

            stopped = asyncio.run(mikrotik_stop_container(ctx, name=first_name))
            assert "request accepted" in stopped.lower(), stopped
            _wait_for_container_state(ctx, first_name, "stopped", timeout_seconds=60)
            removed = asyncio.run(mikrotik_remove_container(ctx, name=first_name))
            assert "removed" in removed.lower(), removed
            created_containers.remove(first_name)

            update = asyncio.run(mikrotik_update_container_env(
                ctx, list_name=env_list, key="APP_MODE", env_value="phase-two"
            ))
            assert "updated" in update.lower() and "phase-two" not in update

            envs = asyncio.run(mikrotik_list_container_envs(ctx, list_name=env_list))
            assert "APP_MODE" in envs and "phase-two" not in envs
            second_name = container_names[1]
            create_second = asyncio.run(mikrotik_create_container(
                ctx,
                name=second_name,
                interfaces=[veth_name],
                remote_image="docker.io/library/busybox:1.36",
                env_lists=[env_list],
                mount_lists=[mount_list],
                start_on_boot=False,
                logging=True,
                cmd="sleep 600",
            ))
            assert "was created" in create_second.lower(), create_second
            created_containers.append(second_name)
            _wait_for_container_state(ctx, second_name, "stopped", timeout_seconds=300)
            started = asyncio.run(mikrotik_start_container(ctx, name=second_name))
            assert "request accepted" in started.lower(), started
            _wait_for_container_state(ctx, second_name, "running", timeout_seconds=300)
            env_value = asyncio.run(mikrotik_run_container_command(
                ctx, name=second_name, command="printenv APP_MODE", timeout_seconds=10
            ))
            assert "phase-two" in env_value, env_value
            persisted = asyncio.run(mikrotik_run_container_command(
                ctx, name=second_name, command="cat /state/state.txt", timeout_seconds=10
            ))
            assert "mount-persistence-marker" in persisted, persisted
            stopped = asyncio.run(mikrotik_stop_container(ctx, name=second_name))
            assert "request accepted" in stopped.lower(), stopped
            _wait_for_container_state(ctx, second_name, "stopped", timeout_seconds=60)
            removed = asyncio.run(mikrotik_remove_container(ctx, name=second_name))
            assert "removed" in removed.lower(), removed
            created_containers.remove(second_name)
        finally:
            for container_name in list(created_containers):
                observed = asyncio.run(mikrotik_list_containers(ctx, name=container_name))
                if re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                    r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
                ):
                    asyncio.run(mikrotik_stop_container(ctx, name=container_name))
                try:
                    _wait_for_container_state(ctx, container_name, "stopped", timeout_seconds=60)
                except Exception as cleanup_error:
                    print(f"Warning: Could not confirm stopped container during cleanup: {cleanup_error}")
                    continue
                asyncio.run(mikrotik_remove_container(ctx, name=container_name))

            if veth_created:
                interfaces = asyncio.run(mikrotik_list_veth_interfaces(ctx, name=veth_name))
                if veth_name in interfaces:
                    asyncio.run(mikrotik_remove_veth_interface(ctx, name=veth_name))
            if mount_created:
                asyncio.run(mikrotik_remove_container_mount(ctx, list_name=mount_list, dst="/state"))
            if env_created:
                asyncio.run(mikrotik_remove_container_env(ctx, list_name=env_list, key="APP_MODE"))
            if directory_created:
                state_file = f"{source_dir}/state.txt"
                file_count = asyncio.run(execute_mikrotik_command(
                    f'/file print count-only where name="{state_file}"', ctx
                ))
                if file_count.strip() == "1":
                    asyncio.run(execute_mikrotik_command(
                        f'/file remove [find where name="{state_file}"]', ctx
                    ))
                asyncio.run(execute_mikrotik_command(
                    f'/file remove [find where name="{source_dir}"]', ctx
                ))

    def test_08_container_save_repull_update_workflow(self, mikrotik_container, tmp_path):
        """Save a RouterOS OCI archive, repull and update the image, then verify it still runs."""
        ctx = _make_ctx()
        package_count = asyncio.run(execute_mikrotik_command(
            '/system/package print count-only where name="container" and disabled=no', ctx
        ))
        if package_count.strip() != "1":
            pytest.skip("RouterOS test image does not have the enabled container package.")
        mode = asyncio.run(execute_mikrotik_command("/system/device-mode print", ctx))
        if not re.search(r"(?im)^\s*container:\s*yes\b", mode):
            pytest.skip("RouterOS container device-mode is disabled in the test image.")

        suffix = uuid.uuid4().hex[:10]
        name = f"mcp-imageops-{suffix}"
        veth_name = f"mcp-imageops-{suffix}"
        archive_name = f"mcp-imageops-{suffix}.tar"
        container_created = False
        veth_created = False
        archive_saved = False
        try:
            veth_result = asyncio.run(mikrotik_create_veth_interface(
                ctx, name=veth_name, comment="MCP image operations integration"
            ))
            assert "created" in veth_result.lower(), veth_result
            veth_created = True

            created = asyncio.run(mikrotik_create_container(
                ctx,
                name=name,
                interfaces=[veth_name],
                remote_image="docker.io/library/busybox:1.36",
                start_on_boot=False,
                logging=True,
                cmd="sleep 600",
            ))
            assert "was created" in created.lower(), created
            container_created = True
            _wait_for_container_state(ctx, name, "stopped", timeout_seconds=300)

            started = asyncio.run(mikrotik_start_container(ctx, name=name))
            assert "request accepted" in started.lower(), started
            _wait_for_container_state(ctx, name, "running", timeout_seconds=300)
            command_result = asyncio.run(mikrotik_run_container_command(
                ctx, name=name, command="echo image-ops-before", timeout_seconds=10
            ))
            assert "image-ops-before" in command_result, command_result

            stopped = asyncio.run(mikrotik_stop_container(ctx, name=name))
            assert "request accepted" in stopped.lower(), stopped
            _wait_for_container_state(ctx, name, "stopped", timeout_seconds=60)

            saved = asyncio.run(mikrotik_save_container_image(
                ctx,
                name=name,
                file=archive_name,
                image_name="localhost/mcp-imageops:integration",
                commit_changes=True,
            ))
            assert f"saved to '{archive_name}'" in saved.lower(), saved
            archive_saved = True
            downloaded = asyncio.run(mikrotik_download_file(ctx, filename=archive_name))
            prefix = "FILE_CONTENT_BASE64:"
            assert downloaded.startswith(prefix), downloaded[:100]
            archive_bytes = base64.b64decode(downloaded[len(prefix):], validate=True)
            (tmp_path / archive_name).write_bytes(archive_bytes)
            with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:*") as archive:
                archive_members = archive.getmembers()
            assert archive_bytes and archive_members, "RouterOS save produced an empty archive."
            if not any(member.name in {"index.json", "manifest.json"} for member in archive_members):
                print(
                    "RouterOS save archive did not expose a standard OCI/Docker manifest: "
                    f"{[(member.name, member.size) for member in archive_members]}"
                )

            repull = asyncio.run(mikrotik_repull_container(ctx, name=name))
            assert "request accepted" in repull.lower(), repull
            _wait_for_image_operation(ctx, name)

            update = asyncio.run(mikrotik_update_container_image(ctx, name=name))
            assert "request accepted" in update.lower(), update
            _wait_for_image_operation(ctx, name)

            started = asyncio.run(mikrotik_start_container(ctx, name=name))
            assert "request accepted" in started.lower(), started
            _wait_for_container_state(ctx, name, "running", timeout_seconds=300)
            command_result = asyncio.run(mikrotik_run_container_command(
                ctx, name=name, command="echo image-ops-after", timeout_seconds=10
            ))
            assert "image-ops-after" in command_result, command_result
            stopped = asyncio.run(mikrotik_stop_container(ctx, name=name))
            assert "request accepted" in stopped.lower(), stopped
            _wait_for_container_state(ctx, name, "stopped", timeout_seconds=60)
            removed = asyncio.run(mikrotik_remove_container(ctx, name=name))
            assert "removed" in removed.lower(), removed
            container_created = False
        finally:
            if container_created:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=name))
                if re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                    r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
                ):
                    asyncio.run(mikrotik_stop_container(ctx, name=name))
                try:
                    _wait_for_container_state(ctx, name, "stopped", timeout_seconds=60)
                except Exception as cleanup_error:
                    print(f"Warning: Could not confirm stopped container during cleanup: {cleanup_error}")
                else:
                    asyncio.run(mikrotik_remove_container(ctx, name=name))
            if archive_saved:
                archive_count = asyncio.run(execute_mikrotik_command(
                    f'/file print count-only where name="{archive_name}"', ctx
                ))
                if archive_count.strip() == "1":
                    asyncio.run(execute_mikrotik_command(
                        f'/file remove [find where name="{archive_name}"]', ctx
                    ))
            if veth_created:
                current = asyncio.run(mikrotik_list_veth_interfaces(ctx, name=veth_name))
                if veth_name in current:
                    asyncio.run(mikrotik_remove_veth_interface(ctx, name=veth_name))

    def test_09_container_command_timeout_is_enforced(self, mikrotik_container):
        """Confirm RouterOS stops waiting for a one-shot command at its configured timeout."""
        ctx = _make_ctx()
        package_count = asyncio.run(execute_mikrotik_command(
            '/system/package print count-only where name="container" and disabled=no', ctx
        ))
        if package_count.strip() != "1":
            pytest.skip("RouterOS test image does not have the enabled container package.")
        mode = asyncio.run(execute_mikrotik_command("/system/device-mode print", ctx))
        if not re.search(r"(?im)^\s*container:\s*yes\b", mode):
            pytest.skip("RouterOS container device-mode is disabled in the test image.")

        suffix = uuid.uuid4().hex[:10]
        name = f"mcp-timeout-{suffix}"
        veth_name = f"mcp-timeout-{suffix}"
        container_created = False
        veth_created = False
        try:
            veth_result = asyncio.run(mikrotik_create_veth_interface(
                ctx, name=veth_name, comment="MCP bounded command timeout integration"
            ))
            assert "created" in veth_result.lower(), veth_result
            veth_created = True

            created = asyncio.run(mikrotik_create_container(
                ctx,
                name=name,
                interfaces=[veth_name],
                remote_image="docker.io/library/busybox:1.36",
                start_on_boot=False,
                logging=True,
                cmd="sleep 600",
            ))
            assert "was created" in created.lower(), created
            container_created = True
            _wait_for_container_state(ctx, name, "stopped", timeout_seconds=300)
            started = asyncio.run(mikrotik_start_container(ctx, name=name))
            assert "request accepted" in started.lower(), started
            _wait_for_container_state(ctx, name, "running", timeout_seconds=300)

            started_at = time.monotonic()
            timeout_result = asyncio.run(mikrotik_run_container_command(
                ctx, name=name, command="sleep 30", timeout_seconds=2
            ))
            elapsed = time.monotonic() - started_at
            assert elapsed < 15, f"2-second RouterOS command timeout took {elapsed:.1f}s: {timeout_result}"
            assert "terminated before normal completion" in timeout_result.lower(), timeout_result
            assert "signal 9" in timeout_result.lower(), timeout_result

            follow_up = asyncio.run(mikrotik_run_container_command(
                ctx, name=name, command="echo timeout-still-running", timeout_seconds=10
            ))
            assert "timeout-still-running" in follow_up, follow_up
        finally:
            if container_created:
                observed = asyncio.run(mikrotik_list_containers(ctx, name=name))
                if re.search(r"(?i)status=(?:running|healthy)", observed) or re.search(
                    r"(?m)^\s*\d+\s+[RCH](?:\s|$)", observed
                ):
                    asyncio.run(mikrotik_stop_container(ctx, name=name))
                try:
                    _wait_for_container_state(ctx, name, "stopped", timeout_seconds=60)
                except Exception as cleanup_error:
                    print(f"Warning: Could not confirm stopped container during cleanup: {cleanup_error}")
                else:
                    asyncio.run(mikrotik_remove_container(ctx, name=name))
            if veth_created:
                current = asyncio.run(mikrotik_list_veth_interfaces(ctx, name=veth_name))
                if veth_name in current:
                    asyncio.run(mikrotik_remove_veth_interface(ctx, name=veth_name))
