---
id: 07-security/security-process
title: Security process and public lessons
summary: How vulnerability reports are handled, what must never be said in public, and the security hardening that is already public and merged.
tags: [security, process, code-review]
as_of: 2026-11-30
sources: [SECURITY.md, AGENTS.md "Security considerations", "#85", "#88", "#145", "#150", "#156", "#159", "#160", "#169", "#190", "#196", "#199", "#240"]
---

# Security process and public lessons

## Reporting and handling

- `SECURITY.md` (since #199, issue #150) sends vulnerability reports to GitHub's **private vulnerability
  reporting** for this repository and asks reporters not to open public issues. It also states plainly
  that the HTTP transports have no caller authentication of their own and that `--read-only` filters the
  tool catalogue rather than sandboxing the server.
- Answering reporters, accepting or publishing advisories, and requesting CVEs are the owner's decisions.
- **Never discuss a private report in public:** not in issues, PR comments, commit messages, release
  notes or this memory. That includes advisory ids, reporters, affected tools and proof-of-concept input.
  This memory deliberately contains no details of private reports. If a public PR fixes a privately
  reported problem, describe the fix in general terms.
- Secret scanning and push protection are on for the repository (they were switched off by the transfer
  to the organisation and switched on again on 2026-10-11).

## Rules that keep the server safe (from `AGENTS.md`)

- Everything interpolated into a RouterOS command is model-controlled input: validate it with a regular
  expression or quote it with `ros_quoted`.
- The connector logs every command to the server log and the client. Secrets go into `redact=`; never
  into `ctx.info`, fixtures or docs.
- Inventory and `.env` files hold credentials and are never committed; `inventory.example.yml` is the template.
- A tool that can return secrets must work with `--sensitive-hiding` or be hidden in that mode.

## Public hardening already merged

| Change | PR |
|---|---|
| Warning when a plaintext password is passed inside a container | #85 |
| Host/Origin allowlist for the HTTP transports (DNS-rebinding protection) | #88 |
| Read-only mode (a catalogue filter, honest annotations required) | #145 |
| Client IP allowlist for the HTTP transports | #160 |
| Sensitive hiding (redaction and hidden tools) | #159 |
| Enum values quoted in list filters | #169 |
| Values that must never be logged, declared per tool | #156 |
| IPsec keys redacted | #190 |
| Free text escaped in every write tool | #196 |

Open and public: #240 (`lucasholman`) proposes making it impossible for any tool argument to become a
command. Review notes so far are in [../05-code-review/pr-history.md](../05-code-review/pr-history.md).

## For reviewers

The injection class to look for is described in
[../05-code-review/defect-patterns.md](../05-code-review/defect-patterns.md) (pattern 2) and the
quoting rules in [../03-routeros/quoting-and-escaping.md](../03-routeros/quoting-and-escaping.md).
Post such findings as review comments only when they concern the PR's own new code. Anything that
affects released versions goes to the owner privately first.
