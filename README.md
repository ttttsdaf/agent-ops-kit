# agent-ops-kit

[![Release](https://img.shields.io/github/v/release/ttttsdaf/agent-ops-kit?style=flat-square&color=0969da)](https://github.com/ttttsdaf/agent-ops-kit/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/ttttsdaf/agent-ops-kit/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/ttttsdaf/agent-ops-kit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-1a7f37?style=flat-square)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B_stdlib-3776ab?style=flat-square)](#quickstart-isolated-dry-run-first)
[![Windows-first](https://img.shields.io/badge/Platform-Windows_Tested-0078d4?style=flat-square)](#honest-compatibility-matrix)
[![Companion: agent-research-harness](https://img.shields.io/badge/Companion-agent--research--harness-8250df?style=flat-square)](https://github.com/ttttsdaf/agent-research-harness)

**Ownership-safe, zero-dependency cross-host Agent operations & provisioning kit for Codex CLI, Claude Code, and Antigravity.**

> **[中文说明 (README.zh-CN.md)](README.zh-CN.md)** · [Why](#why-this-exists-vs-existing-tools) · [Which Repo?](#which-repo-should-i-start-with) · [Quickstart](#quickstart-isolated-dry-run-first) · [Compatibility](#honest-compatibility-matrix) · [Layout](#repository-layout) · [Quickstart Guide](docs/quickstart.md) · [Architecture](docs/architecture-and-boundaries.md) · [Host Templates](hosts/README.md) · [Privacy & Licensing](docs/privacy-and-licensing.md)

`agent-ops-kit` extracts the battle-tested operational backbone from a real multi-host AI coding agent environment into a clean, independently deployable **Python 3.12+ stdlib-only** repository—without daemons, vector databases, destructive config generators, or bloated 300-skill packs.

---

## Why This Exists (vs. Existing Tools)

Most multi-host agent repositories fall into two traps:
1. **Destructive config generators** that overwrite hand-tuned host configs (`config.toml`, `.claude.json`) with lowest-common-denominator files.
2. **Bloated prompt/skill mega-packs** that burn tokens, cause context rot, or rely on background memory daemons and Git-conflicting state files.

`agent-ops-kit` focuses on **deterministic operational primitives** that preserve host-native safety boundaries:

| Component | What It Solves | Key Engineering Guarantees |
| :--- | :--- | :--- |
| **[`scripts/sync.py`](scripts/sync.py)** | Syncing Skills & shared MCP entries across Codex CLI and Claude Code | Ownership-tracked (`# BEGIN/END` TOML markers + `managed-mcp.json`), fail-closed on drift or unmanaged collisions, Windows NTFS junctions (no admin needed), atomic `ReplaceFileW`, `msvcrt` lock, restricted user-only ACL backups, journaled `rollback --backup <ID>` |
| **[`hooks/context_hook.py`](hooks/context_hook.py)** | Navigating multi-project workspaces without dumping docs into every session | Zero-bloat `SessionStart` pointer injection + on-demand `--search` / `--catalog` CLI, symlink/junction escape protection, `MAX_FILE_BYTES` cap, `.DISABLED` instant kill-switch |
| **[`scripts/check_baseline.py`](scripts/check_baseline.py) & [`scripts/maintain.py`](scripts/maintain.py)** | Catching silent config drift, broken links, and oversized skills offline | Read-only, offline-by-default CLI checking `sync plan`, Skill frontmatter & size budgets, relative Markdown links, host broken links, optional `ruff` & `security_gate.py` |
| **[`hosts/`](hosts/README.md)** | Keeping Codex CLI, Claude Code, and Antigravity semantically aligned without flattening native features | Opt-in governance baselines (P0–P4 priorities, premise verification, reuse-first, `Verification ≠ Validation`) + read-only `independent-reviewer` & `web-researcher` subagents preserving `sandbox_mode = "read-only"`, `disallowedTools`, and Antigravity's workspace `.agents/skills.json` whitelist |
| **[`skills/`](skills/) & [`references/`](references/)** | High-signal operational workflows & on-demand review playbooks | 5 self-authored, zero-bloat skills (`baseline-protection`, `project-reuse-closeout`, `independent-review`, `research-agent`, `prompt-craft-core`) + 2 on-demand reference playbooks (zero third-party code bundled) |

### Which Repo Should I Start With?

This repository is the **provisioning & operational companion** to [`ttttsdaf/agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness). Both can be used independently with zero code duplication:

| If your primary goal is... | Start with | What you get |
| :--- | :--- | :--- |
| **Daily multi-host setup & ops** (syncing Skills/MCP across Codex & Claude, workspace context hook, Codex/Claude rule & subagent templates, offline maintenance) | **`agent-ops-kit`** *(this repo)* | `sync.py`, `context_hook.py`, `check_baseline.py`, `maintain.py`, Codex/Claude templates, 5 operational skills |
| **Empirical research & portable verification** (Studies 01–08, `engineering-review` skill + evals, `security_gate.py`, `web_runtime_probe.py`, Antigravity `always_on` rules & `audit_config.py`) | **[`agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness)** | Graded empirical ledger, `engineering-review`, bounded verification CLIs, Antigravity reference adapter |

- **Review skill distinction**: `skills/independent-review` here is a manual, cross-media deliverable review workflow (code, docs, visuals, full projects); [`engineering-review`](https://github.com/ttttsdaf/agent-research-harness/blob/main/skills/engineering-review/SKILL.md) in `agent-research-harness` is a code/test/CI-focused read-only review skill paired with automated evals. They complement each other without overlap.

---

## Quickstart (Isolated Dry-Run First)

Requires **Python 3.12+ on Windows** (pure stdlib; zero `pip install` needed).

> **Language note**: All CLI scripts, tests, and docs are in English, while the calibrated prompt templates under `hosts/` and `skills/` are maintained in **Simplified Chinese** (matching the empirically tested production baseline). If you adapt them to English, re-verify triggering behavior on your target model (see [`hosts/README.md`](hosts/README.md)).

```powershell
# 1. Clone and run offline self-tests + read-only baseline check
git clone https://github.com/ttttsdaf/agent-ops-kit.git
cd agent-ops-kit
python -X utf8 -B -m unittest discover -s tests -v
python -X utf8 -B scripts/maintain.py --home ./tmp-home --with-tests

# 2. Preview Skill & MCP sync against an isolated test home (zero impact on your real $HOME)
python -X utf8 -B scripts/sync.py plan --home ./tmp-home --state-dir ./tmp-state --init-roots
python -X utf8 -B scripts/sync.py apply --home ./tmp-home --state-dir ./tmp-state --init-roots

# 3. Roll back the snapshot using the Backup-ID printed by apply (fail-closed if targets changed after sync)
python -X utf8 -B scripts/sync.py rollback --backup <32-hex-backup-id> --home ./tmp-home --state-dir ./tmp-state

# 4. Query a workspace on demand with the context navigator hook
python -I -S -B hooks/context_hook.py --root path/to/your/workspace --catalog
python -I -S -B hooks/context_hook.py --root path/to/your/workspace --search keyword
```

Remove `./tmp-home` and `./tmp-state` when finished with the dry-run (both are git-ignored). See **[docs/quickstart.md](docs/quickstart.md)** for full Codex CLI, Claude Code, and Antigravity setup instructions.

> **Practical Tip — Nudge the Model When It Forgets**: Rules reduce drift, but LLMs still frequently forget to auto-trigger `independent-reviewer` (or skills like `baseline-protection` / `research-agent`), especially right after proposing a plan, after completing a task, or late in a long session. Whenever a model presents a non-trivial plan or declares a task "done" without running an independent review, **explicitly ask it yourself** (e.g., *"Call `independent-reviewer` to review this plan/implementation against the original goal before we proceed"*). See [Step 5 in `docs/quickstart.md`](docs/quickstart.md#step-5-daily-usage-tips--when-the-model-forgets-to-self-trigger) for more one-line nudges.

---

## Honest Compatibility Matrix

| Component | Windows (Python 3.12+) | macOS / Linux (POSIX) | Notes |
| :--- | :--- | :--- | :--- |
| **`scripts/sync.py`** | **Verified** (unit + isolated E2E `plan/apply/drift/rollback`) | **Intentionally disabled (fail-closed)** | POSIX transactional symlink/lock/ACL paths will not ship until verified on Linux/macOS CI. |
| **`hooks/context_hook.py`** | **Codex CLI: Live-verified**<br/>**Antigravity & Claude Code: Protocol-mapped, unit-tested** | **Stdlib-portable (untested on POSIX)** | Live hook execution is verified on Windows Codex CLI; Antigravity & Claude Code schemas are verified via unit tests. |
| **`scripts/check_baseline.py` & `maintain.py`** | **Verified** (unit + repo self-check) | **Stdlib-portable (`sync-plan` auto-skips on non-Windows)** | Read-only offline checks; optional `ruff` & `security_gate.py` skip gracefully when absent. |
| **`hosts/` templates & `skills/`** | **Codex / Claude / Antigravity native formats** | Same formats | Opt-in manual merge; Simplified Chinese canonical baseline (matching calibrated production prompts). |

---

## Repository Layout

```text
agent-ops-kit/
├── scripts/
│   ├── sync.py                 # Ownership-safe transactional Skills & MCP sync + rollback
│   ├── check_baseline.py       # L0 static guardrail (skills, frontmatter, size, local links)
│   └── maintain.py             # Unified read-only offline maintenance entry point
├── hooks/
│   └── context_hook.py         # Zero-bloat SessionStart workspace project navigator
├── hosts/
│   ├── README.md               # Opt-in tri-host adoption guide
│   ├── codex/                  # AGENTS.md, read-only .toml subagents, hooks.example.json
│   ├── claude/                 # CLAUDE.md, read-only .md subagents, settings.hooks.example.json
│   └── antigravity/            # skills.example.json, hooks.example.json (+ upstream harness link)
├── skills/                     # 5 self-authored operational skills (agentskills.io format)
├── references/                 # 2 sanitized on-demand playbooks (zero always-on cost)
├── templates/workspace/        # Minimal AGENTS.md / README.md / STATUS.md starter
├── tests/                      # Stdlib unittest suite (sync, context_hook, baseline, maintain)
├── docs/                       # Quickstart, architecture & boundaries, privacy & licensing
├── mcp.json                    # Empty by default (opt-in; see mcp.example.json)
├── mcp.example.json            # Example public HTTPS MCP entry
└── LICENSE                     # MIT
```

## License

MIT — see [LICENSE](LICENSE). No third-party skills or private memories are bundled.
