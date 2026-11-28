# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Print only the requirements, cases, decisions or sections of the specs that a step needs.

    uv run show.py <quality repo> ENT                    # index of the module: every item, one line each
    uv run show.py <quality repo> ENT-R03 ENT-007        # those items (a requirement with its cases)
    uv run show.py <quality repo> ENT-R03 --no-cases     # the requirement without its cases
    uv run show.py <quality repo> ENT:3 ENT:8            # sections 3 (domain, parameters) and 8 (known defects)
    uv run show.py <quality repo> ENT:7                  # the module's contracts, generated from the map and the cases
    uv run show.py <quality repo> ENT-Q02                # an open question
    uv run show.py <quality repo> ENT-R03 ENT:3 -n       # with the line numbers, to cite specs/ENT.md:<line>
    uv run show.py <quality repo> --propose <ref> INC-R02 INC-011   # from the propose's delta of the module
    uv run show.py <quality repo> --propose <ref> INC   # index of the module's delta
    uv run show.py <quality repo> --propose <ref> T03   # only the cases of feature T03, each with its file:line
    uv run show.py --model 1 2 4.3 4.4                   # only those sections of the data model, in that order
    uv run show.py --model 4.18 9                        # the grammar of requirements and cases; the moments of deliver
    uv run show.py --model 4                             # a whole top-level section, with its subsections
    uv run show.py --model --list                        # the data model's sections with their size in tokens

A module of the catalog can be thousands of lines; reading it whole to look at three cases fills the
context. Each item is printed exactly as written, after a line with its file and line number (to edit
it) and, for a case, the requirement it hangs from. With --propose, an ID that is not in the delta is
taken from the catalog, and the output says so; a feature ID (T03) prints only the cases assigned to it,
which is what a plan reads instead of the whole delta. The same holds for the data model
(reference/data-model.md): each skill names the sections it needs and reads only those; headings inside
code blocks (the examples of a spec or a plan) belong to their section.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import (FEATURE_ID_RX, HEADING_ITEM_RX, PREFIX_RX, QUESTION_RX, SPEC_SECTIONS, catalog_item,  # noqa: E402
                  contract_path, find_quality, live_entries, load_yaml, next_ids, parse_spec, render_item, resolved)

HEADING_RX = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
SECTION_RX = re.compile(r"^##\s+(\d+)\.\s")
STATEMENT_RX = re.compile(r"^-\s+\*\*Statement:\*\*\s*(.*)$")
MODULE_ARG = re.compile(rf"^{PREFIX_RX}$")
SECTION_ARG = re.compile(rf"^({PREFIX_RX}):(\d+)$")
ITEM_ARG = re.compile(rf"^({PREFIX_RX})-(R\d{{2}}|D\d{{2}}|P\d{{2}}|Q\d{{2}}|\d{{3}})$")


MODEL = Path(__file__).resolve().parent.parent / "reference" / "data-model.md"
MODEL_HEADING = re.compile(r"^(##|###) (\d+(?:\.\d+)?)[. ]")


def model_sections(lines: list[str]) -> list[tuple[str, int, int, int]]:
    """(number, level, first line, end line exclusive) of every numbered heading outside code blocks."""
    found, fence = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        m = None if fence else MODEL_HEADING.match(line)
        if m:
            found.append((m.group(2), len(m.group(1)), i))
    out = []
    for k, (num, level, start) in enumerate(found):
        end = next((s for _, lv, s in found[k + 1:] if lv <= level), len(lines))
        out.append((num, level, start, end))
    return out


def show_model(args: list[str]) -> int:
    """The sections of the data model asked, or --list."""
    if not args:
        print("Usage: show.py --model <section> ... | --model --list", file=sys.stderr)
        return 2
    lines = MODEL.read_text(encoding="utf-8").splitlines()
    secs = model_sections(lines)
    if args == ["--list"]:
        for num, level, start, end in secs:
            size = sum(len(l) + 1 for l in lines[start:end]) // 4
            print(f"{'  ' * (level - 2)}{lines[start].lstrip('#').strip()}  (~{size} tokens)")
        return 0
    by_num = {num: (start, end) for num, _, start, end in secs}
    missing = [a for a in args if a.lstrip("§") not in by_num]
    if missing:
        print(f"Unknown section(s): {', '.join(missing)}. Run with --model --list.", file=sys.stderr)
        return 2
    for a in args:
        start, end = by_num[a.lstrip("§")]
        print("\n".join(lines[start:end]).rstrip() + "\n")
    return 0


