# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""End-to-end check of the plugin scripts on the fixture product (incidencias).

    uv run tests/test_scripts.py [--keep]

Copies tests/fixture to a temporary folder (the fixture itself is never written), turns every repo
into a git repo, puts the real commits into release.yaml and run.yaml, and runs each script the way
the skills do. --keep leaves the temporary folder and prints its path.
"""
from __future__ import annotations

import argparse
import datetime
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parent.parent
FIXTURE = SCRIPTS / "tests" / "fixture"
PROPOSE = "20261103-fotos-incidencia"
RELEASE = "20261215"
FAILED: list[str] = []


def run(*args, cwd=None, expect=0) -> str:
    res = subprocess.run([sys.executable, *map(str, args)], cwd=cwd, capture_output=True, text=True)
    out = res.stdout + res.stderr
    if expect is not None and res.returncode != expect:
        raise AssertionError(f"{Path(str(args[0])).name} exited {res.returncode}, expected {expect}:\n{out}")
    return out


def git(repo: Path, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def commit_all(repo: Path, message: str = "fixture") -> str:
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def check(name: str):
    def wrap(fn):
        def inner(*a):
            try:
                fn(*a)
                print(f"  OK    {name}")
            except Exception as e:  # noqa: BLE001
                FAILED.append(name)
                print(f"  FAIL  {name}\n        {str(e).replace(chr(10), chr(10) + '        ')}")
        return inner
    return wrap


def setup(root: Path) -> Path:
    shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
    shas = {}
    for name in ("incidencias-backend", "incidencias-app"):
        git(root / name, "init", "-q")
        shas[name] = commit_all(root / name)
    q = root / "incidencias-quality"
    for p in [*q.rglob("*.yaml"), *q.rglob("*.md")]:
        text = p.read_text(encoding="utf-8")
        text = text.replace("COMMIT_BACKEND", shas["incidencias-backend"]).replace("COMMIT_APP", shas["incidencias-app"])
        p.write_text(text, encoding="utf-8")
    git(q, "init", "-q")
    close_propose(q, PROPOSE)
    return q


def close_propose(q: Path, ref: str) -> str:
    """Commit the closed content, then record its SHA in closed.commit in a second commit (data model §4.3)."""
    sha = commit_all(q, f"docs(propose): close {ref}")
    path = q / "propose" / ref / "propose.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("closed:\n", f"closed:\n  commit: {sha}\n", 1), encoding="utf-8")
    commit_all(q, f"chore(propose): record the closing commit of {ref}")
    return sha


def s(name: str) -> Path:
    return SCRIPTS / f"{name}.py"


@check("validate: the fixture is valid; format 1 leftovers, a broken spec, a missing contract, missing verification points, a known defect, a parameter and the product's keys are caught")
def t_validate(q: Path):
    out = run(s("validate"), q)
    assert "0 error(s)" in out and "without Verification points" not in out, out
    spec = q / "specs" / "LOGIN.md"
    good = spec.read_text(encoding="utf-8")
    ev_r02 = next(l for l in good.splitlines() if l.startswith("- **Evidence** (internal): incidencias-backend@") and "registerFailure" in l)

    def broken(text: str, *expected: str, code: int = 1, args: tuple = ()):
        spec.write_text(text, encoding="utf-8")
        try:
            got = run(s("validate"), q, *args, expect=code)
            for e in expected:
                assert e in got, f"{e!r} not in:\n{got}"
        finally:
            spec.write_text(good, encoding="utf-8")

    broken(good.replace("## 3. Domain", "## 3. Types").replace(ev_r02 + "\n\n#### LOGIN-003", "\n#### LOGIN-003", 1),
           "section `## 3. Types`", "LOGIN-R02: needs Evidence")
    broken(good.replace("- **Type:** Success\n", "- **Type:** Success\n- **Status:** Active\n", 1)
           .replace("- **Type:** Expected error\n", "- **Type:** Expected error\n- **Priority:** Normal\n", 1)
           .replace("> **Platforms:** Backend · Web\n", ""),
           "LOGIN-001 has `Status` (format 1)", "LOGIN-002: `Priority: Normal` is the default", "missing the `> **Platforms:** …` header")
    broken(good.replace("- **Statement:** Solo", "- **Detail** (internal): AuthController\n- **Statement:** Solo", 1),
           "LOGIN-R01 has `Detail` (format 1)")
    broken(re.sub(r"incidencias-backend@\w+ ", "incidencias-backend ", good, count=1), "Evidence `incidencias-backend src/", "has no commit")
    broken(good.replace("  - Web: the main screen shows the user's name in the header\n", ""),
           "LOGIN-001: Manual High without Verification points for Web")
    broken(good.replace("- **Affects:** LOGIN-R02\n", "- **Affects:** LOGIN-R09\n").replace("- **Expected:** el contador", "- **Type:** Known defect\n- **Expected:** el contador"),
           "LOGIN-004: Affects LOGIN-R09, which does not exist", "LOGIN-004: a known defect has no `Type`")
    broken(good.replace("## 4. Functional requirements",
                        "### Parameters\n\n#### LOGIN-P01 · Intentos antes del bloqueo\n- **Where:** `LoginAttemptService.MAX`\n"
                        "- **Default:** 5\n- **Affects:** LOGIN-R02, LOGIN-099\n\n## 4. Functional requirements"),
           "LOGIN-P01: missing `Production`", "LOGIN-P01: Affects LOGIN-099, which does not exist")
    broken(good.replace("- **Type:** Success\n", "- **Type:** Success\n- **Status:** Active\n", 1), "LOGIN-001 has `Status`",
           args=("--module", "LOGIN"))
    broken(good.replace("- **Type:** Success\n", "- **Type:** Success\n- **Status:** Active\n", 1), "0 error(s)", code=0,
           args=("--module", "INC"))
    contract = q / "contracts" / "push" / "incident-photo-added.json"
    kept = contract.read_text(encoding="utf-8")
    contract.unlink()
    out = run(s("validate"), q, expect=1)
    assert "Contract `push/incident-photo-added.json` is not in the quality repo's contracts/" in out, out
    contract.write_text(kept, encoding="utf-8")
    # the product's keys: team_language (R86), spec_format and spec_migration (R88), smoke_limit (R85)
    product = q / "product.yaml"
    kept = product.read_text(encoding="utf-8")
    try:
        product.write_text(kept.replace("team_language: en\n", "team_language: fr\nsmoke_limit: 0\nspec_migration: half\n"), encoding="utf-8")
        out = run(s("validate"), q, expect=1)
        for text in ("team_language `fr` must be es or en", "smoke_limit `0` must be a positive integer", "spec_migration `half`"):
            assert text in out, f"{text}\n{out}"
        product.write_text(kept.replace("team_language: en\n", "plan_language: en\n"), encoding="utf-8")
        out = run(s("validate"), q, expect=1)
        assert "`plan_language` is now `team_language`" in out and "missing `team_language` (es | en)" in out, out
        product.write_text(kept.replace("spec_format: 2\n", ""), encoding="utf-8")
        assert "migrate first" in run(s("validate"), q, expect=1)
        assert "migrate first" in run(s("show"), q, "LOGIN", expect=2)
        # while migrating, Detail and a written section 7 are accepted
        product.write_text(kept.replace("spec_format: 2\n", "spec_format: 2\nspec_migration: in_progress\n"), encoding="utf-8")
        broken(good.replace("- **Statement:** Solo", "- **Detail** (internal): AuthController\n- **Statement:** Solo", 1)
               .replace("## 8. Known defects", "## 7. Contracts\n\n`POST /api/v1/auth/login` → 200\n\n## 8. Known defects"),
               "0 error(s)", code=0)
    finally:
        product.write_text(kept, encoding="utf-8")
    # one rule warned many times prints once, with its count; --verbose prints them all
    out = run(s("validate"), q)
    assert "more like it: --verbose" in out, out
    assert "more like it" not in run(s("validate"), q, "--verbose")


@check("validate: features and sprints, a feature per case, the mode closed, and a closed propose frozen")
def t_validate_propose(q: Path):
    folder = q / "propose" / PROPOSE
    pyaml, delta = folder / "propose.yaml", folder / "spec-deltas" / "delta_INC.md"
    good_y, good_d = pyaml.read_text(encoding="utf-8"), delta.read_text(encoding="utf-8")
    # Evidence may change after closing
    delta.write_text(good_d.replace("AttachmentController.kt:14 ·", "AttachmentController.kt:15 ·"), encoding="utf-8")
    assert "0 error(s)" in (out := run(s("validate"), q)), out
    # anything else may not, nor the features
    delta.write_text(good_d.replace("y la foto no se adjunta", "y no se adjunta"), encoding="utf-8")
    assert "spec-deltas/delta_INC.md changed after closing" in run(s("validate"), q, expect=1)
    delta.write_text(good_d, encoding="utf-8")
    login = folder / "spec-deltas" / "delta_LOGIN.md"
    good_l = login.read_text(encoding="utf-8")
    login.write_text(good_l.replace("accede a la lista de sus incidencias", "accede a sus incidencias"), encoding="utf-8")
    assert "spec-deltas/delta_LOGIN.md changed after closing" in run(s("validate"), q, expect=1)
    login.write_text(good_l, encoding="utf-8")
    pyaml.write_text(good_y.replace("name: attach-after-closing", "name: attach-later"), encoding="utf-8")
    assert "`features` changed after closing" in run(s("validate"), q, expect=1)
    # a propose-review records its commit: the new content is the frozen one
    sha = commit_all(q, "docs(propose): review")
    pyaml.write_text(pyaml.read_text(encoding="utf-8") + f"reviews:\n  - date: 2026-11-20\n    by: Responsable Demo\n"
                     f"    commit: {sha}\n    findings: [incidencias-backend:T01-F1]\n", encoding="utf-8")
    assert "0 error(s)" in (out := run(s("validate"), q)), out
    # the shape of features and sprints, and a feature for every case (checked on a draft: nothing frozen)
    draft = good_y.replace("status: closed", "status: draft")
    bad = draft.replace("    depends_on: [T01]", "    depends_on: [T02]").replace("sprint: S1\n    repos: [incidencias-backend, incidencias-app]\n  - id: T02",
                                                                         "sprint: S9\n    repos: [incidencias-backend, incidencias-app]\n  - id: T02")
    pyaml.write_text(bad, encoding="utf-8")
    delta.write_text(good_d.replace("- **Feature:** T02\n", "").replace("#### INC-026 · Máximo de 5 fotos por incidencia\n- **Delta:** new\n- **Feature:** T01",
                                                                          "#### INC-026 · Máximo de 5 fotos por incidencia\n- **Delta:** new\n- **Feature:** T07"), encoding="utf-8")
    out = run(s("validate"), q, expect=1)
    for msg in ("T01: sprint `S9` is not in `sprints`", "T02: depends_on has a cycle",
                "INC-011: every new, modified or removed case (and removed requirement) needs `Feature:`",
                "INC-026: Feature T07 is not in propose.yaml"):
        assert msg in out, f"{msg}\n{out}"
    # a draft gets its features when it is cut: a case without one is a warning (the hook blocks only errors)
    assert f"WARNING  propose/{PROPOSE}: INC-011: every new" in out and f"WARNING  propose/{PROPOSE}: INC-026: Feature T07" in out, out
    pyaml.write_text(good_y, encoding="utf-8")
    assert f"ERROR    propose/{PROPOSE}: INC-011: every new" in run(s("validate"), q, expect=1), "closed without Feature is not an error"
    # a feature never depends on one of a later sprint
    pyaml.write_text(draft.replace("    depends_on: [T01]", "    depends_on: [T01, T03]"), encoding="utf-8")
    delta.write_text(good_d, encoding="utf-8")
    assert "T02 (S1) depends on T03 of a later sprint (S2)" in (out := run(s("validate"), q, expect=1)), out
    # closed: every feature has a case and every platform its mode
    pyaml.write_text(good_y, encoding="utf-8")
    delta.write_text(good_d.replace("- **Feature:** T02\n", "- **Feature:** T01\n").replace(
        "Backend: Automated · Android: Manual", "Backend: Automated · Android"), encoding="utf-8")
    out = run(s("validate"), q, expect=1)
    assert "WARNING  propose/20261103-fotos-incidencia: T02 has no case in the deltas" in out and "INC-026: a closed propose sets the mode of every platform (Android)" in out, out
    pyaml.write_text(good_y, encoding="utf-8")
    delta.write_text(good_d, encoding="utf-8")
    git(q, "reset", "-q", "--hard", "HEAD~1")


@check("validate: a case may cite a REST contract kept in a code repo (Spring Cloud Contract) as <repo>:<path>")
def t_repo_contract(q: Path):
    spec = q / "specs" / "LOGIN.md"
    good = spec.read_text(encoding="utf-8")
    line = "- **Verification:** Backend: Automated · Web: Manual\n"
    path = "src/test/resources/contracts/auth/login_ok.yml"
    cited = "- **Contract** (internal): `incidencias-backend:" + path + "` · produced by: Backend · consumed by: Web · fields: token\n"
    assert line in good
    spec.write_text(good.replace(line, line + cited, 1), encoding="utf-8")
    out = run(s("validate"), q, expect=1)
    assert f"Contract `incidencias-backend:{path}` is not in incidencias-backend" in out, out
    contract = q.parent / "incidencias-backend" / path
    contract.parent.mkdir(parents=True, exist_ok=True)
    contract.write_text("request: {method: POST, url: /api/v1/auth/login}\nresponse: {status: 200}\n", encoding="utf-8")
    out = run(s("validate"), q)
    assert "login_ok.yml" not in out, out
    spec.write_text(good, encoding="utf-8")
    contract.unlink()
    product = q / "product.yaml"
    kept = product.read_text(encoding="utf-8")
    product.write_text(kept + "documents:\n  - {name: Especificación funcional v3, where: ../docs/espec-v3.pdf, date: 2019-05-10}\n", encoding="utf-8")
    assert "0 error(s)" in run(s("validate"), q), "documents in product.yaml"
    product.write_text(kept, encoding="utf-8")


@check("show --model: only the data model sections asked, headings inside examples are not sections, every skill's list exists")
def t_model(q: Path):
    out = run(s("show"), "--model", "4.11", "1")
    assert out.lstrip().startswith("### 4.11") and "## 1. Rules of the model" in out and "### 4.12" not in out, out[:300]
    assert "4.2 `specs/<PREFIX>.md`" in run(s("show"), "--model", "--list")
    assert "## 9. Open questions" in run(s("show"), "--model", "4.2"), "the example spec belongs to §4.2"
    assert "Unknown section" in run(s("show"), "--model", "10", expect=2)
    listed = run(s("show"), "--model", "--list")
    assert "4.18 Requirements and cases" in listed and "5. Stages and status" in listed, listed
    out = run(s("show"), "--model", "4.18", "5")
    assert out.lstrip().startswith("### 4.18") and "- **Case:**" in out and "**The moments of `deliver` (R74).**" in out, out[:300]
    out = run(s("show"), "--model", "4.2")
    assert "#### DOC-012" in out and "- **Case:**" not in out, "the example stays in §4.2, the case grammar lives in §4.18"
    import re
    for skill in sorted((SCRIPTS.parent / "skills").glob("*/SKILL.md")):
        m = re.search(r"scripts/show\.py --model ([0-9. ]+)`", skill.read_text(encoding="utf-8"))
        assert m, f"{skill.parent.name} does not name its data model sections"
        run(s("show"), "--model", *m.group(1).split())


# After a compaction Claude Code re-injects only the first 5,000 tokens of each active skill; the rest of a
# SKILL.md is lost. Measured as characters / 4 with a margin. What is used only at one moment goes to a
# file of the skill, read at that moment (design notes §20).
SKILL_TOKENS = 4800
SKILL_TOKENS_PENDING: dict = {}   # skills allowed above the limit until their text is condensed; none now


@check("skills: every SKILL.md fits what survives a compaction, and every file it points to exists")
def t_skills(q: Path):
    import re
    for skill in sorted((SCRIPTS.parent / "skills").glob("*/SKILL.md")):
        name, text = skill.parent.name, skill.read_text(encoding="utf-8")
        limit = SKILL_TOKENS_PENDING.get(name, SKILL_TOKENS)
        assert len(text) // 4 <= limit, f"{name}/SKILL.md is ~{len(text) // 4} tokens (limit {limit})"
        assert "(../../reference/output.md)" in text, f"{name}/SKILL.md does not point to the reply rules (output.md)"
        for f in sorted(skill.parent.glob("*.md")):
            for link in re.findall(r"\]\(([^)#:]+\.md)\)", f.read_text(encoding="utf-8")):
                assert (f.parent / link).exists(), f"{name}/{f.name} points to {link}, which does not exist"
        manual = "\ndisable-model-invocation: true\n" in text.split("---", 2)[1]
        assert manual == (name in ("setup", "propose-review")), f"{name}: only setup and propose-review are launched by hand"
        extra = [f.name for f in skill.parent.glob("*.md") if f.name != "SKILL.md"]
        for e in extra:
            assert e in text, f"{name}/{e} is not named in SKILL.md, so it is never read"


@check("agents: each one declares a cheaper model than the session's, never inherits it (R68)")
def t_agents(q: Path):
    import re
    expected = {"repo-analyst": "haiku", "spec-drafter": "sonnet", "spec-verifier": "sonnet", "plan-verifier": "sonnet",
                "suite-runner": "sonnet", "spec-migration-reviewer": "sonnet"}
    for agent in sorted((SCRIPTS.parent / "agents").glob("*.md")):
        head = agent.read_text(encoding="utf-8").split("---", 2)[1]
        m = re.search(r"^model:\s*(\S+)", head, re.M)
        assert m, f"{agent.stem} has no model: it would run on the session's"
        assert m.group(1) == expected.get(agent.stem), f"{agent.stem} runs on {m.group(1)}, expected {expected.get(agent.stem)}"

@check("show: index of a module, items by ID with their file:line and requirement, sections, delta first")
def t_show(q: Path):
    out = run(s("show"), q, "LOGIN")
    assert "LOGIN-R01 · Acceso con credenciales" in out and "LOGIN-004" in out and "Known defect" in out and "LOGIN-Q01" in out, out
    out = run(s("show"), q, "LOGIN-002")
    assert out.startswith("── specs/LOGIN.md:") and "under LOGIN-R01" in out and "#### LOGIN-002" in out, out
    assert "LOGIN-001" not in out and "LOGIN-R02" not in out, "only the item asked"
    out = run(s("show"), q, "LOGIN-R01", "--no-cases")
    assert "### LOGIN-R01" in out and "#### LOGIN-001" not in out, out
    assert "#### LOGIN-001" in run(s("show"), q, "LOGIN-R01"), "a requirement comes with its cases"
    assert "Intento de acceso" in run(s("show"), q, "LOGIN:3")
    out = run(s("show"), q, "LOGIN:7")
    assert "LOGIN:7 · contracts, generated" in out, out
    assert "§7 Contracts  (generated" in run(s("show"), q, "LOGIN")
    out = run(s("show"), q, "LOGIN-004")
    assert "### LOGIN-004" in out and "- **Today:**" in out, out
    out = run(s("show"), q, "--propose", PROPOSE, "T02")
    assert "── 20261103-fotos-incidencia/T02 attach-after-closing · S1" in out and "delta_INC.md:" in out, out
    assert "#### INC-011" in out and "#### INC-025" not in out and "1 item(s) of T02: INC-011" in out, out
    out = run(s("show"), q, "--propose", PROPOSE, "T01")
    assert "#### INC-025" in out and "#### INC-026" in out and "#### INC-009" in out and "#### INC-011" not in out, out
    out = run(s("show"), q, "--propose", PROPOSE, "T03")
    assert "delta_LOGIN.md:" in out and "#### LOGIN-005" in out and "#### INC-" not in out, out
    assert "a feature needs --propose" in run(s("show"), q, "T01", expect=1)
    out = run(s("show"), q, "--propose", PROPOSE, "INC-011", "LOGIN-001")
    assert "delta_INC.md:" in out and "Modified cases" in out and "not in the delta: catalog version" in out, out
    assert "Not found: LOGIN-999" in run(s("show"), q, "LOGIN-999", expect=1)
    # an empty section is left out of the spec: asking for it says so, it is not "not found" (F9)
    assert "section 8 (Known defects) is not in the spec: it is empty" in run(s("show"), q, "INC:8")
    assert "Not found: INC:12" in run(s("show"), q, "INC:12", expect=1)
    # -n: each line with its number in the file, to cite specs/<PREFIX>.md:<line>
    spec_lines = (q / "specs" / "INC.md").read_text(encoding="utf-8").splitlines()
    at = next(n for n, l in enumerate(spec_lines, start=1) if l.startswith("### INC-R01 "))
    out = run(s("show"), q, "INC-R01", "-n")
    assert f"\n{at}  ### INC-R01 · " in out and f"{at + 1}  {spec_lines[at]}" in out, out
    # an ID cited in a spec that exists nowhere (renumbered, or answered and not recorded) is a warning with its line
    inc_spec = q / "specs" / "INC.md"
    inc_text = inc_spec.read_text(encoding="utf-8")
    inc_spec.write_text(inc_text.replace("## 1. Purpose\n", "## 1. Purpose\n\nVer INC-Q09 e INC-011.\n", 1), encoding="utf-8")
    try:
        out = run(s("validate"), q, "--verbose")
        assert "cites INC-Q09, which exists in no spec, propose or History" in out and "cites INC-011" not in out, out
    finally:
        inc_spec.write_text(inc_text, encoding="utf-8")
    assert "which exists in no spec" not in run(s("validate"), q, "--verbose"), "the fixture cites an ID that exists nowhere"
    # a case left loose in section 8 after a known defect does not hang from that defect (F21)
    inc_spec.write_text(inc_text.replace("## 11. History", "## 8. Known defects\n\n### INC-089 · Un defecto\n- **Today:** algo\n\n"
                                         "#### INC-090 · Un caso suelto\n- **Type:** Edge case\n\n## 11. History", 1), encoding="utf-8")
    try:
        head = run(s("show"), q, "INC-090").splitlines()[0]
        assert "under" not in head, head
        assert "under INC-R01" in run(s("show"), q, "INC-011").splitlines()[0]   # a case of a requirement still says it
    finally:
        inc_spec.write_text(inc_text, encoding="utf-8")
    # the next free IDs count the proposes too: INC-026 is only in the open propose's delta
    assert "Next free IDs (specs/, every propose and 0.5.x feature): INC-R03 · INC-027 · INC-D02 · INC-P01 · INC-Q01" in run(s("show"), q, "INC")
    # and the delta of a 0.5.x feature still in the repo (feature/<ref>/spec-delta.md), until it is merged
    old = q / "feature" / "20261001-v05" / "spec-delta.md"
    old.parent.mkdir(parents=True)
    old.write_text("#### INC-029 · Un caso de una feature 0.5.x\n- **INC-Q04** · Ask: owner · ¿?\n", encoding="utf-8")
    assert "INC-030 · INC-D02 · INC-P01 · INC-Q05" in run(s("show"), q, "INC")
    shutil.rmtree(old.parent.parent)
    # an ID kept only by the History (an answered question) or by section 10 is never given again (§2)
    spec = q / "specs" / "INC.md"
    kept = spec.read_text(encoding="utf-8")
    spec.write_text(kept.replace("## 11. History", "## 10. Obsolete\n\n- INC-031 · Aviso por SMS · obsolete 20261215 (x)\n\n## 11. History")
                    .rstrip() + "\n| 2026-11-30 | owner | answered INC-Q04 → INC-D01 | INC-Q04 |\n", encoding="utf-8")
    try:
        assert "INC-032 · INC-D02 · INC-P01 · INC-Q05" in run(s("show"), q, "INC")
    finally:
        spec.write_text(kept, encoding="utf-8")


@check("qlib: a propose's deltas read as one, features per case, plans and findings read from git")
def t_qlib(q: Path):
    sys.path.insert(0, str(SCRIPTS))
    import qlib
    qq = qlib.Quality(q)
    delta = qq.delta(PROPOSE)
    assert not delta.problems, delta.problems
    assert delta.features == {"INC-025": "T01", "INC-026": "T01", "INC-011": "T02", "INC-009": "T01", "LOGIN-005": "T03"}, delta.features
    assert delta.path_of("INC-011").name == "delta_INC.md" and delta.path_of("LOGIN-005").name == "delta_LOGIN.md"
    assert sorted(delta.modules) == ["INC", "LOGIN"], delta.modules
    assert [f["id"] for f in qq.features(PROPOSE)] == ["T01", "T02", "T03"] and qq.feature(PROPOSE, "T02")["depends_on"] == ["T01"]
    assert [s["id"] for s in qq.sprints(PROPOSE)] == ["S1", "S2"] and qq.feature(PROPOSE, "T03")["sprint"] == "S2"
    # Implemented on: the literal of the data model, and the forms a person writes by mistake
    for line in ("**Implemented on** 2026-11-14", "**Implemented on 2026-11-14**", "Implemented on 2026-11-14",
                 "**Implemented on:** 2026-11-14"):
        plan = qlib.parse_plan("T01", "x.md", f"**Plan:** Closed on 2026-11-08 at abc1234\n{line}\n")
        assert plan.implemented_on == "2026-11-14", line
    # the plan template parses with no Evidence problems: its comments, on one line or several, are skipped
    template = (SCRIPTS.parent / "skills" / "plan" / "template.md").read_text(encoding="utf-8")
    assert qlib.parse_plan_evidence(template) == ([], []), qlib.parse_plan_evidence(template)
    lines, bad = qlib.parse_plan_evidence("### Evidence\n<!-- one\ntwo\nthree -->\n- INC-R02: incidencias-backend a/B.kt:3 · B.c\n")
    assert len(lines) == 1 and not bad, (lines, bad)
    stray =q / "propose" / PROPOSE / "spec-deltas" / "delta_USERS.md"
    stray.write_text("# Spec delta · x · USERS\n\n## INC\n", encoding="utf-8")
    try:
        assert any("must hold one `## USERS` section" in p for p in qq.delta(PROPOSE).problems), qq.delta(PROPOSE).problems
    finally:
        stray.unlink()
    backend, app = q.parent / "incidencias-backend", q.parent / "incidencias-app"
    ref = qlib.integration_ref(backend)
    assert ref in ("develop", "HEAD"), ref  # no remote in the fixture: the local branch is read
    plans = qlib.read_plans(backend, PROPOSE, ref)
    assert list(plans) == ["T01"] and plans["T01"].state == "Planned" and plans["T01"].author == "test", plans
    assert qlib.read_plans(app, PROPOSE, ref)["T01"].state == "Planning"
    text = qlib.git_show(backend, ref, f"docs/plans/{PROPOSE}/_findings.md")
    found = qlib.parse_findings(text, "incidencias-backend")
    assert [(f.key, f.type, f.blocks) for f in found] == [("incidencias-backend:T01-F1", "defect", False)], found
    # only the plans: _findings.md is in the same folder and is never read as one (merge's Evidence sha read it)
    assert [(fid, Path(p).name) for fid, p, _ in qlib.plan_texts(backend, PROPOSE, ref)] == \
        [("T01", "T01-photo-attach.md")], qlib.plan_texts(backend, PROPOSE, ref)
    rel = {"repos": {"incidencias-backend": {"commit": qlib.git(backend, "rev-parse", ref)}, "incidencias-app": {"commit": "0" * 40}}}
    plans, notes = qlib.recorded_plans(qq, PROPOSE, rel["repos"])
    assert [(r, fid) for r, fid, _, _ in plans] == [("incidencias-backend", "T01")], plans
    assert notes == ["incidencias-app: commit 00000000 not found, its plans are not read"], notes
    # a table cell may hold an escaped pipe, read back as one
    assert qlib.table_cells(qlib.table_row("2026-11-20", "a | b", ["INC-R01", "INC-001"])) == \
        ["2026-11-20", "a | b", "INC-R01, INC-001"]
    # contracts at a commit: git archive read with tarfile, no shell (a commit is never a command)
    with tempfile.TemporaryDirectory() as tmp:
        tree = qlib.extract_tree(q, "HEAD", "contracts", Path(tmp) / "a")
        assert any(tree.rglob("*.json")) and qlib.tree_diff(tree, q / "contracts") == [], qlib.tree_diff(tree, q / "contracts")
        pwned = Path(tmp) / "pwned"
        for bad in (f"HEAD; touch {pwned}", f"$(touch {pwned})", "--output=x"):
            try:
                qlib.extract_tree(q, bad, "contracts", Path(tmp) / "b")
                raise AssertionError(f"{bad!r} was read as a commit")
            except ValueError:
                pass
        assert not pwned.exists(), "a commit ran as a shell command"


@check("status: sprint × feature × repo derived from the plans, --next, findings not reviewed, release")
def t_status(q: Path):
    out = run(s("status"), q, PROPOSE)
    assert f"Propose {PROPOSE}" in out and "S1 · Fotos desde la app: incidencias-backend 0/2 · incidencias-app 0/2" in out, out
    assert "T01 photo-attach: incidencias-backend Planned (" in out and "incidencias-app Planning (" in out, out
    assert "T02 attach-after-closing (needs T01): incidencias-backend Pending · incidencias-app Pending" in out, out
    assert "S2 · Acceso desde el móvil: incidencias-backend 0/1 · incidencias-app 0/1" in out, out
    assert "T03 mobile-login: incidencias-backend Pending · incidencias-app Pending" in out, out
    assert "Spec deltas: 3 new · 1 modified · 1 removed case(s) in INC, LOGIN" in out, out
    assert "Findings not reviewed: 1\n" in out and "Next: plan and implement one feature per repo (plan): incidencias-backend T01, incidencias-app T01" in out, out
    assert "in progress (Planned)" in run(s("status"), q, "--next", "incidencias-backend")
    # T01 implemented in the backend: the backend moves on to T02, the app still has T01 in progress
    backend = q.parent / "incidencias-backend"
    plan = backend / "docs" / "plans" / PROPOSE / "T01-photo-attach.md"
    kept = plan.read_text(encoding="utf-8")
    plan.write_text(kept.replace("**Plan:** Closed on 2026-11-08\n", "**Plan:** Closed on 2026-11-08\n**Implemented on** 2026-11-12\n"), encoding="utf-8")
    commit_all(backend, "feat: photos")
    out = run(s("status"), q, "--next", "incidencias-backend")
    assert f"Next in incidencias-backend · {PROPOSE}/T02 attach-after-closing: S1, dependencies implemented here" in out, out
    assert f"docs/plans/{PROPOSE}/T02-attach-after-closing.md" in out, out
    out = run(s("status"), q, PROPOSE)
    assert "incidencias-backend 1/2 · incidencias-app 0/2" in out and "incidencias-backend Implemented (2026-11-12, test)" in out, out
    # someone started T02 on a working branch: it counts as Planning there, and --next does not hand it out again
    main = git(backend, "branch", "--show-current")
    t02 = plan.parent / "T02-attach-after-closing.md"
    git(backend, "checkout", "-q", "-b", "feature/t02")
    t02.write_text(f"# Plan · {PROPOSE}/T02 · incidencias-backend\n\n## Plan status\n\n**Plan:** Stage A in progress\n", encoding="utf-8")
    commit_all(backend, "docs: plan T02")
    git(backend, "checkout", "-q", main)
    out = run(s("status"), q, "--next", "incidencias-backend")
    assert "Nothing to plan in incidencias-backend" in out and "already taken on a working branch" in out, out
    assert f"Taken on a working branch: {PROPOSE}/T02 Planning · on feature/t02, test," in out, out
    out = run(s("status"), q, PROPOSE)
    assert "incidencias-backend Planning (on feature/t02, test," in out and "has plans on" not in out, out
    # a plan on a branch is never Implemented (only on develop), and two branches with a plan are reported
    git(backend, "checkout", "-q", "-b", "feature/t02-bis", main)
    t02.write_text(f"# Plan · {PROPOSE}/T02 · incidencias-backend\n\n**Plan:** Closed on 2026-11-20\n**Implemented on** 2026-11-21\n",
                   encoding="utf-8")
    commit_all(backend, "docs: plan T02 again")
    git(backend, "checkout", "-q", main)
    out = run(s("status"), q, PROPOSE)
    assert "incidencias-backend Planned (on feature/t02, test," in out and "Implemented (2026-11-21" not in out, out
    assert f"Warning: {PROPOSE}/T02 has plans on 2 branches in incidencias-backend: feature/t02, feature/t02-bis" in out, out
    assert "incidencias-backend 1/2" in out, "a plan on a branch never closes the sprint"
    git(backend, "branch", "-q", "-D", "feature/t02", "feature/t02-bis")
    # T02 implemented too: S1 is closed in the backend while the app is still on it, and the backend moves to S2
    (plan.parent / "T02-attach-after-closing.md").write_text(
        f"# Plan · {PROPOSE}/T02 · incidencias-backend\n\n**Propose:** {PROPOSE} · **Feature:** T02 · **Language:** es\n\n"
        "## Plan status\n\n**Plan:** Closed on 2026-11-13 at 1234567\n**Implemented on** 2026-11-14\n", encoding="utf-8")
    commit_all(backend, "feat: attach after closing")
    out = run(s("status"), q, PROPOSE)
    assert "S1 · Fotos desde la app: incidencias-backend ✓ · incidencias-app 0/2" in out, out
    assert "T02 attach-after-closing (needs T01): incidencias-backend Implemented (2026-11-14, test) · incidencias-app Pending" in out, out
    out = run(s("status"), q, "--next", "incidencias-backend")
    assert f"Next in incidencias-backend · {PROPOSE}/T03 mobile-login: S2" in out, out
    # the app: T01 in progress first; once Implemented, T02 of the open sprint S1 before T03 of S2
    assert f"{PROPOSE}/T01 photo-attach: in progress (Planning)" in run(s("status"), q, "--next", "incidencias-app")
    app = q.parent / "incidencias-app"
    app_plan = app / "docs" / "plans" / PROPOSE / "T01-photo-attach.md"
    app_kept = app_plan.read_text(encoding="utf-8")
    app_plan.write_text(app_kept.replace("**Plan:** Stage B in progress\n", "**Plan:** Closed on 2026-11-09\n**Implemented on** 2026-11-15\n"), encoding="utf-8")
    commit_all(app, "feat: photos")
    out = run(s("status"), q, "--next", "incidencias-app")
    assert f"Next in incidencias-app · {PROPOSE}/T02 attach-after-closing: S1" in out, out
    git(app, "reset", "-q", "--hard", "HEAD~1")
    git(backend, "reset", "-q", "--hard", "HEAD~1")
    # a blocking finding stops the work until a propose-review
    findings = backend / "docs" / "plans" / PROPOSE / "_findings.md"
    findings.write_text(findings.read_text(encoding="utf-8") + "| T01-F2 | spec-change | yes | INC-026 cannot count photos per incident | src/x.kt:1 |\n", encoding="utf-8")
    commit_all(backend, "docs: finding")
    out = run(s("status"), q, PROPOSE)
    assert "Findings not reviewed: 2 · blocking: incidencias-backend:T01-F2" in out and "Next: a propose-review" in out, out
    # --next lists the blocking findings of the feature it gives, from any repo; another feature's do not stop it (R81)
    out = run(s("status"), q, "--next", "incidencias-app")
    assert f"{PROPOSE}/T01 photo-attach" in out and "Blocking finding not reviewed: incidencias-backend:T01-F2 · spec-change" in out, out
    # --release: a blocking finding blocks the delivery; the rest of the closing's refusals are warnings, once each
    out = run(s("status"), q, "--release", RELEASE, "--no-fetch")
    assert f"Blocks the delivery: {PROPOSE}: finding incidencias-backend:T01-F2 not reviewed (spec-change)" in out, out
    assert f"Warning: the closing will refuse: {PROPOSE}: finding incidencias-backend:T01-F1 not reviewed" in out, out
    assert out.count("T01-F2") == 1, out
    findings.write_text(findings.read_text(encoding="utf-8").replace("| T01-F2 |", "| T03-F1 |"), encoding="utf-8")
    commit_all(backend, "docs: the finding is T03's")
    assert "Blocking finding" not in run(s("status"), q, "--next", "incidencias-app"), "a finding of T03 does not stop T01"
    git(backend, "reset", "-q", "--hard", "HEAD~1")
    (q / "propose" / PROPOSE / "findings.md").write_text(
        "# Findings\n\n| # | Repo | Type | Decision | Changed | Review |\n|---|---|---|---|---|---|\n"
        "| incidencias-backend:T01-F2 | incidencias-backend | spec-change | Kept as is | — | 2026-11-20 |\n", encoding="utf-8")
    assert "Findings not reviewed: 1\n" in run(s("status"), q, PROPOSE)
    (q / "propose" / PROPOSE / "findings.md").unlink()
    git(backend, "reset", "-q", "--hard", "HEAD~2")
    # the propose's branch feature/<ref> gives the state, Implemented included, before any merge into develop (R80)
    git(backend, "checkout", "-q", "-b", f"feature/{PROPOSE}")
    plan.write_text(kept.replace("**Plan:** Closed on 2026-11-08\n", "**Plan:** Closed on 2026-11-08\n**Implemented on** 2026-11-12\n"), encoding="utf-8")
    commit_all(backend, "feat: photos on the propose's branch")
    git(backend, "checkout", "-q", main)
    out = run(s("status"), q, "--next", "incidencias-backend")
    assert f"Next in incidencias-backend · {PROPOSE}/T02 attach-after-closing: S1" in out and f"on feature/{PROPOSE}" in out, out
    assert "Taken on a working branch" not in out, "the propose's branch is not someone else's working branch"
    assert "incidencias-backend Implemented (2026-11-12, test)" in run(s("status"), q, PROPOSE)
    git(backend, "branch", "-q", "-D", f"feature/{PROPOSE}")
    out = run(s("status"), q, "--release", RELEASE)
    assert f"Release {RELEASE}" in out and "New work:" in out, out
    assert f"Blocks the delivery: {PROPOSE}/T02 not Implemented at the recorded commit in incidencias-backend, incidencias-app" in out, out
    assert "Moment: automated · manual (any order: the person picks) · then closing" in out, out
    # the moment: automated and manual in any order; the e2e is one more suite when the product has one
    from types import SimpleNamespace as NS
    sys.path.insert(0, str(SCRIPTS))
    import qlib
    import status
    qq = qlib.Quality(q)
    suites = [NS(repo=n, counts=True) for n in ("incidencias-backend", "incidencias-app")]
    checks = [NS(expected="Automated", platform="Backend", status="OK"), NS(expected="Automated", platform="Web", status="OK"),
              NS(expected="Manual", platform="iOS", status="Not run")]
    assert status.moment(qq, RELEASE, {"runs": suites[:1], "checks": checks}) == "automated · manual"
    assert status.moment(qq, RELEASE, {"runs": suites, "checks": checks}) == "manual"
    checks[-1].status = "OK"
    assert status.moment(qq, RELEASE, {"runs": suites, "checks": checks}) == "closing"
    product = q / "product.yaml"
    kept_product = product.read_text(encoding="utf-8")
    product.write_text(kept_product.replace("e2e: false", "e2e: true"), encoding="utf-8")
    try:
        assert status.moment(qq, RELEASE, {"runs": suites, "checks": checks}) == "automated", "the e2e suite is not waited for"
    finally:
        product.write_text(kept_product, encoding="utf-8")
    # Implemented on develop is not enough: the plan must say so at the commit release.yaml records (R77)
    plan.write_text(kept.replace("**Plan:** Closed on 2026-11-08\n", "**Plan:** Closed on 2026-11-08\n**Implemented on** 2026-11-12\n"), encoding="utf-8")
    commit_all(backend, "feat: photos")
    out = run(s("status"), q, "--release", RELEASE)
    assert f"{PROPOSE}/T01 not Implemented at the recorded commit in incidencias-backend, incidencias-app" in out, out
    # develop moved while the release is tested: warned (R80)
    git(backend, "branch", "-q", "-f", "develop", "HEAD")
    assert "Warning: incidencias-backend: develop moved since its recorded commit" in run(s("status"), q, "--release", RELEASE)
    git(backend, "branch", "-q", "-D", "develop") if main != "develop" else None
    assert f"Next in incidencias-backend · {PROPOSE}/T02" in run(s("status"), q, "--next", "incidencias-backend"), "develop moved on"
    git(backend, "reset", "-q", "--hard", "HEAD~1")
    assert f"Warning: the closing will refuse: {PROPOSE}: finding incidencias-backend:T01-F1 not reviewed" in out \
        and "block the delivery" in out, out
    # Without a map: a new product before its first delivery has no specs; after it, only the map is missing
    other = q.parent / "nomap-quality"
    shutil.copytree(q, other)
    (other / "specs" / "_map.yaml").unlink(missing_ok=True)
    assert "no product map yet" in run(s("status"), other), "specs without a map"
    for spec in (other / "specs").glob("*.md"):
        spec.unlink()
    assert "first propose for a new product" in run(s("status"), other), "no specs at all"
    shutil.rmtree(other)


@check("findings: every finding of every repo, read from every remote branch, without duplicates; --record writes findings.md")
def t_findings(q: Path):
    app = q.parent / "incidencias-app"
    remote = q.parent / "remote-app.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    git(app, "remote", "add", "origin", str(remote))
    git(app, "push", "-q", "origin", "HEAD:refs/heads/develop")
    base, branch = git(app, "rev-parse", "HEAD"), git(app, "branch", "--show-current")
    git(app, "checkout", "-q", "-b", "feature/camera")
    path = app / "docs" / "plans" / PROPOSE / "_findings.md"
    path.write_text(f"# Findings · {PROPOSE} · incidencias-app\n\n| # | Type | Blocks | Finding | Where |\n"
                    "|---|------|--------|---------|-------|\n"
                    "| T01-F1 | not-automatable | no | Camera capture cannot run in CI | src/app/core/incidents.service.ts:3 |\n"
                    "| T01-F2 | spec-change | yes | INC-026: the limit must count photos being uploaded | src/app/core/incidents.service.ts:5 |\n",
                    encoding="utf-8")
    commit_all(app, "docs: findings")
    git(app, "push", "-q", "origin", "feature/camera")
    git(app, "checkout", "-q", "--detach", base)
    git(app, "branch", "-q", "-D", "feature/camera")  # only on the remote now
    out = run(s("findings"), q, PROPOSE)
    assert "Findings of 20261103-fotos-incidencia: 3 · not reviewed 3 · blocking 1" in out, out
    assert "- incidencias-app:T01-F2 · BLOCKS · INC-026" in out and "origin/feature/camera" in out, out
    assert "- incidencias-backend:T01-F1 · pending · Attachments" in out and "NOTE     incidencias-backend: no remote" in out, out
    assert out.index("## spec-change") < out.index("## not-automatable") < out.index("## defect"), out
    out = run(s("findings"), q, PROPOSE, "--no-fetch", "--record", "incidencias-app:T01-F2", "--decision",
              "Count uploads too", "--changed", "delta_INC.md (INC-026)", "--date", "2026-11-20")
    assert "incidencias-app:T01-F2: spec-change · Count uploads too → findings.md" in out, out
    written = (q / "propose" / PROPOSE / "findings.md").read_text(encoding="utf-8")
    assert "| incidencias-app:T01-F2 | incidencias-app | spec-change | Count uploads too | delta_INC.md (INC-026) | 2026-11-20 |" in written, written
    assert "already in findings.md" in run(s("findings"), q, PROPOSE, "--no-fetch", "--record", "incidencias-app:T01-F2",
                                           "--decision", "again", expect=2)
    assert "is not a finding" in run(s("findings"), q, PROPOSE, "--no-fetch", "--record", "incidencias-app:T09-F1",
                                     "--decision", "x", expect=2)
    out = run(s("findings"), q, PROPOSE, "--pending")
    assert "not reviewed 2 · blocking 0" in out and "T01-F2" not in out, out
    (q / "propose" / PROPOSE / "findings.md").unlink()
    git(app, "checkout", "-q", branch)
    git(app, "remote", "remove", "origin")
    shutil.rmtree(remote)


@check("coverage: propose and regression checks, runs on the recorded commit count")
def t_coverage(q: Path):
    run(s("coverage"), q, RELEASE)
    cov = yaml.safe_load((q / "release" / RELEASE / "coverage.yaml").read_text(encoding="utf-8"))
    # 8 checks of INC + LOGIN-005 on Backend, iOS and Android; the regression: Automated and Manual High always, and
    # LOGIN-002 Web (Manual Normal) because the backend plan of T01 lists it; no code changed, so nothing by diff (R85)
    assert cov["summary"]["propose"]["total"] == 11 and cov["summary"]["regression"]["total"] == 5, cov["summary"]
    reasons = {(c["case"], c["platform"]): c.get("reason") for c in cov["checks"] if c["scope"] == "regression"}
    assert reasons[("LOGIN-002", "Web")] == "plan" and reasons[("LOGIN-001", "Web")] == "always", reasons
    assert {c["platform"] for c in cov["checks"] if c["case"] == "LOGIN-005"} == {"Backend", "iOS", "Android"}, "the second delta is in the matrix"
    assert all(r["counts"] for r in cov["runs"]), cov["runs"]
    cases = {c["case"] for c in cov["checks"]}
    assert "INC-025" in cases and "INC-009" not in cases, "removed case still expected"
    assert "LOGIN-004" not in cases, "a Known defect is never an expected check"
    auto = [c for c in cov["checks"] if c["case"] == "INC-011" and c["platform"] == "Backend"]
    assert auto and auto[0]["status"] == "OK" and "test_INC_011_" in auto[0]["source"], auto


@check("coverage --prepare: empty manual lines and manual-script.md")
def t_prepare(q: Path):
    run(s("coverage"), q, RELEASE, "--prepare")
    script = q / "release" / RELEASE / "manual-script.md"
    assert script.exists(), "manual-script.md not written"
    assert re.search(r"Dado|Cuando|Entonces", script.read_text(encoding="utf-8")), "manual script not in Spanish"


@check("record_result: manual results dictated, checked against the matrix")
def t_record_result(q: Path):
    script = (q / "release" / RELEASE / "manual-script.md").read_text(encoding="utf-8")
    # Given/When/Then in the client's language, the verification points in the team's (en in the fixture, R86)
    assert "[ ]" not in script and "**Check:** the attach button is disabled" in script and "- **Dado** " in script, script
    out = run(s("record_result"), q, RELEASE, "--pending")
    assert "INC-011" in out and "LOGIN-001" in out and "check: the attach button is disabled" in out, out
    out = run(s("record_result"), q, RELEASE, "inc-011", "web", "ok", "--note", "Chrome 140")
    assert "INC-011 · Web: OK" in out and "4 manual check(s) left" in out, out
    res = yaml.safe_load((q / "release" / RELEASE / "results.yaml").read_text(encoding="utf-8"))
    lines = [l for l in res["executions"] if l["id"] == "INC-011" and l["platform"] == "Web"]
    assert len(lines) == 1 and lines[0]["result"] == "OK" and lines[0]["by"] and lines[0]["note"] == "Chrome 140", lines
    assert "a KO needs --issue" in run(s("record_result"), q, RELEASE, "LOGIN-001", "Web", "KO", expect=2)
    assert "is Automated" in run(s("record_result"), q, RELEASE, "INC-025", "Backend", "OK", expect=2)
    assert "is not a check" in run(s("record_result"), q, RELEASE, "LOGIN-003", "Web", "OK", expect=2)
    run(s("record_result"), q, RELEASE, "INC-011", "Web", "KO", "--issue", "INC-400")
    res = yaml.safe_load((q / "release" / RELEASE / "results.yaml").read_text(encoding="utf-8"))
    lines = [l for l in res["executions"] if l["id"] == "INC-011" and l["platform"] == "Web"]
    assert [l["result"] for l in lines] == ["OK", "KO"], "a repeated test must be a new line"
    out = run(s("record_result"), q, RELEASE, "--pending")
    assert "INC-011" not in out and "LOGIN-001" in out, out
    assert "needs --decided-by" in run(s("record_result"), q, RELEASE, "INC-011", "Web", "--deliver-with-issue", expect=2)
    run(s("record_result"), q, RELEASE, "INC-011", "Web", "--deliver-with-issue", "--decided-by", "Owner",
        "--reason", "cosmetic", "--fix-in", "3.2.1")
    res = yaml.safe_load((q / "release" / RELEASE / "results.yaml").read_text(encoding="utf-8"))
    ko = [l for l in res["executions"] if l["id"] == "INC-011" and l["result"] == "KO"][-1]
    assert ko["delivered_with_issue"]["fix_in"] == "3.2.1" and ko["issue"] == "INC-400", ko
    assert "only a KO" in run(s("record_result"), q, RELEASE, "LOGIN-001", "Web", "--deliver-with-issue",
                              "--decided-by", "Owner", "--reason", "x", "--fix-in", "1", expect=2)


@check("report: the quality report is generated in the client's language")
def t_report(q: Path):
    run(s("report"), q, RELEASE)
    html = (q / "release" / RELEASE / "quality-report.html").read_text(encoding="utf-8")
    assert "INC-025" in html and "<html" in html, "report without the feature cases"
    assert "LOGIN-004" in html and "pendientes de corregir" in html, "known defects section missing"
    assert "El contador vuelve a cero" in html or "el contador vuelve a cero" in html, "a known defect without its Expected"
    assert "Por qué entra cada comprobación" in html and "porque lo pidió la planificación" in html, "the reasons of the regression"


@check("regression_skip: the owner leaves a module's manual regression out; Skipped (owner), never Not run")
def t_regression_skip(q: Path):
    import contextlib
    import io
    path = q / "release" / RELEASE / "release.yaml"
    kept = path.read_text(encoding="utf-8")
    sys.path.insert(0, str(SCRIPTS))
    import coverage as cov_script
    # the count per module appears only above the limit: lower it to see it on the small fixture
    cov_script.MANUAL_REGRESSION_LIMIT, argv = 0, sys.argv
    sys.argv, buf = ["coverage.py", str(q), RELEASE, "--prepare"], io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            cov_script.main()
    finally:
        sys.argv, cov_script.MANUAL_REGRESSION_LIMIT = argv, 30
    assert "Manual regression: 2 checks (over 0): LOGIN 2" in buf.getvalue() and "regression_skip" in buf.getvalue(), buf.getvalue()
    rel = yaml.safe_load(kept)
    rel["regression_skip"] = [{"module": "LOGIN", "reason": "untouched since the last delivery", "decided_by": "Owner"}]
    path.write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
    try:
        out = run(s("coverage"), q, RELEASE)
        assert "Skipped (owner) 2" in out, out
        cov = yaml.safe_load((q / "release" / RELEASE / "coverage.yaml").read_text(encoding="utf-8"))
        skipped = [c for c in cov["checks"] if c["status"] == "Skipped (owner)"]
        assert {(c["case"], c["platform"]) for c in skipped} == {("LOGIN-001", "Web"), ("LOGIN-002", "Web")}, skipped
        assert "untouched since the last delivery (Owner)" in skipped[0]["source"], skipped
        assert all(c["scope"] == "regression" for c in skipped), "a propose's check is never skipped"
        assert "LOGIN-001" not in run(s("record_result"), q, RELEASE, "--pending"), "a skipped check is not pending"
        out = run(s("status"), q, "--release", RELEASE, "--no-fetch")
        assert "Skipped (owner) 2" in out and "LOGIN-001 on Web" not in out, out
        run(s("report"), q, RELEASE)
        html = (q / "release" / RELEASE / "quality-report.html").read_text(encoding="utf-8")
        assert "No ejecutado por decisión del responsable" in html and "untouched since the last delivery" in html, "skip block missing"
    finally:
        path.write_text(kept, encoding="utf-8")
        run(s("coverage"), q, RELEASE)


@check("validate: regression_skip, removed and forced are the owner's decisions, with who and why; a missing Evidence is for status")
def t_validate_release(q: Path):
    path = q / "release" / RELEASE / "release.yaml"
    kept = path.read_text(encoding="utf-8")
    rel = yaml.safe_load(kept)
    try:
        rel["regression_skip"] = [{"module": "LOGIN", "reason": "tested last week", "decided_by": "Owner"}]
        rel["removed"] = [{"propose": PROPOSE, "reason": "moved", "decided_by": "Owner", "date": "2026-12-01"}]
        path.write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
        out = run(s("validate"), q, expect=1)
        assert f"removed #1: {PROPOSE} is still in proposes" in out and "regression_skip" not in out, out
        rel["removed"] = [{"propose": "20990101-nada"}]
        rel["regression_skip"] = [{"module": "USERS", "reason": ""}]
        rel["forced"] = {"decided_by": "Owner", "reason": "x", "date": "2026-12-15", "checks": ["INC-025 on iOS: Not run"]}
        path.write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
        out = run(s("validate"), q, expect=1)
        for text in ("regression_skip #1: module `USERS` is not in product.yaml", "regression_skip #1 (USERS): `reason` is required",
                     "removed #1: propose `20990101-nada` does not exist", "removed #1 (20990101-nada): `decided_by` is required",
                     "forced is written by merge.py --force when the release is delivered"):
            assert text in out, f"{text}\n{out}"
    finally:
        path.write_text(kept, encoding="utf-8")
    # a run off the recorded commit: an error while it is the repo's only run, a warning once another one counts
    runs = q / "release" / RELEASE / "test-results" / "incidencias-backend"
    good_run, old_run = runs / "20261210-local", runs / "20261201-local"
    shutil.copytree(good_run, old_run)
    try:
        (old_run / "run.yaml").write_text(re.sub(r"commit: \w+", "commit: 0000000", (old_run / "run.yaml").read_text(encoding="utf-8")),
                                          encoding="utf-8")
        out = run(s("validate"), q, expect=None)
        assert "WARNING  release/20261215: run incidencias-backend/20261201-local does not count" in out, out
        shutil.move(str(good_run), str(q.parent / "kept-run"))
        out = run(s("validate"), q, expect=1)
        assert "ERROR    release/20261215: run incidencias-backend/20261201-local does not count" in out, out
    finally:
        if (q.parent / "kept-run").exists():
            shutil.move(str(q.parent / "kept-run"), str(good_run))
        shutil.rmtree(old_run)
    delta = q / "propose" / PROPOSE / "spec-deltas" / "delta_INC.md"
    good = delta.read_text(encoding="utf-8")
    delta.write_text(good.replace("- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.attach\n", ""), encoding="utf-8")
    try:
        out = run(s("validate"), q, expect=None)
        assert "INC-R02" not in out, f"a missing Evidence while testing is work pending, for status (R87):\n{out}"
    finally:
        delta.write_text(good, encoding="utf-8")


@check("proposal: internal cases, features and sprints are left out, no budget")
def t_proposal(q: Path):
    run(s("proposal"), q, PROPOSE)
    folder = q / "propose" / PROPOSE
    html = (folder / "proposal.html").read_text(encoding="utf-8")
    for text in ("AttachmentController", "PhotoStorage", "incident-photo-added"):  # internal fields of the delta
        assert text not in html, f"internal field text `{text}` shown to the client"
    assert "INC-025" in html, "new case missing from the proposal"
    assert "LOGIN-005" in html, "the second delta is missing from the proposal"
    for text in ("photo-attach", "attach-after-closing", "mobile-login", "T01", "T03", "Fotos desde la app",
                 "Acceso desde el móvil"):  # features and sprints are internal
        assert text not in html, f"`{text}` (a feature or sprint) shown to the client"
    assert "presupuesto" not in html.lower() and "budget" not in html.lower(), "the proposal shows a budget"
    run(s("proposal"), q, PROPOSE, "--sent")
    fy = yaml.safe_load((folder / "propose.yaml").read_text(encoding="utf-8"))
    sent = fy.get("proposals_sent") or []
    assert sent and (folder / sent[-1]["file"]).exists(), "--sent did not keep the frozen copy"


@check("proposal: a case listed apart from its modified requirement goes under the delta's statement")
def t_proposal_modified_heading(q: Path):
    delta = q / "propose" / PROPOSE / "spec-deltas" / "delta_INC.md"
    original = delta.read_text(encoding="utf-8")
    new_statement = "El responsable de una incidencia DEBE recibir un único aviso diario con lo que cambia en ella."
    modified = original.replace("### Modified cases\n", "### INC-R01 · Avisos al responsable\n"
                                "- **Delta:** modified\n"
                                "- **Change:** un aviso diario en vez de uno por cambio\n"
                                f"- **Statement:** {new_statement}\n", 1)
    assert modified != original, "fixture delta has no Modified cases heading"
    try:
        delta.write_text(modified, encoding="utf-8")
        run(s("proposal"), q, PROPOSE)
        html = (q / "propose" / PROPOSE / "proposal.html").read_text(encoding="utf-8")
        assert new_statement in html, "the modified case is not under the delta's statement"
        assert "DEBE enterarse de lo que cambia" not in html, "the catalog's old statement is still a heading"
    finally:
        delta.write_text(original, encoding="utf-8")
        run(s("proposal"), q, PROPOSE)
    # a patch that only changes where a case is checked: the behaviour is shown once, before and after only for that
    only_ver = original.replace("- **Dado** una incidencia cerrada hace más de 24 horas\n",
                                "- **Verification:** Backend: Automated · Web: Manual · Android: Manual\n")
    try:
        delta.write_text(only_ver, encoding="utf-8")
        run(s("proposal"), q, PROPOSE)
        html = (q / "propose" / PROPOSE / "proposal.html").read_text(encoding="utf-8")
        art = html.split('<span class="id">INC-011</span>', 1)[1].split("</article>", 1)[0]
        assert art.count("<dt>Dado</dt>") == 1, f"the behaviour shown twice although it did not change:\n{art}"
        assert "Android" in art and art.index("Android") > art.index('class="change"'), f"the change of platforms not shown:\n{art}"
    finally:
        delta.write_text(original, encoding="utf-8")
        run(s("proposal"), q, PROPOSE)


@check("sync_contracts: copy, lock, and refusal when the copy was edited by hand")
def t_contracts(q: Path):
    backend = q.parent / "incidencias-backend"
    run(s("sync_contracts"), q, backend)
    assert (backend / "contracts.lock").exists() and any((backend / "contracts").rglob("*.json"))
    run(s("validate"), q, "--code-repo", backend)
    victim = next((backend / "contracts").rglob("*.json"))
    victim.write_text(victim.read_text(encoding="utf-8") + "\n ", encoding="utf-8")
    run(s("sync_contracts"), q, backend, expect=2)
    run(s("validate"), q, "--code-repo", backend, expect=1)
    run(s("sync_contracts"), q, backend, "--force")


@check("doctor: read-only audit runs; a path without product.yaml is never swapped for the quality repo next to it")
def t_doctor(q: Path):
    before = git(q, "status", "--porcelain")
    out = run(s("doctor"), q)
    assert "incidencias-backend" in out and "item(s) missing" in out, out
    assert "[MISSING] quality block in CLAUDE.md" not in out.split("incidencias-backend (", 1)[1].split("\n\n", 1)[0], out
    backend = q.parent / "incidencias-backend"
    for script in ("status", "validate", "map"):
        out = run(s(script), backend, expect=2)
        assert f"{backend.resolve()}: no product.yaml" in out and "Specs:" not in out, out
    assert "No product.yaml yet" in run(s("doctor"), backend), "doctor audited the quality repo next to the path given"
    assert git(q, "status", "--porcelain") == before, "doctor changed files"


@check("collect_run: a local run into the release, refused off the recorded commit or with changes")
def t_collect(q: Path):
    backend = q.parent / "incidencias-backend"
    xml = backend / "build/test-results/test/TEST-demo.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    xml.write_text('<testsuite name="demo" tests="2"><testcase classname="demo.AuthTest" name="test_LOGIN_001_entersWithValidCredentials()"/>'
                   '<testcase classname="demo.AuthTest" name="parsesToken()"/></testsuite>', encoding="utf-8")
    out = run(s("collect_run"), q, "--dry-run", "incidencias-backend", "build/test-results")
    assert "2 tests, 2 passed" in out and "LOGIN-001" in out, out
    # plan, before Implemented on: the feature's Automated cases on the repo's platforms that no test ran (R77)
    out = run(s("collect_run"), q, "--dry-run", "incidencias-backend", "build/test-results", "--propose", PROPOSE,
              "--feature", "T01", expect=1)
    assert f"{PROPOSE}/T01: 2 Automated case(s) without a test that ran in incidencias-backend" in out, out
    assert "  - INC-025 (Backend)" in out and "  - INC-026 (Backend)" in out and "not-automatable" in out, out
    extra = xml.parent / "TEST-photos.xml"
    extra.write_text('<testsuite name="photos" tests="2"><testcase classname="demo.PhotoTest" name="test_INC_025_attachesPhoto()"/>'
                     '<testcase classname="demo.PhotoTest" name="test_INC_026_limitsToFive()"><skipped/></testcase></testsuite>',
                     encoding="utf-8")
    out = run(s("collect_run"), q, "--dry-run", "incidencias-backend", "build/test-results", "--propose", PROPOSE,
              "--feature", "T01", expect=1)
    assert "1 Automated case(s)" in out and "INC-026 (Backend)" in out and "INC-025" not in out.split("without")[1], "a skipped test did not run"
    extra.unlink()
    out = run(s("collect_run"), q, "--dry-run", "incidencias-app", "../incidencias-backend/build/test-results",
              "--propose", PROPOSE, "--feature", "T01", expect=1)
    assert "INC-025 (Web)" in out and "INC-026" not in out.split("without")[1], "only the platforms of the repo"
    assert "--propose and --feature go together" in run(s("collect_run"), q, "--dry-run", "incidencias-backend",
                                                        "build/test-results", "--feature", "T01", expect=2)
    out = run(s("collect_run"), q, RELEASE, "incidencias-backend", "build/test-results", "--command", "./gradlew test")
    stamp = datetime.date.today().strftime("%Y%m%d")
    runs = sorted((q / "release" / RELEASE / "test-results" / "incidencias-backend").glob(f"{stamp}-local*/run.yaml"))
    data = yaml.safe_load(runs[-1].read_text(encoding="utf-8"))
    assert data["commit"] == git(backend, "rev-parse", "HEAD") and data["run_by"] == subprocess.run(["git", "-C", str(backend), "config", "user.name"], capture_output=True, text=True).stdout.strip() and data["commands"] == ["./gradlew test"], data
    assert (runs[-1].parent / "build/test-results/test/TEST-demo.xml").exists(), "XML not copied"
    run(s("coverage"), q, RELEASE)
    cov = yaml.safe_load((q / "release" / RELEASE / "coverage.yaml").read_text(encoding="utf-8"))
    login = next(c for c in cov["checks"] if c["case"] == "LOGIN-001" and c["platform"] == "Backend")
    assert login["status"] == "OK" and "test_LOGIN_001_" in login["source"], login
    src = backend / "src/main/kotlin/demo/auth/AuthController.kt"
    src.write_text(src.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    out = run(s("collect_run"), q, RELEASE, "incidencias-backend", "build/test-results", expect=2)
    assert "modified tracked files" in out, out
    git(backend, "checkout", "--", ".")


@check("test links: an existing test counts for its case without renaming, only once approved")
def t_test_links(q: Path):
    # t_collect left a run whose XML has demo.AuthTest · parsesToken(), a test with no case ID in its name
    path = q / "specs" / "_tests.yaml"
    row = {"repo": "incidencias-backend", "file": "src/test/kotlin/demo/auth/AuthTest.kt", "classname": "demo.AuthTest",
           "name": "parsesToken()", "class": "one-case", "cases": ["LOGIN-002"], "action": "link", "approved": None}

    def write(**over):
        path.write_text(yaml.safe_dump({"schema": 1, "tests": [{**row, **over}]}, sort_keys=False), encoding="utf-8")

    def login_002():
        run(s("coverage"), q, RELEASE)
        cov = yaml.safe_load((q / "release" / RELEASE / "coverage.yaml").read_text(encoding="utf-8"))
        return next(c for c in cov["checks"] if c["case"] == "LOGIN-002" and c["platform"] == "Backend")

    write()
    assert login_002()["status"] == "Not run", "a link counts before it is approved"
    assert "not approved" not in run(s("validate"), q), "a link not approved is work pending, for status (R87)"
    assert "1 link(s) of specs/_tests.yaml not approved" in run(s("status"), q)
    write(approved="2026-11-16")
    chk = login_002()
    assert chk["status"] == "OK" and "parsesToken()" in chk["source"], chk
    assert "LOGIN-002" in run(s("collect_run"), q, "--dry-run", "incidencias-backend", "build/test-results")
    assert "linked to cases without renaming them: 1" in run(s("doctor"), q)
    write(approved="2026-11-16", classname="")
    assert "a link needs `classname` and `name`" in run(s("validate"), q, expect=1)
    write(approved="2026-11-16", cases=["LOGIN-999"])
    assert "case LOGIN-999 is neither in specs/ nor in an open propose" in run(s("validate"), q, expect=1)
    write(approved="2026-11-16", cases=["LOGIN-004"])
    assert "LOGIN-004 is a known defect: it is never a check" in run(s("validate"), q, expect=1)
    # a plan rewrote the test with its case ID: the row matches nothing, and the closing is told to remove it
    write(approved="2026-11-16")
    stale = "the link incidencias-backend demo.AuthTest · parsesToken() matched no test"
    assert stale not in run(s("merge"), q, RELEASE, "--dry-run", "--no-fetch"), "a link that ran reported as stale"
    write(approved="2026-11-16", name="parsesTokenOld()")
    assert stale.replace("parsesToken()", "parsesTokenOld") in run(s("merge"), q, RELEASE, "--dry-run", "--no-fetch")
    path.unlink()
    run(s("coverage"), q, RELEASE)


@check("map: entry points extracted, calls linked, questions raised")
def t_map(q: Path):
    out = run(s("map"), q)
    data = yaml.safe_load((q / "specs" / "_map.yaml").read_text(encoding="utf-8"))
    ids = {e["id"]: e for e in data["entries"]}
    for key in ("incidencias-backend:POST /api/v1/incidents/{id}/attachments", "incidencias-backend:GET /api/v1/incidents",
                "incidencias-backend:POST /api/v1/auth/login", "incidencias-backend:job LoginAttemptService.unlockExpired",
                "incidencias-backend:entity Incident", "incidencias-app:route incidents/:id", "incidencias-app:route login"):
        assert key in ids, f"{key} not extracted: {sorted(ids)}"
    assert ids["incidencias-app:route incidents/:id"].get("guards") == ["authGuard"], ids["incidencias-app:route incidents/:id"]
    call = ids["incidencias-app:call POST /incidents/{id}/attachments"]
    assert call.get("calls") == ["incidencias-backend:POST /api/v1/incidents/{id}/attachments"], call
    assert "QUESTION incidencias-app:call DELETE /legacy/cleanup" in out, out
    assert "QUESTION incidencias-app:route login" in out and "has no guard" in out, out
    assert [m["prefix"] for m in data["modules"]] == ["LOGIN", "INC"] and data["baseline"]["incidencias-backend"], data
    # the document sections of a module (written by specs) survive a re-extraction
    data["modules"][0]["documents"] = ["Especificación funcional v3 § 4.2"]
    (q / "specs" / "_map.yaml").write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    run(s("map"), q)
    again = yaml.safe_load((q / "specs" / "_map.yaml").read_text(encoding="utf-8"))
    assert again["modules"][0].get("documents") == ["Especificación funcional v3 § 4.2"], again["modules"]


@check("map --check: completeness, then Evidence drift on the current branch")
def t_map_check(q: Path):
    out = run(s("map"), q, "--check", expect=1)
    assert "has no module" in out, out
    path = q / "specs" / "_map.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for e in data["entries"]:
        login = "auth" in e["id"] or "login" in e["id"].lower() or "LoginAttempt" in e["id"]
        e["module"] = "LOGIN" if login else "INC"
        if e["kind"] != "entity":
            e["requirements"] = ["LOGIN-R02"] if "LoginAttempt" in e["id"] else (["LOGIN-R01"] if login else ["INC-R01"])
        if "ping" in e["id"]:
            e.pop("module"), e.pop("requirements", None)
            e["ignored"] = "technical endpoint"
    for m in data["modules"]:
        m["state"] = "closed"
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    out = run(s("map"), q, "--check")
    assert "0 error(s)" in out and "may be stale" not in out, out
    backend = q.parent / "incidencias-backend"
    old = git(backend, "rev-parse", "HEAD")
    svc = backend / "src/main/kotlin/demo/auth/LoginAttemptService.kt"
    svc.write_text(svc.read_text(encoding="utf-8").replace("registerFailure", "recordFailure"), encoding="utf-8")
    commit_all(backend, "refactor: rename")
    out = run(s("map"), q, "--check")
    assert "LOGIN-R02: symbol LoginAttemptService.registerFailure not found" in out, out
    assert "LOGIN-004: symbol LoginAttemptService.registerFailure not found" in out, out  # known defects too
    status = run(s("status"), q)
    assert "Specs: 2 module(s): 2 closed" in status and "Drift: 2 requirement(s)" in status, status
    out = run(s("map"), q, "--check", "--ref", f"incidencias-backend={old}")
    assert "may be stale" not in out, out
    spec = q / "specs" / "LOGIN.md"
    good = spec.read_text(encoding="utf-8")
    spec.write_text(good.replace("LoginAttemptService.kt:8 ·", "LoginAttemptService.kt:99 ·", 1), encoding="utf-8")
    out = run(s("map"), q, "--check", expect=1)
    assert "past the end of the file" in out, out
    spec.write_text(good, encoding="utf-8")


@check("client_questions: the questionnaire for the client")
def t_client_questions(q: Path):
    spec = q / "specs" / "LOGIN.md"
    kept = spec.read_text(encoding="utf-8")
    params = ("\n### Parameters\n\n#### LOGIN-P01 · Minutos de bloqueo\n- **Where:** `LoginAttemptService.LOCK_MINUTES`\n"
              "- **Default:** 15\n- **Production:** Ask: client\n- **Affects:** LOGIN-R02, LOGIN-003\n\n"
              "#### LOGIN-P02 · Intentos antes del bloqueo\n- **Where:** `LoginAttemptService.MAX`\n- **Default:** 5\n"
              "- **Production:** Ask: client (LOGIN-Q01)\n- **Affects:** LOGIN-R02\n\n")
    spec.write_text(kept.replace("\n## 4. Functional requirements", params + "## 4. Functional requirements"), encoding="utf-8")
    try:
        run(s("client_questions"), q)
        text = (q / "specs" / "_client-questions.md").read_text(encoding="utf-8")
        assert "LOGIN-Q01" in text and "## Inicio de sesión" in text and "Affects" not in text, text
        # a parameter asked of the client is a question; one that cites an open question is not asked twice (R82)
        assert "**LOGIN-P01** · ¿Qué valor debe tener en producción «Minutos de bloqueo»?" in text and "LOGIN-P02" not in text, text
        assert "LOGIN_SERVICE" not in text and "LOCK_MINUTES" not in text, "internal detail in the questionnaire"
        assert "2 question(s) for the client open" in run(s("status"), q, "--no-fetch")
        assert "0 error(s)" in run(s("validate"), q), "the parameters are valid"
        # the same setting in two modules is one question with both IDs; a credential is asked as who provides it
        inc = q / "specs" / "INC.md"
        inc_kept = inc.read_text(encoding="utf-8")
        key = "- **Where:** variable de entorno\n- **Default:** sin valor\n- **Production:** Ask: client\n- **Affects:** {}\n\n"
        spec.write_text(spec.read_text(encoding="utf-8").replace(
            "## 4. Functional requirements", "#### LOGIN-P03 · Clave del correo (`mail.api.key`)\n" + key.format("LOGIN-R02")
            + "## 4. Functional requirements"), encoding="utf-8")
        inc.write_text(inc_kept.replace("\n## 4. Functional requirements", "\n### Parameters\n\n#### INC-P01 · Clave del correo (`mail.api.key`)\n"
                                        + key.format("INC-R01") + "## 4. Functional requirements"), encoding="utf-8")
        try:
            run(s("client_questions"), q)
            text = (q / "specs" / "_client-questions.md").read_text(encoding="utf-8")
            assert "- **LOGIN-P03, INC-P01** · ¿Quién nos dará «Clave del correo (`mail.api.key`)» de producción? No lo enviéis" in text, text
            assert text.count("mail.api.key") == 1, text
        finally:
            inc.write_text(inc_kept, encoding="utf-8")
    finally:
        spec.write_text(kept, encoding="utf-8")
        run(s("client_questions"), q)


@check("merge: every delta of the propose into the specs, propose and release delivered")
def t_merge(q: Path):
    spec = q / "specs" / "INC.md"
    before = spec.read_text(encoding="utf-8")
    # preparing: --dry-run reports conflicts (none here) and what the closing will need, without the coverage rules
    out = run(s("merge"), q, RELEASE, "--dry-run", "--no-fetch")
    assert "No conflicts between the 1 propose(s)" in out and "Before closing" in out, out
    assert "finding incidencias-backend:T01-F1 not reviewed" in out and "Dry run: nothing written." in out, out
    assert spec.read_text(encoding="utf-8") == before, "--dry-run wrote the spec"
    # the closing: a finding not reviewed blocks, and --force does not skip it (R78)
    out = run(s("merge"), q, RELEASE, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "x", expect=2)
    assert "--force does not skip them" in out and "incidencias-backend:T01-F1 not reviewed" in out, out
    out = run(s("findings"), q, PROPOSE, "--no-fetch", "--record", "incidencias-backend:T01-F1", "--deferred",
              "--decision", "Attachments of removed incidents: next propose", "--date", "2026-11-20")
    assert "Deferred: Attachments of removed incidents" in out, out
    assert "Deferred findings" not in run(s("status"), q, "--no-fetch"), "listed before the propose is delivered"
    # nor a requirement without Evidence, in its delta or in a plan's ### Evidence block at the recorded commit (R81)
    delta = q / "propose" / PROPOSE / "spec-deltas" / "delta_INC.md"
    kept = delta.read_text(encoding="utf-8")
    delta.write_text(kept.replace("- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.attach\n", ""), encoding="utf-8")
    out = run(s("merge"), q, RELEASE, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "x", expect=2)
    assert "INC-R02 has no Evidence in its delta or in any plan" in out and "not reviewed" not in out, out
    refusal = f"the closing will refuse: {PROPOSE}: INC-R02 has no Evidence in its delta or in any plan"
    assert refusal in run(s("status"), q, "--no-fetch"), "work pending, for status (R87)"
    # status --release and merge read the same closing rules: what merge refuses on, status warns of (R78, R81)
    out = run(s("status"), q, "--release", RELEASE, "--no-fetch")
    assert f"Warning: {refusal}" in out, out
    # the plans give it: one line per plan, without repeating a symbol; a malformed line or more than three refuse
    backend = q.parent / "incidencias-backend"
    plan = backend / "docs" / "plans" / PROPOSE / "T01-photo-attach.md"
    plan_kept = plan.read_text(encoding="utf-8")
    rel_path = q / "release" / RELEASE / "release.yaml"
    rel_kept = rel_path.read_text(encoding="utf-8")
    old_sha = yaml.safe_load(rel_kept)["repos"]["incidencias-backend"]["commit"]
    head = git(backend, "rev-parse", "HEAD")

    def with_block(lines: str) -> None:
        plan.write_text(plan_kept + "\n### Evidence\n" + lines, encoding="utf-8")
        sha = commit_all(backend, "docs: evidence")
        rel_path.write_text(rel_kept.replace(old_sha, sha), encoding="utf-8")
    ev = "incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:{} · AttachmentController.{}"
    with_block(f"- INC-R02: {ev.format(14, 'attach')}\n- INC-R02: {ev.format(15, 'attach')}\n")
    out = run(s("merge"), q, RELEASE, "--no-fetch", "--dry-run")
    assert "Evidence from the plans for 1 requirement(s): INC-R02" in out and "has no Evidence" not in out, out
    other = q.parent / "evidence-quality"
    shutil.copytree(q, other)
    run(s("merge"), other, RELEASE, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "x")
    written = (other / "propose" / PROPOSE / "spec-deltas" / "delta_INC.md").read_text(encoding="utf-8")
    assert f"- **Evidence** (internal): {ev.format(14, 'attach')}\n" in written and ev.format(15, "attach") not in written, written
    merged = (other / "specs" / "INC.md").read_text(encoding="utf-8")
    assert re.search(r"incidencias-backend@[0-9a-f]{7} src/main/kotlin/demo/incidents/AttachmentController\.kt:14 · AttachmentController\.attach", merged), \
        f"the Evidence did not reach the catalog with the sha of its Implemented on:\n{merged}"
    shutil.rmtree(other)
    with_block("- INC-R02: somewhere in the backend\n")
    out = run(s("merge"), q, RELEASE, "--no-fetch", "--dry-run")
    assert "a plan's ### Evidence block" in out and "is not `- <PREFIX>-R<NN>:" in out, out
    assert "a plan's ### Evidence block" in run(s("validate"), q, expect=None)
    with_block("".join(f"- INC-R02: {ev.format(n, f's{n}')}\n" for n in range(4)))
    assert "INC-R02 gets 4 Evidence lines from the plans" in run(s("merge"), q, RELEASE, "--no-fetch", "--dry-run")
    git(backend, "reset", "-q", "--hard", head)
    rel_path.write_text(rel_kept, encoding="utf-8")
    delta.write_text(kept, encoding="utf-8")
    # new work Not run: refused, and --force is the owner's decision, with who and why
    out = run(s("merge"), q, RELEASE, "--no-fetch", expect=2)
    assert "the delivery rules are not met" in out and "(new work is delivered verified)" in out and "--decided-by" in out, out
    assert "--force needs --decided-by" in run(s("merge"), q, RELEASE, "--force", expect=2)
    out = run(s("merge"), q, RELEASE, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "iOS lab down")
    assert "recorded in release.yaml → forced" in out, out
    rel = yaml.safe_load((q / "release" / RELEASE / "release.yaml").read_text(encoding="utf-8"))
    assert rel["forced"]["decided_by"] == "Owner" and rel["forced"]["reason"] == "iOS lab down" and rel["forced"]["checks"], rel
    run(s("report"), q, RELEASE)
    html = (q / "release" / RELEASE / "quality-report.html").read_text(encoding="utf-8")
    assert "Informe parcial" not in html and "decisión del responsable" in html and "iOS lab down" in html, "forced not in the report"

    # the final report runs after the merge: new and modified are told against the catalog before it, committed or not
    def case_block(html: str, cid: str) -> str:
        return html.split(f'<span class="id">{cid}</span>', 1)[1].split("</details>", 1)[0]
    for committed in (False, True):
        if committed:
            commit_all(q, "chore(release): merge the deltas")
            run(s("report"), q, RELEASE)
            html = (q / "release" / RELEASE / "quality-report.html").read_text(encoding="utf-8")
        assert "tag--new" in case_block(html, "INC-025"), f"a new case shown as modified (committed: {committed})"
        mod = case_block(html, "INC-011")
        assert "tag--mod" in mod and "Antes de esta entrega" in mod, f"a modified case without its before (committed: {committed})"
    after = spec.read_text(encoding="utf-8")
    assert "#### INC-025" in after and "### INC-R02" in after, "new items not merged"
    assert "#### INC-009" not in after and f"- INC-009 · Correo al responsable por cada adjunto · obsolete {RELEASE} ({PROPOSE})" in after, after
    dec = after.split("### INC-D01", 1)[1].split("\n## ", 1)[0]
    assert "24 horas" in dec and "Change" not in dec and "Delta" not in dec and "History" not in dec, dec
    req = after.split("### INC-R02", 1)[1].split("\n### ", 1)[0]
    assert after.index("## 4. Functional requirements") < after.index("### INC-R02") < after.index("## 6."), "INC-R02 misplaced"
    assert re.search(r"Evidence\*\* \(internal\): incidencias-backend@[0-9a-f]{7} ", req), f"Evidence without its sha:\n{req}"
    inc011 = after.split("#### INC-011", 1)[1].split("\n#### ", 1)[0].split("\n### ", 1)[0]
    assert "cerrada hace más de 24 horas" in inc011 and "- **Verification:** Backend: Automated · Web: Manual" in inc011 \
        and "rejects the attachment with 409" in inc011 and "- **Type:** Expected error" in inc011, f"a patch lost fields:\n{inc011}"
    assert f"| {RELEASE} ({PROPOSE}) | 3 new · 2 modified · 1 removed | INC-009, INC-011, INC-025, INC-026, INC-D01, INC-R02 |" in after, after
    for gone in ("**Feature:**", "**Delta:**", "**Requirement:**", "**History:**", "**Status:**"):
        assert gone not in after, f"{gone} reached the catalog"
    login = (q / "specs" / "LOGIN.md").read_text(encoding="utf-8")
    assert "#### LOGIN-005" in login and "**Feature:**" not in login, "the second delta was not merged"
    r01 = login.split("### LOGIN-R01", 1)[1].split("\n### ", 1)[0]
    assert "#### LOGIN-005" in r01 and f"| {RELEASE} ({PROPOSE}) | 1 new | LOGIN-005 |" in login, login
    fy = yaml.safe_load((q / "propose" / PROPOSE / "propose.yaml").read_text(encoding="utf-8"))
    assert fy["status"] == "delivered" and fy["delivered"]["release"] == RELEASE, fy
    run(s("merge"), q, RELEASE, expect=2)  # already delivered
    out = run(s("validate"), q, expect=None)
    assert "is new but already exists" not in out and "is not in specs/" not in out, "a delivered delta is checked against the catalog"


@check("deferred findings: listed by status once delivered, taken by a later propose-review with --from")
def t_deferred(q: Path):
    # t_merge deferred incidencias-backend:T01-F1 and delivered the propose
    out = run(s("status"), q, "--no-fetch")
    assert "Deferred findings: 1" in out and f"{PROPOSE} · incidencias-backend:T01-F1 · defect · Attachments of removed incidents" in out, out
    later = "20261201-borrado-incidencias"
    folder = q / "propose" / later
    folder.mkdir(parents=True)
    (folder / "propose.yaml").write_text(yaml.safe_dump({"schema": 1, "reference": later, "title": "Borrado", "status": "draft",
                                                         "features": [], "sprints": []}), encoding="utf-8")
    try:
        assert "Deferred by earlier proposes: 1" in run(s("findings"), q, later, "--no-fetch")
        assert "is not a finding deferred" in run(s("findings"), q, later, "--record", "incidencias-backend:T09-F1",
                                                    "--from", PROPOSE, "--decision", "x", expect=2)
        out = run(s("findings"), q, later, "--record", "incidencias-backend:T01-F1", "--from", PROPOSE,
                  "--decision", "New case INC-030", "--changed", "delta_INC.md (INC-030)", "--date", "2026-12-20")
        assert f"{PROPOSE}/incidencias-backend:T01-F1: defect · New case INC-030" in out, out
        written = (folder / "findings.md").read_text(encoding="utf-8")
        assert f"| {PROPOSE}/incidencias-backend:T01-F1 | incidencias-backend | defect | New case INC-030 |" in written, written
        assert "Deferred findings" not in run(s("status"), q, "--no-fetch"), "a taken finding is still listed"
        assert "already taken" in run(s("findings"), q, later, "--record", "incidencias-backend:T01-F1", "--from", PROPOSE,
                                      "--decision", "again", expect=2)
        original = (q / "propose" / PROPOSE / "findings.md").read_text(encoding="utf-8")
        assert "Deferred: Attachments of removed incidents" in original, "the original row changed"
    finally:
        shutil.rmtree(folder)


HOOKS = SCRIPTS.parent / "hooks" / "quality_hooks.py"


def hook(mode: str, payload: dict) -> str:
    import json
    res = subprocess.run([sys.executable, str(HOOKS), mode], input=json.dumps(payload), capture_output=True, text=True)
    assert res.returncode == 0, f"hook {mode} exited {res.returncode}: {res.stderr}"
    return res.stdout


@check("hooks: script-only files (findings.md included) and contract copies blocked, attribution blocked, spec validated, state at start")
def t_hooks(q: Path):
    edit = lambda p: hook("guard-edit", {"tool_name": "Edit", "cwd": str(q), "tool_input": {"file_path": str(p)}})
    out = edit(q / "release" / RELEASE / "results.yaml")
    assert '"deny"' in out and "record_result.py" in out, out
    assert '"deny"' in edit(q / "propose" / PROPOSE / "proposal.html")
    out = edit(q / "propose" / PROPOSE / "findings.md")
    assert '"deny"' in out and "findings.py --record" in out and "propose-review" in out, out
    assert edit(q / "propose" / PROPOSE / "decisions.md") == "" and edit(q / "propose" / PROPOSE / "propose.yaml") == ""
    assert edit(q.parent / "incidencias-backend" / "docs" / "plans" / PROPOSE / "_findings.md") == "", "a plan writes its repo's findings"
    assert edit(q / "specs" / "LOGIN.md") == "" and edit(q / "release" / RELEASE / "release.yaml") == ""
    backend = q.parent / "incidencias-backend"
    out = edit(backend / "contracts" / "push" / "incident-photo-added.json")
    assert '"deny"' in out and "sync_contracts.py" in out and "propose-review" in out, out
    assert edit(backend / "src" / "Main.kt") == "" and edit(Path("/tmp/elsewhere.txt")) == ""

    bash = lambda c: hook("guard-commit", {"tool_name": "Bash", "cwd": str(q), "tool_input": {"command": c}})
    assert '"deny"' in bash('git commit -m "feat: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>"')
    assert '"deny"' in bash('gh pr create --body "Generated with Claude Code"')
    assert bash('git commit -m "feat(auth): lock after five attempts"') == ""
    assert bash('echo "Co-Authored-By: Claude"') == "", "only commits, tags, merges and PRs are checked"

    spec = q / "specs" / "LOGIN.md"
    good = spec.read_text(encoding="utf-8")
    check = lambda: hook("check-spec", {"tool_name": "Edit", "cwd": str(q), "session_id": f"test-{q.name}",
                                        "tool_input": {"file_path": str(spec)}})
    spec.write_text(good.replace("## 3. Domain", "## 3. Types"), encoding="utf-8")
    out = check()
    assert '"block"' in out and "3. Types" in out, out
    assert check() == "", "an error already reported in the session is not repeated"
    spec.write_text(good.replace("## 3. Domain", "## 3. Types").replace("## 1. Purpose", "## 1. Goal"), encoding="utf-8")
    out = check()
    assert '"block"' in out and "1. Goal" in out and "already reported" in out and "3. Types" not in out, out
    spec.write_text(good, encoding="utf-8")
    assert check() == ""
    spec.write_text(good.replace("## 3. Domain", "## 3. Types"), encoding="utf-8")
    assert '"block"' in check(), "an error fixed and introduced again is new"
    spec.write_text(good, encoding="utf-8")
    check()

    out = hook("session-start", {"hook_event_name": "SessionStart", "cwd": str(q.parent)})
    assert "incidencias-quality" in out and "quality-status" in out and "20261103-fotos-incidencia" not in out, out
    assert hook("session-start", {"hook_event_name": "SessionStart", "cwd": "/tmp"}) == ""


@check("doctor without product.yaml: guesses the repos and their stacks")
def t_doctor_bootstrap(root: Path):
    folder = root / "boot"
    for name in ("incidencias-backend", "incidencias-app"):
        shutil.copytree(FIXTURE / name, folder / name)
        git(folder / name, "init", "-q")
    (folder / "boot-quality").mkdir()
    out = run(s("doctor"), folder / "boot-quality")
    assert "No product.yaml yet" in out, out
    block = yaml.safe_load(out.split("fill the urls):", 1)[1].split("\n\n", 2)[1])
    stacks = {r["name"]: (r["stack"], r["platforms"]) for r in block["repos"]}
    assert stacks == {"incidencias-backend": ("springboot", ["Backend"]), "incidencias-app": ("angular", ["Web"])}, stacks


@check("migrate_specs: format 1 to 2 on a copy (History table, sha from the baseline or the release, known defects, parameters, obsolete, answered questions), then --finish per module")
def t_migrate(root: Path):
    q = root / "migrate" / "incidencias-quality"
    shutil.copytree(FIXTURE / "incidencias-quality", q)
    shutil.copytree(FIXTURE.parent / "fixture-v1", q, dirs_exist_ok=True)   # product.yaml and specs/ in format 1
    (q / "README.md").unlink()
    base, rel = "a" * 40, "b" * 40
    for p in q.rglob("*.md"):
        p.write_text(p.read_text(encoding="utf-8").replace("COMMIT_BACKEND", base).replace("COMMIT_APP", base), encoding="utf-8")
    for p in q.rglob("*.yaml"):
        p.write_text(p.read_text(encoding="utf-8").replace("COMMIT_BACKEND", rel).replace("COMMIT_APP", rel), encoding="utf-8")
    login, inc = q / "specs" / "LOGIN.md", q / "specs" / "INC.md"
    text = login.read_text(encoding="utf-8").replace(
        "| LoginAttempt | counting · locked |\n",
        "| LoginAttempt | counting · locked |\n\n**Parameters**\n\n| Parameter | Where | Default | Production | Affects |\n"
        "|---|---|---|---|---|\n| Intentos antes del bloqueo | `LoginAttemptService.MAX` | 5 | Ask: client | LOGIN-R02, LOGIN-003 |\n")
    text = text.replace("· LoginAttemptService.registerFailure\n- **History:** added (current behaviour, 2026-10-01)\n",
                        "· LoginAttemptService.registerFailure\n- **History:** added (current behaviour, 2026-10-01)\n\n"
                        "**Lista no funcional de LOGIN (revisada 2026-10-01):** sin límite de sesiones.\n")
    login.write_text(text + "- **LOGIN-Q02** · Ask: owner · ¿Se desbloquea al cambiar la contraseña? · Affects: LOGIN-R02\n", encoding="utf-8")
    pv1 = q / "product.yaml"
    pv1.write_text(pv1.read_text(encoding="utf-8").replace(
        "e2e: false", "  - prefix: ALRT\n    name: Alertas\n  - prefix: NOTIF\n    name: Notificaciones\ne2e: false", 1),
        encoding="utf-8")   # NOTIF: a module declared with no spec yet
    empty = q / "specs" / "ALRT.md"
    empty.write_text("# ALRT — Alertas\n\n> **Platforms:** Backend\n\n## 1. Purpose\n\nAlertas; hoy no existen.\n\n"
                     "## 3. Domain types\n\nNinguno hoy.\n\n## 4. Functional requirements\n\nNinguno hoy.\n\n"
                     "## 7. Contracts\n\nNinguno hoy.\n\n## 8. Edge cases and errors\n\nNinguno hoy.\n", encoding="utf-8")
    git(q, "init", "-q")
    commit_all(q, "with LOGIN-Q02")
    login.write_text(text, encoding="utf-8")                         # LOGIN-Q02 answered before the migration
    defect = ("#### INC-012 · El correo no lleva un adjunto de más de 10 MB\n- **Type:** Known defect\n- **Status:** Active\n"
              "- **Priority:** Normal\n- **Dado** una incidencia con responsable\n- **Cuando** alguien adjunta un fichero de 12 MB\n"
              "- **Entonces** el correo llega sin el adjunto\n- **Expected:** el correo lleva un enlace al adjunto\n"
              "- **Verification:** Backend: Manual\n- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/incidents/MailSender.kt:20 · MailSender.send\n"
              "- **History:** added (current behaviour, 2026-10-01)\n\n"
              "#### INC-010 · Aviso por SMS\n- **Type:** Success\n- **Status:** Obsolete\n- **Priority:** Normal\n- **Dado** una incidencia\n"
              "- **Cuando** cambia\n- **Entonces** llega un SMS\n- **Verification:** Backend: Manual\n"
              "- **History:** added (current behaviour, 2026-10-01) · 20261215: obsolete (20261103-fotos-incidencia)\n\n")
    loose = ("#### INC-020 · Dos adjuntos a la vez\n- **Type:** Edge case\n- **Status:** Active\n- **Priority:** Normal\n"
             "- **Dado** una incidencia abierta\n- **Cuando** dos personas adjuntan a la vez\n- **Entonces** se guardan los dos\n"
             "- **Verification:** Backend: Manual\n"
             "- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.add\n"
             "- **History:** added (current behaviour, 2026-10-01)\n  - modified (owner 2026-10-05: ya no es un defecto)\n\n")
    text = inc.read_text(encoding="utf-8")
    plain = "- **Contract:** `push/incident-photo-added.json` · produced by: Backend · consumed by: Web · fields: type, incidentId"
    text = text.replace("- **Verification:** Backend: Automated\n- **History:** added (current behaviour, 2026-10-01)\n\n#### INC-011",
                        f"- **Verification:** Backend: Automated\n{plain}\n- **History:** added (current behaviour, 2026-10-01)\n\n#### INC-011")
    text = text.replace("- **History:** added (current behaviour, 2026-10-01)\n\n#### INC-009",
                        "- **History:** added (current behaviour, 2026-10-01) · 20261215: modified (20261103-fotos-incidencia)\n\n#### INC-009")
    text = text.replace("- **Entonces** ve \"La incidencia está cerrada\" y no se adjunta nada\n- **Verification:** Backend: Automated · Web: Manual\n"
                        "- **History:** added (current behaviour, 2026-10-01)\n",
                        "- **Entonces** ve \"La incidencia está cerrada\" y no se adjunta nada\n- **Verification:** Backend: Automated · Web: Manual\n"
                        "- **History:** added (current behaviour, 2026-10-01); modified (current behaviour, 2026-10-02): el aviso ya no se repite\n\n" + defect)
    inc.write_text(text.replace("## 8. Edge cases and errors\n", "## 8. Edge cases and errors\n\n" + loose
                                + "**Lista no funcional de INC (revisada 2026-10-01):** adjuntos sin límite de tamaño.\n\n"), encoding="utf-8")
    commit_all(q, "before the migration")
    before = {p.name: p.read_text(encoding="utf-8") for p in (login, inc, q / "product.yaml")}

    # F10: a Baseline commit that a squash merge left unreachable is an error with its candidate; --rebase writes
    # the squash commit instead, each line found again where its symbol is declared, and a History row
    code = root / "migrate" / "incidencias-backend"
    cited = {}
    for f in (login, inc):
        for path, name in re.findall(r"incidencias-backend (\S+?):\d+ · ([\w.]+)", f.read_text(encoding="utf-8")):
            cited.setdefault(path, set()).add(name.split(".")[-1])
    for path, names in cited.items():
        src = code / path
        src.parent.mkdir(parents=True, exist_ok=True)
        body = ["// moved down by the squash"] * 40 + [f"    fun {n}() {{}}" for n in sorted(names)]
        src.write_text("\n".join(["class X {", "    // calls " + " ".join(sorted(names))] + body + ["}"]) + "\n", encoding="utf-8")
    git(code, "init", "-q")
    (code / "README.md").write_text("backend\n", encoding="utf-8")
    git(code, "add", "README.md")
    git(code, "-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "first")
    squash = commit_all(code, "Merged in feature/quality-setup (pull request #5)")   # one parent, like a squash merge
    out = run(s("migrate_specs"), q, "--dry-run", expect=1)
    assert "ERROR    incidencias-backend@aaaaaaa (Baseline 2026-10-01 of INC, LOGIN" in out, out
    assert f"candidate: {squash[:7]} " in out and "«Merged in feature/quality-setup (pull request #5)»" in out, out
    assert "incidencias-app is not cloned next to the quality repo" in out and "Nothing written" in out, out
    out = run(s("migrate_specs"), q, "--dry-run", "--rebase", f"incidencias-backend@aaaaaaa={squash[:7]}",
              "--rebase", f"incidencias-backend@bbbbbbb={squash[:7]}")
    assert f"incidencias-backend@aaaaaaa → {squash[:7]}" in out and "Evidence line(s) moved to their symbol" in out, out
    assert "nothing written" in out, out
    assert "is not a commit of incidencias-backend" in run(s("migrate_specs"), q, "--dry-run", "--rebase",
                                                           "incidencias-backend@aaaaaaa=1234567", expect=1)
    pre = {p.name: p.read_text(encoding="utf-8") for p in (login, inc, q / "product.yaml")}
    run(s("migrate_specs"), q, "--rebase", f"incidencias-backend@aaaaaaa={squash[:7]}",
        "--rebase", f"incidencias-backend@bbbbbbb={squash[:7]}")
    lo = login.read_text(encoding="utf-8")
    line = next(n for n, l in enumerate((code / "src/main/kotlin/demo/auth/AuthController.kt").read_text().splitlines(), 1)
                if "fun " in l)
    assert f"incidencias-backend@{squash[:7]} src/main/kotlin/demo/auth/AuthController.kt:{line} ·" in lo, lo
    assert f"migration: Evidence re-based from incidencias-backend@aaaaaaa to incidencias-backend@{squash[:7]} (commit gone)" in lo, lo
    for name, text in pre.items():   # back to format 1, and without the code repo, for the rest of the check
        (q / ("product.yaml" if name == "product.yaml" else f"specs/{name}")).write_text(text, encoding="utf-8")
    shutil.rmtree(code)

    out = run(s("migrate_specs"), q, "--dry-run")
    assert "nothing written" in out and "INC-020" in out and "LOGIN-004" in out, out
    assert "case(s) with Evidence of their own, to move to the requirement (one to three) or drop: INC-020" in out, out
    assert "INC: text of the old section 8" in out and "«**Lista no funcional de INC" in out, out
    assert "module(s) of product.yaml with no spec, which this migration does not cover" in out and ": NOTIF" in out, out
    assert "LOGIN: parameter(s) whose production value goes to the client's questionnaire" in out and "LOGIN-P01" in out, out
    product_v1 = before["product.yaml"]
    (q / "product.yaml").write_text("\n".join(l for l in product_v1.splitlines() if not l.startswith("plan_language:")) + "\n",
                                    encoding="utf-8")
    out = run(s("migrate_specs"), q, "--dry-run")   # no team language: the dry run warns and still shows the table
    assert "WARNING  product.yaml has no `team_language`" in out and "History row(s)" in out and "nothing written" in out, out
    assert "no `team_language`" in run(s("migrate_specs"), q, expect=1)
    (q / "product.yaml").write_text(product_v1, encoding="utf-8")
    assert {p.name: p.read_text(encoding="utf-8") for p in (login, inc, q / "product.yaml")} == before, "--dry-run wrote"

    out = run(s("migrate_specs"), q)
    assert "1 line(s) made internal" in out, out
    product = (q / "product.yaml").read_text(encoding="utf-8")
    assert "team_language: en" in product and "plan_language" not in product, product
    assert "spec_format: 2" in product and "spec_migration: in_progress" in product, product
    lo = login.read_text(encoding="utf-8")
    for gone in ("Baseline", "- **Kind:**", "- **Status:**", "- **Priority:** Normal", "- **History:**", "| Parameter |",
                 "**Parameters**", "## 6. ", "Edge cases and errors"):
        assert gone not in lo, f"LOGIN still has {gone!r}"
    for kept in ("## 3. Domain\n", "### Parameters", "#### LOGIN-P01 · Intentos antes del bloqueo", "- **Production:** Ask: client",
                 "- **Affects:** LOGIN-R02, LOGIN-003", "- **Priority:** High",
                 "incidencias-backend@aaaaaaa src/main/kotlin/demo/auth/AuthController.kt:12", "- **Detail** (internal):",
                 "## 7. Contracts", "## 8. Known defects\n", "### LOGIN-004 · ",
                 "- **Today:** Dado un usuario con 4 intentos fallidos seguidos, cuando entra",
                 "| 2026-10-01 | current behaviour | added | * |", "answered before the migration | LOGIN-Q02 |"):
        assert kept in lo, f"LOGIN lacks {kept!r}:\n{lo}"
    assert "- **Affects:**" not in lo.split("### LOGIN-004")[1].split("##")[0], "LOGIN-004 has no requirement to point to"
    ic = inc.read_text(encoding="utf-8")
    for kept in ("incidencias-backend@bbbbbbb src/main/kotlin/demo/incidents/AttachmentController.kt:14",
                 "### INC-012 · ", "- **Affects:** INC-R01", "incidencias-backend@aaaaaaa src/main/kotlin/demo/incidents/MailSender.kt:20",
                 "## 10. Obsolete\n\n- INC-010 · Aviso por SMS · obsolete 20261215 (20261103-fotos-incidencia)",
                 "| 2026-10-02 | current behaviour | modified: el aviso ya no se repite | INC-011 |",
                 "| 2026-12-15 | 20261215 (20261103-fotos-incidencia) | 1 modified · 1 obsolete | INC-010, INC-R01 |",
                 "#### INC-020 · Dos adjuntos a la vez",
                 "- **Contract** (internal): `push/incident-photo-added.json` · produced by: Backend"):
        assert kept in ic, f"INC lacks {kept!r}:\n{ic}"
    assert "- **Contract:**" not in ic, "a Contract line left as a plain field"
    assert "\n\n\n" not in lo and "\n\n\n" not in ic, "a double blank line left by the pass"
    # the text of the old section 8 is kept at its top, not lost after a known defect nor glued to a loose case
    assert "## 8. Known defects\n\n**Lista no funcional de INC" in ic, ic
    assert "## 8. Known defects\n\n**Lista no funcional de LOGIN (revisada 2026-10-01):** sin límite de sesiones." in lo, lo
    # the continued History entry is a row of section 11, not a line left under the case; the Evidence keeps the
    # sha of the last entry that read the code (2026-10-05 has no Baseline: the owner's note did not)
    assert "  - modified (owner" not in ic and "| 2026-10-05 | current behaviour | modified | INC-020 |" in ic, ic
    assert "incidencias-backend@aaaaaaa src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.add" in ic, ic
    assert "#### INC-012" not in ic and "#### INC-010" not in ic, "a known defect or an obsolete case left in the body"
    assert "already in format 2" in run(s("migrate_specs"), q, expect=1)
    commit_all(q, "docs(specs): migrate the specs to format 2, mechanical pass")

    # a module with no requirement has no concept to give: it finishes without --domain and loses section 3
    out = run(s("migrate_specs"), q, "--finish", "ALRT")
    assert "section 3 removed: no requirement in the module" in out, out
    al = empty.read_text(encoding="utf-8")
    assert "## 3. " not in al and "## 7. " not in al and "## 8. " not in al and "## 4. Functional requirements" in al, al

    concepts = root / "migrate" / "inc-domain.md"
    concepts.write_text("- **Incidencia** — un problema que alguien abre y el responsable cierra\n", encoding="utf-8")
    out = run(s("migrate_specs"), q, "--finish", "INC", "--domain", concepts, expect=1)
    assert "INC-020 is a loose case" in out, out
    ic = inc.read_text(encoding="utf-8")
    block = ic[ic.index("#### INC-020"):]
    block = block[:block.index("\n## ")] if "\n## " in block else block
    ic = ic.replace(block, "").replace("## 6. Design decisions", block.rstrip() + "\n\n## 6. Design decisions")
    rescued = ("#### INC-021 · El adjunto conserva su nombre\n- **Type:** Success\n- **Dado** una incidencia abierta\n"
               "- **Cuando** alguien adjunta «plano.pdf»\n- **Entonces** el adjunto se llama «plano.pdf»\n- **Verification:** Backend: Manual\n\n")
    ic = ic.replace("#### INC-020 · ", rescued + "#### INC-020 · ")   # a rule of Detail the owner made a case
    inc.write_text(ic, encoding="utf-8")
    out = run(s("migrate_specs"), q, "--finish", "INC", "--domain", concepts, expect=1)
    assert "INC-020 is a case with Evidence of its own" in out, out
    ic = re.sub(r"(#### INC-020 · [^\n]*\n(?:- \*\*(?!Evidence)[^\n]*\n)*)- \*\*Evidence\*\*[^\n]*\n", r"\1", ic)
    inc.write_text(ic, encoding="utf-8")
    lo = login.read_text(encoding="utf-8")   # a rule of INC's Detail that belongs to LOGIN, written there (another module)
    login.write_text(lo.replace("## 5. Non-functional requirements",
                                "#### LOGIN-005 · Un usuario bloqueado no puede adjuntar\n- **Type:** Expected error\n"
                                "- **Dado** un usuario bloqueado\n- **Cuando** intenta adjuntar\n- **Entonces** no puede\n"
                                "- **Verification:** Backend: Manual\n\n## 5. Non-functional requirements"), encoding="utf-8")
    commit_all(q, "docs(specs): INC, the owner's decisions")   # committed before --finish: the row still comes
    out = run(s("migrate_specs"), q, "--finish", "INC", "--domain", concepts, expect=1)
    assert "section 8 still has text (`**Lista no funcional de INC" in out, out
    ic = inc.read_text(encoding="utf-8").replace("**Lista no funcional de INC (revisada 2026-10-01):** adjuntos sin límite de tamaño.\n", "")
    inc.write_text(ic, encoding="utf-8")
    assert "tables or prose" in run(s("migrate_specs"), q, "--finish", "INC", expect=1)
    aliased = root / "migrate" / "inc-domain-aliased.md"
    aliased.write_text("- **Incidencia** (o aviso) — un problema que alguien abre\n", encoding="utf-8")
    out = run(s("migrate_specs"), q, "--finish", "INC", "--domain", aliased, expect=1)
    assert "nothing goes between the name and `—`" in out and "- **Incidencia** — un problema que alguien abre… (o aviso)" in out, out
    aliased.write_text("\n", encoding="utf-8")
    assert "has no concept line" in run(s("migrate_specs"), q, "--finish", "INC", "--domain", aliased, expect=1)
    out = run(s("migrate_specs"), q, "--finish", "INC", "--domain", concepts, "--dry-run")
    assert inc.read_text(encoding="utf-8") == ic, "--finish --dry-run wrote"
    out = run(s("migrate_specs"), q, "--finish", "INC", "--domain", concepts)
    assert "Still to finish: LOGIN" in out and "a History row for INC-021" in out, out
    ic = inc.read_text(encoding="utf-8")
    assert ic.rstrip().endswith("| owner | migration: rules from Detail | INC-021 |"), ic[-400:]
    assert "- **Detail**" not in ic and "## 7. " not in ic and "| Incident |" not in ic, ic
    assert "## 3. Domain\n\n- **Incidencia** — un problema" in ic, ic
    assert "spec_migration" in (q / "product.yaml").read_text(encoding="utf-8")

    out = run(s("migrate_specs"), q, "--finish", "LOGIN", "--domain", concepts, expect=1)
    assert "LOGIN-004 is a known defect without `Affects`" in out, out
    lo = login.read_text(encoding="utf-8").replace("**Lista no funcional de LOGIN (revisada 2026-10-01):** sin límite de sesiones.\n", "")
    lo = lo.replace("· LoginAttemptService.registerFailure\n\n## 9.",
                                                   "· LoginAttemptService.registerFailure\n- **Affects:** LOGIN-R02\n\n## 9.")
    login.write_text(lo, encoding="utf-8")
    out = run(s("migrate_specs"), q, "--finish", "LOGIN", "--domain", concepts)
    assert "spec_migration removed" in out and "a History row for LOGIN-005" in out, out   # written by INC's decisions
    lo = login.read_text(encoding="utf-8")
    assert "### Parameters" in lo and "#### LOGIN-P01" in lo and "- **Detail**" not in lo and "## 7. " not in lo, lo
    assert "spec_migration" not in (q / "product.yaml").read_text(encoding="utf-8")

    # a `Contract` line still in the format 1 spelling is read (validate checks its path) and flagged
    ic = inc.read_text(encoding="utf-8")
    inc.write_text(ic.replace("- **Contract** (internal): `push/incident-photo-added.json`", "- **Contract:** `push/missing.json`"),
                   encoding="utf-8")
    out = run(s("validate"), q, expect=1)
    assert "Contract `push/missing.json` is not in the quality repo's contracts/" in out, out
    assert "`- **Contract:**` is internal" in out, out

    # two reviewers in parallel named one third party twice, and one payload got two files: validate warns (F19)
    for path in ("thirdparty/newrelic/README.md", "thirdparty/new-relic/README.md", "thirdparty/firebase/README.md",
                 "thirdparty/firebase-cloud-messaging/README.md", "analytics/events.json", "analytics/events.md"):
        f = q / "contracts" / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("recording: pending\n", encoding="utf-8")
    out = run(s("validate"), q, expect=1)
    assert "`new-relic` and `newrelic` look like the same system" in out, out
    assert "`firebase` and `firebase-cloud-messaging` look like the same system" in out, out
    assert "events.json, events.md in `analytics`: one payload, one file" in out, out


@check("new product: modules and initial version from the first propose, the catalog born on delivery, then only the map")
def t_new_product(root: Path):
    base = root / "new"
    backend, q = base / "tareas-backend", base / "tareas-quality"
    # setup §3.2: only the quality repo, product.yaml with the repo to come and no modules
    for d in ("specs", "propose", "release"):
        (q / d).mkdir(parents=True)
        (q / d / ".gitkeep").write_text("", encoding="utf-8")
    product = {"schema": 1, "product": "tareas", "name": "Tareas", "client": "Cliente Demo", "language": "es",
               "repos": [{"name": "tareas-backend", "url": "", "stack": "springboot", "platforms": ["Backend"]}],
               "modules": [], "e2e": False}
    (q / "product.yaml").write_text(yaml.safe_dump(product, sort_keys=False, allow_unicode=True), encoding="utf-8")
    git(q, "init", "-q")
    commit_all(q)
    assert "0 error(s)" in run(s("validate"), q)
    assert "first propose for a new product" in run(s("status"), q)
    # the first propose: the module, one delta per module, a skeleton feature the others depend on
    product["modules"] = [{"prefix": "TASK", "name": "Tareas"}]
    (q / "product.yaml").write_text(yaml.safe_dump(product, sort_keys=False, allow_unicode=True), encoding="utf-8")
    ref = "20261201-version-inicial"
    folder = q / "propose" / ref
    (folder / "spec-deltas").mkdir(parents=True)
    (folder / "propose.yaml").write_text(yaml.safe_dump({
        "schema": 1, "reference": ref, "title": "Versión inicial", "summary": "Primera versión de la aplicación de tareas.",
        "requested_on": "2026-11-20", "status": "closed", "closed": {"date": "2026-11-25", "by": "Responsable Demo"},
        "proposals_sent": [], "planned_versions": {"tareas-backend": "1.0.0"}, "client_comments": [],
        "sprints": [{"id": "S1", "name": "Versión inicial"}],
        "features": [{"id": "T01", "name": "skeleton", "description": "Esqueleto del backend", "sprint": "S1",
                      "repos": ["tareas-backend"]},
                     {"id": "T02", "name": "create-task", "description": "Crear tareas", "sprint": "S1",
                      "repos": ["tareas-backend"], "depends_on": ["T01"]}]}, sort_keys=False, allow_unicode=True), encoding="utf-8")
    (folder / "decisions.md").write_text(f"# Decisions · {ref}\n\n| # | Question | Decision | Type | Affects | Who | Date |\n"
                                         "|---|----------|----------|------|---------|-----|------|\n", encoding="utf-8")
    (folder / "spec-deltas" / "delta_TASK.md").write_text(f"""# Spec delta · {ref} · TASK

