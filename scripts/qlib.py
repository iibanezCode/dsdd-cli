"""Shared helpers for the batura-quality scripts.

Everything here follows reference/data-model.md: file locations, identifiers,
the Markdown grammar of specs and spec deltas, and the YAML files.
"""
from __future__ import annotations

import datetime as _dt
import filecmp
import html
import re
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - depends on the environment
    sys.exit("PyYAML is required: run the script with `uv run`, or `pip install pyyaml`.")

PLATFORMS = ("Backend", "Web", "iOS", "Android", "Infra")
MODES = ("Manual", "Automated")
CASE_TYPES = ("Success", "Expected error", "Edge case", "Known defect")
PRIORITIES = ("High", "Normal")
PROPOSE_STATUSES = ("draft", "closed", "delivered", "cancelled")
FEATURE_STATES = ("Pending", "Planning", "Planned", "Implemented")  # derived per repo from its plan (data model §5)
RESULTS = ("OK", "KO", "Blocked")
GWT_LABELS = {
    "es": ("Dado", "Cuando", "Entonces"),
    "en": ("Given", "When", "Then"),
}
SPEC_FORMAT = 2  # format of specs/ (data model §4.2, R82); product.yaml → spec_format
# The fields an item of each kind must write (data model §4.18); Evidence, and a known defect's Affects, are checked apart
REQ_FIELDS = ("Statement",)
CASE_FIELDS = ("Type", "Verification")
DEFECT_FIELDS = ("Today", "Expected")
PARAM_FIELDS = ("Where", "Default", "Production", "Affects")
DECISION_FIELDS = ("Decision", "Reason", "Source")
FORMAT1_FIELDS = ("Detail", "Status", "History", "Kind")  # leftovers of format 1 in the catalog (R82, R87)
SPEC_SECTIONS = ("Purpose", "Scope", "Domain", "Functional requirements", "Non-functional requirements",
                 "Design decisions", "Contracts", "Known defects", "Open questions", "Obsolete", "History")
LIST_FIELDS = ("Verification points", "Contract", "Evidence")  # internal fields that may hold sub-items

PREFIX_RX = r"[A-Z][A-Z0-9]*"
REQ_ID_RX = re.compile(rf"^({PREFIX_RX})-R(\d{{2}})$")
CASE_ID_RX = re.compile(rf"^({PREFIX_RX})-(\d{{3}})$")
DEC_ID_RX = re.compile(rf"^({PREFIX_RX})-D(\d{{2}})$")
HEADING_ITEM_RX = re.compile(rf"^(#{{3,4}})\s+({PREFIX_RX}-(?:R\d{{2}}|D\d{{2}}|P\d{{2}}|\d{{3}}))\s+·\s+(.+?)\s*$")
PARAM_ID_RX = re.compile(rf"^({PREFIX_RX})-P(\d{{2}})$")
CONCEPT_RX = re.compile(r"^-\s+\*\*([^*]+)\*\*\s+—\s+(.+)$")
OBSOLETE_RX = re.compile(rf"^-\s+({PREFIX_RX}-(?:R\d{{2}}|D\d{{2}}|P\d{{2}}|\d{{3}}))\s+·\s+(.+?)\s+·\s+obsolete\s+(.+)$")
ID_IN_TEXT_RX = re.compile(rf"\b({PREFIX_RX}-(?:R\d{{2}}|D\d{{2}}|P\d{{2}}|Q\d{{2}}|\d{{3}}))\b")
QUESTION_RX = re.compile(rf"^-\s+\*\*({PREFIX_RX}-Q\d{{2}})\*\*\s+·\s+Ask:\s*(owner|client)\s+·\s+(.+?)(?:\s+·\s+Affects:\s*(.*))?\s*$")
EVIDENCE_RX = re.compile(r"^([^\s@]+)(?:@([0-9a-f]{7,40}))?\s+(\S+?):(\d+)(?:\s+·\s+(.+))?$")
FIELD_RX = re.compile(r"^-\s+\*\*(.+?):\*\*\s*(.*)$")
FIELD_NOVALUE_RX = re.compile(r"^-\s+\*\*(.+?)\*\*\s*(\(internal\))?:?\s*$")
FIELD_INTERNAL_RX = re.compile(r"^-\s+\*\*(.+?)\*\*\s*\(internal\):\s*(.*)$")
GWT_RX = re.compile(r"^-\s+\*\*(\w+)\*\*\s+(.*)$")
SUBITEM_RX = re.compile(r"^\s{2,}-\s+(.*)$")
RELEASE_ID_RX = re.compile(r"^\d{8}$")
PROPOSE_REF_RX = re.compile(r"^\d{8}-[a-z0-9]+(?:-[a-z0-9]+)*$")
FEATURE_ID_RX = re.compile(r"^T\d{2}$")
SPRINT_ID_RX = re.compile(r"^S\d+$")
FINDING_ID_RX = re.compile(r"^(T\d{2})-F(\d+)$")
KEBAB_RX = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DELTA_FILE_RX = re.compile(rf"^delta_({PREFIX_RX})\.md$")
INTEGRATION_REF = "origin/develop"  # where the state is read from when the propose has no branch; deliver reads it (§5)


def test_id_regex(prefixes) -> re.Pattern:
    """Case IDs inside a test name: `<PREFIX>_<NNN>` or `<PREFIX>-<NNN>`, never with `\\b` (data model §2)."""
    alt = "|".join(sorted((re.escape(p) for p in prefixes), key=len, reverse=True)) or PREFIX_RX
    return re.compile(rf"(?<![A-Za-z0-9])({alt})[-_](\d{{3}})(?![0-9])")


# --------------------------------------------------------------------------- output

