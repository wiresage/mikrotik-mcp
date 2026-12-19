"""PPP accounts, active sessions and the SSTP/OpenVPN/L2TP tunnels.

The commands and answers were checked on RouterOS 7.24.8 and 7.25.3 (lab CHRs, health-check kit ppp_check.py): a secret is unique by
name AND service, `print` never shows a password but `where password="..."` matches it, a new client interface is created disabled
unless `disabled=no` is sent, the OpenVPN server is a list of named servers, the L2TP server and client have no `port`.
"""

import asyncio

import pytest

from mcp_mikrotik.scope.vpn import ppp as m

BS = chr(92)  # one backslash, written this way so the tests do not depend on how a backslash is escaped here


class Router:
    """Executor double: the first rule whose needle is in the command answers; count-only answers come from `counts`."""

    def __init__(self, *rules, counts=("1",)):
        self.rules = list(rules)
        self.counts = list(counts)
        self.commands = []
        self.redacted = []

    async def __call__(self, command, _ctx, device=None, redact=None, **kwargs):
        self.commands.append(command)
        self.redacted.append(list(redact or []))
        for needle, answer in self.rules:
            if needle in command:
                return answer(command) if callable(answer) else answer
        if "count-only" in command:
            return self.counts.pop(0) if len(self.counts) > 1 else self.counts[0]
        return ""

    def sent(self, word):
        return [c for c in self.commands if word in c]


class Seq:
    """Successive answers to the same command, the last one repeated."""

    def __init__(self, *answers):
        self.answers = list(answers)

    def __call__(self, _command):
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def use(monkeypatch):
    def install(router):
        monkeypatch.setattr(m, "execute_mikrotik_command", router, raising=True)
        return router
    return install


ROWS = ' 0   name="medulin" service=sstp caller-id="93.136.90.189" address=172.12.3.2 uptime=10h\n'
LEGEND = "Flags: R - RADIUS\n"


# --------------------------------------------------------------------------------------------- active sessions

def test_active_sessions_are_filtered_with_quoted_values(ctx, use):
    router = use(Router(("print detail", ROWS)))
    out = _run(m.mikrotik_list_ppp_active(ctx, service="sstp", name='med"x', device="r1"))
    assert out == f"ACTIVE PPP SESSIONS:\n\n{ROWS}"
    assert router.commands == [f'/ppp active print detail where service="sstp" name~"med{BS}"x"']


def test_active_sessions_none_found(ctx, use):
    use(Router(("print detail", LEGEND)))
    assert "No active PPP sessions found" in _run(m.mikrotik_list_ppp_active(ctx))
    assert "Active session for user 'ghost' not found." in _run(m.mikrotik_get_ppp_active(ctx, name="ghost"))


def test_get_active_session(ctx, use):
    router = use(Router(("print detail", ROWS)))
    assert _run(m.mikrotik_get_ppp_active(ctx, name="medulin")).startswith("ACTIVE PPP SESSION (medulin):")
    assert router.commands == ['/ppp active print detail where name="medulin"']


def test_disconnect_removes_the_sessions_it_found_and_checks_they_are_gone(ctx, use):
    router = use(Router((":put [", Seq("*80000001;*80000002", "*80000009"))))  # the client dialled in again: a new id
    out = _run(m.mikrotik_disconnect_ppp_session(ctx, name="medulin"))
    assert out == "PPP session 'medulin' disconnected successfully (2 sessions)."
    assert router.sent("remove") == ["/ppp active remove *80000001,*80000002"]


def test_disconnect_says_when_a_session_is_still_there(ctx, use):
    use(Router((":put [", "*80000001")))
    out = _run(m.mikrotik_disconnect_ppp_session(ctx, name="medulin"))
    assert out.startswith("Failed to disconnect PPP session: the device reported no error but")


def test_disconnect_without_a_session_and_with_a_refusal(ctx, use):
    router = use(Router((":put [", "")))
    assert _run(m.mikrotik_disconnect_ppp_session(ctx, name="ghost")) == "Active session for user 'ghost' not found."
    assert not router.sent("remove")

    router = use(Router((":put [", "*80000001"), ("remove", "not enough permissions (9)")))
    out = _run(m.mikrotik_disconnect_ppp_session(ctx, name="medulin"))
    assert out == "Failed to disconnect PPP session: not enough permissions (9)"


