# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Where a propose or a release is, and what comes next.

    uv run status.py <quality repo>                       # every open propose and planned release
    uv run status.py <quality repo> <propose-reference>   # one propose: sprint × feature × repo
    uv run status.py <quality repo> --next <repo> [<ref>] # the next feature to plan in a code repo
    uv run status.py <quality repo> --release <id>        # one release: what blocks it and the moment of deliver

Everything is read from the files; there is no separate tracker. The state of each feature in each repo is
derived from its plan on the propose's branch origin/feature/<ref>, or on origin/develop when that branch does not
exist, after a fetch (data model §5, R80); --no-fetch skips the fetch. A plan on any other remote branch also
counts, as Planning or Planned (never Implemented), and --next does not hand its feature to anyone else; a feature
with plans on two branches is reported. --next also lists the blocking findings not reviewed of the feature it
gives, from any repo: only those stop its plan (R81).

For a release, every feature of its proposes must be Implemented at the commit release.yaml records for each repo
it touches, read with `git show <commit>:docs/plans/<ref>/T<NN>-*.md` (R77); a propose in `removed` whose feature
is Implemented at a recorded commit is warned about (R79). A blocking finding not reviewed blocks the delivery, and
every other problem the closing refuses on (qlib.closing_check, the same rules merge.py applies: findings not
reviewed, Evidence missing or above three lines) is a warning. The release is in one of the four moments of deliver
(prepare · automated · manual · closing, data model §5), derived from its files. Before the release exists, the
precondition of deliver reads origin/develop; once it exists, a repo whose develop moved since its recorded commit
is warned about (no other sprint is merged into develop while a release is tested, R80).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from map import collect  # noqa: E402
from matrix import compute, delivery_problems, summary  # noqa: E402
from qlib import (FEATURE_STATES, branch_plans, closing_check, closing_evidence, collect_findings,  # noqa: E402
                  deferred_findings, fetch, find_quality, git, integration_ref, live_entries, load_yaml, open_decisions,
                  plans_at_commit, plans_folder, propose_branch, read_plans, ref_exists, remote_branches,
                  reviewed_findings, state_ref)

SMOKE_LIMIT = 20   # Manual High checks per platform before status warns (product.yaml → smoke_limit, R85)

MOMENTS = ("prepare", "automated", "manual", "closing")


