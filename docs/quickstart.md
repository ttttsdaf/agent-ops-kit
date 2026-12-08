# Quickstart Guide

## Prerequisites

- **OS**: Windows 10/11 (for `scripts/sync.py`; `hooks/context_hook.py` and `scripts/check_baseline.py` use Python stdlib only)
- **Python**: 3.12+ (no third-party `pip` packages required)
- **Optional**: `git`, `ruff`, and [`ttttsdaf/agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness) (for `security_gate.py` and `engineering-review`)

---

## Step 1: Verify in Complete Isolation First

Before touching your real `$HOME`, run the built-in test suite and an isolated sync dry-run:

```powershell
# Run all unit & integration tests
python -X utf8 -B -m unittest discover -s tests -v

# Run read-only baseline & maintenance check
python -X utf8 -B scripts/maintain.py --home .\tmp-sandbox-home --with-tests

# Test transactional sync + rollback against an isolated directory
python -X utf8 -B scripts/sync.py plan --home .\tmp-sandbox-home --state-dir .\tmp-sandbox-state --init-roots
python -X utf8 -B scripts/sync.py apply --home .\tmp-sandbox-home --state-dir .\tmp-sandbox-state --init-roots
python -X utf8 -B scripts/sync.py plan --home .\tmp-sandbox-home --state-dir .\tmp-sandbox-state
# Output: No changes

# Roll back using the 32-hex Backup-ID printed by apply
python -X utf8 -B scripts/sync.py rollback --backup <Backup-ID> --home .\tmp-sandbox-home --state-dir .\tmp-sandbox-state
```

Remove `.\tmp-sandbox-home` and `.\tmp-sandbox-state` once satisfied.

---

## Step 2: Deploy Skills (and Optional Shared MCP) to Your Hosts

By default, [`mcp.json`](../mcp.json) is empty (`{}`) so `sync.py` will **not** modify your MCP configs unless you opt in (see [`mcp.example.json`](../mcp.example.json)).

```powershell
# Preview changes against your real $HOME
python -X utf8 -B scripts/sync.py plan --hosts codex,claude

# If one of ~/.agents/skills or ~/.claude/skills does not exist yet, pass --init-roots
python -X utf8 -B scripts/sync.py apply --hosts codex,claude --init-roots
```

Save the printed `Backup-ID`. Because `rollback` is a **strict snapshot rollback (fail-closed)**, it restores an `apply` cleanly **only while the managed targets have not been edited or rewritten by a host afterwards** (note: Claude Code often updates runtime fields in `~/.claude.json` on startup, which intentionally causes `rollback` to refuse overwriting newer host state; to remove managed MCPs after host edits, clear them in `mcp.json` and run `apply` instead):

```powershell
python -X utf8 -B scripts/sync.py rollback --backup <Backup-ID>
```

---

## Step 3: Opt-In Host Rules, Subagents & Context Hook

`sync.py` never auto-overwrites your global instruction files or hooks. Adopt only what you want:

1. **Codex CLI**:
   - Review and merge [`hosts/codex/AGENTS.md`](../hosts/codex/AGENTS.md) into `~/.codex/AGENTS.md`.
   - Copy [`hosts/codex/agents/independent-reviewer.toml`](../hosts/codex/agents/independent-reviewer.toml) and [`hosts/codex/agents/web-researcher.toml`](../hosts/codex/agents/web-researcher.toml) into `~/.codex/agents/`.
   - Optionally configure `~/.codex/hooks.json` based on [`hosts/codex/hooks.example.json`](../hosts/codex/hooks.example.json).
2. **Claude Code**:
   - Review and merge [`hosts/claude/CLAUDE.md`](../hosts/claude/CLAUDE.md) into `~/.claude/CLAUDE.md`.
   - Copy [`hosts/claude/agents/independent-reviewer.md`](../hosts/claude/agents/independent-reviewer.md) and [`hosts/claude/agents/web-researcher.md`](../hosts/claude/agents/web-researcher.md) into `~/.claude/agents/`.
   - Optionally add the `SessionStart` hook from [`hosts/claude/settings.hooks.example.json`](../hosts/claude/settings.hooks.example.json) into `~/.claude/settings.json`.
3. **Antigravity**:
   - See [`hosts/antigravity/README.md`](../hosts/antigravity/README.md) for workspace `.agents/skills.json` progressive discovery and upstream `agent-research-harness` rule/agent templates.

---

## Step 4: Routine Read-Only Maintenance

Run offline health checks anytime (optionally pointing to upstream `security_gate.py`):

```powershell
python -X utf8 -B scripts/maintain.py
python -X utf8 -B scripts/maintain.py --security-gate path/to/agent-research-harness/tools/security_gate.py --with-tests
```
