"""RouterOS 7 Wi-Fi tools (issue #255).

create_wireless_interface sent `ssid=` to /interface wifi, which RouterOS refuses ("bad parameter ssid"), and
had no way to name the radio RouterOS requires. The security-profile and access-list tools were stubs that
told RouterOS 7 users those menus did not exist. The commands here were checked on RouterOS 7.24.7 and
7.25.2 (health-check kit, wifi_v7_check.py).
"""

import asyncio

import pytest

PASS = 'Mcpt "pass" $5;x'


def _run(coro):
    return asyncio.run(coro)


class Fake:
    """Executor double: answers count-only with `count`, `:put [add]` with `new_id`, every write with `write`."""

    def __init__(self, count="1", write="", new_id="*1A"):
        self.count, self.write, self.new_id = count, write, new_id
        self.commands, self.redacted = [], []

    async def __call__(self, command, _ctx, device=None, redact=None):
        self.commands.append(command)
        self.redacted.append(list(redact or []))
        if "count-only" in command:
            return self.count if not callable(self.count) else self.count(command)
        if command.startswith(":put ["):
            return self.new_id
        if " print" in command:
            return " 0  ;;; c\n   name=\"x\" authentication-types=wpa2-psk"
        return self.write

    def sent(self, word):
        return [c for c in self.commands if word in c]


def _patch(monkeypatch, fake, menu="/interface wifi"):
    from mcp_mikrotik.scope.interfaces import wireless as m

    monkeypatch.setattr(m, "execute_mikrotik_command", fake, raising=True)

    async def _detect(ctx, device=None):
        return menu

    monkeypatch.setattr(m, "mikrotik_detect_wireless_interface_type", _detect, raising=True)
    return m


# --- create_wireless_interface ---------------------------------------------------------------------------

def test_create_on_v7_sends_configuration_ssid_and_the_radio(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_interface(
        ctx, name="guest", ssid="Guest net", master_interface="wifi1", security_profile="guest-sec"))
    assert out.startswith("Wireless interface created successfully")
    add = fake.sent(" add ")[0]
    assert add == ('/interface wifi add name="guest" master-interface="wifi1" '
                   'configuration.ssid="Guest net" security="guest-sec"')
    assert " ssid=" not in add  # the bare ssid= RouterOS refuses


def test_create_on_v7_without_the_radio_asks_for_it(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_interface(ctx, name="guest", ssid="x"))
    assert out.startswith("Error: master_interface is required")
    assert not fake.sent(" add ")


@pytest.mark.parametrize("arg", [{"band": "5ghz-ac"}, {"mode": "station"}, {"frequency": "2412"}, {"channel_width": "20mhz"}])
def test_create_on_v7_refuses_legacy_only_settings_instead_of_dropping_them(ctx, monkeypatch, arg):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_interface(ctx, name="g", master_interface="wifi1", **arg))
    assert out.startswith("Error:") and "legacy" in out
    assert not fake.sent(" add ")


def test_create_that_leaves_nothing_behind_is_a_failure(ctx, monkeypatch):
    fake = Fake(count="0")
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_interface(ctx, name="g", master_interface="wifi1"))
    assert out.startswith("Failed to create wireless interface: the device reported no error")


def test_create_on_legacy_wireless_is_unchanged(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake, menu="/interface wireless")
    _run(m.mikrotik_create_wireless_interface(ctx, name="wlan2", ssid="x", radio_name="wlan1", band="5ghz-ac"))
    assert fake.sent(" add ")[0].startswith('/interface wireless add name=wlan2 radio-name=wlan1 mode=ap-bridge ssid="x"')


# --- security profiles -----------------------------------------------------------------------------------

def test_create_security_profile_redacts_and_never_prints_the_passphrase(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_security_profile(
        ctx, name="home", authentication_types=["wpa2-psk", "wpa3-psk"], passphrase=PASS))
    add_index = next(i for i, c in enumerate(fake.commands) if " add " in c)
    assert fake.commands[add_index] == (
        '/interface wifi security add name="home" authentication-types=wpa2-psk,wpa3-psk '
        'passphrase="Mcpt \\"pass\\" \\$5;x"')
    assert PASS in fake.redacted[add_index]
    assert PASS not in out
    assert all("proplist=name,authentication-types,comment" in c for c in fake.sent(" print detail"))


def test_create_security_profile_refusal_hides_the_passphrase(ctx, monkeypatch):
    fake = Fake(write=f'failure: something about passphrase="{PASS}"')
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_security_profile(ctx, name="home", passphrase=PASS))
    assert out.startswith("Failed to create security profile") and PASS not in out


def test_short_passphrase_is_refused_before_the_router(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_security_profile(ctx, name="home", passphrase="1234567"))
    assert out.startswith("Error: passphrase must be 8-63") and not fake.commands


def test_list_never_asks_for_the_passphrase(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    _run(m.mikrotik_list_wireless_security_profiles(ctx))
    assert fake.commands[-1] == "/interface wifi security print detail proplist=name,authentication-types,comment"


def test_assign_profile_checks_both_and_verifies(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_set_wireless_security_profile(ctx, interface_name="wifi1", security_profile="home"))
    assert out == "Security profile 'home' assigned to 'wifi1'."
    assert '/interface wifi set [find name="wifi1"] security="home"' in fake.commands
    assert fake.commands[-1] == '/interface wifi print count-only where name="wifi1" security="home"'


def test_assign_unknown_profile_says_not_found(ctx, monkeypatch):
    fake = Fake(count=lambda c: "0" if "security print" in c else "1")
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_set_wireless_security_profile(ctx, interface_name="wifi1", security_profile="nope"))
    assert out == "Security profile 'nope' not found." and not fake.sent(" set ")