class ProposeState:
    """The derived state of a propose: feature × repo from the plans, and the findings of every repo."""

    def __init__(self, q, ref: str, do_fetch: bool = True):
        self.q, self.ref = q, ref
        self.features = q.features(ref)
        self.sprints = [s.get("id") for s in q.sprints(ref)]
        self.repos = list(dict.fromkeys(r for f in self.features for r in f.get("repos") or []))
        self.plans: dict = {}      # repo → {feature id → Plan}, on the ref the state is read from
        self.develop: dict = {}    # repo → {feature id → Plan} on origin/develop: the precondition of deliver
        self.branches: dict = {}   # repo → {feature id → [(branch, Plan)]}: plans on working branches
        self.read_from: dict = {}  # repo → the ref read, or why not
        self.findings: list = []
        for repo in self.repos:
            path = q.sibling(repo)
            if not (path / ".git").exists():
                self.read_from[repo] = "not cloned"
                continue
            if do_fetch:
                fetch(path)
            config = q.repo(repo)
            gitref, base = state_ref(path, ref, config), integration_ref(path, config)
            self.read_from[repo] = gitref or "no commits"
            self.plans[repo] = read_plans(path, ref, gitref)
            self.develop[repo] = self.plans[repo] if gitref == base else read_plans(path, ref, base)
            self.branches[repo] = branch_plans(path, ref, gitref)
            self.findings += collect_findings(path, repo, ref)
        reviewed = reviewed_findings(q, ref)
        self.unreviewed = [f for f in self.findings if f.key not in reviewed]

    def state(self, fid: str, repo: str) -> str:
        """Implemented only from the propose's branch (or origin/develop); otherwise the furthest of that and the
        working branches (R70, R80)."""
        plan = self.plans.get(repo, {}).get(fid)
        if plan and plan.state == "Implemented":
            return "Implemented"
        states = [plan.state] if plan else []
        states += [min(p.state, "Planned", key=FEATURE_STATES.index) for _, p in self.branches.get(repo, {}).get(fid, [])]
        return max(states, key=FEATURE_STATES.index) if states else "Pending"

    def on_develop(self, fid: str, repo: str) -> bool:
        """Implemented on origin/develop: what the precondition of deliver reads (R80)."""
        plan = self.develop.get(repo, {}).get(fid)
        return bool(plan and plan.state == "Implemented")

    def blocking(self, fid: str | None = None) -> list:
        """Blocking findings not reviewed, of every repo; of one feature when given (its ID starts the finding's)."""
        return [f for f in self.unreviewed if f.blocks and (fid is None or f.id.startswith(f"{fid}-"))]

    def taken(self, fid: str, repo: str) -> list:
        """The working branches with a plan of this feature: whoever has them has the feature."""
        return self.branches.get(repo, {}).get(fid, [])

    def duplicates(self) -> list[str]:
        return [f"{self.ref}/{fid} has plans on {len(b)} branches in {repo}: {', '.join(x for x, _ in b)}"
                for repo, by in self.branches.items() for fid, b in by.items() if len(b) > 1]

    def touches(self, f: dict, repo: str) -> bool:
        return repo in (f.get("repos") or [])

    def overall(self, f: dict) -> str:
        """A feature is as far as its slowest repo."""
        states = [self.state(f["id"], r) for r in f.get("repos") or []]
        return min(states, key=FEATURE_STATES.index) if states else "Pending"

    def sprint_line(self, sid: str) -> str:
        parts = []
        for repo in self.repos:
            feats = [f for f in self.features if f.get("sprint") == sid and self.touches(f, repo)]
            if not feats:
                continue
            done = sum(1 for f in feats if self.state(f["id"], repo) == "Implemented")
            parts.append(f"{repo} ✓" if done == len(feats) else f"{repo} {done}/{len(feats)}")
        return " · ".join(parts) or "no repo"

    def open_sprint(self, repo: str) -> str | None:
        """The first sprint with a feature of this repo not Implemented there; later sprints wait for it (R70)."""
        for sid in self.sprints:
            if any(f.get("sprint") == sid and self.touches(f, repo) and self.state(f["id"], repo) != "Implemented"
                   for f in self.features):
                return sid
        return None

    def next_feature(self, repo: str) -> tuple[dict | None, str]:
        """The rules of data model §5: in progress → dependencies implemented here → open sprint → unblocks most → order."""
        mine = [f for f in self.features if self.touches(f, repo) and self.state(f["id"], repo) != "Implemented"]
        if not mine:
            return None, f"every feature of {self.ref} is Implemented in {repo}"
        going = [f for f in mine if self.state(f["id"], repo) in ("Planning", "Planned") and not self.taken(f["id"], repo)]
        if going:
            f = going[0]
            return f, f"in progress ({self.state(f['id'], repo)}): finish it before planning another"
        by_id = {f["id"]: f for f in self.features}

        def ready(f):
            return all(self.state(d, repo) == "Implemented" for d in f.get("depends_on") or []
                       if d in by_id and self.touches(by_id[d], repo))
        sprint = self.open_sprint(repo)
        cands = [f for f in mine if ready(f) and f.get("sprint") == sprint and not self.taken(f["id"], repo)]
        if not cands:
            if any(self.taken(f["id"], repo) for f in mine if f.get("sprint") == sprint):
                return None, f"every feature ready in {sprint} for {repo} is already taken on a working branch"
            return None, f"nothing ready in {sprint} for {repo}: its features wait for dependencies in progress"
        unblocks = {f["id"]: sum(1 for g in self.features if f["id"] in (g.get("depends_on") or [])) for f in cands}
        order = {f["id"]: i for i, f in enumerate(self.features)}
        f = sorted(cands, key=lambda f: (-unblocks[f["id"]], order[f["id"]]))[0]
        return f, f"{sprint}, dependencies implemented here, unblocks {unblocks[f['id']]} feature(s)"