Petición del cliente: "Una aplicación para gestionar las tareas del equipo".

## TASK

### Purpose

Gestionar las tareas del equipo.

### Scope

**Includes:** crear tareas.
**Excludes:** asignarlas a otra persona.

### TASK-R01 · Crear tareas
- **Delta:** new
- **Statement:** El usuario puede crear una tarea con un título.
- **Evidence** (internal): tareas-backend src/main/kotlin/demo/tasks/TaskController.kt:8 · TaskController.create

#### TASK-001 · Crear una tarea
- **Delta:** new
- **Feature:** T02
- **Type:** Success
- **Priority:** High
- **Dado** un usuario del equipo
- **Cuando** crea una tarea con el título "Revisar el informe"
- **Entonces** la tarea aparece en su lista
- **Verification:** Backend: Automated
""", encoding="utf-8")
    close_propose(q, ref)
    run(s("proposal"), q, ref)
    # the skeleton feature built the project; the implementation of T02 wrote the code and its test
    src = backend / "src/main/kotlin/demo/tasks/TaskController.kt"
    src.parent.mkdir(parents=True)
    src.write_text("package demo.tasks\n\nimport org.springframework.web.bind.annotation.*\n\n@RestController\n"
                   '@RequestMapping("/api/v1/tasks")\nclass TaskController {\n    @PostMapping fun create() = TODO()\n}\n',
                   encoding="utf-8")
    (backend / "docs" / "plans" / ref).mkdir(parents=True)
    for fid, name in (("T01", "skeleton"), ("T02", "create-task")):
        (backend / "docs" / "plans" / ref / f"{fid}-{name}.md").write_text(
            f"# Plan · {ref}/{fid} · tareas-backend\n\n**Plan:** Closed on 2026-11-26\n**Implemented on** 2026-11-28\n",
            encoding="utf-8")
    git(backend, "init", "-q")
    sha = commit_all(backend)
    rel = "20261215"
    (q / "release" / rel).mkdir()
    (q / "release" / rel / "release.yaml").write_text(yaml.safe_dump({
        "schema": 1, "release": rel, "status": "planned", "delivered_on": None, "environment": "staging", "proposes": [ref],
        "repos": {"tareas-backend": {"version": "1.0.0", "branch": "develop", "commit": sha, "automated_results": "local"}}},
        sort_keys=False), encoding="utf-8")
    commit_all(q)
    # deliver: the run, the matrix, the merge that creates the catalog, the final report
    xml = backend / "build/test-results/test/TEST-tasks.xml"
    xml.parent.mkdir(parents=True)
    xml.write_text('<testsuite name="tasks" tests="1"><testcase classname="demo.tasks.TaskControllerTest" '
                   'name="TASK_001_createsTask()"/></testsuite>', encoding="utf-8")
    run(s("collect_run"), q, rel, "tareas-backend", "build/test-results", "--command", "./gradlew test")
    run(s("coverage"), q, rel)
    cov = yaml.safe_load((q / "release" / rel / "coverage.yaml").read_text(encoding="utf-8"))
    assert [(c["case"], c["status"]) for c in cov["checks"]] == [("TASK-001", "OK")], cov["checks"]
    out = run(s("validate"), q)
    assert "0 error(s)" in out, out
    out = run(s("merge"), q, rel)
    assert "TASK: new spec file" in out, out
    spec = (q / "specs" / "TASK.md").read_text(encoding="utf-8")
    assert "Gestionar las tareas del equipo" in spec and "asignarlas a otra persona" in spec, spec[:400]
    assert "### TASK-R01" in spec and "#### TASK-001" in spec and f"| {rel} ({ref}) | 2 new | TASK-001, TASK-R01 |" in spec, spec
    assert "spec_format: 2" in (q / "product.yaml").read_text(encoding="utf-8"), "a new product's catalog is born in format 2"
    out = run(s("validate"), q)
    assert "0 error(s)" in out, out
    run(s("report"), q, rel)
    html = (q / "release" / rel / "quality-report.html").read_text(encoding="utf-8")
    assert "TASK-001" in html and "Informe parcial" not in html, "the report of the delivered release is partial"
    # specs, map only: extract, assign by the Evidence, close the module
    assert "no product map yet" in run(s("status"), q)
    run(s("map"), q)
    path = q / "specs" / "_map.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    entry = next(e for e in data["entries"] if e["id"] == "tareas-backend:POST /api/v1/tasks")
    entry["module"], entry["requirements"] = "TASK", ["TASK-R01"]
    for m in data["modules"]:
        m["state"], m["closed_on"] = "closed", "2026-12-16"
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    out = run(s("map"), q, "--check")
    assert "0 error(s)" in out and "may be stale" not in out, out
    assert "Specs: 1 module(s): 1 closed" in run(s("status"), q)


def write_propose(q: Path, ref: str, features: list, deltas: dict, sprints: list | None = None) -> None:
    folder = q / "propose" / ref
    (folder / "spec-deltas").mkdir(parents=True, exist_ok=True)
    (folder / "propose.yaml").write_text(yaml.safe_dump({
        "schema": 1, "reference": ref, "title": ref, "summary": "Propuesta de prueba.", "requested_on": "2026-11-10",
        "status": "closed", "closed": {"date": "2026-11-12", "by": "Responsable Demo"}, "proposals_sent": [],
        "planned_versions": {"incidencias-backend": "2.5.0"}, "client_comments": [],
        "sprints": sprints or [{"id": "S1", "name": "Único"}], "features": features}, sort_keys=False, allow_unicode=True),
        encoding="utf-8")
    (folder / "decisions.md").write_text(f"# Decisions · {ref}\n\n| # | Question | Decision | Type | Affects | Who | Date |\n"
                                         "|---|----------|----------|------|---------|-----|------|\n", encoding="utf-8")
    for prefix, body in deltas.items():
        (folder / "spec-deltas" / f"delta_{prefix}.md").write_text(f"# Spec delta · {ref} · {prefix}\n\n## {prefix}\n\n{body}",
                                                                    encoding="utf-8")


def implement(repo: Path, ref: str, fid: str, name: str) -> None:
    path = repo / "docs" / "plans" / ref / f"{fid}-{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# Plan · {ref}/{fid} · {repo.name}\n\n**Propose:** {ref} · **Feature:** {fid} · **Language:** es\n\n"
                    "## Plan status\n\n**Plan:** Closed on 2026-11-20 at 1234567\n**Implemented on** 2026-11-25\n", encoding="utf-8")


LOGIN_R02_EVIDENCE = "- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/auth/LoginAttemptService.kt:8 · LoginAttemptService.registerFailure\n"
DELTA_UNLOCK = """### LOGIN-R02 · Bloqueo tras intentos fallidos
- **Delta:** modified
- **Change:** la cuenta bloqueada se puede desbloquear desde el correo
- **Statement:** La cuenta DEBE bloquearse un tiempo tras varios intentos fallidos seguidos, y el usuario PUEDE desbloquearla desde un correo.

