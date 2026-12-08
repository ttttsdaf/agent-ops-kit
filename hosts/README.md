# Tri-Host Governance & Subagent Templates

This directory preserves **each host's native configuration format and security primitives** rather than flattening them into a lowest-common-denominator generator:

| Host | Files Provided Here | Native Safety & Mechanics Preserved | Adoption Method |
| :--- | :--- | :--- | :--- |
| **Codex CLI** | [`codex/AGENTS.md`](codex/AGENTS.md)<br/>[`codex/agents/independent-reviewer.toml`](codex/agents/independent-reviewer.toml)<br/>[`codex/agents/web-researcher.toml`](codex/agents/web-researcher.toml)<br/>[`codex/hooks.example.json`](codex/hooks.example.json) | `sandbox_mode = "read-only"`, `model_reasoning_effort`, `SessionStart` hook (`additionalContext`) | Opt-in copy/merge into `~/.codex/` (never auto-overwritten by `sync.py`) |
| **Claude Code** | [`claude/CLAUDE.md`](claude/CLAUDE.md)<br/>[`claude/agents/independent-reviewer.md`](claude/agents/independent-reviewer.md)<br/>[`claude/agents/web-researcher.md`](claude/agents/web-researcher.md)<br/>[`claude/settings.hooks.example.json`](claude/settings.hooks.example.json) | `disallowedTools: Write, Edit, NotebookEdit`, `model: inherit`, `SessionStart` hook | Opt-in copy/merge into `~/.claude/` (never auto-overwritten by `sync.py`) |
| **Antigravity** | [`antigravity/README.md`](antigravity/README.md)<br/>[`antigravity/skills.example.json`](antigravity/skills.example.json)<br/>[`antigravity/hooks.example.json`](antigravity/hooks.example.json) | Workspace-relative `.agents/skills.json` whitelist; rules & subagents linked from `agent-research-harness` (zero duplication) | Opt-in workspace `.agents/skills.json` + upstream harness guide |

## Why Rules Are Opt-In (Not Auto-Overwritten)

`scripts/sync.py` intentionally manages **Skills (via NTFS junctions)** and **explicitly owned MCP entries** only. Global instruction files (`AGENTS.md`, `CLAUDE.md`, `rules/*.md`) contain personal preferences, team policies, and host-specific settings; auto-overwriting them causes silent regressions. Review and merge only the clauses you need.

## Language Note

The rule and subagent templates in `codex/` and `claude/` are kept in **Simplified Chinese**, matching the empirically calibrated production baseline. Feel free to translate or adapt them to English for your environment and verify behavior on your target model.
