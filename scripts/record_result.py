# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Record the result of one manual check in results.yaml (data model §4.9, R39).

    uv run record_result.py <quality repo> <release-id> <case> <platform> OK|KO|Blocked [--issue X] [--note "…"]
    uv run record_result.py <quality repo> <release-id> --pending
    uv run record_result.py <quality repo> <release-id> <case> <platform> --deliver-with-issue \
                            --decided-by <owner> --reason "…" --fix-in <version> [--issue X]

The case × platform must be a Manual check of the release's matrix. A KO needs --issue; a Blocked
needs --note. The date is today and the person comes from git (never an AI). It fills the empty line
`coverage.py --prepare` left for that check, or appends a new one; a line that already has a result is
never changed (testing again after a fix is a new line).

--deliver-with-issue records the owner's decision to deliver a KO anyway (deliver closing §5.1, R9): on
the last KO line of a Manual check, or as a new `automated: true` line for a failing automated test
(which then needs --issue). It never changes a result.

--pending lists the Manual checks still without a result, by platform and module, with each case's
Given/When/Then and the verification points of that platform: what the person has to test.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from matrix import compute  # noqa: E402
from qlib import GWT_LABELS, PLATFORMS, RESULTS, dump_yaml, find_quality, git, load_yaml, today  # noqa: E402


def case_of(data: dict, cid: str):
    if cid in data["propose_cases"]:
        return data["propose_cases"][cid][1]
    spec = data["specs"].get(cid.split("-")[0])
    return spec.case(cid) if spec else None


def points_for(case, platform: str) -> list[str]:
    return [p.split(":", 1)[1].strip() for p in (case.points if case else []) if p.split(":", 1)[0].strip() == platform]


def pending(q, rid: str, data: dict) -> int:
    gwt = GWT_LABELS.get(q.language, GWT_LABELS["en"])
    todo = [c for c in data["checks"] if c.expected == "Manual" and c.status == "Not run"]
    if not todo:
        print("No manual check is pending.")
        return 0
    print(f"{len(todo)} manual check(s) pending in release {rid}")
    order = sorted(todo, key=lambda c: (c.platform, c.module, c.scope != "propose", c.case))
    last = None
    for c in order:
        if (c.platform, c.module) != last:
            print(f"\n## {c.platform} · {c.module} — {q.module_name(c.module)}")
            last = (c.platform, c.module)
        case = case_of(data, c.case)
        kind = "regression" if c.scope == "regression" else c.propose
        print(f"\n{c.case} · {case.title if case else ''}  [{c.priority} · {kind}]")
        for label in gwt:
            if case and label in case.gwt:
                print(f"  {label} {case.gwt[label]}")
        for p in points_for(case, c.platform):
            print(f"  · check: {p}")
    return 0


