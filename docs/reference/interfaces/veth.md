# Virtual Ethernet interfaces

Manage `/interface/veth` interfaces that connect RouterOS containers to RouterOS networking.

| Tool | Purpose |
|---|---|
| `list_veth_interfaces` | Lists all veths or reads one exact interface name. |
| `create_veth_interface` | Creates a veth with optional IPv4/IPv6 addresses, gateways, DHCP, MAC addresses and comment. |
| `update_veth_interface` | Updates veth settings by exact name, with an optional rename and comment. |
| `remove_veth_interface` | Removes a veth only when it is unused by containers and bridge ports. |

Example static dual-stack veth:

```text
create_veth_interface(
    name="veth-app",
    addresses=["172.17.0.2/24", "2001:db8:17::2/64"],
    gateway="172.17.0.1",
    gateway6="2001:db8:17::1",
)
```

RouterOS applies the configured address, gateways and DHCP lease inside the container. Configure the router's own address on the veth or its bridge separately with the IPv4/IPv6 address tools; configure bridge membership and NAT/filter rules separately. A veth runs only while a container using it is running.

`dhcp=true` cannot be combined with static `addresses`. Static addresses must include their prefix. IPv4 and IPv6 gateways must match an address family configured on the veth when addresses are supplied.

Removal checks for a matching `/container` interface reference and bridge port before changing the router. Remove those references first. The tools do not automatically create bridges, router addresses, routes or firewall rules.

## RouterOS references

- [RouterOS 7.25 VETH CLI reference](https://manual.mikrotik.com/docs/7.25/cli-reference/interface/veth/)
- [RouterOS 7.25 Container networking examples](https://manual.mikrotik.com/docs/7.25/containers/)
