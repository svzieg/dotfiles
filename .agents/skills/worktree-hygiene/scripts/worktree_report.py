#!/usr/bin/env python3
"""Report on every linked git worktree under a root: stalled, merged, forgotten?

Read-only. Never removes anything. Usage:
  worktree_report.py [--root ~/coding] [--min-age-days 7] [--stale-days 14] [--all] [--no-mr] [--no-fetch] [--json]
"""
import argparse, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

def run(cmd, cwd=None, timeout=60):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout.strip()
    except Exception:
        return 1, ""

def git(repo, *a, timeout=60):
    return run(["git", "-C", repo, *a], timeout=timeout)

def find_repos(root):
    repos = []
    for dp, dn, fn in os.walk(root):
        if ".git" in dn:
            repos.append(dp)
            dn[:] = [d for d in dn if d not in (".git",)]
        dn[:] = [d for d in dn if d not in ("node_modules", ".git", ".cache", "vendor")]
    return repos

def default_ref(repo):
    rc, out = git(repo, "symbolic-ref", "-q", "refs/remotes/origin/HEAD")
    return out.replace("refs/remotes/", "") if rc == 0 and out else "origin/main"

def worktrees(repo):
    rc, out = git(repo, "worktree", "list", "--porcelain")
    res, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line:
            if cur: res.append(cur); cur = {}
            continue
        k, _, v = line.partition(" ")
        cur[k] = v
    return res[1:]  # first entry is the main checkout

def activity(wt, branch, repo):
    """Last activity = newest of last commit, index mtime, newest dirty file."""
    ts = []
    rc, out = git(repo, "log", "-1", "--format=%ct", branch)
    if out.isdigit(): ts.append(int(out))
    rc, gd = git(wt, "rev-parse", "--git-dir")
    if rc == 0:
        gd = gd if os.path.isabs(gd) else os.path.join(wt, gd)
        for f in ("index", "HEAD"):
            p = os.path.join(gd, f)
            if os.path.exists(p): ts.append(int(os.path.getmtime(p)))
    rc, out = git(wt, "status", "--porcelain")
    for l in out.splitlines()[:50]:
        p = os.path.join(wt, l[3:].split(" -> ")[-1])
        if os.path.exists(p): ts.append(int(os.path.getmtime(p)))
    return max(ts) if ts else 0

def merged_state(repo, branch, dflt):
    if git(repo, "merge-base", "--is-ancestor", branch, dflt)[0] == 0:
        own = git(repo, "rev-list", "--count", f"{dflt}..{branch}")[1]
        return "no-own-commits" if own == "0" else "merged"
    rc, out = git(repo, "cherry", dflt, branch)
    if rc == 0 and out and "+" not in [l[:1] for l in out.splitlines()]:
        return "merged"  # every patch has an equivalent on default (squash/rebase merge)
    rc, tree = git(repo, "merge-tree", "--write-tree", dflt, branch)
    rc2, dt = git(repo, "rev-parse", f"{dflt}^{{tree}}")
    if rc == 0 and tree.splitlines() and tree.splitlines()[0] == dt:
        return "merged"  # merging changes nothing
    return "open"

def mr_info(repo, branch):
    rc, out = run(["glab", "mr", "list", "--source-branch", branch, "--all", "-F", "json"], cwd=repo, timeout=30)
    if rc != 0 or not out: return None
    try:
        d = json.loads(out)
    except Exception:
        return None
    if not d: return {"state": "none"}
    # prefer an opened MR, else the newest
    d.sort(key=lambda m: (m["state"] != "opened", -m["iid"]))
    m = d[0]
    return {"iid": m["iid"], "state": m["state"], "draft": bool(m.get("draft")),
            "conflicts": bool(m.get("has_conflicts")), "status": m.get("detailed_merge_status"),
            "updated": m.get("updated_at", "")[:10]}

def analyse(item, a):
    repo, w, dflt = item
    wt, branch = w["worktree"], w.get("branch", "").replace("refs/heads/", "")
    row = {"repo": os.path.basename(repo), "path": wt, "branch": branch or "(detached)"}
    if not os.path.isdir(wt):
        row.update(cls="MISSING", advice="`git worktree prune`", age=0, idle=0); return row
    if not branch:
        row.update(cls="DETACHED", advice="Detached HEAD: check by hand, then remove.", age=0, idle=0); return row
    last = activity(wt, branch, repo)
    idle = int((time.time() - last) / 86400)
    rc, st = git(wt, "status", "--porcelain")
    dirty = len(st.splitlines())
    rem = git(repo, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}")[0] == 0
    ahead = git(repo, "rev-list", "--count", f"origin/{branch}..{branch}")[1] if rem else None
    own = git(repo, "rev-list", "--count", f"{dflt}..{branch}")[1]
    ms = merged_state(repo, branch, dflt)
    mr = None if a.no_mr else mr_info(repo, branch)
    row.update(idle=idle, dirty=dirty, remote=rem, unpushed=ahead, own=own, merged=ms, mr=mr)
    row["cls"], row["advice"] = classify(row, a)
    return row

