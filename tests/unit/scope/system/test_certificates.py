"""Unit tests for certificates (/certificate). The router answers below are copied from RouterOS 7.25 and 7.24."""

import asyncio

import pytest

from mcp_mikrotik.scope._shared.quoting import ros_quoted
from mcp_mikrotik.scope.system import certificates


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def device(monkeypatch):
    """Records every command; `answers` maps a part of a command to what the router prints (a list: one per call)."""

    class Device:
        def __init__(self):
            self.commands, self.redacted, self.answers = [], [], {}

        async def __call__(self, command, _ctx, device=None, redact=None):
            self.commands.append(command)
            self.redacted.extend(redact or [])
            for part, answer in self.answers.items():
                if part in command:
                    return answer.pop(0) if isinstance(answer, list) else answer
            return ""

    fake = Device()
    monkeypatch.setattr(certificates, "execute_mikrotik_command", fake, raising=True)
    monkeypatch.setattr(certificates, "_ACME_POLL_SECONDS", 0)
    return fake


EXISTS = {'count-only where name="web"': "1"}
MISSING = {'count-only where name="web"': "0"}
PROGRESS = "progress: |\r\n\r\n  progress: done"
ROW = 'Flags: K - PRIVATE-KEY; E - EXPIRED\n 0  KE name="web" trust-store=all'
NOT_PERMITTED = "not enough permissions (9) (/certificate/add; line 1)"


# --- reading -----------------------------------------------------------------

def test_list_filters(device, ctx):
    device.answers["print detail"] = ROW
    out = _run(certificates.mikrotik_list_certificates(ctx, name_filter="web", expired_only=True, ca_only=True))
    assert device.commands == ['/certificate print detail where name~"web" expired=yes authority=yes']
    assert out == f"CERTIFICATES:\n\n{ROW}"


@pytest.mark.parametrize("answer", ["", "Flags: K - PRIVATE-KEY\n"])
def test_list_nothing(device, ctx, answer):
    device.answers["print detail"] = answer
    assert _run(certificates.mikrotik_list_certificates(ctx)) == "No certificates found."


def test_list_refused(device, ctx):
    device.answers["print detail"] = NOT_PERMITTED
    assert _run(certificates.mikrotik_list_certificates(ctx)).startswith("Failed to read certificates")


def test_get_takes_names_with_spaces(device, ctx):
    device.answers["print detail"] = ""
    out = _run(certificates.mikrotik_get_certificate(ctx, name='my "web" cert'))
    assert out == "Certificate 'my \"web\" cert' not found."
    assert device.commands == ['/certificate print detail where name="my \\"web\\" cert"']


# --- expiry ------------------------------------------------------------------

def _sections(report):
    return {block.split(" (")[0]: block for block in report.split("\n\n")[1:]}


def test_expiry_report_uses_what_the_router_decides(device, ctx):
    device.answers[":foreach"] = "\r\n".join([
        # expired | fingerprint length | expires soon | time left | invalid-after | ACME status | name
        "true|64|false||2020-01-02 00:00:00||old server",
        "|64|true|1w2d23:59:24|2026-12-23 19:09:12||soon",
        "|64|false|4w1d23:59:23|2027-01-12 19:09:11||later",
        "true|0|false||1970-01-01 00:00:00|acme update failed - network error|acme dead",
        "|64|false|9w00:00:00|2027-02-01 00:00:00|acme update failed - network error|acme stale",
        "|0|false||||a|template",
    ])
    out = _run(certificates.mikrotik_check_certificate_expiry(ctx, days=15))

    assert "$e <= 15d" in device.commands[0]
    sections = _sections(out)
    assert sections["EXPIRED"] == "EXPIRED (1):\n- old server: valid until 2020-01-02 00:00:00"
    assert "soon: valid until 2026-12-23 19:09:12, 1w2d23:59:24 left" in sections["EXPIRING within 15 days"]
    assert "later" in sections["Valid"]
    assert "- acme dead [ACME: acme update failed - network error]" in sections["ACME FAILING"]
    assert "acme stale" in sections["ACME FAILING"]
    assert "- a|template" in sections["Not signed"]


