### Firewall Filter Rules Management

#### `create_filter_rule`
Creates a firewall filter rule on MikroTik device.
- Parameters:
  - `chain` (required): Chain type ("input", "forward", "output")
  - `action` (required): Action type
  - `jump_target` (optional): Chain to jump to; required with `action="jump"`, refused with any other action
  - `reject_with` (optional): How a reject answers: `icmp-network-unreachable`, `icmp-host-unreachable`,
    `icmp-port-unreachable`, `icmp-protocol-unreachable`, `icmp-net-prohibited`, `icmp-host-prohibited`,
    `icmp-admin-prohibited` or `tcp-reset`; refused with any action other than `reject`
  - `src_address` (optional): Source address
  - `dst_address` (optional): Destination address
  - `src_port` (optional): Source port
  - `dst_port` (optional): Destination port
  - `protocol` (optional): Protocol
  - `in_interface` (optional): Input interface
  - `out_interface` (optional): Output interface
  - `in_interface_list` (optional): Input interface list
  - `out_interface_list` (optional): Output interface list
  - `connection_state` (optional): Connection state
  - `connection_nat_state` (optional): Connection NAT state
  - `src_address_list` (optional): Source address list
  - `dst_address_list` (optional): Destination address list
  - `limit` (optional): Rate limit
  - `tcp_flags` (optional): TCP flags
  - `comment` (optional): Description
  - `disabled` (optional): Disable rule
  - `log` (optional): Enable logging
  - `log_prefix` (optional): Log prefix
  - `place_before` (optional): Rule placement
- Example:
  ```
  create_filter_rule(chain="input", action="accept", protocol="tcp", dst_port="22", src_address="192.168.1.0/24")
  ```

#### `list_filter_rules`
Lists firewall filter rules on MikroTik device.
- Parameters:
  - `chain_filter` (optional): Filter by chain
  - `action_filter` (optional): Filter by action
  - `src_address_filter` (optional): Filter by source address
  - `dst_address_filter` (optional): Filter by destination address
  - `protocol_filter` (optional): Filter by protocol
  - `interface_filter` (optional): Filter by interface
  - `disabled_only` (optional): Show only disabled rules
  - `invalid_only` (optional): Show only invalid rules
  - `dynamic_only` (optional): Show only dynamic rules
- Example:
  ```
  list_filter_rules(chain_filter="input")
  ```

#### `get_filter_rule`
Gets detailed information about a specific firewall filter rule.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  get_filter_rule(rule_id="*1")
  ```

#### `update_filter_rule`
Updates an existing firewall filter rule.
- Parameters:
  - `rule_id` (required): Rule ID
  - All parameters from `create_filter_rule` except `place_before` (optional); use `move_filter_rule` to change the position
  - `jump_target` cannot be cleared (a jump rule always has a target): change `action` to stop jumping
  - `reject_with` cannot be cleared: change `action` to stop rejecting. A rule whose action is not `reject` does not keep it, and the update is reported as failed
- Example:
  ```
  update_filter_rule(rule_id="*1", comment="Updated rule")
  ```

#### `remove_filter_rule`
Removes a firewall filter rule from MikroTik device.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  remove_filter_rule(rule_id="*1")
  ```

#### `move_filter_rule`
Moves a firewall filter rule to a different position.
- Parameters:
  - `rule_id` (required): Rule ID
  - `destination` (required): New position
- Example:
  ```
  move_filter_rule(rule_id="*1", destination=0)
  ```

#### `enable_filter_rule`
Enables a firewall filter rule.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  enable_filter_rule(rule_id="*1")
  ```

#### `disable_filter_rule`
Disables a firewall filter rule.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  disable_filter_rule(rule_id="*1")
  ```

#### `create_basic_firewall_setup`
Creates a basic firewall setup with common security rules.
- Parameters: None
- Example:
  ```
  create_basic_firewall_setup()
  ```