def test_disconnect_does_not_treat_something_else_as_ids(ctx, use):
    router = use(Router((":put [", "bad command name ppp (line 1 column 7)")))
    assert _run(m.mikrotik_disconnect_ppp_session(ctx, name="medulin")).startswith("Failed to disconnect PPP session: bad command")
    assert not router.sent("remove")


# --------------------------------------------------------------------------------------------- secrets

def test_list_secrets_leaves_the_password_out_and_quotes_the_service(ctx, use):
    router = use(Router(("print detail", ' 0   name="a" service=sstp password="leak"\n')))
    out = _run(m.mikrotik_list_ppp_secrets(ctx, service="sstp"))
    assert out.startswith("PPP SECRETS:") and "leak" not in out
    assert router.commands == [
        '/ppp secret print detail proplist=name,service,profile,local-address,remote-address,comment,disabled,last-logged-out '
        'where service="sstp"'
    ]
    # "any" means every service here
    _run(m.mikrotik_list_ppp_secrets(ctx, service="any"))
    assert "where" not in router.commands[-1]


def test_get_secret_hides_a_password_the_router_prints(ctx, use):
    use(Router(("print detail", ' 0   name="a" service=sstp password="Sup3r" profile=default\n')))
    out = _run(m.mikrotik_get_ppp_secret(ctx, name="a"))
    assert "Sup3r" not in out and 'password="***"' in out
    use(Router(("print detail", "")))
    assert "PPP secret for user 'ghost' not found." in _run(m.mikrotik_get_ppp_secret(ctx, name="ghost"))


def test_create_secret_sends_every_field_and_reads_them_back(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_create_ppp_secret(
        ctx, name="newvpn", password="secretpassword", service="sstp", profile="default-encryption",
        local_address="172.12.4.1", remote_address="172.12.4.2", comment="Test client", disabled=True,
    ))
    assert out == "PPP secret 'newvpn' created successfully."
    assert router.sent(" add ") == [
        '/ppp secret add name="newvpn" password="secretpassword" service=sstp profile="default-encryption" '
        'local-address="172.12.4.1" remote-address="172.12.4.2" comment="Test client" disabled=yes'
    ]
    assert router.sent("count-only") == [
        '/ppp secret print count-only where name="newvpn" password="secretpassword" service="sstp" '
        'profile="default-encryption" local-address="172.12.4.1" remote-address="172.12.4.2" comment="Test client" disabled=yes'
    ]


def test_create_secret_is_enabled_unless_told_otherwise(ctx, use):
    router = use(Router())
    _run(m.mikrotik_create_ppp_secret(ctx, name="u", password="p"))
    assert router.sent(" add ") == ['/ppp secret add name="u" password="p" service=any disabled=no']


def test_a_secret_that_did_not_land_is_reported(ctx, use):
    use(Router(counts=("0",)))
    out = _run(m.mikrotik_create_ppp_secret(ctx, name="u", password="p"))
    assert out.startswith("Failed to create PPP secret: the device reported no error but")
    use(Router(("/ppp secret add", "failure: secret with the same name already exists (/ppp/secret/add; line 1)")))
    assert _run(m.mikrotik_create_ppp_secret(ctx, name="u", password="p")).startswith("Failed to create PPP secret: failure: secret with")


def test_both_forms_of_a_password_are_kept_out_of_the_logs(ctx, use):
    """The command carries the escaped password, so the form the caller typed is not enough for `redact=`."""
    password = f'p"w{BS}$1é'
    router = use(Router())
    _run(m.mikrotik_create_ppp_secret(ctx, name="u", password=password))
    _run(m.mikrotik_update_ppp_secret(ctx, name="u", password=password))
    _run(m.mikrotik_create_vpn_client(ctx, name="c", connect_to="vpn.example.com", user="u", password=password))
    _run(m.mikrotik_update_vpn_client(ctx, name="c", password=password))
    escaped = m.ros_quoted(password)
    assert escaped != password
    for command, redacted in zip(router.commands, router.redacted):
        if escaped in command:
            assert password in redacted and escaped in redacted, command
    assert any(escaped in c for c in router.commands)


