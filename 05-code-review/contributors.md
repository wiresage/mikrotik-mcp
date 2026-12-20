---
id: 05-code-review/contributors
title: Contributors and how to work with their pull requests
summary: Outside contributors and their areas, plus the mechanics of fork PRs (CI approval, maintainer edits, assignment, credits).
tags: [code-review, contributors, process, github]
as_of: 2026-12-20
sources: [README "Contributors" section, "gh pr list --state all", "#214", "#257"]
---

# Contributors and how to work with their pull requests

## Who has contributed

GitHub logins are public; they are written in backticks here so nothing notifies anyone.

| Contributor | Merged work | Open on 2026-12-20 |
|---|---|---|
| `mkranjcic` | DNS detail listing (#220), IP address ids (#219), wireless detection (#227), wireless monitors (#229), STP on bridge ports (#257), bridge settings (#264); interface traffic (#206), connection tracking (#207), certificates and ACME (#210), jump target (#218), reject-with (#221), package updates (#263), NTP (#212), PPP and VPN (#209) | #208 (scripts and scheduler), #211 (LLDP/CDP/MNDP neighbours) |
| `pdostal` | Read-only mode (#145), client IP allowlist (#160), sensitive hiding (#159), write selectors (#164), DHCP lease and neighbour tools (#163) | |
| `inistor` | IPv6 firewall filter (#139), address lists (#149); reviewed #127 on a switch replica and #224 | |
| `lilianmoraru` | SSH agent auth (#187), IPsec key redaction (#190), API coverage manifest (#192) | |
| `lucasholman` | Read-only scopes (#168), netwatch live state (#186) | #240 (argument hardening) |
| `mkrss` | | #270 (RouterOS container management) |
| `evanjrowley` | | Issues #274 to #277 (host-key pinning, key-only authentication, read-only fail closed, detecting command failures) |
| `Kn-ut99` | Firewall raw tools (#188), diagnostics (#191) | |
| `DmitryBondarenko` | Safe-mode commit fix (#249) | #247 (`device_name`, louder failures) |
| `WatchDogsDev` | Docs sync (#239) | #244 (dynamic device management by default; asked on 2026-12-04 when it would merge) |
| `tdabasinskas` | Explicit annotation hints (#225) | |
| `vanelin` | uv migration (#47) | |
| `siderakis` | `@claude` explainer videos (#197) | |
| `paoValle` | Flags legend not read as a created queue (#182) | |
| `hassankhurram` | Real SFTP transfer (#95) | |
| `goto1134`, `oronfman`, `nieomylnieja`, `vavan11`, `shahabbahojb`, `lwsinclair` | Multi-transport (#34), queues (#51), SSH keys (#13), Docker support (#18), RouterOS on macOS (#16), MseeP badge (#11) | |

## Mechanics of fork pull requests

- **CI approval.** A first-time contributor's workflow run sits in `action_required` until a maintainer
  approves it. Tell the owner; do not approve it yourself unless he says so.
- **Maintainer edits.** Most contributors allow edits by maintainers, so the maintainer *can* push to
  their branch. It does so only when the owner asks for that PR, and only after re-checking that the
  author is not pushing at the same time (#257). Prefer `--force-with-lease` and keep the author's
  commits.
- **Assignment.** `CONTRIBUTING.md` asks for each PR to be assigned to its contributor (#214), but
  outside contributors who are not collaborators cannot be assigned; GitHub ignores the request
  silently. Leave it unassigned and say so in the body.
- **Credits.** After a contributor's first merged PR, a small `docs(readme)` PR adds them to the README
  "Contributors" section, in the same format as the existing entries.
- **Stacked series.** `mkranjcic`'s #206 to #212 and the PRs after them were opened before #224 split `scope/` into
  areas. On 2026-12-13 to 12-20 the maintainer rebased each one onto the area layout (`firewall/connection.py`,
  `vpn/ppp.py`, `system/certificates.py`, `system/ntp.py`, `interfaces/generic.py`), fixed it live and merged them
  in an order chosen so the fewest conflicts remain (#218, #221, #263, #212, #209). Every merge changes the
  generated `docs/api-coverage.md` progress line, so each waiting PR was rebased again and the file regenerated
  (see "Rebasing a contributor's branch" in [../02-codebase/testing-and-ci.md](../02-codebase/testing-and-ci.md)).
- **Branch hygiene of an author who merges `upstream/master` into their branch.** GitHub shows such a branch as
  mergeable, but "Rebase and merge" replays its commits one by one and fails on the conflicts those merges
  resolved. Replay the non-merge commits (same authors) and compare the resulting tree with the old head's.
- **The PR description goes stale.** A maintainer's "Maintainer changes" section lists what was fixed and corrects
  file names the description gives (`tests/unit/scope/test_scope_ppp.py` became `tests/unit/scope/vpn/test_ppp.py`).
- **The bot.** In #192 the bot told the author they could tag `jeff-claude-bot` and reply in its threads.
  The bot answers through the maintainer's sessions, not around the clock.
