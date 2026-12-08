# Workspace Conventions (Starter Template)

> Copy into your multi-project workspace root as `AGENTS.md` and customize. Pairs directly with `hooks/context_hook.py`.

## Evidence & Handoff

- Verify important changes through real entry points and existing test suites; do not treat unverified claims as passing.
- Record commands, exit codes, key outputs, and artifact paths for significant tasks; keep simple Q&A lightweight.
- When a multi-step project pauses or changes state, update its `README.md` or `STATUS.md` with current status, verified assets, rejected approaches, and next steps.

## Workspace Layout

- Keep one authoritative source for each rule, contract, or decision; reference instead of duplicating.
- Put short-term experiments in `experiments/`.
- For long-lived projects, maintain a `README.md` (with 3–5 lines summarizing verified assets, production path, and rejected approaches) and optional `STATUS.md` so `hooks/context_hook.py` can index them on demand without bloating every session.
