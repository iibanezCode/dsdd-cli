# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Read-only audit of a product's setup for the quality process.

    uv run doctor.py <quality repo>

For the quality repo and every repo of product.yaml it lists what is in place (OK), what is missing
(MISSING) and what does not apply (-), following the setup checklist of each stack annex. It changes
nothing. Tests are counted by reading the source, so the numbers are an estimate.

Before product.yaml exists (a new quality repo, or just the folder that will hold it), it audits every
git repo next to it, guesses each one's stack and platforms, and prints a `repos:` block to start
product.yaml from.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from qlib import Quality, git, load_yaml, locate_quality, ref_exists, test_id_regex, test_links  # noqa: E402

TEST_GLOBS = {
    "fastapi": ["tests/**/test_*.py"],
    "springboot": ["src/test/**/*.kt", "src/test/**/*.java", "src/test-infrastructure/**/*.kt", "src/test-infrastructure/**/*.java"],
    "android": ["**/src/test/**/*.kt", "**/src/androidTest/**/*.kt"],
    "ios": ["**/*Tests/**/*.swift", "**/*Tests.swift"],
    "angular": ["src/**/*.spec.ts"],
    "react-native": ["__tests__/**/*.ts", "__tests__/**/*.tsx", "src/**/*.test.ts", "src/**/*.test.tsx"],
}
TEST_RX = {
    "fastapi": re.compile(r"^def (test_\w+)\(", re.M),
    "springboot": re.compile(r"(?:@Test|@ParameterizedTest)\s+(?:fun|void|public void)\s+`?([^\s(`]+)"),
    "android": re.compile(r"@Test\s+fun\s+`?([^\s(`]+)"),
    "ios": re.compile(r"(?:@Test\(\"([^\"]+)\"\)|func\s+(test\w+)\s*\()"),
    "angular": re.compile(r"\bit\(\s*['\"`]([^'\"`]+)"),
    "react-native": re.compile(r"\b(?:it|test)\(\s*['\"`]([^'\"`]+)"),
}
SKIP_DIRS = ("node_modules", "build", ".gradle", "Pods", "DerivedData", ".git")
QUALITY_BLOCK_RX = re.compile(r"^## Quality process \(batura-quality\)\s*$", re.M)  # reference/claude-md-template.md


MISSING_COUNT = [0]


def line(state: str, text: str) -> str:
    if state == "MISSING":
        MISSING_COUNT[0] += 1
    return f"  [{state:^7}] {text}"


def count_tests(repo: Path, stack: str, id_rx) -> tuple[int, int]:
    total = with_id = 0
    rx = TEST_RX.get(stack)
    if not rx:
        return 0, 0
    seen = set()
    for pattern in TEST_GLOBS.get(stack, []):
        for f in repo.glob(pattern):
            if f in seen or any(part in SKIP_DIRS for part in f.parts):
                continue
            seen.add(f)
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in rx.finditer(text):
                name = next(g for g in m.groups() if g)
                total += 1
                if id_rx.search(name):
                    with_id += 1
    return total, with_id


def testing_section(text: str) -> bool:
    """A `## Testing` section that says where the JUnit XML lands (claude-md-template.md)."""
    m = re.search(r"^## Testing\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return bool(m and re.search(r"\.xml|JUnit", m.group(1)))


def stack_checks(repo: Path, stack: str) -> list[str]:
    out = []
    if stack in ("springboot", "android"):
        gradle = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in repo.glob("**/build.gradle*")
                           if not any(s in p.parts for s in SKIP_DIRS))
        if stack == "springboot":
            out.append(line("OK" if "useJUnitPlatform" in gradle else "MISSING", "JUnit 5 on the test tasks (useJUnitPlatform)"))
        out.append(line("OK" if "contracts" in gradle else "MISSING", "contracts/ added to the test sources (stack annex §9)"))
    elif stack in ("angular", "react-native"):
        pkg = repo / "package.json"
        data = json.loads(pkg.read_text(encoding="utf-8")) if pkg.exists() else {}
        deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
        if stack == "angular" and "karma" in deps:
            out.append(line("OK" if "karma-junit-reporter" in deps else "MISSING", "karma-junit-reporter"))
        elif stack == "angular" and not any(k in deps for k in ("karma", "jest", "vitest")):
            out.append(line("MISSING", "a test runner (the repo has no tests set up)"))
        if "jest" in deps:
            out.append(line("OK" if "jest-junit" in deps else "MISSING", "jest-junit"))
        tsconfig = repo / "tsconfig.spec.json"
        if stack == "angular" and tsconfig.exists():
            out.append(line("OK" if "resolveJsonModule" in tsconfig.read_text(encoding="utf-8") else "MISSING",
                            "resolveJsonModule in tsconfig.spec.json (to import contracts)"))
    elif stack == "ios":
        out.append(line("?", "JUnit converter for .xcresult: check the repo's CLAUDE.md quality block"))
    return out


