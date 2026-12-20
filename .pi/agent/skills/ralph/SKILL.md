---
name: ralph
description: Work an issue-tracker backlog ticket by ticket in a loop — claim, dispatch a fresh worker, independent review, verify, land, close — without ever reusing a worker's context. Use when the user says "ralph mode", "watch the tickets", "work the backlog one by one", "keep going until the queue is empty", or hands over a tracker with many ready tickets.
---

# Ralph mode

A loop over a tracker, not a sprint plan. One ticket per iteration, one fresh worker per
ticket, one independent review per ticket, one landing per ticket. The loop is the
artefact; tickets are its units of work.

Do not batch tickets into one worker, and do not let a worker carry context from the
previous ticket — a fresh worker per ticket is the point (it keeps the diff honest and
the context cost flat).

## Preconditions

- The tracker is known and documented (for this setup: `docs/agents/issue-tracker.md`
  plus `docs/agents/triage-labels.md`; issues via `glab`).
- Claim mechanics exist. If the tracker has an assignee, claiming = assigning yourself
  **before any work**, as the first write.
- Map/parent tickets, blockers and the frontier are discoverable. Blocking may live in a
  `Blocked by:` body line when the tracker tier has no native links — read the doc, don't
  guess.
- Model routes are verified against the live catalog before dispatch; a catalog entry is
  not access.
- **Quota gate before every dispatch** (see the `quota-check` skill): run
  `~/.pi/agent/bin/quota-check --gate --provider <codex|neuralwatt>` first. If it exits
  non-zero, do **not** dispatch on that route — report the remaining percentage and
  reset time to the user and wait, do not silently switch routes. This protects the
  user's interactive ChatGPT usage from being eaten by background workers.

## The loop

For each iteration, in this order — never reorder:

1. **Pick.** First unblocked, unclaimed ticket in the parent's order. If the user named
   one, use theirs.
2. **Claim.** Assign it (or equivalent first-write marker) before reading further.
3. **Orient.** Read the ticket body (it is authoritative), the relevant `AGENTS.md`, and
   the code the ticket touches. Cheap reads only — no scout agent when paths are known.
4. **Branch.** One branch off the current `main` (or off the stack head when the parent
   explicitly wants a stacked row), named for ticket + intent: `<type>/<n>-<slug>`.
5. **Dispatch a fresh worker.** Named agent, pinned route, full ticket body inline plus
   working rules. Template below.
6. **Review gate — before commit when the work is staged.** Independent read-only
   reviewer, different model from the worker, scoped to the diff *and* connected code.
7. **Fix loop.** Blockers go back to the *same* worker session (it holds the context);
   two failed correction cycles → stop and ask the user.
8. **Verify yourself.** Parent runs the affected matrix. Never inherit the worker's claim
   that checks passed.
9. **Land.** Commit (worker) → push → MR → merge on exact-head green CI. One MR per
   ticket. Do not merge on a red or pending pipeline, and do not merge a branch whose
   review predates the last edit.
10. **Close with a delivery note.** What landed (commit/MR), what was verified, what was
    deliberately not done. Close it yourself; don't leave finished tickets for tidy-up.
11. **Record.** If a map/parent exists, append one line to its decisions index; file
    newly surfaced work as its own ticket instead of silently widening this one.
12. **Next ticket.** Fresh worker, fresh branch.

## Fresh worker per ticket

- Pass the ticket verbatim, the branch (already created, so the worker cannot pick its
  own base), the hard rules, and the required evidence format.
- Never pass "continue what the last worker did". If a ticket genuinely needs a second
  pass, **resume the same session** — resuming preserves context; re-dispatching loses it
  and re-does work.
- Keep worker output *evidence-shaped*: exact commands, exact results, file:line for
  claims, and the seams a reviewer should attack. Summaries without evidence are not
  results.

## Model routing

Roles are files (`worker`, `reviewer`); routes are dispatch arguments. Decide per
ticket, state it, then dispatch.

| Situation | Route band |
|---|---|
| Wrong answer costs money, data or security (auth, payments, migrations, ownership checks) | strongest available worker; security-critical review on the strongest reviewer |
| Ordinary implementation, diagnosis, contract-sensitive refactor | strong general worker; same band reviewer |
| Bounded mechanical work (renames, fixtures, doc prose, i18n extraction) | cheap/flash band worker, **still reviewed** |
| Large-context sweep (many files, long specs) | long-context route; judgement still escalates |

- Never a bare spawn for privileged work — always name the agent and pin the model when
  it matters.
- Cheap route on contract-sensitive work is how production code gets deleted. Match the
  route to the blast radius, not to the ticket's brevity.
- Track quota/cost across the session and say when a route is exhausted; never silently
  downgrade a security gate.
- Verify a route exists and is authenticated before relying on it; never invent aliases.

## Worker prompt template

