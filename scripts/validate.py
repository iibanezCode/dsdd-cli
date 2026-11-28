# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Check the quality repo against the data model.

    uv run validate.py <quality repo> [--code-repo <path> ...]

Checks product.yaml, the spec catalog (format 2, data model §4.2), every propose (propose.yaml with its
features and sprints, spec-deltas/, decisions.md, proposals sent, and the freeze of a closed propose) and
every release (release.yaml, results.yaml, runs, Automated checks without tests). With --code-repo it also
checks that repo's contracts copy against contracts.lock. Exit code 1 if there is any error.

Only that the files are well formed and coherent (R87): work that is simply pending (links not approved,
Evidence missing while testing, questions for the client, map entries without a module) is listed by
`status.py`. A rule warned more than twice prints once with its count; --verbose prints every one.
--module <PREFIX> checks the spec of one module only (the migration commits one module at a time).
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from matrix import compute  # noqa: E402
from qlib import (CASE_FIELDS, CASE_ID_RX, CASE_TYPES, DECISION_FIELDS, DEFECT_FIELDS, EVIDENCE_RX,  # noqa: E402
                  FEATURE_ID_RX, GWT_LABELS, KEBAB_RX, MODES, PARAM_FIELDS, PARAM_ID_RX, PLATFORMS, PRIORITIES,
                  PROPOSE_REF_RX, PROPOSE_STATUSES, RELEASE_ID_RX, REQ_FIELDS, REQ_ID_RX, RESULTS, SPEC_FORMAT,
                  SPEC_SECTIONS, SPRINT_ID_RX, Report, catalog_item, contract_paths, extract_tree, find_quality,
                  git, git_run, git_show, load_yaml, open_decisions, parse_evidence, plan_evidence, ref_exists,
                  reserved_ids, section_no, tree_diff)

MODULE_MAX_REQS, MODULE_MAX_CASES = 15, 60   # the size guide of a module (modules.md, R82)
STATEMENT_MAX = 300                           # a one-sentence statement (§4.18)


def check_product(q, rep: Report) -> None:
    p = q.product
    where = "product.yaml"
    profile = p.get("profile", "external")
    if profile not in ("external", "internal"):
        rep.error(where, "profile must be external or internal")
    stakeholder = "owner" if profile == "internal" else "client"
    for key in ("schema", "product", stakeholder, "language", "repos", "modules"):
        if key not in p:
            rep.error(where, f"missing `{key}`")
    if profile == "internal" and not str(p.get("owner") or "").strip():
        rep.error(where, "internal products require a non-empty owner")
    if p.get("language") not in GWT_LABELS:
        rep.warn(where, f"language `{p.get('language')}` has no Given/When/Then labels (es, en)")
    if "plan_language" in p:
        rep.error(where, "`plan_language` is now `team_language` (R86): rename the key")
    if "team_language" not in p:
        rep.warn(where, "missing `team_language` (es | en): plan stops until setup writes it (data model §4.1)")
    elif p.get("team_language") not in ("es", "en"):
        rep.error(where, f"team_language `{p.get('team_language')}` must be es or en")
    if p.get("spec_format") is not None and str(p.get("spec_format")) != str(SPEC_FORMAT):
        rep.error(where, f"spec_format `{p.get('spec_format')}`: this plugin reads format {SPEC_FORMAT} (migrate_specs.py)")
    if p.get("spec_migration") not in (None, "", "in_progress"):
        rep.error(where, f"spec_migration `{p.get('spec_migration')}` must be in_progress or absent")
    smoke = p.get("smoke_limit")
    if smoke is not None and (not isinstance(smoke, int) or isinstance(smoke, bool) or smoke < 1):
        rep.error(where, f"smoke_limit `{smoke}` must be a positive integer")
    prefixes = [m.get("prefix") for m in p.get("modules", [])]
    for pr in prefixes:
        if not pr or not re.fullmatch(r"[A-Z][A-Z0-9]*", pr):
            rep.error(where, f"module prefix `{pr}` must match [A-Z][A-Z0-9]*")
    if len(prefixes) != len(set(prefixes)):
        rep.error(where, "duplicated module prefixes")
    seen_names = set()
    seen_paths = set()
    for r in p.get("repos", []):
        name = r.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", name):
            rep.error(where, f"invalid repository name {name!r}")
            continue
        if name in seen_names:
            rep.error(where, f"duplicate repository name {name}")
        seen_names.add(name)
        if "path" in r:
            path = r["path"]
            if not isinstance(path, str) or not path or Path(path).is_absolute():
                rep.error(where, f"{name}: path must be relative to product.yaml")
            else:
                resolved = q.sibling(name)
                if resolved in seen_paths:
                    rep.error(where, f"{name}: duplicate checkout path {resolved}")
                seen_paths.add(resolved)
                if git(resolved, "rev-parse", "--show-toplevel", check=False) != str(resolved):
                    rep.error(where, f"{name}: expected a Git root at {resolved}")
        for plat in r.get("platforms", []):
            if plat not in PLATFORMS:
                rep.error(where, f"repo {r.get('name')}: unknown platform `{plat}`")


