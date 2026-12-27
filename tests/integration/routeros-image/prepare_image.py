"""Build and provision the local RouterOS 7.25.3 container test image."""

from __future__ import annotations

import io
import os
import re
import socket
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

import docker
import paramiko


ROOT = Path(__file__).resolve().parents[3]
CONTEXT = Path(__file__).resolve().parent
BOOTSTRAP_IMAGE = "mikrotik-mcp/routeros:7.25.3-container-bootstrap"
PASSWORD = "mikrotik123"
ENTRYPOINT = [
    "/bin/bash",
    "-c",
    "ip link add eth1 type dummy && ip addr add 10.99.0.2/24 dev eth1 && ip link set eth1 up; "
    "exec /routeros_source/entrypoint.sh",
]


def _ssh_banner(host: str, port: int, timeout: float = 5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            return sock.recv(64).startswith(b"SSH-")
    except OSError:
        return False


def _wait_for_ssh(host: str, port: int, *, timeout: int = 600) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _ssh_banner(host, port):
            return
        time.sleep(3)
    raise TimeoutError(f"RouterOS SSH did not become ready at {host}:{port} within {timeout}s")


def _connect(host: str, port: int, password: str, *, timeout: int = 10) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        host,
        port=port,
        username="admin",
        password=password,
        timeout=timeout,
        banner_timeout=timeout,
        auth_timeout=timeout,
        look_for_keys=False,
        allow_agent=False,
    )
    return client


def _run(client: paramiko.SSHClient, command: str) -> str:
    _stdin, stdout, stderr = client.exec_command(command, timeout=30)
    result = (stdout.read() + stderr.read()).decode(errors="replace").strip()
    if result:
        print(result)
    return result


def _request_container_device_mode(client: paramiko.SSHClient) -> str:
    """Queue the physical-confirmation change without waiting on its countdown channel."""
    channel = client.get_transport().open_session(timeout=10)
    channel.exec_command("/system/device-mode/update container=yes")
    deadline = time.monotonic() + 4
    output = bytearray()
    while time.monotonic() < deadline:
        while channel.recv_ready():
            output.extend(channel.recv(4096))
        if channel.exit_status_ready():
            break
        time.sleep(0.2)
    channel.close()
    response = output.decode(errors="replace").strip()
    if "failure:" in response.lower() or "bad command" in response.lower():
        raise RuntimeError(f"RouterOS refused container device-mode update: {response}")
    return response


def _install_package(host: str, port: int, package: Path) -> None:
    try:
        client = _connect(host, port, "")
        _stdin, stdout, stderr = client.exec_command(f"/user set 0 password={PASSWORD}", timeout=30)
        response = (stdout.read() + stderr.read()).decode(errors="replace").strip()
        client.close()
        if response:
            raise RuntimeError(f"RouterOS refused initial password setup: {response}")
        print("Set the RouterOS test password from its factory-empty state.")
    except paramiko.AuthenticationException:
        client = _connect(host, port, PASSWORD)
        client.close()

    client = _connect(host, port, PASSWORD)
    sftp = client.open_sftp()
    sftp.put(str(package), "/container-7.25.3.auto.npk")
    sftp.close()
    client.close()
    print("Uploaded container-7.25.3.auto.npk; waiting for RouterOS package installation and reboot.")

    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        try:
            client = _connect(host, port, PASSWORD, timeout=5)
            result = _run(client, '/system/package print detail where name="container"')
            client.close()
            if "container" in result and re.search(r'\bversion="?7\.25\.3"?', result) and "disabled=yes" not in result:
                cleanup = _connect(host, port, PASSWORD, timeout=5)
                package_file = "/file print count-only where name=\"container-7.25.3.auto.npk\""
                package_file_count = _run(cleanup, package_file)
                if package_file_count.strip() == "1":
                    _run(cleanup, '/file remove [find where name="container-7.25.3.auto.npk"]')
                    remaining = _run(cleanup, package_file)
                    if remaining.strip() != "0":
                        cleanup.close()
                        raise RuntimeError("Could not remove the package installer from RouterOS storage")
                cleanup.close()
                return
        except (OSError, paramiko.SSHException):
            pass
        time.sleep(5)
    raise TimeoutError("RouterOS did not report the installed container package within 600s")


