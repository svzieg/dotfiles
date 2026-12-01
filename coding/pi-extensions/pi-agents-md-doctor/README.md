# pi-agents-md-doctor

Audit `AGENTS.md` (and `CLAUDE.md`) instruction files the way Claude Code's
`/doctor prompt-audit` audits memory files: find stale references, contradictions
and bloat, **report first, edit on confirmation**.

## Why

Instruction files rot silently. When an extension is swapped, a tool is removed or
a version moves, the file keeps describing the old world and the agent keeps
following it. Nothing in Pi checks that, so a documented tool that no longer exists
is discovered by a failed call instead of by an audit.

## What it checks

Each category is either mechanical (the bundled script) or judgement (the model,
guided by the skill):

| Check | Kind | Examples |
|---|---|---|
| Secrets that must not be in a committed file | mechanical | tokens, keys, JWTs |
| `~`/absolute paths that no longer resolve | mechanical | deleted dirs, renamed skill dirs |
| Backticked identifiers to verify against the live surface | mechanical + judgement | `bash_bg`, `jobs attach`, `run_in_background`, `/bg-list` |
| Packages named in instructions vs installed in settings | mechanical | removed or renamed extensions |
| Version and snapshot claims vs `pi --version` | mechanical + judgement | "snapshot 2026-11-07", pinned versions |
| Contradictions between personal, work and project scope | judgement | commit policy, model routing, delegation |
| Bloat and duplication | judgement | rules restating a tool description or a skill |
| Coverage gaps | judgement | a capability with no policy, a section present in only one profile |

## Install

```bash
piw install /home/u500132/coding/pi-extensions/pi-agents-md-doctor
pi  install /home/u500132/coding/pi-extensions/pi-agents-md-doctor
```

Edits are live after `/reload`.

## Use

- `/doctor` — prompt template that runs the full audit.
- `/doctor prompt-audit` — rule quality only: outdated facts, contradictions, superseded decisions.
- `/skill:agents-md-doctor` — the skill on its own, when you want to scope it by hand.

Mechanical part can be run directly:

```bash
python3 scripts/audit.py                        # personal + work + nearest project file
python3 scripts/audit.py ~/.pi-work/agent/AGENTS.md
```

The script prints a compact report and changes nothing; it never prints secret
values, only file and line.