def code_repos(q) -> dict:
    """Name → folder of every code repo of product.yaml (cloned or not)."""
    return {r.get("name"): q.sibling(r.get("name")) for r in q.product.get("repos", []) if r.get("name")}


def check_case(case, where, rep: Report, language: str, in_catalog: bool, contracts: Path | None = None,
               code_repos: dict | None = None, patch: bool = False) -> None:
    """A case of the catalog, or of a delta (a patch carries only the fields that change, §4.4)."""
    f = case.fields
    if f.get("Type") and f["Type"] not in CASE_TYPES:
        rep.error(where, f"{case.id}: Type `{f['Type']}` not in {CASE_TYPES}"
                         + (": a known defect is a `###` item of section 8 (§4.18)" if f["Type"] == "Known defect" else ""))
    if f.get("Priority") and f["Priority"] not in PRIORITIES:
        rep.error(where, f"{case.id}: Priority `{f['Priority']}` not in {PRIORITIES}")
    if in_catalog and f.get("Priority") == "Normal":
        rep.error(where, f"{case.id}: `Priority: Normal` is the default and is not written (§4.18)")
    labels = GWT_LABELS.get(language, GWT_LABELS["en"])
    removed_only = "Reason" in f and not case.gwt
    if not removed_only and not patch:
        for label in labels:
            if label not in case.gwt:
                rep.error(where, f"{case.id}: missing `{label}` line")
        for key in CASE_FIELDS:
            if key not in f:
                rep.error(where, f"{case.id}: missing `{key}`")
    for plat, mode in case.verification.items():
        if plat not in PLATFORMS:
            rep.error(where, f"{case.id}: unknown platform `{plat}` in Verification")
        if mode and mode not in MODES:
            rep.error(where, f"{case.id}: unknown mode `{mode}` in Verification")
    manual = [plat for plat, mode in case.verification.items() if mode == "Manual"]
    if manual and not patch and (case.priority == "High" or len(manual) > 1):
        with_points = {pt.split(":", 1)[0].strip() for pt in case.points}
        missing = [plat for plat in manual if plat not in with_points]
        if missing:
            rep.error(where, f"{case.id}: Manual {'High' if case.priority == 'High' else 'on several platforms'} without Verification points for {', '.join(missing)}")
    if case.evidence:
        rep.error(where, f"{case.id}: a case carries no Evidence: its requirement does (move it there, one to three, or drop it); a known defect is a `###` item of section 8")
    if contracts is not None:
        for path in contract_paths(case):
            repo, sep, rest = path.partition(":")
            if sep and repo in (code_repos or {}):
                # a REST contract kept in a code repo, e.g. Spring Cloud Contract (data model §4.11)
                if not code_repos[repo].is_dir():
                    rep.warn(where, f"{case.id}: Contract `{path}` not checked: {repo} is not cloned")
                elif not (code_repos[repo] / rest).is_file():
                    rep.error(where, f"{case.id}: Contract `{path}` is not in {repo}")
            elif not (contracts / path).is_file():
                rep.error(where, f"{case.id}: Contract `{path}` is not in the quality repo's contracts/")
    text = " ".join(case.gwt.values())
    if "to be defined" in text.lower() or "por definir" in text.lower():
        rep.error(where, f"{case.id}: a case never says 'to be defined'; it is an open question")


FORMAT1_DURING_MIGRATION = ("Detail", "written section 7", "case outside a requirement")


