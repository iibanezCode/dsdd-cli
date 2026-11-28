# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Merge the spec deltas of a delivered release into the catalog (data model §6).

    uv run merge.py <quality repo> <release-id>                  # the closing
    uv run merge.py <quality repo> <release-id> --dry-run        # when preparing: conflicts, and what closing needs
    uv run merge.py <quality repo> <release-id> --force --decided-by <owner> --reason "…"

For each propose of release.yaml, in order, and each of its module deltas (spec-deltas/): new items are added,
modified ones are patched field by field (a known defect turned into a case is replaced whole), removed ones
become one line of section 10; every Evidence gets its sha, and each module gets one History row (format 2,
data model §4.2). Then, if the product has a map, it is extracted again at the recorded commits and the
plans' `### Entry points` give the new entries their module and requirements (R84). Every propose and the
release are marked delivered.

First, the Evidence of every new or modified requirement without one in its delta is taken from the `### Evidence`
blocks of the plans, read at the commit release.yaml records for each repo, and written into the delta, without
repeating a symbol (data model §4.4, R81). It stops if two proposes change the same requirement or case (--dry-run
reports only that, when the release is prepared, R79). It refuses while a finding of the release's proposes is not
reviewed or a new or modified requirement has no Evidence, or more than three lines of it (R78, R81), and while the
delivery rules are not met. --force skips neither of the first
two, nor a KO nobody decided to deliver (record_result --deliver-with-issue): it covers only new work Blocked or
Not run, is the owner's decision (--decided-by, --reason) and is recorded in release.yaml → forced, which the
report shows.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from matrix import compute, problem_items  # noqa: E402
from qlib import (CASE_ID_RX, CONCEPT_RX, DEC_ID_RX, HEADING_ITEM_RX, PARAM_ID_RX, REQ_ID_RX, SPEC_SECTIONS,  # noqa: E402
                  Case, Decision, KnownDefect, Parameter, Requirement, _parse_item_body, apply_patch, closing_check,
                  dump_yaml, find_quality, git, git_show, live_entries, load_yaml, parse_evidence, parse_plan_evidence,
                  plan_entry_points, plan_texts, ref_exists, render_item, section_no, stale_links, table_row, today)

SECTIONS = [f"{n}. {name}" for n, name in enumerate(SPEC_SECTIONS, start=1)]


class Block:
    def __init__(self, item_id: str, lines: list[str]):
        self.id = item_id
        self.lines = lines
        self.cases: list[Block] = []


class SpecDoc:
    """A spec file as blocks, so that untouched text is kept exactly as it was (format 2, data model §4.2)."""

    def __init__(self, text: str):
        self.preamble: list[str] = []
        self.sections: list[dict] = []  # {"heading": str, "intro": [...], "items": [Block]}
        sec, req, cur = None, None, None
        for line in text.splitlines():
            if line.startswith("## "):
                sec = {"heading": line, "intro": [], "items": []}
                self.sections.append(sec)
                req = cur = None
                continue
            m = HEADING_ITEM_RX.match(line)
            if m and sec is not None:
                block = Block(m.group(2), [line])
                if REQ_ID_RX.match(m.group(2)):
                    sec["items"].append(block)
                    req = block
                elif req is not None and m.group(1) == "####" and CASE_ID_RX.match(m.group(2)) \
                        and section_no(sec["heading"][3:]) in (4, 5):
                    req.cases.append(block)
                else:
                    sec["items"].append(block)
                cur = block
                continue
            if cur is not None:
                cur.lines.append(line)
            elif sec is not None:
                sec["intro"].append(line)
            else:
                self.preamble.append(line)

    def section(self, number: int) -> dict:
        for s in self.sections:
            if section_no(s["heading"][3:]) == number:
                return s
        s = {"heading": f"## {SECTIONS[number - 1]}", "intro": [""], "items": []}
        self.sections.append(s)
        self.sections.sort(key=lambda x: section_no(x["heading"][3:]))
        return s

    def find(self, item_id: str):
        """(container list, block, parent requirement or None)."""
        for s in self.sections:
            for b in s["items"]:
                if b.id == item_id:
                    return s["items"], b, None
                for c in b.cases:
                    if c.id == item_id:
                        return b.cases, c, b
        return None, None, None

    def render(self) -> str:
        out = list(self.preamble)
        for s in self.sections:
            body = list(s["intro"]) + [l for b in s["items"] for l in _block_lines(b) + [l2 for c in b.cases for l2 in _block_lines(c)]]
            if not any(l.strip() for l in body):
                continue   # an empty section is left out; the others keep their numbers (§4.2)
            out.append(s["heading"])
            out += s["intro"]
            for b in s["items"]:
                out += _block_lines(b)
                for c in b.cases:
                    out += _block_lines(c)
        text = "\n".join(out)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.rstrip() + "\n"


