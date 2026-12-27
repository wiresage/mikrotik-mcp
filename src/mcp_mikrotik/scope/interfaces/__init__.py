"""/interface: the type-agnostic interface tools plus VLAN, bridge, WireGuard, Wi-Fi/wireless, CAPsMAN and PoE."""

from . import (  # noqa: F401
    bridge,
    capsman,
    generic,
    poe,
    vlan,
    veth,
    wireguard,
    wireless,
)