def taken_note(st: ProposeState, fid: str, repo: str) -> str:
    return " · ".join(f"on {branch}, {plan.author}, {plan.date}" for branch, plan in st.taken(fid, repo))


def feature_cell(st: ProposeState, f: dict, repo: str) -> str:
    if not st.touches(f, repo):
        return ""
    plan = st.plans.get(repo, {}).get(f["id"])
    state = st.state(f["id"], repo)
    if state != "Implemented" and st.taken(f["id"], repo):
        return f"{repo} {state} ({taken_note(st, f['id'], repo)})"
    if not plan:
        return f"{repo} Pending"
    when = f" ({plan.implemented_on or plan.date}, {plan.author})" if plan.author else ""
    return f"{repo} {plan.state}{when}"


def propose_status(q, ref: str, do_fetch: bool = True) -> list[str]:
    folder = q.propose_dir(ref)
    fy = q.propose(ref)
    if not fy:
        return [f"propose/{ref}: not found"]
    out = [f"Propose {ref} · {fy.get('title', '')}", f"  Status: {fy.get('status')}"]
    delta = q.delta(ref)
    specs = q.specs()
    new = mod = rem = 0
    for prefix, m in delta.modules.items():
        cat = specs.get(prefix)
        for c in delta.propose_cases():
            if c.prefix != prefix:
                continue
            if cat and cat.case(c.id):
                mod += 1
            else:
                new += 1
        rem += len(m.removed_cases)
    out.append(f"  Spec deltas: {new} new · {mod} modified · {rem} removed case(s) in {', '.join(delta.modules) or '—'}")
    pending = len(open_decisions(folder / "decisions.md"))
    out.append(f"  Open decisions: {pending}")
    sent = fy.get("proposals_sent") or []
    out.append(f"  Proposals sent: {len(sent)}" + (f" (last {sent[-1].get('date')})" if sent else ""))
    rel = next((rid for rid in q.release_ids() if ref in (q.release(rid).get("proposes") or [])), None)
    out.append(f"  Release: {rel or '—'}")
    status = fy.get("status")
    st = ProposeState(q, ref, do_fetch and status == "closed")
    if status == "closed":
        for repo, src in st.read_from.items():
            if src in ("not cloned", "no commits"):
                out.append(f"  {repo}: {src}; its features count as Pending")
        for sid in st.sprints:
            name = next((s.get("name", "") for s in q.sprints(ref) if s.get("id") == sid), "")
            out.append(f"  {sid} · {name}: {st.sprint_line(sid)}")
            for f in st.features:
                if f.get("sprint") != sid:
                    continue
                cells = " · ".join(c for c in (feature_cell(st, f, r) for r in st.repos) if c)
                deps = f" (needs {', '.join(f['depends_on'])})" if f.get("depends_on") else ""
                out.append(f"    {f['id']} {f.get('name', '')}{deps}: {cells}")
        out += [f"  Warning: {w}" for w in st.duplicates()]
        if st.unreviewed:
            blocking = [f.key for f in st.unreviewed if f.blocks]
            out.append(f"  Findings not reviewed: {len(st.unreviewed)}"
                       + (f" · blocking: {', '.join(blocking)}" if blocking else ""))
    if status == "draft":
        nxt = (f"close the {pending} open decision(s), one question at a time (propose)" if pending
               else "split into features and sprints, run the closing checklist and close with the team (propose)")
    elif status == "closed":
        blocking = [f.key for f in st.blocking()]
        left = [f["id"] for f in st.features if st.overall(f) != "Implemented"]
        unmerged = list(dict.fromkeys(r for f in st.features for r in f.get("repos") or [] if not st.on_develop(f["id"], r)))
        if blocking:
            nxt = f"a propose-review with the team: {len(blocking)} blocking finding(s)"
        elif left:
            picks = []
            for repo in st.repos:
                f, _ = st.next_feature(repo)
                if f:
                    picks.append(f"{repo} {f['id']}")
            nxt = "plan and implement one feature per repo (plan): " + (", ".join(picks) or "waiting for dependencies")
        elif unmerged:
            nxt = (f"every feature Implemented on {propose_branch(ref)}: merge it into develop (--no-ff) in "
                   f"{', '.join(unmerged)} before delivering")
        elif st.unreviewed:
            nxt = f"every feature Implemented; {len(st.unreviewed)} finding(s) to review (propose-review) before delivering"
        elif not rel:
            nxt = "every feature Implemented: plan the release and test it (deliver)"
        else:
            nxt = f"test and deliver release {rel} (deliver)"
    elif status == "delivered":
        nxt = "done"
    else:
        nxt = "—"
    out.append(f"  Next: {nxt}")
    return out


