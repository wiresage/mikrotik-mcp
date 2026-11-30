---
id: 03-routeros/quoting-and-escaping
title: Quoting and escaping
summary: How text must be escaped inside RouterOS commands, what went wrong before #196, and how secrets are kept out of logs.
tags: [routeros, quoting, security, code-review, tools]
as_of: 2026-11-30
sources: ["src/mcp_mikrotik/scope/_shared/quoting.py", "#127", "#156", "#169", "#176", "#179", "#196"]
---

# Quoting and escaping

## Inside a double-quoted RouterOS string

| Character | What RouterOS does with it raw | What `ros_quoted` sends |
|---|---|---|
| `"` | Ends the string; the rest is read as more command ("expected end of command") | `\"` |
| `\` | Starts an escape (`a\b` is stored with a backspace) | `\\` |
| `$` | Starts a variable (`cost $5` loses `$5`; in a quoted regexp it can swallow the rest of the command) | `\$` |
| Non-ASCII (`é`) | Each UTF-8 byte arrives as a blank (`café` stored as `caf `) | `\C3\A9`, stored and printed back as `é` |
| Newline, tab, other control characters | A newline ends the command line and starts another | `\0A`, `\09` byte escapes |

`ros_quoted` lives in `src/mcp_mikrotik/scope/_shared/quoting.py`. It handles each character once, so
its own escapes are never escaped twice. Use it inside the quotes: `f'comment="{ros_quoted(comment)}"'`.

Verified live (7.24.7 and 7.25.2): a comment holding quotes, `$`, `[:put 1]` and `ü` is stored exactly as
given; an SSID with quotes, `$` and non-ASCII characters is stored as given.

## What went wrong before #196

The first full health check (v0.26.2) sent nine kinds of text through every write tool and read the
stored value back. Before the fix:

- A `"` in a comment broke 11 tools with "expected end of command", and 5 more answered "added
  successfully" although nothing had been created.
- Passwords with these characters set a *different* password, so the user could not log in.
- `$5` vanished, `\b` became a backspace, accented letters became blanks.

#196 escaped comments, log prefixes, TXT text, SSIDs and passwords in 15 modules (55 call sites), and
`tests/unit/scope/test_free_text_quoting.py` keeps it that way.

## Not only free text

- Names, ids and filter values are caller input too. A raw `where name="{x}"` lets a quote in `x` close
  the string and start a second command. In a `READ` tool that runs under `--read-only`, so the mode no
  longer protects anything. #127 was fixed this way before it merged. Quote such values with `ros_quoted`
  or validate them with an anchored regex.
- Enum values inside `where` are quoted too (`protocol="udp"`), for a different reason: an unquoted enum
  can match nothing (#169; see [console-and-where.md](console-and-where.md)).
- DNS regexps: `.*\.example\.com$` has to be sent as `".*\\.example\\.com\$"` (#176).

## Secrets and logs

- The connector logs every command to the server log and to the client. A tool that sends a secret
  passes it in `redact=[...]`, **in both the raw and the escaped form**, because escaping changes the
  text that appears in the command. `restore_backup` escapes its password since #179, and it leaked
  the escaped form until #156 declared both forms.
- `print` on `/interface wifi security` and `/interface wifi` hides passphrases (7.24.7, 7.25.2), so
  read-backs do not leak them.
- Never put a password, key or token in your own `ctx.info` text, a test fixture or a doc.