def _copy_package_from_image(container: docker.models.containers.Container, destination: Path) -> None:
    archive, _stat = container.get_archive("/routeros_source/container-7.25.3.npk")
    payload = b"".join(archive)
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as package_tar:
        member = package_tar.extractfile("container-7.25.3.npk")
        if member is None:
            raise RuntimeError("The bootstrap image does not contain the expected package artifact")
        destination.write_bytes(member.read())


def main() -> None:
    subprocess.run(
        [
            "docker", "build", "--pull", "-f", str(CONTEXT / "Dockerfile"),
            "-t", BOOTSTRAP_IMAGE, str(CONTEXT),
        ],
        check=True,
        cwd=ROOT,
    )

    client = docker.from_env()
    run_kwargs = {
        "image": BOOTSTRAP_IMAGE,
        "detach": True,
        "privileged": True,
        "cap_add": ["NET_ADMIN", "NET_RAW"],
        "ports": {"22/tcp": None},
        "entrypoint": ENTRYPOINT,
        "remove": False,
    }
    if os.name != "nt" and Path("/dev/net/tun").exists():
        run_kwargs["devices"] = ["/dev/net/tun:/dev/net/tun"]

    container = None
    port = 0
    for attempt in range(1, 4):
        candidate = client.containers.run(**run_kwargs)
        candidate.reload()
        candidate_port = int(candidate.attrs["NetworkSettings"]["Ports"]["22/tcp"][0]["HostPort"])
        try:
            _wait_for_ssh("127.0.0.1", candidate_port, timeout=120)
            container = candidate
            port = candidate_port
            break
        except TimeoutError as error:
            print(f"RouterOS did not boot over SSH (attempt {attempt} of 3): {error}")
            print(candidate.logs(tail=20).decode(errors="replace"))
            candidate.remove(force=True)
    if container is None:
        raise RuntimeError("RouterOS 7.25.3 failed to boot over SSH in three attempts")

    try:
        host = "127.0.0.1"
        with tempfile.TemporaryDirectory(prefix="routeros-7.25.3-") as temporary:
            package = Path(temporary) / "container-7.25.3.npk"
            _copy_package_from_image(container, package)
            _install_package(host, port, package)

        client_ssh = _connect(host, port, PASSWORD)
        mode_result = _run(client_ssh, "/system/device-mode print")
        if not ("container: yes" in mode_result.lower() or "container=yes" in mode_result.lower()):
            update_result = _request_container_device_mode(client_ssh)
            if update_result:
                print(update_result)
        client_ssh.close()

        print("Powering off and starting the CHR VM to confirm device-mode, as required for virtual devices.")
        container.stop(timeout=20)
        time.sleep(5)
        container.start()
        container.reload()
        port = int(container.attrs["NetworkSettings"]["Ports"]["22/tcp"][0]["HostPort"])
        _wait_for_ssh(host, port)
        client_ssh = _connect(host, port, PASSWORD)
        mode_result = _run(client_ssh, "/system/device-mode print")
        package_result = _run(client_ssh, '/system/package print detail where name="container"')
        client_ssh.close()
        if "container: yes" not in mode_result.lower() and "container=yes" not in mode_result.lower():
            raise RuntimeError(f"Container device-mode is not enabled after the VM power cycle: {mode_result}")
        if "container" not in package_result or not re.search(r'\bversion="?7\.25\.3"?', package_result):
            raise RuntimeError(f"RouterOS package verification failed: {package_result}")

        container.pause()
        committed = container.commit(repository="mikrotik-mcp/routeros", tag="7.25.3-container")
        print(f"Prepared image: {committed.tags}")
    finally:
        try:
            container.stop(timeout=10)
        finally:
            container.remove(force=True)
        client.close()


if __name__ == "__main__":
    main()