def next_status(q, repo: str, ref: str | None, do_fetch: bool = True) -> list[str]:
    refs = [ref] if ref else [r for r in q.propose_refs() if q.propose(r).get("status") == "closed"
                               and any(repo in (f.get("repos") or []) for f in q.features(r))]
    if not refs:
        return [f"No closed propose with features in {repo}."]
    out = []
    for r in refs:
        st = ProposeState(q, r, do_fetch)
        f, why = st.next_feature(repo)
        if f:
            out.append(f"Next in {repo} · {r}/{f['id']} {f.get('name', '')}: {why}")
            out.append(f"  Plan: {plans_folder(r)}/{f['id']}-{f.get('name', '')}.md on {propose_branch(r)} · "
                       f"{f.get('description', '')}")
            for fd in st.blocking(f["id"]):
                out.append(f"  Blocking finding not reviewed: {fd.key} · {fd.type} · {fd.text} "
                           "(stop: a propose-review first)")
        else:
            out.append(f"Nothing to plan in {repo} · {r}: {why}")
        for fid in st.branches.get(repo, {}):
            if st.state(fid, repo) != "Implemented":
                out.append(f"  Taken on a working branch: {r}/{fid} {st.state(fid, repo)} · {taken_note(st, fid, repo)} "
                           "(if it is yours, go on with it)")
        out += [f"  Warning: {w}" for w in st.duplicates()]
    return out


class CommitPlans:
    """The plans of each propose at the commits release.yaml records, read once per repo and propose (R77)."""

    def __init__(self, q, rel: dict):
        self.q, self.repos = q, rel.get("repos") or {}
        self.cache: dict = {}

    def state(self, ref: str, fid: str, repo: str) -> tuple[str | None, str]:
        """(state at the recorded commit, or None with why it cannot be read)."""
        commit = str((self.repos.get(repo) or {}).get("commit") or "")
        if not commit:
            return None, f"{repo} has no recorded commit in release.yaml"
        path = self.q.sibling(repo)
        if not (path / ".git").exists():
            return None, f"{repo} is not cloned"
        key = (repo, ref)
        if key not in self.cache:
            self.cache[key] = plans_at_commit(path, ref, commit)
        plans = self.cache[key]
        if plans is None:
            return None, f"{repo} has no commit {commit[:8]} (fetch it, or fix release.yaml)"
        plan = plans.get(fid)
        return (plan.state if plan else "Pending"), ""


