"""Runtime-independent entry point for the DSDD bootstrap."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scripts import doctor, status, validate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="directory containing product.yaml")
    parser.add_argument("command", choices=("doctor", "status", "validate"))
    options, forwarded = parser.parse_known_args()
    root = options.root.resolve()
    if not (root / "product.yaml").is_file():
        parser.error(f"missing {root / 'product.yaml'}")
    commands = {"doctor": doctor.main, "status": status.main, "validate": validate.main}
    if options.command == "status":
        forwarded.append("--no-fetch")
    sys.argv = [f"dsdd {options.command}", str(root), *forwarded]
    return commands[options.command]()


if __name__ == "__main__":
    raise SystemExit(main())
