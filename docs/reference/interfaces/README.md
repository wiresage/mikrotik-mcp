# Interfaces

`/interface`: the tools that work on any interface type, plus VLAN, veth, bridge, WireGuard, Wi-Fi/wireless, CAPsMAN and PoE.
Source: [`src/mcp_mikrotik/scope/interfaces/`](../../../src/mcp_mikrotik/scope/interfaces/).

| Module | What it covers | Reference |
|---|---|---|
| `generic` | List, get, enable and disable an interface of any type; monitor its traffic and Ethernet link | [Interfaces](generic.md) |
| `vlan` | VLAN interfaces (`/interface vlan`) | [VLAN](vlan.md) |
| `veth` | Virtual Ethernet interfaces used by containers (`/interface/veth`) | [VETH](veth.md) |
| `bridge` | Bridge VLAN table and bridge-port PVID (`/interface bridge vlan`, `/interface bridge port`) | [Bridge](bridge.md) |
| `wireguard` | WireGuard interfaces and peers | [WireGuard](wireguard.md) |
| `wireless` | Wi-Fi and wireless interfaces, security profiles and access lists | [Wireless](wireless.md) |
| `capsman` | RouterOS 7 Wi-Fi CAPsMAN: the controller, configuration profiles, provisioning rules and the CAP side (`/interface wifi capsman`, `configuration`, `provisioning`, `cap`) | [CAPsMAN](capsman.md) |
| `poe` | Power over Ethernet monitoring | [PoE](poe.md) |
