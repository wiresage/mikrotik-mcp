# Certificates

Tools for the certificates a router holds (`/certificate`), its revocation lists (`/certificate crl`) and the global
certificate settings (`/certificate settings`). Names are matched exactly and may contain spaces.

A certificate is made in two steps: `create_certificate` makes a template, `sign_certificate` turns it into a
certificate. `request_acme_certificate` and `import_certificate` bring one in from outside.

## `check_certificate_expiry`

Reports what needs attention: expired certificates, those expiring within `days` (default 30), and those whose ACME
renewal fails. The rest are listed as valid, or as not signed (templates). The router decides what is expired.

```
check_certificate_expiry()
check_certificate_expiry(days=14)
```

## `list_certificates` and `get_certificate`

```
list_certificates(expired_only=True)
list_certificates(ca_only=True, name_filter="vpn")     # name_filter is a RouterOS regular expression
get_certificate(name="web server")
```

## `create_certificate` and `sign_certificate`

- `key_usage` is a comma-separated list. A CA needs `"key-cert-sign,crl-sign"`; a server certificate `"tls-server"`.
- `subject_alt_name` looks like `"DNS:router.lan,IP:192.168.88.1"`.
- `sign_certificate` signs with the CA named in `ca`, or self-signs without it.

```
create_certificate(name="lan-ca", common_name="lan-ca", key_usage="key-cert-sign,crl-sign", days_valid=3650)
sign_certificate(name="lan-ca")
create_certificate(name="web", common_name="router.lan", key_usage="tls-server", subject_alt_name="DNS:router.lan")
sign_certificate(name="web", ca="lan-ca")
```

## `request_acme_certificate`

Requests a certificate from Let's Encrypt, or from the ACME server in `directory_url`, and follows the request for up
to half a minute. It reports success only when the router holds the signed certificate; otherwise it says what failed,
or that the request is still running.

- The router must be reachable from the internet on port 80 for every name in `domain_names`.
- The router accepts the ACME server's terms of service, and the names become public in certificate transparency logs.

```
request_acme_certificate(domain_names=["vpn.example.com"])
request_acme_certificate(domain_names=["vpn.example.com"], name="vpn",
                         directory_url="https://acme-staging-v02.api.letsencrypt.org/directory")
```

## `import_certificate` and `export_certificate`

Both work with files on the router; `upload_file` and `download_file` move them.

- `import_certificate` reports how many certificates and keys the router took in. A wrong passphrase, a duplicate or an
  unrelated file is reported as a failure. Imported certificates are trusted, and RouterOS deletes the imported file.
- `export_certificate` writes `<file_name>.crt` (and `.key`), or `<file_name>.p12` with `type="pkcs12"`. The private key
  is included only with `export_passphrase` (at least 8 characters).

```
import_certificate(file_name="server.p12", passphrase="...")
export_certificate(name="lan-ca", file_name="lan-ca")                                  # certificate only
export_certificate(name="web", file_name="web", export_passphrase="...", type="pkcs12")  # with the private key
```

## `update_certificate` and `remove_certificate`

`update_certificate` renames a certificate or sets whether it is trusted. `remove_certificate` deletes it together with
its private key.

RouterOS deletes everything a CA signed on the router together with that CA: the certificates it issued, the ones those
issued, and all their private keys. `remove_certificate` therefore refuses such a CA and names what would go with it;
pass `remove_issued=True` to remove them all. Removing an imported CA that the router never signed with leaves other
certificates alone.

```
update_certificate(name="web", new_name="web-old", trusted=False)
remove_certificate(name="web-old")
```

## `list_crl`, `get_certificate_settings` and `update_certificate_settings`

- `crl_use`, `crl_download`, `crl_store` (`"ram"` or `"system"`) control revocation lists.
- `builtin_trust_store` says which router services trust the built-in certificate authorities: `"default"`, `"all"` or
  a list such as `"fetch,dns"`.

```
get_certificate_settings()
update_certificate_settings(crl_use=True, crl_download=True)
```
