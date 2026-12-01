---
name: worktree-hygiene
description: Daily/weekly routine that lists every git worktree under ~/coding, flags stalled, merged, closed or forgotten ones (idle for a week or more), and advises or performs a safe cleanup. Use when the user says "check my worktrees", "worktree cleanup", "what is stalled", "weekly cleanup", or after finishing or merging an MR.
---

# Worktree hygiene

Goal: few worktrees, none forgotten. Run it daily (short) or weekly (full).

## Quick start

```bash
python3 ~/.agents/skills/worktree-hygiene/scripts/worktree_report.py            # idle >= 7 days + all finished work
python3 ~/.agents/skills/worktree-hygiene/scripts/worktree_report.py --all      # everything
python3 ~/.agents/skills/worktree-hygiene/scripts/worktree_report.py --no-mr    # offline, no GitLab calls
```

Options: `--root DIR` (default `~/coding`), `--min-age-days N` (default 7), `--stale-days N` (default 14), `--json`.

The script is **read-only**. It fetches (`git fetch --prune`) and asks GitLab through `glab` for the MR of each branch. It never removes anything. Run it with `background_task` if there are many repos (it can take over a minute).

## What the classes mean

| Class | Meaning | Advice |
|---|---|---|
| MERGED | MR merged, or branch content already on the default branch (ancestor, patch-equivalent or squash) | Remove worktree and local branch |
| CLOSED | MR closed, nothing unsaved | Remove, unless it will be reopened |
| EMPTY | No own commits, no remote | Remove |
| MERGED-DIRTY / CLOSED-DIRTY | Done, but local changes or unpushed commits | Look first, then decide |
| UNSAVED | Open work with uncommitted or unpushed changes | Commit and push, open an MR |
| LOCAL-ONLY(-STALE) | Commits exist only in this worktree, no remote | Push and open a draft MR, or drop. Risk of loss |
| STALLED | Open MR (or pushed branch without MR) idle for `--stale-days` | Finish, merge, close, or write down what it waits for |
| NEEDS-REBASE | MR has conflicts or needs a rebase | Rebase and push |
| NO-MR | Pushed branch without an MR | Open a draft MR or remove |
| DRAFT / REVIEW | Normal work in progress, not yet stale | Nothing, check again next week |
| MISSING / DETACHED | Folder gone, or detached HEAD | `git worktree prune`, or check by hand |

Idle time is the newest of: last commit, `HEAD`/`index` change, newest uncommitted file.

## Routine

1. Run the report (weekly: plain; daily: add `--min-age-days 3`).
2. Present the result grouped by class, with the advice. Keep it short.
3. **Ask before removing anything.** Then remove only the classes the user approved.
4. For STALLED, NEEDS-REBASE and NO-MR propose one next action each and ask the user to choose.
5. Run the report again and show the new count.

## Rules

- **Never delete with unsaved work.** Before removing a worktree: `git status --porcelain` is empty and there are no unpushed commits. If either is not true, do not remove it. Do not use `--force`.
- **Never rely on a single signal for "merged".** The script checks MR state, ancestry, patch equivalence (`git cherry`) and `merge-tree`. For squash-merged stacks, still compare real content against main when the result is surprising. Merged on the remote but missing locally is not proof either.
- **A closed MR is not obsolete work.** Check whether main already has the content (`git diff origin/main...branch`) before saying so.
- **Local branch removal is safe when the remote branch stays.** Do not delete remote branches unless the user asks.
- **Local-only commits are the biggest risk.** Before removing one that has no remote, push it to a branch or tell the user the commit hash (it stays in the reflog only for a while).
- **Do not merge or close MRs from this skill** unless the user asks. It reports and cleans local state.
- **Pass the stack in order.** Stacked branches (MR targets another feature branch): clean the base first, rebase the next on `main`.
- **Keep what the user parks.** If the user says "keep for now" (for example a customer rollout), leave it and note it. Do not list it again in the same session.
- **Temporary paths** (`/tmp/...`) disappear on reboot. Treat them as short-lived: finish or remove them.
- Use German or English output as the user writes. Git messages here are German; do not parse them. The script uses machine-readable plumbing only.

## Removing a worktree

```bash
git -C <repo> worktree remove <path>        # refuses if dirty
git -C <repo> branch -D <branch>            # -D is needed after a squash merge
git -C <repo> worktree prune
```

Two worktrees can share one branch name after a rebase; the second `branch -D` then fails with "not found". That is fine.

## Making it a routine

- Weekly, by hand: `/skill:worktree-hygiene` on Monday morning.
- Optional reminder: a cron or systemd user timer that only prints the report, for example weekly:
  `0 9 * * 1 python3 ~/.agents/skills/worktree-hygiene/scripts/worktree_report.py --no-mr > ~/worktree-report.txt`
  Use `--no-mr` there, because `glab` may need an interactive login. Keep the removal step manual.