#### LOGIN-006 · Desbloqueo desde el correo
- **Delta:** new
- **Feature:** T01
- **Type:** Success
- **Dado** un usuario con la cuenta bloqueada
- **Cuando** abre el enlace del correo de desbloqueo
- **Entonces** puede volver a entrar
- **Verification:** Backend: Automated
"""


def t_deliver_flow(root: Path):
    """deliver end to end (R74–R79): two proposes and one taken out, a feature missing at a recorded commit, a
    conflict, regression_skip, a case without a test, a finding not reviewed and an Evidence missing at the closing,
    a deferred finding, a forced closing."""
    q = setup(root / "flow")
    backend, app = q.parent / "incidencias-backend", q.parent / "incidencias-app"
    unlock, export, rid = "20261110-desbloqueo", "20261120-exportar", "20261220"
    write_propose(q, unlock, [{"id": "T01", "name": "unlock-by-email", "description": "Desbloqueo por correo", "sprint": "S1",
                               "repos": ["incidencias-backend"]}], {"LOGIN": DELTA_UNLOCK})
    close_propose(q, unlock)
    write_propose(q, export, [{"id": "T01", "name": "export-csv", "description": "Exportar", "sprint": "S1",
                               "repos": ["incidencias-backend"]}],
                  {"INC": "### New cases\n\n#### INC-030 · Exportar incidencias\n- **Delta:** new\n"
                          "- **Requirement:** INC-R01\n- **Feature:** T01\n- **Type:** Success\n"
                          "- **Dado** un responsable\n- **Cuando** pulsa Exportar\n"
                          "- **Entonces** descarga un CSV\n- **Verification:** Backend: Automated\n"})
    close_propose(q, export)
    # every feature implemented in the backend (the removed propose's too); the app still lacks T03 of the first propose
    for fid, name in (("T01", "photo-attach"), ("T02", "attach-after-closing"), ("T03", "mobile-login")):
        implement(backend, PROPOSE, fid, name)
    implement(backend, unlock, "T01", "unlock-by-email")
    implement(backend, export, "T01", "export-csv")
    for fid, name in (("T01", "photo-attach"), ("T02", "attach-after-closing")):
        implement(app, PROPOSE, fid, name)
    shas = {"incidencias-backend": commit_all(backend, "feat: everything"), "incidencias-app": commit_all(app, "feat: photos")}
    (q / "release" / rid).mkdir(parents=True)
    rel = {"schema": 1, "release": rid, "status": "planned", "delivered_on": None, "environment": "staging",
           "proposes": [PROPOSE, unlock],
           "repos": {name: {"version": "2.5.0", "branch": "develop", "commit": sha, "automated_results": "local"}
                     for name, sha in shas.items()},
           "removed": [{"propose": export, "reason": "the client moved it to January", "decided_by": "Owner", "date": "2026-12-08"}]}
    rel_path = q / "release" / rid / "release.yaml"
    rel_path.write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
    # prepare: the feature missing at the recorded commit blocks; the removed propose's code is warned about
    out = run(s("status"), q, "--release", rid, "--no-fetch")
    assert f"Blocks the delivery: {PROPOSE}/T03 not Implemented at the recorded commit in incidencias-app" in out, out
    assert "T02 not Implemented" not in out and f"{unlock}/T01 not" not in out, out
    assert f"Warning: removed propose {export}: {export}/T01 is Implemented at the recorded commit of incidencias-backend" in out, out
    assert "Moment: prepare · then automated" in out, out
    implement(app, PROPOSE, "T03", "mobile-login")
    rel["repos"]["incidencias-app"]["commit"] = commit_all(app, "feat: mobile login")
    rel_path.write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
    out = run(s("status"), q, "--release", rid, "--no-fetch")
    assert "Blocks the delivery" not in out and "removed propose" in out, out
    # conflicts between proposes block the matrix until the owner resolves them
    conflict = q / "propose" / unlock / "spec-deltas" / "delta_INC.md"
    inc = (q / "propose" / PROPOSE / "spec-deltas" / "delta_INC.md").read_text(encoding="utf-8")
    block = inc.split("#### INC-011", 1)[1].split("\n### Removed", 1)[0]
    conflict.write_text(f"# Spec delta · {unlock} · INC\n\n## INC\n\n### Modified cases\n\n"
                        f"#### INC-011{block.replace('**Feature:** T02', '**Feature:** T01')}", encoding="utf-8")
    out = run(s("merge"), q, rid, "--dry-run", "--no-fetch", expect=2)
    assert f"INC-011 is changed by both {PROPOSE} and {unlock}" in out, out
    conflict.unlink()
    out = run(s("merge"), q, rid, "--dry-run", "--no-fetch")
    assert "No conflicts between the 2 propose(s)" in out and f"{unlock}: LOGIN-R02 has no Evidence" in out, out
    assert f"{PROPOSE}: finding incidencias-backend:T01-F1 not reviewed" in out, out
    # the matrix, and the owner leaves LOGIN's manual regression out
    run(s("coverage"), q, rid, "--prepare")
    rel["regression_skip"] = [{"module": "LOGIN", "reason": "tested in 20261215", "decided_by": "Owner"}]
    rel_path.write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
    out = run(s("coverage"), q, rid, "--prepare")
    cov = yaml.safe_load((q / "release" / rid / "coverage.yaml").read_text(encoding="utf-8"))
    skipped = {(c["case"], c["platform"]) for c in cov["checks"] if c["status"] == "Skipped (owner)"}
    # LOGIN-001 is Manual High (always); LOGIN-002, Manual Normal, enters only by diff or by a plan (R85): neither here
    assert skipped == {("LOGIN-001", "Web")}, skipped
    assert any(c["case"] == "LOGIN-006" and c["scope"] == "propose" for c in cov["checks"]), "the second propose is in the matrix"
    assert not any(c["case"] == "INC-030" for c in cov["checks"]), "the removed propose is out of the matrix"
    assert "Moment: automated · manual (any order: the person picks)" in run(s("status"), q, "--release", rid, "--no-fetch")
    # plan should have caught it: LOGIN-006 has no test in the backend's run
    xml = backend / "build/test-results/test/TEST-auth.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    xml.write_text('<testsuite name="auth" tests="1"><testcase classname="demo.AuthTest" name="test_LOGIN_003_locksAfterFive()"/></testsuite>',
                   encoding="utf-8")
    out = run(s("collect_run"), q, "--dry-run", "incidencias-backend", "build/test-results", "--propose", unlock,
              "--feature", "T01", expect=1)
    assert "  - LOGIN-006 (Backend)" in out, out
    # the closing: the finding and the Evidence stop the merge, --force or not
    out = run(s("merge"), q, rid, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "x", expect=2)
    assert "incidencias-backend:T01-F1 not reviewed" in out and "LOGIN-R02 has no Evidence" in out, out
    run(s("findings"), q, PROPOSE, "--no-fetch", "--record", "incidencias-backend:T01-F1", "--deferred",
        "--decision", "Removing attachments: a later propose")
    delta = q / "propose" / unlock / "spec-deltas" / "delta_LOGIN.md"
    delta.write_text(delta.read_text(encoding="utf-8").replace("desde un correo.\n", "desde un correo.\n" + LOGIN_R02_EVIDENCE),
                     encoding="utf-8")
    out = run(s("merge"), q, rid, "--no-fetch", expect=2)
    assert "the delivery rules are not met" in out and "LOGIN-006 on Backend: Not run" in out, out
    out = run(s("merge"), q, rid, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "suites postponed for the demo")
    assert "release 20261220 delivered" in out and "→ forced" in out, out
    login = (q / "specs" / "LOGIN.md").read_text(encoding="utf-8")
    assert "#### LOGIN-006" in login and "#### LOGIN-005" in login and f"| {rid} ({unlock}) | 1 new · 1 modified |" in login, login
    assert "INC-030" not in (q / "specs" / "INC.md").read_text(encoding="utf-8"), "the removed propose was merged"
    # after: the deferred finding is listed, the report shows the owner's decisions, the files are valid
    out = run(s("status"), q, "--no-fetch")
    assert "Deferred findings: 1" in out and f"{PROPOSE} · incidencias-backend:T01-F1" in out, out
    run(s("report"), q, rid)
    html = (q / "release" / rid / "quality-report.html").read_text(encoding="utf-8")
    assert "suites postponed for the demo" in html and "tested in 20261215" in html and "Informe parcial" not in html, "report"
    assert "0 error(s)" in run(s("validate"), q), "the delivered release with the owner's decisions is valid"


DELTA_ALERTS_INC = """### INC-R03 · Aviso de foto nueva
- **Delta:** new
- **Statement:** El responsable de una incidencia recibe un aviso cuando se adjunta una foto.