def check_specs(q, rep: Report, only: str | None = None) -> dict:
    """The catalog in format 2 (data model §4.2, §4.18); with `only`, one module (the other IDs still count)."""
    ids: dict = {}
    specs = q.specs()
    all_ids = {i.id for s in specs.values() for i in (*s.requirements, *s.all_cases(), *s.decisions, *s.params, *s.defects)}
    repos = set(q.repo_names()) | ({q.product.get("e2e_repo")} if q.product.get("e2e_repo") else set())
    for prefix, spec in specs.items():
        where = f"specs/{prefix}.md"
        for i in (*spec.requirements, *spec.all_cases(), *spec.decisions, *spec.params, *spec.defects, *spec.questions):
            ids.setdefault(i.id, []).append(where)
        if only and prefix != only:
            continue
        if prefix not in q.prefixes:
            rep.error(where, f"module {prefix} is not in product.yaml")
        for p in spec.problems:
            rep.warn("specs", p)
        for left in spec.leftovers:
            accepted = q.migrating and any(k in left for k in FORMAT1_DURING_MIGRATION)
            if not accepted:
                rep.error("specs", f"{left}: not in format 2 (data model §4.2)")
        for heading, _ in spec.sections:
            n = section_no(heading)
            if not (1 <= n <= len(SPEC_SECTIONS)) or heading != f"{n}. {SPEC_SECTIONS[n - 1]}":
                rep.error(where, f"section `## {heading}`: sections are `## <n>. <name>` with the names and numbers of §4.2")
        cases = spec.all_cases()
        if not spec.platforms:
            rep.error(where, "missing the `> **Platforms:** …` header (mandatory, §4.2)")
        else:
            used = {p for c in cases for p in c.verification}
            for p in spec.platforms:
                if p not in PLATFORMS:
                    rep.error(where, f"Platforms: unknown platform `{p}`")
            if cases and used != set(spec.platforms):
                rep.warn(where, f"the Platforms header ({' · '.join(spec.platforms)}) is not the platforms of its cases "
                                f"({' · '.join(sorted(used))})")
        if len(spec.requirements) > MODULE_MAX_REQS or len(cases) > MODULE_MAX_CASES:
            rep.warn(where, f"{len(spec.requirements)} requirements and {len(cases)} cases: above the guide of a module "
                            f"({MODULE_MAX_REQS} and {MODULE_MAX_CASES}); a new product splits it by subprocess (modules.md)")
        for r in spec.requirements:
            if not REQ_ID_RX.match(r.id) or not r.id.startswith(prefix + "-"):
                rep.error(where, f"requirement ID {r.id} does not belong to {prefix}")
            if section_no(r.section) not in (4, 5):
                rep.error(where, f"{r.id}: requirements go in section 4 or 5")
            for key in REQ_FIELDS:
                if key not in r.fields:
                    rep.error(where, f"{r.id}: missing {key}")
            check_evidence(r, where, rep, repos, required=True)
        for d in spec.decisions:
            if not d.id.startswith(prefix + "-"):
                rep.error(where, f"design decision ID {d.id} does not belong to {prefix}")
            if section_no(d.section) != 6:
                rep.error(where, f"{d.id}: design decisions go in section 6")
            for key in DECISION_FIELDS:
                if key not in d.fields:
                    rep.error(where, f"{d.id}: missing {key}")
        for qn in spec.questions:
            if not qn.id.startswith(prefix + "-"):
                rep.error(where, f"open question {qn.id} does not belong to {prefix}")
        for c in cases:
            if not CASE_ID_RX.match(c.id) or not c.id.startswith(prefix + "-"):
                rep.error(where, f"case ID {c.id} does not belong to {prefix}")
            check_case(c, where, rep, q.language, in_catalog=True, contracts=q.root / "contracts",
                       code_repos=code_repos(q))
        for k in spec.defects:
            check_defect(k, prefix, where, rep, repos, all_ids, q.migrating)
        for p in spec.params:
            check_parameter(p, prefix, where, rep, all_ids)
    for item, places in ids.items():
        if len(places) > 1:
            rep.error(places[0], f"{item} appears {len(places)} times")
    return ids


def check_defect(k, prefix: str, where: str, rep: Report, repos: set, all_ids: set, migrating: bool) -> None:
    """A known defect of section 8: Today, Expected, Evidence and its requirement in Affects (§4.18)."""
    if not CASE_ID_RX.match(k.id) or not k.id.startswith(prefix + "-"):
        rep.error(where, f"known defect ID {k.id} does not belong to {prefix}")
    if section_no(k.section) != 8:
        rep.error(where, f"{k.id}: a `###` item with a case ID is a known defect and goes in section 8")
    for key in DEFECT_FIELDS:
        if not k.fields.get(key):
            rep.error(where, f"{k.id}: a known defect needs `{key}`")
    for key in ("Type", "Priority", "Verification"):
        if key in k.fields:
            rep.error(where, f"{k.id}: a known defect has no `{key}` (§4.18)")
    if not k.affects:
        (rep.warn if migrating else rep.error)(where, f"{k.id}: a known defect needs its requirement in `Affects`"
                                                      + (" (the owner gives it before --finish)" if migrating else ""))
    for a in k.affects:
        if a not in all_ids:
            rep.error(where, f"{k.id}: Affects {a}, which does not exist")
    check_evidence(k, where, rep, repos, required=True)


def check_parameter(p, prefix: str, where: str, rep: Report, all_ids: set) -> None:
    """A parameter of section 3: Where, Default, Production and Affects, its IDs existing in any module (§4.2)."""
    if not PARAM_ID_RX.match(p.id) or not p.id.startswith(prefix + "-"):
        rep.error(where, f"parameter ID {p.id} does not belong to {prefix}")
    if section_no(p.section) != 3:
        rep.error(where, f"{p.id}: parameters go in section 3, under `### Parameters`")
    for key in PARAM_FIELDS:
        if not p.fields.get(key):
            rep.error(where, f"{p.id}: missing `{key}`")
    for a in p.affects:
        if a not in all_ids:
            rep.error(where, f"{p.id}: Affects {a}, which does not exist")


