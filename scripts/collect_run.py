# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Collect the JUnit XML of a local test run into a release (data model §4.10).

    uv run collect_run.py <quality repo> <release-id> <repo> <results> [<results> ...] --command "<cmd>"
                          [--platforms Web,iOS] [--toolchain "<versions>"] [--sut repo=sha ...] [--notes "…"]
    uv run collect_run.py <quality repo> --dry-run <repo> <results> [<results> ...]
    uv run collect_run.py <quality repo> --dry-run <repo> <results> [<results> ...] --propose <ref> --feature T<NN>

<results> are folders or globs, relative to the repo, where the run left its JUnit XML (the repo's
CLAUDE.md says where). The script runs nothing: the suite is run first, following the repo's CLAUDE.md.

It refuses if the repo's HEAD is not the commit recorded in release.yaml or if a tracked file is
modified (data model §4.10, R25). Then it copies the XML into release/<id>/test-results/<repo>/<yyyymmdd>-local/
and writes run.yaml with the commit, the date, the person (from git, never an AI), the machine, the
command, the totals read from the XML and the platforms. For an e2e run, --sut lists every repo it
exercised with its commit.

--dry-run copies nothing and needs no release: it reads the XML and prints the totals and the case IDs
found in the test names (the check `setup` ends with). With --propose and --feature it is the check `plan` runs
before writing `Implemented on` (R77): it lists the Automated cases of that feature, on the platforms of the repo,
that no test carrying their ID (in its name or linked in specs/_tests.yaml) ran in that XML, and exits 1 if there
is any. Each one gets its test, or a `not-automatable` finding in the repo's _findings.md.
"""
from __future__ import annotations

import argparse
import glob
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import (dump_yaml, feature_automated, find_quality, git, link_ids, parse_junit, test_id_regex,  # noqa: E402
                  test_links, today, today_compact)


def xml_files(repo: Path, patterns: list[str]) -> list[Path]:
    out = []
    for pat in patterns:
        base = repo / pat
        if base.is_dir():
            out += [p for p in base.rglob("*.xml")]
        elif base.is_file():
            out.append(base)
        else:
            out += [Path(p) for p in glob.glob(str(base), recursive=True) if p.endswith(".xml")]
    return sorted(set(out))


def totals(files: list[Path], id_rx, repo: str = "", links: dict | None = None, ran: set | None = None) -> tuple[dict, set]:
    """Totals and case IDs of the XML; `ran`, if given, collects the IDs of the tests that ran (not skipped)."""
    t = {"tests": 0, "passed": 0, "failed": 0, "skipped": 0}
    ids = set()
    for f in files:
        for r in link_ids(parse_junit(f, id_rx), repo, links or {}):
            t["tests"] += 1
            t[r.status] += 1
            ids |= set(r.ids)
            if ran is not None and r.status != "skipped":
                ran |= set(r.ids)
    return t, ids


def feature_check(q, ref: str, fid: str, repo_name: str, ran: set) -> int:
    """The Automated cases of a feature on the repo's platforms without a test that ran (R77)."""
    if not q.propose(ref):
        print(f"ERROR    propose/{ref}/propose.yaml does not exist")
        return 2
    if not q.feature(ref, fid):
        print(f"ERROR    {fid} is not a feature of {ref}")
        return 2
    plats = list(q.repo(repo_name).get("platforms") or [])
    expected = feature_automated(q, ref, fid, plats)
    missing = {cid: p for cid, p in expected.items() if cid not in ran}
    if not expected:
        print(f"{ref}/{fid}: no Automated case on {', '.join(plats) or 'the platforms of ' + repo_name}")
        return 0
    if not missing:
        print(f"{ref}/{fid}: every Automated case on {', '.join(plats)} has a test that ran: {', '.join(sorted(expected))}")
        return 0
    print(f"{ref}/{fid}: {len(missing)} Automated case(s) without a test that ran in {repo_name}:")
    for cid, p in sorted(missing.items()):
        print(f"  - {cid} ({', '.join(p)})")
    print("Write each test with the case ID in its name, or record a not-automatable finding; then Implemented on.")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality")
    ap.add_argument("args", nargs="+", help="<release-id> <repo> <results>… (or, with --dry-run, <repo> <results>…)")
    ap.add_argument("--dry-run", action="store_true", help="read the XML and print totals and case IDs; copy nothing")
    ap.add_argument("--command", action="append", default=[], help="command(s) that produced the results")
    ap.add_argument("--platforms", help="platforms the run counts for (default: the repo's in product.yaml)")
    ap.add_argument("--toolchain", default="", help="versions of the tools (JDK, Gradle, Node, browser…)")
    ap.add_argument("--sut", action="append", default=[], help="e2e: repo=sha of every repo the run exercised")
    ap.add_argument("--notes", default="")
    ap.add_argument("--propose", help="with --dry-run and --feature: the propose of the feature")
    ap.add_argument("--feature", help="with --dry-run: list the feature's Automated cases no test ran (R77)")
    a = ap.parse_args()
    if bool(a.propose) != bool(a.feature) or (a.feature and not a.dry_run):
        ap.error("--propose and --feature go together, with --dry-run")
    q = find_quality(a.quality)
    id_rx = test_id_regex(q.prefixes)

    if a.dry_run:
        repo_name, patterns = a.args[0], a.args[1:]
        repo = q.sibling(repo_name)
        files = xml_files(repo, patterns)
        if not files:
            print(f"ERROR    no JUnit XML found in {repo_name} under {', '.join(patterns)}: check the repo's CLAUDE.md")
            return 2
        ran: set = set()
        t, ids = totals(files, id_rx, repo_name, test_links(q), ran)
        print(f"{repo_name}: {len(files)} XML file(s), {t['tests']} tests, {t['passed']} passed, "
              f"{t['failed']} failed, {t['skipped']} skipped")
        print(f"Case IDs (in test names or linked in specs/_tests.yaml): {', '.join(sorted(ids)) or 'none'}")
        if a.feature:
            return feature_check(q, a.propose, a.feature, repo_name, ran)
        return 0

    if len(a.args) < 3:
        ap.error("needs <release-id> <repo> <results>…")
    rid, repo_name, patterns = a.args[0], a.args[1], a.args[2:]
    if q.product.get("profile") == "internal":
        print("ERROR    legacy collection cannot attest a FitOS release; use the staged runner when available")
        return 2
    rel = q.release(rid)
    if not rel:
        print(f"ERROR    release/{rid}/release.yaml not found (record creates it)")
        return 2
    repo = q.sibling(repo_name)
    if not repo.is_dir():
        print(f"ERROR    {repo_name} is not cloned next to the quality repo")
        return 2
    is_e2e = bool(a.sut)
    head = git(repo, "rev-parse", "HEAD")
    if not is_e2e:
        want = str(((rel.get("repos") or {}).get(repo_name) or {}).get("commit") or "")
        if not want:
            print(f"ERROR    {repo_name} has no commit in release.yaml: record asks the branch and records it first")
            return 2
        if not (head.startswith(want) or want.startswith(head)):
            print(f"ERROR    {repo_name} is at {head[:8]}, release.yaml says {want[:8]}: run the suite on the recorded commit")
            return 2
    if git(repo, "status", "--porcelain", "--untracked-files=no"):
        print(f"ERROR    {repo_name} has modified tracked files: a run counts only on a clean working tree")
        return 2
    files = xml_files(repo, patterns)
    if not files:
        print(f"ERROR    no JUnit XML found in {repo_name} under {', '.join(patterns)}: check the repo's CLAUDE.md")
        return 2

    base = q.release_dir(rid) / "test-results" / repo_name
    name, n = f"{today_compact()}-local", 1
    while (base / name).exists():
        n += 1
        name = f"{today_compact()}-local-{n}"
    dest = base / name
    for f in files:
        rel_path = f.relative_to(repo) if f.is_relative_to(repo) else Path(f.name)
        target = dest / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, target)
    t, ids = totals(files, id_rx, repo_name, test_links(q))
    plats = [p.strip() for p in a.platforms.split(",")] if a.platforms else list(q.repo(repo_name).get("platforms", []))
    data = {"schema": 1, "repo": repo_name, "commit": head, "date": today(),
            "run_by": git(repo, "config", "user.name", check=False) or "",
            "machine": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "toolchain": a.toolchain, "commands": a.command, "platforms": plats,
            "result": f"{t['tests']} tests, {t['passed']} passed, {t['failed']} failed, {t['skipped']} skipped"}
    if is_e2e:
        data["system_under_test"] = dict(x.split("=", 1) for x in a.sut)
    if a.notes:
        data["notes"] = a.notes
    dump_yaml(dest / "run.yaml", data)
    print(f"release/{rid}/test-results/{repo_name}/{name}: {len(files)} XML file(s), {data['result']}; "
          f"{len(ids)} case ID(s). Now run coverage.py.")
    if not a.command:
        print("NOTE     no --command given: write the command you ran in run.yaml → commands")
    return 0


if __name__ == "__main__":
    sys.exit(main())
