"""CAPsMAN tools for RouterOS 7 Wi-Fi (issue #260).

The commands and answers here were checked on RouterOS 7.24.7 and 7.25.2 (lab CHRs, health-check kit
capsman_check.py): a `set` with one bad argument changes nothing, `where` does not compare lists alike on both
releases (so lists are read back with `get`), a removed configuration leaves a provisioning rule pointing at a
dangling id, and `print` never shows a passphrase.
"""

import asyncio

import pytest

from mcp_mikrotik.scope.interfaces import capsman as m

BS = chr(92)  # one backslash


class Router:
    """Executor double: the first rule whose needle is in the command answers; then count-only gets `count`."""

    def __init__(self, *rules, count="1"):
        self.rules = list(rules)
        self.count = count
        self.commands = []

    async def __call__(self, command, _ctx, device=None, redact=None):
        self.commands.append(command)
        for needle, answer in self.rules:
            if needle in command:
                return answer(command) if callable(answer) else answer
        if "count-only" in command:
            return self.count
        return ""

    def sent(self, word):
        return [c for c in self.commands if word in c]


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def use(monkeypatch):
    def install(router):
        monkeypatch.setattr(m, "execute_mikrotik_command", router, raising=True)
        return router
    return install


NO_WIFI = ("print", "bad command name wifi (line 1 column 12)")


# --------------------------------------------------------------------------------------------- the controller

def test_get_capsman_prints_the_settings(ctx, use):
    router = use(Router(("capsman print", "enabled: yes\n  interfaces: bridge1")))
    out = _run(m.mikrotik_get_wifi_capsman(ctx))
    assert out == "CAPSMAN SETTINGS:\n\nenabled: yes\n  interfaces: bridge1"
    assert router.commands == ["/interface wifi capsman print"]


def test_a_router_without_the_wifi_menu_gets_a_clear_answer(ctx, use):
    use(Router(NO_WIFI))
    assert _run(m.mikrotik_get_wifi_capsman(ctx)).startswith("Error: this router has no RouterOS 7 Wi-Fi menu")
    assert _run(m.mikrotik_get_wifi_cap(ctx)).startswith("Error: this router has no RouterOS 7 Wi-Fi menu")
    assert _run(m.mikrotik_list_wifi_configurations(ctx)).startswith("Error: this router has no RouterOS 7 Wi-Fi menu")


def test_set_capsman_sends_every_field_and_reads_them_back(ctx, use):
    read = ("enabled=yes\r\ninterfaces=bridge1;all\r\nca-certificate=auto\r\ncertificate=auto\r\n"
            "require-peer-certificate=true\r\nupgrade-policy=suggest-same-version")
    router = use(Router((':put ("', read), ("capsman print", "enabled: yes")))
    out = _run(m.mikrotik_set_wifi_capsman(
        ctx, enabled=True, interfaces=["bridge1", "all", "bridge1"], ca_certificate="auto", certificate="auto",
        require_peer_certificate=True, upgrade_policy="suggest-same-version",
    ))
    assert out.startswith("CAPsMAN settings updated successfully")
    assert router.sent(" set ") == [
        '/interface wifi capsman set enabled=yes interfaces="bridge1,all" ca-certificate="auto" certificate="auto" '
        "require-peer-certificate=yes upgrade-policy=suggest-same-version"
    ]
    read_back = router.sent(':put ("')[0]
    assert ':put ("interfaces=" . [:tostr [/interface wifi capsman get interfaces]])' in read_back


def test_set_capsman_unsets_a_list_given_as_empty(ctx, use):
    router = use(Router((':put ("', "interfaces=")))
    out = _run(m.mikrotik_set_wifi_capsman(ctx, interfaces=[]))
    assert out.startswith("CAPsMAN settings updated successfully")
    assert router.sent(" set ") == ["/interface wifi capsman set !interfaces"]


def test_set_capsman_reports_a_refusal(ctx, use):
    router = use(Router((" set ", "input does not match any value of interface (/interface/wifi/capsman/set (interface); line 1)")))
    out = _run(m.mikrotik_set_wifi_capsman(ctx, interfaces=["nope"]))
    assert out.startswith("Failed to update CAPsMAN settings: input does not match any value of interface")
    assert not router.sent(':put ("')


