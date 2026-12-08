"""Unit & integration tests for hooks/context_hook.py."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_SCRIPT = REPO_ROOT / "hooks" / "context_hook.py"


def run_hook(args: list[str], stdin_obj: dict | None = None, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    stdin_text = json.dumps(stdin_obj, ensure_ascii=False) if stdin_obj is not None else ""
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(HOOK_SCRIPT), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )


class TestContextHook(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="agent_ops_hook_")
        self.ws = Path(self._tmp.name) / "workspace"
        self.ws.mkdir()

        # Project 1 with YAML frontmatter and README + STATUS
        p1 = self.ws / "payment-gateway"
        p1.mkdir()
        (p1 / "README.md").write_text(
            "---\ntags: [billing]\n---\n\n# Payment Gateway\n\n```bash\necho ignore\n```\n\nHandles webhook retries and idempotent billing.\n",
            encoding="utf-8",
        )
        (p1 / "STATUS.md").write_text("# Status\n\nActive production service v2.1.\n", encoding="utf-8")

        # Project 2 inside experiments/
        p2 = self.ws / "experiments" / "rag-bench"
        p2.mkdir(parents=True)
        (p2 / "README.md").write_text("# RAG Benchmark\n\nCompares chunking strategies offline.\n", encoding="utf-8")

        # Excluded directory
        exc = self.ws / "node_modules" / "pkg"
        exc.mkdir(parents=True)
        (exc / "README.md").write_text("# Should Be Ignored\n\nNever index this.\n", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_catalog_and_search(self) -> None:
        cat = run_hook(["--root", str(self.ws), "--catalog"])
        self.assertEqual(cat.returncode, 0, cat.stderr)
        data = json.loads(cat.stdout)
        dirs = [p["directory"] for p in data["projects"]]
        self.assertEqual(dirs, ["payment-gateway", "experiments/rag-bench"])
        # STATUS.md summary takes precedence for primary summary
        self.assertIn("Active production service v2.1", data["projects"][0]["summary"])

        srch = run_hook(["--root", str(self.ws), "--search", "webhook", "billing"])
        self.assertEqual(srch.returncode, 0, srch.stderr)
        sdata = json.loads(srch.stdout)
        self.assertEqual(sdata["total"], 1)
        self.assertEqual(sdata["projects"][0]["directory"], "payment-gateway")

    def test_codex_session_start_protocol(self) -> None:
        event = {"hook_event_name": "SessionStart", "cwd": str(self.ws / "payment-gateway")}
        res = run_hook(["--root", str(self.ws)], stdin_obj=event)
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("--search", payload["hookSpecificOutput"]["additionalContext"])

    def test_antigravity_session_start_protocol(self) -> None:
        event = {"hookEventName": "SessionStart", "workspacePaths": [str(self.ws)]}
        res = run_hook(["--root", str(self.ws)], stdin_obj=event)
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        msg = payload["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("--catalog", msg)

    def test_outside_workspace_returns_empty(self) -> None:
        other = Path(self._tmp.name) / "outside"
        other.mkdir()
        event = {"hookEventName": "SessionStart", "workspacePaths": [str(other)]}
        res = run_hook(["--root", str(self.ws)], stdin_obj=event)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(res.stdout), {})

    def test_disable_marker_kill_switch(self) -> None:
        marker = Path(self._tmp.name) / "hook.DISABLED"
        marker.write_text("disabled", encoding="utf-8")
        event = {"hook_event_name": "SessionStart", "cwd": str(self.ws)}
        res = run_hook(
            ["--root", str(self.ws)],
            stdin_obj=event,
            env_extra={"AGENT_OPS_HOOK_DISABLE_FILE": str(marker)},
        )
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(res.stdout), {})

    @unittest.skipUnless(sys.platform == "win32", "Windows NTFS junction escape test")
    def test_junction_escape_rejected(self) -> None:
        outside = Path(self._tmp.name) / "secret-outside"
        outside.mkdir()
        (outside / "README.md").write_text("# Secret Outside\n\nMust never be indexed.\n", encoding="utf-8")
        junc = self.ws / "linked-escape"
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                f"New-Item -ItemType Junction -Path '{junc}' -Target '{outside}' | Out-Null",
            ],
            check=True,
            capture_output=True,
        )
        cat = run_hook(["--root", str(self.ws), "--catalog"])
        data = json.loads(cat.stdout)
        dirs = [p["directory"] for p in data["projects"]]
        self.assertNotIn("linked-escape", dirs)


if __name__ == "__main__":
    unittest.main()