def _block_lines(b: Block) -> list[str]:
    lines = list(b.lines)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines + [""]


ITEM_CLASSES = {"req": Requirement, "case": Case, "defect": KnownDefect, "decision": Decision, "param": Parameter}


def _kind(block_or_item_id: str, level: str) -> str:
    if REQ_ID_RX.match(block_or_item_id):
        return "req"
    if DEC_ID_RX.match(block_or_item_id):
        return "decision"
    if PARAM_ID_RX.match(block_or_item_id):
        return "param"
    return "defect" if level == "###" else "case"


def item_of(block: Block, language: str):
    """The catalog item a block holds, parsed with the grammar of §4.18."""
    level = block.lines[0].split(" ", 1)[0]
    m = HEADING_ITEM_RX.match(block.lines[0])
    item = ITEM_CLASSES[_kind(block.id, level)](id=block.id, title=m.group(3) if m else block.id)
    _parse_item_body(block.lines[1:], 1, language, item, [], "")
    return item


def _insert_sorted(container: list, block: Block) -> None:
    for i, b in enumerate(container):
        if b.id > block.id:
            container.insert(i, block)
            return
    container.append(block)


def _obsolete(doc: SpecDoc, block: Block, when: str, log: list) -> None:
    """A removed item leaves the body and becomes one line in section 10 (§4.2, §6)."""
    m = HEADING_ITEM_RX.match(block.lines[0])
    title = m.group(3) if m else block.id
    intro = doc.section(10)["intro"]
    while intro and not intro[-1].strip():
        intro.pop()
    intro += ([""] if not intro else []) + [f"- {block.id} · {title} · obsolete {when}", ""]
    log.append(f"{block.id}: obsolete")


def _params_heading(doc: SpecDoc) -> None:
    intro = doc.section(3)["intro"]
    if not any(l.strip() == "### Parameters" for l in intro):
        while intro and not intro[-1].strip():
            intro.pop()
        intro += ["", "### Parameters", ""]


def _concepts(doc: SpecDoc, concepts: list, log: list) -> None:
    """Domain concepts merged by name; `(removed)` deletes one (§4.4)."""
    intro = doc.section(3)["intro"]
    for name, meaning in concepts:
        at = next((i for i, l in enumerate(intro) if (m := CONCEPT_RX.match(l)) and m.group(1).strip() == name), None)
        if meaning.strip() == "(removed)":
            if at is not None:
                del intro[at]
            log.append(f"concept {name}: removed")
            continue
        line = f"- **{name}** — {meaning}"
        if at is not None:
            intro[at] = line
        else:
            stop = next((i for i, l in enumerate(intro) if l.strip() == "### Parameters"), len(intro))
            last = max([i for i, l in enumerate(intro[:stop]) if CONCEPT_RX.match(l)], default=None)
            pos = last + 1 if last is not None else stop
            intro[pos:pos] = [line] if last is not None else ["", line, ""]
        log.append(f"concept {name}: {'modified' if at is not None else 'added'}")


def _history_row(doc: SpecDoc, row: str) -> None:
    sec = doc.section(11)
    intro = sec["intro"]
    if not any(l.startswith("| Date |") for l in intro):
        while intro and not intro[-1].strip():
            intro.pop()
        intro += ["", "| Date | Source | Change | IDs |", "|---|---|---|---|"]
    while intro and not intro[-1].strip():
        intro.pop()
    intro.append(row)