class Doc:
    """A Markdown file (a module of the catalog, or one module's part of a delta) with its headings."""

    def __init__(self, path: Path, lines: list[str], offset: int = 0, label: str = ""):
        self.path, self.lines, self.offset, self.label = path, lines, offset, label
        self.headings = []  # (index, level, text) outside code blocks
        fence = False
        for i, line in enumerate(lines):
            if line.lstrip().startswith("```"):
                fence = not fence
                continue
            m = None if fence else HEADING_RX.match(line)
            if m:
                self.headings.append((i, len(m.group(1)), m.group(2)))

    def where(self, i: int) -> str:
        return f"{self.path}:{i + self.offset + 1}"

    def end_of(self, i: int, level: int) -> int:
        return next((j for j, lv, _ in self.headings if j > i and lv <= level), len(self.lines))

    def item(self, iid: str) -> tuple[int, int, int] | None:
        """(start, end, level) of the item whose heading is `<ID> · <title>`."""
        for i, level, _ in self.headings:
            m = HEADING_ITEM_RX.match(self.lines[i])
            if m and m.group(2) == iid:
                return i, self.end_of(i, level), level
        return None

    def context(self, i: int, level: int) -> list[str]:
        """What an item hangs from: the requirement above a case (with its statement) and, in a delta, its group."""
        out = []
        for j, lv, text in reversed([h for h in self.headings if h[0] < i]):
            m = HEADING_ITEM_RX.match(self.lines[j])
            if m:
                if lv < level and not out:
                    if not re.search(r"-R\d{2}$", m.group(2)):
                        break     # a case only hangs from a requirement: in section 8 the `###` above is a known defect
                    stmt = next((STATEMENT_RX.match(l).group(1) for l in self.lines[j:i] if STATEMENT_RX.match(l)), "")
                    out.append(f"under {m.group(2)} · {m.group(3)}" + (f" — {stmt}" if stmt else ""))
                    level = lv
                continue
            if self.label and lv >= 3:
                out.append(f"in “{text}”")
            break
        return out

    def section(self, n: str) -> tuple[int, int] | None:
        for i, level, _ in self.headings:
            m = SECTION_RX.match(self.lines[i])
            if level == 2 and m and m.group(1) == n:
                return i, self.end_of(i, 2)
        return None


def catalog_doc(q, prefix: str) -> Doc | None:
    path = q.spec_path(prefix)
    if not path.exists():
        return None
    return Doc(path.relative_to(q.root), path.read_text(encoding="utf-8").splitlines())


def delta_doc(q, ref: str, prefix: str) -> Doc | None:
    """The module's delta (spec-deltas/delta_<PREFIX>.md): from `## <PREFIX>` to the next `## ` heading."""
    path = q.propose_dir(ref) / "spec-deltas" / f"delta_{prefix}.md"
    if not path.exists():
        return None
    whole = Doc(path.relative_to(q.root), path.read_text(encoding="utf-8").splitlines())
    for i, level, text in whole.headings:
        if level == 2 and text.split()[0] == prefix:
            end = whole.end_of(i, 2)
            return Doc(whole.path, whole.lines[i:end], offset=i, label=f"delta {ref}")
    return None


LINE_NUMBERS = False    # --line-numbers: each line with its number in the file, to cite `specs/<PREFIX>.md:<line>`


def print_block(doc: Doc, start: int, end: int, extra: list[str], note: str = "") -> None:
    head = " · ".join([doc.where(start)] + ([doc.label] if doc.label else []) + extra + ([note] if note else []))
    print(f"── {head}")
    while start < end and not doc.lines[start].strip():
        start += 1
    while end > start and not doc.lines[end - 1].strip():
        end -= 1
    if LINE_NUMBERS:
        width = len(str(end))
        print("\n".join(f"{n + 1:>{width}}  {doc.lines[n]}" for n in range(start, end)))
    else:
        print("\n".join(doc.lines[start:end]))
    print()


def show_item(doc: Doc, iid: str, no_cases: bool, note: str = "") -> bool:
    found = doc.item(iid)
    if not found:
        return False
    start, end, level = found
    if no_cases:
        end = next((j for j, lv, _ in doc.headings if start < j < end and lv > level
                    and HEADING_ITEM_RX.match(doc.lines[j])), end)
    print_block(doc, start, end, doc.context(start, level), note)
    return True


