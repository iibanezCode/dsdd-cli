#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["PyYAML==6.0.3"]
# ///
"""Portable entry point that delegates to a DSDD checkout."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def checkout() -> Path:
    """Return the DSDD checkout: $DSDD_HOME or the sibling ../DSDD."""
    home = Path(os.environ.get("DSDD_HOME") or Path(__file__).resolve().parents[1] / "DSDD")
    if not (home / "src" / "dsdd" / "cli.py").is_file():
        raise SystemExit(f"dsdd: no DSDD checkout at {home} (set DSDD_HOME)")
    return home.resolve()


def _load_dsdd(module: str):
    sys.path.insert(0, str(checkout() / "src"))
    try:
        return __import__(module, fromlist=["_"])
    except ModuleNotFoundError as error:
        if error.name == "yaml":
            raise SystemExit("dsdd: PyYAML is missing; run through uv or install PyYAML==6.0.3")
        raise


def _git(path: Path, *args: str) -> str | None:
    result = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def doctor(argv: list[str]) -> int:
    """Diagnose the environment, the DSDD checkout and the selected product."""
    parser = argparse.ArgumentParser(prog="dsdd doctor", description=doctor.__doc__)
    parser.add_argument("--root", type=Path, help="directory containing product.yaml")
    parser.add_argument("--state-dir", type=Path, help="local operation state directory")
    parser.add_argument("--json", action="store_true", help="structured output")
    options = parser.parse_args(argv)
    checks: list[dict] = []

    def record(name: str, status: str, detail: str) -> None:
        checks.append({"check": name, "status": status, "detail": detail})

    version = ".".join(map(str, sys.version_info[:3]))
    record("python", "ok" if sys.version_info >= (3, 11) else "fail", f"{version} (3.11+ required)")
    uv = shutil.which("uv")
    record("uv", "ok" if uv else "warn", uv or "not on PATH; the DSDD skills run helpers with uv")
    git_binary = shutil.which("git")
    record("git", "ok" if git_binary else "fail", git_binary or "not on PATH")
    try:
        import yaml
        record("pyyaml", "ok", yaml.__version__)
    except ModuleNotFoundError:
        record("pyyaml", "fail", "missing; run through uv or install PyYAML==6.0.3")
    try:
        home = checkout()
        head = _git(home, "rev-parse", "--short", "HEAD") or "no git history"
        dirty = " with uncommitted changes" if _git(home, "status", "--porcelain") else ""
        record("dsdd checkout", "ok", f"{home} @ {head}{dirty}")
    except SystemExit as error:
        record("dsdd checkout", "fail", str(error).removeprefix("dsdd: "))

    if all(check["status"] != "fail" for check in checks):
        errors = _load_dsdd("dsdd.errors")
        workspace = _load_dsdd("dsdd.workspace")
        storage = _load_dsdd("dsdd.storage")
        store = storage.Store(options.state_dir)
        record("state dir", "ok", f"{store.path}{'' if store.path.exists() else ' (created on first use)'}")
        try:
            product = workspace.discover(Path.cwd(), store, explicit=options.root)
        except (errors.DSDDError, OSError) as error:
            record("product", "fail", str(error))
        else:
            record("product", "ok", f"{product.name} at {product.root}")
            for repo in {product.docs.name: product.docs, **product.repos}.values():
                try:
                    record(f"repo {repo.name}", "ok", f"{repo.branch} @ {repo.head()[:7]}")
                except (errors.DSDDError, OSError) as error:
                    record(f"repo {repo.name}", "fail", str(error))

    failed = any(check["status"] == "fail" for check in checks)
    if options.json:
        print(json.dumps({"valid": not failed, "checks": checks}, indent=2, ensure_ascii=False))
    else:
        for check in checks:
            print(f"[{check['status']:<4}] {check['check']}: {check['detail']}")
    return 2 if failed else 0


def _command_index(argv: list[str]) -> int | None:
    """Index of the first positional argument, skipping the global options."""
    index = 0
    while index < len(argv):
        if argv[index] in {"--root", "--state-dir"}:
            index += 1
        elif not argv[index].startswith("-"):
            return index
        index += 1
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    index = _command_index(argv)
    if index is not None and argv[index] == "doctor":
        return doctor(argv[:index] + argv[index + 1:])
    sys.argv[0] = "dsdd"
    return _load_dsdd("dsdd.cli").main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