def test_set_capsman_reports_a_value_the_device_does_not_hold(ctx, use):
    use(Router((':put ("', "enabled=no\r\ninterfaces=bridge1")))
    out = _run(m.mikrotik_set_wifi_capsman(ctx, enabled=True, interfaces=["bridge1"]))
    assert out.startswith("Failed to update CAPsMAN settings: the device reported no error")
    assert "enabled" in out and "interfaces" not in out.split("value of")[1]


@pytest.mark.parametrize("bad", ['a,b', 'say "hi"', f"a{BS}b", "cost $5", "café"])
def test_set_capsman_refuses_a_list_item_that_cannot_be_sent(ctx, use, bad):
    router = use(Router())
    out = _run(m.mikrotik_set_wifi_capsman(ctx, interfaces=[bad]))
    assert out.startswith("Error: interfaces has values RouterOS cannot take")
    assert router.commands == []


def test_set_capsman_without_arguments_changes_nothing(ctx, use):
    router = use(Router())
    assert _run(m.mikrotik_set_wifi_capsman(ctx)) == "No updates specified."
    assert router.commands == []


def test_remote_caps_are_listed(ctx, use):
    rows = " 0 address=10.0.0.20 identity=ap-1 board-name=cAP ax version=7.25.2 state=Run"
    use(Router(("remote-cap print", rows)))
    assert _run(m.mikrotik_list_wifi_remote_caps(ctx)) == f"CAPSMAN ACCESS POINTS:\n\n{rows.strip()}"


@pytest.mark.parametrize("enabled,expected", [
    ("no", "No access points are registered: CAPsMAN is disabled on this router"),
    ("yes", "No access points are registered with this CAPsMAN."),
])
def test_no_remote_caps_says_whether_capsman_runs(ctx, use, enabled, expected):
    use(Router(("remote-cap print", ""), ("get enabled", enabled)))
    assert _run(m.mikrotik_list_wifi_remote_caps(ctx)).startswith(expected)


# ------------------------------------------------------------------------------------- configuration profiles

def test_create_configuration_sends_every_field_escaped_and_confirms_it(ctx, use):
    router = use(Router((':put ("', "channel.frequency=5180;5200-5240"), ("print detail", ' 0 name="cfg"')))
    out = _run(m.mikrotik_create_wifi_configuration(
        ctx, name="cfg", ssid='Café "q" $5', country="Netherlands", mode="ap", manager="capsman",
        security="sec-home", channel_band="5ghz-ax", channel_width="20/40/80mhz", channel_frequency=["5180", "5200-5240"],
        datapath_bridge="bridge1", datapath_vlan_id=40, hide_ssid=False, comment="c",
    ))
    assert out.startswith("Wi-Fi configuration 'cfg' created successfully")
    ssid = f'ssid="Caf{BS}C3{BS}A9 {BS}"q{BS}" {BS}$5"'
    assert router.sent(" add ") == [
        f'/interface wifi configuration add name="cfg" {ssid} country="Netherlands" security="sec-home" '
        'datapath.bridge="bridge1" comment="c" mode="ap" manager="capsman" channel.band="5ghz-ax" '
        'channel.width="20/40/80mhz" channel.frequency="5180,5200-5240" datapath.vlan-id=40 hide-ssid=no'
    ]
    check = router.sent("count-only")[0]
    assert check.startswith('/interface wifi configuration print count-only where name="cfg" ' + ssid)
    assert "channel.frequency" not in check  # a list is compared after reading it back, not in a where clause
    assert 'channel.frequency=" . [:tostr [/interface wifi configuration get [find where name="cfg"] channel.frequency]]' in router.sent(':put ("')[0]


def test_create_configuration_reports_a_refusal(ctx, use):
    use(Router((" add ", "failure: must use unique name (/interface/wifi/configuration/add; line 1)")))
    out = _run(m.mikrotik_create_wifi_configuration(ctx, name="cfg"))
    assert out == "Failed to create Wi-Fi configuration: failure: must use unique name (/interface/wifi/configuration/add; line 1)"


def test_create_configuration_that_did_not_land_is_not_reported_as_created(ctx, use):
    use(Router(count="0"))
    out = _run(m.mikrotik_create_wifi_configuration(ctx, name="cfg", ssid="x"))
    assert out.startswith("Failed to create Wi-Fi configuration 'cfg': the device reported no error")


