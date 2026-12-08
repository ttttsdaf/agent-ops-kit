# Architecture, Design Trade-Offs & Boundaries

## 1. Design Philosophy

`agent-ops-kit` is extracted from a real daily-driver multi-host setup (Codex CLI + Claude Code + Antigravity). Every included mechanism survived production use and explicit pruning:

1. **Ownership-safe over convenience**: `scripts/sync.py` refuses to overwrite unmanaged skill directories or locally modified MCP entries. Every `apply` writes a journaled backup first and prints a `Backup-ID` for deterministic `rollback`.
2. **Zero-bloat context hygiene**: `hooks/context_hook.py` injects a single-line pointer at `SessionStart` instead of dumping workspace docs or running a background vector DB. Playbooks in `references/` consume zero always-on tokens.
3. **Host-native preservation over lowest-common-denominator**: Codex (`sandbox_mode = "read-only"` in `.toml`), Claude Code (`disallowedTools` in `.md`), and Antigravity (workspace `.agents/skills.json` whitelist) keep their native safety primitives.
4. **Proportional routing & anti-bloat**: Governance rules explicitly exempt trivial/closed/stdlib tasks from heavy research or multi-agent ceremony, reserving independent review and exploratory framing for high-stakes or ambiguous work.
5. **Single Source of Truth (SSOT) with `agent-research-harness`**: Empirical studies (01–08), `engineering-review`, `security_gate.py`, `web_runtime_probe.py`, and Antigravity's `audit_config.py` live upstream in [`ttttsdaf/agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness) and are referenced rather than duplicated.

## 2. Explicit Exclusions (What Was Intentionally Dropped)

| Excluded Asset Category | Why Excluded | Recommended Alternative |
| :--- | :--- | :--- |
| **17 third-party skills & large UI reference corpora** | Avoids license/attribution bloat and "300-skill mega-pack" context rot; several upstream packs lack standalone `LICENSE` files. | Install selectively via `npx skills add ...`; see [privacy-and-licensing.md](privacy-and-licensing.md). |
| **Personal hardware/domain pipelines** (e.g., local GPU upscaling) | Tied to local hardware, non-commercial model weights, and non-general workflows. | Keep in personal domain repos. |
| **Personal memory DBs & private integrations** (Notion URLs, private gateways, local MCP binaries) | Contains private endpoints, account IDs, or personal preferences. | Optionally integrate open-source memory tools such as [`Gentleman-Programming/engram`](https://github.com/Gentleman-Programming/engram) or keep file-based `STATUS.md` / `HANDOFF.md`. |
| **Untested POSIX transactional rollback in `sync.py`** | Rewriting file locks, atomic replacement, ACLs, and link unlink semantics without Linux/macOS CI verification risks corrupting user configs. | Windows-first v0.1; add POSIX only after full CI test matrix passes. |
| **Legacy personal migration code (`--migrate`, `LEGACY_ROOTS`)** | One-time historical migration artifacts specific to the author's machine. | Clean `--init-roots` + fail-closed collision checks for new users. |

## 3. Known Limitations & Safety Guarantees

- **Windows-only `sync.py` in v0.1**: Requires Windows + Python 3.12+ (`Path.is_junction()`, `ReplaceFileW`, `msvcrt`, `icacls.exe`). `--state-dir` must reside on the same Windows drive volume as `--home` so backup renames stay atomic.
- **Strict snapshot rollback (fail-closed)**: `rollback --backup <ID>` verifies exact pre/post SHA-256 hashes and refuses to overwrite any file modified after `apply` (including runtime edits made by Claude Code to `~/.claude.json`). Once a `Backup-ID` completes rollback, it is sealed (`rolled_back: true`) so re-running an old ID cannot undo a later `apply`.
- **Journaled process-failure recovery (not power-loss ACID)**: `ReplaceFileW` provides atomic single-file replacement, and `journal.json` provides crash/interrupt rollback across multiple junctions and config files, without `os.fsync()` power-loss durability. Empty host directories created by `--init-roots` are kept after rollback.
- **Live hook verification scope**: `hooks/context_hook.py` is live-verified on Windows Codex CLI; Antigravity (`injectSteps.systemMessage`) and Claude Code (`hookSpecificOutput.additionalContext`) are protocol-mapped and unit-tested, pending live host session verification.
- **Language parity**: Governance rules and operational skills are canonical Simplified Chinese; translating to English requires re-verifying trigger behavior on your target model.
- **Static checks ≠ behavioral guarantees**: `check_baseline.py` and `maintain.py` verify structural hygiene (frontmatter, links, drift), not whether an LLM follows every rule on every prompt.
