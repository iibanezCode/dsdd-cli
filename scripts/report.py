# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Generate the client's quality report of a release from coverage.yaml.

    uv run report.py <quality repo> <release-id> [--output <file>]

It regenerates coverage first, so the report always reads the current results.
The report is written in the client's language (product.yaml → language).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from coverage import write_coverage  # noqa: E402
from matrix import SKIPPED, compute, delivery_problems, regression_skip, summary  # noqa: E402
from qlib import (GWT_LABELS, case_change_html, esc, find_quality, git, git_show, gwt_html, html_page,  # noqa: E402
                  human_date, md_inline, parse_spec, platform_name, today)

T = {
    "es": {
        "lang": "es", "title": "Informe de calidad", "tools": ("Desplegar todo", "Plegar todo",
        "Solo pendientes e incidencias", "Imprimir / PDF"), "index": "Índice",
        "s": ["Resumen", "Cómo leer este informe", "Qué incluye esta entrega", "Incidencias conocidas",
              "Pendiente de comprobar", "Lo que ya funcionaba", "Comportamientos conocidos pendientes de corregir",
              "Dónde y cómo se ha probado"],
        "cover_kicker": "Informe de calidad de la entrega", "cover_sub": "Qué hemos comprobado antes de entregar y con qué resultado.",
        "partial": "Informe parcial: recoge el estado a día de hoy; la entrega todavía no cumple las condiciones para entregarse.",
        "client": "Cliente", "versions": "Versiones", "env": "Entorno de pruebas", "date": "Fecha del informe",
        "checked": "Comprobaciones realizadas",
        "status": {"OK": "Correcto", "KO": "Con incidencia", "Blocked": "Bloqueado", "Not run": "No ejecutado",
                   "Skipped (owner)": "No ejecutado por decisión del responsable"},
        "how": {"Automated": "Automático", "Manual": "Manual", "Unset": "Sin definir"},
        "new": "Nuevo", "mod": "Modificado", "platform": "Plataforma", "result": "Resultado", "method": "Cómo",
        "when": "Fecha", "before": "Antes de esta entrega", "after": "Desde esta entrega",
        "verdict_ok": "Entrega comprobada: todo lo nuevo es correcto en todas sus plataformas.",
        "verdict_issues": "Entrega con {n} incidencia(s) conocida(s), decidida(s) por el responsable (sección 4).",
        "kpi_feat": "funcionalidades nuevas o modificadas", "kpi_new": "comprobaciones correctas en lo nuevo",
        "kpi_reg": "comprobaciones correctas en lo que ya funcionaba", "kpi_iss": "incidencias conocidas",
        "read": ("Cada funcionalidad se describe con los comportamientos acordados en la propuesta. Para cada uno "
                 "indicamos en qué plataformas se ha comprobado, cómo y con qué resultado. <strong>Este informe solo "
                 "recoge lo que se ha comprobado realmente</strong>: lo que no se ha podido comprobar aparece como tal."),
        "legend": {"OK": "Se comprobó y funciona como se acordó.", "KO": "No funciona como se acordó.",
                   "Blocked": "No se pudo comprobar por una causa ajena al comportamiento.",
                   "Not run": "Todavía no se ha comprobado.", "Automated": "Lo comprueba una prueba automática.",
                   "Manual": "Lo ha comprobado una persona del equipo."},
        "issues_intro": "Por norma no entregamos con incidencias. Aquí se recogen las que el responsable ha decidido entregar, con su motivo y la corrección prevista.",
        "behaviour": "Comportamiento", "decided": "Decidido por", "reason": "Motivo", "fix": "Corrección prevista en",
        "pending_intro": "Comprobaciones de lo que ya funcionaba que siguen pendientes. No se dan por correctas.",
        "nothing_pending": "No queda nada pendiente de comprobar.",
        "reg_intro": "Antes de cada entrega repetimos las comprobaciones de lo que ya existía para asegurar que los cambios no lo han afectado. Se resumen por área.",
        "reg_why": "Por qué entra cada comprobación: {parts}.",
        "reg_reasons": {"always": "{n} siempre (las automáticas y las manuales de prioridad alta)",
                        "diff": "{n} porque cambió el código del que dependen", "plan": "{n} porque lo pidió la planificación",
                        "module": "{n} por área tocada"},
        "untraced": "Ficheros cambiados que ninguna comprobación cita: {parts}. Un cambio ahí no repite comprobaciones manuales de lo que ya funcionaba salvo que la planificación lo pida.",
        "area": "Área", "planned": "Previstas", "ok": "Correctas", "ko": "Con incidencia", "nr": "No ejecutadas o bloqueadas",
        "total": "Total", "auto_n": "{a} automáticas · {m} manuales", "where_env": "Entorno",
        "runs": "Pruebas automáticas", "run_line": "{repo}: {result} ({date})",
        "footer": "Batura Mobile · Informe de calidad generado el {date} a partir de los resultados registrados.",
        "note_only": "Este informe recoge únicamente las comprobaciones realizadas. Un comportamiento que no aparece como Correcto no se da por comprobado.",
        "features_intro": "Pulse cada funcionalidad para ver sus comportamientos y, dentro de cada uno, el detalle por plataforma.",
        "count": "{n} {s}",
        "kd_intro": "Comportamientos que hoy no funcionan como deberían, ya conocidos antes de esta entrega. No forman parte de lo comprobado y se corregirán en una entrega posterior.",
        "kd_today": "Hoy", "kd_expected": "Debería",
        "verdict_forced": "Entrega con {n} comprobación(es) de lo nuevo sin completar, por decisión del responsable (sección 4).",
        "forced_h": "Comprobaciones sin completar, decisión del responsable", "forced_date": "Fecha",
        "skip_h": "No ejecutado por decisión del responsable",
        "skip_intro": "Comprobaciones manuales de lo que ya funcionaba que el responsable ha decidido no repetir en esta entrega, con su motivo. No se dan por correctas.",
        "checks": "Comprobaciones",
    },
    "en": {
        "lang": "en", "title": "Quality report", "tools": ("Expand all", "Collapse all", "Only pending and issues",
        "Print / PDF"), "index": "Contents",
        "s": ["Summary", "How to read this report", "What this delivery includes", "Known issues", "Pending checks",
              "What already worked", "Known behaviours pending a fix", "Where and how it was tested"],
        "cover_kicker": "Quality report of the delivery", "cover_sub": "What we checked before delivering, and the result.",
        "partial": "Partial report: it shows the state as of today; the delivery does not meet the conditions to be delivered yet.",
        "client": "Client", "versions": "Versions", "env": "Test environment", "date": "Report date",
        "checked": "Checks performed",
        "status": {"OK": "Passed", "KO": "With issue", "Blocked": "Blocked", "Not run": "Not run",
                   "Skipped (owner)": "Not run, the owner's decision"},
        "how": {"Automated": "Automated", "Manual": "Manual", "Unset": "Not defined"},
        "new": "New", "mod": "Modified", "platform": "Platform", "result": "Result", "method": "How", "when": "Date",
        "before": "Before this delivery", "after": "From this delivery",
        "verdict_ok": "Delivery checked: everything new passed on all its platforms.",
        "verdict_issues": "Delivery with {n} known issue(s), decided by the owner (section 4).",
        "kpi_feat": "new or modified features", "kpi_new": "checks passed in what is new",
        "kpi_reg": "checks passed in what already worked", "kpi_iss": "known issues",
        "read": ("Each feature is described with the behaviours agreed in the proposal. For each one we say on which "
                 "platforms it was checked, how, and the result. <strong>This report only shows what was actually "
                 "checked</strong>: what could not be checked is shown as such."),
        "legend": {"OK": "Checked and works as agreed.", "KO": "Does not work as agreed.",
                   "Blocked": "Could not be checked for a reason unrelated to the behaviour.",
                   "Not run": "Not checked yet.", "Automated": "Checked by an automated test.",
                   "Manual": "Checked by a person of the team."},
        "issues_intro": "We do not deliver with issues as a rule. These are the ones the owner decided to deliver, with the reason and the planned fix.",
        "behaviour": "Behaviour", "decided": "Decided by", "reason": "Reason", "fix": "Fix planned in",
        "pending_intro": "Checks of what already worked that are still pending. They are not taken as passed.",
        "nothing_pending": "Nothing is pending.",
        "reg_intro": "Before each delivery we repeat the checks of what already existed, to make sure the changes did not affect it. Summarised by area.",
        "reg_why": "Why each check is here: {parts}.",
        "reg_reasons": {"always": "{n} always (automated ones and high-priority manual ones)",
                        "diff": "{n} because the code they depend on changed", "plan": "{n} because the planning asked for them",
                        "module": "{n} by area touched"},
        "untraced": "Changed files that no check cites: {parts}. A change there repeats no manual check of what already worked unless the planning asks for it.",
        "area": "Area", "planned": "Planned", "ok": "Passed", "ko": "With issue", "nr": "Not run or blocked",
        "total": "Total", "auto_n": "{a} automated · {m} manual", "where_env": "Environment",
        "runs": "Automated tests", "run_line": "{repo}: {result} ({date})",
        "footer": "Batura Mobile · Quality report generated on {date} from the recorded results.",
        "note_only": "This report only shows the checks actually performed. A behaviour not shown as Passed is not taken as checked.",
        "features_intro": "Open each feature to see its behaviours and, inside each one, the detail per platform.",
        "count": "{n} {s}",
        "kd_intro": "Behaviours that do not work as they should today, already known before this delivery. They are not part of what was checked and will be fixed in a later delivery.",
        "kd_today": "Today", "kd_expected": "Should",
        "verdict_forced": "Delivery with {n} check(s) of what is new not completed, the owner's decision (section 4).",
        "forced_h": "Checks not completed, the owner's decision", "forced_date": "Date",
        "skip_h": "Not run, the owner's decision",
        "skip_intro": "Manual checks of what already worked that the owner decided not to repeat in this delivery, with the reason. They are not taken as passed.",
        "checks": "Checks",
    },
}
ST_CLASS = {"OK": "ok", "KO": "ko", "Blocked": "blk", "Not run": "na"}


