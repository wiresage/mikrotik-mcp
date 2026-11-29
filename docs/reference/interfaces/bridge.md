# Bridge VLAN Management

Every write is confirmed on the device before success is reported. A refusal
(for example `not enough permissions (9)` from a read-only account) or an entry
that does not exist comes back as a failure.

`vlan_ids` is a VLAN ID, a range, or a comma list of either, and it has to match
the stored value exactly: an entry holding `20,30` is found by `"20,30"`, not by
`"20"`.

## `list_bridges`
Lists bridge interfaces and their STP/RSTP and VLAN filtering settings.
- Parameters:
  - `name_filter` (optional): Filter by bridge name
- Example:
  ```
  list_bridges(name_filter="bridge1")
  ```

## `update_bridge`
Updates STP/RSTP, VLAN filtering and snooping settings on an existing bridge.
- Parameters:
  - `name` (required): Bridge name
  - `protocol_mode` (optional): `none`, `stp`, `rstp`, or `mstp`
  - `priority` (optional): Hex or decimal bridge priority (e.g. `"0x1000"`, `"4096"`)
  - `vlan_filtering` (optional): Enable VLAN filtering (yes/no)
  - `igmp_snooping` (optional): Enable IGMP snooping (yes/no)
  - `dhcp_snooping` (optional): Enable DHCP snooping (yes/no)
  - `fast_forward` (optional): Enable fast-forward (yes/no)
  - `forward_delay` (optional): STP forward delay (e.g. `"15s"`)
  - `max_message_age` (optional): STP max message age (e.g. `"20s"`)
  - `port_cost_mode` (optional): `short` or `long`
  - `comment` (optional): Description
  - `disabled` (optional): Disable bridge (yes/no)
- Example:
  ```
  update_bridge(name="bridge1", protocol_mode="rstp", priority="0x1000")
  ```

## `list_bridge_vlans`
Lists bridge VLAN table entries (tagged/untagged port membership per VLAN).
- Parameters:
  - `bridge_filter` (optional): Filter by bridge name
  - `vlan_ids_filter` (optional): Filter by VLAN IDs
  - `dynamic_only` (optional): Show only dynamic entries
- Example:
  ```
  list_bridge_vlans(bridge_filter="bridge1")
  ```

## `add_bridge_vlan`
Adds an entry to the bridge VLAN table.
- Parameters:
  - `bridge` (required): Bridge name
  - `vlan_ids` (required): VLAN ID, comma list, or range (e.g. "10", "10,20", "100-199")
  - `tagged` (optional): Comma-separated ports carrying these VLANs tagged
  - `untagged` (optional): Comma-separated ports carrying these VLANs untagged
  - `comment` (optional): Description
  - `disabled` (optional): Disable entry
- Example:
  ```
  add_bridge_vlan(bridge="bridge1", vlan_ids="10", tagged="ether1,ether2", untagged="ether3")
  ```

## `update_bridge_vlan`
Updates an existing bridge VLAN table entry.
- Parameters:
  - `bridge` (required): Bridge name
  - `vlan_ids` (required): Current VLAN IDs (must match the stored value exactly)
  - `new_vlan_ids` (optional): New VLAN IDs
  - `tagged` (optional): New tagged port list (pass "" to clear)
  - `untagged` (optional): New untagged port list (pass "" to clear)
  - `comment` (optional): New description
  - `disabled` (optional): Enable/disable entry
- Example:
  ```
  update_bridge_vlan(bridge="bridge1", vlan_ids="10", tagged="ether1,ether2,ether4")
  ```

## `remove_bridge_vlan`
Removes an entry from the bridge VLAN table.
- Parameters:
  - `bridge` (required): Bridge name
  - `vlan_ids` (required): VLAN IDs (must match the stored value exactly)
- Example:
  ```
  remove_bridge_vlan(bridge="bridge1", vlan_ids="10")
  ```

## `list_bridge_ports`
Lists bridge ports, including each port's PVID.
- Parameters:
  - `bridge_filter` (optional): Filter by bridge name
  - `interface_filter` (optional): Filter by interface name
- Example:
  ```
  list_bridge_ports(bridge_filter="bridge1")
  ```

## `update_bridge_port`
Updates per-port VLAN, STP/RSTP and DHCP snooping settings on a bridge port.
- Parameters:
  - `interface` (required): Port's interface name
  - `pvid` (optional): VLAN ID for untagged ingress traffic (1-4094)
  - `frame_types` (optional): admit-all, admit-only-untagged-and-priority-tagged, or admit-only-vlan-tagged
  - `ingress_filtering` (optional): Drop frames for VLANs the port is not a member of
  - `path_cost` (optional): External STP/RSTP path cost (1-200000000)
  - `internal_path_cost` (optional): Path cost inside an MSTP region, used only with `protocol-mode=mstp` (1-200000000)
  - `edge` (optional): Edge port mode (`auto`, `no`, `no-discover`, `yes`, `yes-discover`)
  - `point_to_point` (optional): Point-to-point link mode (`auto`, `no`, `yes`)
  - `restricted_tcn` (optional): Ignore received topology change notifications (yes/no)
  - `bpdu_guard` (optional): Disable port if BPDU is received (yes/no)
  - `trusted` (optional): Trust this port for DHCP snooping (DHCP server messages received here are forwarded); only acts when the bridge has `dhcp-snooping=yes` (yes/no)
- Example:
  ```
  update_bridge_port(interface="ether3", pvid=10, frame_types="admit-only-untagged-and-priority-tagged")
  ```