def check_evidence(item, where, rep: Report, repos: set, required: bool, delta: bool = False) -> None:
    """One to three Evidence lines, `<repo>@<sha7> <path>:<line> · <symbol>`; no sha in a delta (§4.18)."""
    if not item.evidence:
        if required:
            rep.error(where, f"{item.id}: needs Evidence (one to three locations where the code decides it)")
        return
    if len(item.evidence) > 3:
        rep.error(where, f"{item.id}: {len(item.evidence)} Evidence lines; one to three, where the behaviour is decided")
    for raw in item.evidence:
        ev = parse_evidence(raw)
        if ev is None:
            rep.error(where, f"{item.id}: Evidence `{raw[:60]}` is not `<repo>@<sha7> <path>:<line> · <symbol>`")
        elif ev.repo not in repos:
            rep.error(where, f"{item.id}: Evidence repo {ev.repo} is not in product.yaml")
        elif not ev.sha and not delta:
            rep.error(where, f"{item.id}: Evidence `{raw[:60]}` has no commit: `<repo>@<sha7> …` (§4.18)")


def check_features(q, ref: str, fy: dict, delta, where: str, rep: Report) -> None:
    """Sprints and features of propose.yaml, and the feature of every case of the deltas (data model §4.3, §4.4)."""
    status = fy.get("status")
    sprints = [s.get("id") for s in fy.get("sprints") or [] if isinstance(s, dict)]
    for sid in sprints:
        if not SPRINT_ID_RX.match(str(sid)):
            rep.error(where, f"sprint `{sid}` must be S<n>")
    if len(sprints) != len(set(sprints)):
        rep.error(where, "duplicated sprint IDs")
    feats = [f for f in fy.get("features") or [] if isinstance(f, dict)]
    ids = [f.get("id") for f in feats]
    if len(ids) != len(set(ids)):
        rep.error(where, "duplicated feature IDs")
    by_id = {f.get("id"): f for f in feats}
    for f in feats:
        fid = f.get("id")
        if not FEATURE_ID_RX.match(str(fid)):
            rep.error(where, f"feature `{fid}` must be T<NN>")
        if not KEBAB_RX.match(str(f.get("name") or "")):
            rep.error(where, f"{fid}: `name` must be kebab-case (it names the plans)")
        if not f.get("description"):
            rep.error(where, f"{fid}: missing `description`")
        if f.get("sprint") not in sprints:
            rep.error(where, f"{fid}: sprint `{f.get('sprint')}` is not in `sprints`")
        repos = f.get("repos") or []
        if not repos:
            rep.error(where, f"{fid}: lists no repo")
        for r in repos:
            if r not in q.repo_names():
                rep.error(where, f"{fid}: repo {r} is not in product.yaml")
        for dep in f.get("depends_on") or []:
            if dep not in by_id:
                rep.error(where, f"{fid} depends on {dep}, which is not a feature of this propose")
            elif f.get("sprint") in sprints and by_id[dep].get("sprint") in sprints and \
                    sprints.index(by_id[dep]["sprint"]) > sprints.index(f["sprint"]):
                rep.error(where, f"{fid} ({f['sprint']}) depends on {dep} of a later sprint ({by_id[dep]['sprint']})")
    for fid in ids:  # cycles
        seen, stack = set(), list((by_id.get(fid) or {}).get("depends_on") or [])
        while stack:
            dep = stack.pop()
            if dep == fid:
                rep.error(where, f"{fid}: depends_on has a cycle")
                break
            if dep in seen or dep not in by_id:
                continue
            seen.add(dep)
            stack += by_id[dep].get("depends_on") or []
    used = set()
    # a draft gets its features when it is cut (propose §5): until then a missing Feature is only a warning
    flag = rep.warn if status == "draft" else rep.error
    for item in delta.assigned_items():
        fid = (item.fields.get("Feature") or "").strip()
        if not fid:
            flag(where, f"{item.id}: every new, modified or removed case (and removed requirement) needs `Feature:`")
        elif fid not in by_id:
            flag(where, f"{item.id}: Feature {fid} is not in propose.yaml")
        used.add(fid)
    if status in ("closed", "delivered"):
        if not sprints or not feats:
            rep.error(where, "a closed propose needs at least one sprint and one feature")
        for fid in ids:
            if fid not in used:
                rep.warn(where, f"{fid} has no case in the deltas: only a skeleton feature has none")
        for c in delta.propose_cases():
            unset = [plat for plat, mode in c.verification.items() if not mode]
            if unset:
                rep.error(where, f"{c.id}: a closed propose sets the mode of every platform ({', '.join(unset)})")


def _frozen_line(line: str) -> bool:
    """A delta line a closed propose may still change: the Evidence written when implementing (R72)."""
    body = line[1:].strip()
    if not body:
        return True
    if body.startswith("- **Evidence**"):
        return True
    return body.startswith("- ") and bool(EVIDENCE_RX.match(body[2:].strip().strip("`")))


