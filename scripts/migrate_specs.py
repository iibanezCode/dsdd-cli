# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Take a product's specs from format 1 to format 2 (data model §4.2, R82, R88).

    uv run migrate_specs.py <quality repo> [--team-language es|en] [--rebase <repo>@<old>=<new> …] [--dry-run]
    uv run migrate_specs.py <quality repo> --finish <PREFIX> [--domain <file>] [--dry-run]

The mechanical pass runs once, on every module of the product, and leaves the decisions to the owner:
  - each item's `History` becomes a row of the module's History table (section 11), grouped by date
    and source; the notes of `modified` entries stay as rows;
  - every `Evidence` gets the sha of its reference commit: the `Baseline` line of its date for current
    behaviour, the release's `release.yaml` for `<release-id>: …`; the `Baseline` lines go. Every such commit
    must be in the code repo cloned next to the quality repo: one that is not (a squash merge left it
    unreachable) is an error with up to three candidates, the squash merges since then that have every path;
    `--rebase <repo>@<old>=<new>` writes the new one, each line found again by its symbol, and a History row;
  - known defects become the compact list of section 8 (`Today`, `Expected`, `Evidence`, `Affects`);
  - `Status`, `Priority: Normal` and `Kind` go; obsolete items become one line in section 10;
  - the rows of the parameters table become `<PREFIX>-P<NN>` items under `### Parameters`;
  - open questions answered before the migration (removed from the spec, per `git log`) keep their IDs
    in a History row;
  - `product.yaml` gets `spec_format: 2`, `spec_migration: in_progress` and `team_language`.
`Detail`, the prose of section 3 and section 7 are left as they are: the reviewer agent reads them.
It lists what the owner decides: the loose cases and the known defects without a requirement of the
old section 8, the known defects with more than three `Evidence` and the cases with Evidence of their own
(format 2 keeps it on the requirement). The continued entries of a `History` (indented lines below it)
are rows of section 11 too.

