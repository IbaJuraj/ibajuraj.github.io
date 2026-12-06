"""Offline disposable Git fixtures; no ASC access."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asc_candidate_boundary import check, violations


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.write("tools/probe.py", "VALUE = 1\n")
        self.write("tools/runner.py", "import probe\n")
        self.write("assets/appstore/catalog.json", "{}\n")
        self.write("ledger.json", "{}\n")
        self.write(".gitignore", "*.ignored\n")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def write(self, name, value):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)

    def run_check(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            status = check(self.root)
        return status, buf.getvalue()

    def test_clean_and_allowed_candidate(self):
        self.assertEqual(self.run_check()[0], 0)
        self.write("assets/appstore/catalog.json", '{"changed":true}\n')
        self.write("assets/appstore/media/new.webp", "fixture")
        self.git("add", "assets/appstore/media/new.webp")
        self.assertEqual(self.run_check()[0], 0)

    def test_bytecode_reproduction_and_prevention(self):
        env = dict(os.environ)
        for key in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX"):
            env.pop(key, None)
        subprocess.check_call([sys.executable, "-E", "tools/runner.py"],
                              cwd=self.root, env=env)
        status, output = self.run_check()
        self.assertEqual(status, 1)
        report = json.loads(output)
        self.assertEqual(report["count"], 1)
        self.assertRegex(report["details"][0]["path"], r"^tools/__pycache__/probe\.cpython-\d+\.pyc$")
        # Use a second, freshly committed fixture state, never clean real data.
        for path in (self.root / "tools/__pycache__").iterdir():
            path.unlink()
        (self.root / "tools/__pycache__").rmdir()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        subprocess.check_call([sys.executable, "tools/runner.py"],
                              cwd=self.root, env=env)
        self.assertEqual(self.run_check()[0], 0)

    def test_tracked_and_deleted_outside(self):
        self.write("ledger.json", "changed")
        (self.root / "tools/probe.py").unlink()
        self.assertEqual(set(violations(self.root)), {b"ledger.json", b"tools/probe.py"})
        self.assertEqual(self.run_check()[0], 1)

    def test_staged_change_hidden_by_worktree(self):
        self.write("ledger.json", "changed")
        self.git("add", "ledger.json")
        self.write("ledger.json", "{}\n")
        self.assertIn("staged", violations(self.root)[b"ledger.json"])
        self.assertEqual(self.run_check()[0], 1)

    def test_cross_boundary_rename(self):
        self.git("mv", "ledger.json", "assets/appstore/ledger.json")
        self.assertIn(b"ledger.json", violations(self.root))
        self.assertEqual(self.run_check()[0], 1)

    def test_ignored_prefix_lookalike_and_redaction(self):
        for name in ("secret-fixture.ignored", "assets/appstore-other/x", "tools/::warning::\nprivate"):
            self.write(name, "secret fixture contents")
        status, output = self.run_check()
        self.assertEqual(status, 1)
        report = json.loads(output)
        self.assertEqual(report["count"], 3)
        self.assertTrue(all("pathSha256" in detail for detail in report["details"]))
        for text in ("secret-fixture", "::warning::", "private", "secret fixture contents"):
            self.assertNotIn(text, output)

    def test_git_failure_closed(self):
        with tempfile.TemporaryDirectory() as empty:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                status = check(Path(empty))
            self.assertEqual(status, 1)
            self.assertIn("GIT_INSPECTION_FAILED", buf.getvalue())

    def test_workflow_prevents_cache_and_retains_guards(self):
        source = (Path(__file__).resolve().parents[1] / ".github/workflows/asc-readonly-acceptance.yml").read_text()
        self.assertIn("PYTHONDONTWRITEBYTECODE: '1'", source)
        self.assertIn("run: python3 tools/asc_candidate_boundary.py", source)
        self.assertIn('test "$PRIVATE_TEST_ENABLED" = false', source)
        self.assertIn('test "$GITHUB_SHA" = "$EXPECTED_SHA"', source)
        self.assertIn("Recheck reviewed main tip (no remote write)", source)
        self.assertIn("contents: read", source)
        self.assertNotIn("git clean", source)


if __name__ == "__main__":
    unittest.main()