def check_freeze(q, ref: str, fy: dict, where: str, rep: Report) -> None:
    """A closed propose changes only through propose-review: since the last of closed.commit and reviews[].commit,
    only Evidence lines of spec-deltas/ may change, and features and sprints may not (data model §4.3, R72)."""
    commits = [(fy.get("closed") or {}).get("commit")] + [(r or {}).get("commit") for r in fy.get("reviews") or []]
    commits = [str(c) for c in commits if c]
    if not commits:
        rep.error(where, "a closed propose needs closed.commit: commit the closed content first, then write that "
                         "commit's SHA here in a second commit (data model §4.3)")
        return
    base = commits[-1]
    if not ref_exists(q.root, base):
        rep.error(where, f"{base[:12]} (closed.commit or the last review) is not a commit of the quality repo")
        return
    folder = f"propose/{ref}"
    _, diff = git_run(q.root, "diff", "-U0", base, "--", f"{folder}/spec-deltas")
    changed, current = set(), None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else current
        elif line.startswith("--- "):
            current = line[6:] if line.startswith("--- a/") else current
        elif line[:1] in "+-" and not _frozen_line(line):
            changed.add(Path(current or folder).name)
    untracked = git(q.root, "ls-files", "--others", "--exclude-standard", "--", f"{folder}/spec-deltas",
                    check=False).split()
    changed |= {Path(u).name for u in untracked}
    for name in sorted(changed):
        rep.error(where, f"spec-deltas/{name} changed after closing (only Evidence may): only propose-review changes "
                         "a closed propose")
    old = yaml_at(q, base, f"{folder}/propose.yaml")
    for key in ("features", "sprints"):
        if (old or {}).get(key) != fy.get(key):
            rep.error(where, f"`{key}` changed after closing: only propose-review changes a closed propose")


def yaml_at(q, commit: str, path: str):
    import yaml
    text = git_show(q.root, commit, path)
    try:
        return yaml.safe_load(text) if text else None
    except yaml.YAMLError:
        return None


def check_proposes(q, rep: Report, catalog_ids: dict) -> None:
    reserved: dict = {}
    for ref in q.propose_refs():
        where = f"propose/{ref}"
        folder = q.propose_dir(ref)
        if not PROPOSE_REF_RX.match(ref):
            rep.error(where, "folder name must be <yyyymmdd>-<kebab-name>")
        fy = load_yaml(folder / "propose.yaml")
        if fy is None:
            rep.error(where, "missing propose.yaml")
            continue
        status = fy.get("status")
        if status not in PROPOSE_STATUSES:
            rep.error(where, f"status `{status}` not in {PROPOSE_STATUSES}")
        if fy.get("reference") not in (None, ref):
            rep.error(where, f"reference `{fy.get('reference')}` does not match the folder")
        if status in ("closed", "delivered"):
            closed = fy.get("closed") or {}
            if not closed.get("date") or not closed.get("by"):
                rep.error(where, "a closed propose needs closed.date and closed.by")
            if status == "closed":
                check_freeze(q, ref, fy, where, rep)
            if any(str(v) == "tbd" for v in (fy.get("planned_versions") or {}).values()):
                rep.error(where, "a closed propose cannot have `tbd` planned versions")
            for repo, v in (fy.get("planned_versions") or {}).items():
                if v in (None, "") and q.repo(repo).get("stack", "none") != "none":
                    rep.error(where, f"planned version of {repo} is empty; only repos with stack: none may leave it empty")
            pending = open_decisions(folder / "decisions.md")
            if pending:
                rep.error(where, f"closed with open decisions: {', '.join(pending)}")
        for sent in fy.get("proposals_sent") or []:
            if not (folder / str(sent.get("file", ""))).exists():
                rep.error(where, f"proposals_sent lists {sent.get('file')}, which does not exist")
        delta = q.delta(ref)
        specs = q.specs()
        repos = set(q.repo_names())
        # propose writes the contracts when the cases are closed (data model §4.11)
        closed_contracts = q.root / "contracts" if status in ("closed", "delivered") else None
        for p in delta.problems:
            rep.warn(where, p)
        check_features(q, ref, fy, delta, where, rep)
        # Against the catalog only before delivery: once delivered, the merge put the delta's items in it.
        open_delta = status in ("draft", "closed")
        for prefix, m in delta.modules.items():
            if prefix not in q.prefixes:
                rep.error(where, f"spec-deltas/delta_{prefix}.md: module {prefix} is not in product.yaml")
            for r in m.new_reqs + m.mod_reqs:
                if len(r.fields.get("Statement", "")) > STATEMENT_MAX:
                    rep.warn(where, f"{r.id}: a Statement of {len(r.fields['Statement'])} characters: one sentence, "
                                    f"exact texts and times go to cases or parameters (§4.18)")
            for r in m.new_reqs:
                if open_delta and r.id in catalog_ids:
                    rep.error(where, f"{r.id} is new but already exists in specs/")
                for key in REQ_FIELDS:
                    if key not in r.fields:
                        rep.error(where, f"{r.id}: a new requirement is written whole: missing {key}")
                for c in r.cases:
                    check_case(c, where, rep, q.language, in_catalog=False, contracts=closed_contracts,
                               code_repos=code_repos(q))
            for r in m.new_reqs + m.mod_reqs:
                check_evidence(r, where, rep, repos, required=False, delta=True)
            for c in m.new_cases + m.mod_cases:
                old = catalog_item(specs, c.id) if c in m.mod_cases else None
                fixes_defect = old is not None and not hasattr(old, "gwt")   # a known defect becomes a case: written whole
                check_case(c, where, rep, q.language, in_catalog=False, contracts=closed_contracts,
                           code_repos=code_repos(q), patch=c in m.mod_cases and not fixes_defect)
                if not c.requirement:
                    rep.error(where, f"{c.id}: a new or modified case outside a new requirement needs `Requirement:`")
            for k in m.new_defects:
                for key in (*DEFECT_FIELDS, "Affects"):
                    if not k.fields.get(key):
                        rep.error(where, f"{k.id}: a new known defect needs `{key}`")
                check_evidence(k, where, rep, repos, required=True, delta=True)
            for x in m.new_params:
                for key in PARAM_FIELDS:
                    if not x.fields.get(key):
                        rep.error(where, f"{x.id}: a new parameter needs `{key}`")
            for coll in (m.mod_reqs, m.removed_reqs, m.mod_cases, m.removed_cases, m.mod_decisions, m.removed_decisions,
                         m.mod_defects, m.removed_defects, m.mod_params, m.removed_params):
                for it in coll:
                    if open_delta and it.id not in catalog_ids:
                        rep.error(where, f"{it.id} is modified or removed but is not in specs/")
            for coll in (m.new_cases, m.new_decisions, m.new_defects, m.new_params):
                for it in coll:
                    if open_delta and it.id in catalog_ids:
                        rep.error(where, f"{it.id} is new but already exists in specs/")
        if status in ("draft", "closed"):
            for item in delta.new_case_ids() | {r.id for m in delta.modules.values() for r in m.new_reqs}:
                if item in reserved:
                    rep.error(where, f"{item} is also new in propose/{reserved[item]}: reserve another ID")
                reserved[item] = ref