def test_create_configuration_notices_a_frequency_list_that_differs(ctx, use):
    use(Router((':put ("', "channel.frequency=5180")))
    out = _run(m.mikrotik_create_wifi_configuration(ctx, name="cfg", channel_frequency=["5180", "5200"]))
    assert out.startswith("Failed to create Wi-Fi configuration 'cfg'")
    assert "channel.frequency" in out


@pytest.mark.parametrize("bad", ["5180,5200", "auto", "5180-", "2412; /system reboot"])
def test_create_configuration_refuses_a_frequency_it_cannot_send(ctx, use, bad):
    router = use(Router())
    out = _run(m.mikrotik_create_wifi_configuration(ctx, name="cfg", channel_frequency=[bad]))
    assert out.startswith("Error: channel_frequency")
    assert router.commands == []


def test_create_configuration_ignores_an_empty_frequency_list(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_create_wifi_configuration(ctx, name="cfg", channel_frequency=[]))
    assert out.startswith("Wi-Fi configuration 'cfg' created successfully")
    assert router.sent(" add ") == ['/interface wifi configuration add name="cfg"']


def test_list_configurations(ctx, use):
    rows = ' 0  name="cfg" ssid="Home" country=Netherlands security=sec-home'
    use(Router(("print detail", rows)))
    assert _run(m.mikrotik_list_wifi_configurations(ctx)) == f"WI-FI CONFIGURATIONS:\n\n{rows.strip()}"
    use(Router(("print detail", "Flags: X - DISABLED\n")))
    assert _run(m.mikrotik_list_wifi_configurations(ctx)) == "No Wi-Fi configuration profiles found."


def test_update_configuration_of_a_missing_profile_says_not_found(ctx, use):
    router = use(Router(count="0"))
    assert _run(m.mikrotik_update_wifi_configuration(ctx, name="cfg", ssid="x")) == "Wi-Fi configuration 'cfg' not found."
    assert not router.sent(" set ")


def test_update_configuration_renames_and_confirms_under_the_new_name(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_update_wifi_configuration(ctx, name="cfg", new_name="cfg2", country="Germany"))
    assert out.startswith("Wi-Fi configuration 'cfg2' updated successfully")
    assert router.sent(" set ") == [
        '/interface wifi configuration set [find where name="cfg"] name="cfg2" country="Germany"'
    ]
    assert router.sent("count-only")[-1] == '/interface wifi configuration print count-only where name="cfg2" country="Germany"'


def test_update_configuration_unsets_the_frequency_list(ctx, use):
    router = use(Router((':put ("', "channel.frequency=")))
    out = _run(m.mikrotik_update_wifi_configuration(ctx, name="cfg", channel_frequency=[]))
    assert out.startswith("Wi-Fi configuration 'cfg' updated successfully")
    assert router.sent(" set ") == ['/interface wifi configuration set [find where name="cfg"] !channel.frequency']


def test_update_configuration_without_fields_changes_nothing(ctx, use):
    router = use(Router())
    assert _run(m.mikrotik_update_wifi_configuration(ctx, name="cfg")) == "No updates specified."
    assert router.commands == []


def test_remove_configuration_of_a_missing_profile_says_not_found(ctx, use):
    router = use(Router(count="0"))
    assert _run(m.mikrotik_remove_wifi_configuration(ctx, name="cfg")) == "Wi-Fi configuration 'cfg' not found."
    assert not router.sent(" remove ")


@pytest.mark.parametrize("users,named", [
    ("rule *3\r\n", "rule *3"),
    ("rule *3\r\nrule *3\r\ninterface wifi1\r\n", "rule *3, interface wifi1"),
])
def test_remove_configuration_in_use_refuses_and_names_the_users(ctx, use, users, named):
    router = use(Router((":foreach", users)))
    out = _run(m.mikrotik_remove_wifi_configuration(ctx, name="cfg"))
    assert out.startswith(f"Cannot remove Wi-Fi configuration 'cfg': it is used by {named}.")
    assert not router.sent(" remove ")
    check = router.sent(":foreach")[0]
    assert 'find where master-configuration="cfg"' in check
    assert '[:find $s "cfg"]' in check  # slave-configurations is a list: a where clause cannot test membership
    assert '/interface wifi find where configuration="cfg"' in check