def test_expiry_report_when_all_is_well(device, ctx):
    device.answers[":foreach"] = "|64|false|9w00:00:00|2027-02-01 00:00:00||web"
    out = _run(certificates.mikrotik_check_certificate_expiry(ctx))
    assert "No certificate is expired, expiring within 30 days or failing ACME renewal." in out


@pytest.mark.parametrize("answer, expected", [
    ("", "No certificates found on the device."),
    (NOT_PERMITTED, f"Failed to check certificate expiry: {NOT_PERMITTED}"),
])
def test_expiry_report_without_rows(device, ctx, answer, expected):
    device.answers[":foreach"] = answer
    assert _run(certificates.mikrotik_check_certificate_expiry(ctx)) == expected


# --- create and sign ---------------------------------------------------------

def test_create(device, ctx):
    device.answers.update(EXISTS)
    out = _run(certificates.mikrotik_create_certificate(
        ctx, name="web", common_name="router.lan", key_usage="tls-server,tls-client",
        subject_alt_name="DNS:router.lan,IP:192.168.88.1", days_valid=90, trusted=True,
    ))
    assert device.commands[0] == (
        '/certificate add name="web" common-name="router.lan" key-size=2048 days-valid=90 '
        'key-usage=tls-server,tls-client subject-alt-name="DNS:router.lan,IP:192.168.88.1" trusted=yes'
    )
    assert out.startswith("Certificate template 'web' created successfully.")


def test_create_refused_or_missing(device, ctx):
    device.answers["certificate add"] = "failure: Name exists, please choose another!"
    out = _run(certificates.mikrotik_create_certificate(ctx, name="web", common_name="x"))
    assert out == "Failed to create certificate: failure: Name exists, please choose another!"

    device.answers = dict(MISSING)
    assert "is not on the router" in _run(certificates.mikrotik_create_certificate(ctx, name="web", common_name="x"))


def test_create_checks_key_usage(device, ctx):
    out = _run(certificates.mikrotik_create_certificate(ctx, name="web", common_name="x", key_usage="tls-server; /quit"))
    assert out.startswith("Invalid key_usage") and not device.commands


def test_sign(device, ctx):
    device.answers.update(EXISTS | {"certificate sign": PROGRESS, "fingerprint": "ab12"})
    out = _run(certificates.mikrotik_sign_certificate(ctx, name="web", ca="my ca"))
    assert '/certificate sign [find name="web"] ca="my ca"' in device.commands
    assert out == "Certificate 'web' signed successfully."


@pytest.mark.parametrize("answer, fingerprint, expected", [
    ("failure: CA not found", "", "Failed to sign certificate: failure: CA not found"),
    (f"{PROGRESS}\r\nfailure: CA not found", "", "Failed to sign certificate: failure: CA not found"),
    ("failure: At least one field specifying certificate name must be set!", "ab12", "('web' is already signed)"),
    (PROGRESS, "", "the router did not sign 'web'"),
])
def test_sign_failures(device, ctx, answer, fingerprint, expected):
    device.answers.update(EXISTS | {"certificate sign": answer, "fingerprint": fingerprint})
    out = _run(certificates.mikrotik_sign_certificate(ctx, name="web"))
    assert out.startswith("Failed to sign") and expected in out


# --- update and remove -------------------------------------------------------

def test_update_reads_the_change_back(device, ctx):
    device.answers.update(EXISTS | {'count-only where name="web2"': "1", "trusted]": ""})
    out = _run(certificates.mikrotik_update_certificate(ctx, name="web", trusted=False, new_name="web2"))
    assert '/certificate set [find name="web"] trusted=no name="web2"' in device.commands
    assert out == "Certificate 'web2' updated successfully."


