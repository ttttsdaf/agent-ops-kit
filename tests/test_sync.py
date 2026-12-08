"""Unit & integration tests for scripts/sync.py (Windows NTFS Junction + MCP transactional sync)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SYNC_SCRIPT = REPO_ROOT / "scripts" / "sync.py"


def run_sync(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(SYNC_SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def extract_backup_id(stdout: str) -> str:
    for line in stdout.splitlines():
        if line.startswith("Backup-ID: "):
            return line.split("Backup-ID: ", 1)[1].strip()
    raise AssertionError(f"Backup-ID not found in output:\n{stdout}")


@unittest.skipUnless(sys.platform == "win32", "sync.py v0.1 is Windows-only")
class TestSyncEngine(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="agent_ops_sync_")
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.state = self.tmp / "state"
        self.home.mkdir()
        (self.home / ".agents" / "skills").mkdir(parents=True)
        (self.home / ".claude" / "skills").mkdir(parents=True)
        (self.home / ".codex").mkdir(parents=True)
        (self.home / ".codex" / "config.toml").write_text('model = "gpt-5"\n', encoding="utf-8")
        (self.home / ".claude.json").write_text(json.dumps({"theme": "dark"}), encoding="utf-8")

        self.skills_dir = self.tmp / "skills"
        self._make_skill("alpha-skill", "Alpha skill description")
        self._make_skill("beta-skill", "Beta skill description")

        self.mcp_file = self.tmp / "mcp.json"
        self.mcp_file.write_text(
            json.dumps(
                {
                    "context7": {
                        "url": "https://mcp.context7.com/mcp",
                        "hosts": ["codex", "claude"],
                    }
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_skill(self, name: str, desc: str) -> Path:
        d = self.skills_dir / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n",
            encoding="utf-8",
        )
        return d

    def _common_args(self) -> list[str]:
        return [
            "--home",
            str(self.home),
            "--state-dir",
            str(self.state),
            "--skills-dir",
            str(self.skills_dir),
            "--mcp-config",
            str(self.mcp_file),
            "--hosts",
            "codex,claude",
        ]

    def test_plan_apply_idempotent_and_rollback(self) -> None:
        p1 = run_sync("plan", *self._common_args())
        self.assertEqual(p1.returncode, 0, p1.stderr)
        self.assertIn("link .agents/skills/alpha-skill", p1.stdout)
        self.assertIn("link .claude/skills/beta-skill", p1.stdout)
        self.assertIn("update .codex/config.toml", p1.stdout)
        self.assertIn("update .claude.json", p1.stdout)

        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)
        backup_id = extract_backup_id(a1.stdout)

        # Verify junctions created
        self.assertTrue((self.home / ".agents" / "skills" / "alpha-skill").is_junction())
        self.assertTrue((self.home / ".claude" / "skills" / "beta-skill").is_junction())

        # Verify Codex TOML preserved existing key and added owned MCP
        codex_cfg = tomllib.loads((self.home / ".codex" / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(codex_cfg["model"], "gpt-5")
        self.assertEqual(codex_cfg["mcp_servers"]["context7"]["url"], "https://mcp.context7.com/mcp")

        # Verify Claude JSON preserved existing key and added type=http
        claude_cfg = json.loads((self.home / ".claude.json").read_text(encoding="utf-8"))
        self.assertEqual(claude_cfg["theme"], "dark")
        self.assertEqual(claude_cfg["mcpServers"]["context7"]["type"], "http")

        # Idempotent re-plan must report No changes
        p2 = run_sync("plan", *self._common_args())
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertEqual(p2.stdout.strip(), "No changes")

        # Rollback restores exact pre-apply state
        rb = run_sync("rollback", "--backup", backup_id, *self._common_args())
        self.assertEqual(rb.returncode, 0, rb.stderr)
        self.assertFalse((self.home / ".agents" / "skills" / "alpha-skill").exists())
        self.assertFalse((self.home / ".claude" / "skills" / "beta-skill").exists())
        self.assertEqual((self.home / ".codex" / "config.toml").read_text(encoding="utf-8"), 'model = "gpt-5"\n')
        self.assertEqual(json.loads((self.home / ".claude.json").read_text(encoding="utf-8")), {"theme": "dark"})

    def test_unmanaged_skill_collision_fails_closed(self) -> None:
        unmanaged = self.home / ".agents" / "skills" / "alpha-skill"
        unmanaged.mkdir()
        (unmanaged / "SKILL.md").write_text("user custom skill", encoding="utf-8")

        p = run_sync("plan", *self._common_args())
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Unmanaged Skill collision", p.stderr)

    def test_mcp_local_drift_fails_closed(self) -> None:
        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)

        # User manually edits managed MCP entry in .claude.json
        claude_path = self.home / ".claude.json"
        doc = json.loads(claude_path.read_text(encoding="utf-8"))
        doc["mcpServers"]["context7"]["url"] = "https://custom.example.com/mcp"
        claude_path.write_text(json.dumps(doc), encoding="utf-8")

        p = run_sync("plan", *self._common_args())
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("local drift", p.stderr)

    def test_rejects_credential_in_mcp_url(self) -> None:
        self.mcp_file.write_text(
            json.dumps(
                {
                    "bad": {
                        "url": "https://user:secret@example.com/mcp",
                        "hosts": ["claude"],
                    }
                }
            ),
            encoding="utf-8",
        )
        p = run_sync("plan", *self._common_args())
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("public HTTPS without credentials", p.stderr)

    def test_handles_utf8_bom_configs(self) -> None:
        (self.home / ".codex" / "config.toml").write_bytes(b'\xef\xbb\xbfmodel = "gpt-5"\n')
        (self.home / ".claude.json").write_bytes(b'\xef\xbb\xbf{"theme": "light"}\n')
        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)
        backup_id = extract_backup_id(a1.stdout)
        rb = run_sync("rollback", "--backup", backup_id, *self._common_args())
        self.assertEqual(rb.returncode, 0, rb.stderr)
        self.assertEqual((self.home / ".codex" / "config.toml").read_bytes(), b'\xef\xbb\xbfmodel = "gpt-5"\n')

    def test_plan_init_roots_is_strictly_read_only(self) -> None:
        fresh_home = self.tmp / "fresh-home"
        fresh_home.mkdir()
        p = run_sync(
            "plan",
            "--home",
            str(fresh_home),
            "--state-dir",
            str(self.state),
            "--skills-dir",
            str(self.skills_dir),
            "--mcp-config",
            str(self.mcp_file),
            "--hosts",
            "codex,claude",
            "--init-roots",
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("link .agents/skills/alpha-skill", p.stdout)
        self.assertFalse((fresh_home / ".agents").exists())
        self.assertFalse((fresh_home / ".claude").exists())

    def test_missing_explicit_mcp_config_fails_closed(self) -> None:
        p = run_sync(
            "plan",
            "--home",
            str(self.home),
            "--state-dir",
            str(self.state),
            "--skills-dir",
            str(self.skills_dir),
            "--mcp-config",
            str(self.tmp / "does-not-exist.json"),
        )
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("MCP config file not found", p.stderr)

    def test_duplicate_hosts_and_crlf_toml_markers(self) -> None:
        args = [
            "--home",
            str(self.home),
            "--state-dir",
            str(self.state),
            "--skills-dir",
            str(self.skills_dir),
            "--mcp-config",
            str(self.mcp_file),
            "--hosts",
            "codex,codex",
        ]
        a1 = run_sync("apply", *args)
        self.assertEqual(a1.returncode, 0, a1.stderr)
        # Convert Codex config.toml to CRLF (simulating Windows editor save)
        toml_path = self.home / ".codex" / "config.toml"
        crlf_bytes = toml_path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        toml_path.write_bytes(crlf_bytes)
        p2 = run_sync("plan", *args)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertEqual(p2.stdout.strip(), "No changes")

    def test_rollback_fails_closed_on_post_apply_drift_without_clobbering(self) -> None:
        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)
        backup_id = extract_backup_id(a1.stdout)

        # Simulate Claude Code or user modifying .claude.json after sync
        claude_path = self.home / ".claude.json"
        doc = json.loads(claude_path.read_text(encoding="utf-8"))
        doc["numStartups"] = 42
        claude_path.write_text(json.dumps(doc), encoding="utf-8")

        rb = run_sync("rollback", "--backup", backup_id, *self._common_args())
        self.assertNotEqual(rb.returncode, 0)
        self.assertIn("Configuration changed after sync", rb.stderr)
        # Verify user/host edits were NOT overwritten
        after = json.loads(claude_path.read_text(encoding="utf-8"))
        self.assertEqual(after["numStartups"], 42)
        self.assertTrue((self.home / ".agents" / "skills" / "alpha-skill").is_junction())

    def test_interrupted_apply_crash_recovers_via_manual_rollback(self) -> None:
        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)
        backup_id = extract_backup_id(a1.stdout)

        # Simulate a mid-apply crash (committed=False, only first link started & second file not yet written)
        journal_path = self.state / backup_id / "journal.json"
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        journal["committed"] = False
        journal["started_links"] = 1
        journal["started_files"] = 1
        journal_path.write_text(json.dumps(journal), encoding="utf-8")

        rb = run_sync("rollback", "--backup", backup_id, *self._common_args())
        self.assertEqual(rb.returncode, 0, rb.stderr)
        # First link & first file rolled back cleanly; journal sealed as rolled_back
        first_key = journal["links"][0]["key"]
        self.assertFalse((self.home / first_key).exists())
        sealed = json.loads(journal_path.read_text(encoding="utf-8"))
        self.assertTrue(sealed.get("rolled_back"))

    def test_repeated_rollback_is_sealed_and_idempotent(self) -> None:
        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)
        backup_id = extract_backup_id(a1.stdout)

        rb1 = run_sync("rollback", "--backup", backup_id, *self._common_args())
        self.assertEqual(rb1.returncode, 0, rb1.stderr)

        # Re-apply fresh state, then accidentally re-run old Backup-ID -> must be a no-op (sealed)
        a2 = run_sync("apply", *self._common_args())
        self.assertEqual(a2.returncode, 0, a2.stderr)
        rb_stale = run_sync("rollback", "--backup", backup_id, *self._common_args())
        self.assertEqual(rb_stale.returncode, 0, rb_stale.stderr)
        self.assertTrue((self.home / ".agents" / "skills" / "alpha-skill").is_junction())

    def test_corrupted_backup_and_mismatched_home_fail_closed(self) -> None:
        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)
        backup_id = extract_backup_id(a1.stdout)

        # Mismatched --home rejected
        other_home = self.tmp / "other-home"
        other_home.mkdir()
        rb_wrong = run_sync(
            "rollback",
            "--backup",
            backup_id,
            "--home",
            str(other_home),
            "--state-dir",
            str(self.state),
        )
        self.assertNotEqual(rb_wrong.returncode, 0)
        self.assertIn("different home directory", rb_wrong.stderr)

        # Tampered backup file rejected
        (self.state / backup_id / "file-0").write_bytes(b"corrupted")
        rb_bad = run_sync("rollback", "--backup", backup_id, *self._common_args())
        self.assertNotEqual(rb_bad.returncode, 0)
        self.assertIn("Configuration backup differs", rb_bad.stderr)

    def test_write_lock_contention_fails_closed(self) -> None:
        import msvcrt

        # Initialize state dir via apply first
        a1 = run_sync("apply", *self._common_args())
        self.assertEqual(a1.returncode, 0, a1.stderr)
        backup_id = extract_backup_id(a1.stdout)

        lock_path = self.state / "write.lock"
        with lock_path.open("a+b") as handle:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                rb = run_sync("rollback", "--backup", backup_id, *self._common_args())
                self.assertNotEqual(rb.returncode, 0)
                self.assertIn("write.lock", rb.stderr)
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == "__main__":
    unittest.main()