def delivery_blockers(q, rel: dict, do_fetch: bool = True) -> tuple[list, list]:
    """P1: every feature of the release's proposes Implemented at the commit release.yaml records for each repo it
    touches (R77), and no blocking finding not reviewed. Every other problem the closing refuses on (closing_check:
    findings not reviewed, Evidence missing or above three lines) is a warning, so status and merge never disagree."""
    closing = closing_check(q, rel, do_fetch)
    blockers = []
    at = CommitPlans(q, rel)
    for ref in rel.get("proposes") or []:
        for f in q.features(ref):
            late, unread = [], []
            for r in f.get("repos") or []:
                state, why = at.state(ref, f["id"], r)
                if state is None:
                    unread.append(why)
                elif state != "Implemented":
                    late.append(r)
            if late:
                blockers.append(f"{ref}/{f['id']} not Implemented at the recorded commit in {', '.join(late)}")
            blockers += [f"{ref}/{f['id']}: {w}" for w in unread]
    blockers += [f"{p} · blocking" for p in closing.blocking]
    warnings = [f"the closing will refuse: {p}" for p in closing.problems if p not in closing.blocking]
    return blockers, warnings


def removed_warnings(q, rel: dict) -> list[str]:
    """A propose taken out of the release whose feature is Implemented at a recorded commit: its code ships without
    being tested as new, and the owner decides (R79)."""
    at, out = CommitPlans(q, rel), []
    for entry in rel.get("removed") or []:
        ref = entry.get("propose") if isinstance(entry, dict) else entry
        for f in q.features(ref):
            inside = [r for r in f.get("repos") or [] if r in at.repos and at.state(ref, f["id"], r)[0] == "Implemented"]
            if inside:
                out.append(f"removed propose {ref}: {ref}/{f['id']} is Implemented at the recorded commit of "
                           f"{', '.join(inside)}; its code ships without being tested as new (the owner decides)")
    return out


def moved_warnings(q, rel: dict) -> list[str]:
    """A repo whose delivered branch moved since its recorded commit: a fix (record the new commit and repeat its
    suite) or a sprint merged while testing, which must not happen (R80)."""
    out = []
    for name, r in (rel.get("repos") or {}).items():
        branch, commit = str(r.get("branch") or "develop"), str(r.get("commit") or "")
        path = q.sibling(name)
        if not commit or not (path / ".git").exists():
            continue
        head_ref = f"origin/{branch}" if remote_branches(path) else branch
        if not ref_exists(path, head_ref):
            continue
        head = git(path, "rev-parse", head_ref, check=False)
        if head and not head.startswith(commit) and not commit.startswith(head):
            out.append(f"{name}: {branch} moved since its recorded commit {commit[:8]} (now {head[:8]}): if it is a fix, "
                       "record the new commit and run its suite again; no other sprint is merged into it while testing")
    return out


def moment(q, rid: str, data: dict) -> str:
    """The moment of deliver the release is in (data model §5): prepare · automated · manual · closing. Automated and
    manual may go in any order: while both are pending it is `automated · manual`, and the person picks."""
    if not (q.release_dir(rid) / "results.yaml").exists():
        return "prepare"
    counted = {r.repo for r in data["runs"] if r.counts}
    suites = [name for name in (q.release(rid).get("repos") or {})
              if any(c.expected == "Automated" and c.platform in set(q.repo(name).get("platforms") or [])
                     for c in data["checks"])]
    if q.product.get("e2e"):  # the e2e is one more suite: e2e/ of the quality repo, or its own e2e_repo
        suites.append(q.product.get("e2e_repo") or q.root.name)
    pending = []
    if any(name not in counted for name in suites):
        pending.append("automated")
    if any(c.expected == "Manual" and c.status == "Not run" for c in data["checks"]):
        pending.append("manual")
    return " · ".join(pending) or "closing"