def classify(r, a):
    mr = r.get("mr") or {}
    state = mr.get("state")
    safe = r["dirty"] == 0 and (r["unpushed"] in (None, "0"))
    # 1. MR finished
    if state == "merged" or r["merged"] in ("merged", "no-own-commits"):
        if r["dirty"]:
            return "MERGED-DIRTY", "Merged, but uncommitted changes: look at `git status`, then remove."
        if r["merged"] == "no-own-commits" and state not in ("merged",) and r["idle"] < a.min_age:
            return "FRESH-EMPTY", "No commits yet; probably just started."
        return "MERGED", "Remove: `git worktree remove <path> && git branch -D <branch>`."
    if state == "closed":
        if r["dirty"] or not safe:
            return "CLOSED-DIRTY", "MR closed, but local changes/unpushed commits: decide keep or drop."
        return "CLOSED", "MR closed: remove unless you plan to reopen it."
    # 2. open MR
    if state == "opened":
        if mr.get("conflicts") or mr.get("status") in ("need_rebase", "conflict"):
            return ("STALLED" if r["idle"] >= a.stale else "NEEDS-REBASE"), "Rebase onto the target branch, push, or close if obsolete."
        if mr.get("draft"):
            return ("STALLED" if r["idle"] >= a.stale else "DRAFT"), (
                "Draft idle too long: finish, close, or write down what it waits for." if r["idle"] >= a.stale
                else "Draft in progress.")
        if r["idle"] >= a.stale:
            return "STALLED", "Ready MR idle too long: merge it, or ask for review, or close."
        return "REVIEW", "Open MR waiting; check the pipeline."
    # 3. no MR
    if not r["remote"]:
        if r["own"] == "0":
            return "EMPTY", "No commits, no remote: remove unless you start work now."
        return ("LOCAL-ONLY-STALE" if r["idle"] >= a.stale else "LOCAL-ONLY"), (
            "Commits exist only here: push and open a (draft) MR, or drop. Risk of loss.")
    if r["dirty"] or r["unpushed"] not in (None, "0"):
        return "UNSAVED", "Push or commit your work, then open an MR."
    return ("STALLED" if r["idle"] >= a.stale else "NO-MR"), "Pushed branch without MR: open a draft MR or remove."

ORDER = ["MERGED", "CLOSED", "EMPTY", "MISSING", "DETACHED", "MERGED-DIRTY", "CLOSED-DIRTY", "UNSAVED",
         "LOCAL-ONLY-STALE", "STALLED", "NEEDS-REBASE", "NO-MR", "LOCAL-ONLY", "DRAFT", "REVIEW", "FRESH-EMPTY"]

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=os.path.expanduser("~/coding"))
    p.add_argument("--min-age-days", dest="min_age", type=int, default=7, help="only list worktrees idle at least this long")
    p.add_argument("--stale-days", dest="stale", type=int, default=14, help="idle this long with an open MR = STALLED")
    p.add_argument("--all", action="store_true", help="ignore --min-age-days")
    p.add_argument("--no-mr", action="store_true", help="skip GitLab lookups (offline)")
    p.add_argument("--no-fetch", action="store_true")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()

    items = []
    for repo in find_repos(os.path.expanduser(a.root)):
        wts = worktrees(repo)
        if not wts: continue
        if not a.no_fetch: git(repo, "fetch", "--prune", "-q", timeout=90)
        d = default_ref(repo)
        items += [(repo, w, d) for w in wts]
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(lambda i: analyse(i, a), items))

    # finished work is always listed (no age gate): the age gate only hides young live work
    live = {"DRAFT", "REVIEW", "NEEDS-REBASE", "NO-MR", "LOCAL-ONLY", "FRESH-EMPTY"}
    shown = [r for r in rows if a.all or r["cls"] not in live or r["idle"] >= a.min_age]
    shown.sort(key=lambda r: (ORDER.index(r["cls"]) if r["cls"] in ORDER else 99, -r.get("idle", 0)))
    if a.json:
        print(json.dumps(shown, indent=1)); return

    print(f"{len(rows)} linked worktrees under {a.root}; showing {len(shown)} "
          f"(live work idle >= {a.min_age}d, finished work always; STALLED = open and idle >= {a.stale}d)\n")
    cur = None
    for r in shown:
        if r["cls"] != cur:
            cur = r["cls"]; print(f"## {cur}")
        mr = r.get("mr") or {}
        mrs = f"!{mr['iid']} {mr['state']}{' draft' if mr.get('draft') else ''}" if mr.get("iid") else "no MR"
        extra = f" dirty={r['dirty']}" if r.get("dirty") else ""
        extra += f" unpushed={r['unpushed']}" if r.get("unpushed") not in (None, "0") else ""
        print(f"- {r['repo']} | {r['branch']} | idle {r.get('idle', '?')}d | {mrs}{extra}\n  {r['path']}\n  -> {r['advice']}")
    print("\nSummary:", ", ".join(f"{c}={sum(1 for r in rows if r['cls'] == c)}" for c in ORDER if any(r['cls'] == c for r in rows)))

if __name__ == "__main__":
    main()
