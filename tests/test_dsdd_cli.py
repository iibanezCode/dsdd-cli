"""Wrapper tests; they run the entry point in subprocesses and a stub DSDD checkout."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIBLING = ROOT.parent / "DSDD"


def run(*args, home, cwd=None):
    env = {**os.environ, "DSDD_HOME": str(home), "DSDD_STATE_DIR": str(Path(tempfile.gettempdir()) / "dsdd-cli-tests")}
    return subprocess.run([sys.executable, str(ROOT / "dsdd_cli.py"), *args], capture_output=True, text=True, env=env, cwd=cwd)


def stub(directory):
    package = Path(directory) / "src" / "dsdd"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "cli.py").write_text(
        "import json, sys\n"
        "def main(argv):\n"
        "    print(json.dumps({'prog': sys.argv[0], 'argv': argv}))\n"
        "    return 7\n")
    return Path(directory)


class EntryPoint(unittest.TestCase):
    def test_missing_checkout_fails_with_a_clear_message(self):
        result = run("status", home="/nonexistent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no DSDD checkout at /nonexistent", result.stderr)

    def test_arguments_and_exit_code_reach_dsdd(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run("--root", "/p", "status", "--next", home=stub(directory))
        self.assertEqual(result.returncode, 7)
        self.assertEqual(json.loads(result.stdout), {"prog": "dsdd", "argv": ["--root", "/p", "status", "--next"]})


@unittest.skipUnless((SIBLING / "src" / "dsdd" / "cli.py").is_file(), "needs the sibling DSDD checkout")
class Doctor(unittest.TestCase):
    def test_reports_environment_and_missing_product(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run("doctor", "--json", home=SIBLING, cwd=directory)
        self.assertEqual(result.returncode, 2, result.stderr)
        checks = {item["check"]: item["status"] for item in json.loads(result.stdout)["checks"]}
        self.assertEqual(checks["dsdd checkout"], "ok")
        self.assertEqual(checks["product"], "fail")

    def test_global_options_may_precede_the_command(self):
        result = run("--json", "--root", "/nonexistent", "doctor", home=SIBLING)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('"product"', result.stdout)

    def test_missing_checkout_is_a_failed_check(self):
        result = run("doctor", home="/nonexistent")
        self.assertEqual(result.returncode, 2)
        self.assertIn("[fail] dsdd checkout", result.stdout)


if __name__ == "__main__":
    unittest.main()