class Report:
    """Collects errors and warnings and prints them at the end."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, where, msg) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg) -> None:
        self.warnings.append(f"{where}: {msg}")

    @staticmethod
    def rule(message: str) -> str:
        """The rule a message reports: the message without its place, IDs, quoted text and numbers."""
        text = message.split(": ", 1)[-1]
        text = re.sub(r"`[^`]*`|\"[^\"]*\"|\([^)]*\)", "…", text)
        text = re.sub(r"\b[A-Z][A-Z0-9]*[-_](?:[RDPQ]?\d{2,3})\b|\b\d+\b|\S+/\S+", "…", text)
        return text

    def print(self, verbose: bool = True) -> int:
        """Every message; with verbose=False, a rule seen more than twice prints once with its count (R87)."""
        if verbose:
            shown = self.warnings
        else:
            groups: dict = {}
            for w in self.warnings:
                groups.setdefault(self.rule(w), []).append(w)
            shown = [x for ws in groups.values() for x in (ws if len(ws) <= 2 else
                     [f"{ws[0]} (and {len(ws) - 1} more like it: --verbose)"])]
        for w in shown:
            print(f"WARNING  {w}")
        for e in self.errors:
            print(f"ERROR    {e}")
        print(f"\n{len(self.errors)} error(s), {len(self.warnings)} warning(s)")
        return 1 if self.errors else 0


def die(msg: str) -> None:
    print(f"ERROR    {msg}", file=sys.stderr)
    sys.exit(2)


def today() -> str:
    return _dt.date.today().isoformat()


def today_compact() -> str:
    return _dt.date.today().strftime("%Y%m%d")


# --------------------------------------------------------------------------- YAML

def load_yaml(path: Path, default=None):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return default if data is None else data


def dump_yaml(path: Path, data) -> None:
    with path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True, default_flow_style=False, width=120)


# --------------------------------------------------------------------------- repos

@dataclass
class Quality:
    root: Path

    @property
    def product(self) -> dict:
        data = load_yaml(self.root / "product.yaml")
        if not data:
            die(f"{self.root}: product.yaml not found; is this a quality repo?")
        return data

    @property
    def language(self) -> str:
        return (self.product.get("language") or "es").lower()

    @property
    def prefixes(self) -> list[str]:
        return [m["prefix"] for m in self.product.get("modules", []) if m.get("prefix")]

    def module_name(self, prefix: str) -> str:
        for m in self.product.get("modules", []):
            if m.get("prefix") == prefix:
                return m.get("name", prefix)
        return prefix

    def repo(self, name: str) -> dict:
        for r in self.product.get("repos", []):
            if r.get("name") == name:
                return r
        return {}

    def repo_names(self) -> list[str]:
        return [r["name"] for r in self.product.get("repos", [])]

    def sibling(self, repo_name: str) -> Path:
        configured = self.repo(repo_name).get("path")
        if configured is None:
            return self.root.parent / repo_name
        path = Path(configured)
        if path.is_absolute():
            die(f"{repo_name}: use a repo path relative to product.yaml")
        return (self.root / path).resolve()

    # specs ---------------------------------------------------------------

    def spec_path(self, prefix: str) -> Path:
        return self.root / "specs" / f"{prefix}.md"

    @property
    def map_path(self) -> Path:
        """specs/_map.yaml, the product map (data model §4.15)."""
        return self.root / "specs" / "_map.yaml"

    def format_problem(self) -> str:
        """Why the specs cannot be read by this version, or "" (R88: format 2 only, no compatibility)."""
        fmt = str(self.product.get("spec_format") or "1")
        folder = self.root / "specs"
        has_specs = folder.is_dir() and any(not p.name.startswith("_") for p in folder.glob("*.md"))
        if fmt != str(SPEC_FORMAT) and has_specs:
            return (f"the specs are in format {fmt}, this plugin reads format {SPEC_FORMAT}: migrate first "
                    f"(`migrate_specs.py`, the migration mode of the specs skill)")
        return ""

    @property
    def migrating(self) -> bool:
        """`spec_migration: in_progress`: format 1 leftovers (Detail, section 7) are still accepted (§4.2)."""
        return str(self.product.get("spec_migration") or "") == "in_progress"

    def specs(self) -> dict[str, "Spec"]:
        problem = self.format_problem()
        if problem:
            die(problem)
        out = {}
        folder = self.root / "specs"
        if folder.is_dir():
            for p in sorted(folder.glob("*.md")):
                if not p.name.startswith("_"):  # _client-questions.md and other generated files
                    out[p.stem] = parse_spec(p, self.language)
        return out

    # proposes ------------------------------------------------------------

    def propose_dir(self, ref: str) -> Path:
        return self.root / "propose" / ref

    def propose_refs(self) -> list[str]:
        folder = self.root / "propose"
        return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []

    def propose(self, ref: str) -> dict:
        return load_yaml(self.propose_dir(ref) / "propose.yaml", {}) or {}

    def open_refs(self) -> list[str]:
        """Proposes not delivered nor cancelled: their deltas still count for IDs and links."""
        return [r for r in self.propose_refs() if self.propose(r).get("status") in ("draft", "closed")]

    def delta(self, ref: str) -> "Delta":
        """Every module delta of a propose (spec-deltas/delta_<PREFIX>.md), read as one."""
        return parse_deltas(self.propose_dir(ref) / "spec-deltas", self.language)

    def features(self, ref: str) -> list[dict]:
        return [f for f in (self.propose(ref).get("features") or []) if isinstance(f, dict)]

    def feature(self, ref: str, fid: str) -> dict:
        return next((f for f in self.features(ref) if f.get("id") == fid), {})

    def sprints(self, ref: str) -> list[dict]:
        return [s for s in (self.propose(ref).get("sprints") or []) if isinstance(s, dict)]

    # releases --------------------------------------------------------------

    def release_dir(self, rid: str) -> Path:
        return self.root / "release" / rid

    def release_ids(self) -> list[str]:
        folder = self.root / "release"
        return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []

    def release(self, rid: str) -> dict:
        return load_yaml(self.release_dir(rid) / "release.yaml", {}) or {}


def live_entries(data: dict) -> list[dict]:
    """The entries of the product map (specs/_map.yaml) that are neither `ignored` nor `gone` (data model §4.15)."""
    return [e for e in (data or {}).get("entries") or [] if not e.get("ignored") and not e.get("gone")]


def locate_quality(path: str | None) -> Path | None:
    """The folder of the quality repo, or None: the given path only, when there is one; without it, the current
    folder or a sibling `*-quality` folder (a path given is never swapped for another repo)."""
    if path:
        return Path(path).resolve() if (Path(path) / "product.yaml").exists() else None
    cwd = Path.cwd()
    for folder in (cwd, *cwd.parents):
        if (folder / "product.yaml").is_file():
            return folder.resolve()
        if (folder / ".git").exists():
            break
    return next((c.resolve() for c in [cwd, *sorted(cwd.parent.glob("*-quality"))] if (c / "product.yaml").exists()),
                None)


def find_quality(path: str | None) -> Quality:
    """The quality repo (see locate_quality); stops when there is none."""
    root = locate_quality(path)
    if root is None:
        die(f"{Path(path).resolve()}: no product.yaml; is this the quality repo?" if path
            else "quality repo not found: pass its path (the folder with product.yaml).")
    return Quality(root)


# --------------------------------------------------------------------------- git

def git_run(repo: Path, *args: str) -> tuple[int, str]:
    """(exit code, output) of `git -C <repo> <args>`: the output is stdout when the command succeeds, stderr when it
    fails. It never stops the script."""
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return res.returncode, res.stdout if res.returncode == 0 else res.stderr


def git(repo: Path, *args: str, check: bool = True) -> str:
    """The stripped stdout of a git command; a failure stops the script, or gives "" with check=False."""
    code, out = git_run(repo, *args)
    if code != 0:
        if check:
            die(f"git {' '.join(args)} in {repo}: {out.strip()}")
        return ""
    return out.strip()


def git_ok(repo: Path, *args: str) -> bool:
    return git_run(repo, *args)[0] == 0


def extract_tree(repo: Path, commit: str, subdir: str, dest: Path) -> Path:
    """Write the folder `subdir` of `repo` at `commit` under `dest` (git archive, read with tarfile; no shell) and
    return `dest/subdir`. ValueError with git's message when it cannot be read."""
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "tree.tar"
        if not commit or commit.startswith("-"):
            raise ValueError(f"`{commit}` is not a commit")
        code, out = git_run(repo, "archive", "--format=tar", "-o", str(archive), commit, subdir)
        if code != 0:
            raise ValueError(out.strip())
        with tarfile.open(archive) as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(dest, filter="data")
            else:  # pragma: no cover - Python without the extraction filters
                tar.extractall(dest)
    return dest / subdir


def tree_diff(a: Path, b: Path) -> list[str]:
    """How folder `b` differs from folder `a`: `+x` only in b, `-x` only in a, `~x` different, `?x` not comparable;
    each path relative to the folders. Empty when they are the same."""
    def walk(cmp: filecmp.dircmp, prefix: str) -> list[str]:
        out = [f"+{prefix}{x}" for x in cmp.right_only] + [f"-{prefix}{x}" for x in cmp.left_only]
        out += [f"~{prefix}{x}" for x in cmp.diff_files] + [f"?{prefix}{x}" for x in cmp.funny_files]
        for name, sub in sorted(cmp.subdirs.items()):
            out += walk(sub, f"{prefix}{name}/")
        return out
    return walk(filecmp.dircmp(a, b), "")


# --------------------------------------------------------------------------- plans from git (data model §4.7, §5)


def fetch(repo: Path) -> bool:
    """`git fetch --prune` when the repo has a remote; False if it has none or the fetch failed."""
    if not git(repo, "remote", check=False):
        return False
    return git_ok(repo, "fetch", "--quiet", "--prune")


def integration_ref(repo: Path, config: dict | None = None) -> str | None:
    """The ref the state is read from: origin/develop; without a remote, the local develop, else HEAD."""
    if config and config.get("integration_ref"):
        configured = config["integration_ref"]
        return configured if ref_exists(repo, configured) else None
    for ref in (INTEGRATION_REF, "develop", "HEAD"):
        if ref_exists(repo, ref):
            return ref
    return None


def propose_branch(ref: str) -> str:
    """The branch of a propose in each code repo: `feature/<ref>`, with all its features (data model §4.7, R80)."""
    return f"feature/{ref}"


