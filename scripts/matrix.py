"""The matrix of expected checks of a release and its statuses (data model §4.14)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from qlib import Quality, git_run, load_runs, load_yaml, parse_evidence, plan_texts, ref_exists, resolved, run_platforms

SKIPPED = "Skipped (owner)"   # a manual regression check of a module in release.yaml → regression_skip (R79)
MANUAL_REGRESSION_LIMIT = 30  # above it, --prepare shows the count per module so the owner may leave some out


def regression_skip(rel: dict) -> dict:
    """module → {module, reason, decided_by} from release.yaml → regression_skip."""
    return {e.get("module"): e for e in rel.get("regression_skip") or [] if isinstance(e, dict) and e.get("module")}


@dataclass
class Check:
    case: str
    platform: str
    scope: str                 # propose | regression
    propose: str | None
    module: str
    priority: str
    expected: str              # Automated | Manual | Unset
    status: str = "Not run"    # OK | KO | Blocked | Not run | Skipped (owner)
    reason: str = ""           # regression only: always · diff · plan · module (R85)
    source: str = ""
    date: str = ""
    note: str = ""
    issue: str = ""
    delivered_with_issue: dict | None = None
    tests: list = field(default_factory=list)


def _propose_case_map(q: Quality, proposes: list[str]):
    """case id → (propose ref, Case) for the new and modified cases of the release's proposes (all their deltas)."""
    out, modules, removed = {}, set(), set()
    for ref in proposes:
        delta = q.delta(ref)
        for case in delta.propose_cases():
            out[case.id] = (ref, case)
        modules |= set(delta.modules)
        removed |= delta.removed_case_ids()
    return out, modules, removed


def compute(q: Quality, rid: str) -> dict:
    rel = q.release(rid)
    proposes = rel.get("proposes", []) or []
    specs = q.specs()
    feat_cases, touched, removed = _propose_case_map(q, proposes)
    for ref in proposes:   # removing a requirement removes its cases (§6)
        for m in q.delta(ref).modules.values():
            for r in m.removed_reqs:
                old = specs[m.prefix].requirement(r.id) if m.prefix in specs else None
                removed |= {c.id for c in (old.cases if old else [])}
    checks: list[Check] = []
    warnings: list[str] = []

    feat_cases = {cid: (ref, resolved(specs, patch)) for cid, (ref, patch) in feat_cases.items()}  # as the delta leaves them (§4.4)
    for cid, (ref, case) in feat_cases.items():
        ver = case.verification
        if not ver:
            warnings.append(f"{cid} ({ref}) has no platforms in its Verification")
        for plat, mode in ver.items():
            checks.append(Check(case=cid, platform=plat, scope="propose", propose=ref, module=case.prefix,
                                priority=case.priority, expected=mode or "Unset"))
            if not mode:
                warnings.append(f"{cid} on {plat} ({ref}): mode not set (the propose closes it)")

    reasons, untraced, notes = impact(q, rid, rel, specs, proposes)
    warnings += notes
    for prefix, spec in specs.items():
        for case in spec.all_cases():
            if case.id in feat_cases or case.id in removed:
                continue
            for plat, mode in case.verification.items():
                if mode == "Automated" or (mode == "Manual" and case.priority == "High"):
                    reason = "always"
                elif mode != "Manual":
                    continue
                elif reasons is None:   # a product with no inventory: by module (R85)
                    reason = "module" if prefix in touched else ""
                else:
                    reason = reasons.get(case.id, "")
                if reason:
                    checks.append(Check(case=case.id, platform=plat, scope="regression", propose=None, module=prefix,
                                        priority=case.priority, expected=mode, reason=reason))

    index = {(c.case, c.platform): c for c in checks}

    # automated results
    runs = load_runs(q, rid)
    for run in runs:
        if not run.counts:
            warnings.append(f"run {run.repo}/{run.name} does not count: {run.why_not}")
            continue
        plats = run_platforms(run, q)
        for t in run.tests:
            for cid in t.ids:
                for plat in plats:
                    chk = index.get((cid, plat))
                    if chk and chk.expected == "Automated":
                        chk.tests.append((run, t))
    for chk in checks:
        if chk.expected != "Automated" or not chk.tests:
            continue
        statuses = {t.status for _, t in chk.tests}
        if "failed" in statuses:
            chk.status = "KO"
        elif statuses == {"skipped"} or ("skipped" in statuses and q.product.get("profile") == "internal"):
            chk.status = "Not run"
        else:
            chk.status = "OK"
        run, t = chk.tests[0]
        chk.source = f"test-results/{run.repo}/{run.name} · " + ", ".join(sorted({x.name for _, x in chk.tests}))[:300]
        chk.date = str(run.data.get("date", ""))[:10]

    # manual results (and the owner's decisions on automated failures)
    results = load_yaml(q.release_dir(rid) / "results.yaml", {}) or {}
    for n, line in enumerate(results.get("executions", []) or []):
        key = (line.get("id"), line.get("platform"))
        chk = index.get(key)
        if chk is None:
            continue
        result = (line.get("result") or "").strip()
        if not result:
            continue
        if line.get("automated"):
            if line.get("delivered_with_issue"):
                chk.delivered_with_issue = line.get("delivered_with_issue")
                chk.issue = line.get("issue", "")
            continue
        if chk.expected == "Automated":
            continue
        chk.status = result
        chk.source = f"results.yaml line {n + 1}"
        chk.date = str(line.get("date", ""))
        chk.note = line.get("note", "") or ""
        chk.issue = line.get("issue", "") or ""
        chk.delivered_with_issue = line.get("delivered_with_issue")

    # the owner's decision to leave the manual regression of a module out: a result recorded anyway still wins
    skip = regression_skip(rel)
    for chk in checks:
        if chk.scope == "regression" and chk.expected == "Manual" and chk.module in skip and chk.status == "Not run":
            e = skip[chk.module]
            chk.status = SKIPPED
            chk.source = f"regression_skip: {e.get('reason', '')} ({e.get('decided_by', '')})"

    for chk in checks:
        if chk.status == "Not run" and not chk.source:
            chk.source = "no test with its ID in a run that counts" if chk.expected == "Automated" \
                else "results.yaml (no result yet)"

    return {"release": rid, "proposes": proposes, "checks": checks, "runs": runs, "warnings": warnings,
            "propose_cases": feat_cases, "specs": specs, "untraced": untraced, "by_impact": reasons is not None}