class EvidenceSha:
    """The sha of each Evidence line a delivery writes (§4.18): the commit that wrote its plan's `Implemented on`,
    or, when the line comes from no plan or that commit is not reachable, the recorded commit with the line found
    again by its symbol (and a warning)."""

    def __init__(self, q, rel: dict):
        self.q, self.repos, self.warnings, self.cache = q, rel.get("repos") or {}, [], {}

    def plans(self, ref: str, repo: str) -> list[tuple[str, list]]:
        """[(plan path, its Evidence lines)] of a propose's plans at the repo's recorded commit."""
        key = (ref, repo)
        if key not in self.cache:
            path, commit = self.q.sibling(repo), str((self.repos.get(repo) or {}).get("commit") or "")
            readable = (path / ".git").exists() and ref_exists(path, commit)
            self.cache[key] = [(f, [raw for _, raw in parse_plan_evidence(text)[0]])
                               for _, f, text in (plan_texts(path, ref, commit) if readable else [])]
        return self.cache[key]

    def __call__(self, ref: str, raw: str) -> str:
        ev = parse_evidence(raw)
        if ev is None or ev.sha:
            return raw
        tail = f" · {ev.symbol}" if ev.symbol else ""
        path, commit = self.q.sibling(ev.repo), str((self.repos.get(ev.repo) or {}).get("commit") or "")
        for f, lines in self.plans(ref, ev.repo):
            if any((x := parse_evidence(y)) and x.path == ev.path and (x.symbol == ev.symbol or x.line == ev.line) for y in lines):
                sha = git(path, "log", "-1", "--format=%H", "-S", "**Implemented on**", commit, "--", f, check=False)
                if sha:
                    return f"{ev.repo}@{sha[:7]} {ev.path}:{ev.line}{tail}"
        if not commit:
            self.warnings.append(f"{ev.repo}: no recorded commit for the Evidence `{raw[:60]}`; written without a sha")
            return raw
        line, name = ev.line, re.split(r"[.#:]", ev.symbol)[-1] if ev.symbol else ""
        content = git_show(path, commit, ev.path) if (path / ".git").exists() else None
        if content is not None and name:
            hit = next((n for n, l in enumerate(content.splitlines(), start=1) if re.search(rf"\b{re.escape(name)}\b", l)), None)
            if hit:
                line = hit
        self.warnings.append(f"{ev.repo} {ev.path}: no plan gives this Evidence at its `Implemented on`; written at the "
                             f"recorded commit {commit[:7]}, line {line} found by its symbol")
        return f"{ev.repo}@{commit[:7]} {ev.path}:{line}{tail}"


def _with_sha(item, ref: str, sha: EvidenceSha):
    if getattr(item, "evidence", None):
        item.evidence[:] = [sha(ref, raw) for raw in item.evidence]
        item.fields["Evidence"] = item.evidence[0] if len(item.evidence) == 1 else ""
    return item