def deliver_with_issue(q, rid: str, a, check, cid: str, platform: str) -> int:
    if check.status != "KO":
        print(f"ERROR    {cid} on {platform} is {check.status}: only a KO can be delivered with an issue")
        return 2
    missing = [f"--{n.replace('_', '-')}" for n in ("decided_by", "reason", "fix_in") if not getattr(a, n)]
    if missing:
        print(f"ERROR    delivering with an issue needs {', '.join(missing)} (the owner's decision, never Claude's)")
        return 2
    decision = {"decided_by": a.decided_by, "reason": a.reason, "fix_in": a.fix_in}
    path = q.release_dir(rid) / "results.yaml"
    results = load_yaml(path, {}) or {}
    results.setdefault("schema", 1)
    results.setdefault("release", rid)
    lines = results.get("executions") or []
    results["executions"] = lines
    if check.expected == "Manual":
        line = next((l for l in reversed(lines) if l.get("id") == cid and l.get("platform") == platform
                     and str(l.get("result") or "").strip() == "KO"), None)
        if line is None:
            print(f"ERROR    no KO line for {cid} on {platform} in results.yaml")
            return 2
        line["delivered_with_issue"] = decision
        if a.issue and not line.get("issue"):
            line["issue"] = a.issue
    else:
        if not a.issue:
            print("ERROR    a failing automated test delivered with an issue needs --issue (the ticket)")
            return 2
        lines.append({"id": cid, "platform": platform, "result": "KO", "date": today(),
                      "by": git(q.root, "config", "user.name", check=False) or "", "note": a.note,
                      "issue": a.issue, "delivered_with_issue": decision, "automated": True})
    dump_yaml(path, results)
    print(f"{cid} · {platform}: delivered with issue, decided by {a.decided_by}, fix in {a.fix_in}.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality")
    ap.add_argument("release")
    ap.add_argument("case", nargs="?")
    ap.add_argument("platform", nargs="?")
    ap.add_argument("result", nargs="?")
    ap.add_argument("--issue", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--pending", action="store_true", help="list the manual checks still without a result")
    ap.add_argument("--deliver-with-issue", action="store_true", help="record the owner's decision to deliver a KO")
    ap.add_argument("--decided-by", default="")
    ap.add_argument("--reason", default="")
    ap.add_argument("--fix-in", default="")
    a = ap.parse_args()
    q = find_quality(a.quality)
    rel = q.release(a.release)
    if not rel:
        print(f"ERROR    release/{a.release}/release.yaml not found")
        return 2
    if rel.get("status") == "delivered":
        print(f"ERROR    release {a.release} is already delivered")
        return 2
    data = compute(q, a.release)
    if a.pending:
        return pending(q, a.release, data)
    if not (a.case and a.platform and (a.result or a.deliver_with_issue)):
        ap.error("needs <case> <platform> <result>, --deliver-with-issue or --pending")
    platform = next((p for p in PLATFORMS if p.lower() == a.platform.lower()), a.platform)
    cid = a.case.upper().replace("_", "-")
    if a.deliver_with_issue:
        check = next((c for c in data["checks"] if c.case == cid and c.platform == platform), None)
        if check is None:
            print(f"ERROR    {cid} on {platform} is not a check of release {a.release}")
            return 2
        return deliver_with_issue(q, a.release, a, check, cid, platform)
    result = {"ok": "OK", "ko": "KO", "blocked": "Blocked"}.get(a.result.lower(), a.result)
    if result not in RESULTS:
        print(f"ERROR    result must be one of {', '.join(RESULTS)}")
        return 2
    check = next((c for c in data["checks"] if c.case == cid and c.platform == platform), None)
    if check is None:
        print(f"ERROR    {cid} on {platform} is not a check of release {a.release}")
        return 2
    if check.expected != "Manual":
        print(f"ERROR    {cid} on {platform} is {check.expected}: its result comes from the test runs, not from here")
        return 2
    if result == "KO" and not a.issue:
        print("ERROR    a KO needs --issue (the ticket where the defect is tracked)")
        return 2
    if result == "Blocked" and not a.note:
        print("ERROR    a Blocked result needs --note (why it could not be tested)")
        return 2

    path = q.release_dir(a.release) / "results.yaml"
    results = load_yaml(path, {}) or {}
    results.setdefault("schema", 1)
    results.setdefault("release", a.release)
    lines = results.get("executions") or []
    results["executions"] = lines
    entry = {"id": cid, "platform": platform, "result": result, "date": today(),
             "by": git(q.root, "config", "user.name", check=False) or "", "note": a.note, "issue": a.issue}
    slot = next((l for l in lines if l.get("id") == cid and l.get("platform") == platform
                 and not str(l.get("result") or "").strip()), None)
    if slot is not None:
        slot.update(entry)
    else:
        lines.append(entry)
    dump_yaml(path, results)
    left = sum(1 for c in data["checks"] if c.expected == "Manual" and c.status == "Not run"
               and (c.case, c.platform) != (cid, platform))
    print(f"{cid} · {platform}: {result}" + (f" ({a.issue})" if a.issue else "") + f". {left} manual check(s) left.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