def guess_stack(repo: Path) -> tuple[str, list]:
    """Stack and platforms of a repo from its build files (to be confirmed by the person)."""
    def has(*globs):
        return any(any(f for f in repo.glob(g) if not set(f.relative_to(repo).parts) & set(SKIP_DIRS)) for g in globs)
    pkg = repo / "package.json"
    deps = {}
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
        except ValueError:
            pass
    gradle = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in repo.glob("*.gradle*") if f.is_file()) + \
        ((repo / "pom.xml").read_text(encoding="utf-8", errors="ignore") if (repo / "pom.xml").exists() else "")
    if "next" in deps:
        return "nextjs", ["Web"]
    requirements = repo / "requirements.txt"
    if requirements.is_file() and re.search(r"^fastapi\b", requirements.read_text(), re.M | re.I):
        return "fastapi", ["Backend"]
    if "react-native" in deps or "expo" in deps:
        return "react-native", ["iOS", "Android"]
    if (repo / "angular.json").exists() or "@angular/core" in deps:
        hybrid = "@capacitor/core" in deps or "@ionic/angular" in deps
        return "angular", ["Web", "iOS", "Android"] if hybrid else ["Web"]
    if has("*.xcodeproj", "*/*.xcodeproj"):
        return "ios", ["iOS"]
    if has("**/AndroidManifest.xml") or "com.android" in gradle:
        return "android", ["Android"]
    sources = (f for f in repo.glob("src/main/**/*.*") if f.suffix in (".kt", ".java"))
    if "spring" in gradle.lower() or any("org.springframework" in f.read_text(encoding="utf-8", errors="ignore")
                                         for f in sources):
        return "springboot", ["Backend"]
    return "none", ["Infra"]


def audit_repo(repo: Path, stack: str, id_rx, linked: int = 0, contracts_needed: bool = False) -> None:
    """The checks of one code repo, before and after product.yaml exists: its CLAUDE.md with the quality block and the
    Testing section, docs/plans/, the contracts copy, the stack's test setup and the tests with a case ID."""
    claude = repo / "CLAUDE.md"
    text = claude.read_text(encoding="utf-8", errors="ignore") if claude.exists() else ""
    print(line("OK" if claude.exists() else "MISSING", "CLAUDE.md"))
    print(line("OK" if QUALITY_BLOCK_RX.search(text) else "MISSING",
               "quality block in CLAUDE.md (## Quality process (batura-quality): quality repo and plan gate)"))
    if stack != "none":
        print(line("OK" if testing_section(text) else "MISSING",
                   "CLAUDE.md → Testing: full-suite command and where the JUnit XML lands (R36)"))
    print(line("OK" if (repo / "docs" / "plans").is_dir() else "MISSING", "docs/plans/"))
    if contracts_needed:
        lock = load_yaml(repo / "contracts.lock")
        print(line("OK" if lock and (repo / "contracts").is_dir() else "MISSING", "contracts/ copy and contracts.lock"))
    for l in stack_checks(repo, stack):
        print(l)
    total, with_id = count_tests(repo, stack, id_rx)
    if linked:
        print(line("OK", f"tests linked to cases without renaming them: {linked} (specs/_tests.yaml)"))
    if total:
        print(line("OK" if with_id or linked else "MISSING", f"tests with a case ID: {with_id} of {total} found in the source"))
    elif stack != "none":
        print(line("MISSING", "no tests found"))


