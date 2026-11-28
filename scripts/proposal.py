# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Generate the client proposal of a propose; it shows behaviours only, never features or sprints.

    uv run proposal.py <quality repo> <propose-reference>          # writes proposal.html
    uv run proposal.py <quality repo> <propose-reference> --sent   # also keeps the frozen copy and records it

The proposal carries no budget: hours are not part of the quality process.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import (GWT_LABELS, case_change_html, case_sentence, catalog_item, change_html, dump_yaml, esc,  # noqa: E402
                  find_quality, gwt_html, html_page, human_date, md_inline, platform_name, resolved, today,
                  today_compact)

T = {
    "es": {
        "lang": "es", "kicker": "Propuesta", "sub": "Lo que podrá hacer la aplicación cuando terminemos este trabajo.",
        "client": "Cliente", "product": "Producto", "ref": "Referencia", "date": "Fecha", "versions": "Versiones previstas",
        "s": ["Qué cambia", "Cómo leer esta propuesta", "Comportamiento nuevo", "Comportamiento que cambia",
              "Comportamiento que desaparece"],
        "k_new": "comportamientos nuevos", "k_mod": "comportamientos que cambian", "k_del": "comportamientos que desaparecen",
        "read": ("Describimos el trabajo como una lista de <strong>comportamientos</strong>: qué ocurre en una situación "
                 "concreta cuando alguien hace algo. Cada uno tiene un código que verán de nuevo en el informe de calidad "
                 "de la entrega, con el resultado de su comprobación en cada plataforma."),
        "gwt_help": ["la situación de partida", "lo que hace el usuario o el sistema", "lo que tiene que ocurrir, y lo que comprobaremos antes de entregar"],
        "types": {"Success": "Éxito", "Expected error": "Error esperado", "Edge case": "Caso límite",
                  "Known defect": "Defecto conocido"},
        "types_help": {"Success": "El uso normal funciona.", "Expected error": "Qué ve el usuario cuando algo no se permite.",
                       "Edge case": "Situaciones poco habituales que también tienen que funcionar."},
        "plat_help": "Dónde aplica cada comportamiento.",
        "regression": "Antes de entregar también comprobaremos que lo que ya funciona sigue funcionando. Esas comprobaciones no se listan aquí porque no cambian nada de lo que ustedes ven.",
        "new_sub": "Lo que la aplicación hará y hoy no hace.", "mod_sub": "Lo que la aplicación ya hace y pasará a hacer de otra forma.",
        "del_sub": "Lo que la aplicación hace hoy y dejará de hacer.",
        "today": "Hoy", "after": "Tras el cambio", "reason": "Motivo", "applies": "Aplica a",
        "changes": "Cambia", "disappears": "Desaparece",
        "scope_title": "Alcance.",
        "scope": "El trabajo a realizar es exactamente el descrito en estos comportamientos.",
        "review": "Les recomendamos revisar los comportamientos de esta propuesta y avisarnos si algo no encaja con lo que necesitan.",
        "footer": "Batura Mobile · Propuesta {ref}",
    },
    "en": {
        "lang": "en", "kicker": "Proposal", "sub": "What the application will do once this work is done.",
        "client": "Client", "product": "Product", "ref": "Reference", "date": "Date", "versions": "Planned versions",
        "s": ["What changes", "How to read this proposal", "New behaviour", "Behaviour that changes",
              "Behaviour that disappears"],
        "k_new": "new behaviours", "k_mod": "behaviours that change", "k_del": "behaviours that disappear",
        "read": ("We describe the work as a list of <strong>behaviours</strong>: what happens in a given situation when "
                 "someone does something. Each one has a code you will see again in the quality report of the delivery, "
                 "with the result of its check on each platform."),
        "gwt_help": ["the starting situation", "what the user or the system does", "what must happen, and what we will check before delivering"],
        "types": {"Success": "Success", "Expected error": "Expected error", "Edge case": "Edge case",
                  "Known defect": "Known defect"},
        "types_help": {"Success": "Normal use works.", "Expected error": "What the user sees when something is not allowed.",
                       "Edge case": "Unusual situations that must work too."},
        "plat_help": "Where each behaviour applies.",
        "regression": "Before delivering we will also check that what already works keeps working. Those checks are not listed here because they change nothing you see.",
        "new_sub": "What the application will do and does not do today.", "mod_sub": "What the application already does and will do differently.",
        "del_sub": "What the application does today and will stop doing.",
        "today": "Today", "after": "After the change", "reason": "Reason", "applies": "Applies to",
        "changes": "Changes", "disappears": "Disappears",
        "scope_title": "Scope.",
        "scope": "The work to be done is exactly the one described by these behaviours.",
        "review": "We recommend you review the behaviours of this proposal and tell us if anything does not fit what you need.",
        "footer": "Batura Mobile · Proposal {ref}",
    },
}
UI_PLATFORMS = ("Web", "iOS", "Android")


