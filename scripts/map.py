# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""The product map: every entry point of every repo, its module and requirements (data model §4.15).

    uv run map.py <quality repo>                          # extract every repo and merge into specs/_map.yaml
    uv run map.py <quality repo> --check [--ref repo=branch ...]

Extraction reads each repo's working copy (as cloned next to the quality repo), records its HEAD as the
map's baseline, adds new entries without a module, keeps the assignments of existing ones and marks
vanished ones `gone`. It links front-end calls to backend endpoints and prints what does not match:
those are questions for the person (stack annex §10).

--check verifies the map against the specs (every entry has a module or is ignored; every entry of a
closed module cites requirements that exist) and the drift of every Evidence: it must exist at its
commit, its sha (error otherwise) and its symbol must still be found on the repo's current branch, or
on the ref given with --ref (warning otherwise: the spec may be stale). It never changes a spec.
"""
from __future__ import annotations

import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import Report, dump_yaml, find_quality, git_run, live_entries, load_yaml, parse_evidence, today  # noqa: E402

SKIP_DIRS = {"node_modules", "build", ".gradle", "Pods", "DerivedData", ".git", "dist", "target", ".angular"}


@dataclass
class Entry:
    id: str
    repo: str
    kind: str
    where: str
    symbol: str
    extra: dict = field(default_factory=dict)


def files(repo: Path, patterns) -> list[Path]:
    out = []
    for pattern in patterns:
        for f in repo.glob(pattern):
            if f.is_file() and not (set(f.relative_to(repo).parts) & SKIP_DIRS):
                out.append(f)
    return sorted(set(out))


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def join_path(*parts: str) -> str:
    segs = [s.strip("/") for s in parts if s and s.strip("/")]
    path = "/" + "/".join(segs)
    return re.sub(r"\{(\w+)(:[^}]*)?\}", r"{\1}", path)


def first_string(args: str) -> list[str]:
    """Paths of a mapping annotation: `("/a")`, `(value = ["/a", "/b"])`, `(path = "/a")`."""
    m = re.search(r"(?:value|path)\s*=\s*(\[[^\]]*\]|\{[^}]*\}|\"[^\"]*\")", args)
    chunk = m.group(1) if m else args
    found = re.findall(r"\"([^\"]*)\"", chunk)
    return found or [""]


# --------------------------------------------------------------------------- Spring Boot

ANN_RX = re.compile(r"@(\w+)(\((?:[^()]|\([^()]*\))*\))?")
CLASS_RX = re.compile(r"\b(?:class|interface|object)\s+(\w+)")
LISTENERS = ("EventListener", "TransactionalEventListener", "KafkaListener", "RabbitListener", "JmsListener", "SqsListener")


def springboot(repo: Path) -> list[Entry]:
    out: list[Entry] = []
    for f in files(repo, ["src/main/**/*.kt", "src/main/**/*.java"]):
        text = f.read_text(encoding="utf-8", errors="ignore")
        rel = str(f.relative_to(repo))
        cls, cls_prefix, is_controller = None, "", False
        pending: list[tuple[str, str, int]] = []
        for m in re.finditer(r"@\w+(?:\((?:[^()]|\([^()]*\))*\))?|\b(?:class|interface|object)\s+\w+|\bfun\s+(?:<[^>]+>\s*)?`?\w+`?\s*\(|"
                             r"\b(?:public|protected|private)\s+[\w<>\[\],? ]+\s+\w+\s*\(", text):
            tok = m.group(0)
            if tok.startswith("@"):
                a = ANN_RX.match(tok)
                pending.append((a.group(1), a.group(2) or "", m.start()))
                continue
            names = [p[0] for p in pending]
            c = CLASS_RX.match(tok)
            if c:
                cls = c.group(1)
                is_controller = any(n in ("RestController", "Controller") for n in names)
                cls_prefix = ""
                for n, args, _ in pending:
                    if n == "RequestMapping":
                        cls_prefix = first_string(args)[0]
                    if n == "Entity":
                        out.append(Entry(f"{repo.name}:entity {cls}", repo.name, "entity", f"{rel}:{line_of(text, m.start())}", cls))
                if re.search(rf"class\s+{cls}\b[^{{]*\b(ApplicationRunner|CommandLineRunner)\b", text):
                    out.append(Entry(f"{repo.name}:loader {cls}", repo.name, "loader", f"{rel}:{line_of(text, m.start())}", cls))
                pending = []
                continue
            fn = re.search(r"`?(\w+)`?\s*\($", tok)
            method = fn.group(1) if fn else "?"
            where, symbol = f"{rel}:{line_of(text, m.start())}", f"{cls}.{method}"
            for n, args, _ in pending:
                if is_controller and n.endswith("Mapping"):
                    verb = n[:-len("Mapping")].upper()
                    if verb == "REQUEST":
                        verbs = re.findall(r"RequestMethod\.(\w+)", args) or ["ANY"]
                    else:
                        verbs = [verb]
                    for path in first_string(args):
                        for v in verbs:
                            key = f"{v} {join_path(cls_prefix, path)}"
                            out.append(Entry(f"{repo.name}:{key}", repo.name, "endpoint", where, symbol))
                elif n == "Scheduled":
                    out.append(Entry(f"{repo.name}:job {symbol}", repo.name, "job", where, symbol))
                elif n in LISTENERS:
                    kind = "loader" if "ApplicationReadyEvent" in args or "ContextRefreshedEvent" in args else "listener"
                    out.append(Entry(f"{repo.name}:{kind} {symbol}", repo.name, kind, where, symbol))
                elif n == "PostConstruct" and "Loader" in (cls or ""):
                    out.append(Entry(f"{repo.name}:loader {symbol}", repo.name, "loader", where, symbol))
            pending = []
    return out


# --------------------------------------------------------------------------- Angular

def _matching(text: str, start: int, open_c: str = "{", close_c: str = "}") -> int:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == open_c:
            depth += 1
        elif text[i] == close_c:
            depth -= 1
            if depth == 0:
                return i
    return len(text)


ROUTE_OBJ_RX = re.compile(r"\{\s*path\s*:\s*['\"`]([^'\"`]*)['\"`]")


def _route_objects(text: str) -> list[dict]:
    """Every route object of a file with its own path, guards, component and lazy target."""
    objs = []
    for m in ROUTE_OBJ_RX.finditer(text):
        end = _matching(text, m.start())
        inner = re.sub(r"children\s*:\s*\[.*", "", text[m.start():end + 1], flags=re.S)
        g = re.search(r"canActivate\s*:\s*\[([^\]]*)\]", inner)
        comp = re.search(r"component\s*:\s*(\w+)|loadComponent\s*:[^)]*\)\s*\.then\(\s*\(?\s*\w+\s*\)?\s*=>\s*\w+\.(\w+)", inner)
        lazy = re.search(r"loadChildren\s*:[^'\"`]*import\(\s*['\"`]([^'\"`]+)['\"`]", inner)
        objs.append({"start": m.start(), "end": end, "path": m.group(1),
                     "guards": re.findall(r"\b(\w+)\b", g.group(1)) if g else [],
                     "component": (comp.group(1) or comp.group(2)) if comp else "",
                     "lazy": lazy.group(1) if lazy else None, "redirect": "redirectTo" in inner})
    for o in objs:  # enclosing route objects, outermost first
        o["parents"] = [p for p in objs if p["start"] < o["start"] and p["end"] > o["end"]]
    return objs


def _ts_file(src: Path, spec: str) -> Path:
    """`import('./features/main/main.routes')` → the resolved .ts file (`.routes` is not an extension)."""
    t = (src.parent / spec).resolve()
    return t if t.name.endswith(".ts") else t.parent / (t.name + ".ts")


def angular_routes(repo: Path, out: list[Entry]) -> None:
    route_files = files(repo, ["src/**/*.routes.ts", "src/**/*routing*.ts", "src/app/app.config.ts"])
    parsed = {f: _route_objects(f.read_text(encoding="utf-8", errors="ignore")) for f in route_files}
    # lazy files inherit the full path and the guards of the route that loads them
    context: dict[Path, tuple[str, list]] = {}
    targets = set()
    for f, objs in parsed.items():
        for o in objs:
            if o["lazy"]:
                targets.add(_ts_file(f, o["lazy"]))
    queue = [f for f in parsed if f.resolve() not in targets]
    for f in queue:
        context.setdefault(f, ("", []))
    seen = set()
    while queue:
        f = queue.pop(0)
        if f in seen:
            continue
        seen.add(f)
        base, inherited = context[f]
        text = f.read_text(encoding="utf-8", errors="ignore")
        for o in parsed[f]:
            path = join_path(base, *[p["path"] for p in o["parents"]], o["path"])
            guards = inherited + [g for p in o["parents"] for g in p["guards"]] + o["guards"]
            if o["lazy"]:
                t = _ts_file(f, o["lazy"])
                target = next((x for x in parsed if x.resolve() == t), None)
                if target is not None:
                    context[target] = (path, guards)
                    queue.append(target)
                continue
            if o["redirect"] and not o["component"]:
                continue
            extra = {"guards": sorted(set(guards))} if guards else {}
            key = f"route {path.lstrip('/') or '/'}"
            out.append(Entry(f"{repo.name}:{key}", repo.name, "route", f"{f.relative_to(repo)}:{line_of(text, o['start'])}",
                             o["component"], extra))


HTTP_CALL_RX = re.compile(r"\bhttp\w*\.(get|post|put|patch|delete)\s*(?:<[^(]*?>)?\s*\(\s*([`'\"])(.*?)\2", re.S)


def _url_path(raw: str) -> str:
    raw = re.sub(r"^\$\{[^}]*\}", "", raw)                       # leading base: ${environment.api}
    raw = re.sub(r"\$\{(?:[\w.]*\.)?(\w+)\}", r"{\1}", raw)        # ${id} → {id}
    raw = re.sub(r"^https?://[^/]+", "", raw).split("?")[0]
    return join_path(raw)


def angular(repo: Path) -> list[Entry]:
    out: list[Entry] = []
    angular_routes(repo, out)
    for f in files(repo, ["src/**/*.ts"]):
        if f.name.endswith(".spec.ts"):
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        c = re.search(r"export\s+class\s+(\w+)", text)
        cls = c.group(1) if c else f.stem
        for m in HTTP_CALL_RX.finditer(text):
            before = text[:m.start()]
            meth = re.findall(r"^\s*(?:public\s+|private\s+|protected\s+)?(\w+)\s*\([^)]*\)\s*(?::\s*[^{]+)?\{", before, re.M)
            key = f"call {m.group(1).upper()} {_url_path(m.group(3))}"
            out.append(Entry(f"{repo.name}:{key}", repo.name, "api-call", f"{f.relative_to(repo)}:{line_of(text, m.start())}",
                             f"{cls}.{meth[-1]}" if meth else cls))
    return out


# --------------------------------------------------------------------------- Android, React Native

def android(repo: Path) -> list[Entry]:
    out: list[Entry] = []
    for f in files(repo, ["**/src/main/**/*.kt", "**/src/main/**/*.java"]):
        text = f.read_text(encoding="utf-8", errors="ignore")
        rel = str(f.relative_to(repo))
        c = re.search(r"\b(?:class|interface|object)\s+(\w+)", text)
        cls = c.group(1) if c else f.stem
        for m in re.finditer(r"@(GET|POST|PUT|PATCH|DELETE)\(\s*\"([^\"]*)\"\s*\)\s*(?:suspend\s+)?fun\s+(\w+)", text):
            out.append(Entry(f"{repo.name}:call {m.group(1)} {join_path(m.group(2))}", repo.name, "api-call",
                             f"{rel}:{line_of(text, m.start())}", f"{cls}.{m.group(3)}"))
        for m in re.finditer(r"composable(?:<(\w+)>|\(\s*(?:route\s*=\s*)?\"([^\"]+)\")", text):
            name = m.group(1) or m.group(2)
            out.append(Entry(f"{repo.name}:screen {name}", repo.name, "screen", f"{rel}:{line_of(text, m.start())}", name))
        for m in re.finditer(r"class\s+(\w+)\s*\([^)]*\)\s*:\s*(?:Coroutine)?Worker\b", text):
            out.append(Entry(f"{repo.name}:job {m.group(1)}", repo.name, "job", f"{rel}:{line_of(text, m.start())}", m.group(1)))
        for m in re.finditer(r"class\s+(\w+)\s*(?:\([^)]*\))?\s*:\s*FirebaseMessagingService", text):
            out.append(Entry(f"{repo.name}:push {m.group(1)}", repo.name, "push", f"{rel}:{line_of(text, m.start())}", m.group(1)))
        for m in re.finditer(r"class\s+(\w+)\s*(?:\([^)]*\))?\s*:\s*BroadcastReceiver", text):
            out.append(Entry(f"{repo.name}:listener {m.group(1)}", repo.name, "listener", f"{rel}:{line_of(text, m.start())}", m.group(1)))
        for m in re.finditer(r"@Entity(?:\([^)]*\))?\s*(?:data\s+)?class\s+(\w+)", text):
            out.append(Entry(f"{repo.name}:entity {m.group(1)}", repo.name, "entity", f"{rel}:{line_of(text, m.start())}", m.group(1)))
    return out


def react_native(repo: Path) -> list[Entry]:
    out: list[Entry] = []
    for f in files(repo, ["src/**/*.ts", "src/**/*.tsx", "app/**/*.tsx", "App.tsx"]):
        text = f.read_text(encoding="utf-8", errors="ignore")
        rel = str(f.relative_to(repo))
        for m in re.finditer(r"<\w+\.Screen\s+[^>]*name=[\"'{]+([\w-]+)", text):
            out.append(Entry(f"{repo.name}:screen {m.group(1)}", repo.name, "screen", f"{rel}:{line_of(text, m.start())}", m.group(1)))
        for m in re.finditer(r"\b(?:fetch|axios\.(get|post|put|patch|delete))\s*\(\s*([`'\"])(.*?)\2", text, re.S):
            verb = (m.group(1) or "GET").upper()
            out.append(Entry(f"{repo.name}:call {verb} {_url_path(m.group(3))}", repo.name, "api-call",
                             f"{rel}:{line_of(text, m.start())}", f.stem))
    if (repo / "app").is_dir():
        for f in files(repo, ["app/**/*.tsx"]):
            name = str(f.relative_to(repo / "app")).rsplit(".", 1)[0]
            out.append(Entry(f"{repo.name}:screen {name}", repo.name, "screen", f"{f.relative_to(repo)}:1", name))
    return out


EXTRACTORS = {"springboot": springboot, "angular": angular, "android": android, "react-native": react_native}


# --------------------------------------------------------------------------- merge

class GitCalls:
    """Read-only git calls asked for first and run together, each distinct one once, several at a time."""

    def __init__(self) -> None:
        self.asked: dict = {}

    def want(self, repo: Path, *args) -> None:
        self.asked.setdefault((str(repo), args), None)

    def run(self, workers: int = 8) -> None:
        todo = [k for k, v in self.asked.items() if v is None]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for key, result in zip(todo, pool.map(lambda k: git_run(Path(k[0]), *k[1]), todo)):
                self.asked[key] = result

    def get(self, repo: Path, *args) -> tuple[int, str]:
        key = (str(repo), args)
        if self.asked.get(key) is None:          # not asked first: run it now, as before
            self.asked[key] = git_run(repo, *args)
        return self.asked[key]


def _norm(path: str) -> list[str]:
    return [("{}" if s.startswith("{") else s) for s in path.strip("/").split("/") if s]


def _suffix_match(a: str, b: str) -> bool:
    x, y = _norm(a), _norm(b)
    n = min(len(x), len(y))
    return n > 0 and x[-n:] == y[-n:]  # the shorter path (often without the API prefix) ends the longer one


def extract(q, out_path: Path, at: dict | None = None, quiet: bool = False) -> int:
    """Extract every repo into the map. With `at` (repo → commit), those repos are read at that commit, on a
    temporary `git worktree` that never touches the working copy (data model §4.15, R84)."""
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="batura-map-")) if at else None
    try:
        return _extract(q, out_path, at or {}, tmp, quiet)
    finally:
        if tmp:
            for name in (at or {}):
                if (tmp / name).exists():
                    git_run(q.sibling(name), "worktree", "remove", "--force", str(tmp / name))
            shutil.rmtree(tmp, ignore_errors=True)


def _extract(q, out_path: Path, at: dict, tmp: Path | None, quiet: bool) -> int:
    say = (lambda *_: None) if quiet else print
    product = q.product
    data = load_yaml(out_path, {}) or {}
    data.setdefault("schema", 1)
    data["baseline"] = data.get("baseline") or {}
    known = {e["id"]: e for e in data.get("entries") or []}
    modules = {m["prefix"]: m for m in data.get("modules") or []}
    for m in product.get("modules", []):
        modules.setdefault(m["prefix"], {"prefix": m["prefix"], "state": "pending"})
    found: dict[str, Entry] = {}
    extracted_repos = []
    for r in product.get("repos", []):
        name, stack = r.get("name"), r.get("stack", "none")
        repo = q.sibling(name)
        fn = EXTRACTORS.get(stack)
        if not repo.is_dir():
            say(f"NOTE     {name}: not cloned next to the quality repo; not extracted")
            continue
        if not fn:
            say(f"NOTE     {name} ({stack}): no extractor; Claude lists its entry points by hand (stack annex §10)")
            continue
        if name in at:
            code, _ = git_run(repo, "worktree", "add", "--detach", str(tmp / name), at[name])
            if code != 0:
                say(f"NOTE     {name}: commit {at[name][:8]} not found; not extracted")
                continue
            data["baseline"][name] = at[name]
            repo = tmp / name
        else:
            code, head = git_run(repo, "rev-parse", "HEAD")
            if code == 0:
                head = head.strip()
                data["baseline"][name] = head
                branch = git_run(repo, "rev-parse", "--abbrev-ref", "HEAD")[1].strip()
                last = git_run(repo, "log", "-1", "--format=%as")[1].strip()
                say(f"NOTE     {name}: extracted from branch {branch} at {head[:8]} (last commit {last}); "
                    "make sure it is the branch the person named")
                code, changes = git_run(repo, "status", "--porcelain")
                if code == 0 and changes.strip():
                    say(f"NOTE     {name}: the working copy has changes; the map reflects them, not only {head[:8]}")
        for e in fn(repo):
            found.setdefault(e.id, e)
        extracted_repos.append(name)
    added = updated = gone = 0
    for eid, e in found.items():
        cur = known.get(eid)
        if cur is None:
            known[eid] = {"id": eid, "repo": e.repo, "kind": e.kind, "where": e.where, "symbol": e.symbol,
                          "source": "script", **e.extra}
            added += 1
        else:
            cur.update({"repo": e.repo, "kind": e.kind, "where": e.where, "symbol": e.symbol, **e.extra})
            cur.pop("gone", None)
            updated += 1
    for eid, cur in known.items():
        if cur.get("source", "script") == "script" and cur.get("repo") in extracted_repos and eid not in found \
                and not cur.get("gone"):
            cur["gone"] = today()
            gone += 1
    # link calls to endpoints
    endpoints = [e for e in known.values() if e.get("kind") == "endpoint" and not e.get("gone")]
    unmatched_calls = []
    called = set()
    for e in known.values():
        if e.get("kind") != "api-call" or e.get("gone"):
            continue
        verb, path = e["id"].split(":", 1)[1].split(" ", 2)[1:3] if e["id"].count(" ") >= 2 else ("", "")
        hits = [ep["id"] for ep in endpoints
                if ep["id"].split(":", 1)[1].split(" ", 1)[0] in (verb, "ANY")
                and _suffix_match(ep["id"].split(" ", 1)[1], path)]
        if hits:
            e["calls"] = hits
            called |= set(hits)
        elif endpoints:
            unmatched_calls.append(e)
    entries = sorted(known.values(), key=lambda x: (x.get("repo", ""), x.get("kind", ""), x["id"]))
    data["modules"] = [modules[k] for k in [m["prefix"] for m in product.get("modules", [])] + sorted(set(modules) - {m["prefix"] for m in product.get("modules", [])})]
    data["entries"] = entries
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dump_yaml(out_path, {"schema": data["schema"], "baseline": data["baseline"], "modules": data["modules"],
                         "entries": data["entries"]})

    say(f"specs/_map.yaml: {added} new, {updated} kept, {gone} gone; {len(entries)} entries in all")
    by = {}
    for e in entries:
        if not e.get("gone"):
            by.setdefault((e.get("repo"), e.get("kind")), 0)
            by[(e.get("repo"), e.get("kind"))] += 1
    for (repo, kind), n in sorted(by.items()):
        say(f"  {repo:<28} {kind:<9} {n}")
    without = [e for e in live_entries(data) if not e.get("module")]
    say(f"{len(without)} entr{'y' if len(without) == 1 else 'ies'} without a module")
    questions = []
    for e in unmatched_calls:
        questions.append(f"{e['id']} ({e['where']}) reaches no endpoint of the product: external API or dead code?")
    fronts = any(e.get("kind") == "api-call" for e in entries)
    for ep in endpoints:
        if fronts and ep["id"] not in called and not ep.get("ignored"):
            questions.append(f"{ep['id']} ({ep['where']}) is called by no front end of the product: another consumer?")
    for e in entries:
        if e.get("kind") == "route" and not e.get("guards") and not e.get("ignored") and not e.get("gone"):
            questions.append(f"{e['id']} ({e['where']}) has no guard: public on purpose?")
    for qn in questions:
        say(f"QUESTION {qn}")
    return 0


# --------------------------------------------------------------------------- check

def check(q, map_path: Path, refs: dict) -> int:
    rep, notes = collect(q, map_path, refs)
    for n in notes:
        print(f"NOTE     {n}")
    return rep.print()


def collect(q, map_path: Path, refs: dict) -> tuple[Report, list[str]]:
    """Errors and warnings of --check, and the notes on files changed since their reference commit."""
    rep, notes = Report(), []
    data = load_yaml(map_path)
    specs = q.specs()
    if not data:
        rep.error("specs/_map.yaml", "missing: run map.py to extract the entry points")
        return rep, notes
    prefixes = q.prefixes
    states = {m.get("prefix"): m for m in data.get("modules") or []}
    for p in prefixes:
        if p not in states:
            rep.error("specs/_map.yaml", f"module {p} of product.yaml is not in `modules`")
        elif states[p].get("state") == "closed" and p not in specs:
            rep.error("specs/_map.yaml", f"module {p} is closed but specs/{p}.md does not exist")
    for e in data.get("entries") or []:
        if e.get("ignored") or e.get("gone"):
            if e.get("gone") and e.get("requirements"):
                rep.warn("specs/_map.yaml", f"{e['id']} is gone but still cited by {', '.join(e['requirements'])}: re-run specs on them")
            continue
        mod = e.get("module")
        if not mod:
            how = (f": it arrived in {e['arrived']} through the process, but no plan declared it (### Entry points)"
                   if e.get("arrived") else ": changed outside the process, or new")
            rep.error("specs/_map.yaml", f"{e['id']} has no module (or `ignored: <reason>`){how}")
            continue
        if mod not in prefixes:
            rep.error("specs/_map.yaml", f"{e['id']}: module {mod} is not in product.yaml")
            continue
        if states.get(mod, {}).get("state") == "closed" and e.get("kind") != "entity":
            reqs = e.get("requirements") or []
            if not reqs:
                rep.error("specs/_map.yaml", f"{e['id']}: module {mod} is closed but the entry cites no requirement")
            for r in reqs:
                spec = specs.get(r.split("-")[0])
                if not spec or not spec.requirement(r):
                    rep.error("specs/_map.yaml", f"{e['id']}: requirement {r} does not exist in the specs")
        for r in e.get("requirements") or []:
            if not r.startswith(mod + "-"):
                rep.error("specs/_map.yaml", f"{e['id']} of module {mod} cites {r}, a requirement of another module (§4.15)")

    # evidence drift: the same git calls as one by one, each distinct call once and several at a time (they only
    # read); the messages come out in the order of the specs, as before
    calls = GitCalls()
    evidence = []
    for prefix, spec in specs.items():
        for item in list(spec.requirements) + spec.known_defects():
            for raw in item.evidence:
                ev = parse_evidence(raw)
                if ev is None:
                    continue
                evidence.append((prefix, item, ev))
                repo = q.sibling(ev.repo)
                if repo.is_dir() and ev.sha:
                    ref = refs.get(ev.repo, "HEAD")
                    name = re.split(r"[.#:]", ev.symbol)[-1] if ev.symbol else ""
                    calls.want(repo, "show", f"{ev.sha}:{ev.path}")
                    if name:
                        calls.want(repo, "grep", "-q", "-w", name, ref, "--")
                    calls.want(repo, "log", "--format=%h %an %as", f"{ev.sha}..{ref}", "--", ev.path)
    calls.run()
    for prefix, item, ev in evidence:
        where = f"specs/{prefix}.md {item.id}"
        repo = q.sibling(ev.repo)
        sha = ev.sha   # the commit where the line is valid (§4.18)
        if not repo.is_dir():
            rep.warn(where, f"{ev.repo} is not cloned; Evidence not checked")
            continue
        if not sha:
            rep.error(where, f"Evidence of {ev.repo} without its commit (`{ev.repo}@<sha7> …`)")
            continue
        code, content = calls.get(repo, "show", f"{sha}:{ev.path}")
        if code != 0:
            rep.error(where, f"{ev.repo} {ev.path} does not exist at {sha[:8]}")
            continue
        if ev.line > len(content.splitlines()):
            rep.error(where, f"{ev.repo} {ev.path}:{ev.line} is past the end of the file at {sha[:8]}")
            continue
        ref = refs.get(ev.repo, "HEAD")
        name = re.split(r"[.#:]", ev.symbol)[-1] if ev.symbol else ""
        if name:
            code, _ = calls.get(repo, "grep", "-q", "-w", name, ref, "--")
            if code != 0:
                rep.warn(where, f"symbol {ev.symbol} not found in {ev.repo} at {ref}: the spec may be stale (re-run specs)")
                continue
        code, log = calls.get(repo, "log", "--format=%h %an %as", f"{sha}..{ref}", "--", ev.path)
        log = log.strip()
        if code == 0 and log:
            n = len(log.splitlines())
            notes.append(f"{where}: {ev.path} changed in {n} commit(s) since {sha[:8]} (last: {log.splitlines()[0]})")
    return rep, notes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", nargs="?")
    ap.add_argument("--check", action="store_true", help="check the map and the Evidence of every spec")
    ap.add_argument("--ref", action="append", default=[], help="repo=branch to check drift against (default: HEAD)")
    args = ap.parse_args()
    q = find_quality(args.quality)
    if args.check:
        refs = dict(r.split("=", 1) for r in args.ref if "=" in r)
        return check(q, q.map_path, refs)
    return extract(q, q.map_path)


if __name__ == "__main__":
    sys.exit(main())
