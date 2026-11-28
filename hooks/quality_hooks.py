#!/usr/bin/env python3
"""Hooks of the batura-quality plugin (R45).

    python3 quality_hooks.py guard-edit     # PreToolUse  Edit|Write|MultiEdit
    python3 quality_hooks.py guard-commit   # PreToolUse  Bash
    python3 quality_hooks.py check-spec     # PostToolUse Edit|Write|MultiEdit
    python3 quality_hooks.py session-start  # SessionStart

Reads the hook's JSON from stdin. Standard library only: it runs on every matching tool call, so it
must start fast. guard-edit, check-spec and session-start do nothing outside a product that follows the
quality process; guard-commit applies everywhere, since no AI attribution is a rule of all Batura work.
Any unexpected error lets the action through: a hook must never stop work because of a bug of its own.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent

# Files of the quality repo that only a script writes (relative path regex → what writes it)
QUALITY_SCRIPT_FILES = [
    (r"release/[^/]+/results\.yaml", "record_result.py (results) or record_result.py --deliver-with-issue (the owner's decision)"),
    (r"release/[^/]+/coverage\.yaml", "coverage.py"),
    (r"release/[^/]+/manual-script\.md", "coverage.py --prepare"),
    (r"release/[^/]+/test-results/.+", "collect_run.py"),
    (r"release/[^/]+/quality-report[^/]*\.html", "report.py"),
    (r"propose/[^/]+/proposal[^/]*\.html", "proposal.py (a sent copy is never modified)"),
    (r"propose/[^/]+/findings\.md", "findings.py --record, from the propose-review skill (the team's decisions)"),
    (r"specs/_client-questions\.md", "client_questions.py"),
]

ATTRIBUTION = [
    r"co-authored-by:[^\n]*(claude|anthropic)",
    r"generated (with|by)[^\n]*claude",
    r"noreply@anthropic\.com",
    r"\U0001F916",
    r"\b(with|via|by|using) claude( code)?\b",
]
# git with global options before the subcommand too (`git -C ../app commit`, `git -c k=v commit`)
PUBLISHING = (r"\bgit(?:\s+(?:-[Cc]\s+\S+|--?[\w-]+(?:=\S+)?))*\s+(?:commit|tag|merge|notes)\b"
              r"|\bgh\s+pr\b|\bpullrequests\b")


# ---------------------------------------------------------------- locating the product

def _git_root(path: Path) -> Path | None:
    for p in [path, *path.parents]:
        if (p / ".git").exists():
            return p
    return None


def _is_quality(p: Path) -> bool:
    """A quality repo: its own git repo with product.yaml and specs/ (the plugin's test fixture is not one)."""
    return (p / "product.yaml").is_file() and (p / "specs").is_dir() and (p / ".git").exists()


def quality_of_file(path: Path) -> Path | None:
    """The quality repo that contains this path."""
    for p in path.parents:
        if _is_quality(p):
            return p
    return None


def code_repo_of(path: Path) -> tuple[Path, Path] | None:
    """(code repo, its quality repo) when the path is inside a code repo of a quality product."""
    repo = _git_root(path)
    if repo is None or _is_quality(repo):
        return None
    for sib in repo.parent.iterdir() if repo.parent.is_dir() else []:
        if sib.name.endswith("-quality") and _is_quality(sib):
            text = (sib / "product.yaml").read_text(encoding="utf-8", errors="ignore")
            if re.search(rf"^\s*-?\s*name:\s*['\"]?{re.escape(repo.name)}['\"]?\s*$", text, re.M):
                return repo, sib
    return None


def quality_near(cwd: Path) -> tuple[Path, Path | None] | None:
    """(quality repo, current code repo or None) for a session opened in a product folder, a code repo or the quality repo."""
    if _is_quality(cwd):
        return cwd, None
    root = _git_root(cwd)
    if root is not None and _is_quality(root):
        return root, None
    found = code_repo_of(cwd)
    if found:
        return found[1], found[0]
    if cwd.is_dir():
        for child in sorted(cwd.iterdir()):
            if child.name.endswith("-quality") and _is_quality(child):
                return child, None
    return None


# ---------------------------------------------------------------- output helpers

def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


def git(repo: Path, *args: str, timeout: int = 5) -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=4")
    try:
        res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout, env=env)
    except (subprocess.TimeoutExpired, OSError):
        return ""
    return res.stdout.strip() if res.returncode == 0 else ""


# ---------------------------------------------------------------- the hooks

def guard_edit(data: dict) -> None:
    ti = data.get("tool_input") or {}
    raw = ti.get("file_path")
    if not raw:
        return
    path = Path(raw)
    if not path.is_absolute():
        path = Path(data.get("cwd") or ".") / path
    path = path.resolve()

    q = quality_of_file(path)
    if q is not None:
        rel = path.relative_to(q).as_posix()
        for rx, script in QUALITY_SCRIPT_FILES:
            if re.fullmatch(rx, rel):
                deny(f"batura-quality: `{rel}` is written only by {script} (plugin scripts/). "
                     "Run the script instead of editing the file; see the skill that owns this step.")
                return
        return

    found = code_repo_of(path)
    if found is not None:
        repo, quality = found
        rel = path.relative_to(repo).as_posix()
        if rel == "contracts.lock" or rel.startswith("contracts/"):
            deny(f"batura-quality: `{repo.name}/{rel}` is a read-only copy of {quality.name}/contracts/. "
                 f"Change the contract in {quality.name}/contracts/ (propose while the propose is a draft, propose-review "
                 "once it is closed, or specs) and copy it with "
                 "`uv run <plugin>/scripts/sync_contracts.py <quality repo> <this repo>`.")


