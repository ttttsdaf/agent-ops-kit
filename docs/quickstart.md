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

---

## Step 5: Daily Usage Tips — When the Model Forgets to Self-Trigger

Even with well-structured rules in `AGENTS.md` / `CLAUDE.md`, **LLMs still suffer from compliance failure**—especially in long sessions or right after finishing a big edit. Treat the rules as a baseline, and copy-paste one of the nudges below whenever the model skips a key safeguard.

### 1. After proposing a non-trivial plan or architecture
*(When the model jumps straight to coding without challenging assumptions or checking simpler alternatives)*

```text
Call independent-reviewer to review this plan and its core premises before writing code.
```

```text
动工前先调用 independent-reviewer 审查这个方案和核心前提，确认没有漏掉更简单的替代路线再开始。
```

### 2. After declaring a task "done"
*(When the model stops at unit tests / syntax checks without clean-context review or real entry-point validation)*

```text
Call independent-reviewer to audit the full diff and verify from the real entry point, not just unit tests.
```

```text
调用 independent-reviewer 审查全部改动，并从真实入口复验，不要只看单测通过。
```

### 3. Before changing core rules, hooks, or host configs
*(When the model edits live configs directly without recording a baseline or rollback command)*

```text
Follow baseline-protection first: confirm the baseline, blast radius, isolation, and rollback path before editing.
```

```text
先按 baseline-protection 确认基线、影响面、隔离方式和回滚路径，再动手改。
```

### 4. Before building a non-trivial feature from scratch
*(When the model reinvents an existing library or skips checking mature open-source options)*

```text
Use web-researcher / research-agent to compare 2-3 mature existing solutions before building from scratch.
```

```text
先派 web-researcher 对比 2-3 个成熟现成方案，核对版本、许可与维护成本后再决定要不要自研。
```

### 5. Stuck in a 2–3 round debugging loop
*(When the model keeps tweaking the same broken hypothesis in a polluted context)*

```text
Stop patching—re-check the raw error and premises word for word, or restart in a clean session with a compact handoff.
```

```text
停止微调原猜想，逐字重核原始报错和前提条件，或整理紧凑交接简报后新开干净会话重查。
```

### 6. Wrapping up a multi-step project
*(When the model leaves `README.md` / `STATUS.md` stale or forgets offline baseline checks)*

```text
Run scripts/maintain.py and update STATUS.md with verified results, rejected approaches, and next steps.
```

```text
跑一遍 scripts/maintain.py，并把实测结果、已否决路线和下一步同步更新回 STATUS.md。
```