#### INC-027 · Aviso en el servidor
- **Delta:** new
- **Feature:** T01
- **Type:** Success
- **Dado** una incidencia con responsable
- **Cuando** un técnico adjunta una foto
- **Entonces** el responsable recibe un aviso
- **Verification:** Backend: Automated

#### INC-028 · Aviso en la app
- **Delta:** new
- **Feature:** T02
- **Type:** Success
- **Dado** un responsable con la app abierta
- **Cuando** llega el aviso de una foto nueva
- **Entonces** ve la foto en la incidencia
- **Verification:** Backend: Automated · Web: Manual
"""
DELTA_ALERTS_LOGIN = """### LOGIN-R04 · Aviso de acceso nuevo
- **Delta:** new
- **Statement:** El usuario recibe un aviso cuando se entra en su cuenta desde un dispositivo nuevo.

#### LOGIN-006 · Aviso de dispositivo nuevo
- **Delta:** new
- **Feature:** T03
- **Type:** Success
- **Dado** un usuario
- **Cuando** entra desde un dispositivo nuevo
- **Entonces** recibe un aviso
- **Verification:** Backend: Automated
"""


def plan_md(ref: str, fid: str, repo: Path, implemented: bool, evidence: tuple = ()) -> str:
    """A plan in its fixed parts (data model §4.7): Closed, Implemented on and the ### Evidence block (R81)."""
    text = (f"# Plan · {ref}/{fid} · {repo.name}\n\n**Propose:** {ref} · **Feature:** {fid} · **Language:** en\n\n"
            "## Plan status\n\n" + ("**Plan:** Closed on 2026-12-02 at 1234567\n" if implemented else "**Plan:** Stage A in progress\n")
            + ("**Implemented on** 2026-12-03\n" if implemented else ""))
    return text + ("\n### Evidence\n" + "".join(f"- {e}\n" for e in evidence) if evidence else "")