def test_update_that_changes_nothing_fails(device, ctx):
    device.answers.update(EXISTS | {"trusted]": ""})
    out = _run(certificates.mikrotik_update_certificate(ctx, name="web", trusted=True))
    assert out == "Failed to update certificate: trusted did not change on 'web'."


@pytest.mark.parametrize("tool, kwargs", [
    (certificates.mikrotik_update_certificate, {"trusted": True}),
    (certificates.mikrotik_remove_certificate, {}),
    (certificates.mikrotik_sign_certificate, {}),
    (certificates.mikrotik_export_certificate, {"file_name": "backup"}),
])
def test_a_missing_certificate_is_not_written_to(device, ctx, tool, kwargs):
    device.answers.update(MISSING)
    assert _run(tool(ctx, name="web", **kwargs)) == "Certificate 'web' not found."
    assert device.commands == ['/certificate print count-only where name="web"']


def test_update_needs_something_to_change(device, ctx):
    assert _run(certificates.mikrotik_update_certificate(ctx, name="web")) == "No updates specified."
    assert not device.commands


def test_remove(device, ctx):
    device.answers['count-only where name="web"'] = ["1", "0"]
    assert _run(certificates.mikrotik_remove_certificate(ctx, name="web")) == "Certificate 'web' removed successfully."
    assert '/certificate remove [find name="web"]' in device.commands


@pytest.mark.parametrize("answer, expected", [
    (NOT_PERMITTED, f"Failed to remove certificate: {NOT_PERMITTED}"),
    ("", "Failed to remove certificate: 'web' is still on the router."),
])
def test_remove_failures(device, ctx, answer, expected):
    device.answers.update(EXISTS | {"certificate remove": answer})
    assert _run(certificates.mikrotik_remove_certificate(ctx, name="web")) == expected


def _issued(ca, *names):
    return {f'find where ca="{ca}"': "".join(f"issued={n}\r\n" for n in names)}


def test_a_ca_that_issued_certificates_is_not_removed_by_accident(device, ctx):
    """RouterOS 7.24 and 7.25 delete what a CA signed, keys included, when the CA is removed."""
    device.answers.update(EXISTS | _issued("web", "server", "sub ca") | _issued("sub ca", "vpn"))
    answer = _run(certificates.mikrotik_remove_certificate(ctx, name="web"))
    assert answer.startswith("Failed to remove certificate: 'web' issued 'server', 'sub ca', 'vpn'.")
    assert "remove_issued=true" in answer
    assert not any("certificate remove" in c for c in device.commands)


def test_remove_issued_removes_the_ca_and_names_what_went_with_it(device, ctx):
    device.answers.update(_issued("web", "server") | {
        'count-only where name="web"': ["1", "0"], 'count-only where name="server"': "0"})
    answer = _run(certificates.mikrotik_remove_certificate(ctx, name="web", remove_issued=True))
    assert answer == "Certificate 'web' removed successfully. RouterOS also removed what it had issued: 'server'."
    assert '/certificate remove [find name="web"]' in device.commands


@pytest.mark.parametrize("remove_issued", [False, True])
def test_remove_stops_when_what_it_issued_cannot_be_read(device, ctx, remove_issued):
    device.answers.update(EXISTS | {"find where ca=": NOT_PERMITTED})
    answer = _run(certificates.mikrotik_remove_certificate(ctx, name="web", remove_issued=remove_issued))
    assert answer.startswith("Failed to remove certificate: could not check") and NOT_PERMITTED in answer
    assert not any("certificate remove" in c for c in device.commands)


# --- ACME --------------------------------------------------------------------

def _acme(ctx, **kwargs):
    return _run(certificates.mikrotik_request_acme_certificate(ctx, domain_names=["vpn.example.com"], **kwargs))


