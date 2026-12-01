---
name: agents-md-doctor
description: Audit AGENTS.md (and CLAUDE.md) instruction files for stale tool, command and package references, cross-scope contradictions, bloat and missing policy. Use when the user asks to check, audit, review or clean up AGENTS.md, when a session reveals that documented tools/packages no longer exist, after installing or removing extensions, or when they mention a "doctor" for instructions/memory files. Reports findings first and edits only after confirmation.
---

# AGENTS.md doctor

Maintain instruction files by evidence, not by memory. Every claim in an
AGENTS.md is testable: a tool either exists, a package is either installed, a
path either resolves, a version is either live.

**Contract: report first, edit only on explicit confirmation.** Never rewrite or
delete a rule while auditing. Findings first, then the proposed diff.

## 1. Scope

Default scope is every file that applies to the current session:

- `~/.pi/agent/AGENTS.md` (personal)
- `~/.pi-work/agent/AGENTS.md` (work)
- the nearest project `AGENTS.md` from the working directory upward (and a
  project `CLAUDE.md` if one exists)

Narrow it when the user names a scope ("only the work one", "project only").

## 2. Gather facts

Run the bundled script — it prints paths, sizes, secret hits, unresolvable
paths, backticked identifiers, package mentions vs installed packages, version
claims, and the heading outline. Resolve its path from where this skill lives
(the skill directory, then `scripts/audit.py`).

```bash
python3 <skill-dir>/scripts/audit.py                  # all scopes
python3 <skill-dir>/scripts/audit.py ~/.pi-work/agent/AGENTS.md
```

Then add the facts the script cannot see:

- **Live tool and command surface.** Use the tool list in your current system
  prompt, plus `/`-command completion and installed skills. Do not trust the
  file's own claims about which tools exist.
- **Installed skills**: `ls ~/.pi/agent/skills ~/.pi-work/agent/skills`.
- **Settings reality**: package entries and `enabledModels` from
  `~/.pi/agent/settings.json`, `~/.pi-work/agent/settings.json`, project
  `.pi/settings.json`. Ignore `"extensions": []` entries — installed but inert.
- **Extension-specific config** that gates behaviour (`codex-edit.json`,
  `herdr-subagents.json`, `models.json`) so a documented feature that is
  configured off is reported as such.

## 3. Judge what the script cannot

1. **Stale references** — a backticked tool, slash command, shortcut, skill or
   package in the file that does not exist any more. Severity: high (an agent
   will call it and fail).
2. **Contradictions across scopes** — personal/work/project disagree about
   commits, model routing, delegation, background work. Quote both sides with
   file:line. Severity: high.
3. **Version and snapshot drift** — "snapshot 2026-11-07", pinned versions,
   model lists, counts. Anything that ages silently. Severity: medium.
4. **Bloat** — rules that restate pi's own tool descriptions or a skill, essays
   where a bullet would do, duplicated blocks that already drifted. Severity:
   medium.
5. **Coverage gaps** — a capability the session actually has with no policy
   (e.g. a new background/job tool), or a section present in one profile but
   missing in the other. Severity: medium.
6. **Hygiene** — secrets or IDs, dead paths, dead internal links, instructions
   addressed to a different harness. Severity: high for secrets, low otherwise.

Do not invent findings. If a claim cannot be verified, say "unverified" and name
the check that would settle it.

## 4. Report

One table, newest evidence first, no prose padding:

```text
| # | severity | file:line | finding | evidence | proposed fix |
```

Then, under it: what you did **not** check, and the one or two items where you
are unsure. Keep the whole report under ~40 lines.

## 5. Apply

Only after the user picks the fixes:

- Edit the smallest span that fixes the finding; preserve surrounding style,
  wrapping and the file's own language.
- Re-run the script afterwards and show the changed lines.
- Never commit unless asked; when asked, follow the repository's own convention
  (the personal dotfiles live in the bare repo `~/.cfg`, work tree `$HOME`).
- Never paste secret values into the report, a commit, or a chat message — name
  file and line only.

## 6. Prompt-audit mode

When the user asks for `prompt-audit` (Claude Code's `/doctor prompt-audit`
equivalent), restrict to rule quality rather than tooling drift: outdated
facts, contradictions, superseded decisions, rules that no longer match how the
user actually works. Same contract — findings first. Ask before deleting a rule
the user may still want; propose moving it rather than dropping it.