```
You are the implementation worker for <tracker> ticket #<n> in <repo> (cwd <path>).
Branch already created and checked out: <branch>, based on <base>. Stay on it.
Do NOT push, merge, open an MR or edit tracker issues — the parent delivers.

TICKET (authoritative):
"""<body verbatim>"""

Read first: <files/commits the ticket depends on>.

Working rules:
- <repo hard rules: uncommitted paths to leave alone, commands never to run,
  build output quirks>
- Checks, all must pass: <exact commands>
- Commit once: <conventional message>. Stage only files you changed.

Report back: <the evidence list: what changed, how each invariant is preserved, exact
check output, commit SHA, and the seams a reviewer should scrutinise>.
```

## Reviewer prompt template

```
Independent read-only review for ticket #<n> (<repo>, cwd <path>). You do NOT edit,
commit, push, stage or touch tracker issues.
State: <staged, uncommitted | commit X on branch Y>; base <sha>.
Review `git diff <base>..<head>` and the connected code; compare against the
pre-change implementation at <sha>.

Give explicit verdicts per item: <the seams that matter>.
Output: ranked findings (blocker / should-fix / nit) with file:line and concrete fix,
then a merge verdict. Skeptical, no praise, no diff restating.
Allowed: <cheap read-only checks>. Forbidden: <destructive or data-resetting commands>.
```

## Hard rules

- **No merge without a fresh independent review** of the exact head being merged.
- **One writer per worktree.** A reviewer reading the worktree means no worker rotates
  branches under it; serialize, or use a separate worktree.
- **Two tickets, two worktrees.** Starting a second ticket in the same checkout while the
  first ticket's edits are still uncommitted silently mixes them: the second ticket's
  branch switch strands the first's diff, and committing then stages the wrong files.
  `git worktree add /tmp/wt<n> <branch>` per concurrent ticket; give reviewers git SHAs
  and tell them to review commits, not the working tree.
- **Spawn inside the repo, isolate from inside.** A sub-agent launched with `cwd` pointing
  at a `/tmp` path — whether the worktree already exists or not — may fail to start at all
  (only a `tool-policy.json` is written, no session file). Launch it with the repo as cwd and
  have the child `cd /tmp/wt<n>` as its first action, or run
  `git worktree add /tmp/<name>-$$ -b <branch> origin/main && cd` itself; it reports the path
  so the parent can clean up. Same isolation, no trust problem.
- **A checkout a child is using is owned.** Once a child is working in the shared checkout,
  the parent must not switch its branch, even briefly, to "get started" on the next ticket:
  the switch strands the child's staged diff on the wrong branch and the child correctly
  stops. Create the next ticket's worktree first, then leave the shared checkout alone.
- **Merge watchers belong in a file, not an inline command.** Long one-liners handed to a
  background task can be mangled (a broken `case` pattern just sits until timeout). Write
  `/tmp/watch-mr.sh <iid> "<message>"` once — poll the MR's own pipeline, merge only on
  `success`, exit non-zero on `failed`/`canceled` — and start that script per MR. Never
  merge on assumption; a refused merge is the gate working.
- **Don't close a pane to tidy up before its result lands.** Closing a Herdr pane makes the
  harness report the child as failed with "pane disappeared before completion evidence" even
  when its work is merged. Close panes after the result, or accept the noise knowingly.
- **Foreign dirty files survive.** Stash/autostash around branch switching, restore them
  visibly, and never stage paths another session owns.
- **No destructive commands** to make a check pass: no data reset/reseed targets, no
  force-push of shared branches, no history rewrite on a branch another ticket stacks on.
- **Exact-head green CI** before merge, or an explicit, recorded exception the user gave.
- **No invented evidence.** If a check wasn't run, say "not run". If a review's claim
  conflicts with the code, the code wins.
- **Stop conditions beat momentum:** HITL tickets (decision/prototype/grilling), missing
  access or credentials, two failed fix cycles on one blocker, exhausted route, or a
  finding that invalidates the parent's plan. Ask; don't improvise scope.

## Reporting each iteration

One compact block per ticket: ticket + branch, route used (worker/reviewer), what
changed, review verdict, checks with numbers, merge commit, follow-ups filed. Keep it to
a table row where possible; the user reads the tracker for detail, not the chat.

## Failure modes this loop has actually hit

- **Cheap route, contract-sensitive ticket:** a mechanical-diff worker deleted a
  production repository method while "removing redundant validation"; the reviewer caught
  it. Route by blast radius.
- **Verification scope too narrow:** a constructor signature changed and call sites in a
  *different* module's tests were not run — the branch went red where nobody looked. Run
  the modules that *reference* the change, not only the module you edited.
- **Spec rewritten against a control that doesn't exist:** the page mounted a bare fixture
  without the app shell, so the new locator could never match. Browser specs must be run,
  not reasoned about.
- **Targeted specs instead of the owning matrix:** a UI change broke an unrelated e2e spec
  that CI found; treat the suite that owns the area as required.
- **Infra flake misread as code failure** (runner down, package index unreachable): read
  the job log for the failing step before blaming the diff, retry infra-only failures.
- **MRs never opened** for two tickets because the loop forgot step 9 — landing needs an
  MR per ticket, or the record disappears.
- **Corrections without rebases:** fixing a lower ticket in a stack means rebasing every
  branch above it (`--autostash`), or the row breaks in the middle.
