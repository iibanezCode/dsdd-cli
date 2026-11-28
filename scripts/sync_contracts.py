# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Copy the quality repo's contracts/ into a code repo and update contracts.lock (data model §4.12).

    uv run sync_contracts.py <quality repo> <code repo> [--commit <sha>] [--force]

The copy is taken from the quality repo's git history at --commit (default: its HEAD), never from
uncommitted files. If the code repo's copy was edited by hand (it no longer matches its lock), it
stops unless --force. It never commits: the person commits the copy in the code repo.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qlib import dump_yaml, extract_tree, find_quality, git, load_yaml, today, tree_diff  # noqa: E402


def extract(quality: Path, commit: str, dest: Path) -> Path:
    try:
        return extract_tree(quality, commit, "contracts", dest)
    except ValueError as e:
        sys.exit(f"ERROR    cannot read contracts/ at {commit}: {e}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quality")
    ap.add_argument("code_repo")
    ap.add_argument("--commit", help="quality repo commit to copy from (default: HEAD)")
    ap.add_argument("--force", action="store_true", help="overwrite a copy that was edited by hand")
    args = ap.parse_args()
    q = find_quality(args.quality)
    code = Path(args.code_repo).resolve()
    if not (q.root / "contracts").is_dir():
        print("The quality repo has no contracts/: nothing to sync.")
        return 0
    commit = args.commit or git(q.root, "rev-parse", "HEAD")
    commit = git(q.root, "rev-parse", commit)
    target = code / "contracts"
    lock_path = code / "contracts.lock"
    lock = load_yaml(lock_path)
    with tempfile.TemporaryDirectory() as tmp:
        if lock and target.is_dir() and not args.force:
            old = extract(q.root, str(lock["commit"]), Path(tmp) / "old")
            if tree_diff(old, target):
                print(f"ERROR    {target} no longer matches contracts.lock ({lock['commit'][:8]}): it was edited by hand.")
                print("         Contracts change in the quality repo; re-run with --force to overwrite the copy.")
                return 2
        new = extract(q.root, commit, Path(tmp) / "new")
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(new, target)
    dump_yaml(lock_path, {"schema": 1, "source": q.root.name, "commit": commit, "synced_on": today()})
    files = sum(1 for p in target.rglob("*") if p.is_file())
    print(f"Copied {files} contract file(s) from {q.root.name}@{commit[:8]} into {code.name}/contracts; "
          f"contracts.lock updated. Commit both in {code.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
