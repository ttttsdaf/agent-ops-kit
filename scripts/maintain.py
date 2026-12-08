#!/usr/bin/env python3
"""Read-only, offline-by-default unified maintenance entry point for agent-ops-kit."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent


@dataclass
class StepResult:
    name: str
    status: str  # PASS | WARN | FAIL | SKIP
    returncode: int
    duration_ms: int
    summary: str
    output: str


def run_cmd(cmd: list[str], cwd: Path | None = None, timeout: int = 120) -> tuple[int, int, str]:
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        dt_ms = int((time.perf_counter() - t0) * 1000)
        combined = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
        return proc.returncode, dt_ms, combined.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        dt_ms = int((time.perf_counter() - t0) * 1000)
        return 1, dt_ms, str(exc)


def check_sync_plan(home: Path, state_dir: Path | None, hosts: str, mcp_config: Path | None = None) -> StepResult:
    if sys.platform != "win32":
        return StepResult("sync-plan", "SKIP", 0, 0, "sync.py is Windows-only in v0.1", "")
    # Skip cleanly if target host roots do not exist yet (fresh machine before init)
    host_roots = {"codex": home / ".agents" / "skills", "claude": home / ".claude" / "skills"}
    selected = [h.strip() for h in hosts.split(",") if h.strip()]
    missing = [str(host_roots[h]) for h in selected if h in host_roots and not host_roots[h].is_dir()]
    if missing:
        return StepResult(
            "sync-plan",
            "SKIP",
            0,
            0,
            f"Host skill roots not initialized ({', '.join(missing)}); run sync.py apply --init-roots",
            "",
        )
    cmd = [sys.executable, "-X", "utf8", "-B", str(SCRIPTS_DIR / "sync.py"), "plan", "--home", str(home), "--hosts", hosts]
    if state_dir is not None:
        cmd.extend(["--state-dir", str(state_dir)])
    if mcp_config is not None:
        cmd.extend(["--mcp-config", str(mcp_config)])
    rc, dt_ms, out = run_cmd(cmd, cwd=REPO_ROOT)
    if rc != 0:
        return StepResult("sync-plan", "FAIL", rc, dt_ms, "sync.py plan failed", out)
    if out.strip().rstrip(".") == "No changes":
        return StepResult("sync-plan", "PASS", 0, dt_ms, "Zero drift across target hosts (No changes)", out)
    return StepResult("sync-plan", "WARN", 0, dt_ms, "Pending sync changes detected (read-only)", out)


def check_baseline(home: Path | None, scan_dirs: list[Path]) -> StepResult:
    cmd = [sys.executable, "-X", "utf8", "-B", str(SCRIPTS_DIR / "check_baseline.py"), "--repo", str(REPO_ROOT)]
    if home is not None:
        cmd.extend(["--home", str(home)])
    for d in scan_dirs:
        cmd.extend(["--scan-dir", str(d)])
    rc, dt_ms, out = run_cmd(cmd, cwd=REPO_ROOT)
    first = out.splitlines()[0] if out.splitlines() else f"rc={rc}"
    if rc != 0:
        status = "FAIL"
    else:
        m = re.search(r"WARN\s+(\d+)", first)
        status = "WARN" if (m and int(m.group(1)) > 0) else "PASS"
    return StepResult("check-baseline", status, rc, dt_ms, first, out)


def check_ruff() -> StepResult:
    ruff_exe = shutil.which("ruff")
    if not ruff_exe:
        return StepResult("ruff-lint", "SKIP", 0, 0, "ruff not found in PATH (optional)", "")
    targets = [str(REPO_ROOT / "scripts"), str(REPO_ROOT / "hooks"), str(REPO_ROOT / "tests")]
    cmd = [
        ruff_exe,
        "check",
        "--select",
        "S110,BLE001,E722,B011,B012,B015,F401,F631,F841,F901,PLE2502,PLW0129",
        *targets,
    ]
    rc, dt_ms, out = run_cmd(cmd, cwd=REPO_ROOT)
    first = out.splitlines()[0] if out.splitlines() else ("All checks passed!" if rc == 0 else f"rc={rc}")
    return StepResult("ruff-lint", "PASS" if rc == 0 else "FAIL", rc, dt_ms, first, out)


def check_security_gate(security_gate_path: Path | None) -> StepResult:
    if security_gate_path is None:
        return StepResult(
            "security-gate",
            "SKIP",
            0,
            0,
            "Not configured (pass --security-gate path/to/agent-research-harness/tools/security_gate.py)",
            "",
        )
    if not security_gate_path.is_file():
        return StepResult("security-gate", "FAIL", 1, 0, f"security_gate.py not found: {security_gate_path}", "")
    rc, dt_ms, out = run_cmd(
        [sys.executable, "-X", "utf8", "-B", str(security_gate_path), str(REPO_ROOT / "skills"), str(REPO_ROOT / "hosts")],
        cwd=REPO_ROOT,
    )
    first = out.splitlines()[0] if out.splitlines() else f"rc={rc}"
    if rc != 0:
        status = "FAIL"
    else:
        m = re.search(r"(\d+)\s+warnings?\b", first)
        status = "WARN" if (m and int(m.group(1)) > 0) else "PASS"
    return StepResult("security-gate", status, rc, dt_ms, first, out)


def check_git_status() -> StepResult:
    if not (REPO_ROOT / ".git").exists():
        return StepResult("git-status", "SKIP", 0, 0, "Not a git repository", "")
    rc, dt_ms, out = run_cmd(["git", "-C", str(REPO_ROOT), "status", "--short"])
    if rc != 0:
        return StepResult("git-status", "FAIL", rc, dt_ms, "git status failed", out)
    lines = [line for line in out.splitlines() if line.strip()]
    if lines:
        return StepResult("git-status", "WARN", 0, dt_ms, f"Uncommitted changes ({len(lines)} entries)", "\n".join(lines[:20]))
    return StepResult("git-status", "PASS", 0, dt_ms, "Working tree clean", "")


def run_tests() -> StepResult:
    cmd = [sys.executable, "-X", "utf8", "-B", "-m", "unittest", "discover", "-s", str(REPO_ROOT / "tests"), "-v"]
    rc, dt_ms, out = run_cmd(cmd, cwd=REPO_ROOT, timeout=180)
    last = out.splitlines()[-1] if out.splitlines() else f"rc={rc}"
    return StepResult("unit-tests", "PASS" if rc == 0 else "FAIL", rc, dt_ms, last, out)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Read-only, offline-by-default maintenance entry point.")
    parser.add_argument("--home", type=Path, default=Path.home(), help="Target user home directory")
    parser.add_argument("--state-dir", type=Path, default=None, help="Sync state/backup directory")
    parser.add_argument("--hosts", default="codex,claude", help="Comma-separated sync hosts (default: codex,claude)")
    parser.add_argument("--mcp-config", type=Path, default=None, help="Optional MCP config path passed to sync.py plan")
    parser.add_argument("--scan-dir", type=Path, action="append", default=[], help="Extra path for Markdown link check")
    parser.add_argument("--security-gate", type=Path, default=None, help="Optional path to agent-research-harness security_gate.py")
    parser.add_argument("--with-tests", action="store_true", help="Run stdlib unittest suite")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report")
    args = parser.parse_args(argv)

    t_start = time.perf_counter()
    results = [
        check_sync_plan(
            args.home.resolve(),
            args.state_dir.resolve() if args.state_dir else None,
            args.hosts,
            args.mcp_config.resolve() if args.mcp_config else None,
        ),
        check_baseline(args.home.resolve(), [p.resolve() for p in args.scan_dir]),
        check_ruff(),
        check_security_gate(args.security_gate.resolve() if args.security_gate else None),
        check_git_status(),
    ]
    if args.with_tests:
        results.append(run_tests())

    total_ms = int((time.perf_counter() - t_start) * 1000)
    has_fail = any(r.status == "FAIL" for r in results)
    has_warn = any(r.status == "WARN" for r in results)
    overall = "FAIL" if has_fail else ("WARN" if has_warn else "PASS")

    if args.json:
        print(
            json.dumps(
                {
                    "total_duration_ms": total_ms,
                    "overall_status": overall,
                    "steps": [asdict(r) for r in results],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"=== agent-ops-kit Maintenance Check (read-only, {total_ms} ms, {overall}) ===")
        for r in results:
            print(f"[{r.status:<4}] {r.name:<16} ({r.duration_ms:>4} ms) | {r.summary}")
        for r in results:
            if r.status in ("FAIL", "WARN") and r.output:
                print(f"\n--- {r.name} ({r.status}) ---")
                print(r.output)

    return 1 if has_fail else 0


if __name__ == "__main__":
    sys.exit(main())