def test_remove_configuration_reports_a_failed_usage_check(ctx, use):
    router = use(Router((":foreach", "not enough permissions (9)")))
    out = _run(m.mikrotik_remove_wifi_configuration(ctx, name="cfg"))
    assert out.startswith("Failed to check what uses Wi-Fi configuration 'cfg': not enough permissions")
    assert not router.sent(" remove ")


def test_remove_configuration_confirms_it_is_gone(ctx, use):
    counts = iter(["1", "0"])
    router = use(Router(("count-only", lambda _c: next(counts))))
    assert _run(m.mikrotik_remove_wifi_configuration(ctx, name="cfg")) == "Wi-Fi configuration 'cfg' removed successfully."
    assert router.sent(" remove ") == ['/interface wifi configuration remove [find where name="cfg"]']


def test_remove_configuration_that_stays_is_not_reported_as_removed(ctx, use):
    use(Router())
    assert _run(m.mikrotik_remove_wifi_configuration(ctx, name="cfg")).startswith("Failed to remove Wi-Fi configuration")


# ---------------------------------------------------------------------------------------- provisioning rules

def test_create_provisioning_rule_sends_and_confirms_every_field(ctx, use):
    read = "slave-configurations=cfg-guest\r\nsupported-bands=5ghz-ax;2ghz-ax\r\naddress-ranges=10.0.0.10-10.0.0.50"
    router = use(Router((":put [/interface wifi provisioning add", "*7"), (':put ("', read), ("print detail", "*7 action=x")))
    out = _run(m.mikrotik_create_wifi_provisioning_rule(
        ctx, action="create-dynamic-enabled", master_configuration="cfg-home", slave_configurations=["cfg-guest"],
        supported_bands=["5ghz-ax", "2ghz-ax"], radio_mac="aa:bb:cc:dd:ee:0f", identity_regexp="^ap-[0-9]+$",
        address_ranges=["10.0.0.10-10.0.0.50"], name_format="cap-%I", comment="c",
    ))
    assert out.startswith("Provisioning rule *7 created successfully")
    assert router.sent(":put [/interface wifi provisioning add") == [
        ':put [/interface wifi provisioning add action="create-dynamic-enabled" radio-mac=AA:BB:CC:DD:EE:0F '
        'slave-configurations="cfg-guest" supported-bands="5ghz-ax,2ghz-ax" address-ranges="10.0.0.10-10.0.0.50" '
        f'master-configuration="cfg-home" identity-regexp="^ap-[0-9]+{BS}$" name-format="cap-%I" comment="c"]'
    ]
    check = router.sent("count-only")[0]
    assert check.startswith('/interface wifi provisioning print count-only where .id=*7 action="create-dynamic-enabled" radio-mac=AA:BB:CC:DD:EE:0F')
    assert check.endswith(" !disabled")  # `where disabled=no` counts 0 for an enabled rule (7.24.7 and 7.25.2)
    assert "supported-bands" not in check


def test_create_provisioning_rule_reports_a_refusal(ctx, use):
    use(Router((":put [", "input does not match any value of master-configuration (/interface/wifi/provisioning/add (master-configuration); line 1)")))
    out = _run(m.mikrotik_create_wifi_provisioning_rule(ctx, action="create-enabled", master_configuration="nope"))
    assert out.startswith("Failed to create provisioning rule: input does not match any value of master-configuration")


@pytest.mark.parametrize("kwargs,error", [
    ({"radio_mac": "aa-bb-cc-dd-ee-0f"}, "Error: radio_mac"),
    ({"address_ranges": ["10.0.0.10"]}, "Error: address_ranges"),  # RouterOS takes ranges only
    ({"address_ranges": ["10.0.0.0/24"]}, "Error: address_ranges"),
    ({"slave_configurations": ["a,b"]}, "Error: slave_configurations"),
])
def test_create_provisioning_rule_refuses_values_it_cannot_send(ctx, use, kwargs, error):
    router = use(Router())
    assert _run(m.mikrotik_create_wifi_provisioning_rule(ctx, action="none", **kwargs)).startswith(error)
    assert router.commands == []