def check_owner_decisions(q, rel: dict, where: str, rep: Report) -> None:
    """release.yaml → regression_skip, removed and forced (data model §4.8, R78, R79): the owner's decisions, each
    with who decided it and why."""
    skip = rel.get("regression_skip")
    if skip is not None and not isinstance(skip, list):
        rep.error(where, "regression_skip must be a list of {module, reason, decided_by}")
    seen = set()
    for n, e in enumerate(skip or [], start=1):
        if not isinstance(e, dict):
            rep.error(where, f"regression_skip #{n}: must be {{module, reason, decided_by}}")
            continue
        if e.get("module") not in q.prefixes:
            rep.error(where, f"regression_skip #{n}: module `{e.get('module')}` is not in product.yaml")
        if e.get("module") in seen:
            rep.error(where, f"regression_skip #{n}: module {e.get('module')} is listed twice")
        seen.add(e.get("module"))
        for key in ("reason", "decided_by"):
            if not str(e.get(key) or "").strip():
                rep.error(where, f"regression_skip #{n} ({e.get('module')}): `{key}` is required: it is the owner's decision")
    removed = rel.get("removed")
    if removed is not None and not isinstance(removed, list):
        rep.error(where, "removed must be a list of {propose, reason, decided_by, date}")
    for n, e in enumerate(removed or [], start=1):
        if not isinstance(e, dict):
            rep.error(where, f"removed #{n}: must be {{propose, reason, decided_by, date}}")
            continue
        ref = e.get("propose")
        if not q.propose(str(ref or "")):
            rep.error(where, f"removed #{n}: propose `{ref}` does not exist")
        if ref in (rel.get("proposes") or []):
            rep.error(where, f"removed #{n}: {ref} is still in proposes")
        for key in ("reason", "decided_by", "date"):
            if not str(e.get(key) or "").strip():
                rep.error(where, f"removed #{n} ({ref}): `{key}` is required")
    forced = rel.get("forced")
    if forced is not None:
        if not isinstance(forced, dict):
            rep.error(where, "forced must be {decided_by, reason, date, checks} (written by merge.py --force)")
        else:
            for key in ("decided_by", "reason", "date"):
                if not str(forced.get(key) or "").strip():
                    rep.error(where, f"forced: `{key}` is required (merge.py --force writes it)")
            if not isinstance(forced.get("checks"), list) or not forced.get("checks"):
                rep.error(where, "forced: `checks` must list the checks the owner closed without")
            if rel.get("status") != "delivered":
                rep.error(where, "forced is written by merge.py --force when the release is delivered, never before")