def bootstrap(folder: Path) -> int:
    # the quality repo (or the folder that will hold it) sits next to the code repos
    parent = folder.parent if folder.name.endswith("-quality") or (folder / ".git").exists() else folder
    repos = sorted(p for p in parent.iterdir() if (p / ".git").exists() and p.resolve() != folder.resolve()
                   and not p.name.endswith("-quality"))
    print(f"No product.yaml yet: auditing the git repos in {parent}")
    id_rx = test_id_regex([])
    entries = []
    for repo in repos:
        stack, platforms = guess_stack(repo)
        entries.append({"name": repo.name, "url": "", "stack": stack, "platforms": platforms})
        print(f"\n{repo.name} (guessed: {stack} · {', '.join(platforms)})")
        audit_repo(repo, stack, id_rx)
    print("\nStart product.yaml from this block (confirm every stack and platform, fill the urls):\n")
    print(yaml.safe_dump({"repos": entries}, sort_keys=False, allow_unicode=True, default_flow_style=None))
    print(f"{MISSING_COUNT[0]} item(s) missing.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality", nargs="?")
    args = ap.parse_args()
    root = locate_quality(args.quality)
    if root is None:
        return bootstrap(Path(args.quality or ".").resolve())
    q = Quality(root)
    product = q.product
    id_rx = test_id_regex(q.prefixes)
    print(f"Quality repo {q.root.name}")
    for name in ("product.yaml", "specs", "propose", "release"):
        ok = (q.root / name).exists()
        print(line("OK" if ok else "MISSING", name))
    print(line("OK" if (q.root / "contracts").is_dir() else "-", "contracts/ (only if the product has shared contracts)"))
    has_e2e = bool(product.get("e2e"))
    e2e_repo = product.get("e2e_repo")
    if e2e_repo:
        print(line("OK" if q.sibling(e2e_repo).is_dir() else "MISSING", f"e2e in its own repo {e2e_repo}, cloned next to the quality repo"))
    else:
        print(line("OK" if (q.root / "e2e").is_dir() else ("MISSING" if has_e2e else "-"), "e2e/ (product.yaml → e2e)"))
    modules_without_spec = [p for p in q.prefixes if not q.spec_path(p).exists()]
    print(line("OK" if not modules_without_spec else "MISSING",
               "a spec per module" + (f" (missing: {', '.join(modules_without_spec)})" if modules_without_spec else "")))
    contracts_needed = (q.root / "contracts").is_dir() and any((q.root / "contracts").rglob("*.*"))
    links = test_links(q)

    for repo_def in product.get("repos", []):
        name, stack = repo_def.get("name"), repo_def.get("stack", "none")
        repo = q.sibling(name)
        print(f"\n{name} ({stack})")
        if not repo.is_dir():
            print(line("MISSING", f"cloned next to the quality repo ({repo})"))
            continue
        if product.get("profile") == "internal":
            configured_ref = repo_def.get("integration_ref")
            print(line("OK" if (repo / "AGENTS.md").is_file() else "MISSING", "AGENTS.md"))
            if "runner" in repo_def:
                runner = repo_def.get("runner") or {}
                print(line("OK" if runner.get("command") else "MISSING", "runner.command"))
            git_root = git(repo, "rev-parse", "--show-toplevel", check=False)
            print(line("OK" if git_root == str(repo) else "MISSING", f"Git root {repo}"))
            if not configured_ref or not ref_exists(repo, configured_ref):
                print(line("MISSING", f"integration ref {configured_ref or 'unset'}"))
            else:
                print(line("OK", f"integration ref {configured_ref} at {git(repo, 'rev-parse', configured_ref)}"))
            continue
        audit_repo(repo, stack, id_rx, linked=sum(1 for (r, _, _) in links if r == name),
                   contracts_needed=contracts_needed)
    if product.get("profile") == "internal":
        print(f"\n{MISSING_COUNT[0]} item(s) missing.")
        return int(bool(MISSING_COUNT[0]))
    print(f"\n{MISSING_COUNT[0]} item(s) missing. /batura-quality:setup fixes them repo by repo, on a feature/quality-setup branch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