def test_names_are_quoted_not_filtered(ctx, use):
    """RouterOS accepts names like user@example.com and with spaces; a quote in one must stay data."""
    router = use(Router())
    _run(m.mikrotik_create_ppp_secret(ctx, name="user@example.com", password="p"))
    _run(m.mikrotik_create_ppp_secret(ctx, name='ann "the" admin', password="p"))
    adds = router.sent(" add ")
    assert adds[0].startswith('/ppp secret add name="user@example.com" ')
    assert adds[1].startswith(f'/ppp secret add name="ann {BS}"the{BS}" admin" ')
    router = use(Router(("print detail", ROWS)))
    _run(m.mikrotik_get_ppp_secret(ctx, name='x" ; /system reboot ; "'))
    assert router.commands == [f'/ppp secret print detail where name="x{BS}" ; /system reboot ; {BS}""']


def test_update_secret_sends_the_changes_and_reads_them_back(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_update_ppp_secret(ctx, name="newvpn", password="n3w", profile="default", comment="c", disabled=False))
    assert out == "PPP secret 'newvpn' updated successfully."
    assert router.sent(" set ") == ['/ppp secret set [find where name="newvpn"] password="n3w" profile="default" comment="c" disabled=no']
    assert router.sent("count-only")[-1] == (
        '/ppp secret print count-only where name="newvpn" password="n3w" profile="default" comment="c" disabled=no'
    )
    assert _run(m.mikrotik_update_ppp_secret(ctx, name="newvpn")) == "No updates specified."


def test_update_secret_removes_an_address_with_the_empty_string(ctx, use):
    router = use(Router())
    _run(m.mikrotik_update_ppp_secret(ctx, name="u", local_address="", remote_address="10.0.0.9"))
    assert router.sent(" set ") == ['/ppp secret set [find where name="u"] !local-address remote-address="10.0.0.9"']
    assert router.sent("count-only")[-1] == '/ppp secret print count-only where name="u" !local-address remote-address="10.0.0.9"'


def test_update_secret_clears_a_comment_without_reading_it_back(ctx, use):
    """`where comment=""` does not match an item that has no comment, so an emptied comment is set but not asked for."""
    router = use(Router())
    out = _run(m.mikrotik_update_ppp_secret(ctx, name="u", comment=""))
    assert out == "PPP secret 'u' updated successfully."
    assert router.sent(" set ") == ['/ppp secret set [find where name="u"] comment=""']
    assert not [c for c in router.sent("count-only") if "comment" in c]


def test_update_secret_that_changes_the_service_looks_for_it_under_the_new_one(ctx, use):
    router = use(Router())
    _run(m.mikrotik_update_ppp_secret(ctx, name="u", service="l2tp", current_service="sstp"))
    assert router.sent(" set ") == ['/ppp secret set [find where name="u" service="sstp"] service=l2tp']
    assert router.sent("count-only")[-1] == '/ppp secret print count-only where name="u" service="l2tp"'


def test_update_and_remove_refuse_when_a_name_is_shared_by_two_services(ctx, use):
    """RouterOS keeps `alice` for sstp and `alice` for any as two accounts; a [find name=] would change or delete both."""
    router = use(Router((":foreach", "sstp\r\nany\r\n"), counts=("2",)))
    out = _run(m.mikrotik_update_ppp_secret(ctx, name="alice", comment="x"))
    assert out == "2 PPP secrets are named 'alice' (services: sstp, any); pass current_service to choose one."
    out = _run(m.mikrotik_remove_ppp_secret(ctx, name="alice"))
    assert out == "2 PPP secrets are named 'alice' (services: sstp, any); pass service to choose one."
    assert not router.sent(" set ") and not router.sent("remove [find")

    router = use(Router(counts=("1", "0")))
    out = _run(m.mikrotik_remove_ppp_secret(ctx, name="alice", service="sstp"))
    assert out == "PPP secret 'alice' removed successfully."
    assert router.sent("remove [find") == ['/ppp secret remove [find where name="alice" service="sstp"]']


def test_update_and_remove_say_when_there_is_no_such_secret(ctx, use):
    router = use(Router(counts=("0",)))
    assert _run(m.mikrotik_update_ppp_secret(ctx, name="ghost", comment="x")) == "PPP secret 'ghost' not found."
    assert _run(m.mikrotik_remove_ppp_secret(ctx, name="ghost", service="l2tp")) == "PPP secret 'ghost' for service 'l2tp' not found."
    assert not router.sent(" set ") and not router.sent("remove [find")