def t_branches_flow(root: Path):
    """The propose's branch and the plan's Evidence end to end (R80, R81): two sprints in two repos on
    feature/<ref>, the state read from that branch, a blocking finding of the feature in --next, the Evidence of
    two plans of one requirement joined by merge.py, a requirement without Evidence refused, team_language."""
    q = setup(root / "branches")
    assert "team_language" not in run(s("validate"), q), "the fixture's product.yaml has team_language"
    backend, app = q.parent / "incidencias-backend", q.parent / "incidencias-app"
    ref, rid = "20261201-avisos-foto", "20261222"
    both = ["incidencias-backend", "incidencias-app"]
    write_propose(q, ref, [
        {"id": "T01", "name": "photo-alert", "description": "Aviso en el servidor", "sprint": "S1", "repos": both},
        {"id": "T02", "name": "photo-alert-app", "description": "Aviso en la app", "sprint": "S1", "repos": both, "depends_on": ["T01"]},
        {"id": "T03", "name": "new-device-alert", "description": "Aviso de dispositivo", "sprint": "S2", "repos": ["incidencias-backend"]}],
        {"INC": DELTA_ALERTS_INC, "LOGIN": DELTA_ALERTS_LOGIN},
        sprints=[{"id": "S1", "name": "Avisos de fotos"}, {"id": "S2", "name": "Avisos de acceso"}])
    close_propose(q, ref)
    branch = f"feature/{ref}"
    for repo in (backend, app):
        git(repo, "branch", "-q", "develop")
        git(repo, "checkout", "-q", "-b", branch, "develop")
    plans = lambda repo: repo / "docs" / "plans" / ref  # noqa: E731
    ev_backend = "INC-R03: incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:{} · AttachmentController.attach"
    # T01 implemented in the backend on the propose's branch: T02 is unblocked there before any merge into develop
    plans(backend).mkdir(parents=True)
    (plans(backend) / "T01-photo-alert.md").write_text(plan_md(ref, "T01", backend, True, (ev_backend.format(14),)), encoding="utf-8")
    commit_all(backend, "feat: photo alert")
    out = run(s("status"), q, "--next", "incidencias-backend", ref, "--no-fetch")
    assert f"Next in incidencias-backend · {ref}/T02 photo-alert-app: S1, dependencies implemented here" in out, out
    assert f"on {branch}" in out and "Taken on a working branch" not in out, out
    assert "T01 photo-alert: incidencias-backend Implemented (2026-12-03, test) · incidencias-app Pending" in run(s("status"), q, ref, "--no-fetch")
    # a blocking finding of the feature shows in --next, from any repo; one of another feature does not stop it
    plans(app).mkdir(parents=True)
    (plans(app) / "T01-photo-alert.md").write_text(plan_md(ref, "T01", app, False), encoding="utf-8")
    header = f"# Findings · {ref} · {{}}\n\n| # | Type | Blocks | Finding | Where |\n|---|------|--------|---------|-------|\n"
    (plans(app) / "_findings.md").write_text(header.format("incidencias-app") +
                                             "| T01-F1 | spec-change | yes | INC-027 needs the push token | src/app/x.ts:1 |\n", encoding="utf-8")
    commit_all(app, "docs: plan T01 and a blocking finding")
    (plans(backend) / "_findings.md").write_text(header.format("incidencias-backend") +
                                                 "| T03-F1 | defect | yes | Devices are not stored | src/y.kt:1 |\n", encoding="utf-8")
    commit_all(backend, "docs: a finding of T03")
    out = run(s("status"), q, "--next", "incidencias-app", ref, "--no-fetch")
    assert f"{ref}/T01 photo-alert: in progress (Planning)" in out, out
    assert "Blocking finding not reviewed: incidencias-app:T01-F1 · spec-change" in out and "T03-F1" not in out, out
    assert "Blocking finding" not in run(s("status"), q, "--next", "incidencias-backend", ref, "--no-fetch"), "T03's finding stops T02"
    for key in ("incidencias-app:T01-F1", "incidencias-backend:T03-F1"):
        run(s("findings"), q, ref, "--no-fetch", "--record", key, "--decision", "Kept as is", "--date", "2026-12-04")
    # the rest implemented: two plans give INC-R03 in two repos (backend T02 repeats T01's symbol), T03 gives nothing
    ev_app = "INC-R03: incidencias-app src/app/core/incidents.service.ts:13 · IncidentsService.attach"
    (plans(app) / "T01-photo-alert.md").write_text(plan_md(ref, "T01", app, True, (ev_app,)), encoding="utf-8")
    (plans(app) / "T02-photo-alert-app.md").write_text(plan_md(ref, "T02", app, True), encoding="utf-8")
    commit_all(app, "feat: photo alert in the app")
    (plans(backend) / "T02-photo-alert-app.md").write_text(plan_md(ref, "T02", backend, True, (ev_backend.format(20),)), encoding="utf-8")
    (plans(backend) / "T03-new-device-alert.md").write_text(plan_md(ref, "T03", backend, True), encoding="utf-8")
    commit_all(backend, "feat: the rest")
    out = run(s("status"), q, ref, "--no-fetch")
    assert "S1 · Avisos de fotos: incidencias-backend ✓ · incidencias-app ✓" in out, out
    assert f"Next: every feature Implemented on {branch}: merge it into develop (--no-ff) in incidencias-backend, incidencias-app" in out, out
    # each sprint merged into develop by the person; develop is delivered
    shas = {}
    for repo in (backend, app):
        git(repo, "checkout", "-q", "develop")
        git(repo, "-c", "user.name=test", "-c", "user.email=test@example.com", "merge", "-q", "--no-ff", branch, "-m", f"Merge {branch}")
        shas[repo.name] = git(repo, "rev-parse", "HEAD")
    assert "Next: every feature Implemented: plan the release" in run(s("status"), q, ref, "--no-fetch")
    (q / "release" / rid).mkdir(parents=True)
    rel = {"schema": 1, "release": rid, "status": "planned", "delivered_on": None, "environment": "staging", "proposes": [ref],
           "repos": {name: {"version": "2.6.0", "branch": "develop", "commit": sha, "automated_results": "local"}
                     for name, sha in shas.items()}}
    (q / "release" / rid / "release.yaml").write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
    out = run(s("status"), q, "--release", rid, "--no-fetch")
    assert "Blocks the delivery" not in out and "moved since" not in out, out
    # the closing: INC-R03 from the plans (two lines, the repeated symbol once); LOGIN-R04 has none and refuses
    out = run(s("merge"), q, rid, "--dry-run", "--no-fetch")
    assert "Evidence from the plans for 1 requirement(s): INC-R03" in out, out
    assert f"{ref}: LOGIN-R04 has no Evidence in its delta or in any plan" in out, out
    out = run(s("merge"), q, rid, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "x", expect=2)
    assert "LOGIN-R04 has no Evidence" in out, out
    login = q / "propose" / ref / "spec-deltas" / "delta_LOGIN.md"
    login.write_text(login.read_text(encoding="utf-8").replace("dispositivo nuevo.\n", "dispositivo nuevo.\n" + LOGIN_R02_EVIDENCE),
                     encoding="utf-8")
    out = run(s("merge"), q, rid, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "suites in January")
    assert "INC-R03: Evidence from the plans (2 line(s)) written in delta_INC.md" in out and f"release {rid} delivered" in out, out
    inc = (q / "specs" / "INC.md").read_text(encoding="utf-8").split("### INC-R03", 1)[1].split("\n#### ", 1)[0]
    with_sha = lambda line: re.sub(r"^(\S+) ", r"\1@[0-9a-f]{7} ", re.escape(line.split(": ", 1)[1]).replace("\\ ", " "))
    assert re.search("  - " + with_sha(ev_backend.format(14)), inc) and re.search("  - " + with_sha(ev_app), inc), inc
    assert ":20 · " not in inc, "the symbol of T01's plan was repeated by T02's"
    assert "0 error(s)" in run(s("validate"), q), "the delivered release is valid"


