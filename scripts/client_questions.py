# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Generate the client questionnaire from the open `Ask: client` questions of the specs, and the parameters whose
`Production` is `Ask: client` without citing one of those questions (data model §4.16). A parameter with the same
property names as one already asked (another module's) is asked once, with every ID; one whose name is a credential
(a key, a password, a token) is asked as who provides it, never its value.

    uv run client_questions.py <quality repo>

Writes specs/_client-questions.md in the client's language, grouped by module, each question with its ID
so the answers can be traced back. No internal detail. The owner sends it; Claude never does.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import find_quality, human_date, today  # noqa: E402

T = {
    "es": {"title": "Preguntas para {client}", "product": "Producto", "date": "Fecha",
           "intro": ("Al documentar cómo funciona hoy {product} nos han surgido estas dudas que solo podéis "
                     "resolver vosotros. Para cada una, basta con una respuesta breve citando su código "
                     "(por ejemplo, «{example}: sí»)."),
           "none": "No hay preguntas abiertas para el cliente.",
           "param": "¿Qué valor debe tener en producción «{name}»?",
           "secret": "¿Quién nos dará «{name}» de producción? No lo enviéis por aquí: lo pediremos por un canal seguro."},
    "en": {"title": "Questions for {client}", "product": "Product", "date": "Date",
           "intro": ("While documenting how {product} works today, these questions came up that only you can "
                     "answer. A short answer quoting each code is enough (for example, \"{example}: yes\")."),
           "none": "There are no open questions for the client.",
           "param": "What value should \"{name}\" have in production?",
           "secret": "Who will give us \"{name}\" for production? Do not send it here: we will ask for it through a secure channel."},
}


# a setting whose value is a credential: asked as who provides it, never its value
SECRET_RX = re.compile(r"(api[._-]?key|\bkey\b|password|passwd|secret|token|credential|contraseña|clave)", re.I)


def param_key(title: str) -> str:
    """What makes two parameters the same setting: their property names in backticks, or else the title."""
    names = re.findall(r"`([^`]+)`", title)
    return " ".join(sorted(names)) if names else re.sub(r"\s+", " ", title.strip().lower())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", nargs="?")
    args = ap.parse_args()
    q = find_quality(args.quality)
    lang = q.language if q.language in T else "en"
    t = T[lang]
    product = q.product.get("name") or q.product.get("product", "")
    groups, specs, asked = [], q.specs(), {}
    for prefix in q.prefixes:
        spec = specs.get(prefix)
        qs = [(x.id, x.text) for x in (spec.questions if spec else []) if x.ask == "client"]
        for p in (spec.parameters() if spec else []):
            if not p.asks_client:
                continue
            key = param_key(p.title)
            if key in asked:          # the same setting in another module: one question, with every ID
                asked[key][0].append(p.id)
                continue
            ids = [p.id]
            asked[key] = (ids, len(qs))
            qs.append((ids, t["secret" if SECRET_RX.search(key) else "param"].format(name=p.title)))
        if qs:
            groups.append((prefix, qs))
    out = q.root / "specs" / "_client-questions.md"
    total = sum(len(qs) for _, qs in groups)
    if not total:
        if out.exists():
            out.unlink()
        print(t["none"])
        return 0
    lines = [f"# {t['title'].format(client=q.product.get('client', ''))}", "",
             f"**{t['product']}:** {product} · **{t['date']}:** {human_date(today(), lang)}", "",
             t["intro"].format(product=product, example=groups[0][1][0][0] if isinstance(groups[0][1][0][0], str)
                               else groups[0][1][0][0][0]), ""]
    for prefix, qs in groups:
        lines += [f"## {q.module_name(prefix)}", ""]
        lines += [f"- **{qid if isinstance(qid, str) else ', '.join(qid)}** · {text}" for qid, text in qs]
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"specs/_client-questions.md: {total} question(s) in {len(groups)} module(s). The owner sends it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