def test_remove_secret_checks_that_it_is_gone(ctx, use):
    use(Router(counts=("1", "1")))
    assert _run(m.mikrotik_remove_ppp_secret(ctx, name="u")).startswith("Failed to remove PPP secret: the device reported no error")
    use(Router(("remove", "not enough permissions (9)")))
    assert _run(m.mikrotik_remove_ppp_secret(ctx, name="u")) == "Failed to remove PPP secret: not enough permissions (9)"


def test_update_secret_that_did_not_land_is_reported(ctx, use):
    use(Router(counts=("1", "0")))
    out = _run(m.mikrotik_update_ppp_secret(ctx, name="u", comment="x"))
    assert out.startswith("Failed to update PPP secret: the device reported no error")
    use(Router(("/ppp secret set", "input does not match any value of profile (/ppp/secret/set (profile); line 1)")))
    assert _run(m.mikrotik_update_ppp_secret(ctx, name="u", profile="nope")).startswith("Failed to update PPP secret: input does not match")


def test_list_profiles(ctx, use):
    router = use(Router(("print detail", ' 0 * name="default" use-encryption=default\n')))
    assert _run(m.mikrotik_list_ppp_profiles(ctx)).startswith("PPP PROFILES:")
    assert router.commands == ["/ppp profile print detail"]


# --------------------------------------------------------------------------------------------- VPN clients

def test_a_new_client_is_enabled_unless_told_otherwise(ctx, use):
    """RouterOS creates a client interface disabled by default, so `disabled=no` has to be sent."""
    router = use(Router())
    out = _run(m.mikrotik_create_vpn_client(ctx, name="sstp-a", connect_to="vpn.example.com", user="u", password="pw"))
    assert out == "SSTP client 'sstp-a' created successfully."
    assert router.sent(" add ") == [
        '/interface sstp-client add name="sstp-a" connect-to="vpn.example.com" user="u" password="pw" disabled=no'
    ]
    assert router.sent("count-only") == [
        '/interface sstp-client print count-only where name="sstp-a" connect-to="vpn.example.com" user="u" password="pw" disabled=no'
    ]


def test_create_client_with_every_field(ctx, use):
    router = use(Router())
    _run(m.mikrotik_create_vpn_client(
        ctx, name="o", connect_to="192.0.2.7", user="u", password="pw", vpn_type="ovpn", port=1195,
        profile="default-encryption", comment="c", disabled=True,
    ))
    assert router.sent(" add ") == [
        '/interface ovpn-client add name="o" connect-to="192.0.2.7" user="u" password="pw" port=1195 '
        'profile="default-encryption" comment="c" disabled=yes'
    ]


def test_create_client_refusals(ctx, use):
    router = use(Router())
    assert _run(m.mikrotik_create_vpn_client(ctx, name="c", connect_to="bad host!;", user="u", password="p")) == "Invalid connect_to host: 'bad host!;'"
    assert _run(m.mikrotik_create_vpn_client(ctx, name="c", connect_to="a.example.com\n/quit", user="u", password="p")).startswith("Invalid connect_to host")
    out = _run(m.mikrotik_create_vpn_client(ctx, name="c", connect_to="vpn.example.com", user="u", password="p", vpn_type="l2tp", port=1701))
    assert out.startswith("L2TP clients have no port setting")
    assert not router.commands

    use(Router(counts=("0",)))
    out = _run(m.mikrotik_create_vpn_client(ctx, name="c", connect_to="vpn.example.com", user="u", password="p"))
    assert out.startswith("Failed to create SSTP client: the device reported no error but")
    use(Router(("add", "failure: already have interface with name c (/interface/sstp-client/add; line 1)")))
    assert _run(m.mikrotik_create_vpn_client(ctx, name="c", connect_to="vpn.example.com", user="u", password="p")).startswith(
        "Failed to create SSTP client: failure: already have interface"
    )