def applies(t, ver: dict) -> str:
    server = [platform_name("Backend", t["lang"])] if "Backend" in ver else list(ver)
    plats = [p for p in ver if p in UI_PLATFORMS] or server
    return "".join(f'<span class="plat">{esc(p)}</span>' for p in plats)


def build(q, ref: str) -> str:
    lang = q.language if q.language in T else "en"
    t = T[lang]
    gwt = GWT_LABELS.get(lang, GWT_LABELS["en"])
    product, fy = q.product, q.propose(ref)
    delta, specs = q.delta(ref), q.specs()
    new_items, mod_items, del_items = [], [], []
    # A case's heading is its requirement as the propose leaves it: the delta's version first, the catalog's otherwise.
    delta_reqs = {r.id: r for m in delta.modules.values() for r in m.new_reqs + m.mod_reqs}
    for prefix, m in delta.modules.items():
        catalog = specs.get(prefix)
        for r in m.new_reqs + m.mod_reqs:
            for c in r.cases:
                (mod_items if catalog_item(specs, c.id) else new_items).append((r.fields.get("Statement") or r.title, c))
        for c in m.new_cases + m.mod_cases:
            req = delta_reqs.get(c.requirement) or (
                catalog.requirement(c.requirement) if catalog and c.requirement else None)
            heading = (req.fields.get("Statement") or req.title) if req else ""
            (mod_items if catalog_item(specs, c.id) else new_items).append((heading, c))
        for c in m.removed_cases:
            old = catalog.case(c.id) if catalog else None
            del_items.append((old, c))
        for r in m.removed_reqs:
            for old in (catalog.requirement(r.id).cases if catalog and catalog.requirement(r.id) else []):
                del_items.append((old, r))
    new_items = [(h, c) for h, c in new_items if not c.internal]
    mod_items = [(h, c) for h, c in mod_items if not c.internal]

    def grouped(items, render):
        out, last = [], None
        for heading, c in sorted(items, key=lambda x: (x[0] or "", x[1].id)):
            if heading and heading != last:
                out.append(f'<p class="small" style="margin:18px 0 8px"><strong>{esc(heading)}</strong></p>')
                last = heading
            out.append(render(c))
        return "".join(out)

    def render_new(c):
        return (f'<article class="case case--new"><div class="case__h"><span class="id">{esc(c.id)}</span>'
                f'<h3>{esc(c.title)}</h3><span class="type">{esc(t["types"].get(c.fields.get("Type"), c.fields.get("Type", "")))}</span></div>'
                f'{gwt_html(c, gwt)}<div class="case__f">{t["applies"]}: {applies(t, c.verification)}</div></article>')

    def render_mod(patch):
        old = catalog_item(specs, patch.id)
        c = resolved(specs, patch)   # the version the delta leaves (§4.4); only what changes is compared
        change = patch.fields.get("Change", "")
        if old is not None and not hasattr(old, "gwt"):   # a known defect being fixed: "today" is its Today (§4.18)
            return (f'<article class="case case--mod"><div class="case__h"><span class="id">{esc(c.id)}</span>'
                    f'<h3>{esc(c.title)}</h3><span class="tag tag--mod">{t["changes"]}</span></div>'
                    + (f'<p>{md_inline(change[:1].upper() + change[1:])}.</p>' if change else "")
                    + change_html(t["today"], md_inline(old.fields.get("Today", "")), t["after"], md_inline(case_sentence(c, lang)))
                    + f'<div class="case__f">{t["applies"]}: {applies(t, c.verification)}</div></article>')
        if not patch.gwt:   # only what changes is shown (R83): the behaviour stays, e.g. only where it is checked
            applies_old, applies_new = applies(t, old.verification), applies(t, c.verification)
            return (f'<article class="case case--mod"><div class="case__h"><span class="id">{esc(c.id)}</span>'
                    f'<h3>{esc(c.title)}</h3><span class="tag tag--mod">{t["changes"]}</span></div>'
                    + (f'<p>{md_inline(change[:1].upper() + change[1:])}.</p>' if change else "")
                    + gwt_html(c, gwt)
                    + (change_html(t["today"], applies_old, t["after"], applies_new)
                       if applies_old != applies_new else f'<div class="case__f">{t["applies"]}: {applies_new}</div>')
                    + '</article>')
        return (f'<article class="case case--mod"><div class="case__h"><span class="id">{esc(c.id)}</span>'
                f'<h3>{esc(c.title)}</h3><span class="tag tag--mod">{t["changes"]}</span></div>'
                + (f'<p>{md_inline(change[:1].upper() + change[1:])}.</p>' if change else "")
                + case_change_html(old, c, lang, t["today"], t["after"])
                + f'<div class="case__f">{t["applies"]}: {applies(t, c.verification or old.verification)}</div></article>')

    del_html = []
    for old, item in del_items:
        title = old.title if old else item.title
        today_text = case_sentence(old, lang) if old else ""
        del_html.append(f'<article class="case case--del"><div class="case__h"><span class="id">{esc(item.id if not old else old.id)}</span>'
                        f'<h3>{esc(title)}</h3><span class="tag tag--del">{t["disappears"]}</span></div>'
                        + (f'<p><b>{t["today"]}:</b> {md_inline(today_text)}</p>' if today_text else "")
                        + f'<p class="reason"><b>{t["reason"]}:</b> {md_inline(item.fields.get("Reason", ""))}</p></article>')

    versions = " · ".join(f"{esc(k)} {esc(v)}" for k, v in (fy.get("planned_versions") or {}).items())
    name = product.get("name") or product.get("product", "")
    s = t["s"]
    kpis = (f'<a class="kpi" href="#nuevo"><div class="kpi__num">{len(new_items)}</div><div class="kpi__lbl">{t["k_new"]}</div></a>'
            f'<a class="kpi" href="#cambia"><div class="kpi__num">{len(mod_items)}</div><div class="kpi__lbl">{t["k_mod"]}</div></a>'
            f'<a class="kpi" href="#desaparece"><div class="kpi__num">{len(del_html)}</div><div class="kpi__lbl">{t["k_del"]}</div></a>')
    toc = "".join(f'<li><a href="#{a}">{i}. {esc(label)}{f" <span class=n>{n}</span>" if n is not None else ""}</a></li>'
                  for i, (a, label, n) in enumerate([("que-cambia", s[0], None), ("leer", s[1], None), ("nuevo", s[2], len(new_items)),
                                                      ("cambia", s[3], len(mod_items)), ("desaparece", s[4], len(del_html))], start=1))
    legend = "".join(f'<div><span class="type">{esc(t["types"][k])}</span><p>{esc(v)}</p></div>' for k, v in t["types_help"].items())
    legend += f'<div><span class="plat">Web</span> <span class="plat">iOS</span> <span class="plat">Android</span><p>{esc(t["plat_help"])}</p></div>'
    gwt_help = "".join(f"<dt>{esc(l)}</dt><dd>{esc(h)}</dd>" for l, h in zip(gwt, t["gwt_help"]))
    body = f"""
<header class="topbar"><div class="topbar__in"><div class="logo"><span>.</span>Batura</div>
<div class="topbar__title">{t["kicker"]} · {esc(name)} · {esc(fy.get("title", ref))}</div></div></header>
<div class="layout"><nav class="toc" aria-label="{t["kicker"]}"><ol>{toc}</ol></nav><main>
<div class="cover"><div class="cover__band"></div><div class="cover__in"><p class="muted small">{t["kicker"]}</p>
<h1>{esc(fy.get("title", ref))}</h1><p class="muted">{t["sub"]}</p><dl class="meta">
<div><dt>{t["client"]}</dt><dd>{esc(product.get("client", ""))}</dd></div>
<div><dt>{t["product"]}</dt><dd>{esc(name)}</dd></div>
<div><dt>{t["ref"]}</dt><dd>{esc(ref)}</dd></div>
<div><dt>{t["date"]}</dt><dd>{esc(human_date(today(), lang))}</dd></div>
<div><dt>{t["versions"]}</dt><dd>{versions}</dd></div></dl></div></div>
<section id="que-cambia"><h2>1. {s[0]}</h2><div class="card callout"><p>{esc(fy.get("summary", ""))}</p></div><div class="kpis">{kpis}</div></section>
<section id="leer"><h2>2. {s[1]}</h2><div class="card"><p>{t["read"]}</p><dl class="gwt">{gwt_help}</dl><div class="legend">{legend}</div>
<p class="small muted" style="margin-top:12px">{esc(t["regression"])}</p></div></section>
<section id="nuevo"><h2>3. {s[2]}</h2><p class="muted">{t["new_sub"]}</p>{grouped(new_items, render_new)}</section>
<section id="cambia"><h2>4. {s[3]}</h2><p class="muted">{t["mod_sub"]}</p>{grouped(mod_items, render_mod)}</section>
<section id="desaparece"><h2>5. {s[4]}</h2><p class="muted">{t["del_sub"]}</p>{"".join(del_html)}</section>
<div class="card callout scope"><p><strong>{t["scope_title"]}</strong> {esc(t["scope"])}</p><p class="muted" style="margin:0">{esc(t["review"])}</p></div>
<footer>{esc(t["footer"].format(ref=ref))}</footer></main></div>"""
    return html_page(t["lang"], f'{t["kicker"]} · {esc(fy.get("title", ref))}', "proposal.html", body)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality")
    ap.add_argument("propose")
    ap.add_argument("--sent", action="store_true", help="keep the frozen copy proposal-<yyyymmdd>.html and record it")
    args = ap.parse_args()
    q = find_quality(args.quality)
    folder = q.propose_dir(args.propose)
    if not (folder / "propose.yaml").exists():
        print(f"ERROR    propose/{args.propose}/propose.yaml does not exist")
        return 2
    fy = q.propose(args.propose)
    out = folder / "proposal.html"
    out.write_text(build(q, args.propose), encoding="utf-8")
    print(f"Written {out.relative_to(q.root)}")
    if args.sent:
        name = f"proposal-{today_compact()}.html"
        n = 2
        while (folder / name).exists():
            name = f"proposal-{today_compact()}-{n}.html"
            n += 1
        shutil.copyfile(out, folder / name)
        sent = fy.get("proposals_sent") or []
        sent.append({"date": today(), "file": name})
        fy["proposals_sent"] = sent
        dump_yaml(folder / "propose.yaml", fy)
        print(f"Kept {name} and recorded it in proposals_sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