def st(t, status):
    return f'<span class="st st--{ST_CLASS.get(status, "na")}">{esc(t["status"].get(status, status))}</span>'


def case_status(checks):
    for s in ("KO", "Blocked", "Not run"):
        if any(c.status == s for c in checks):
            return s
    return "OK"


def catalog_before(q, rid: str, prefixes) -> dict:
    """The catalog as it was before this release's merge, the one "new" and "before" are told against (data model §6).
    For each module, specs/<PREFIX>.md at the parent of the first commit that wrote the release's row into its History
    (`| <rid> (`), or at HEAD while the merge is not committed yet. A module the merge created is left out: all its
    cases are new."""
    out = {}
    for prefix in sorted(prefixes):
        path = f"specs/{prefix}.md"
        first = git(q.root, "log", "--reverse", "--format=%H", "-S", f"| {rid} (", "--", path, check=False).splitlines()
        text = git_show(q.root, f"{first[0]}^" if first else "HEAD", path)
        if text is not None:
            out[prefix] = parse_spec(q.spec_path(prefix), q.language, text=text)
    return out


def build(q, rid: str, data: dict) -> str:
    lang = q.language if q.language in T else "en"
    t = T[lang]
    gwt = GWT_LABELS.get(lang, GWT_LABELS["en"])
    product, rel = q.product, q.release(rid)
    checks, specs = data["checks"], data["specs"]
    s = summary(checks)
    problems = delivery_problems(checks, rel)
    partial = rel.get("status") != "delivered" or bool(problems)
    forced = rel.get("forced") or {}
    issues = [c for c in checks if c.status == "KO" and c.delivered_with_issue]
    feats = data["proposes"]
    # once delivered, specs/ already holds this release's cases: compare against the catalog before the merge
    before = catalog_before(q, rid, specs) if rel.get("status") == "delivered" else specs

    # ------------------------------------------------------------- proposes
    feat_html, toc_feats = [], []
    for ref in feats:
        fy = q.propose(ref)
        fchecks = [c for c in checks if c.propose == ref]
        anchor = f"f-{ref}"
        toc_feats.append(f'<li><a href="#{anchor}">{esc(fy.get("title", ref))}</a></li>')
        by_case: dict = {}
        for c in fchecks:
            by_case.setdefault(c.case, []).append(c)
        counts = {k: sum(1 for c in fchecks if c.status == k) for k in ("OK", "KO", "Blocked", "Not run")}
        count_html = " ".join(st(t, k).replace(esc(t["status"][k]), f'{v} · {esc(t["status"][k])}')
                              for k, v in counts.items() if v)
        fstatus = case_status(fchecks) if fchecks else "OK"
        cases_html = []
        delta = q.delta(ref)
        groups: dict = {}
        req_titles = {}
        for m in delta.modules.values():
            for r in m.new_reqs + m.mod_reqs:
                req_titles[r.id] = r.fields.get("Statement") or r.title
        for cid, cks in by_case.items():
            case = data["propose_cases"][cid][1]
            groups.setdefault(case.requirement or "", []).append((case, cks))
        for req_id, items in groups.items():
            heading = req_titles.get(req_id)
            if not heading and req_id:
                spec = specs.get(req_id.split("-")[0])
                r = spec.requirement(req_id) if spec else None
                heading = (r.fields.get("Statement") or r.title) if r else ""
            if heading:
                cases_html.append(f'<p class="small muted" style="margin:14px 0 6px"><strong>{esc(heading)}</strong></p>')
            for case, cks in sorted(items, key=lambda x: x[0].id):
                old = before[case.prefix].case(case.id) if case.prefix in before else None
                tag = f'<span class="tag tag--mod">{t["mod"]}</span>' if old else f'<span class="tag tag--new">{t["new"]}</span>'
                cst = case_status(cks)
                rows = "".join(
                    f'<tr><td>{esc(platform_name(c.platform, lang))}</td><td>{st(t, c.status)}</td>'
                    f'<td><span class="how">{esc(t["how"].get(c.expected, c.expected))}</span></td>'
                    f'<td>{esc(human_date(c.date, lang))}</td></tr>' for c in sorted(cks, key=lambda c: c.platform))
                changed = old and any(old.gwt.get(l) != case.gwt.get(l) for l in gwt)
                body = case_change_html(old, case, lang, t["before"], t["after"]) if changed else gwt_html(case, gwt)
                notes = "".join(f'<p class="note">{esc(platform_name(c.platform, lang))}: {esc(c.note)}</p>'
                                for c in cks if c.note)
                data_status = "ok" if cst == "OK" else "open"
                cases_html.append(
                    f'<details class="case" data-status="{data_status}"><summary><span class="id">{esc(case.id)}</span>'
                    f'<span class="case__title">{esc(case.title)}</span>{tag}{st(t, cst)}</summary>'
                    f'<div class="case__body">{body}<div class="table-wrap"><table><thead><tr><th>{t["platform"]}</th>'
                    f'<th>{t["result"]}</th><th>{t["method"]}</th><th>{t["when"]}</th></tr></thead><tbody>{rows}'
                    f'</tbody></table></div>{notes}</div></details>')
        summary_text = fy.get("summary", "")
        feat_html.append(
            f'<details class="propose" id="{anchor}" data-status="{"ok" if fstatus == "OK" else "open"}" open><summary>'
            f'<h3>{esc(fy.get("title", ref))}</h3><span class="counts">{count_html}</span></summary>'
            f'<div class="propose__body"><div class="propose__desc"><p>{esc(summary_text)}</p>'
            f'<p class="small muted">{esc(ref)}</p></div>{"".join(cases_html)}</div></details>')

    # ------------------------------------------------------------- issues
    issue_html = []
    for c in issues:
        d = c.delivered_with_issue or {}
        case = data["propose_cases"].get(c.case, (None, None))[1]
        if case is None:
            spec = specs.get(c.module)
            case = spec.case(c.case) if spec else None
        issue_html.append(
            f'<div class="card issue"><div class="card-h">{st(t, "KO")}<h3>{esc(c.issue or c.case)} · '
            f'{esc(case.title if case else c.case)}</h3></div><dl class="kv">'
            f'<dt>{t["behaviour"]}</dt><dd><span class="id">{esc(c.case)}</span> {esc(case.title if case else "")}</dd>'
            f'<dt>{t["platform"]}</dt><dd>{esc(platform_name(c.platform, lang))}</dd>'
            f'<dt>{t["decided"]}</dt><dd>{esc(d.get("decided_by", ""))}</dd>'
            f'<dt>{t["reason"]}</dt><dd>{esc(d.get("reason", ""))}</dd>'
            f'<dt>{t["fix"]}</dt><dd>{esc(d.get("fix_in", ""))}</dd></dl></div>')

    if forced:
        items = "".join(f"<li>{esc(x)}</li>" for x in forced.get("checks") or [])
        issue_html.append(
            f'<div class="card issue"><div class="card-h">{st(t, "Not run")}<h3>{t["forced_h"]}</h3></div><dl class="kv">'
            f'<dt>{t["behaviour"]}</dt><dd><ul>{items}</ul></dd>'
            f'<dt>{t["decided"]}</dt><dd>{esc(forced.get("decided_by", ""))}</dd>'
            f'<dt>{t["reason"]}</dt><dd>{esc(forced.get("reason", ""))}</dd>'
            f'<dt>{t["forced_date"]}</dt><dd>{esc(human_date(forced.get("date", ""), lang))}</dd></dl></div>')

    # ------------------------------------------------------------- regression
    skipped = [c for c in checks if c.status == SKIPPED]
    reg = [c for c in checks if c.scope == "regression" and c.status != SKIPPED]
    by_mod: dict = {}
    for c in reg:
        by_mod.setdefault(c.module, []).append(c)
    reg_rows, pend_rows = [], []
    tot = {"n": 0, "ok": 0, "ko": 0, "nr": 0, "a": 0, "m": 0}
    for mod in sorted(by_mod):
        cs = by_mod[mod]
        n, ok = len(cs), sum(c.status == "OK" for c in cs)
        ko = sum(c.status == "KO" for c in cs)
        nr = sum(c.status in ("Blocked", "Not run") for c in cs)
        a, m = sum(c.expected == "Automated" for c in cs), sum(c.expected == "Manual" for c in cs)
        for k, v in zip(("n", "ok", "ko", "nr", "a", "m"), (n, ok, ko, nr, a, m)):
            tot[k] += v
        reg_rows.append(f'<tr><td>{esc(q.module_name(mod))}</td><td class="num">{n}</td><td class="num">{ok}</td>'
                        f'<td class="num">{ko}</td><td class="num">{nr}</td><td class="small muted">'
                        f'{t["auto_n"].format(a=a, m=m)}</td></tr>')
        if nr:
            pend_rows.append(f'<tr><td>{esc(q.module_name(mod))}</td><td class="num">{nr}</td><td>'
                             + " ".join(st(t, s) for s in ("Blocked", "Not run") if any(c.status == s for c in cs))
                             + "</td></tr>")
    why: dict = {}
    for c in reg:   # why each regression check is in the matrix (R85)
        why[c.reason or "always"] = why.get(c.reason or "always", 0) + 1
    reg_why = (f'<p class="small muted">{t["reg_why"].format(parts="; ".join(t["reg_reasons"][k].format(n=n) for k, n in why.items() if k in t["reg_reasons"]))}</p>'
               if why else "")
    if data.get("untraced"):
        reg_why += (f'<p class="small muted">{t["untraced"].format(parts=" · ".join(f"{esc(r)} {n}" for r, n in sorted(data["untraced"].items())))}</p>')
    reg_rows.append(f'<tr><th>{t["total"]}</th><th class="num">{tot["n"]}</th><th class="num">{tot["ok"]}</th>'
                    f'<th class="num">{tot["ko"]}</th><th class="num">{tot["nr"]}</th><th class="small">'
                    f'{t["auto_n"].format(a=tot["a"], m=tot["m"])}</th></tr>')

    skip_rows = []
    for mod, e in sorted(regression_skip(rel).items()):
        n = sum(1 for c in skipped if c.module == mod)
        if n:
            skip_rows.append(f'<tr><td>{esc(q.module_name(mod))}</td><td class="num">{n}</td>'
                             f'<td>{esc(e.get("reason", ""))}</td><td>{esc(e.get("decided_by", ""))}</td></tr>')
    skip_html = (f'<h3 id="omitido">{t["skip_h"]}</h3><p class="muted">{t["skip_intro"]}</p><div class="table-wrap"><table>'
                 f'<thead><tr><th>{t["area"]}</th><th class="num">{t["checks"]}</th><th>{t["reason"]}</th>'
                 f'<th>{t["decided"]}</th></tr></thead><tbody>{"".join(skip_rows)}</tbody></table></div>') if skip_rows else ""

    # ------------------------------------------------------------- known defects
    fixed = set(data["propose_cases"])
    kd_html = []
    for prefix in sorted(specs):
        for case in specs[prefix].known_defects():   # section 8 (§4.18)
            if case.id in fixed:
                continue
            expected = case.fields.get("Expected", "")
            kd_html.append(
                f'<div class="card"><div class="card-h"><h3><span class="id">{esc(case.id)}</span> {esc(case.title)}</h3></div>'
                f'<dl class="kv"><dt>{t["area"]}</dt><dd>{esc(q.module_name(prefix))}</dd>'
                f'<dt>{t["kd_today"]}</dt><dd>{md_inline(case.fields.get("Today", ""))}</dd>'
                + (f'<dt>{t["kd_expected"]}</dt><dd>{md_inline(expected)}</dd>' if expected else "")
                + '</dl></div>')

    # ------------------------------------------------------------- summary
    sf, sr = s["propose"], s["regression"]
    verdict = t["partial"] if partial else " ".join(
        ([t["verdict_issues"].format(n=len(issues))] if issues else [])
        + ([t["verdict_forced"].format(n=len(forced.get("checks") or []))] if forced else [])) or t["verdict_ok"]
    versions = " · ".join(f"{esc(name)} {esc((r or {}).get('version', ''))}" for name, r in (rel.get("repos") or {}).items())
    dates = sorted({c.date for c in checks if c.date})
    checked = f"{human_date(dates[0], lang)} – {human_date(dates[-1], lang)}" if dates else ""
    run_lines = "".join(f'<li>{esc(t["run_line"].format(repo=r.repo, result=r.data.get("result", ""), date=human_date(r.data.get("date", ""), lang)))}</li>'
                        for r in data["runs"] if r.counts)

    sec = t["s"]
    toc = (f'<nav class="toc" aria-label="{t["index"]}"><p>{t["index"]}</p><ol>'
           f'<li><a href="#resumen">1. {sec[0]}</a></li><li><a href="#leer">2. {sec[1]}</a></li>'
           f'<li><a href="#funcionalidades">3. {sec[2]}</a><ol>{"".join(toc_feats)}</ol></li>'
           + (f'<li><a href="#incidencias">4. {sec[3]}</a></li>' if issue_html else "")
           + f'<li><a href="#pendiente">5. {sec[4]}</a></li><li><a href="#regresion">6. {sec[5]}</a></li>'
           + (f'<li><a href="#conocidos">7. {sec[6]}</a></li>' if kd_html else "")
           + f'<li><a href="#alcance">8. {sec[7]}</a></li></ol></nav>')
    legend = "".join(f'<div>{st(t, k) if k in ST_CLASS else f"<span class=how>{esc(t["how"][k])}</span>"}<p>{esc(v)}</p></div>'
                     for k, v in t["legend"].items())
    tools = "".join(f'<button class="btn" type="button" data-action="{a}">{esc(label)}</button>'
                    for a, label in zip(("expand", "collapse", "only-open", "print"), t["tools"]))

    body = f"""
<header class="topbar"><div class="topbar__in"><div class="logo"><span>.</span>Batura</div>
<div class="topbar__title">{t["title"]} · {esc(product.get("name") or product.get("product", ""))} · {esc(human_date(rid, lang))}</div>
<div class="tools no-print">{tools}</div></div></header>
<div class="layout">{toc}<main>
<div class="cover"><div class="cover__band"></div><div class="cover__in"><p class="muted small">{t["cover_kicker"]}</p>
<h1>{esc(product.get("name") or product.get("product", ""))}</h1><p class="muted">{t["cover_sub"]}</p><dl class="meta">
<div><dt>{t["client"]}</dt><dd>{esc(product.get("client", ""))}</dd></div>
<div><dt>{t["versions"]}</dt><dd>{versions}</dd></div>
<div><dt>{t["env"]}</dt><dd>{esc(rel.get("environment", ""))}</dd></div>
<div><dt>{t["checked"]}</dt><dd>{esc(checked)}</dd></div>
<div><dt>{t["date"]}</dt><dd>{esc(human_date(today(), lang))}</dd></div></dl></div></div>
<section id="resumen"><h2>1. {sec[0]}</h2><div class="verdict"><strong>{esc(verdict)}</strong></div>
<div class="kpis">
<a class="kpi" href="#funcionalidades"><div class="kpi__num">{len(feats)}</div><div class="kpi__lbl">{t["kpi_feat"]}</div></a>
<a class="kpi" href="#funcionalidades"><div class="kpi__num">{sf["OK"]} / {sf["total"]}</div><div class="kpi__lbl">{t["kpi_new"]}</div></a>
<a class="kpi" href="#regresion"><div class="kpi__num">{sr["OK"]} / {sr["total"]}</div><div class="kpi__lbl">{t["kpi_reg"]}</div></a>
<a class="kpi" href="#incidencias"><div class="kpi__num">{len(issues)}</div><div class="kpi__lbl">{t["kpi_iss"]}</div></a>
</div></section>
<section id="leer"><h2>2. {sec[1]}</h2><div class="card"><p>{t["read"]}</p><div class="legend">{legend}</div></div></section>
<section id="funcionalidades"><h2>3. {sec[2]}</h2><p class="muted">{t["features_intro"]}</p>{"".join(feat_html)}</section>
{f'<section id="incidencias"><h2>4. {sec[3]}</h2><p class="muted">{t["issues_intro"]}</p>{"".join(issue_html)}</section>' if issue_html else ""}
<section id="pendiente"><h2>5. {sec[4]}</h2>{f'<p class="muted">{t["pending_intro"]}</p><div class="table-wrap"><table><thead><tr><th>{t["area"]}</th><th class="num">{t["nr"]}</th><th>{t["result"]}</th></tr></thead><tbody>{"".join(pend_rows)}</tbody></table></div>' if pend_rows else f'<p class="muted">{t["nothing_pending"]}</p>'}</section>
<section id="regresion"><h2>6. {sec[5]}</h2><p class="muted">{t["reg_intro"]}</p><div class="table-wrap"><table><thead><tr>
<th>{t["area"]}</th><th class="num">{t["planned"]}</th><th class="num">{t["ok"]}</th><th class="num">{t["ko"]}</th>
<th class="num">{t["nr"]}</th><th>{t["method"]}</th></tr></thead><tbody>{"".join(reg_rows)}</tbody></table></div>{reg_why}{skip_html}</section>
{f'<section id="conocidos"><h2>7. {sec[6]}</h2><p class="muted">{t["kd_intro"]}</p>{"".join(kd_html)}</section>' if kd_html else ""}
<section id="alcance"><h2>8. {sec[7]}</h2><div class="card"><dl class="kv"><dt>{t["where_env"]}</dt><dd>{esc(rel.get("environment", ""))}</dd>
<dt>{t["runs"]}</dt><dd><ul>{run_lines}</ul></dd></dl><p class="note">{t["note_only"]}</p></div></section>
<footer>{esc(t["footer"].format(date=human_date(today(), lang)))}</footer>
</main></div>"""
    return html_page(t["lang"], f'{t["title"]} · {esc(product.get("product", ""))} · {esc(rid)}', "quality-report.html",
                     body, script=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality")
    ap.add_argument("release")
    ap.add_argument("--output", help="where to write the HTML (default: release/<id>/quality-report.html)")
    args = ap.parse_args()
    q = find_quality(args.quality)
    if not q.release_dir(args.release).is_dir():
        print(f"ERROR    release/{args.release} does not exist")
        return 2
    data = compute(q, args.release)
    write_coverage(q, args.release, data)
    out = Path(args.output) if args.output else q.release_dir(args.release) / "quality-report.html"
    out.write_text(build(q, args.release, data), encoding="utf-8")
    problems = delivery_problems(data["checks"], q.release(args.release))
    print(f"Written {out}")
    if problems:
        print(f"Partial report: {len(problems)} check(s) stop the delivery:")
        for p in problems:
            print(f"  - {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
