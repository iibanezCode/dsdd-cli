# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""The findings of a propose in every code repo, for propose-review (data model §4.7, §4.13).

    uv run findings.py <quality repo> <propose-reference>            # every finding, reviewed or not
    uv run findings.py <quality repo> <propose-reference> --pending  # only those not reviewed yet
    uv run findings.py <quality repo> <propose-reference> --no-fetch
    uv run findings.py <quality repo> <propose-reference> --record <repo>:T03-F1 --decision "<text>" --changed "<text>"
    uv run findings.py <quality repo> <propose-reference> --record <repo>:T03-F1 --deferred --decision "<text>"
    uv run findings.py <quality repo> <propose-reference> --record <repo>:T03-F1 --from <earlier ref> --decision "<text>"

Fetches each repo the propose's features touch and reads docs/plans/<ref>/_findings.md on every remote
branch (every local branch when the repo has no remote), so a finding still on a working branch counts.
A finding is listed once per repo and ID, with the branch it was read from and the date and author of the
commit that added it.

findings.md of the quality repo (§4.13) is never edited by hand (a hook blocks it): propose-review writes each
decision with --record, which takes the repo and type from the finding itself, adds one row with the review date
(--date, today by default) and refuses a finding that does not exist or was already reviewed.

--deferred leaves a finding for later (R78): its Decision starts with `Deferred: `. Once the propose is delivered,
status.py with no arguments lists it until a propose-review of a later propose takes it with --from <ref>, which
writes a row `<ref>/<repo>:T03-F1` in the later propose's findings.md (repo and type from the deferred row).
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import DEFERRED, deferred_findings, find_quality, findings_rows, propose_findings, reviewed_findings  # noqa: E402

ORDER = {"spec-change": 0, "internal-case": 1, "not-automatable": 2, "defect": 3}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality")
    ap.add_argument("propose")
    ap.add_argument("--pending", action="store_true", help="only the findings not reviewed yet")
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--record", metavar="REPO:ID", help="write the team's decision on this finding in findings.md")
    ap.add_argument("--decision", help="with --record: what the team decided")
    ap.add_argument("--changed", default="—", help="with --record: what was changed (files and IDs), or —")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="with --record: the review date")
    ap.add_argument("--deferred", action="store_true", help="with --record: leave the finding for a later propose")
    ap.add_argument("--from", dest="from_ref", metavar="REF",
                    help="with --record: take a finding deferred by this earlier, delivered propose")
    args = ap.parse_args()
    if args.record and not args.decision:
        ap.error("--record needs --decision")
    if (args.deferred or args.from_ref) and not args.record:
        ap.error("--deferred and --from go with --record")
    q = find_quality(args.quality)
    if not q.propose(args.propose):
        print(f"ERROR    propose/{args.propose}/propose.yaml does not exist")
        return 2
    reviewed = reviewed_findings(q, args.propose)
    if args.from_ref:
        return take_deferred(q, args)
    found, notes = propose_findings(q, args.propose, not args.no_fetch)
    if args.record:
        return record(q, args, found, reviewed)
    rows = [f for f in found if not (args.pending and f.key in reviewed)]
    rows.sort(key=lambda f: (not f.blocks, ORDER.get(f.type, 9), f.repo, f.id))
    for n in notes:
        print(f"NOTE     {n}")
    pending = sum(1 for f in found if f.key not in reviewed)
    blocking = sum(1 for f in found if f.key not in reviewed and f.blocks)
    print(f"Findings of {args.propose}: {len(found)} · not reviewed {pending} · blocking {blocking}")
    earlier = deferred_findings(q)
    if earlier:
        print(f"Deferred by earlier proposes: {len(earlier)} (take them with --record <key> --from <ref>)")
        for r in earlier:
            print(f"- {r['propose']} · {r['key']} · {r['type']} · {r['decision']}")
    by_type: dict = {}
    for f in rows:
        by_type.setdefault(f.type, []).append(f)
    for kind in sorted(by_type, key=lambda k: ORDER.get(k, 9)):
        print(f"\n## {kind}")
        for f in by_type[kind]:
            state = "reviewed" if f.key in reviewed else ("BLOCKS" if f.blocks else "pending")
            print(f"- {f.key} · {state} · {f.text}")
            print(f"  {f.where or '—'} · {f.author or '?'} {f.date or ''} · {f.branch}")
    return 0


def cell(text: str) -> str:
    return " ".join(str(text).replace("|", "/").split())


def record(q, args, found: list, reviewed: set) -> int:
    key = args.record.strip("`")
    match = next((f for f in found if f.key == key), None)
    if not match:
        print(f"ERROR    {key} is not a finding of {args.propose} in any repo (run without --record to list them)")
        return 2
    if key in reviewed:
        print(f"ERROR    {key} is already in findings.md: rows are never changed")
        return 2
    decision = cell(args.decision)
    if args.deferred and not decision.startswith(DEFERRED):
        decision = f"{DEFERRED} {decision}"
    write_row(q, args.propose, [key, match.repo, match.type, decision, cell(args.changed or "—"), args.date])
    print(f"{key}: {match.type} · {decision} → findings.md")
    return 0


def write_row(q, ref: str, row: list) -> None:
    path = q.propose_dir(ref) / "findings.md"
    if path.exists():
        text = path.read_text(encoding="utf-8").rstrip("\n") + "\n"
    else:
        text = (f"# Findings · {ref}\n\n| # | Repo | Type | Decision | Changed | Review |\n"
                "|---|------|------|----------|---------|--------|\n")
    path.write_text(text + "| " + " | ".join(row) + " |\n", encoding="utf-8")


def take_deferred(q, args) -> int:
    """A finding deferred by an earlier, delivered propose, decided now by this propose's review (R78)."""
    key, src = args.record.strip("`"), args.from_ref
    if q.propose(src).get("status") != "delivered":
        print(f"ERROR    {src} is not a delivered propose: only the findings it deferred are taken with --from")
        return 2
    row = next((r for r in findings_rows(q, src) if r["key"] == key), None)
    if not row or not row["decision"].startswith(DEFERRED):
        print(f"ERROR    {key} is not a finding deferred by {src} (status.py with no arguments lists them)")
        return 2
    new_key = f"{src}/{key}"
    for ref in q.propose_refs():
        if new_key in reviewed_findings(q, ref):
            print(f"ERROR    {new_key} was already taken by {ref}: rows are never changed")
            return 2
    decision = cell(args.decision)
    if args.deferred and not decision.startswith(DEFERRED):
        decision = f"{DEFERRED} {decision}"
    write_row(q, args.propose, [new_key, row["repo"], row["type"], decision, cell(args.changed or "—"), args.date])
    print(f"{new_key}: {row['type']} · {decision} → findings.md of {args.propose}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
