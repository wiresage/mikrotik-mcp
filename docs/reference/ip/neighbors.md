# Neighbor Management

Tools for the ARP table, IPv6 neighbors, and the neighbors RouterOS discovers with MNDP, CDP and LLDP, and the settings that control that discovery.

## `list_arp_entries`
Lists raw detailed IPv4 ARP entries.
- Parameters:
  - `address_filter` (optional): Filter IP address
  - `mac_filter` (optional): Filter MAC address
  - `interface_filter` (optional): Filter interface
  - `status_filter` (optional): Filter neighbor status
- Notes:
  - Address and MAC filters use substring matching; interface and status use exact matching.
- Example:
  ```
  list_arp_entries(interface_filter="bridge", status_filter="reachable")
  ```

## `list_ipv6_neighbors`
Lists raw detailed IPv6 Neighbor Discovery entries.
- Parameters:
  - `address_filter` (optional): Filter IPv6 address
  - `mac_filter` (optional): Filter MAC address
  - `interface_filter` (optional): Filter interface
  - `status_filter` (optional): Filter neighbor status
- Notes:
  - Address and MAC filters use substring matching; interface and status use exact matching.
- Example:
  ```
  list_ipv6_neighbors(address_filter="fe80", interface_filter="bridge")
  ```

## `list_discovered_neighbors`
Lists the neighbors found by MNDP, CDP and LLDP (`/ip neighbor`), one entry per device and interface.
- Parameters:
  - `interface_filter` (optional): Interface the neighbor was seen on
  - `identity_filter` (optional): Part of the neighbor's identity
  - `mac_filter` (optional): Part of the neighbor's MAC address, in either case
  - `protocol_filter` (optional): `cdp`, `lldp` or `mndp`
  - `device` (optional): Device title
- Notes:
  - The interface name is matched exactly. Identity and MAC address match any part of the value; the identity is case-sensitive and is matched as typed (`R1(lab).x` finds that identity, not a pattern).
  - The MAC filter is turned into upper case, the way RouterOS prints and matches it.
  - A router with nothing to list answers "No discovered neighbors found". A router that refuses (for example for lack of permissions) is reported as a failure.
- Example:
  ```
  list_discovered_neighbors(interface_filter="ether2", protocol_filter="mndp")
  ```

## `get_discovered_neighbor`
Retrieves everything RouterOS knows about one discovered neighbor.
- Parameters:
  - `identifier` (required): MAC address (either case), identity (exact), internal id (`*1F`) or position in `list_discovered_neighbors`
  - `device` (optional): Device title
- Notes:
  - A number is first read as a position; if the list has no such position it is looked up as an identity, so a device called `12345` can be found.
- Example:
  ```
  get_discovered_neighbor(identifier="CC:2D:E0:2B:F2:96")
  ```

## `get_neighbor_discovery_settings`
Shows `/ip neighbor discovery-settings`: the interface list discovery runs on, the interval, the protocols, the mode and LLDP-MED.
- Parameters:
  - `device` (optional): Device title
- Notes:
  - RouterOS prints the protocols one per line.
- Example:
  ```
  get_neighbor_discovery_settings()
  ```

## `update_neighbor_discovery_settings`
Changes the neighbor discovery settings. Only the arguments given are changed, and each one is read back from the router before the tool says it worked.
- Parameters:
  - `discover_interface_list` (optional): Interface list discovery runs on: `all`, `none`, `static`, `dynamic` or the name of a list (a name with spaces is fine)
  - `protocol` (optional): Comma-separated `cdp`, `lldp`, `mndp`, in any case and order. An empty string turns every protocol off
  - `mode` (optional): `tx-and-rx`, `rx-only` or `tx-only`
  - `discover_interval` (optional): Time between announcements, `5s` to `9h6m7s` (`30s`, `1m`, `00:00:45`); a bare number is seconds
  - `lldp_med` (optional): Turn LLDP-MED on or off
  - `device` (optional): Device title
- Notes:
  - Discovery on an interface lets anything on that link learn the router's identity, model and RouterOS version. Limit `discover_interface_list` to your internal interfaces (for example a `LAN` list) rather than `all`.
  - A list that does not exist, an unknown protocol or an interval outside RouterOS's limits is refused and nothing changes.
  - The other settings of that menu (`lldp-*`, `dying-gasp`, `add-dns-entries`) are not exposed.
- Example:
  ```
  update_neighbor_discovery_settings(discover_interface_list="LAN", protocol="mndp,lldp", discover_interval="1m")
  ```