def test_remove_profile_that_stays_is_a_failure(ctx, monkeypatch):
    fake = Fake(count="1")
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_remove_wireless_security_profile(ctx, name="home"))
    assert out.startswith("Failed to remove security profile: the device reported no error")


@pytest.mark.parametrize("tool,args", [
    ("mikrotik_create_wireless_security_profile", {"name": "x"}),
    ("mikrotik_list_wireless_security_profiles", {}),
    ("mikrotik_get_wireless_security_profile", {"name": "x"}),
    ("mikrotik_remove_wireless_security_profile", {"name": "x"}),
    ("mikrotik_set_wireless_security_profile", {"interface_name": "wlan1", "security_profile": "x"}),
    ("mikrotik_create_wireless_access_list", {}),
    ("mikrotik_list_wireless_access_list", {}),
    ("mikrotik_remove_wireless_access_list_entry", {"entry_id": "*1"}),
])
def test_legacy_wireless_gets_a_plain_error_not_false_advice(ctx, monkeypatch, tool, args):
    fake = Fake()
    m = _patch(monkeypatch, fake, menu="/interface wireless")
    out = _run(getattr(m, tool)(ctx, **args))
    assert out.startswith("Error:") and "/interface wireless" in out
    assert "firewall" not in out and "not used" not in out
    assert not fake.sent(" add ") and not fake.sent(" remove ") and not fake.sent(" set ")


# --- access list -----------------------------------------------------------------------------------------

def test_access_list_rule_returns_its_id(ctx, monkeypatch):
    fake = Fake(new_id="*2B")
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_access_list(
        ctx, mac_address="AA:BB:CC:DD:EE:FF", action="reject", interface="wifi1", comment="kid"))
    assert out.startswith("Access-list rule *2B created successfully")
    assert fake.commands[0] == (':put [/interface wifi access-list add action=reject mac-address=AA:BB:CC:DD:EE:FF '
                                'interface="wifi1" comment="kid"]')


def test_access_list_refusal_is_reported(ctx, monkeypatch):
    fake = Fake(new_id="input does not match any value of interface")
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_access_list(ctx, mac_address="AA:BB:CC:DD:EE:FF", interface="nope"))
    assert out == "Failed to create access-list rule: input does not match any value of interface"


@pytest.mark.parametrize("mac", ["AA:BB:CC", "AA:BB:CC:DD:EE:FF; /system reboot", "zz:zz:zz:zz:zz:zz"])
def test_bad_mac_is_refused_before_the_router(ctx, monkeypatch, mac):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_create_wireless_access_list(ctx, mac_address=mac))
    assert out.startswith("Error: mac_address") and not fake.commands


@pytest.mark.parametrize("entry_id", ["1", "*1; /system reboot", "*G1", ""])
def test_remove_rule_takes_only_an_item_id(ctx, monkeypatch, entry_id):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_remove_wireless_access_list_entry(ctx, entry_id=entry_id))
    assert out.startswith("Error: entry_id") and not fake.commands


def test_remove_rule_verifies(ctx, monkeypatch):
    fake = Fake(count=lambda c: "1")
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_remove_wireless_access_list_entry(ctx, entry_id="*1"))
    assert out.startswith("Failed to remove access-list rule: the device reported no error")
    assert "/interface wifi access-list remove *1" in fake.commands


# --- set_wireless_passphrase -----------------------------------------------------------------------------

@pytest.mark.parametrize("types", ["wpa2-psk; /system reboot", "wpa9", "", "wpa2-psk,,wpa3-psk"])
def test_passphrase_refuses_unknown_authentication_types(ctx, monkeypatch, types):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_set_wireless_passphrase(ctx, name="wifi1", passphrase="Long-enough-1", authentication_types=types))
    assert out.startswith("Error: unknown authentication type") and not fake.sent(" set ")


def test_passphrase_accepts_known_authentication_types(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_set_wireless_passphrase(ctx, name="wifi1", passphrase="Long-enough-1",
                                                  authentication_types="wpa2-psk,wpa3-psk"))
    assert out.startswith("Wireless passphrase updated successfully")
    assert fake.sent(" set ")[0].endswith(" security.authentication-types=wpa2-psk,wpa3-psk")


# --- update_wireless_interface: the configuration profile and its manager (issue #260) ---------------------

def test_update_assigns_a_configuration_and_its_manager_and_confirms_them(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_update_wireless_interface(
        ctx, name="wifi1", configuration="cfg-home", configuration_manager="capsman-or-local"))
    assert out.startswith("Wireless interface updated successfully")
    assert fake.sent(" set ") == [
        '/interface wifi set [find name="wifi1"] configuration="cfg-home" configuration.manager="capsman-or-local"'
    ]
    assert fake.sent("count-only")[-1] == (
        '/interface wifi print count-only where name="wifi1" configuration="cfg-home" '
        'configuration.manager="capsman-or-local"'
    )


def test_update_reports_configuration_settings_that_did_not_land(ctx, monkeypatch):
    fake = Fake(count=lambda command: "0" if "configuration.manager" in command else "1")
    m = _patch(monkeypatch, fake)
    out = _run(m.mikrotik_update_wireless_interface(ctx, name="wifi1", configuration_manager="capsman"))
    assert out.startswith("Failed to update wireless interface: the device reported no error")


def test_update_refuses_configuration_settings_on_legacy_wireless(ctx, monkeypatch):
    fake = Fake()
    m = _patch(monkeypatch, fake, menu="/interface wireless")
    out = _run(m.mikrotik_update_wireless_interface(ctx, name="wlan1", configuration_manager="capsman"))
    assert out.startswith("Error: configuration and configuration_manager exist only on the RouterOS 7 Wi-Fi menu")
    assert not fake.sent(" set ")
