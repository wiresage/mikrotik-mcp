---
id: 01-history/decisions
title: Decision log
summary: The design and process decisions behind the current code, with dates, reasons and the PRs that carry them.
tags: [history, decisions, architecture, process]
as_of: 2026-12-20
sources: ["#47", "#56", "#59", "#85", "#88", "#162", "#180", "#192", "#197", "#224", "#245", "#248", "#249", "#259", "#265"]
---

# Decision log

Newest last. Each entry: what was decided, why, and where it lives. If code and an entry disagree, the
code is current and the entry is history.

### 2026-05-25: short tool descriptions, hints only where needed (#59)
Tool docstrings are sent with every request, so they were trimmed and title annotations added. Hints were
then added back only where a model would otherwise fail its first call and retry, which costs more tokens
than the hint. Now an `AGENTS.md` rule: one-sentence docstring, `Notes:` only for the non-obvious.

### 2026-05-30: no ML prompt-injection filter (issue #53)
An LLM Guard based filter was tried and dropped: it pulls in PyTorch and a model (about 700 MB) for every
user, which is out of proportion for an MCP server. A zero-dependency per-field allowlist was discussed,
then the issue was closed. The project protects commands instead: every value that reaches a RouterOS
command is validated or quoted (#169, #196, `AGENTS.md` "Security considerations").

### 2026-05-30: warn about plaintext passwords in containers (#85, issue #50)
The server does not manage secrets itself. When it runs in a container with a plaintext password, it logs
a warning at start-up, and `SECURITY.md` explains the safer options.

### 2026-06-04: no HEALTHCHECK in the image; a Host/Origin allowlist instead (#88, issue #86)
The reported failure was not about health checks but about the HTTP transports rejecting requests whose
Host header was not localhost (DNS-rebinding protection) when run behind Docker or a proxy. The fix is a
configurable allowlist. Health checks belong to the orchestrator; `GET /health` exists for liveness only.

### 2026-06-04: image tags follow the release version (#89)
`ghcr.io/wiresage/mikrotik-mcp:<x.y.z>` always matches the PyPI release.

### 2026-08-05: mcp 2.0 (#102)
`FastMCP` became `MCPServer`; the dependency is `mcp>=2,<3`.

### 2026-08-09: multi-device inventory in YAML (#56, issue #44)
YAML, because network engineers work in YAML. A single device can still be configured inline. Every tool
takes `device`. Each command opens its own SSH connection, so concurrent sessions never share a client
(the owner asked for this after asking whether sessions shared one instance).

### 2026-08-12: branch naming (#122)
`<type>/issue-<number>-<desc>`, literal `#` without an issue.

### 2026-08-22: stacked PRs go to master
PRs that targeted a long-lived fix branch (`fix/issue-104-...`) were retargeted to `master`. Every PR
targets `master` and carries one concern.

### 2026-08-23: SSH stays the transport (issue #140)
Using the RouterOS API (port 8728) instead of SSH was discussed and not adopted.

### 2026-09-26: release only on shipped changes (#162)
Docs, tests, workflows and markdown never release. The path list is kept identical in `publish.yml` and
`docker-publish.yml`, so PyPI and the image always match.

### 2026-10-11: move to the wiresage organisation (#166, #167)
The move PR changed only owner references, at the owner's request. PyPI trusted publishing was
re-registered for the organisation, the registry name became `io.github.wiresage/mikrotik-mcp`, and the
old registry entry was deprecated.

### 2026-10-18: one release at a time (#180)
Release workflows are queued; a waiting release is cancelled in favour of the newest, which ships
everything merged so far.

### 2026-10-26: uv with a committed lockfile (#47)
The owner questioned committing a large `uv.lock`. It stayed because it pins exactly what CI and the
image install, while `pyproject.toml` keeps ranges for pip and uvx users. CI fails a PR with a stale lock.
The contributor's 13 commits could not be rebase-merged (early commits conflicted), so the PR was
collapsed into one commit authored by the contributor, which also kept a `feat` line in the history
from raising the minor version.

### 2026-11-01: security reports go to private vulnerability reporting (#199)
`SECURITY.md` points to GitHub's private reporting and asks people not to open public issues.

### 2026-11-04: the API coverage manifest is the source of truth (#192)
Every PR that adds or changes a tool updates `docs/api-coverage.yml` and regenerates
`docs/api-coverage.md`. CI fails when a registered tool is not declared. The owner accepted the extra
work for contributors as the price of an honest coverage picture.

### 2026-11-03: `@claude` explainer videos, with a split publish job (#197)
The first version gave the `@claude` session a shell and web access while it read untrusted PR text. The
merged version limits Claude's shell to a pinned script, pins the plugin by commit, and publishes from a
separate job that holds no model credentials.

### 2026-11-18: one package per feature area (#224, issue #222)
Twelve flat areas, no compatibility shims. Area `__init__.py` files import one module per line, which
ended a recurring class of merge conflicts on a shared import line. One reference page per module. The
layout is enforced by `tests/unit/scope/test_layout.py`.

### 2026-11-19: write tools must tell the truth (#245)
Any output from a write is a refusal; a set or remove through `[find]` that matches nothing must say
"not found"; success is reported only after the change is confirmed on the router. One contract test
covers the whole registry, so new tools are held to it automatically.

### 2026-11-22: design authority to the maintainer agent
See [../00-onboarding/roles-and-working-agreements.md](../00-onboarding/roles-and-working-agreements.md).

### 2026-11-22: naming enforced by a test (#248)
`tests/unit/scope/test_tool_names.py`: no tool is registered under a `mikrotik_` name, the function is
`mikrotik_<tool name>`, names are snake_case.

### 2026-11-22: errors are text, except safe mode (#249 review)
Tools return text, including refusals. Only `enable_safe_mode` and `commit_safe_mode` raise `ToolError`
(`isError`) on failure, because a silent failure there leaves the operator believing a safety net
exists. A repository-wide error policy is still open (#247 proposes more `isError` answers).

### 2026-11-22: scans and monitors stay READ (#229 review)
Tools that occupy a radio for a moment (scans, frequency monitors, torch) are annotated `READ`, provided
their docstring says what they interrupt.

### 2026-11-28: one network per lab router (#256, open)
A second network gave each lab router a useless NIC that RouterOS 7.25 sometimes names `ether1` on a
fresh disk, which cuts SSH. See [../04-lab-and-health-check/lab.md](../04-lab-and-health-check/lab.md).

### 2026-11-28: Wi-Fi work targets `/interface wifi` (#259, #265)
New wireless work targets RouterOS 7's `/interface wifi` (7.13 and later). The `wifiwave2` menu of 7.12
and older and the legacy `/caps-man` are out of scope for the CAPsMAN tools. Stub tools that gave wrong
v7 advice were replaced by real tools on `/interface wifi security` and `access-list`.

### 2026-11-29: how list-valued settings are written and checked (#265)
A list is sent as one quoted comma-joined value and `[]` unsets it (`!prop`). Lists are read back with
`get` and compared in Python, because `where` matches lists differently on 7.24 and 7.25. A configuration
profile is not removed while a provisioning rule or an interface uses it, because RouterOS would leave a
dangling reference without an error. Outside the security-profile tools and `set_wireless_passphrase`,
no tool takes or prints a Wi-Fi passphrase.

### 2026-11-29: README shows numbers, not curated lists (#261, #266, #267)
A curated "Used by" list was replaced by a PyPI monthly downloads badge. The presentations moved into a
badge. The API coverage chart must be a native Mermaid chart generated from the manifest and guarded by
`--check`; a designed SVG image was rejected (#267, open).

### 2026-12-13: the contract test judges every write tool, and a repeated refusal is not a success (#272, #273)
The test of #245 only retried a tool when its refusal contained the words "No updates specified", so
tools that answered another way were never reached (#207 slipped through that way). It now calls every
write tool, and a success claim that merely repeats the router's refusal text is no longer excused.

### 2026-12-13: when asked, the maintainer fixes a contributor's PR on the contributor's branch
For the stacked series of one outside contributor (#206 to #212, #218, #221, #263) each PR was reviewed live on both
lab RouterOS releases, then fixed on the contributor's own branch with their commits kept, rebased onto `master`
(`--force-with-lease`, pinned to the head that was reviewed) and given a "Maintainer changes" section in the PR
body. The owner merges.

### 2026-12-13: names are quoted, not filtered (#206, #209)
Allow-list regexes for interface and account names refused names RouterOS allows (spaces, `@`, brackets,
accented letters) and, in #206, started refusing them in `enable_interface` and `disable_interface` too. Names
go through `ros_quoted`; a selector is an exact `[find name=...]`, because `interface="x"` accepts a unique prefix.

### 2026-12-13: connection tracking removes exactly what was named (#207)
One IPv4 address matches exactly and `a.b.c.d/nn` uses `in`; anything else is refused. Removal needs an address
or a port (`protocol` only narrows), removes entry by entry and checks they are gone. The settings tool is
`DANGEROUS` because `enabled=no` stops NAT, and `max_entries` was dropped because RouterOS makes it read-only.

### 2026-12-13: certificates (#210)
ACME takes `domain_names`, `name` and `directory_url` (the real RouterOS arguments), not `domain` and `email`.
Expiry comes from the router's own `expired` flag and a `days` window. Import is `DANGEROUS`. ACME is tested against
a local fake server, never against Let's Encrypt.

### 2026-12-13: the lab moved to Ubuntu, one network per router, ports on localhost
The maintainer's workstation moved to Ubuntu. The lab compose is a local copy of the repository's with one network
per router (the repository compose still has two until #256 merges) and every published port bound to localhost only.
The admin password is set and kept outside the repository.

### 2026-12-19: enumerations are `Literal`, a name is quoted, a property RouterOS hides is refused (#218, #221)
`reject_with` is a `Literal` of exactly the values RouterOS 7.24 and 7.25 accept (eight for IPv4, five for IPv6)
instead of free text behind a character blacklist. `jump_target` goes through `ros_quoted`. RouterOS accepts
`jump-target` and `reject-with` on a rule whose action does not use them and hides them, so a create with one is
refused and an update is read back. `!jump-target` and `!reject-with` are syntax errors, so "clear" is refused
too: a rule stops jumping or rejecting by changing its action.

### 2026-12-20: PPP and VPN (#209)
Every write is read back; a secret is identified by name and service (`current_service` / `service` when a name
is shared); new VPN clients are created enabled, as the tool's docs always said, although RouterOS itself creates
them disabled; passwords are redacted in the typed and the escaped form; OpenVPN servers are addressed by name
(RouterOS 7 has a list of them); the tools read and change them but do not create them. The create tools are `WRITE`,
not `WRITE_IDEMPOTENT`.

### 2026-12-20: an unreadable router is a failure, not a verdict (#212)
The NTP tools called an unreachable or unknown router "disabled" or "no servers configured". They now say
"Failed to read ...". Settings are confirmed by comparing the printed value exactly; a setting the print does not
show cannot be confirmed, so it does not pass.