def guard_commit(data: dict) -> None:
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not re.search(PUBLISHING, cmd):
        return
    text = cmd
    for m in re.finditer(r"(?:-F|--file|--body-file)[ =]+(['\"]?)([^'\"\s]+)\1", cmd):
        f = Path(m.group(2))
        f = f if f.is_absolute() else Path(data.get("cwd") or ".") / f
        try:
            text += "\n" + f.read_text(encoding="utf-8", errors="ignore")[:20000]
        except OSError:
            pass
    for rx in ATTRIBUTION:
        m = re.search(rx, text, re.I)
        if m:
            deny(f"Batura rule: no AI attribution in commits, tags or pull requests (found: \"{m.group(0).strip()}\"). "
                 "Remove it: no Co-Authored-By trailer, no \"Generated with Claude Code\", no mention of Claude. "
                 "Authorship is the person's.")
            return


def check_spec(data: dict) -> None:
    ti = data.get("tool_input") or {}
    raw = ti.get("file_path")
    if not raw:
        return
    path = Path(raw)
    if not path.is_absolute():
        path = Path(data.get("cwd") or ".") / path
    path = path.resolve()
    q = quality_of_file(path)
    if q is None:
        return
    rel = path.relative_to(q).as_posix()
    m_spec = re.fullmatch(r"specs/([A-Z][A-Z0-9]*)\.md", rel)
    m_delta = re.fullmatch(r"propose/([^/]+)/spec-deltas/delta_[A-Z][A-Z0-9]*\.md", rel)
    if not (m_spec or m_delta):
        return
    uv = shutil.which("uv")
    if not uv:
        return
    # A spec is checked alone (--module skips proposes and releases); a delta needs the whole repo.
    only = ["--module", m_spec.group(1)] if m_spec else []
    try:
        res = subprocess.run([uv, "run", "--quiet", str(PLUGIN / "scripts" / "validate.py"), str(q), *only],
                             capture_output=True, text=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError):
        return
    where = rel if m_spec else f"propose/{m_delta.group(1)}"
    errors = [l[len("ERROR"):].strip() for l in res.stdout.splitlines()
              if l.startswith("ERROR") and where in l]
    # Only what this edit introduced: a spec being drafted is incomplete on purpose, and repeating the same
    # errors after every edit costs tokens and pushes to fix what is not written yet. The errors already
    # reported in this session are remembered per file; the first edit of a session shows them all once.
    seen_file = Path(tempfile.gettempdir()) / "batura-quality-hooks" / (hashlib.sha1(
        f"{data.get('session_id', '')}|{path}".encode()).hexdigest() + ".json")
    try:
        seen = set(json.loads(seen_file.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        seen = set()
    try:
        seen_file.parent.mkdir(parents=True, exist_ok=True)
        seen_file.write_text(json.dumps(errors), encoding="utf-8")
    except OSError:
        pass
    new = [e for e in errors if e not in seen]
    if new:
        shown = "\n".join(f"- {e}" for e in new[:15])
        more = f"\n(and {len(new) - 15} more)" if len(new) > 15 else ""
        known = len(errors) - len(new)
        known_txt = f" ({known} more already reported in this session, not repeated)" if known else ""
        print(json.dumps({"decision": "block",
                          "reason": f"batura-quality: validate.py reports {len(new)} new error(s) in {rel}{known_txt} "
                                    f"(data model {'§4.2' if m_spec else '§4.4'}):\n{shown}{more}\nFix them, or finish the part you are "
                                    "writing first; a module or a propose does not close with errors."}))


def session_start(data: dict) -> None:
    cwd = Path(data.get("cwd") or os.getcwd()).resolve()
    found = quality_near(cwd)
    if found is None:
        return
    q, repo = found
    # Only where the product is and the git warnings; the state itself is asked for with the command
    # (R56): running status.py here cost context on every start, resume and clear.
    out = [f"batura-quality: this session works on the product of {q.name} ({q}). "
           "Where a propose or release stands, and the next feature of a repo: /batura-quality:quality-status."]
    for r in [q, repo] if repo else [q]:
        if not git(r, "rev-parse", "--abbrev-ref", "@{u}"):
            continue
        git(r, "fetch", "--quiet", timeout=10)
        behind = git(r, "rev-list", "--count", "HEAD..@{u}")
        ahead = git(r, "rev-list", "--count", "@{u}..HEAD")
        if behind and behind != "0":
            out.append(f"WARNING: {r.name} is {behind} commit(s) behind its remote branch: ask the person to pull "
                       "before working (the quality repo is shared by the team).")
        if ahead and ahead != "0":
            out.append(f"NOTE: {r.name} has {ahead} local commit(s) not pushed; Claude never pushes, remind the person.")
    print("\n".join(out))


HOOKS = {"guard-edit": guard_edit, "guard-commit": guard_commit, "check-spec": check_spec,
         "session-start": session_start}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in HOOKS:
        print(f"usage: quality_hooks.py {{{'|'.join(HOOKS)}}}", file=sys.stderr)
        return 0
    try:
        data = json.load(sys.stdin)
        HOOKS[sys.argv[1]](data)
    except Exception:  # noqa: BLE001 — a bug in a hook never blocks the person's work
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
