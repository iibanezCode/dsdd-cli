# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Cross specs, release.yaml, results.yaml and test results into coverage.yaml.

    uv run coverage.py <quality repo> <release-id> [--prepare]

--prepare also adds to results.yaml an empty line for every Manual check that has none,
and writes manual-script.md (the Manual checks still to do, in the client's language). When the manual
regression goes over 30 checks it prints the count per module: the owner may leave modules out with a reason
(release.yaml → regression_skip, R79), and their manual regression checks become `Skipped (owner)`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from matrix import MANUAL_REGRESSION_LIMIT, SKIPPED, compute, manual_regression_by_module, summary  # noqa: E402

SMOKE_LIMIT = 20   # product.yaml → smoke_limit (R85)
from qlib import GWT_LABELS, dump_yaml, find_quality, load_yaml  # noqa: E402

PLATFORM_LABEL = {
    "es": {"Backend": "Servidor", "Web": "Web", "iOS": "iOS", "Android": "Android", "Infra": "Infraestructura"},
    "en": {"Backend": "Server", "Web": "Web", "iOS": "iOS", "Android": "Android", "Infra": "Infrastructure"},
}
SCRIPT_TEXT = {
    "es": {"title": "Guion de pruebas manuales", "intro": "Cada bloque es un comportamiento en una plataforma, con lo "
           "que hay que comprobar. Dile el resultado a Claude (skill `deliver`: «INC-011 web OK», «LOGIN-001 web KO, no "
           "entra, JIRA-12»): `OK`, `KO` con su incidencia o `Blocked` con el motivo. Este guion solo lista lo pendiente; "
           "se regenera a medida que se registran resultados.",
           "check": "Comprobar", "new": "Nuevo", "mod": "Modificado", "reg": "Lo que ya funcionaba",
           "none": "No queda ninguna comprobación manual pendiente."},
    "en": {"title": "Manual test script", "intro": "Each block is one behaviour on one platform, with what to check. "
           "Tell Claude the result (`deliver` skill: \"INC-011 web OK\", \"LOGIN-001 web KO, cannot log in, JIRA-12\"): "
           "`OK`, `KO` with its issue or `Blocked` with the reason. This script only lists what is pending; it is "
           "generated again as results are recorded.",
           "check": "Check", "new": "New", "mod": "Modified", "reg": "Regression", "none": "No manual check is pending."},
}


def write_coverage(q, rid: str, data: dict) -> Path:
    checks = data["checks"]
    out = {
        "schema": 1,
        "release": rid,
        "generated_on": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "summary": summary(checks),
        **({"untraced": data["untraced"]} if data.get("untraced") else {}),
        "runs": [{"repo": r.repo, "run": r.name, "counts": r.counts, **({"why_not": r.why_not} if not r.counts else {})}
                 for r in data["runs"]],
        "checks": [],
    }
    for c in sorted(checks, key=lambda c: (c.scope != "propose", c.propose or "", c.case, c.platform)):
        item = {"case": c.case, "platform": c.platform, "scope": c.scope}
        if c.propose:
            item["propose"] = c.propose
        if c.reason:
            item["reason"] = c.reason
        item.update({"module": c.module, "priority": c.priority, "expected": c.expected, "status": c.status,
                     "source": c.source})
        for key in ("date", "note", "issue"):
            if getattr(c, key):
                item[key] = getattr(c, key)
        if c.delivered_with_issue:
            item["delivered_with_issue"] = c.delivered_with_issue
        out["checks"].append(item)
    path = q.release_dir(rid) / "coverage.yaml"
    dump_yaml(path, out)
    return path


def prepare(q, rid: str, data: dict) -> tuple[int, Path]:
    path = q.release_dir(rid) / "results.yaml"
    results = load_yaml(path, {}) or {}
    results.setdefault("schema", 1)
    results.setdefault("release", rid)
    lines = results.setdefault("executions", []) or []
    results["executions"] = lines
    have = {(l.get("id"), l.get("platform")) for l in lines}
    added = 0
    for c in data["checks"]:
        if c.expected != "Manual" or c.status == SKIPPED or (c.case, c.platform) in have:
            continue
        lines.append({"id": c.case, "platform": c.platform, "result": "", "date": "", "by": "", "note": "",
                      "issue": ""})
        added += 1
    dump_yaml(path, results)
    return added, write_script(q, rid, data)


def _case_text(q, data, cid):
    if cid in data["propose_cases"]:
        return data["propose_cases"][cid][1]
    spec = data["specs"].get(cid.split("-")[0])
    return spec.case(cid) if spec else None


def write_script(q, rid: str, data: dict) -> Path:
    lang = q.language if q.language in SCRIPT_TEXT else "en"
    t, plat_label = SCRIPT_TEXT[lang], PLATFORM_LABEL.get(lang, PLATFORM_LABEL["en"])
    gwt = GWT_LABELS.get(lang, GWT_LABELS["en"])
    team = str(q.product.get("team_language") or lang)
    check_label = SCRIPT_TEXT.get(team, t)["check"]   # verification points are in the team's language (R86)
    pending = [c for c in data["checks"] if c.expected == "Manual" and c.status == "Not run"]
    out = [f"# {t['title']} · {rid}", "", t["intro"], ""]
    if not pending:
        out.append(t["none"])
    by_plat: dict = {}
    for c in pending:
        by_plat.setdefault(c.platform, {}).setdefault(c.module, []).append(c)
    for plat in sorted(by_plat):
        n = sum(len(v) for v in by_plat[plat].values())
        out += ["---", "", f"# {plat_label.get(plat, plat)} ({n})", ""]
        for module in sorted(by_plat[plat]):
            out += [f"## {module} — {q.module_name(module)}", ""]
            for c in sorted(by_plat[plat][module], key=lambda c: c.case):
                case = _case_text(q, data, c.case)
                title = case.title if case else ""
                kind = t["reg"] if c.scope == "regression" else (t["mod"] if c.case in _modified(data) else t["new"])
                out += [f"### {c.case} · {title}", f"*{kind} · {c.priority}*", ""]
                if case:
                    for label in gwt:
                        if label in case.gwt:
                            out.append(f"- **{label}** {case.gwt[label]}")
                    points = [p.split(":", 1)[1].strip() for p in case.points
                              if p.split(":", 1)[0].strip() == c.platform]
                    for p in points:
                        out.append(f"- **{check_label}:** {p}")
                out.append("")
    path = q.release_dir(rid) / "manual-script.md"
    path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    return path


def _modified(data) -> set:
    out = set()
    for cid, (_, case) in data["propose_cases"].items():
        spec = data["specs"].get(case.prefix)
        if spec and spec.case(cid):
            out.add(cid)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", help="path of the quality repo")
    ap.add_argument("release", help="release id (yyyymmdd)")
    ap.add_argument("--prepare", action="store_true", help="add empty manual lines and write manual-script.md")
    args = ap.parse_args()
    q = find_quality(args.quality)
    if not q.release_dir(args.release).is_dir():
        print(f"ERROR    release/{args.release} does not exist")
        return 2
    data = compute(q, args.release)
    path = write_coverage(q, args.release, data)
    s = summary(data["checks"])
    for scope, label in (("propose", "Proposes"), ("regression", "Regression")):
        x = s[scope]
        print(f"{label}: {x['total']} checks · OK {x['OK']} · KO {x['KO']} · Blocked {x['Blocked']} · Not run {x['Not run']}"
              + (f" · {SKIPPED} {x[SKIPPED]}" if x[SKIPPED] else ""))
    for w in data["warnings"]:
        print(f"WARNING  {w}")
    print(f"Written {path.relative_to(q.root)}")
    if args.prepare:
        added, script = prepare(q, args.release, data)
        print(f"Added {added} empty line(s) to results.yaml; written {script.relative_to(q.root)}")
        by_mod = manual_regression_by_module(data["checks"])
        if sum(by_mod.values()) > MANUAL_REGRESSION_LIMIT:
            counts = " · ".join(f"{m} {n}" for m, n in sorted(by_mod.items(), key=lambda x: -x[1]))
            print(f"Manual regression: {sum(by_mod.values())} checks (over {MANUAL_REGRESSION_LIMIT}): {counts}. "
                  "The owner may leave modules out with a reason (release.yaml → regression_skip).")
        reasons = {}
        for c in data["checks"]:
            if c.scope == "regression" and c.expected == "Manual":
                reasons[c.reason] = reasons.get(c.reason, 0) + 1
        if reasons:
            print("Manual regression by reason: " + " · ".join(f"{k} {n}" for k, n in sorted(reasons.items())))
        if data.get("untraced"):
            print("Changed files no Evidence or map entry cites (no regression unless a plan lists it): "
                  + " · ".join(f"{k} {n}" for k, n in sorted(data["untraced"].items())))
        limit = q.product.get("smoke_limit") or SMOKE_LIMIT
        smoke: dict = {}
        for spec in data["specs"].values():
            for case in spec.all_cases():
                if case.priority == "High":
                    for plat, mode in case.verification.items():
                        if mode == "Manual":
                            smoke[plat] = smoke.get(plat, 0) + 1
        over = {p: n for p, n in smoke.items() if n > limit}
        if over:
            print(f"WARNING  smoke budget: Manual High above {limit} on " + ", ".join(f"{p} ({n})" for p, n in sorted(over.items()))
                  + ": review which cases are really High (R85)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