def show_question(doc: Doc, qid: str) -> bool:
    for i, line in enumerate(doc.lines):
        m = QUESTION_RX.match(line)
        if m and m.group(1) == qid:
            end = next((j for j in range(i + 1, len(doc.lines))
                        if not doc.lines[j].startswith((" ", "\t")) or not doc.lines[j].strip()), len(doc.lines))
            print_block(doc, i, end, [])
            return True
    return False


def show_index(q, doc: Doc, prefix: str) -> None:
    """One line per item; fields from the parser for the catalog, headings only for a delta."""
    print(f"── {doc.path}" + (f" · {doc.label}" if doc.label else "") + f" · {len(doc.lines)} lines")
    if not doc.label:
        spec = parse_spec(q.root / doc.path, q.language)
        fields = {}
        for r in spec.requirements:
            fields[r.id] = r.kind
        for c in spec.all_cases():
            fields[c.id] = " · ".join(x for x in (c.fields.get("Type", ""), c.priority, c.fields.get("Verification", "")) if x)
        for k in spec.known_defects():
            fields[k.id] = "Known defect" + (f" · {', '.join(k.affects)}" if k.affects else "")
        for p in spec.parameters():
            fields[p.id] = f"default {p.fields.get('Default', '?')} · production {p.fields.get('Production', '?')}"
    else:
        fields = {}
    for i, level, text in doc.headings:
        m = HEADING_ITEM_RX.match(doc.lines[i])
        if m:
            indent = "  " * max(0, level - 3)
            extra = fields.get(m.group(2))
            print(f"{indent}{m.group(2)} · {m.group(3)}" + (f"  [{extra}]" if extra else "") + f"  (line {i + doc.offset + 1})")
        elif level == 2 and SECTION_RX.match(doc.lines[i]):
            size = (doc.end_of(i, 2) - i)
            print(f"§{SECTION_RX.match(doc.lines[i]).group(1)} {text.split('. ', 1)[-1]}  ({size} lines, `{prefix}:{SECTION_RX.match(doc.lines[i]).group(1)}`)")
        elif doc.label and level >= 3:
            print(f"{'  ' * (level - 3)}[{text}]")
    if not doc.label and doc.section("7") is None:
        print(f"§7 Contracts  (generated from the map and the cases, `{prefix}:7`)")
    questions = [QUESTION_RX.match(l) for l in doc.lines]
    questions = [m for m in questions if m]
    if questions:
        print("Open questions: " + ", ".join(f"{m.group(1)} ({m.group(2)})" for m in questions))
    print(f"Next free IDs (specs/, every propose and 0.5.x feature): {' · '.join(next_ids(q, prefix))}")


def show_contracts(q, prefix: str) -> None:
    """Section 7, generated (data model §4.2): the module's entry points of the map and its cases' contracts."""
    entries = [e for e in live_entries(load_yaml(q.map_path, {}) or {})
               if e.get("module") == prefix and e.get("kind") != "entity"]
    print(f"── {prefix}:7 · contracts, generated from specs/_map.yaml and the cases' Contract lines")
    by_repo: dict = {}
    for e in entries:
        by_repo.setdefault(e.get("repo", "?"), []).append(e)
    for repo, es in sorted(by_repo.items()):
        print(f"{repo}:")
        for e in sorted(es, key=lambda x: x.get("id", "")):
            key = e.get("id", "").split(":", 1)[-1]
            reqs = ", ".join(e.get("requirements") or []) or "no requirement"
            calls = f" → {', '.join(e['calls'])}" if e.get("calls") else ""
            print(f"  {key} · {e.get('symbol', '')} · {reqs}{calls}")
    if not entries:
        print("(no entry point of this module in the map)")
    path = q.spec_path(prefix)
    spec = parse_spec(path, q.language) if path.exists() else None
    lines = [(c.id, line) for c in (spec.all_cases() if spec else []) for line in c.contracts]
    if lines:
        print("Cases with a contract:")
        for cid, line in lines:
            print(f"  {cid} · {line}")
    third = sorted({p.split("/")[1] for _, line in lines if (p := contract_path(line) or "").startswith("thirdparty/")})
    for system in third:
        readme = q.root / "contracts" / "thirdparty" / system / "README.md"
        if readme.exists() and "recording: pending" in readme.read_text(encoding="utf-8"):
            print(f"  thirdparty/{system}: recording: pending")
    print()


def show_resulting(q, ref: str, iid: str) -> None:
    """For a modified item, the version the delta leaves: the catalog's patched by it (data model §4.4)."""
    specs = q.specs()
    for m in q.delta(ref).modules.values():
        for it in m.mod_reqs + m.mod_cases + m.mod_decisions + m.mod_defects + m.mod_params:
            if it.id == iid and catalog_item(specs, iid) is not None:
                print(f"── {iid} as the delta leaves it (the catalog's, patched)")
                print("\n".join(render_item(resolved(specs, it), q.language)))
                print()
                return


