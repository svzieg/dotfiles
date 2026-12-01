---
description: Audit AGENTS.md instruction files (stale tools/packages, contradictions, bloat) and report before changing anything
argument-hint: "[scope | prompt-audit]"
---
Use the `agents-md-doctor` skill.

Scope: ${@:-every AGENTS.md that applies to this session (personal ~/.pi/agent, work ~/.pi-work/agent, nearest project file)}.

Follow the skill exactly:

1. Run its `scripts/audit.py` for the mechanical facts, then add the live tool/skill/settings facts it cannot see.
2. Judge the six categories: stale references, cross-scope contradictions, version/snapshot drift, bloat, coverage gaps, hygiene.
3. Report first as a severity table (`file:line`, finding, evidence, proposed fix) — do not edit while auditing.
4. Wait for my confirmation, then apply only the fixes I pick, re-run the script, and show the changed lines.

If the argument is `prompt-audit`, audit rule quality only (outdated facts, contradictions, superseded decisions) and propose moves rather than deletions.
