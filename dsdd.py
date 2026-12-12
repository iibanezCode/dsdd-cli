#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["PyYAML==6.0.3"]
# ///
"""Portable entry point that delegates to a DSDD checkout."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def checkout() -> Path:
    """Return the DSDD checkout: $DSDD_HOME or the sibling ../DSDD."""
    home = Path(os.environ.get("DSDD_HOME") or Path(__file__).resolve().parents[1] / "DSDD")
    if not (home / "src" / "dsdd" / "cli.py").is_file():
        raise SystemExit(f"dsdd: no DSDD checkout at {home} (set DSDD_HOME)")
    return home.resolve()


def main() -> int:
    sys.path.insert(0, str(checkout() / "src"))
    from dsdd.cli import main as dsdd_main

    return dsdd_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