def summary(checks: list[Check]) -> dict:
    out = {}
    for scope in ("propose", "regression"):
        sub = [c for c in checks if c.scope == scope]
        out[scope] = {s: sum(1 for c in sub if c.status == s) for s in ("OK", "KO", "Blocked", "Not run", SKIPPED)}
        out[scope]["total"] = len(sub) - out[scope][SKIPPED]  # what is expected to run; the skipped apart
    return out


def manual_regression_by_module(checks: list[Check]) -> dict:
    """module → number of manual regression checks still in the matrix (the skipped ones left out)."""
    out: dict = {}
    for c in checks:
        if c.scope == "regression" and c.expected == "Manual" and c.status != SKIPPED:
            out[c.module] = out.get(c.module, 0) + 1
    return out


def problem_items(checks: list[Check]) -> list[tuple[str, str]]:
    """What stops the delivery, per the delivery rules of the deliver step, as (kind, text). Kinds: `ko` (a KO
    nobody decided to deliver: record_result --deliver-with-issue), `unverified` (new work Blocked or Not run: the
    only kind merge.py --force may cover, R78) and `unset` (no mode: propose-review)."""
    out = []
    for c in checks:
        decided = bool(c.delivered_with_issue)
        if c.status == "KO" and not decided:
            out.append(("ko", f"{c.case} on {c.platform}: KO without the owner's decision to deliver with it"))
        if c.scope == "propose" and c.status in ("Blocked", "Not run"):
            out.append(("unverified", f"{c.case} on {c.platform}: {c.status} (new work is delivered verified)"))
        if c.expected == "Unset":
            out.append(("unset", f"{c.case} on {c.platform}: verification mode not set"))
    return out


def delivery_problems(checks: list[Check], rel: dict | None = None) -> list[str]:
    """What stops the delivery; with the release, the checks the owner forced (release.yaml → forced) left out."""
    forced = set(((rel or {}).get("forced") or {}).get("checks") or [])
    return [text for _, text in problem_items(checks) if text not in forced]


# --------------------------------------------------------------------------- regression by impact (R85)

REGRESSION_RX = re.compile(r"\*\*Regression:\*\*(.*)$")
NOT_CODE = ("docs/", "contracts/")   # changed files that are never behaviour: plans, the contracts copy