def ref_exists(repo: Path, ref: str) -> bool:
    """`ref` names a commit of `repo` (a branch, a tag, a SHA); False for an empty one."""
    return bool(ref) and git_ok(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")


def state_ref(repo: Path, ref: str, config: dict | None = None) -> str | None:
    """The ref the state of a propose's features is read from (data model §5, R80): origin/feature/<ref> if it
    exists (the local branch when the repo has no remote), else the integration ref."""
    branch = propose_branch(ref)
    if config and config.get("integration_ref"):
        remote = config.get("remote", "origin")
        for candidate in (f"refs/heads/{branch}", f"refs/remotes/{remote}/{branch}"):
            if ref_exists(repo, candidate):
                return candidate
        return integration_ref(repo, config)
    if ref_exists(repo, f"origin/{branch}"):
        return f"origin/{branch}"
    if not remote_branches(repo) and ref_exists(repo, branch):
        return branch
    return integration_ref(repo)


def remote_branches(repo: Path) -> list[str]:
    """Every remote-tracking branch (`origin/feature/x`), without the symbolic `origin/HEAD`."""
    out = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/remotes", check=False)
    return [b for b in out.splitlines() if b and not b.endswith("/HEAD") and "/" in b]


def git_files(repo: Path, ref: str, folder: str) -> list[str]:
    """Paths of the files directly under `folder` at `ref` (empty if the folder does not exist there)."""
    out = git(repo, "ls-tree", "--name-only", f"{ref}:{folder}", check=False) if ref else ""
    return [f"{folder}/{n}" for n in out.splitlines() if n]


def git_show(repo: Path, ref: str, path: str) -> str | None:
    code, out = git_run(repo, "show", f"{ref}:{path}")
    return out if code == 0 else None


def git_last_change(repo: Path, ref: str, path: str) -> tuple[str, str]:
    """(date, author) of the last commit that touched `path` at `ref`."""
    out = git(repo, "log", "-1", "--format=%ad|%an", "--date=short", ref, "--", path, check=False)
    return tuple(out.split("|", 1)) if "|" in out else ("", "")  # type: ignore[return-value]


@dataclass
class Plan:
    feature: str              # T<NN>
    path: str                 # docs/plans/<ref>/T01-name.md
    closed_on: str = ""
    implemented_on: str = ""
    date: str = ""            # last change, from git log
    author: str = ""

    @property
    def state(self) -> str:
        """Planning · Planned · Implemented (a feature with no plan is Pending)."""
        if self.implemented_on:
            return "Implemented"
        return "Planned" if self.closed_on else "Planning"


PLAN_FILE_RX = re.compile(r"^(T\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
PLAN_LINE_RX = re.compile(r"^\*\*Plan:\*\*\s*(.+?)\s*$", re.M)
CLOSED_RX = re.compile(r"Closed on (\d{4}-\d{2}-\d{2})(?:\s+at\s+`?([0-9a-f]{7,40})`?)?")
# `**Implemented on** <date>` (data model §4.7); also read with the bold around the date, without bold or with a colon
IMPLEMENTED_RX = re.compile(r"^\**Implemented on\**:?\**\s*\**\s*(\d{4}-\d{2}-\d{2})", re.M)


def plans_folder(ref: str) -> str:
    """Where a code repo keeps the plans of a propose (data model §4.7)."""
    return f"docs/plans/{ref}"


def parse_plan(fid: str, path: str, text: str) -> Plan:
    plan = Plan(feature=fid, path=path)
    m = PLAN_LINE_RX.search(text)
    mc = CLOSED_RX.search(m.group(1)) if m else None
    if mc:
        plan.closed_on = mc.group(1)
    mi = IMPLEMENTED_RX.search(text)
    if mi:
        plan.implemented_on = mi.group(1)
    return plan


def plan_texts(repo: Path, ref: str, gitref: str | None) -> list[tuple[str, str, str]]:
    """The plans of a propose in a code repo at a git ref: [(feature ID, path, text)]. Only the files named
    `T<NN>-<name>.md`: `_findings.md`, `_decisions.md` and the rest are left out (data model §4.7)."""
    out = []
    for path in git_files(repo, gitref, plans_folder(ref)) if gitref else []:
        m = PLAN_FILE_RX.match(Path(path).name)
        text = git_show(repo, gitref, path) if m else None
        if text is not None:
            out.append((m.group(1), path, text))
    return out


def recorded_plans(q: "Quality", ref: str, repos: dict) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    """The plans of a propose at the commit release.yaml records for each repo (`repos`: name → {commit}, R77):
    [(repo, feature ID, path, text)], and notes on the repos that could not be read."""
    out, notes = [], []
    for name, r in repos.items():
        commit = str((r or {}).get("commit") or "")
        path = q.sibling(name)
        if not (path / ".git").exists():
            notes.append(f"{name}: not cloned, its plans are not read")
        elif not ref_exists(path, commit):
            notes.append(f"{name}: commit {commit[:8] or '—'} not found, its plans are not read")
        else:
            out += [(name, fid, fpath, text) for fid, fpath, text in plan_texts(path, ref, commit)]
    return out, notes


def read_plans(repo: Path, ref: str, gitref: str | None) -> dict[str, Plan]:
    """The plans of a propose in a code repo at a git ref: feature ID → Plan (data model §4.7)."""
    out: dict[str, Plan] = {}
    for fid, path, text in plan_texts(repo, ref, gitref):
        plan = parse_plan(fid, path, text)
        plan.date, plan.author = git_last_change(repo, gitref, path)
        out[plan.feature] = plan
    return out


def plans_at_commit(repo: Path, ref: str, commit: str) -> dict[str, Plan] | None:
    """The plans of a propose at an exact commit (the one release.yaml records, R77); None if the repo does not
    have that commit (it needs a fetch, or the SHA is wrong)."""
    return read_plans(repo, ref, commit) if ref_exists(repo, commit) else None


def branch_plans(repo: Path, ref: str, gitref: str | None) -> dict[str, list[tuple[str, Plan]]]:
    """Plans of a propose on working branches: feature ID → [(branch, Plan)], from every remote branch (every local
    branch when the repo has no remote), leaving out the ref the state is read from, the integration ref and every
    branch whose plan is the same as there (already merged). They give the state Planning or Planned, never
    Implemented (data model §5, R70, R80)."""
    out: dict[str, list[tuple[str, Plan]]] = {}
    base = {path: text for _, path, text in plan_texts(repo, ref, gitref)}
    skip = {gitref, integration_ref(repo)}
    for branch in remote_branches(repo) or local_branches(repo):
        if branch in skip:
            continue
        for fid, plan in read_plans(repo, ref, branch).items():
            if base.get(plan.path) is not None and git_show(repo, branch, plan.path) == base[plan.path]:
                continue
            out.setdefault(fid, []).append((branch, plan))
    return out


PLAN_EVIDENCE_LINE_RX = re.compile(rf"^-\s+({PREFIX_RX}-R\d{{2}}):\s*(.+?)\s*$")


def parse_plan_evidence(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """The `### Evidence` block at the end of a plan (data model §4.7, R81): [(requirement ID, `<repo> <path>:<line>
    · <symbol>`)], and the lines that are not in that form."""
    out, problems, inside, comment = [], [], False, False
    for n, line in enumerate(text.splitlines(), start=1):
        if comment or line.lstrip().startswith("<!--"):  # an HTML comment, on one line or several
            comment = "-->" not in line
            continue
        if line.startswith("#"):
            inside = line.strip() == "### Evidence"
            continue
        if not inside or not line.strip():
            continue
        m = PLAN_EVIDENCE_LINE_RX.match(line)
        if m and parse_evidence(m.group(2)) is not None:
            out.append((m.group(1), m.group(2).strip("`")))
        else:
            problems.append(f"line {n}: `{line.strip()[:70]}` is not `- <PREFIX>-R<NN>: <repo> <path>:<line> · <symbol>`")
    return out, problems


def plan_evidence(q: "Quality", ref: str, repos: dict) -> tuple[dict[str, list[str]], list[str], list[str]]:
    """The Evidence the plans of a propose give, read at the commit release.yaml records for each repo
    (`repos`: name → {commit}): requirement ID → its lines, without repeating a symbol (R81). Also the problems
    of the blocks (malformed lines) and notes on the repos that could not be read."""
    found: dict[str, list[str]] = {}
    problems = []
    plans, notes = recorded_plans(q, ref, repos)
    for name, _, fpath, text in plans:
        lines, bad = parse_plan_evidence(text)
        problems += [f"{name}:{fpath}: {b}" for b in bad]
        for rid, raw in lines:
            have = found.setdefault(rid, [])
            ev = parse_evidence(raw)
            key = (ev.repo, ev.symbol) if ev and ev.symbol else raw
            if all(((x.repo, x.symbol) if x and x.symbol else y) != key
                   for y in have for x in [parse_evidence(y)]):
                have.append(raw)
    return found, problems, notes


ENTRY_POINT_LINE_RX = re.compile(r"^-\s+(.+?)\s+→\s+(.+)$")


def parse_plan_entry_points(text: str) -> list[tuple[str, list[str]]]:
    """The `### Entry points` block of a plan (data model §4.7, R84): [(map key, [requirement IDs])]."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("#"):
            inside = line.strip() == "### Entry points"
            continue
        m = ENTRY_POINT_LINE_RX.match(line.strip()) if inside else None
        if m:
            rids = re.findall(rf"{PREFIX_RX}-R\d{{2}}", m.group(2))
            if rids:
                out.append((m.group(1).strip().strip("`"), rids))
    return out


def plan_entry_points(q: "Quality", ref: str, repos: dict) -> list[tuple[str, str, list[str]]]:
    """The entry points the plans of a propose declare, read at the commit release.yaml records for each repo:
    [(repo, map key, [requirement IDs])] (R84)."""
    plans, _ = recorded_plans(q, ref, repos)
    return [(name, key, rids) for name, _, _, text in plans for key, rids in parse_plan_entry_points(text)]


@dataclass
class Finding:
    id: str                   # T03-F1
    type: str
    blocks: bool
    text: str
    where: str
    repo: str = ""
    branch: str = ""
    date: str = ""
    author: str = ""

    @property
    def key(self) -> str:
        return f"{self.repo}:{self.id}"


def table_cells(line: str) -> list[str]:
    """The cells of a Markdown table row, stripped; `\\|` inside a cell is a literal `|`."""
    row = line.strip()
    row = row[1:] if row.startswith("|") else row
    row = row[:-1] if row.endswith("|") and not row.endswith("\\|") else row
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row)]


def table_row(*cells) -> str:
    """A Markdown table row; a `|` inside a cell is written `\\|`. A list cell is joined with commas."""
    text = [c if isinstance(c, str) else ", ".join(c) for c in cells]
    return "| " + " | ".join(re.sub(r"(?<!\\)\|", r"\\|", c) for c in text) + " |"


def parse_table(text: str) -> list[list[str]]:
    """Rows of the Markdown tables of a file, header and separator lines left out."""
    rows, header = [], True
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            header = True
            continue
        cells = table_cells(line)
        if header:
            header = False
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows


def parse_findings(text: str, repo: str = "") -> list[Finding]:
    """`_findings.md` of a code repo: | # | Type | Blocks | Finding | Where | (data model §4.7)."""
    out = []
    for cells in parse_table(text):
        if len(cells) < 4 or not FINDING_ID_RX.match(cells[0]):
            continue
        out.append(Finding(id=cells[0], type=cells[1], blocks=cells[2].lower() in ("yes", "sí", "si", "true"),
                           text=cells[3], where=cells[4] if len(cells) > 4 else "", repo=repo))
    return out



def local_branches(repo: Path) -> list[str]:
    out = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads", check=False)
    return [b for b in out.splitlines() if b]


def collect_findings(repo: Path, repo_name: str, ref: str) -> list[Finding]:
    """The findings of a propose in a code repo, from `_findings.md` on every remote branch (every local branch when
    the repo has no remote), without duplicates by ID; date and author of the commit that added each (§4.7)."""
    path = f"{plans_folder(ref)}/_findings.md"
    branches = remote_branches(repo) or local_branches(repo)
    out: dict[str, Finding] = {}
    for branch in branches:
        text = git_show(repo, branch, path)
        if not text:
            continue
        for f in parse_findings(text, repo_name):
            if f.id in out:
                continue
            log = git(repo, "log", "--reverse", "--format=%ad|%an", "--date=short", f"-S| {f.id} |", branch, "--",
                      path, check=False).splitlines()
            if log and "|" in log[0]:
                f.date, f.author = log[0].split("|", 1)
            f.branch = branch
            out[f.id] = f
    return sorted(out.values(), key=lambda f: (int(f.id[1:3]), int(f.id.split("-F", 1)[1])))


def propose_findings(q: "Quality", ref: str, do_fetch: bool = True) -> tuple[list[Finding], list[str]]:
    """Every finding of a propose in every repo its features touch (fetched first), and notes on the repos that
    could not be read."""
    found, notes = [], []
    for repo in dict.fromkeys(r for f in q.features(ref) for r in f.get("repos") or []):
        path = q.sibling(repo)
        if not (path / ".git").exists():
            notes.append(f"{repo}: not cloned, its findings are not read")
            continue
        if do_fetch and not fetch(path):
            notes.append(f"{repo}: no remote or the fetch failed; local branches read")
        found += collect_findings(path, repo, ref)
    return found, notes


DEFERRED = "Deferred:"  # how a finding left for later starts its Decision in findings.md (§4.13, R78)


def findings_rows(q: "Quality", ref: str) -> list[dict]:
    """The rows of a propose's findings.md (§4.13): key, repo, type, decision, changed, review."""
    path = q.propose_dir(ref) / "findings.md"
    if not path.exists():
        return []
    out = []
    for cells in parse_table(path.read_text(encoding="utf-8")):
        if ":" not in cells[0] or len(cells) < 4:
            continue
        cells += [""] * (6 - len(cells))
        out.append({"key": cells[0].strip("`"), "repo": cells[1], "type": cells[2], "decision": cells[3],
                    "changed": cells[4], "review": cells[5]})
    return out


def open_decisions(path: Path) -> list[str]:
    """The decisions of a propose's decisions.md still without an answer: `D<n>` rows with an empty Decision (§4.5)."""
    if not path.exists():
        return []
    return [cells[0] for cells in parse_table(path.read_text(encoding="utf-8"))
            if len(cells) >= 3 and re.fullmatch(r"D\d+", cells[0]) and cells[2] in ("", "—", "-")]


def reviewed_findings(q: "Quality", ref: str) -> set[str]:
    """`<repo>:T03-F1` keys already decided in the quality repo's findings.md (§4.13); a deferred one counts."""
    return {r["key"] for r in findings_rows(q, ref)}


def deferred_findings(q: "Quality") -> list[dict]:
    """Findings deferred by a delivered propose and not yet taken by a later one (`<ref>/<repo>:T03-F1` in its
    findings.md), each row with its `propose` (§4.13, R78)."""
    taken = {r["key"] for ref in q.propose_refs() for r in findings_rows(q, ref) if "/" in r["key"]}
    out = []
    for ref in q.propose_refs():
        if q.propose(ref).get("status") != "delivered":
            continue
        for r in findings_rows(q, ref):
            if r["decision"].startswith(DEFERRED) and "/" not in r["key"] and f"{ref}/{r['key']}" not in taken:
                out.append({**r, "propose": ref})
    return out

@dataclass
class Closing:
    """What the closing of a release refuses on, never covered by --force (data model §6, R78, R81)."""
    problems: list = field(default_factory=list)   # every one stops merge.py
    blocking: list = field(default_factory=list)   # those that are blocking findings: they stop the delivery too
    notes: list = field(default_factory=list)      # repos whose findings or plans could not be read
    writes: dict = field(default_factory=dict)     # {(ref, delta path, requirement ID): Evidence lines from the plans}


def closing_evidence(q: "Quality", ref: str, repos: dict) -> tuple[list[str], list[str], dict]:
    """The Evidence rule of the closing for one propose (R81): every new or modified requirement has Evidence in its
    delta or in a plan's `### Evidence` block at the recorded commits (`repos`: name → {commit}), one to three lines,
    and every block is well formed. (problems, notes, writes), writes as in Closing."""
    from_plans, malformed, notes = plan_evidence(q, ref, repos)
    problems = [f"{ref}: a plan's ### Evidence block, {x}" for x in malformed]
    writes = {}
    for m in q.delta(ref).modules.values():
        for r in m.new_reqs + m.mod_reqs:
            if r.evidence:
                continue
            lines = from_plans.get(r.id, [])
            if not lines:
                problems.append(f"{ref}: {r.id} has no Evidence in its delta or in any plan at the recorded commits: "
                                "the closing proposes it, with confirmation, and writes it in the delta")
            elif len(lines) > 3:
                problems.append(f"{ref}: {r.id} gets {len(lines)} Evidence lines from the plans: the owner picks at "
                                "most three, written in the delta")
            else:
                writes[(ref, m.path, r.id)] = lines
    return problems, [f"{ref}: {x}" for x in notes], writes


def closing_check(q: "Quality", rel: dict, do_fetch: bool = True) -> Closing:
    """Every rule the closing of a release checks before merging, for each of its proposes (data model §6, R78,
    R81): no finding not reviewed (a deferred one is reviewed), and the Evidence rule of closing_evidence. merge.py
    refuses on any of them and status.py --release lists them, so the two never disagree."""
    out = Closing()
    for ref in rel.get("proposes") or []:
        found, notes = propose_findings(q, ref, do_fetch)
        out.notes += [f"{ref}: {x}" for x in notes]
        reviewed = reviewed_findings(q, ref)
        for f in found:
            if f.key not in reviewed:
                text = f"{ref}: finding {f.key} not reviewed ({f.type}): a propose-review decides it first"
                out.problems.append(text)
                if f.blocks:
                    out.blocking.append(text)
        problems, notes, writes = closing_evidence(q, ref, rel.get("repos") or {})
        out.problems += problems
        out.notes += notes
        out.writes.update(writes)
    return out


# --------------------------------------------------------------------------- spec grammar

@dataclass
class Case:
    id: str
    title: str
    fields: dict = field(default_factory=dict)
    gwt: dict = field(default_factory=dict)
    points: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    contracts: list = field(default_factory=list)
    requirement: str | None = None
    section: str = ""
    lines: list = field(default_factory=list)
    line_no: int = 0

    @property
    def prefix(self) -> str:
        return self.id.split("-")[0]

    @property
    def status(self) -> str:
        return self.fields.get("Status", "Active")

    @property
    def priority(self) -> str:
        return self.fields.get("Priority", "Normal")

    @property
    def internal(self) -> bool:
        return self.fields.get("Origin", "").strip().lower() == "internal"

    @property
    def known_defect(self) -> bool:
        return self.fields.get("Type", "") == "Known defect"

    @property
    def verification(self) -> dict:
        return parse_verification(self.fields.get("Verification", ""))


@dataclass
class Requirement:
    id: str
    title: str
    fields: dict = field(default_factory=dict)
    cases: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    points: list = field(default_factory=list)
    section: str = ""
    lines: list = field(default_factory=list)
    line_no: int = 0

    @property
    def status(self) -> str:
        return self.fields.get("Status", "Active")

    @property
    def kind(self) -> str:
        """`Non-functional` in section 5, else `Functional`; a delta says it with `Kind` (§4.18)."""
        if self.fields.get("Kind"):
            return self.fields["Kind"]
        return "Non-functional" if section_no(self.section) == 5 else "Functional"


@dataclass
class Decision:
    """A design decision of a module (`<PREFIX>-D<NN>`, spec section 6)."""
    id: str
    title: str
    fields: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    points: list = field(default_factory=list)
    section: str = ""
    lines: list = field(default_factory=list)
    line_no: int = 0

    @property
    def status(self) -> str:
        return self.fields.get("Status", "Active")


@dataclass
class Question:
    id: str
    ask: str              # owner | client
    text: str
    affects: list
    line_no: int = 0


@dataclass
class Evidence:
    repo: str
    path: str
    line: int
    symbol: str
    sha: str = ""          # the commit where the line is valid; empty in a plan's block or a delta (§4.18)


def parse_evidence(raw: str) -> Evidence | None:
    """`<repo>@<sha7> <path>:<line> · <symbol>`, or without `@<sha>` in plans and deltas (data model §4.18)."""
    m = EVIDENCE_RX.match(raw.strip().strip("`"))
    if not m:
        return None
    return Evidence(repo=m.group(1), path=m.group(3), line=int(m.group(4)), symbol=(m.group(5) or "").strip(),
                    sha=m.group(2) or "")


@dataclass
class KnownDefect:
    """A known defect (section 8): what the code does wrong today, numbered with the cases (§4.18)."""
    id: str
    title: str
    fields: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    points: list = field(default_factory=list)
    section: str = ""
    lines: list = field(default_factory=list)
    line_no: int = 0
    known_defect = True
    status = "Active"

    @property
    def affects(self) -> list[str]:
        return [x.strip() for x in self.fields.get("Affects", "").split(",") if x.strip()]


@dataclass
class Parameter:
    """A value that changes without a release (section 3 → `### Parameters`, §4.2)."""
    id: str
    title: str
    fields: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    points: list = field(default_factory=list)
    section: str = ""
    lines: list = field(default_factory=list)
    line_no: int = 0
    status = "Active"

    @property
    def affects(self) -> list[str]:
        return ID_IN_TEXT_RX.findall(self.fields.get("Affects", ""))

    @property
    def asks_client(self) -> bool:
        """`Production: Ask: client`, unless it cites an open question that already asks it (§4.16)."""
        value = self.fields.get("Production", "")
        return value.startswith("Ask: client") and not re.search(r"-Q\d{2}", value)


@dataclass
class Obsolete:
    id: str
    title: str
    when: str
    line_no: int = 0


@dataclass
class HistoryRow:
    date: str
    source: str
    change: str
    ids: list
    line_no: int = 0


@dataclass
class Spec:
    path: Path
    prefix: str
    name: str
    preamble: list = field(default_factory=list)
    sections: list = field(default_factory=list)  # [(heading, [raw lines])] for the text of each section
    platforms: list = field(default_factory=list)  # the `Platforms` header (§4.2)
    requirements: list = field(default_factory=list)
    loose_cases: list = field(default_factory=list)  # cases outside a requirement: only while migrating
    decisions: list = field(default_factory=list)    # section 6
    questions: list = field(default_factory=list)    # section 9
    concepts: list = field(default_factory=list)     # section 3: [(name, meaning)]
    params: list = field(default_factory=list)       # section 3 → Parameters
    defects: list = field(default_factory=list)      # section 8
    obsolete: list = field(default_factory=list)     # section 10
    rows: list = field(default_factory=list)         # section 11
    leftovers: list = field(default_factory=list)    # format 1 lines, accepted only while migrating (§4.2)
    problems: list = field(default_factory=list)

    def all_cases(self) -> list[Case]:
        out = [c for r in self.requirements for c in r.cases]
        return out + list(self.loose_cases)

    def case(self, cid: str) -> Case | None:
        return next((c for c in self.all_cases() if c.id == cid), None)

    def requirement(self, rid: str) -> Requirement | None:
        return next((r for r in self.requirements if r.id == rid), None)

    def parameters(self) -> list[Parameter]:
        return list(self.params)

    def known_defects(self) -> list[KnownDefect]:
        return list(self.defects)

    def history(self) -> list[HistoryRow]:
        return list(self.rows)


def parse_verification(raw: str) -> dict:
    """`Backend: Automated · Android: Manual` or `Backend · Android` → {platform: mode or None}."""
    out = {}
    for part in [p.strip() for p in raw.split("·") if p.strip()]:
        if ":" in part:
            plat, mode = [x.strip() for x in part.split(":", 1)]
            out[plat] = mode or None
        else:
            out[part] = None
    return out


def _list_of(item, label: str) -> list:
    """The list a sub-item field fills; a Contract outside a case is kept nowhere."""
    if label == "Verification points":
        return item.points
    if label == "Contract":
        return getattr(item, "contracts", [])
    return getattr(item, "evidence", [])


def contract_path(line: str) -> str | None:
    """The path relative to contracts/ a Contract line names (its first `…`), or None."""
    m = re.search(r"`([^`]+)`", line)
    return m.group(1).strip().removeprefix("contracts/") if m else None


def contract_paths(case) -> list[str]:
    """Paths relative to contracts/ named by a case's Contract lines."""
    return [p for p in map(contract_path, case.contracts) if p]


def _parse_item_body(lines, start, language, item, problems, where):
    """Fill fields / Given-When-Then / verification points of an item from its body lines."""
    gwt_labels = GWT_LABELS.get(language, GWT_LABELS["es"])
    current_list = None
    for offset, line in enumerate(lines):
        n = start + offset
        if not line.strip():
            current_list = None
            continue
        m_sub = SUBITEM_RX.match(line)
        if m_sub and current_list is not None:
            current_list.append(m_sub.group(1).strip())
            continue
        m_int = FIELD_INTERNAL_RX.match(line)
        if m_int:
            label, value = m_int.group(1).strip(), m_int.group(2).strip()
            if label in LIST_FIELDS:
                target = _list_of(item, label)
                target[:] = [value] if value else []
                item.fields[label] = value
                current_list = target
            else:
                item.fields[label] = value
                current_list = None
            continue
        m_field = FIELD_RX.match(line)
        if m_field:
            label, value = m_field.group(1).strip(), m_field.group(2).strip()
            item.fields[label] = value
            current_list = None
            if label in LIST_FIELDS:   # format 1 wrote `- **Contract:**`: read it, and say how format 2 writes it
                target = _list_of(item, label)
                target[:] = [value] if value else []
                current_list = target
                problems.append(f"{where}:{n}: {item.id}: `- **{label}:**` is internal, "
                                f"write `- **{label}** (internal):` (data model §4.18)")
            continue
        m_novalue = FIELD_NOVALUE_RX.match(line)
        if m_novalue and m_novalue.group(1).strip() in LIST_FIELDS:
            label = m_novalue.group(1).strip()
            target = _list_of(item, label)
            target[:] = []
            item.fields[label] = ""
            current_list = target
            continue
        m_gwt = GWT_RX.match(line)
        if m_gwt and isinstance(item, Case) and m_gwt.group(1) in gwt_labels:
            item.gwt[m_gwt.group(1)] = m_gwt.group(2).strip()
            current_list = None
            continue
        current_list = None
        if line.lstrip().startswith("- **") or line.lstrip().startswith("<"):
            if not line.lstrip().startswith("<"):
                problems.append(f"{where}:{n}: unrecognised line in {item.id}: {line.strip()[:80]}")


def _split_items(lines):
    """Yield ('heading', level, text, line_no) and ('item', level, id, title, body_lines, line_no)."""
    i = 0
    while i < len(lines):
        line = lines[i]
        m = HEADING_ITEM_RX.match(line)
        if m:
            body_start = i + 1
            j = body_start
            while j < len(lines) and not lines[j].startswith("#"):
                j += 1
            yield ("item", len(m.group(1)), m.group(2), m.group(3), lines[body_start:j], i + 1, lines[i:j])
            i = j
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            yield ("heading", level, line.lstrip("#").strip(), i + 1, None, None, [line])
        else:
            yield ("text", 0, line, i + 1, None, None, [line])
        i += 1


def section_no(heading: str) -> int:
    head = heading.split(".", 1)[0].strip()
    return int(head) if head.isdigit() else 0


def parse_spec(path: Path, language: str, text: str | None = None) -> Spec:
    """A spec of the catalog in format 2 (data model §4.2); `text` parses another version of it (e.g. from
    `git show`) as if it were `path`."""
    if text is None:
        text = path.read_text(encoding="utf-8") if path.exists() else ""
    lines = text.splitlines()
    prefix = path.stem
    title = next((l for l in lines if l.startswith("# ")), f"# {prefix}")
    name = title[2:].split("—", 1)[-1].strip() if "—" in title else title[2:].strip()
    spec = Spec(path=path, prefix=prefix, name=name)
    for n, line in enumerate(lines, start=1):
        if line.startswith("## "):
            break
        m = re.match(r"^>\s*\*\*Platforms:\*\*\s*(.*)$", line)
        if m:
            spec.platforms = [p.strip() for p in m.group(1).split("·") if p.strip()]
        elif line.startswith("> **Baseline"):
            spec.leftovers.append(f"{path.name}:{n}: a `Baseline` line (format 1)")
    section = ""
    current_req: Requirement | None = None
    for kind, level, a, b, body, line_no, raw in _split_items(lines):
        no = section_no(section)
        if kind == "heading":
            if level == 2:
                section = a
                current_req = None
                spec.sections.append((a, []))
                if section_no(a) == 7:
                    spec.leftovers.append(f"{path.name}:{line_no}: a written section 7 (it is generated)")
            elif level == 1:
                spec.preamble.append(raw[0])
            elif spec.sections:
                spec.sections[-1][1].append(raw[0])
            continue
        if kind == "text":
            line = raw[0]
            if not spec.sections:
                spec.preamble.append(line)
                continue
            spec.sections[-1][1].append(line)
            if no == 3 and (mc := CONCEPT_RX.match(line)):
                spec.concepts.append((mc.group(1).strip(), mc.group(2).strip()))
            elif no == 9:
                mq = QUESTION_RX.match(line)
                if mq:
                    affects = [x.strip() for x in (mq.group(4) or "").split(",") if x.strip()]
                    spec.questions.append(Question(id=mq.group(1), ask=mq.group(2), text=mq.group(3).strip(),
                                                   affects=affects, line_no=line_no))
                elif line.startswith("- **"):
                    spec.problems.append(f"{path.name}:{line_no}: open question not in the form "
                                         "`- **<PREFIX>-Q<NN>** · Ask: owner|client · <question> · Affects: <IDs>`")
            elif no == 10 and line.strip():
                mo = OBSOLETE_RX.match(line)
                if mo:
                    spec.obsolete.append(Obsolete(id=mo.group(1), title=mo.group(2), when=mo.group(3), line_no=line_no))
                else:
                    spec.problems.append(f"{path.name}:{line_no}: obsolete item not in the form "
                                         "`- <ID> · <title> · obsolete <release-id> (<reference>)`")
            elif no == 11 and line.startswith("|"):
                cells = table_cells(line)
                if len(cells) == 4 and cells[0] not in ("Date",) and not set(cells[0]) <= {"-", ":"}:
                    ids = ["*"] if cells[3] == "*" else ID_IN_TEXT_RX.findall(cells[3])
                    spec.rows.append(HistoryRow(date=cells[0], source=cells[1], change=cells[2], ids=ids, line_no=line_no))
                elif len(cells) != 4:
                    spec.problems.append(f"{path.name}:{line_no}: History row without its four columns")
            continue
        item_id, item_title = a, b
        if DEC_ID_RX.match(item_id):
            item = Decision(id=item_id, title=item_title, section=section, lines=raw, line_no=line_no)
            _parse_item_body(body, line_no + 1, language, item, spec.problems, path.name)
            spec.decisions.append(item)
            current_req = None
        elif PARAM_ID_RX.match(item_id):
            item = Parameter(id=item_id, title=item_title, section=section, lines=raw, line_no=line_no)
            _parse_item_body(body, line_no + 1, language, item, spec.problems, path.name)
            spec.params.append(item)
            current_req = None
        elif REQ_ID_RX.match(item_id):
            item = Requirement(id=item_id, title=item_title, section=section, lines=raw, line_no=line_no)
            _parse_item_body(body, line_no + 1, language, item, spec.problems, path.name)
            spec.requirements.append(item)
            current_req = item
        elif level == 3:
            item = KnownDefect(id=item_id, title=item_title, section=section, lines=raw, line_no=line_no)
            _parse_item_body(body, line_no + 1, language, item, spec.problems, path.name)
            spec.defects.append(item)
            current_req = None
        else:
            item = Case(id=item_id, title=item_title, section=section, lines=raw, line_no=line_no)
            _parse_item_body(body, line_no + 1, language, item, spec.problems, path.name)
            if current_req is not None and no in (4, 5):
                item.requirement = current_req.id
                current_req.cases.append(item)
            else:
                spec.loose_cases.append(item)
                spec.leftovers.append(f"{path.name}:{line_no}: {item_id} is a case outside a requirement")
        for label in FORMAT1_FIELDS:
            if label in item.fields:
                spec.leftovers.append(f"{path.name}:{line_no}: {item_id} has `{label}` (format 1)")
    return spec


@dataclass
class DeltaModule:
    """One module of a propose's delta, its items in buckets derived from their `Delta:` (data model §4.4, R83)."""
    prefix: str
    path: Path | None = None                              # spec-deltas/delta_<PREFIX>.md
    new_reqs: list = field(default_factory=list)        # written whole, with their new cases in .cases
    mod_reqs: list = field(default_factory=list)        # patches
    removed_reqs: list = field(default_factory=list)
    new_cases: list = field(default_factory=list)       # cases outside a new requirement
    mod_cases: list = field(default_factory=list)       # patches, or a known defect's full case
    removed_cases: list = field(default_factory=list)
    new_decisions: list = field(default_factory=list)
    mod_decisions: list = field(default_factory=list)
    removed_decisions: list = field(default_factory=list)
    new_defects: list = field(default_factory=list)
    mod_defects: list = field(default_factory=list)
    removed_defects: list = field(default_factory=list)
    new_params: list = field(default_factory=list)
    mod_params: list = field(default_factory=list)
    removed_params: list = field(default_factory=list)
    concepts: list = field(default_factory=list)        # [(name, meaning)]; meaning "(removed)" deletes it
    purpose: list = field(default_factory=list)
    scope: list = field(default_factory=list)

    def buckets(self) -> list[list]:
        return [self.new_reqs, self.mod_reqs, self.removed_reqs, self.new_cases, self.mod_cases, self.removed_cases,
                self.new_decisions, self.mod_decisions, self.removed_decisions, self.new_defects, self.mod_defects,
                self.removed_defects, self.new_params, self.mod_params, self.removed_params]


@dataclass
class Delta:
    path: Path
    modules: dict = field(default_factory=dict)  # prefix → DeltaModule
    problems: list = field(default_factory=list)

    def module(self, prefix: str) -> DeltaModule:
        return self.modules.setdefault(prefix, DeltaModule(prefix))

    @property
    def features(self) -> dict:
        """Case or removed requirement ID → its feature (`Feature: T<NN>`, data model §4.4)."""
        return {it.id: it.fields["Feature"].strip() for it in self.assigned_items() if it.fields.get("Feature")}

    def assigned_items(self) -> list:
        """Every item that must carry a Feature: new, modified and removed cases, removed requirements."""
        out = []
        for m in self.modules.values():
            out += [c for r in m.new_reqs for c in r.cases]
            out += m.new_cases + m.mod_cases + m.removed_cases + m.removed_reqs
        return out

    def path_of(self, item_id: str) -> Path | None:
        prefix = item_id.split("-", 1)[0]
        mod = self.modules.get(prefix)
        return mod.path if mod else None

    def propose_cases(self) -> list[Case]:
        """New and modified cases (the cases of new requirements included), as written in the delta."""
        out = []
        for m in self.modules.values():
            for r in m.new_reqs:
                out += r.cases
            out += m.new_cases + m.mod_cases
        return out

    def new_case_ids(self) -> set:
        out = set()
        for m in self.modules.values():
            for r in m.new_reqs:
                out |= {c.id for c in r.cases}
            out |= {c.id for c in m.new_cases} | {k.id for k in m.new_defects}
        return out

    def changed_ids(self) -> set:
        out = set()
        for m in self.modules.values():
            for coll in m.buckets():
                for it in coll:
                    out.add(it.id)
                    out |= {c.id for c in getattr(it, "cases", [])}
        return out

    def removed_case_ids(self) -> set:
        return {c.id for m in self.modules.values() for c in m.removed_cases}


DELTA_MARKS = ("new", "modified", "removed")
NOT_PATCHED = ("Delta", "Change", "Feature", "Origin", "Requirement", "Reason", "Kind")


def _delta_only(item) -> tuple:
    """Fields a delta item carries that are not the item's own (a design decision's `Reason` is its own)."""
    return tuple(x for x in NOT_PATCHED if not (x == "Reason" and isinstance(item, Decision)))


def parse_delta(path: Path, language: str) -> Delta:
    """One delta file: every item says `Delta: new · modified · removed`; the kind comes from the ID, and the heading
    level tells a case (`####`) from a known defect (`###`). Headings without an ID only group (data model §4.4)."""
    delta = Delta(path=path)
    if not path.exists():
        return delta
    lines = path.read_text(encoding="utf-8").splitlines()
    module: DeltaModule | None = None
    current_req: Requirement | None = None
    in_text = None
    for kind, level, a, b, body, line_no, raw in _split_items(lines):
        if kind == "heading":
            if level == 1:
                continue
            if level == 2 and re.fullmatch(PREFIX_RX, a.strip()):
                module = delta.module(a.strip())
                module.path = path
                current_req, in_text = None, None
                continue
            if module is None:
                continue
            word = a.strip().lower()
            in_text = {"purpose": module.purpose, "scope": module.scope, "domain concepts": "concepts"}.get(word)
            if level == 3:
                current_req = None
            continue
        if kind == "text":
            if in_text == "concepts":
                mc = CONCEPT_RX.match(raw[0])
                if mc:
                    module.concepts.append((mc.group(1).strip(), mc.group(2).strip()))
                elif raw[0].strip():
                    delta.problems.append(f"{path.name}:{line_no}: a domain concept is `- **<Name>** — <meaning>`")
            elif in_text is not None:
                in_text.append(raw[0])
            continue
        if module is None:
            delta.problems.append(f"{path.name}:{line_no}: {a} is outside a `## <PREFIX>` module section")
            continue
        item_id = a
        if DEC_ID_RX.match(item_id):
            item = Decision(id=item_id, title=b, lines=raw, line_no=line_no)
        elif PARAM_ID_RX.match(item_id):
            item = Parameter(id=item_id, title=b, lines=raw, line_no=line_no)
        elif REQ_ID_RX.match(item_id):
            item = Requirement(id=item_id, title=b, lines=raw, line_no=line_no)
        elif level == 3:
            item = KnownDefect(id=item_id, title=b, lines=raw, line_no=line_no)
        else:
            item = Case(id=item_id, title=b, lines=raw, line_no=line_no)
        _parse_item_body(body, line_no + 1, language, item, delta.problems, path.name)
        mark = (item.fields.get("Delta") or "").strip().lower()
        if mark not in DELTA_MARKS:
            delta.problems.append(f"{path.name}:{line_no}: {item_id} needs `- **Delta:** new · modified · removed`")
            mark = "new"
        n = DELTA_MARKS.index(mark)
        if isinstance(item, Requirement):
            [module.new_reqs, module.mod_reqs, module.removed_reqs][n].append(item)
            current_req = item if mark != "removed" else None
            continue
        if isinstance(item, Case):
            item.requirement = (item.fields.get("Requirement") or "").strip() or (current_req.id if current_req else None)
            if current_req is not None and mark == "new" and current_req in module.new_reqs \
                    and item.requirement == current_req.id:
                current_req.cases.append(item)
            else:
                [module.new_cases, module.mod_cases, module.removed_cases][n].append(item)
            continue
        current_req = None
        if isinstance(item, Decision):
            [module.new_decisions, module.mod_decisions, module.removed_decisions][n].append(item)
        elif isinstance(item, Parameter):
            [module.new_params, module.mod_params, module.removed_params][n].append(item)
        else:
            [module.new_defects, module.mod_defects, module.removed_defects][n].append(item)
    return delta


def apply_patch(base, patch):
    """The item a delta leaves (data model §4.4, R83): `patch` written whole when there is no `base`; a field it
    writes replaces the base's (lists whole), `(removed)` deletes one, `Priority: Normal` takes the default back.
    A known defect turned into a case is no patch: the case replaces it whole."""
    import copy
    if base is None or patch is None:
        return copy.deepcopy(patch if patch is not None else base)
    if isinstance(base, KnownDefect) and isinstance(patch, Case):
        out = copy.deepcopy(patch)
        out.fields = {k: v for k, v in out.fields.items() if k not in _delta_only(out)}
        return out
    out = copy.deepcopy(base)
    out.title = patch.title or base.title
    for label, value in patch.fields.items():
        if label in _delta_only(patch):
            continue
        if value.strip() == "(removed)" or (label == "Priority" and value.strip() == "Normal"):
            out.fields.pop(label, None)
            if label in LIST_FIELDS:
                _list_of(out, label)[:] = []
            continue
        out.fields[label] = value
        if label in LIST_FIELDS:
            _list_of(out, label)[:] = list(_list_of(patch, label))
    for label, value in getattr(patch, "gwt", {}).items():
        out.gwt[label] = value
    if isinstance(patch, Case) and patch.fields.get("Requirement"):
        out.requirement = patch.fields["Requirement"].strip()
    return out


FIELD_ORDER = {
    "Requirement": ("Statement", "Evidence"),
    "Case": ("Type", "Priority", "GWT", "Verification", "Verification points", "Contract"),
    "KnownDefect": ("Today", "Expected", "Evidence", "Affects"),
    "Parameter": ("Where", "Default", "Production", "Affects"),
    "Decision": ("Decision", "Reason", "Source", "Affects"),
}


def render_item(item, language: str) -> list[str]:
    """An item of the catalog written back from its fields, in the order of §4.18, with what the catalog never
    carries (Delta, Feature, Origin, Requirement, Change, Reason, Kind) left out."""
    kind = type(item).__name__
    level = "####" if kind in ("Case", "Parameter") else "###"
    out = [f"{level} {item.id} · {item.title}"]
    order = list(FIELD_ORDER.get(kind, ()))
    order += [k for k in item.fields if k not in order and k not in _delta_only(item)]
    gwt_labels = GWT_LABELS.get(language, GWT_LABELS["en"])
    for label in order:
        if label == "GWT":
            out += [f"- **{g}** {item.gwt[g]}" for g in gwt_labels if g in getattr(item, "gwt", {})]
            continue
        if label in LIST_FIELDS:
            values = list(_list_of(item, label))
            if not values:
                continue
            if len(values) == 1 and label != "Verification points":
                out.append(f"- **{label}** (internal): {values[0]}")
            else:
                out += [f"- **{label}** (internal):"] + [f"  - {v}" for v in values]
            continue
        if label in item.fields and item.fields[label] != "":
            out.append(f"- **{label}:** {item.fields[label]}")
    return out


def feature_automated(q: "Quality", ref: str, fid: str, platforms: list) -> dict[str, list[str]]:
    """The new and modified cases of a propose's feature that are Automated on any of these platforms: case ID →
    its platforms, read from the version the delta leaves (§4.4). Known defects are never expected checks (R77)."""
    specs, out = q.specs(), {}
    for case in q.delta(ref).propose_cases():
        if (case.fields.get("Feature") or "").strip() != fid:
            continue
        ver = resolved(specs, case).verification
        plats = [p for p, mode in ver.items() if mode == "Automated" and p in platforms]
        if plats:
            out[case.id] = plats
    return out


def catalog_item(specs: dict, item_id: str):
    """The catalog's item with this ID (requirement, case, known defect, decision or parameter), or None."""
    spec = specs.get(item_id.split("-", 1)[0])
    if not spec:
        return None
    for coll in (spec.requirements, spec.all_cases(), spec.defects, spec.decisions, spec.params):
        for it in coll:
            if it.id == item_id:
                return it
    return None


def resolved(specs: dict, item):
    """The version a delta item leaves: the catalog's patched by it (§4.4)."""
    return apply_patch(catalog_item(specs, item.id), item)


def parse_deltas(folder: Path, language: str) -> Delta:
    """The deltas of a propose read as one; each file must hold exactly the module of its name (data model §4.4)."""
    delta = Delta(path=folder)
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        m = DELTA_FILE_RX.match(path.name)
        if not m:
            delta.problems.append(f"spec-deltas/{path.name}: a delta file is named delta_<PREFIX>.md")
            continue
        one = parse_delta(path, language)
        delta.problems += one.problems
        if list(one.modules) != [m.group(1)]:
            found = ", ".join(one.modules) or "none"
            delta.problems.append(f"spec-deltas/{path.name}: must hold one `## {m.group(1)}` section (found: {found})")
        for prefix, mod in one.modules.items():
            if prefix in delta.modules:
                delta.problems.append(f"spec-deltas/{path.name}: module {prefix} is already in another delta file")
                continue
            delta.modules[prefix] = mod
    return delta


def reserved_ids(q: "Quality") -> set[str]:
    """Every ID of the product that is never reused (data model §2): the items, open questions, obsolete lines and
    History IDs of every spec, the items of every propose's deltas whatever its status, and the IDs of the
    `spec-delta.md` of every 0.5.x `feature/<ref>/` still in the repo (format 1, read as text). Only where an ID is
    born or kept counts: an ID merely cited (a typo, a renumbered item) reserves nothing."""
    out: set[str] = set()
    for spec in q.specs().values():
        out |= {i.id for i in (*spec.requirements, *spec.all_cases(), *spec.decisions, *spec.params, *spec.defects,
                               *spec.questions, *spec.obsolete)}
        out |= {i for row in spec.rows for i in row.ids if i != "*"}
    for path in sorted((q.root / "propose").glob("*/spec-deltas/*.md")):
        for m in parse_delta(path, q.language).modules.values():
            for it in (x for coll in m.buckets() for x in coll):
                out |= {it.id} | {c.id for c in getattr(it, "cases", [])}
    for path in sorted((q.root / "feature").glob("*/spec-delta.md")):
        out |= set(ID_IN_TEXT_RX.findall(path.read_text(encoding="utf-8")))
    return out


def next_ids(q: "Quality", prefix: str) -> list[str]:
    """The next free ID of each kind in a module (requirement, case, decision, parameter, question): after the highest
    one reserved (reserved_ids, data model §2)."""
    taken = [i.split("-", 1)[1] for i in reserved_ids(q) if i.startswith(f"{prefix}-")]
    out = []
    for letter, width in (("R", 2), ("", 3), ("D", 2), ("P", 2), ("Q", 2)):
        nums = [int(t[len(letter):]) for t in taken if re.fullmatch(rf"{letter}\d{{{width}}}", t)]
        out.append(f"{prefix}-{letter}{max(nums, default=0) + 1:0{width}d}")
    return out


# --------------------------------------------------------------------------- results

@dataclass
class TestResult:
    name: str
    classname: str
    status: str  # passed | failed | skipped
    ids: list


def parse_junit(path: Path, id_rx: re.Pattern) -> list[TestResult]:
    out = []
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return out
    for tc in root.iter("testcase"):
        name = tc.get("name") or ""
        classname = tc.get("classname") or ""
        if tc.find("failure") is not None or tc.find("error") is not None:
            status = "failed"
        elif tc.find("skipped") is not None:
            status = "skipped"
        else:
            status = "passed"
        ids = sorted({f"{m.group(1)}-{m.group(2)}" for m in id_rx.finditer(name)})
        out.append(TestResult(name=name, classname=classname, status=status, ids=ids))
    return out


@dataclass
class Run:
    repo: str
    path: Path            # run.yaml
    data: dict
    tests: list
    counts: bool = False
    why_not: str = ""

    @property
    def name(self) -> str:
        return self.path.parent.name


def norm_test_name(name: str | None) -> str:
    """A test name as the JUnit XML gives it, without the trailing `()` some runners add."""
    return re.sub(r"\(\)$", "", (name or "").strip())


def test_links(q: Quality) -> dict:
    """(repo, classname, test name) → case IDs, from the approved `link` rows of specs/_tests.yaml (data model §4.17).

    A link lets an existing test count for its cases without renaming it: its name keeps its history.
    """
    data = load_yaml(q.root / "specs" / "_tests.yaml", {}) or {}
    out: dict = {}
    for row in data.get("tests") or []:
        if row.get("action") != "link" or not row.get("approved"):
            continue
        key = (row.get("repo"), row.get("classname") or "", norm_test_name(row.get("name")))
        out[key] = sorted(set(out.get(key, [])) | set(row.get("cases") or []))
    return out


def link_ids(tests: list[TestResult], repo: str, links: dict) -> list[TestResult]:
    """Add to each test the cases it is linked to (ID in the name and links both count)."""
    for t in tests:
        extra = links.get((repo, t.classname, norm_test_name(t.name)))
        if extra:
            t.ids = sorted(set(t.ids) | set(extra))
    return tests


def stale_links(q: Quality, runs: list) -> list[str]:
    """Approved `link` rows of specs/_tests.yaml whose test did not run in any run that counts of its repo: a plan
    rewrote it with the case ID in its name, or it was removed. The row counts for nothing; the closing of deliver
    removes it (data model §4.17)."""
    ran: dict = {}
    for r in runs:
        if r.counts:
            ran.setdefault(r.repo, set()).update((t.classname, norm_test_name(t.name)) for t in r.tests)
    out = []
    for repo, classname, name in sorted(test_links(q)):
        if repo in ran and (classname, name) not in ran[repo]:
            out.append(f"specs/_tests.yaml: the link {repo} {classname} · {name} matched no test of this release's "
                       "run (renamed with its case ID, or removed): remove the row")
    return out


def load_runs(q: Quality, rid: str) -> list[Run]:
    """Every run of a release: release/<id>/test-results/<repo>/<run>/run.yaml + its JUnit XML."""
    base = q.release_dir(rid) / "test-results"
    rel = q.release(rid)
    rel_repos = rel.get("repos", {}) or {}
    id_rx = test_id_regex(q.prefixes)
    links = test_links(q)
    runs = []
    if not base.is_dir():
        return runs
    for run_yaml in sorted(base.glob("*/*/run.yaml")) + sorted(base.glob("*/run.yaml")):
        repo = run_yaml.parent.parent.name if run_yaml.parent.parent != base else run_yaml.parent.name
        data = load_yaml(run_yaml, {}) or {}
        xmls = sorted(p for p in run_yaml.parent.rglob("*.xml"))
        repo = data.get("repo") or repo
        tests = link_ids([t for x in xmls for t in parse_junit(x, id_rx)], repo, links)
        run = Run(repo=repo, path=run_yaml, data=data, tests=tests)
        run.counts, run.why_not = _run_counts(run, rel_repos, q)
        runs.append(run)
    return runs


def _run_counts(run: Run, rel_repos: dict, q: Quality) -> tuple[bool, str]:
    sut = run.data.get("system_under_test") or {}
    checks = dict(sut) if sut else {run.repo: run.data.get("commit")}
    if q is not None and q.product.get("profile") == "internal":
        # Legacy run.yaml metadata provides no trustworthy link to the process or candidate.
        return False, "internal release evidence requires a verified run manifest"
    for repo, commit in checks.items():
        want = (rel_repos.get(repo) or {}).get("commit")
        if not want:
            return False, f"{repo} is not in release.yaml"
        if not commit or not (str(commit).startswith(str(want)) or str(want).startswith(str(commit))):
            return False, f"{repo} ran at {commit}, release.yaml says {want}"
    return True, ""


def run_platforms(run: Run, q: Quality) -> list[str]:
    plats = run.data.get("platforms")
    if plats:
        return list(plats)
    return list(q.repo(run.repo).get("platforms", []))


# --------------------------------------------------------------------------- html

def case_sentence(case, language: str) -> str:
    """`Dado X, cuando Y, entonces Z` from a case's Given/When/Then."""
    labels = GWT_LABELS.get(language, GWT_LABELS["en"])
    parts = []
    for i, label in enumerate(labels):
        if label in case.gwt:
            parts.append(f"{label if i == 0 else label.lower()} {case.gwt[label]}")
    return ", ".join(parts)


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def md_inline(text: str) -> str:
    """Escape, then render **bold**, `code` and "quotes" kept as they are."""
    out = esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"`(.+?)`", r"<code>\1</code>", out)
    return out


def template_part(name: str, tag: str) -> str:
    """The <style> or <script> block of one of the plugin's HTML templates."""
    path = Path(__file__).resolve().parent.parent / "templates" / name
    text = path.read_text(encoding="utf-8")
    m = re.search(rf"<{tag}>.*?</{tag}>", text, flags=re.S)
    return m.group(0) if m else ""


def html_page(lang: str, title: str, template: str, body: str, script: bool = False) -> str:
    """A self-contained HTML page for the client: the <style> (and, with `script`, the <script>) of the template
    inlined around `body`. `title` is already escaped."""
    tail = f"{template_part(template, 'script')}\n" if script else ""
    return (f'<!doctype html>\n<html lang="{lang}">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{title}</title>\n{template_part(template, "style")}\n</head>\n<body>{body}\n{tail}</body>\n</html>\n')


PLATFORM_NAMES = {"es": {"Backend": "Servidor", "Infra": "Infraestructura"},
                  "en": {"Backend": "Server", "Infra": "Infrastructure"}}


def platform_name(platform: str, language: str) -> str:
    """A platform as the client reads it (proposal, quality report)."""
    return PLATFORM_NAMES.get(language, {}).get(platform, platform)


def gwt_html(case, labels, upto: int = 3) -> str:
    """The Given/When/Then of a case as a <dl>, the first `upto` labels."""
    return '<dl class="gwt">' + "".join(f"<dt>{esc(l)}</dt><dd>{md_inline(case.gwt[l])}</dd>"
                                       for l in labels[:upto] if l in case.gwt) + "</dl>"


def change_html(before_label: str, before: str, after_label: str, after: str) -> str:
    """A before / after block; `before` and `after` are already HTML."""
    return (f'<div class="change"><div><b>{before_label}</b>{before}</div>'
            f'<div><b>{after_label}</b>{after}</div></div>')


def case_change_html(old, case, language: str, before_label: str, after_label: str) -> str:
    """A modified case for the client: Given and When once with the Then before and after when only the Then
    changes, the whole sentence before and after otherwise (proposal, quality report)."""
    labels = GWT_LABELS.get(language, GWT_LABELS["en"])
    if all(old.gwt.get(l) == case.gwt.get(l) for l in labels[:2]):
        return gwt_html(case, labels, 2) + change_html(before_label, md_inline(old.gwt.get(labels[2], "")),
                                                       after_label, md_inline(case.gwt.get(labels[2], "")))
    return change_html(before_label, md_inline(case_sentence(old, language)),
                       after_label, md_inline(case_sentence(case, language)))


MONTHS = {
    "es": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}


def human_date(value, language: str) -> str:
    if not value:
        return ""
    text = str(value)
    try:
        d = _dt.date.fromisoformat(text[:10]) if "-" in text else _dt.datetime.strptime(text[:8], "%Y%m%d").date()
    except ValueError:
        return text
    months = MONTHS.get(language, MONTHS["en"])
    return f"{d.day} {months[d.month - 1]} {d.year}"


def rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)

