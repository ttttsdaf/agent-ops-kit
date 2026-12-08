"""Unit tests for scripts/check_baseline.py and scripts/maintain.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECK_BASELINE = REPO_ROOT / "scripts" / "check_baseline.py"
MAINTAIN = REPO_ROOT / "scripts" / "maintain.py"


class TestBaselineAndMaintain(unittest.TestCase):
    def test_repo_baseline_passes_zero_errors(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(CHECK_BASELINE), "--repo", str(REPO_ROOT), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["errors"], 0, data)
        self.assertGreaterEqual(data["skills_checked"], 5)

    def test_broken_link_detected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="agent_ops_base_") as td:
            root = Path(td)
            s = root / "skills" / "demo-skill"
            s.mkdir(parents=True)
            (s / "SKILL.md").write_text(
                "---\nname: demo-skill\ndescription: Demo\n---\n\nSee [missing](missing.md).\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-X", "utf8", "-B", str(CHECK_BASELINE), "--repo", str(root), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
            self.assertEqual(proc.returncode, 1)
            data = json.loads(proc.stdout)
            self.assertEqual(data["errors"], 1)
            self.assertEqual(data["findings"][0]["check"], "md-link")

    def test_maintain_isolated_fresh_home_json(self) -> None:
        with tempfile.TemporaryDirectory(prefix="agent_ops_maint_") as td:
            fake_home = Path(td) / "home"
            fake_home.mkdir()
            proc = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-B",
                    str(MAINTAIN),
                    "--home",
                    str(fake_home),
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertIn(payload["overall_status"], ("PASS", "WARN"))
            names = {step["name"] for step in payload["steps"]}
            self.assertIn("sync-plan", names)
            self.assertIn("check-baseline", names)


if __name__ == "__main__":
    unittest.main()