def test_acme_command_and_success(device, ctx):
    device.answers[":local c"] = [
        "true||1970-01-01 00:00:00|requesting validation",
        "|ab12|2027-01-02 19:11:22|next update at 2026-12-29T14:23:22Z",
    ]
    out = _run(certificates.mikrotik_request_acme_certificate(
        ctx, domain_names=["vpn.example.com", "www.example.com"], directory_url="https://acme.test/dir",
    ))
    assert device.commands[0] == (
        '/certificate add-acme domain-names="vpn.example.com,www.example.com" name="acme_cert_vpn.example.com" '
        'directory-url="https://acme.test/dir"'
    )
    assert out == "ACME certificate 'acme_cert_vpn.example.com' issued successfully, valid until 2027-01-02 19:11:22."


@pytest.mark.parametrize("state, expected", [
    ("true||1970-01-01 00:00:00|failed to create new order", "ACME request failed: failed to create new order."),
    ("true||1970-01-01 00:00:00|acme update failed - network error", "ACME request failed: acme update failed"),
    ("true||1970-01-01 00:00:00|requesting authorization", "is still in progress (status: requesting authorization)"),
    ("no such item", "Failed to read the ACME request"),
])
def test_acme_does_not_claim_success(device, ctx, state, expected):
    device.answers[":local c"] = state
    out = _acme(ctx, name="web")
    assert expected in out and "successfully" not in out


def test_acme_refused(device, ctx):
    device.answers["add-acme"] = "failure: name must be unique!"
    assert _acme(ctx) == "Failed to request ACME certificate: failure: name must be unique!"
    assert len(device.commands) == 1


@pytest.mark.parametrize("kwargs, expected", [
    ({"domain_names": []}, "No domain names given."),
    ({"domain_names": ["bad domain;!"]}, "Invalid domain name"),
    ({"domain_names": ["vpn.example.com", "single"]}, "Invalid domain name: 'single'"),
    ({"domain_names": ["vpn.example.com"], "directory_url": "ftp://x"}, "Invalid directory_url"),
])
def test_acme_input(device, ctx, kwargs, expected):
    out = _run(certificates.mikrotik_request_acme_certificate(ctx, **kwargs))
    assert out.startswith(expected) and not device.commands


# --- import and export -------------------------------------------------------

def _counters(certificates_=0, keys=0, decryption_failures=0):
    return (
        f"     certificates-imported: {certificates_}\r\n     private-keys-imported: {keys}\r\n            "
        f"files-imported: {keys}\r\n       decryption-failures: {decryption_failures}\r\n  keys-with-no-certificate: 0"
    )


PASSPHRASE = 'pa$$ "word"'


def test_import(device, ctx):
    device.answers["certificate import"] = _counters(1, 1)
    out = _run(certificates.mikrotik_import_certificate(ctx, file_name="web.p12", passphrase=PASSPHRASE))
    assert device.commands == [f'/certificate import file-name="web.p12" passphrase="{ros_quoted(PASSPHRASE)}"']
    assert out == "Imported successfully from 'web.p12': 1 certificate(s), 1 private key(s)."
    # the log sees the escaped form, so that one has to be redacted too
    assert device.redacted == [PASSPHRASE, ros_quoted(PASSPHRASE)]


def test_import_without_a_passphrase_does_not_prompt(device, ctx):
    device.answers["certificate import"] = _counters(1)
    _run(certificates.mikrotik_import_certificate(ctx, file_name="ca.crt"))
    assert device.commands == ['/certificate import file-name="ca.crt" passphrase=""']


@pytest.mark.parametrize("answer, expected", [
    (_counters(), "RouterOS took in nothing"),
    (_counters(decryption_failures=1), "wrong passphrase."),
    ("input does not match any value of file-name", "input does not match any value of file-name"),
    (NOT_PERMITTED, NOT_PERMITTED),
])
def test_import_failures(device, ctx, answer, expected):
    device.answers["certificate import"] = answer
    out = _run(certificates.mikrotik_import_certificate(ctx, file_name="web.key", passphrase="wrong-one"))
    assert out.startswith("Failed to import 'web.key'") and expected in out