def merge_propose(q, rid: str, ref: str, docs: dict, log: list, sha: EvidenceSha) -> None:
    delta = q.delta(ref)
    lang = q.language
    when = f"{rid} ({ref})"
    for prefix, m in delta.modules.items():
        path = q.spec_path(prefix)
        if prefix not in docs:
            if path.exists():
                docs[prefix] = SpecDoc(path.read_text(encoding="utf-8"))
            else:
                name = q.module_name(prefix)
                purpose = "\n".join(m.purpose).strip() or "PENDING: purpose of the module."
                scope = "\n".join(m.scope).strip() or "**Includes:** …\n**Excludes:** …"
                plats = []
                for c in delta.propose_cases():
                    if c.prefix == prefix:
                        plats += [p for p in c.verification if p not in plats]
                head = f"> **Platforms:** {' · '.join(plats)}\n\n" if plats else ""
                docs[prefix] = SpecDoc(f"# {prefix} — {name}\n\n{head}## 1. Purpose\n\n{purpose}\n\n## 2. Scope\n\n{scope}\n")
                log.append(f"{prefix}: new spec file")
        doc = docs[prefix]
        counts = {"new": 0, "modified": 0, "removed": 0}
        touched: list[str] = []

        def put(item, container, kind_sorted=True):
            block = Block(item.id, render_item(item, lang))
            _insert_sorted(container, block) if kind_sorted else container.append(block)
            return block

        for r in m.new_reqs:
            block = put(_with_sha(apply_patch(None, r), ref, sha), doc.section(5 if r.kind == "Non-functional" else 4)["items"])
            for c in r.cases:
                _insert_sorted(block.cases, Block(c.id, render_item(apply_patch(None, c), lang)))
            counts["new"] += 1 + len(r.cases)
            touched += [r.id] + [c.id for c in r.cases]
            log.append(f"{r.id}: added with {len(r.cases)} case(s)")

        for patch in m.mod_reqs + m.mod_decisions + m.mod_params + m.mod_defects:
            container, old, _ = doc.find(patch.id)
            if old is None:
                raise SystemExit(f"ERROR    {ref}: modified {patch.id} is not in specs/{prefix}.md")
            new = _with_sha(apply_patch(item_of(old, lang), patch), ref, sha)
            old.lines = render_item(new, lang)
            counts["modified"] += 1
            touched.append(patch.id)
            log.append(f"{patch.id}: modified")

        for c in m.new_cases + m.mod_cases:
            if not c.requirement:
                raise SystemExit(f"ERROR    {ref}: case {c.id} has no `Requirement:` field")
            container, old, parent = doc.find(c.id)
            _, req, _ = doc.find(c.requirement)
            if req is None:
                raise SystemExit(f"ERROR    case {c.id}: requirement {c.requirement} is not in specs/{prefix}.md")
            if old is None:
                _insert_sorted(req.cases, Block(c.id, render_item(apply_patch(None, c), lang)))
                counts["new"] += 1
                log.append(f"{c.id}: added under {c.requirement}")
            else:
                base = item_of(old, lang)
                old.lines = render_item(apply_patch(base, c), lang)
                if parent is not req:
                    container.remove(old)
                    _insert_sorted(req.cases, old)
                    what = "known defect fixed, now a case" if isinstance(base, KnownDefect) else "modified and moved"
                    log.append(f"{c.id}: {what} under {c.requirement}")
                else:
                    log.append(f"{c.id}: modified")
                counts["modified"] += 1
            touched.append(c.id)

        for k in m.new_defects:
            put(_with_sha(apply_patch(None, k), ref, sha), doc.section(8)["items"])
            counts["new"] += 1
            touched.append(k.id)
            log.append(f"{k.id}: known defect added")
        for d in m.new_decisions:
            put(apply_patch(None, d), doc.section(6)["items"])
            counts["new"] += 1
            touched.append(d.id)
            log.append(f"{d.id}: design decision added")
        if m.new_params:
            _params_heading(doc)
        for p in m.new_params:
            put(apply_patch(None, p), doc.section(3)["items"])
            counts["new"] += 1
            touched.append(p.id)
            log.append(f"{p.id}: parameter added")
        if m.concepts:
            _concepts(doc, m.concepts, log)

        for r in m.removed_reqs:
            container, old, _ = doc.find(r.id)
            if old is None:
                raise SystemExit(f"ERROR    {ref}: removed requirement {r.id} is not in specs/{prefix}.md")
            container.remove(old)
            _obsolete(doc, old, when, log)
            for c in old.cases:
                _obsolete(doc, c, when, log)
                touched.append(c.id)
            counts["removed"] += 1 + len(old.cases)
            touched.append(r.id)
        for item in m.removed_cases + m.removed_decisions + m.removed_params + m.removed_defects:
            container, old, _ = doc.find(item.id)
            if old is None:
                raise SystemExit(f"ERROR    {ref}: removed {item.id} is not in specs/{prefix}.md")
            container.remove(old)
            _obsolete(doc, old, when, log)
            counts["removed"] += 1
            touched.append(item.id)

        change = " · ".join(f"{n} {k}" for k, n in counts.items() if n) or "no change"
        _history_row(doc, table_row(today(), when, change, sorted(set(touched))))