def test_create_provisioning_rule_notices_a_list_the_device_does_not_hold(ctx, use):
    use(Router((":put [/interface wifi provisioning add", "*7"), (':put ("', "supported-bands=5ghz-ax")))
    out = _run(m.mikrotik_create_wifi_provisioning_rule(ctx, action="none", supported_bands=["5ghz-ax", "2ghz-ax"]))
    assert out.startswith("Failed to create provisioning rule *7: the device reported no error")
    assert "supported-bands" in out


def test_create_disabled_provisioning_rule(ctx, use):
    router = use(Router((":put [/interface wifi provisioning add", "*7")))
    _run(m.mikrotik_create_wifi_provisioning_rule(ctx, action="none", disabled=True))
    assert router.sent(":put [")[0].endswith(' disabled=yes]')
    assert router.sent("count-only")[0].endswith(" disabled")


def test_list_provisioning_rules_shows_the_ids(ctx, use):
    rows = "*7  ;;; c\n    action=create-enabled master-configuration=cfg"
    router = use(Router(("print detail show-ids", rows)))
    assert _run(m.mikrotik_list_wifi_provisioning_rules(ctx)).endswith(rows)
    assert router.commands == ["/interface wifi provisioning print detail show-ids"]
    use(Router(("print detail show-ids", "")))
    assert _run(m.mikrotik_list_wifi_provisioning_rules(ctx)) == "No CAPsMAN provisioning rules found."


@pytest.mark.parametrize("rule_id", ["7", "*7 remove", "*G"])
def test_remove_provisioning_rule_takes_only_an_id(ctx, use, rule_id):
    router = use(Router())
    assert _run(m.mikrotik_remove_wifi_provisioning_rule(ctx, rule_id=rule_id)).startswith("Error: rule_id must be an item id")
    assert router.commands == []


def test_remove_provisioning_rule_says_not_found(ctx, use):
    use(Router(count="0"))
    assert _run(m.mikrotik_remove_wifi_provisioning_rule(ctx, rule_id="*7")) == "Provisioning rule '*7' not found."


def test_remove_provisioning_rule_confirms_it_is_gone(ctx, use):
    counts = iter(["1", "0"])
    router = use(Router(("count-only", lambda _c: next(counts))))
    assert _run(m.mikrotik_remove_wifi_provisioning_rule(ctx, rule_id="*7")) == "Provisioning rule '*7' removed successfully."
    assert router.sent(" remove ") == ["/interface wifi provisioning remove *7"]


# ------------------------------------------------------------------------------------- the access point side

def test_set_cap_points_the_router_at_a_controller(ctx, use):
    read = "enabled=yes\r\ncertificate=request\r\nlock-to-caps-man=true\r\ndiscovery-interfaces=bridge1\r\ncaps-man-addresses=10.0.0.1;controller.lan"
    router = use(Router((':put ("', read), ("cap print", "enabled: yes")))
    out = _run(m.mikrotik_set_wifi_cap(
        ctx, enabled=True, discovery_interfaces=["bridge1"], caps_man_addresses=["10.0.0.1", "controller.lan"],
        certificate="request", lock_to_caps_man=True,
    ))
    assert out.startswith("CAP settings updated successfully")
    assert router.sent(" set ") == [
        '/interface wifi cap set enabled=yes discovery-interfaces="bridge1" caps-man-addresses="10.0.0.1,controller.lan" '
        'certificate="request" lock-to-caps-man=yes'
    ]


def test_set_cap_reports_a_refusal(ctx, use):
    use(Router((" set ", "failure: can not lock to CAPsMAN without certificate (/interface/wifi/cap/set; line 1)")))
    out = _run(m.mikrotik_set_wifi_cap(ctx, lock_to_caps_man=True))
    assert out.startswith("Failed to update CAP settings: failure: can not lock to CAPsMAN without certificate")


def test_set_cap_refuses_an_address_it_cannot_send(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_set_wifi_cap(ctx, caps_man_addresses=["10.0.0.1; /system reboot"]))
    assert out.startswith("Error: caps_man_addresses")
    assert router.commands == []


def test_set_cap_reports_a_value_the_device_does_not_hold(ctx, use):
    use(Router((':put ("', "enabled=no")))
    out = _run(m.mikrotik_set_wifi_cap(ctx, enabled=True))
    assert out.startswith("Failed to update CAP settings: the device reported no error")
