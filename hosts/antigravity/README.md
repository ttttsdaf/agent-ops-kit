# Antigravity Host Integration

To avoid duplicating the single source of truth:

- **Antigravity `always_on` rules, read-only subagent templates (`independent-reviewer`, `web-researcher`), Exa MCP config, and config auditor (`audit_config.py`)** are maintained upstream in [`ttttsdaf/agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness) (see its `docs/quickstart-antigravity.md`).
- **Operational wiring provided here**:
  - [`skills.example.json`](skills.example.json): Workspace-relative `.agents/skills.json` whitelist for progressive discovery of `agent-ops-kit/skills/` on Windows Antigravity (note: Antigravity on Windows ignores non-workspace absolute paths in workspace `skills.json`).
  - [`hooks.example.json`](hooks.example.json): Protocol-mapped `SessionStart` hook example for [`hooks/context_hook.py`](../../hooks/context_hook.py) *(unit-tested against Antigravity's `injectSteps.systemMessage` schema; verify in your local Antigravity build before relying on it)*.