def update_map(q, rid: str, rel: dict, proposes: list) -> list[str]:
    """After the merge (R84): the map extracted again at the recorded commits, and the plans' `### Entry points`
    giving the new and changed entries their module and requirements. An entry still without a module is a
    warning, marked with the release it arrived in."""
    from map import extract   # noqa: E402  (the scripts folder is on the path)
    path = q.map_path
    if not path.exists():
        return []
    at = {name: str((r or {}).get("commit") or "") for name, r in (rel.get("repos") or {}).items()}
    before = {e["id"] for e in (load_yaml(path, {}) or {}).get("entries") or []}
    extract(q, path, at={k: v for k, v in at.items() if v}, quiet=True)
    data = load_yaml(path, {}) or {}
    entries = {e["id"]: e for e in data.get("entries") or []}
    out = []
    for ref in proposes:
        for repo, key, rids in plan_entry_points(q, ref, rel.get("repos") or {}):
            eid = f"{repo}:{key}"
            e = entries.get(eid)
            if e is None:
                e = entries[eid] = {"id": eid, "repo": repo, "source": "plan"}
            e["module"] = rids[0].split("-", 1)[0]
            e["requirements"] = sorted(set(e.get("requirements") or []) | set(rids))
    for e in live_entries({"entries": list(entries.values())}):
        eid = e["id"]
        if eid not in before and not e.get("module"):
            e["arrived"] = rid
            out.append(f"WARNING  specs/_map.yaml: {eid} arrived in {rid} without a module: no plan declared it "
                       "(### Entry points); give it its module and requirements")
    data["entries"] = sorted(entries.values(), key=lambda x: (x.get("repo", ""), x.get("kind", ""), x["id"]))
    dump_yaml(path, data)
    out.append(f"specs/_map.yaml extracted at the recorded commits of {rid}")
    return out