def check_releases(q, rep: Report) -> None:
    for rid in q.release_ids():
        where = f"release/{rid}"
        if not RELEASE_ID_RX.match(rid):
            rep.error(where, "folder name must be <yyyymmdd>")
        rel = q.release(rid)
        if not rel:
            rep.error(where, "missing release.yaml")
            continue
        for ref in rel.get("proposes") or []:
            fy = q.propose(ref)
            if not fy:
                rep.error(where, f"propose {ref} does not exist")
            elif fy.get("status") not in ("closed", "delivered"):
                rep.error(where, f"propose {ref} is not closed")
        for name, r in (rel.get("repos") or {}).items():
            if name not in q.repo_names():
                rep.error(where, f"repo {name} is not in product.yaml")
            if not (r or {}).get("branch") or not (r or {}).get("commit"):
                rep.error(where, f"repo {name}: branch and commit are required (asked, never taken from a tag)")
        check_owner_decisions(q, rel, where, rep)
        results = load_yaml(q.release_dir(rid) / "results.yaml", {}) or {}
        for n, line in enumerate(results.get("executions") or [], start=1):
            res = (line.get("result") or "").strip()
            if line.get("platform") not in PLATFORMS:
                rep.error(f"{where}/results.yaml", f"line {n}: unknown platform `{line.get('platform')}`")
            if res and res not in RESULTS:
                rep.error(f"{where}/results.yaml", f"line {n}: result `{res}` not in {RESULTS}")
            if res == "KO" and not line.get("issue"):
                rep.error(f"{where}/results.yaml", f"line {n}: a KO needs an issue")
            if res == "Blocked" and not line.get("note"):
                rep.warn(f"{where}/results.yaml", f"line {n}: a Blocked result should say why in `note`")
        if rel.get("status") == "delivered":
            continue
        for ref in rel.get("proposes") or []:
            from_plans, problems, _ = plan_evidence(q, ref, rel.get("repos") or {})
            for x in problems:
                rep.error(where, f"{ref}: a plan's ### Evidence block, {x}")
            for m in q.delta(ref).modules.values():
                for r in m.new_reqs + m.mod_reqs:   # a missing Evidence is work pending: status.py lists it (R87)
                    if not r.evidence and len(from_plans.get(r.id) or []) > 3:
                        rep.warn(where, f"{r.id} ({ref}) gets {len(from_plans[r.id])} Evidence lines from the plans: "
                                        "the owner picks at most three at the closing")
        data = compute(q, rid)
        counted = {r.repo for r in data["runs"] if r.counts}
        for run in data["runs"]:
            if run.counts:
                continue
            if run.repo in counted:  # an older run, superseded once the suite ran again on the recorded commit
                rep.warn(where, f"run {run.repo}/{run.name} does not count ({run.why_not}): another run of "
                                f"{run.repo} does; `git rm -r` its folder or leave it")
            else:
                rep.error(where, f"run {run.repo}/{run.name} does not count: {run.why_not} (repeat it on the recorded commit)")
        for c in data["checks"]:
            if c.expected == "Automated" and not c.tests:
                rep.warn(where, f"{c.case} on {c.platform} is Automated but no test with its ID ran: write the test or make it Manual")
            if c.expected == "Unset":
                rep.warn(where, f"{c.case} on {c.platform}: no mode in its Verification (the propose closes it)")


TEST_CLASSES = {"one-case", "several-cases", "no-case", "technical", "obsolete", "journey"}
TEST_ACTIONS = {"rename", "link", "split", "create-case", "keep", "remove"}


def check_test_links(q, rep: Report) -> None:
    """specs/_tests.yaml: the classification of existing tests, and the links that make them count (data model §4.17)."""
    path = q.root / "specs" / "_tests.yaml"
    data = load_yaml(path, {}) or {}
    where = "specs/_tests.yaml"
    specs = q.specs()
    delta_cases = {c.id for ref in q.propose_refs() if q.propose(ref).get("status") in ("draft", "closed")
                   for c in q.delta(ref).propose_cases()}
    repos = {r.get("name"): r for r in q.product.get("repos", [])}
    for n, row in enumerate(data.get("tests") or [], start=1):
        test = f"line {n} ({row.get('repo')} {row.get('classname') or row.get('file') or ''} · {row.get('name')})"
        if row.get("class") not in TEST_CLASSES:
            rep.error(where, f"{test}: class `{row.get('class')}` not in {sorted(TEST_CLASSES)}")
        if row.get("action") not in TEST_ACTIONS:
            rep.error(where, f"{test}: action `{row.get('action')}` not in {sorted(TEST_ACTIONS)}")
        if row.get("action") != "link":
            continue
        if row.get("repo") not in repos:
            rep.error(where, f"{test}: repo {row.get('repo')} is not in product.yaml")
            continue
        if not row.get("classname") or not row.get("name"):
            rep.error(where, f"{test}: a link needs `classname` and `name` exactly as the JUnit XML gives them")
        if not row.get("cases"):
            rep.error(where, f"{test}: a link needs the cases it covers")
        plats = repos[row["repo"]].get("platforms", [])
        for cid in row.get("cases") or []:
            prefix = cid.rsplit("-", 1)[0]
            case = specs[prefix].case(cid) if prefix in specs else None
            if case is None and prefix in specs and any(k.id == cid for k in specs[prefix].known_defects()):
                rep.error(where, f"{test}: {cid} is a known defect: it is never a check, so no test counts for it (§4.18)")
                continue
            if case is None:
                if cid not in delta_cases:
                    rep.error(where, f"{test}: case {cid} is neither in specs/ nor in an open propose")
                continue
            manual = [p for p in plats if case.verification.get(p) and case.verification.get(p) != "Automated"]
            if manual:
                rep.warn(where, f"{test}: {cid} is linked to this test but is not Automated on {', '.join(manual)}")