def show_feature(q, ref: str, fid: str) -> bool:
    """The cases of one feature (`Feature: T03` in the deltas), each as written with its file:line (data model §4.4)."""
    f = q.feature(ref, fid)
    if not f:
        return False
    deps = f", needs {', '.join(f['depends_on'])}" if f.get("depends_on") else ""
    print(f"── {ref}/{fid} {f.get('name', '')} · {f.get('sprint', '')} · {', '.join(f.get('repos') or [])}{deps}")
    print(f.get("description", ""))
    print()
    delta = q.delta(ref)
    items = [it for it in delta.assigned_items() if (it.fields.get("Feature") or "").strip() == fid]
    for it in items:
        doc = delta_doc(q, ref, it.id.split("-", 1)[0])
        if doc:
            show_item(doc, it.id, False)
    print(f"{len(items)} item(s) of {fid}: " + (", ".join(it.id for it in items) or "none"))
    return True


def main() -> int:
    if sys.argv[1:2] == ["--model"]:
        return show_model(sys.argv[2:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", help="the quality repo (the folder with product.yaml)")
    ap.add_argument("ids", nargs="+", help="PREFIX (index), PREFIX:N (section), or item IDs")
    ap.add_argument("--propose", help="read from propose/<ref>/spec-deltas/ first; with a feature ID, only its cases")
    ap.add_argument("--no-cases", action="store_true", help="a requirement without its cases")
    ap.add_argument("-n", "--line-numbers", action="store_true",
                    help="each line of an item or section with its line number in the file (to cite file:line)")
    args = ap.parse_args()
    global LINE_NUMBERS
    LINE_NUMBERS = args.line_numbers
    q = find_quality(args.quality)
    problem = q.format_problem()
    if problem:
        print(f"ERROR    {problem}", file=sys.stderr)
        return 2

    missing = []
    for arg in args.ids:
        if FEATURE_ID_RX.match(arg):
            if not args.propose or not show_feature(q, args.propose, arg):
                missing.append(f"{arg} (a feature needs --propose <ref>, and must be in its propose.yaml)")
            continue
        m_sec, m_item = SECTION_ARG.match(arg), ITEM_ARG.match(arg)
        prefix = (m_sec or m_item).group(1) if (m_sec or m_item) else arg if MODULE_ARG.match(arg) else None
        if prefix is None:
            missing.append(f"{arg} (not an ID, a module prefix or PREFIX:N)")
            continue
        delta = delta_doc(q, args.propose, prefix) if args.propose else None
        catalog = catalog_doc(q, prefix)
        if args.propose and delta is None and catalog is None:
            missing.append(f"{arg} (module {prefix} is neither in the delta nor in the catalog)")
            continue
        if not args.propose and catalog is None:
            missing.append(f"{arg} (no specs/{prefix}.md)")
            continue

        if m_sec and m_sec.group(2) == "7" and not args.propose:
            show_contracts(q, prefix)
            written = catalog.section("7") if catalog else None   # while migrating, the old section is still there
            if written:
                print_block(catalog, written[0], written[1], ["written by hand, removed by migrate_specs.py --finish"])
        elif m_sec:
            doc = catalog if catalog else delta
            found = doc.section(m_sec.group(2)) if doc else None
            if found:
                print_block(doc, found[0], found[1], [])
            elif doc and 1 <= int(m_sec.group(2)) <= len(SPEC_SECTIONS):
                n = int(m_sec.group(2))   # an empty section is left out of the spec (data model §4.2): nothing to show
                print(f"── {doc.path}:{n} · section {n} ({SPEC_SECTIONS[n - 1]}) is not in the spec: it is empty\n")
            else:
                missing.append(arg)
        elif m_item:
            iid = arg
            if m_item.group(2).startswith("Q"):
                ok = any(d and show_question(d, iid) for d in (delta, catalog))
            elif delta and show_item(delta, iid, args.no_cases):
                ok = True
                show_resulting(q, args.propose, iid)
            else:
                note = "not in the delta: catalog version" if args.propose else ""
                ok = bool(catalog) and show_item(catalog, iid, args.no_cases, note)
            if not ok:
                missing.append(arg)
        else:
            doc = delta if args.propose and delta else catalog
            show_index(q, doc, prefix)
            print()

    if missing:
        print("Not found: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
