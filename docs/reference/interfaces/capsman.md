# CAPsMAN

CAPsMAN lets one router (the controller) configure the Wi-Fi of several MikroTik access points (CAPs). These
tools manage the CAPsMAN of the RouterOS 7 Wi-Fi package, `/interface wifi`, on RouterOS 7.13 and later:

- the controller: `/interface wifi capsman`, the configuration profiles in `/interface wifi configuration`, the
  provisioning rules in `/interface wifi provisioning`, and the access points that registered, in
  `/interface wifi capsman remote-cap`;
- the access point: `/interface wifi cap`.

The legacy CAPsMAN of the `wireless` package (`/caps-man`, RouterOS 6 and older boards) and the `wifiwave2` menu
of RouterOS 7.12 and earlier are not supported. On a router without `/interface wifi` every tool here answers with
an error and changes nothing.

Every change is read back from the router before the tool reports success. These tools never take or print a
passphrase: it lives in a security profile (see [Wireless](wireless.md#security-profiles-routeros-7)), and RouterOS
does not show it in a printed configuration either.

## A controller in four steps

```
create_wireless_security_profile(name="sec-home", authentication_types=["wpa2-psk", "wpa3-psk"], passphrase="...")
create_wifi_configuration(name="cfg-home", ssid="Home", country="Netherlands", security="sec-home", datapath_bridge="bridge1")
create_wifi_provisioning_rule(action="create-dynamic-enabled", master_configuration="cfg-home", supported_bands=["5ghz-ax"])
set_wifi_capsman(enabled=True, interfaces=["bridge1"], ca_certificate="auto", certificate="auto")
```

Then, on each access point:

```
set_wifi_cap(enabled=True, discovery_interfaces=["bridge1"])
update_wireless_interface(name="wifi1", configuration_manager="capsman-or-local")
update_wireless_interface(name="wifi2", configuration_manager="capsman-or-local")
```

A radio takes its settings from the controller only when its `configuration_manager` says so.
`list_wifi_remote_caps` on the controller shows the access points that registered.

## Controller

### `get_wifi_capsman`

Shows the CAPsMAN settings: `enabled`, the interfaces it listens on, the certificates and the upgrade policy.

### `set_wifi_capsman`

Turns CAPsMAN on or off and changes its settings. Only the parameters you pass change.

- Parameters:
  - `enabled` (optional)
  - `interfaces` (optional): interfaces or interface lists to listen on, e.g. `["bridge1"]` or `["all"]`; `[]` unsets it
  - `ca_certificate` (optional): `auto` lets CAPsMAN create its CA certificate, `none`, or a certificate name
  - `certificate` (optional): `auto` or a certificate name
  - `require_peer_certificate` (optional): accept only CAPs with a certificate signed by the CA
  - `upgrade_policy` (optional): `none`, `suggest-same-version` or `require-same-version`
- Example:
  ```
  set_wifi_capsman(enabled=True, interfaces=["bridge1"])
  ```

### `list_wifi_remote_caps`

Lists the access points that registered with this controller (address, identity, board, serial, version, state).
When there are none, it says whether CAPsMAN is turned off.

## Configuration profiles

A configuration profile bundles the settings a radio gets: SSID, country, security profile, channel and datapath.
CAPsMAN hands profiles out through provisioning rules; a local radio can use one too.

### `create_wifi_configuration`

- Parameters:
  - `name` (required): must be unique
  - `ssid` (optional)
  - `country` (optional): as RouterOS spells it, case-sensitive, e.g. `Netherlands` or `United States`
  - `mode` (optional): `ap`, `station`, `station-bridge` or `station-pseudobridge`
  - `manager` (optional): who configures a radio that uses the profile: `local`, `capsman` or `capsman-or-local`
  - `security` (optional): the name of a security profile
  - `channel_band` (optional): e.g. `2ghz-ax`, `5ghz-ax`, `6ghz-ax`
  - `channel_width` (optional): e.g. `20mhz`, `20/40mhz`, `20/40/80mhz`
  - `channel_frequency` (optional): MHz values or ranges, e.g. `["5180", "5200-5240"]`
  - `datapath_bridge` (optional): the bridge the client traffic joins
  - `datapath_vlan_id` (optional): 1-4095
  - `hide_ssid` (optional)
  - `comment` (optional)
- Example:
  ```
  create_wifi_configuration(name="cfg-guest", ssid="Guest", country="Netherlands", security="sec-guest", datapath_vlan_id=20)
  ```

### `list_wifi_configurations`

Lists the configuration profiles.

### `update_wifi_configuration`

Changes a profile; CAPsMAN pushes the change to the radios that use it. Takes `name` (the profile to change),
`new_name` and the same optional fields as `create_wifi_configuration`; only the fields you pass change.
`channel_frequency=[]` unsets the frequency list.

### `remove_wifi_configuration`

Removes a profile. RouterOS itself would remove a profile that a provisioning rule names and leave the rule
pointing at nothing, so the tool refuses while a provisioning rule or a Wi-Fi interface uses the profile, and says
which ones.

## Provisioning rules

A provisioning rule decides which configuration a CAP's radio gets. The controller checks the rules in order and
the first one that matches wins; a new rule goes last. A rule without `radio_mac`, `identity_regexp`,
`address_ranges` or `supported_bands` matches every radio.

### `create_wifi_provisioning_rule`

- Parameters:
  - `action` (required): `create-dynamic-enabled` (the usual choice), `create-enabled`, `create-disabled`,
    `use-network-config` or `none`
  - `master_configuration` (optional): the configuration profile of the radio's main interface
  - `slave_configurations` (optional): profiles for extra virtual APs on the same radio, e.g. `["cfg-guest"]`
  - `supported_bands` (optional): match radios by band, e.g. `["5ghz-ax"]`
  - `radio_mac` (optional): match one radio
  - `identity_regexp` (optional): match CAPs by system identity
  - `address_ranges` (optional): match CAPs by address, as ranges, e.g. `["10.0.0.10-10.0.0.50"]`
  - `name_format` (optional): how the created interfaces are named, e.g. `cap-%I`
  - `comment` (optional)
  - `disabled` (optional, default `False`)
- Example:
  ```
  create_wifi_provisioning_rule(action="create-dynamic-enabled", master_configuration="cfg-home", slave_configurations=["cfg-guest"])
  ```

### `list_wifi_provisioning_rules`

Lists the rules in the order the controller checks them, each with its id.

### `remove_wifi_provisioning_rule`

Removes a rule by its id (`*1`), as shown by `list_wifi_provisioning_rules`.

## Access point

### `get_wifi_cap`

Shows the CAP settings of this router: whether a controller manages it, how it finds one and which one it uses.

### `set_wifi_cap`

Makes this router a CAP, or stops it being one. Only the parameters you pass change.

- Parameters:
  - `enabled` (optional)
  - `discovery_interfaces` (optional): where to look for the controller, e.g. `["bridge1"]`; `[]` unsets it
  - `caps_man_addresses` (optional): controller addresses or DNS names, for a controller that layer-2 discovery
    cannot reach; `[]` unsets it
  - `certificate` (optional): `request` asks the controller for one, `none`, or a certificate name
  - `lock_to_caps_man` (optional): stay with the first controller; needs a certificate
- Example:
  ```
  set_wifi_cap(enabled=True, discovery_interfaces=["bridge1"])
  ```