def release_status(q, rid: str, do_fetch: bool = True) -> list[str]:
    rel = q.release(rid)
    if not rel:
        return [f"release/{rid}: not found"]
    out = [f"Release {rid} · {rel.get('status')}", f"  Proposes: {', '.join(rel.get('proposes') or []) or '—'}"]
    for name, r in (rel.get("repos") or {}).items():
        out.append(f"  {name}: {r.get('version', '')} · branch {r.get('branch', '?')} @ {str(r.get('commit', '?'))[:8]}")
    if rel.get("status") == "delivered":
        out.append(f"  Delivered on {rel.get('delivered_on')}")
        return out
    blockers, warnings = delivery_blockers(q, rel, do_fetch)
    warnings += removed_warnings(q, rel) + moved_warnings(q, rel)
    for b in blockers:
        out.append(f"  Blocks the delivery: {b}")
    for w in warnings:
        out.append(f"  Warning: {w}")
    data = compute(q, rid)
    s = summary(data["checks"])
    for scope, label in (("propose", "New work"), ("regression", "Regression")):
        x = s[scope]
        out.append(f"  {label}: {x['OK']}/{x['total']} OK · KO {x['KO']} · Blocked {x['Blocked']} · Not run {x['Not run']}"
                   + (f" · Skipped (owner) {x['Skipped (owner)']}" if x["Skipped (owner)"] else ""))
    stale = [r for r in data["runs"] if not r.counts]
    for r in stale:
        out.append(f"  Run {r.repo}/{r.name} does not count: {r.why_not}")
    problems = delivery_problems(data["checks"], rel)
    manual_pending = sum(1 for c in data["checks"] if c.expected == "Manual" and c.status == "Not run")
    auto_missing = sum(1 for c in data["checks"] if c.expected == "Automated" and not c.tests)
    now = moment(q, rid, data)
    if blockers:
        nxt = f"{len(blockers)} item(s) block the delivery: implement the features (plan) or review the findings (propose-review)"
    elif now == "prepare":
        nxt = "prepare the matrix and the manual script: coverage.py --prepare (deliver)"
    elif "automated" in now:
        nxt = "run the suites on the recorded commits (deliver)" + (
            f"; {manual_pending} manual check(s) too, in any order" if "manual" in now else "")
    elif "manual" in now:
        nxt = f"{manual_pending} manual check(s) still to do (manual-script.md)"
    elif auto_missing:
        nxt = (f"{auto_missing} Automated check(s) had no test with its ID in the runs: write the test and run the "
               "suite again, or the mode changes through propose-review")
    elif problems:
        nxt = f"{len(problems)} check(s) stop the delivery: fix them or the owner decides (deliver)"
    else:
        nxt = "merge and generate the final report (deliver)"
    last = now.split(" · ")[-1]
    after = MOMENTS[MOMENTS.index(last) + 1] if last != MOMENTS[-1] else "delivered"
    any_order = " (any order: the person picks)" if " · " in now else ""
    out.append(f"  Moment: {now}{any_order} · then {after} (each moment of deliver in its own session)")
    out.append(f"  Next: {nxt}")
    return out


def deferred_status(q) -> list[str]:
    """Findings deferred by delivered proposes, until a later propose-review takes them (R78)."""
    rows = deferred_findings(q)
    if not rows:
        return []
    out = [f"Deferred findings: {len(rows)} (a propose-review takes them: findings.py --record <key> --from <ref>)"]
    out += [f"  {r['propose']} · {r['key']} · {r['type']} · {r['decision'][len('Deferred:'):].strip()}" for r in rows]
    return out


def specs_status(q) -> list[str]:
    """Inventory state of the modules and drift of the specs (map.py --check, quietly)."""
    data = load_yaml(q.map_path)
    if not data:
        if any(q.spec_path(p).exists() for p in q.prefixes):
            return ["Specs: no product map yet: the specs skill builds it (inventory, or map only after a new product's first delivery)"]
        return ["Specs: none yet: the specs skill for a product with code, or the first propose for a new product"]
    states = [m.get("state", "pending") for m in data.get("modules") or []]
    counts = ", ".join(f"{states.count(x)} {x}" for x in ("closed", "grilling", "draft", "pending") if states.count(x))
    out = [f"Specs: {len(states)} module(s): {counts or '—'}"]
    rep, notes = collect(q, q.map_path, {})
    # an entry without a module is an error of map.py --check, listed once, as work pending (pending_status)
    errors = len(rep.errors) - len([e for e in live_entries(data) if not e.get("module")])
    if errors:
        out.append(f"  {errors} error(s) in the map or the Evidence: run map.py --check")
    stale = [w for w in rep.warnings if "may be stale" in w]
    if stale:
        out.append(f"  Drift: {len(stale)} requirement(s) whose code is gone; re-run the specs skill in sync mode")
    if notes:
        out.append(f"  {len(notes)} Evidence file(s) changed since their baseline (map.py --check for the list)")
    return out