@pytest.mark.parametrize("kwargs, has_key, files, words", [
    ({}, "true", ["out.crt"], "without the private key (give export_passphrase"),
    ({"export_passphrase": PASSPHRASE}, "true", ["out.crt", "out.key"], "with its private key"),
    ({"export_passphrase": PASSPHRASE}, "false", ["out.crt"], "the router has none"),
    ({"export_passphrase": PASSPHRASE, "type": "pkcs12"}, "true", ["out.p12"], "with its private key"),
])
def test_export_says_what_it_wrote(device, ctx, kwargs, has_key, files, words):
    device.answers.update(EXISTS | {"private-key]": has_key, "/file find": "1"})
    out = _run(certificates.mikrotik_export_certificate(ctx, name="web", file_name="out", **kwargs))
    assert out.startswith(f"Certificate 'web' exported successfully to {', '.join(files)}, ") and words in out
    looked_for = [command for command in device.commands if "/file find" in command]
    assert [name in command for name, command in zip(files, looked_for)] == [True] * len(files)
    if "export_passphrase" in kwargs:
        assert device.redacted == [PASSPHRASE, ros_quoted(PASSPHRASE)]


@pytest.mark.parametrize("answers, expected", [
    ({"export-certificate": "failure: Templates are not exportable!"}, "Templates are not exportable!"),
    ({"/file find": "0"}, "RouterOS wrote no file 'out.crt'."),
])
def test_export_failures(device, ctx, answers, expected):
    device.answers.update(EXISTS | answers)
    out = _run(certificates.mikrotik_export_certificate(ctx, name="web", file_name="out"))
    assert out.startswith("Failed to export") and expected in out


# --- CRL and settings --------------------------------------------------------

def test_crl(device, ctx):
    assert _run(certificates.mikrotik_list_crl(ctx)) == "No CRL entries found."
    device.answers["crl print"] = ' 0   url="http://crl.example.com/ca.crl"'
    assert "crl.example.com" in _run(certificates.mikrotik_list_crl(ctx))


def test_get_settings(device, ctx):
    device.answers["settings print"] = "  crl-use: no\r\n  crl-store: ram"
    assert _run(certificates.mikrotik_get_certificate_settings(ctx)).startswith("CERTIFICATE SETTINGS:")
    device.answers["settings print"] = NOT_PERMITTED
    assert _run(certificates.mikrotik_get_certificate_settings(ctx)).startswith("Failed to read")


def test_update_settings(device, ctx):
    device.answers[":put ("] = "true|false|system|dns,fetch"
    out = _run(certificates.mikrotik_update_certificate_settings(
        ctx, crl_download=True, crl_use=False, crl_store="system", builtin_trust_store="fetch,dns",
    ))
    assert device.commands[0] == (
        "/certificate settings set crl-download=yes crl-use=no crl-store=system builtin-trust-store=fetch,dns"
    )
    assert out == "Certificate settings updated successfully."


@pytest.mark.parametrize("answers, expected", [
    ({"settings set": "input does not match any value of builtin-trust-store"}, "input does not match"),
    ({":put (": "default"}, "they did not change"),
])
def test_update_settings_failures(device, ctx, answers, expected):
    device.answers.update(answers)
    out = _run(certificates.mikrotik_update_certificate_settings(ctx, builtin_trust_store="nonsense"))
    assert out.startswith("Failed to update certificate settings") and expected in out


def test_update_settings_input(device, ctx):
    assert _run(certificates.mikrotik_update_certificate_settings(ctx)) == "No updates specified."
    out = _run(certificates.mikrotik_update_certificate_settings(ctx, builtin_trust_store="fetch dns"))
    assert out.startswith("Invalid builtin_trust_store") and not device.commands
