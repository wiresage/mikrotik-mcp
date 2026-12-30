# NAT Rules Management

## `create_nat_rule`
Creates a NAT rule on MikroTik device.
- Parameters:
  - `chain` (required): Chain type ("srcnat" or "dstnat")
  - `action` (required): Action type
  - `jump_target` (optional): Chain to jump to; required with `action="jump"`, refused with any other action
  - `src_address` (optional): Source address
  - `dst_address` (optional): Destination address
  - `src_port` (optional): Source port
  - `dst_port` (optional): Destination port
  - `protocol` (optional): Protocol
  - `in_interface` (optional): Input interface
  - `out_interface` (optional): Output interface
  - `to_addresses` (optional): Translation addresses
  - `to_ports` (optional): Translation ports
  - `comment` (optional): Description
  - `disabled` (optional): Disable rule
  - `log` (optional): Enable logging
  - `log_prefix` (optional): Log prefix
  - `place_before` (optional): Rule placement
- Example:
  ```
  create_nat_rule(chain="srcnat", action="masquerade", out_interface="ether1")
  ```

## `list_nat_rules`
Lists NAT rules on MikroTik device.
- Parameters:
  - `chain_filter` (optional): Filter by chain
  - `action_filter` (optional): Filter by action
  - `src_address_filter` (optional): Filter by source address
  - `dst_address_filter` (optional): Filter by destination address
  - `protocol_filter` (optional): Filter by protocol
  - `interface_filter` (optional): Filter by interface
  - `disabled_only` (optional): Show only disabled rules
  - `invalid_only` (optional): Show only invalid rules
  - `stats` (optional): Include cumulative packet and byte counters (`BYTES`, `PACKETS`)
- Example:
  ```
  list_nat_rules(chain_filter="srcnat")
  ```

## `get_nat_rule`
Gets detailed information about a specific NAT rule.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  get_nat_rule(rule_id="*1")
  ```

## `update_nat_rule`
Updates an existing NAT rule.
- Parameters:
  - `rule_id` (required): Rule ID
  - All parameters from `create_nat_rule` except `place_before` (optional); use `move_nat_rule` to change the position
  - `jump_target` cannot be cleared (a jump rule always has a target): change `action` to stop jumping
- Example:
  ```
  update_nat_rule(rule_id="*1", comment="Updated NAT rule")
  ```

## `remove_nat_rule`
Removes a NAT rule from MikroTik device.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  remove_nat_rule(rule_id="*1")
  ```

## `move_nat_rule`
Moves a NAT rule to a different position.
- Parameters:
  - `rule_id` (required): Rule ID
  - `destination` (required): New position
- Example:
  ```
  move_nat_rule(rule_id="*1", destination=0)
  ```

## `enable_nat_rule`
Enables a NAT rule.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  enable_nat_rule(rule_id="*1")
  ```

## `disable_nat_rule`
Disables a NAT rule.
- Parameters:
  - `rule_id` (required): Rule ID
- Example:
  ```
  disable_nat_rule(rule_id="*1")
  ```