def pending_status(q) -> list[str]:
    """Work pending that validate no longer reports (R87): links not approved, Evidence missing while a release is
    tested, questions and parameters for the client, map entries without a module; and the smoke budget (R85)."""
    out = []
    tests = load_yaml(q.root / "specs" / "_tests.yaml", {}) or {}
    links = [r for r in tests.get("tests") or [] if r.get("action") == "link" and not r.get("approved")]
    if links:
        out.append(f"  {len(links)} link(s) of specs/_tests.yaml not approved: those tests do not count yet")
    for rid in q.release_ids():
        rel = q.release(rid)
        if rel.get("status") == "delivered":
            continue
        for ref in rel.get("proposes") or []:   # the Evidence rule of the closing (findings: status --release)
            problems, _, _ = closing_evidence(q, ref, rel.get("repos") or {})
            out += [f"  release {rid}, the closing will refuse: {x}" for x in problems]
    specs = q.specs()
    asks = sum(1 for s in specs.values() for x in s.questions if x.ask == "client")
    asks += sum(1 for s in specs.values() for p in s.parameters() if p.asks_client)
    if asks:
        out.append(f"  {asks} question(s) for the client open (specs/_client-questions.md)")
    without = [e for e in live_entries(load_yaml(q.map_path, {}) or {}) if not e.get("module")]
    if without:
        arrived = sorted({e["arrived"] for e in without if e.get("arrived")})
        out.append(f"  {len(without)} map entr{'y' if len(without) == 1 else 'ies'} without a module"
                   + (f" (arrived in {', '.join(arrived)})" if arrived else "") + ": the specs skill gives them one")
    limit = q.product.get("smoke_limit") or SMOKE_LIMIT
    smoke: dict = {}
    for s in specs.values():
        for c in s.all_cases():
            if c.priority == "High":
                for plat, mode in c.verification.items():
                    if mode == "Manual":
                        smoke[plat] = smoke.get(plat, 0) + 1
    if smoke:
        over = [p for p, n in smoke.items() if n > limit]
        out.append("  Smoke budget (Manual High per platform): " + " · ".join(f"{p} {n}" for p, n in sorted(smoke.items()))
                   + (f" — above {limit} on {', '.join(over)}: review the High cases" if over else f" (limit {limit})"))
    return (["Pending:"] + out) if out else []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", nargs="?")
    ap.add_argument("propose", nargs="?")
    ap.add_argument("--release")
    ap.add_argument("--next", metavar="REPO", help="the next feature to plan in this code repo")
    ap.add_argument("--no-fetch", action="store_true", help="read the plans without fetching first")
    args = ap.parse_args()
    q = find_quality(args.quality)
    do_fetch = not args.no_fetch and q.product.get("profile") != "internal"
    if args.release:
        print("\n".join(release_status(q, args.release, do_fetch)))
    elif args.next:
        print("\n".join(next_status(q, args.next, args.propose, do_fetch)))
    elif args.propose:
        print("\n".join(propose_status(q, args.propose, do_fetch)))
    else:
        open_refs = q.open_refs()
        planned = [r for r in q.release_ids() if q.release(r).get("status") != "delivered"]
        print("\n".join(specs_status(q)), end="\n\n")
        pending = pending_status(q)
        if pending:
            print("\n".join(pending), end="\n\n")
        deferred = deferred_status(q)
        if deferred:
            print("\n".join(deferred), end="\n\n")
        if not open_refs and not planned:
            print("No open propose and no planned release.")
        for ref in open_refs:
            print("\n".join(propose_status(q, ref, do_fetch)), end="\n\n")
        for rid in planned:
            print("\n".join(release_status(q, rid, do_fetch)), end="\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