def check_cited_ids(q, rep: Report, only: str | None = None) -> None:
    """An ID of the product cited in a spec's text that exists nowhere: not reserved (qlib.reserved_ids: an item,
    question or obsolete line of any spec, a History row, an item of any propose's delta or a 0.5.x feature), i.e. a
    renumbered or answered item left behind."""
    prefixes = "|".join(re.escape(p) for p in q.prefixes)
    if not prefixes:
        return
    rx = re.compile(rf"(?<![A-Za-z0-9-])(?:{prefixes})-(?:[RDPQ]\d{{2}}|\d{{3}})(?![0-9])")
    known = reserved_ids(q)
    for path in sorted((q.root / "specs").glob("*.md")):
        if path.name.startswith("_") or (only and path.stem != only):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.startswith("|"):
                continue
            for iid in dict.fromkeys(rx.findall(line)):
                if iid not in known:
                    rep.warn(f"specs/{path.name}:{n}", f"cites {iid}, which exists in no spec, propose or History: "
                                                       f"renumbered or answered? write the ID it became")


def check_contract_names(q, rep: Report) -> None:
    """Two contract files that look like the same system or payload: one third party in two folders (`newrelic`,
    `new-relic`; `firebase`, `firebase-cloud-messaging`) or one file with two extensions (data model §4.11)."""
    root = q.root / "contracts"
    if not root.is_dir():
        return
    third = sorted(d.name for d in (root / "thirdparty").iterdir() if d.is_dir()) if (root / "thirdparty").is_dir() else []
    flat = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    for i, a in enumerate(third):
        for b in third[i + 1:]:
            if flat(a) == flat(b) or b.startswith(a + "-") or a.startswith(b + "-"):
                rep.warn("contracts/thirdparty", f"`{a}` and `{b}` look like the same system: one folder per system, "
                                                 f"the other modules' calls go in its README")
    stems = {}
    for f in root.rglob("*"):
        if f.is_file() and f.suffix:
            stems.setdefault(f.with_suffix("").relative_to(root).as_posix(), []).append(f.name)
    for stem, names in sorted(stems.items()):
        if len(names) > 1:
            rep.warn("contracts", f"{', '.join(sorted(names))} in `{stem.rsplit('/', 1)[0] if '/' in stem else '.'}`: "
                                  f"one payload, one file")


def check_contracts(q, code_repo: Path, rep: Report) -> None:
    where = f"{code_repo.name}/contracts"
    lock = load_yaml(code_repo / "contracts.lock")
    if not (q.root / "contracts").is_dir():
        return
    if not lock:
        rep.error(where, "missing contracts.lock: run sync_contracts.py")
        return
    commit = str(lock.get("commit") or "")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            locked = extract_tree(q.root, commit, "contracts", Path(tmp))
        except ValueError as e:
            rep.error(where, f"cannot read contracts at {commit}: {e}")
            return
        diffs = tree_diff(locked, code_repo / "contracts")
        if diffs:
            rep.error(where, f"the copy differs from contracts.lock ({commit[:8]}): {', '.join(diffs[:5])}. Never edit it by hand; re-run sync_contracts.py")
    head = git(q.root, "log", "-1", "--format=%H", "--", "contracts", check=False)
    if head and not head.startswith(commit) and not commit.startswith(head):
        rep.warn(where, f"contracts changed in the quality repo after {commit[:8]}: sync when your plan needs them")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", nargs="?")
    ap.add_argument("--code-repo", action="append", default=[], help="code repo whose contracts copy to check")
    ap.add_argument("--module", metavar="PREFIX", help="check only the spec of this module")
    ap.add_argument("--verbose", action="store_true", help="every warning, not one per rule")
    args = ap.parse_args()
    q = find_quality(args.quality)
    rep = Report()
    problem = q.format_problem()
    if problem:
        rep.error("specs", problem)
        return rep.print()
    check_product(q, rep)
    ids = check_specs(q, rep, only=args.module)
    check_cited_ids(q, rep, only=args.module)
    if not args.module:
        check_contract_names(q, rep)
    if args.module:
        return rep.print(verbose=args.verbose)
    check_proposes(q, rep, ids)
    check_releases(q, rep)
    check_test_links(q, rep)
    for cr in args.code_repo:
        check_contracts(q, Path(cr).resolve(), rep)
    return rep.print(verbose=args.verbose)


if __name__ == "__main__":
    sys.exit(main())