class Diffs:
    """Files changed in a repo between two commits, and the renames to follow a path across them."""

    def __init__(self, repo: Path, recorded: str):
        self.repo, self.recorded, self.cache = repo, recorded, {}

    def since(self, base: str) -> tuple[set, dict]:
        if base not in self.cache:
            code, out = git_run(self.repo, "diff", "--name-status", "--find-renames", base, self.recorded)
            changed, renames = set(), {}
            for line in out.splitlines() if code == 0 else []:
                parts = line.split("\t")
                if parts[0].startswith("R") and len(parts) == 3:
                    renames[parts[1]] = parts[2]
                    changed.add(parts[2])
                elif len(parts) >= 2:
                    changed.add(parts[-1])
            self.cache[base] = (changed, renames) if code == 0 else (None, {})
        return self.cache[base]


def impact(q, rid: str, rel: dict, specs: dict, proposes: list) -> tuple[dict | None, dict, list]:
    """Which Manual Normal regression checks a delivery brings, and why (data model §4.14, R85): case ID → `diff`
    or `plan`. None when the catalog has no Evidence with a sha (a product with no inventory): by module then.
    Also, per repo, the changed files no trace cites (`untraced`), and notes."""
    evidence = {}   # requirement → [(repo, sha, path)]
    for spec in specs.values():
        for r in spec.requirements:
            for raw in r.evidence:
                ev = parse_evidence(raw)
                if ev and ev.sha:
                    evidence.setdefault(r.id, []).append((ev.repo, ev.sha, ev.path))
    if not evidence:
        return None, {}, []
    by_case = {c.id: r.id for s in specs.values() for r in s.requirements for c in r.cases}
    delivered = sorted(x for x in q.release_ids() if x < rid and q.release(x).get("status") == "delivered")
    mapdata = load_yaml(q.map_path, {}) or {}
    reasons, untraced, notes, hit = {}, {}, [], set()
    for name, r in (rel.get("repos") or {}).items():
        recorded, repo = str((r or {}).get("commit") or ""), q.sibling(name)
        if not (repo / ".git").exists() or not ref_exists(repo, recorded):
            notes.append(f"{name}: not cloned or {recorded[:8] or 'no commit'} not found: its diff brings no regression")
            continue
        base = next((str(((q.release(x).get("repos") or {}).get(name) or {}).get("commit") or "")
                     for x in reversed(delivered) if ((q.release(x).get("repos") or {}).get(name) or {}).get("commit")), "")
        diffs = Diffs(repo, recorded)
        cited = set()
        for rid_req, evs in evidence.items():
            for repo_name, sha, path in evs:
                if repo_name != name:
                    continue
                changed, renames = diffs.since(base if base else sha)
                if base:   # follow the path from the Evidence's own sha to the base
                    _, moved = diffs.since(sha)
                    path = moved.get(path, path)
                else:
                    path = renames.get(path, path)
                cited.add(path)
                if changed and path in changed:
                    hit.add(rid_req)
        map_base = str((mapdata.get("baseline") or {}).get(name) or "")
        for e in mapdata.get("entries") or []:
            if e.get("repo") != name or not e.get("where") or e.get("gone"):
                continue
            path = e["where"].rsplit(":", 1)[0]
            cited.add(path)
            ref = base or map_base
            changed, _ = diffs.since(ref) if ref_exists(repo, ref) else (None, {})
            if changed and path in changed:
                hit |= set(e.get("requirements") or [])
        ref = base or map_base
        changed, _ = diffs.since(ref) if ref_exists(repo, ref) else (None, {})
        if changed is not None:
            n = sum(1 for f in changed if f not in cited and not f.startswith(NOT_CODE))
            if n:
                untraced[name] = n
        for ref_p in proposes:   # the plans' Regression lists, at the recorded commit
            for _, _, text in plan_texts(repo, ref_p, recorded):
                for line in text.splitlines():
                    m = REGRESSION_RX.search(line)
                    if m:
                        for cid in re.findall(r"\b[A-Z][A-Z0-9]*-\d{3}\b", m.group(1)):
                            reasons.setdefault(cid, "plan")
    for cid, req in by_case.items():
        if req in hit:
            reasons[cid] = "diff"
    return reasons, untraced, notes