def test_update_client(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_update_vpn_client(ctx, name="c", connect_to="primary.example.com", port=443, disabled=False))
    assert out == "SSTP client 'c' updated successfully."
    assert router.sent(" set ") == ['/interface sstp-client set [find where name="c"] connect-to="primary.example.com" port=443 disabled=no']
    assert router.sent("count-only")[-1] == (
        '/interface sstp-client print count-only where name="c" connect-to="primary.example.com" port=443 disabled=no'
    )
    assert _run(m.mikrotik_update_vpn_client(ctx, name="c")) == "No updates specified."
    assert _run(m.mikrotik_update_vpn_client(ctx, name="c", vpn_type="l2tp", port=1)).startswith("L2TP clients have no port")


def test_update_client_clears_a_comment_without_reading_it_back(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_update_vpn_client(ctx, name="c", comment=""))
    assert out == "SSTP client 'c' updated successfully."
    assert router.sent(" set ") == ['/interface sstp-client set [find where name="c"] comment=""']
    assert not [c for c in router.sent("count-only") if "comment" in c]


def test_update_and_remove_client_say_when_there_is_none(ctx, use):
    router = use(Router(counts=("0",)))
    assert _run(m.mikrotik_update_vpn_client(ctx, name="ghost", user="u")) == "SSTP client 'ghost' not found."
    assert _run(m.mikrotik_remove_vpn_client(ctx, name="ghost", vpn_type="ovpn")) == "OVPN client 'ghost' not found."
    assert not router.sent(" set ") and not router.sent(" remove ")


def test_remove_client_checks_that_it_is_gone(ctx, use):
    router = use(Router(counts=("1", "0")))
    assert _run(m.mikrotik_remove_vpn_client(ctx, name="c")) == "SSTP client 'c' removed successfully."
    assert router.sent(" remove ") == ['/interface sstp-client remove [find where name="c"]']
    use(Router(counts=("1", "1")))
    assert _run(m.mikrotik_remove_vpn_client(ctx, name="c")).startswith("Failed to remove SSTP client: the device reported no error")


def test_list_clients_hides_a_password(ctx, use):
    use(Router(("print detail", ' 0 name="c" user="u" password="leak"\n')))
    out = _run(m.mikrotik_list_vpn_clients(ctx, vpn_type="l2tp"))
    assert out.startswith("L2TP CLIENT INTERFACES:") and "leak" not in out
    use(Router(("print detail", LEGEND)))
    assert _run(m.mikrotik_list_vpn_clients(ctx)) == "No SSTP client interfaces found."


def test_monitor_client_tells_missing_from_silent(ctx, use):
    status = "  status: connected\n  uptime: 10h\n"
    router = use(Router(("monitor", status)))
    out = _run(m.mikrotik_monitor_vpn_client(ctx, name="c"))
    assert out == "SSTP CLIENT STATUS (c):\n\nstatus: connected\n  uptime: 10h"
    assert router.sent("monitor") == ['/interface sstp-client monitor [find name="c"] once']
    use(Router(counts=("0",)))
    assert _run(m.mikrotik_monitor_vpn_client(ctx, name="ghost")) == "SSTP client 'ghost' not found."
    use(Router(("monitor", "")))
    assert _run(m.mikrotik_monitor_vpn_client(ctx, name="c")) == "SSTP client 'c': the monitor returned no status."


# --------------------------------------------------------------------------------------------- VPN servers

def test_get_server_settings(ctx, use):
    router = use(Router(("print", "enabled: yes\nport: 444\ndefault-profile: default-encryption\n")))
    out = _run(m.mikrotik_get_vpn_server_settings(ctx, vpn_type="sstp"))
    assert out.startswith("SSTP SERVER SETTINGS:") and "port: 444" in out
    assert router.commands == ["/interface sstp-server server print"]
    use(Router(("print", "")))
    assert _run(m.mikrotik_get_vpn_server_settings(ctx, vpn_type="l2tp")) == "No L2TP server configuration found."


def test_get_server_settings_hides_a_secret_the_router_prints(ctx, use):
    use(Router(("print", "enabled: no\nuse-ipsec: yes\nipsec-secret: s3cret-value\n")))
    out = _run(m.mikrotik_get_vpn_server_settings(ctx, vpn_type="l2tp"))
    assert "s3cret-value" not in out and "ipsec-secret: ***" in out