DELTA_V2_INC = """### Domain concepts
- **Adjunto** — una foto o un documento que alguien añade a una incidencia

### INC-P01 · Tamaño máximo de un adjunto
- **Delta:** new
- **Where:** backend property `attachments.max-size`
- **Default:** 10 MB
- **Production:** Ask: client
- **Affects:** INC-R01

### INC-031 · Los adjuntos grandes se pierden sin aviso
- **Delta:** new
- **Today:** Un adjunto de más de 10 MB no se guarda y nadie recibe ningún aviso.
- **Expected:** La app avisa de que el adjunto es demasiado grande.
- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.attach
- **Affects:** INC-R01
"""
DELTA_V2_LOGIN = """### LOGIN-P01 · Intentos antes del bloqueo
- **Delta:** modified
- **Change:** diez intentos en lugar de cinco
- **Default:** 10

#### LOGIN-001 · Acceso con credenciales correctas
- **Delta:** modified
- **Requirement:** LOGIN-R01
- **Feature:** T01
- **Change:** deja de ser prioritario y sin puntos de verificación
- **Priority:** Normal
- **Verification points** (internal): (removed)

#### LOGIN-003 · Bloqueo tras cinco intentos fallidos
- **Delta:** modified
- **Requirement:** LOGIN-R02
- **Feature:** T01
- **Change:** también se comprueba en la web
- **Verification:** Backend: Automated · Web: Automated

#### LOGIN-004 · El contador de intentos se reinicia al entrar bien
- **Delta:** modified
- **Requirement:** LOGIN-R02
- **Feature:** T01
- **Change:** se arregla el defecto conocido
- **Type:** Success
- **Dado** un usuario con 4 intentos fallidos seguidos
- **Cuando** entra con la contraseña correcta y después falla una vez
- **Entonces** la cuenta no se bloquea
- **Verification:** Backend: Automated
"""