`--finish <PREFIX>`, once the owner's decisions are written in the module: removes `Detail`, writes
section 3 as concepts (the lines of `--domain`, one `- **<Name>** — <meaning>` each) and removes
section 7 (a module with no requirement yet needs no `--domain`: its section 3 prose goes). It refuses
while the module has a loose case, a known defect without `Affects` or a case
with Evidence of its own. The items added since the commit of the mechanical pass (rules rescued from
`Detail` as cases or parameters, here or by another module's decisions; committed or not) get one
History row `owner · migration: rules from Detail`. The last module finished
removes `spec_migration` from `product.yaml`.

This script carries its own reader of format 1: the rest of the plugin reads only format 2.
It never commits: the `specs` skill commits once after the mechanical pass and once per module.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import (GWT_LABELS, SUBITEM_RX, case_sentence, find_quality, git, git_ok, git_show,  # noqa: E402
                  table_cells, table_row, today)

# --------------------------------------------------------------------------- format 1 (frozen)

V1_ITEM_RX = re.compile(r"^(#{3,4})\s+([A-Z][A-Z0-9]*-(?:R\d{2}|D\d{2}|\d{3}))\s+·\s+(.+?)\s*$")
V1_BASELINE_RX = re.compile(r"^>\s*\*\*Baseline\s+(\d{4}-\d{2}-\d{2}):\*\*\s*(.+)$")
V1_LABEL_RX = re.compile(r"^-\s+\*\*(.+?)(?::\*\*|\*\*\s*(?:\(internal\))?:?)\s*(.*)$")
PLAIN_INTERNAL_RX = re.compile(r"^(\s*)-\s+\*\*(Evidence|Verification points|Contract):\*\*", re.M)  # format 1 spelling
HISTORY_ENTRY_RX = re.compile(
    r"^(?:(\d{8}):\s*)?(added|modified|obsolete|re-verified)\s*\(([^)]*)\)(?::\s*(.*))?$", re.S)
HISTORY_SPLIT_RX = re.compile(r"\s*(?:;|\s·\s)\s*(?=(?:\d{8}:\s*)?(?:added|modified|obsolete|re-verified)\b)")
PARAM_HEADER = "| Parameter | Where | Default | Production | Affects |"
SECTION_NAMES_V2 = {1: "Purpose", 2: "Scope", 3: "Domain", 4: "Functional requirements",
                    5: "Non-functional requirements", 6: "Design decisions", 7: "Contracts",
                    8: "Known defects", 9: "Open questions", 10: "Obsolete", 11: "History"}


@dataclass
class Item:
    id: str
    title: str
    level: int
    lines: list                                   # raw lines, heading first
    section: int
    requirement: str | None = None
    fields: dict = field(default_factory=dict)    # label → first-line value
    lists: dict = field(default_factory=dict)     # label → sub-items
    gwt: dict = field(default_factory=dict)

    @property
    def kind(self) -> str:
        if re.search(r"-R\d{2}$", self.id):
            return "requirement"
        if re.search(r"-D\d{2}$", self.id):
            return "decision"
        return "case"

    @property
    def obsolete(self) -> bool:
        return self.fields.get("Status", "Active").strip() == "Obsolete"

    @property
    def known_defect(self) -> bool:
        return self.fields.get("Type", "").strip() == "Known defect"

    def history(self) -> str:
        """The whole History: its first line and the entries continued on indented lines below it."""
        return "; ".join([self.fields.get("History", "").strip()] + self.lists.get("History", [])).strip("; ")

    def evidence(self) -> list[str]:
        first = self.fields.get("Evidence", "").strip()
        return ([first] if first else []) + self.lists.get("Evidence", [])


@dataclass
class Section:
    no: int
    name: str
    text: list = field(default_factory=list)      # lines that are not items (before the first one)
    items: list = field(default_factory=list)


@dataclass
class SpecV1:
    title: str
    header: list                                  # quote lines of the header, Baseline excluded
    baselines: dict                               # date → {repo: sha}
    sections: dict                                # number → Section


def _fill(item: Item, gwt_labels) -> None:
    current = None
    for line in item.lines[1:]:
        if not line.strip():
            current = None
            continue
        sub = SUBITEM_RX.match(line)
        if sub and current:
            item.lists.setdefault(current, []).append(sub.group(1).strip())
            continue
        m = V1_LABEL_RX.match(line)
        if m and m.group(1).strip() not in gwt_labels:
            label = m.group(1).strip()
            item.fields[label] = m.group(2).strip()
            current = label
            continue
        g = re.match(r"^-\s+\*\*(\w+)\*\*\s+(.*)$", line)
        if g and g.group(1) in gwt_labels:
            item.gwt[g.group(1)] = g.group(2).strip()
        current = None


def parse_v1(text: str, language: str) -> SpecV1:
    lines = text.splitlines()
    gwt_labels = GWT_LABELS.get(language, GWT_LABELS["en"])
    title = next((l for l in lines if l.startswith("# ")), "")
    header, baselines, sections = [], {}, {}
    i = 0
    while i < len(lines) and not lines[i].startswith("## "):
        m = V1_BASELINE_RX.match(lines[i])
        if m:
            baselines[m.group(1)] = {p.strip().split("@", 1)[0].strip(): p.strip().split("@", 1)[1].strip()
                                     for p in m.group(2).split("·") if "@" in p}
        elif lines[i].startswith(">"):
            header.append(lines[i])
        i += 1
    section, req = None, None
    while i < len(lines):
        line = lines[i]
        if line.startswith("## "):
            head = line[3:].strip()
            no = int(head.split(".", 1)[0]) if head.split(".", 1)[0].isdigit() else 0
            section = Section(no=no, name=head.split(".", 1)[-1].strip())
            sections[no] = section
            req = None
            i += 1
            continue
        m = V1_ITEM_RX.match(line)
        if m and section is not None:
            j = i + 1
            while j < len(lines) and not lines[j].startswith("#"):
                j += 1
            item = Item(id=m.group(2), title=m.group(3), level=len(m.group(1)), lines=lines[i:j], section=section.no)
            _fill(item, gwt_labels)
            if item.kind == "requirement":
                req = item.id
            elif item.kind == "case" and section.no in (4, 5) and req:
                item.requirement = req
            section.items.append(item)
            i = j
            continue
        if section is not None:
            if section.items:
                section.items[-1].lines.append(line)   # a sub-heading or text after an item stays with it
            else:
                section.text.append(line)
        i += 1
    return SpecV1(title=title, header=header, baselines=baselines, sections=sections)


def history_entries(value: str) -> list[dict]:
    out = []
    for part in [p.strip() for p in HISTORY_SPLIT_RX.split(value or "") if p.strip()]:
        m = HISTORY_ENTRY_RX.match(part)
        if not m:
            out.append({"raw": part})
            continue
        rid, verb, src, note = m.group(1), m.group(2), m.group(3).strip(), (m.group(4) or "").strip()
        date = re.search(r"\d{4}-\d{2}-\d{2}", src)
        out.append({"release": rid, "verb": verb, "source": src, "note": note,
                    "date": date.group(0) if date else (f"{rid[:4]}-{rid[4:6]}-{rid[6:]}" if rid else ""),
                    "outside": "outside the process" in src})
    return out


PROSE_RX = re.compile(r"^(?!#{1,4} |-\s|\s+-\s|>|\|)\S")   # a line of text: not a heading, field, sub-item, quote or table


def take_prose(item: Item) -> list[str]:
    """The paragraphs after an item's fields (a non-functional checklist after the last case of section 8, say):
    removed from the item and returned, so that they are neither glued to it nor lost with it."""
    for k in range(2, len(item.lines)):
        if not item.lines[k - 1].strip() and PROSE_RX.match(item.lines[k]):
            prose = item.lines[k:]
            item.lines = item.lines[:k]
            while prose and not prose[-1].strip():
                prose = prose[:-1]
            return prose
    return []


# --------------------------------------------------------------------------- the mechanical pass

@dataclass
class Notes:
    """What a module's migration leaves for the owner, and what it did."""
    rows: int = 0
    evidence: int = 0
    defects: int = 0
    params: int = 0
    obsolete: int = 0
    answered: list = field(default_factory=list)
    loose: list = field(default_factory=list)
    no_affects: list = field(default_factory=list)
    many_evidence: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    internal: int = 0                             # `- **Contract:**` lines written as `- **Contract** (internal):`
    prose8: list = field(default_factory=list)          # paragraphs of the old section 8 (non-functional checklists…)
    ask_client: list = field(default_factory=list)      # parameters whose production value is asked to the client
    case_evidence: list = field(default_factory=list)   # cases with Evidence of their own: format 2 keeps it on the requirement


def internal_labels(text: str) -> tuple[str, int]:
    """Format 1 wrote `Contract` (and at times `Evidence`, `Verification points`) as a plain field; format 2 as internal."""
    return PLAIN_INTERNAL_RX.subn(r"\1- **\2** (internal):", text)


def reference_commits(item: Item, spec: SpecV1, releases: dict) -> tuple[dict, str]:
    """The commits an item's Evidence refers to, and why not. They come from the last entry of its History that
    read the code: a release, or a date with a `Baseline` line. A later entry on a date with no `Baseline` (an
    owner's decision written in a continued line, say) did not read the code again, so it is passed over."""
    entries = [e for e in history_entries(item.history()) if "verb" in e]
    if not entries:
        return {}, "no History to date its Evidence"
    for e in reversed(entries):
        if e["release"]:
            commits = releases.get(e["release"])
            if commits is None:
                return {}, f"release/{e['release']}/release.yaml not found"
            return commits, ""
        if e["date"] in spec.baselines:
            return spec.baselines[e["date"]], ""
    return {}, f"no Baseline line for {entries[-1]['date']}"


@dataclass
class Commits:
    """The commits the Evidence gets (data model §4.18): which repo and paths each one serves, the commits re-based
    with --rebase (a Baseline commit a squash merge left unreachable) and what moving the lines found."""
    q: object = None
    rebase: dict = field(default_factory=dict)      # (repo, old sha prefix) → new full sha
    rebased: set = field(default_factory=set)       # (repo, new full sha)
    used: dict = field(default_factory=dict)        # (repo, sha) → {"paths": set, "dates": set, "modules": set}
    moved: int = 0                                  # Evidence lines whose line number the symbol moved
    problems: list = field(default_factory=list)

    def new_sha(self, repo: str, sha: str) -> str:
        for (r, old), new in self.rebase.items():
            if r == repo and (sha.startswith(old) or old.startswith(sha)):
                return new
        return sha

    def relocate(self, repo: str, sha: str, rest: str, where: str) -> str:
        """`<path>:<line> · <symbol>` at a re-based commit: the line found again by its symbol (as merge.py does)."""
        m = re.match(r"^(\S+?):(\d+)(.*)$", rest)
        if not m:
            return rest
        path, line, tail = m.group(1), int(m.group(2)), m.group(3)
        content = git_show(self.q.sibling(repo), sha, path)
        if content is None:
            self.problems.append(f"{where}: `{repo} {path}` is not at {sha[:7]}: write its path by hand in the old spec")
            return rest
        sym = re.match(r"^\s*·\s*([^\s(]+)", tail)
        name = re.split(r"[.#:]", sym.group(1))[-1] if sym else ""
        if name:
            hits = [n for n, l in enumerate(content.splitlines(), start=1) if re.search(rf"\b{re.escape(name)}\b", l)]
            defs = [n for n in hits if DEFINITION_RX.search(content.splitlines()[n - 1])]
            hits = defs or hits      # where the symbol is declared, not where it is called
            if hits and line not in hits:
                line = min(hits, key=lambda n: abs(n - line))
                self.moved += 1
        return f"{path}:{line}{tail}"


DEFINITION_RX = re.compile(r"\b(fun|func|def|class|interface|struct|enum|object|protocol|function|val|var|let|const|"
                           r"public|private|protected|internal|static|export)\b")
COMMITS = Commits()


def with_sha(value: str, commits: dict, where: str = "", module: str = "") -> str | None:
    m = re.match(r"^(`?)([^\s`@]+)\s+(\S+?:\d+.*)$", value.strip())
    if not m or m.group(2) not in commits:
        return None
    repo, sha, rest = m.group(2), commits[m.group(2)], m.group(3)
    if (repo, sha) in COMMITS.rebased:
        rest = COMMITS.relocate(repo, sha, rest, where)
    use = COMMITS.used.setdefault((repo, sha), {"paths": set(), "dates": set(), "modules": set()})
    use["paths"].add(rest.split(":", 1)[0])
    use["modules"].add(module or where.split(":", 1)[0])
    return f"{m.group(1)}{repo}@{sha[:7]} {rest}"


def clean_lines(item: Item, commits: dict, notes: Notes, where: str) -> list[str]:
    """The item's lines without Kind, Status, Priority: Normal and History, its Evidence with sha."""
    out, in_evidence, dropped = [], False, False
    if item.kind == "case" and item.evidence():
        notes.case_evidence.append(item.id)
    for line in item.lines:
        m = V1_LABEL_RX.match(line)
        if m:
            label, value = m.group(1).strip(), m.group(2).strip()
            in_evidence = label == "Evidence"
            dropped = label in ("Kind", "Status", "History") or (label == "Priority" and value == "Normal")
            if dropped:
                continue
            if in_evidence and value:
                new = with_sha(value, commits, f"{where}: {item.id}", where)
                if new is None:
                    notes.errors.append(f"{where}: {item.id}: Evidence `{value[:60]}` has no commit to write")
                else:
                    line = line[: len(line) - len(value)] + new
                    notes.evidence += 1
            out.append(line)
            continue
        sub = SUBITEM_RX.match(line)
        if sub and dropped:          # the continued entries of History go with it (they are rows of section 11)
            continue
        if sub and in_evidence:
            new = with_sha(sub.group(1), commits, f"{where}: {item.id}", where)
            if new is None:
                notes.errors.append(f"{where}: {item.id}: Evidence `{sub.group(1)[:60]}` has no commit to write")
            else:
                line = line[: len(line) - len(sub.group(1))] + new
                notes.evidence += 1
            out.append(line)
            continue
        if not sub:
            in_evidence = dropped = False
        out.append(line)
    return out


def defect_lines(item: Item, commits: dict, notes: Notes, language: str, where: str) -> list[str]:
    evidence = []
    for value in item.evidence():
        new = with_sha(value, commits, f"{where}: {item.id}", where)
        if new is None:
            notes.errors.append(f"{where}: {item.id}: Evidence `{value[:60]}` has no commit to write")
            new = value
        else:
            notes.evidence += 1
        evidence.append(new)
    out = [f"### {item.id} · {item.title}", f"- **Today:** {case_sentence(item, language)}"]
    if item.fields.get("Expected"):
        out.append(f"- **Expected:** {item.fields['Expected']}")
    if len(evidence) == 1:
        out.append(f"- **Evidence** (internal): {evidence[0]}")
    elif evidence:
        out += ["- **Evidence** (internal):"] + [f"  - {e}" for e in evidence]
    if item.requirement:
        out.append(f"- **Affects:** {item.requirement}")
    else:
        notes.no_affects.append(item.id)
    if len(evidence) > 3:
        notes.many_evidence.append(item.id)
    return out + [""]


def domain_and_params(prefix: str, text: list[str], notes: Notes) -> tuple[list[str], list[str]]:
    """Section 3 without its parameters table (and the title just above it), and the parameter items."""
    lines, params, i = list(text), [], 0
    while i < len(lines):
        if lines[i].strip().startswith(PARAM_HEADER):
            start, j = i, i + 2
            while j < len(lines) and lines[j].startswith("|"):
                cells = table_cells(lines[j])
                if len(cells) == 5:
                    notes.params += 1
                    params += [f"#### {prefix}-P{notes.params:02d} · {cells[0]}", f"- **Where:** {cells[1]}",
                               f"- **Default:** {cells[2]}", f"- **Production:** {cells[3]}",
                               f"- **Affects:** {cells[4]}", ""]
                else:
                    notes.errors.append(f"{prefix}: parameters table row with {len(cells)} cells: {lines[j][:60]}")
                j += 1
            k = start - 1
            while k >= 0 and not lines[k].strip():
                k -= 1
            if k >= 0 and re.fullmatch(r"\*\*[^*]+\*\*", lines[k].strip()):
                start = k
            del lines[start:j]
            i = start
            continue
        i += 1
    return lines, params


def answered_before(q, prefix: str, current: str) -> list[str]:
    """Question IDs that git says were in the spec once and are not now (answered before the migration)."""
    if not git_ok(q.root, "rev-parse", "--git-dir"):
        return []
    log = git(q.root, "log", "-p", "--format=", "--", f"specs/{prefix}.md", check=False)
    seen = set(re.findall(rf"^[-+]- \*\*({prefix}-Q\d{{2}})\*\*", log, re.M))
    now = set(re.findall(rf"\*\*({prefix}-Q\d{{2}})\*\*", current))
    return sorted(seen - now)


def history_rows(items: list[Item]) -> list[tuple]:
    """(date, source, change, ids) rows from the History of every item, in the order they happened."""
    plain, notes, releases = {}, {}, {}
    for item in items:
        for e in history_entries(item.history()):
            if "verb" not in e:
                notes.setdefault((today(), "owner", f"history not understood: {e['raw'][:80]}"), []).append(item.id)
                continue
            if e["release"]:
                ref = e["source"]
                bucket = releases.setdefault((e["date"], f"{e['release']} ({ref})"), {"ids": [], "verbs": {}})
                bucket["ids"].append(item.id)
                bucket["verbs"][e["verb"]] = bucket["verbs"].get(e["verb"], 0) + 1
                continue
            if e["verb"] == "added" and not e["note"]:
                plain.setdefault(e["date"], True)
                continue
            source = "sync" if e["verb"] == "re-verified" or e["outside"] else "current behaviour"
            change = e["verb"] + (" outside the process" if e["outside"] else "") + (f": {e['note']}" if e["note"] else "")
            notes.setdefault((e["date"], source, change), []).append(item.id)
    rows = [(d, "current behaviour", "added", "*") for d in plain]
    rows += [(d, s, c, sorted(set(ids))) for (d, s, c), ids in notes.items()]
    for (d, s), b in releases.items():
        change = " · ".join(f"{n} {verb}" for verb, n in b["verbs"].items())
        rows.append((d, s, change, sorted(set(b["ids"]))))
    return sorted(rows, key=lambda r: r[0])


def migrate_module(q, prefix: str, text: str, releases: dict, language: str) -> tuple[str, Notes]:
    spec = parse_v1(text, language)
    notes = Notes()
    rebased = []
    for date, repos in spec.baselines.items():
        for repo, sha in list(repos.items()):
            new = COMMITS.new_sha(repo, sha)
            if new != sha:
                repos[repo] = new
                if (repo, sha[:7], new) not in rebased:
                    rebased.append((repo, sha[:7], new))
            COMMITS.used.setdefault((repo, repos[repo]), {"paths": set(), "dates": set(), "modules": set()})["dates"].add(date)
    secs = spec.sections
    out_sections: dict[int, list[str]] = {}
    all_items = [it for s in secs.values() for it in s.items]

    def commits_of(item):
        commits, why = reference_commits(item, spec, releases)
        if why and item.evidence():
            notes.errors.append(f"{prefix}: {item.id}: {why}")
        return commits

    for no in (1, 2, 9):
        if no in secs:
            out_sections[no] = secs[no].text
    if 3 in secs:
        text3, params = domain_and_params(prefix, secs[3].text, notes)
        notes.ask_client = [l.split(" · ", 1)[0].removeprefix("#### ") for k, l in enumerate(params)
                            if l.startswith("#### ") and params[k + 3].startswith("- **Production:** Ask: client")
                            and not re.search(r"-Q\d{2}", params[k + 3])]
        while text3 and not text3[-1].strip():
            text3 = text3[:-1]
        out_sections[3] = text3 + ((["", "### Parameters", ""] + params) if params else [])
    if 7 in secs:
        out_sections[7] = secs[7].text

    obsolete, defects, loose = [], [], []
    for no in (4, 5, 6):
        if no not in secs:
            continue
        body = list(secs[no].text)
        for item in secs[no].items:
            if item.obsolete:
                obsolete.append(item)
                body += [""] + take_prose(item)      # text after an item that leaves the section stays in it
            elif item.kind == "case" and item.known_defect:
                defects.append(item)
                body += [""] + take_prose(item)
            else:
                body += clean_lines(item, commits_of(item), notes, prefix)
        out_sections[no] = body
    prose8 = []
    if 8 in secs:
        prose8 = [l for l in secs[8].text if l.strip()] and secs[8].text
        for item in secs[8].items:
            prose8 = prose8 + ([""] if prose8 else []) + take_prose(item)
        for item in secs[8].items:
            if item.obsolete:
                obsolete.append(item)
            elif item.known_defect:
                defects.append(item)
            else:
                loose.append(item)
    while prose8 and not prose8[0].strip():
        prose8 = prose8[1:]
    while prose8 and not prose8[-1].strip():
        prose8 = prose8[:-1]
    # the prose of the old section 8 is kept for the reviewer and the owner: --finish refuses while it is there
    notes.prose8 = [l.strip()[:70] for l in prose8 if PROSE_RX.match(l)]
    body8 = (prose8 + [""]) if prose8 else []
    for item in sorted(defects, key=lambda x: x.id):
        notes.defects += 1
        body8 += defect_lines(item, commits_of(item), notes, language, prefix)
    for item in loose:
        notes.loose.append(item.id)
        body8 += clean_lines(item, commits_of(item), notes, prefix)
    out_sections[8] = body8

    lines10 = []
    for item in sorted(obsolete, key=lambda x: x.id):
        notes.obsolete += 1
        last = [e for e in history_entries(item.history()) if e.get("verb") == "obsolete"]
        when = (f"{last[-1]['release']} ({last[-1]['source']})" if last and last[-1]["release"]
                else (last[-1]["date"] if last else "before the migration"))
        lines10.append(f"- {item.id} · {item.title} · obsolete {when}")
    out_sections[10] = lines10

    rows = history_rows(all_items)
    notes.answered = answered_before(q, prefix, text)
    if notes.answered:
        rows.append((today(), "owner", "answered before the migration", notes.answered))
    for repo, old, new in rebased:   # the Evidence points to another commit than the spec said: the owner decided it
        if prefix in COMMITS.used.get((repo, new), {}).get("modules", ()):
            rows.append((today(), "owner", f"migration: Evidence re-based from {repo}@{old} to {repo}@{new[:7]} (commit gone)", "*"))
    rows.append((today(), "owner", "migrated to format 2", "*"))
    rows.sort(key=lambda r: r[0])
    notes.rows = len(rows)
    out_sections[11] = ["| Date | Source | Change | IDs |", "|---|---|---|---|"] + [table_row(*r) for r in rows]

    header = [h for h in spec.header if h.startswith("> **Platforms:**")]
    if not header:
        plats = []
        for item in all_items:
            for part in item.fields.get("Verification", "").split("·"):
                p = part.split(":", 1)[0].strip()
                if p and p not in plats:
                    plats.append(p)
        header = [f"> **Platforms:** {' · '.join(plats)}"] if plats else []
        if not plats:
            notes.errors.append(f"{prefix}: no `Platforms` header and no case to take them from: write it by hand")
    header += [h for h in spec.header if not h.startswith("> **Platforms:**")]

    out = [spec.title, ""] + header
    for no in range(1, 12):
        content = out_sections.get(no, [])
        while content and not content[-1].strip():
            content = content[:-1]
        while content and not content[0].strip():
            content = content[1:]
        if not any(l.strip() for l in content):
            continue
        out += ["", f"## {no}. {SECTION_NAMES_V2[no]}", ""] + content
    text, notes.internal = internal_labels("\n".join(out).rstrip() + "\n")
    return text, notes


# --------------------------------------------------------------------------- product.yaml (by text)

def set_product_keys(text: str, team_language: str | None, migrating: bool) -> tuple[str, str]:
    """product.yaml with team_language, spec_format and spec_migration, keeping its comments; or an error."""
    lines = text.splitlines()
    keys = {l.split(":", 1)[0]: n for n, l in enumerate(lines) if re.match(r"^[a-z_]+:", l)}
    if "team_language" not in keys:
        if "plan_language" in keys:
            n = keys["plan_language"]
            lines[n] = "team_language:" + lines[n].split(":", 1)[1]
        elif team_language:
            at = keys.get("language", len(lines) - 1)
            lines.insert(at + 1, f"team_language: {team_language}")
        else:
            return text, "product.yaml has no `team_language`: pass --team-language es|en (the language of what only the team reads)"
    keys = {l.split(":", 1)[0]: n for n, l in enumerate(lines) if re.match(r"^[a-z_]+:", l)}
    lines = [l for n, l in enumerate(lines) if n not in (keys.get("spec_format"), keys.get("spec_migration"))]
    at = next(n for n, l in enumerate(lines) if l.startswith("team_language:"))
    lines[at + 1:at + 1] = ["spec_format: 2"] + (["spec_migration: in_progress"] if migrating else [])
    return "\n".join(lines) + "\n", ""


def mechanical(q, args) -> int:
    product = q.product
    if str(product.get("spec_format", "")) == "2":
        print("ERROR    the specs are already in format 2; for one module use --finish <PREFIX>")
        return 1
    COMMITS.q = q
    for spec_ in args.rebase or []:
        m = re.match(r"^([^@\s]+)@([0-9a-f]{7,40})=([0-9a-f]{7,40})$", spec_.strip())
        if not m:
            print(f"ERROR    --rebase `{spec_}`: write it `<repo>@<old sha>=<new sha>`")
            return 1
        repo, old, new = m.groups()
        path = q.sibling(repo)
        full = git(path, "rev-parse", "--verify", "--quiet", f"{new}^{{commit}}", check=False).strip() if (path / ".git").exists() else ""
        if not full:
            print(f"ERROR    --rebase `{spec_}`: {new} is not a commit of {repo} (cloned next to the quality repo?)")
            return 1
        COMMITS.rebase[(repo, old)] = full
        COMMITS.rebased.add((repo, full))
    releases = {}
    for rid in q.release_ids():
        rel = q.release(rid)
        releases[rid] = {name: COMMITS.new_sha(name, str((r or {}).get("commit") or ""))
                         for name, r in (rel.get("repos") or {}).items()}
    language = q.language
    new_product, err = set_product_keys((q.root / "product.yaml").read_text(encoding="utf-8"), args.team_language, True)
    if err and not args.dry_run:
        print(f"ERROR    {err}")
        return 1
    if err:   # the dry run writes nothing: it says what the real pass will need and goes on
        print(f"WARNING  {err} (needed by the real pass, not by --dry-run)\n")
    results, failed = {}, False
    for prefix in q.prefixes:
        path = q.spec_path(prefix)
        if not path.exists():
            continue
        text, notes = migrate_module(q, prefix, path.read_text(encoding="utf-8"), releases, language)
        results[prefix] = (path, text, notes)
        failed |= bool(notes.errors)
    gone, unchecked = lost_commits(q)
    failed |= bool(gone) or bool(COMMITS.problems)
    for prefix, (path, _text, n) in results.items():
        print(f"{prefix}: {n.rows} History row(s) · {n.evidence} Evidence with sha · {n.defects} known defect(s) · "
              f"{n.params} parameter(s) · {n.obsolete} obsolete"
              + (f" · {n.internal} line(s) made internal" if n.internal else "") + (f" · questions answered before: {', '.join(n.answered)}" if n.answered else ""))
        for e in n.errors:
            print(f"ERROR    {e}")
    for repo in unchecked:
        print(f"WARNING  {repo} is not cloned next to the quality repo: its commits in the Evidence are not checked")
    for (repo, sha), use, candidates in gone:
        print(f"ERROR    {repo}@{sha[:7]} (Baseline {', '.join(sorted(use['dates'])) or '?'} of "
              f"{', '.join(sorted(use['modules']))}; {len(use['paths'])} path(s) in the Evidence) is not in the clone. "
              f"`git fetch` first; if a squash merge left it unreachable, re-base it: --rebase {repo}@{sha[:7]}=<commit>")
        for c in candidates:
            print(f"           candidate: {c}")
        if not candidates:
            print("           no squash merge since then has every path: look for the commit by hand")
    for p in dict.fromkeys(COMMITS.problems):
        print(f"ERROR    {p}")
    if COMMITS.rebase:
        print(f"Re-based: {', '.join(f'{r}@{o[:7]} → {n[:7]}' for (r, o), n in COMMITS.rebase.items())} · "
              f"{COMMITS.moved} Evidence line(s) moved to their symbol")
    owner = [(p, n) for p, (_, _, n) in results.items()
             if n.loose or n.no_affects or n.many_evidence or n.case_evidence or n.prose8 or n.ask_client]
    no_spec = [p for p in q.prefixes if p not in results]
    if owner or no_spec:
        print("\nFor the owner, before `--finish`:")
    if no_spec:
        print(f"  module(s) of product.yaml with no spec, which this migration does not cover (their spec is "
              f"written in format 2 when drafted): {', '.join(no_spec)}")
    if owner:
        for prefix, n in owner:
            if n.loose:
                print(f"  {prefix}: loose case(s) of the old section 8, to give a requirement: {', '.join(n.loose)}")
            if n.no_affects:
                print(f"  {prefix}: known defect(s) without a requirement (`Affects`): {', '.join(n.no_affects)}")
            if n.many_evidence:
                print(f"  {prefix}: known defect(s) with more than three `Evidence`: {', '.join(n.many_evidence)}")
            if n.prose8:
                print(f"  {prefix}: text of the old section 8, for the reviewer (its rules that no requirement of section 5 "
                      f"says are rescued) and then deleted: " + " · ".join(f"«{x}…»" for x in n.prose8))
            if n.ask_client:
                print(f"  {prefix}: parameter(s) whose production value goes to the client's questionnaire "
                      f"(`Ask: client`; `Ask: owner` if the team decides it): {', '.join(n.ask_client)}")
            if n.case_evidence:
                print(f"  {prefix}: case(s) with Evidence of their own, to move to the requirement (one to three) "
                      f"or drop: {', '.join(n.case_evidence)}")
    if failed:
        print("\nNothing written: fix the errors above first.")
        return 1
    if args.dry_run:
        print("\n--dry-run: nothing written.")
        return 0
    for path, text, _ in results.values():
        path.write_text(text, encoding="utf-8")
    (q.root / "product.yaml").write_text(new_product, encoding="utf-8")
    print(f"\nWritten: {len(results)} spec(s) and product.yaml (spec_format: 2, spec_migration: in_progress). "
          "Next: the reviewer agent per module, the owner's decisions, then --finish <PREFIX>.")
    return 0


MERGE_SUBJECT_RX = re.compile(r"^(Merged in |Fusionada en |Merge pull request |Merge branch |Squashed )|\(#\d+\)$")


def lost_commits(q) -> tuple[list, list]:
    """The commits the Evidence would get that the clones do not have, each with up to three candidates: the squash
    merges (one parent, a merge subject) since its Baseline date that have every path its Evidence cites."""
    gone, unchecked, logs = [], [], {}
    for (repo, sha), use in sorted(COMMITS.used.items()):
        path = q.sibling(repo)
        if not (path / ".git").exists():
            if repo not in unchecked:
                unchecked.append(repo)
            continue
        if not use["paths"] or git_ok(path, "cat-file", "-e", f"{sha}^{{commit}}"):
            continue
        if repo not in logs:
            logs[repo] = [l.split("\t", 3) for l in git(path, "log", "--all", "--reverse", "--format=%H%x09%P%x09%cs%x09%s",
                                                       check=False).splitlines() if l.count("\t") >= 3]
        since = min(use["dates"], default="")
        candidates = []
        for full, parents, date, subject in logs[repo]:
            if len(parents.split()) != 1 or date < since or not MERGE_SUBJECT_RX.search(subject):
                continue
            files = set(git(path, "ls-tree", "-r", "--name-only", full, check=False).splitlines())
            if use["paths"] <= files:
                candidates.append(f"{full[:7]} {date} «{subject[:70]}»")
            if len(candidates) == 3:
                break
        gone.append(((repo, sha), use, candidates))
    return gone, unchecked


# --------------------------------------------------------------------------- --finish

def section_spans(lines: list[str]) -> dict[int, tuple[int, int]]:
    heads = [(n, int(m.group(1))) for n, l in enumerate(lines) if (m := re.match(r"^## (\d+)\.", l))]
    return {no: (start, heads[k + 1][0] if k + 1 < len(heads) else len(lines)) for k, (start, no) in enumerate(heads)}


def not_a_concept(line: str) -> str:
    """Why a --domain line is not `- **<Name>** — <meaning>` (empty if it is); the name is the key concepts merge by."""
    if re.match(r"^- \*\*[^*]+\*\* — \S", line):
        return ""
    m = re.match(r"^- \*\*([^*]+)\*\*\s*(.+?)\s+—\s+(.+)$", line)
    if m:   # text between the name and the dash, e.g. `- **Bulto** (o paquete) — …`
        extra = m.group(2).strip().removeprefix("(").removesuffix(")")
        return (f"`{line[:70]}`: nothing goes between the name and `—` (the name is the concept's key); "
                f"write `- **{m.group(1).strip()}** — {m.group(3).strip()[:40]}… ({extra})`")
    return f"`{line[:70]}`: not a concept line `- **<Name>** — <meaning>`"


def unfinished(text: str) -> bool:
    return bool(re.search(r"^- \*\*Detail\*\*", text, re.M) or re.search(r"^## 7\. ", text, re.M))


def mechanical_commit(q) -> str:
    """The commit of the mechanical pass: the last one that wrote `spec_migration: in_progress` in product.yaml."""
    return git(q.root, "log", "-1", "--format=%H", "-S", "spec_migration: in_progress", "--", "product.yaml",
               check=False).strip()


def owners_new_items(q, prefix: str, lines: list[str]) -> tuple[list[str], str]:
    """The items the owner's decisions added since the mechanical pass, committed or not (and also those another
    module's decisions wrote here), or why they cannot be told."""
    if not git_ok(q.root, "rev-parse", "--git-dir"):
        return [], "the quality repo is not a git repo"
    base = mechanical_commit(q)
    if not base:
        return [], "the mechanical pass is not committed"
    before = git(q.root, "show", f"{base}:./specs/{prefix}.md", check=False)
    if not before:
        return [], f"specs/{prefix}.md is not in the commit of the mechanical pass ({base[:7]})"
    head_rx = rf"^#{{3,4}} ({prefix}-(?:R\d{{2}}|D\d{{2}}|P\d{{2}}|\d{{3}}))\b"
    known = {m.group(1) for l in before.splitlines() if (m := re.match(head_rx, l))}
    now = [m.group(1) for l in lines if (m := re.match(head_rx, l))]
    return sorted(set(now) - known), ""


def with_history_row(lines: list[str], row: str) -> list[str]:
    """The spec's lines with one more row at the end of the History table (section 11)."""
    spans = section_spans(lines)
    if 11 not in spans:
        return lines + ["", "## 11. History", "", "| Date | Source | Change | IDs |", "|---|---|---|---|", row]
    s, e = spans[11]
    last = max((n for n in range(s, e) if lines[n].startswith("|")), default=None)
    if last is None:
        return lines[:e] + ["| Date | Source | Change | IDs |", "|---|---|---|---|", row] + lines[e:]
    return lines[:last + 1] + [row] + lines[last + 1:]


def without_empty_sections(lines: list[str]) -> list[str]:
    """The spec without a `## <n>.` heading that has nothing under it (an empty section is left out, data model §4.2)."""
    spans = section_spans(lines)
    drop = {s for s, e in spans.values() if not any(l.strip() for l in lines[s + 1:e])}
    return [l for n, l in enumerate(lines) if n not in drop]


def finish(q, args) -> int:
    product = q.product
    prefix = args.finish
    if str(product.get("spec_format", "")) != "2" or product.get("spec_migration") != "in_progress":
        print("ERROR    no migration in progress: run the mechanical pass first (without --finish)")
        return 1
    path = q.spec_path(prefix)
    if prefix not in q.prefixes or not path.exists():
        print(f"ERROR    no module {prefix} in this product")
        return 1
    lines = path.read_text(encoding="utf-8").splitlines()
    spans = section_spans(lines)
    blockers = []
    empty_module = not any(re.match(rf"^### {prefix}-R\d{{2}}\b", l) for l in lines)
    prose8 = [l for l in lines[spans[8][0] + 1:spans[8][1]] if PROSE_RX.match(l)] if 8 in spans else []
    if prose8 and not empty_module:
        blockers.append(f"section 8 still has text (`{prose8[0][:50]}…`): rescue what no requirement of section 5 says, "
                        f"then delete it")
    if 8 in spans:
        s, e = spans[8]
        blockers += [f"{m.group(1)} is a loose case: give it a requirement (move it under one in section 4 or 5)"
                     for l in lines[s:e] if (m := re.match(r"^#### ([A-Z][A-Z0-9]*-\d{3})\b", l))]
        current, has_affects = None, False
        for l in lines[s:e] + ["### END"]:
            if l.startswith("### "):
                if current and not has_affects:
                    blockers.append(f"{current} is a known defect without `Affects`: give it its requirement")
                m = re.match(r"^### ([A-Z][A-Z0-9]*-\d{3})\b", l)
                current, has_affects = (m.group(1) if m else None), False
            elif l.startswith("- **Affects:**") and l.split(":**", 1)[1].strip():
                has_affects = True
    case_at = None
    for l in lines:
        if (m := re.match(r"^#### ([A-Z][A-Z0-9]*-\d{3})\b", l)):
            case_at = m.group(1)
        elif l.startswith("### ") or l.startswith("## "):
            case_at = None
        elif case_at and re.match(r"^- \*\*Evidence\*\*", l):
            blockers.append(f"{case_at} is a case with Evidence of its own: move it to its requirement (one to three) or drop it")
            case_at = None
    domain = None
    # a module with no requirement yet (its spec says the product has none of it today) has no concept to give:
    # its section 3 prose ("none today") goes and the section is left out; its section 8 text goes too
    if 3 in spans:
        s, e = spans[3]
        params_at = next((n for n in range(s, e) if lines[n].strip() == "### Parameters"), e)
        prose = [l for l in lines[s + 1:params_at] if l.strip() and not re.match(r"^- \*\*[^*]+\*\* — ", l)]
        if args.domain:
            domain = [l for l in Path(args.domain).read_text(encoding="utf-8").splitlines() if l.strip()]
            blockers += [f"--domain: {why}" for l in domain if (why := not_a_concept(l))]
            if not domain and not empty_module:
                blockers.append(f"--domain: {args.domain} has no concept line: section 3 would be left empty")
        elif prose and empty_module:
            domain = []
        elif prose:
            blockers.append("section 3 still has tables or prose: pass --domain <file> with its concepts")
    if blockers:
        for b in blockers:
            print(f"ERROR    {prefix}: {b}")
        return 1
    out, n = [], 0
    while n < len(lines):
        line = lines[n]
        if empty_module and 8 in spans and spans[8][0] < n < spans[8][1] and PROSE_RX.match(line):
            n += 1
            continue
        if re.match(r"^## 7\. ", line):
            n = spans[7][1]
            continue
        if line.startswith("- **Detail**"):
            n += 1
            while n < len(lines) and SUBITEM_RX.match(lines[n]):
                n += 1
            continue
        if domain is not None and 3 in spans and n == spans[3][0]:
            s, e = spans[3]
            params_at = next((k for k in range(s, e) if lines[k].strip() == "### Parameters"), e)
            if domain or params_at < e:
                out += [line, ""] + domain + [""]
            n = params_at            # with no concept and no parameter the section is left out (data model §4.2)
            continue
        out.append(line)
        n += 1
    out = without_empty_sections(out)
    new_ids, why = owners_new_items(q, prefix, out)
    if new_ids:   # what the owner added from Detail and sections 3 and 7 is a change of its own (data model §4.2, History)
        out = with_history_row(out, table_row(today(), "owner", "migration: rules from Detail", new_ids))
    text, internal = internal_labels(re.sub(r"\n{3,}", "\n\n", "\n".join(out)).rstrip() + "\n")
    made = f", {internal} line(s) made internal" if internal else ""
    made += f", a History row for {', '.join(new_ids)}" if new_ids else ""
    if why:
        print(f"WARNING  {prefix}: no History row for the owner's new items: {why} (commit the mechanical pass first)")
    others = [p for p in q.prefixes if p != prefix and q.spec_path(p).exists()
              and unfinished(q.spec_path(p).read_text(encoding="utf-8"))]
    if args.dry_run:
        print(f"{prefix}: Detail and section 7 removed" + (", section 3 as concepts" if domain else "")
              + (", section 3 removed (no requirement in the module)" if domain == [] else "")
              + made + " (--dry-run: nothing written)")
        return 0
    path.write_text(text, encoding="utf-8")
    print(f"{prefix}: finished (no Detail, no section 7" + (", section 3 as concepts" if domain else "")
          + (", section 3 removed: no requirement in the module" if domain == [] else "") + made + ")")
    if others:
        print(f"Still to finish: {', '.join(others)}")
    else:
        ptext = (q.root / "product.yaml").read_text(encoding="utf-8")
        ptext = "\n".join(l for l in ptext.splitlines() if not l.startswith("spec_migration:")) + "\n"
        (q.root / "product.yaml").write_text(ptext, encoding="utf-8")
        print("Every module finished: spec_migration removed from product.yaml")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", nargs="?", help="the quality repo (the folder with product.yaml)")
    ap.add_argument("--team-language", choices=("es", "en"), help="if product.yaml has neither team_language nor plan_language")
    ap.add_argument("--finish", metavar="PREFIX", help="finish one module once the owner's decisions are written")
    ap.add_argument("--domain", help="with --finish: a file with section 3 as concepts, one `- **<Name>** — <meaning>` per line")
    ap.add_argument("--dry-run", action="store_true", help="say what would change, write nothing")
    ap.add_argument("--rebase", action="append", metavar="REPO@OLD=NEW",
                    help="mechanical pass: a Baseline commit that is gone (a squash merge) is written as NEW, each Evidence "
                         "line found again by its symbol; repeat it for each commit")
    args = ap.parse_args()
    q = find_quality(args.quality)
    return finish(q, args) if args.finish else mechanical(q, args)


if __name__ == "__main__":
    sys.exit(main())