def test_get_openvpn_servers_lists_the_named_ones(ctx, use):
    """On RouterOS 7 the OpenVPN server is a list; none is configured by default."""
    router = use(Router(("print", 'Flags: X - DISABLED\n 0 X name="ovpn1" port=1194 mode=ip\n')))
    assert 'name="ovpn1"' in _run(m.mikrotik_get_vpn_server_settings(ctx, vpn_type="ovpn", name="ovpn1"))
    assert router.commands == ['/interface ovpn-server server print where name="ovpn1"']
    use(Router(("print", "")))
    assert _run(m.mikrotik_get_vpn_server_settings(ctx, vpn_type="ovpn")) == "No OVPN server configuration found."


def test_update_server_settings_reads_each_value_back(ctx, use):
    router = use(Router((':put ("', "enabled=true\r\nport=444\r\ndefault-profile=default-encryption\r\ncertificate=srv-cert")))
    out = _run(m.mikrotik_update_vpn_server_settings(
        ctx, vpn_type="sstp", enabled=True, port=444, default_profile="default-encryption", certificate="srv-cert",
    ))
    assert out == "SSTP server settings updated successfully."
    assert router.sent(" set ") == [
        '/interface sstp-server server set enabled=yes port=444 default-profile="default-encryption" certificate="srv-cert"'
    ]
    assert ':put ("port=" . [:tostr [/interface sstp-server server get port]])' in router.sent(':put ("')[0]


def test_update_server_settings_that_did_not_land_is_reported(ctx, use):
    use(Router((':put ("', "enabled=false")))
    out = _run(m.mikrotik_update_vpn_server_settings(ctx, vpn_type="sstp", enabled=True))
    assert out == "Failed to update SSTP server settings: the device reported no error but the new values are not present."
    use(Router(("set", "input does not match any value of certificate (/interface/sstp-server/server/set (certificate); line 1)")))
    assert _run(m.mikrotik_update_vpn_server_settings(ctx, certificate="nope")).startswith("Failed to update SSTP server settings: input does not match")
    assert _run(m.mikrotik_update_vpn_server_settings(ctx)) == "No updates specified."


def test_update_openvpn_server_by_name_uses_disabled(ctx, use):
    router = use(Router())
    out = _run(m.mikrotik_update_vpn_server_settings(ctx, vpn_type="ovpn", name="ovpn1", enabled=True, port=1195))
    assert out == "OVPN server settings updated successfully."
    assert router.sent(" set ") == ['/interface ovpn-server server set [find where name="ovpn1"] disabled=no port=1195']
    assert router.sent("count-only")[-1] == '/interface ovpn-server server print count-only where name="ovpn1" disabled=no port=1195'
    use(Router(counts=("0",)))
    assert _run(m.mikrotik_update_vpn_server_settings(ctx, vpn_type="ovpn", name="ghost", enabled=False)) == "OVPN server 'ghost' not found."


def test_server_settings_that_cannot_work_are_refused_before_anything_is_sent(ctx, use):
    router = use(Router())
    assert "pass name" in _run(m.mikrotik_update_vpn_server_settings(ctx, vpn_type="ovpn", enabled=True))
    assert "name is only for OpenVPN" in _run(m.mikrotik_update_vpn_server_settings(ctx, vpn_type="sstp", name="x", enabled=True))
    assert "no port or certificate" in _run(m.mikrotik_update_vpn_server_settings(ctx, vpn_type="l2tp", port=1701))
    assert "no port or certificate" in _run(m.mikrotik_update_vpn_server_settings(ctx, vpn_type="l2tp", certificate="c"))
    assert not router.commands


def test_the_tools_are_annotated_for_what_they_do():
    from mcp_mikrotik.app import mcp

    hints = {t.name: t.annotations for t in mcp._tool_manager.list_tools()}
    for name in ("create_ppp_secret", "create_vpn_client"):
        assert hints[name].idempotent_hint is False and hints[name].destructive_hint is False, name
    for name in ("update_ppp_secret", "update_vpn_client", "update_vpn_server_settings"):
        assert hints[name].idempotent_hint is True, name
    for name in ("remove_ppp_secret", "remove_vpn_client", "disconnect_ppp_session"):
        assert hints[name].destructive_hint is True, name
    for name in ("list_ppp_active", "get_ppp_active", "list_ppp_secrets", "get_ppp_secret", "list_ppp_profiles",
                 "list_vpn_clients", "monitor_vpn_client", "get_vpn_server_settings"):
        assert hints[name].read_only_hint is True, name