@check("format 2 end to end: a defect fixed and one added, a patch, (removed), parameters, a concept, the map after the merge, regression by impact, smoke budget, a third party in :7")
def t_v2_flow(root: Path):
    """The delta as a patch, the merge field by field and the map after it, end to end (R82–R85)."""
    q = setup(root / "v2")
    backend, app = q.parent / "incidencias-backend", q.parent / "incidencias-app"
    ref, rid = "20261205-ajustes", "20261230"
    # the catalog has a parameter and a third party with no recorded response; the map exists
    login = q / "specs" / "LOGIN.md"
    login.write_text(login.read_text(encoding="utf-8").replace("\n## 4. Functional requirements",
        "\n### Parameters\n\n#### LOGIN-P01 · Intentos antes del bloqueo\n- **Where:** `LoginAttemptService.MAX`\n"
        "- **Default:** 5\n- **Production:** 5 (owner 2026-10-01)\n- **Affects:** LOGIN-R02, LOGIN-003\n\n## 4. Functional requirements"),
        encoding="utf-8")
    mailer = q / "contracts" / "thirdparty" / "mailer"
    mailer.mkdir(parents=True)
    (mailer / "README.md").write_text("# Mailer\n\nCalls: send(to, subject, attachment).\n\nrecording: pending\n", encoding="utf-8")
    inc = q / "specs" / "INC.md"
    inc.write_text(inc.read_text(encoding="utf-8").replace("- **Verification:** Backend: Automated\n\n#### INC-011",
        "- **Verification:** Backend: Automated\n- **Contract** (internal): `thirdparty/mailer/README.md` · produced by: Backend · "
        "consumed by: Backend · fields: to, subject, attachment\n\n#### INC-011"), encoding="utf-8")
    run(s("map"), q)
    path = q / "specs" / "_map.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for e in data["entries"]:   # the specs skill assigned them
        if "incidents" in e["id"].lower() or "attach" in e["id"].lower():
            e["module"] = "INC"
        elif "auth" in e["id"].lower() or "login" in e["id"].lower():
            e["module"] = "LOGIN"
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    commit_all(q, "docs(specs): a parameter, a third party and the map")
    out = run(s("show"), q, "INC:7")
    assert "thirdparty/mailer: recording: pending" in out and "POST /api/v1/incidents/{id}/attachments" in out, out
    write_propose(q, ref, [{"id": "T01", "name": "adjustments", "description": "Ajustes", "sprint": "S1",
                            "repos": ["incidencias-backend", "incidencias-app"]}],
                  {"INC": DELTA_V2_INC, "LOGIN": DELTA_V2_LOGIN})
    close_propose(q, ref)
    out = run(s("validate"), q)
    assert "0 error(s)" in out, out
    out = run(s("show"), q, "--propose", ref, "LOGIN-003")
    assert "LOGIN-003 as the delta leaves it" in out and "- **Priority:** High" in out and "Web: Automated" in out, out
    # the code: AttachmentController changes (INC-R01's Evidence), LoginAttemptService is renamed, a new controller nobody declares
    ctrl = backend / "src/main/kotlin/demo/incidents/AttachmentController.kt"
    ctrl.write_text(ctrl.read_text(encoding="utf-8").replace('"pong"', '"pong!"'), encoding="utf-8")
    old = backend / "src/main/kotlin/demo/auth/LoginAttemptService.kt"
    new = backend / "src/main/kotlin/demo/auth/LoginAttempts.kt"
    new.write_text(old.read_text(encoding="utf-8"), encoding="utf-8")
    old.unlink()
    extra = backend / "src/main/kotlin/demo/incidents/ExportController.kt"
    extra.write_text('package demo.incidents\n\nimport org.springframework.web.bind.annotation.*\n\n@RestController\n'
                     '@RequestMapping("/api/v1/exports")\nclass ExportController {\n    @GetMapping fun export() = TODO()\n}\n',
                     encoding="utf-8")
    plans = lambda repo: repo / "docs" / "plans" / ref  # noqa: E731
    plans(backend).mkdir(parents=True)
    (plans(backend) / "T01-adjustments.md").write_text(
        plan_md(ref, "T01", backend, True) + "\n## Phase 1\n\n### Cases\n- **Regression:** LOGIN-002 · Credenciales incorrectas\n\n"
        "### Entry points\n- POST /api/v1/incidents/{id}/attachments → INC-R01\n", encoding="utf-8")
    plans(app).mkdir(parents=True)
    (plans(app) / "T01-adjustments.md").write_text(plan_md(ref, "T01", app, True) + "\n### Entry points\n- screen IncidentPhotos → INC-R01\n",
                                                   encoding="utf-8")
    shas = {"incidencias-backend": commit_all(backend, "feat: adjustments"), "incidencias-app": commit_all(app, "feat: adjustments")}
    (q / "release" / rid).mkdir(parents=True)
    rel = {"schema": 1, "release": rid, "status": "planned", "delivered_on": None, "environment": "staging", "proposes": [ref],
           "repos": {name: {"version": "2.7.0", "branch": "develop", "commit": sha, "automated_results": "local"}
                     for name, sha in shas.items()}}
    (q / "release" / rid / "release.yaml").write_text(yaml.safe_dump(rel, sort_keys=False), encoding="utf-8")
    # regression by impact: INC-011 by the diff, LOGIN-002 by the plan; the renamed file is followed, the new one is untraced
    product = q / "product.yaml"
    product.write_text(product.read_text(encoding="utf-8") + "smoke_limit: 1\n", encoding="utf-8")
    login_text = login.read_text(encoding="utf-8")
    login.write_text(login_text.replace("- **Type:** Expected error\n", "- **Type:** Expected error\n- **Priority:** High\n", 1),
                     encoding="utf-8")
    out = run(s("coverage"), q, rid, "--prepare")
    assert "WARNING  smoke budget: Manual High above 1 on Web (2)" in out, out
    login.write_text(login_text, encoding="utf-8")
    product.write_text(product.read_text(encoding="utf-8").replace("smoke_limit: 1\n", ""), encoding="utf-8")
    run(s("coverage"), q, rid)
    cov = yaml.safe_load((q / "release" / rid / "coverage.yaml").read_text(encoding="utf-8"))
    reasons = {(c["case"], c["platform"]): c.get("reason") for c in cov["checks"] if c["scope"] == "regression"}
    assert reasons.get(("INC-011", "Web")) == "diff" and reasons.get(("LOGIN-002", "Web")) == "plan", reasons
    assert cov["untraced"] == {"incidencias-backend": 1}, cov.get("untraced")
    # the merge: field by field, the defect fixed replaced whole, the new one in section 8, the map at the recorded commits
    git(backend, "checkout", "-q", "-b", "elsewhere", "HEAD~1")   # the working copy is on another commit: --at never touches it
    out = run(s("merge"), q, rid, "--no-fetch", "--force", "--decided-by", "Owner", "--reason", "x")
    assert f"release {rid} delivered" in out, out
    assert "ExportController" in out or "GET /api/v1/exports" in out, out
    assert f"arrived in {rid} without a module" in out, out
    assert "no plan gives this Evidence" in out, out
    assert git(backend, "rev-parse", "--abbrev-ref", "HEAD") == "elsewhere" and not git(backend, "status", "--porcelain"), "the merge touched the working copy"
    assert len(git(backend, "worktree", "list").splitlines()) == 1, "a worktree was left behind"
    lo = login.read_text(encoding="utf-8")
    l001 = lo.split("#### LOGIN-001", 1)[1].split("\n#### ", 1)[0]
    assert "Priority" not in l001 and "Verification points" not in l001 and "- **Type:** Success" in l001, l001
    l003 = lo.split("#### LOGIN-003", 1)[1].split("\n#", 1)[0]
    assert "- **Priority:** High" in l003 and "- **Verification:** Backend: Automated · Web: Automated" in l003, l003
    assert not re.search(r"^### LOGIN-004", lo, re.M) and "#### LOGIN-004 · El contador de intentos se reinicia al entrar bien" in lo, lo
    assert "## 8. Known defects" not in lo, "an empty section is left out"
    r02 = lo.split("### LOGIN-R02", 1)[1].split("\n### ", 1)[0]
    assert "#### LOGIN-004" in r02 and "Today" not in r02.split("#### LOGIN-004", 1)[1], r02
    assert "- **Default:** 10" in lo.split("#### LOGIN-P01", 1)[1].split("\n#", 1)[0], lo
    ic = inc.read_text(encoding="utf-8")
    assert "- **Adjunto** — una foto" in ic and "#### INC-P01 · Tamaño máximo de un adjunto" in ic, ic
    d031 = ic.split("### INC-031", 1)[1].split("\n#", 1)[0]
    assert ic.index("## 8. Known defects") < ic.index("### INC-031") and re.search(r"incidencias-backend@[0-9a-f]{7} ", d031), d031
    assert f"| {rid} ({ref}) |" in ic and f"| {rid} ({ref}) |" in lo, "a History row per module"
    data = yaml.safe_load((q / "specs" / "_map.yaml").read_text(encoding="utf-8"))
    entries = {e["id"]: e for e in data["entries"]}
    assert "INC-R01" in entries["incidencias-backend:POST /api/v1/incidents/{id}/attachments"]["requirements"], entries
    screen = entries["incidencias-app:screen IncidentPhotos"]
    assert screen["source"] == "plan" and screen["module"] == "INC" and screen["requirements"] == ["INC-R01"], screen
    export = entries["incidencias-backend:GET /api/v1/exports"]
    assert export.get("arrived") == rid and not export.get("module"), export
    assert data["baseline"]["incidencias-backend"] == shas["incidencias-backend"], "the map's baseline is the recorded commit"
    assert f"arrived in {rid}" in run(s("map"), q, "--check", expect=1)
    out = run(s("validate"), q, expect=None)
    assert "is new but already exists" not in out and "not in format 2" not in out, out



def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="keep the temporary folder")
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="batura-quality-"))
    try:
        q = setup(tmp)
        print(f"Fixture copied to {tmp}")
        for t in (t_validate, t_validate_propose, t_repo_contract, t_agents, t_model, t_skills, t_show, t_qlib, t_status, t_findings, t_coverage, t_prepare, t_record_result, t_report, t_regression_skip, t_validate_release, t_proposal, t_proposal_modified_heading, t_contracts, t_doctor,
                  t_collect, t_test_links, t_map, t_map_check, t_client_questions, t_hooks, t_merge, t_deferred):
            t(q)
        t_doctor_bootstrap(tmp)
        t_new_product(tmp)
        t_migrate(tmp)
        t_v2_flow(tmp)
        check("deliver end to end: two proposes, one removed, the commit check, conflicts, regression_skip, closing")(t_deliver_flow)(tmp)
        check("branches and Evidence end to end: feature/<ref>, --next from it, blocking findings, Evidence joined")(t_branches_flow)(tmp)
    finally:
        if args.keep:
            print(f"Kept {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(FAILED)} check(s) failed." if FAILED else "\nAll checks passed.")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
