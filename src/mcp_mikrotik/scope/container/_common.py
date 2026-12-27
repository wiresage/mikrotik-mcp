"""Validation and selectors shared by the container resource menus."""

import re

from .._shared.quoting import ros_quoted

_LIST_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$")
_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_PATH_RE = re.compile(r"^[A-Za-z0-9_./-]{1,255}$")


def valid_list(value: str) -> bool:
    return bool(_LIST_RE.fullmatch(value))


def valid_key(value: str) -> bool:
    return bool(_KEY_RE.fullmatch(value))


def valid_path(value: str) -> bool:
    return bool(_PATH_RE.fullmatch(value)) and ".." not in value.split("/")


def valid_container_path(value: str) -> bool:
    return value.startswith("/") and valid_path(value)


def quote(value: str) -> str:
    return f'"{ros_quoted(value)}"'


def env_where(list_name: str, key: str) -> str:
    return f"list={quote(list_name)} and key={quote(key)}"


def mount_where(list_name: str, dst: str) -> str:
    return f"list={quote(list_name)} and dst={quote(dst)}"
