#!/usr/bin/env python3
"""Mechanical checks for AGENTS.md instruction files.

Prints a compact report; changes nothing. Judgement checks (contradictions,
bloat, coverage) stay with the model — this script only gathers facts.

Usage:
    audit.py                      # auto: personal, work, and project AGENTS.md
    audit.py PATH [PATH ...]      # explicit files
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
PERSONAL_DIR = HOME / ".pi" / "agent"
WORK_DIR = HOME / ".pi-work" / "agent"

SECRET_PATTERNS = [
    ("openai/gh/gitlab token", r"\b(sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_-]{16,})"),
    ("slack/aws/gcp key", r"\b(xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,})"),
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("jwt", r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."),
    ("assigned secret", r"(?i)\b(secret|password|passwd|api[_-]?key|client[_-]?secret|access[_-]?token)\b[\"']?\s*[:=]\s*[\"'][^\"']{8,}[\"']"),
]

BACKTICK = re.compile(r"`([^`\n]{1,80})`")
PATHISH = re.compile(r"(?:^|[\s(\"'`])((?:~|/)[\w./@+-]{2,})")
SEMVER = re.compile(r"\b(\d+\.\d+\.\d+)\b")
NPM_NAME = re.compile(r"^(@[a-z0-9][\w.-]*/)?[a-z0-9][\w.-]*$")
SKIP_IDENT = re.compile(r"^(?:--?[a-z]|[a-z]+://|/|\$|[A-Z_]{3,}$)")


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def settings_sources(agent_dir):
    data = read(agent_dir / "settings.json")
    if data is None:
        return None
    try:
        parsed = json.loads(data)
    except json.JSONDecodeError:
        return []
    out = []
    for entry in parsed.get("packages", []) or []:
        source = entry if isinstance(entry, str) else entry.get("source", "")
        if source:
            out.append(source)
    return out


def package_name(source):
    s = source.strip()
    if s.startswith("npm:"):
        s = s[len("npm:"):]
    if s.startswith("git:") or s.startswith("http"):
        return s.rstrip("/").split("/")[-1].replace(".git", "")
    if "/" in s and not s.startswith("@"):
        return os.path.basename(s.rstrip("/"))
    return s.split("@")[0] if s.count("@") == 1 and not s.startswith("@") else s


def discover_targets():
    targets = []
    for d in (PERSONAL_DIR, WORK_DIR):
        p = d / "AGENTS.md"
        if p.is_file():
            targets.append(p)
    here = Path.cwd()
    for parent in [here, *here.parents]:
        p = parent / "AGENTS.md"
        if p.is_file() and p not in targets:
            targets.append(p)
            break
    claude = [WORK_DIR / "CLAUDE.md", PERSONAL_DIR / "CLAUDE.md"]
    targets.extend(p for p in claude if p.is_file())
    return targets


def section(title):
    print(f"\n## {title}")


def main(argv):
    files = [Path(a) for a in argv[1:]] or discover_targets()
    files = [f for f in files if f.is_file()]
    if not files:
        print("No AGENTS.md files found.")
        return 0

    texts = {f: read(f) or "" for f in files}
    text_blob = list(texts.values())

    print("### files")
    for f, t in texts.items():
        scope = "personal" if PERSONAL_DIR in f.parents else "work" if WORK_DIR in f.parents else "project"
        print(f"- {f} [{scope}] {len(t.splitlines())} lines, {len(t)} chars")

    section("secrets (must be empty)")
    hits = 0
    for f, t in texts.items():
        for lineno, line in enumerate(t.splitlines(), 1):
            for label, pattern in SECRET_PATTERNS:
                if re.search(pattern, line):
                    hits += 1
                    print(f"- {f}:{lineno} possible {label} (value not printed)")
    if not hits:
        print("- none")

    section("absolute/~/paths that do not resolve")
    missing = set()
    for f, t in texts.items():
        for m in PATHISH.finditer(t):
            raw = m.group(1).rstrip(".,;:)`'\"")
            if raw.startswith("~"):
                candidate = HOME / raw[2:]
            elif raw.startswith("/home/") or raw.startswith("/tmp/") or raw.startswith("/var/"):
                candidate = Path(raw)
            else:
                continue
            if len(raw) < 6 or "*" in raw:
                continue
            if not candidate.exists():
                missing.add(raw)
    if missing:
        for raw in sorted(missing)[:15]:
            print(f"- {raw}")
        if len(missing) > 15:
            print(f"- … {len(missing) - 15} more")
    else:
        print("- none")

    section("backticked identifiers per file (verify against the live tool/slash surface)")
    for f, t in texts.items():
        idents = []
        for m in BACKTICK.finditer(t):
            token = m.group(1).strip()
            head = re.split(r"[\s(]", token, maxsplit=1)[0]
            if not head or len(head) < 2 or SKIP_IDENT.match(head) or not re.match(r"^[A-Za-z@/._-]+$", head):
                continue
            idents.append(head)
        uniq = sorted(set(idents))
        print(f"- {f}: {len(uniq)} unique")
        print("  " + ", ".join(uniq[:30]) + (" …" if len(uniq) > 30 else ""))

    section("packages named in instructions vs installed")
    installed = {}
    for label, d in (("personal", PERSONAL_DIR), ("work", WORK_DIR)):
        srcs = settings_sources(d)
        if srcs is not None:
            installed[label] = {package_name(s) for s in srcs}
    mentioned = set()
    for t in texts.values():
        for m in BACKTICK.finditer(t):
            token = m.group(1).strip()
            # Only strong package shapes: scoped npm names or pi-<name> packages.
            if re.match(r"^@[a-z0-9][\w.-]*/[\w.-]+$", token) or re.match(r"^pi-[a-z0-9][\w.-]*$", token):
                mentioned.add(token.split("@")[0] if token.count("@") == 1 and not token.startswith("@") else token)
    for label, names in installed.items():
        stale = sorted(n for n in mentioned if n not in names and not any(n in k for k in names))
        if stale:
            print(f"- {label}: named in instructions but not installed: {', '.join(stale[:8])}{' …' if len(stale) > 8 else ''}")
    all_installed = set().union(*installed.values()) if installed else set()
    def covered(name):
        tail = name.split("/")[-1]
        return name in mentioned or tail in mentioned or any(name in t or tail in t for t in text_blob)
    unmentioned = sorted(n for n in all_installed if n and not covered(n))
    if unmentioned:
        print(f"- installed but never mentioned (possible missing policy): {', '.join(unmentioned[:10])}{' …' if len(unmentioned) > 10 else ''}")
    if not mentioned:
        print("- no package identifiers found")

    section("pi version claims")
    try:
        version = subprocess.run(["pi", "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        version = "unknown"
    print(f"- live: {version}")
    claims = {}
    for f, t in texts.items():
        found = sorted({v for v in SEMVER.findall(t)})
        if found:
            claims[str(f)] = found
    for f, found in claims.items():
        bad = [v for v in found if version not in ("unknown", v)]
        marker = "  <-- differs from live only if it claims pi itself" if bad else ""
        print(f"- {f}: {', '.join(found[:8])}{marker}")

    section("headings per file (look for contradictions and drift)")
    for f, t in texts.items():
        heads = [ln.strip() for ln in t.splitlines() if ln.startswith("#")]
        print(f"- {f}: {len(heads)} headings")
        for h in heads[:12]:
            print(f"    {h}")
        if len(heads) > 12:
            print(f"    … {len(heads) - 12} more")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
