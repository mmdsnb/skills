"""Tests for profile.py using a temporary project tree."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "profile.py"


class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.project = self.root / "proj"
        self.project.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--project", str(self.project), *args],
            capture_output=True, text=True, timeout=30,
        )

    def test_structure_artifacts_and_noise(self):
        (self.project / "AGENTS.md").write_text("# a\n# b\n# c\n", encoding="utf-8")
        (self.project / "package.json").write_text("{}", encoding="utf-8")
        (self.project / "notes.txt").write_text("x", encoding="utf-8")
        sub = self.project / "sub" / "deep"
        sub.mkdir(parents=True)
        (self.project / "sub" / "a.html").write_text("<html></html>", encoding="utf-8")
        (sub / "b.md").write_text("# note", encoding="utf-8")
        noise = self.project / "node_modules" / "pkg"
        noise.mkdir(parents=True)
        (noise / "x.js").write_text("1", encoding="utf-8")

        proc = self.run_script()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual([item["name"] for item in data["top_dirs"]], ["sub"])
        self.assertEqual(data["artifacts"]["by_ext"], {"html": 1, "md": 1})
        self.assertIn("AGENTS.md", data["root_files"])
        self.assertEqual(data["markers"], ["package.json"])
        self.assertEqual(data["agents_md"], {"exists": True, "lines": 3})
        newest_paths = [item["path"] for item in data["artifacts"]["newest"]]
        self.assertIn("sub/a.html", newest_paths)
        self.assertNotIn("node_modules/pkg/x.js", newest_paths)

    def test_missing_project_fails_clearly(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--project", str(self.root / "nope")],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 2)
        data = json.loads(proc.stdout)
        self.assertFalse(data["ok"])
        self.assertIn("项目目录不存在", data["error"])


if __name__ == "__main__":
    unittest.main()