def write_evidence(writes: dict) -> list[str]:
    """Write the Evidence the plans give into the delta, after the requirement's last field line (data model §4.4)."""
    log = []
    for (ref, path, rid), lines in writes.items():
        text = path.read_text(encoding="utf-8").split("\n")
        start = next(i for i, line in enumerate(text) if (m := HEADING_ITEM_RX.match(line)) and m.group(2) == rid)
        end = start + 1
        while end < len(text) and (text[end].startswith("- ") or text[end].startswith("  ")):
            end += 1
        add = ([f"- **Evidence** (internal): {lines[0]}"] if len(lines) == 1
               else ["- **Evidence** (internal):", *(f"  - {x}" for x in lines)])
        text[end:end] = add
        path.write_text("\n".join(text), encoding="utf-8")
        log.append(f"{rid}: Evidence from the plans ({len(lines)} line(s)) written in {path.name}")
    return log


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality")
    ap.add_argument("release")
    ap.add_argument("--dry-run", action="store_true",
                    help="when preparing: report conflicts between proposes and what the closing will need; write nothing")
    ap.add_argument("--strict", action="store_true", help="return failure when a dry run finds closing blockers")
    ap.add_argument("--force", action="store_true",
                    help="the owner closes with new work Blocked or Not run; needs --decided-by and --reason")
    ap.add_argument("--decided-by", help="with --force: the owner who decides")
    ap.add_argument("--reason", help="with --force: why it is delivered anyway")
    ap.add_argument("--no-fetch", action="store_true", help="read the findings without fetching the code repos")
    args = ap.parse_args()
    if args.force and not (args.decided_by and args.reason):
        ap.error("--force needs --decided-by <owner> and --reason \"…\": it is the owner's decision, recorded in release.yaml")
    q = find_quality(args.quality)
    internal = q.product.get("profile") == "internal"
    if internal and not args.dry_run:
        print("ERROR    internal closing requires the isolated release procedure")
        return 2
    rel = q.release(args.release)
    if not rel:
        print(f"ERROR    release/{args.release}/release.yaml not found")
        return 2
    if rel.get("status") == "delivered":
        print(f"ERROR    release {args.release} is already delivered")
        return 2
    proposes = rel.get("proposes") or []

    seen: dict = {}
    conflicts = []
    for ref in proposes:
        if q.propose(ref).get("status") != "closed":
            print(f"ERROR    propose {ref} is not closed")
            return 2
        for item in q.delta(ref).changed_ids():
            if item in seen:
                conflicts.append(f"{item} is changed by both {seen[item]} and {ref}")
            seen[item] = ref
    if conflicts:
        print("ERROR    conflicts between the release's proposes: the owner resolves them by hand before the matrix")
        for c in conflicts:
            print(f"  - {c}")
        return 2

    closing = closing_check(q, rel, not args.no_fetch and not internal)
    blockers, writes = closing.problems, closing.writes
    data = compute(q, args.release)
    items = problem_items(data["checks"])
    for n in closing.notes + stale_links(q, data["runs"]):
        print(f"NOTE     {n}")

    docs: dict = {}
    log: list = []
    sha = EvidenceSha(q, rel)
    for ref in proposes:
        merge_propose(q, args.release, ref, docs, log, sha)

    if args.dry_run:
        print(f"No conflicts between the {len(proposes)} propose(s) of release {args.release}.")
        for line in log:
            print(f"  {line}")
        if writes:
            print(f"Evidence from the plans for {len(writes)} requirement(s): {', '.join(rid for _, _, rid in writes)}")
        pending = blockers + [text for _, text in items]
        if pending:
            print(f"Before closing ({len(pending)}):")
            for p in pending:
                print(f"  - {p}")
        print("Dry run: nothing written.")
        return 2 if pending and (internal or args.strict) else 0

    if blockers:
        print("ERROR    the closing needs every finding reviewed and the Evidence of every requirement (--force does not skip them):")
        for b in blockers:
            print(f"  - {b}")
        return 2
    not_forceable = [text for kind, text in items if kind != "unverified"]
    forceable = [text for kind, text in items if kind == "unverified"]
    if not_forceable or (forceable and not args.force):
        print("ERROR    the delivery rules are not met:")
        for _, text in items:
            print(f"  - {text}")
        if not_forceable:
            print("A KO is delivered only with record_result --deliver-with-issue; a mode not set needs a propose-review.")
        else:
            print("New work Blocked or Not run: run the checks, or the owner decides with --force --decided-by --reason.")
        return 2

    for line in write_evidence(writes):
        print(f"  {line}")
    docs, log = {}, []
    sha = EvidenceSha(q, rel)
    for ref in proposes:
        merge_propose(q, args.release, ref, docs, log, sha)
    for line in log:
        print(f"  {line}")
    for w in sha.warnings:
        print(f"WARNING  {w}")
    for prefix, doc in docs.items():
        q.spec_path(prefix).parent.mkdir(parents=True, exist_ok=True)
        q.spec_path(prefix).write_text(doc.render(), encoding="utf-8")
    product = (q.root / "product.yaml").read_text(encoding="utf-8")
    if not re.search(r"^spec_format:", product, re.M):   # a new product's catalog is born in format 2
        (q.root / "product.yaml").write_text(product.rstrip("\n") + "\nspec_format: 2\n", encoding="utf-8")
    for line in update_map(q, args.release, rel, proposes):
        print(line)
    for ref in proposes:
        path = q.propose_dir(ref) / "propose.yaml"
        fy = load_yaml(path, {})
        fy["status"] = "delivered"
        fy["delivered"] = {"date": today(), "release": args.release}
        dump_yaml(path, fy)
    path = q.release_dir(args.release) / "release.yaml"
    if args.force and forceable:
        rel["forced"] = {"decided_by": args.decided_by, "reason": args.reason, "date": today(), "checks": forceable}
        print(f"Forced by {args.decided_by}: {len(forceable)} check(s) recorded in release.yaml → forced")
    rel["status"] = "delivered"
    rel["delivered_on"] = today()
    dump_yaml(path, rel)
    print(f"Merged {len(proposes)} propose(s) into specs/; release {args.release} delivered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
