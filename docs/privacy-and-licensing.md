# Privacy, Provenance & Licensing

## 1. License

All code, hooks, host templates, self-authored skills, and playbooks in `agent-ops-kit` are original works released under the **MIT License** ([LICENSE](../LICENSE)).

## 2. Sanitization & Privacy Policy

Before release, all files extracted from the author's production environment are audited to ensure:
- **Zero credentials or secrets**: No API keys, OAuth tokens, `.env` files, or authenticated MCP URLs (`sync.py` rejects any MCP URL containing userinfo, query parameters, or fragments).
- **Zero personal paths or account IDs**: No machine-specific usernames, cloud-sync folder paths, local drive letters, or private Notion/memory URLs.
- **Zero private memories or logs**: No session transcripts, execution logs, or internal project codenames.

## 3. Zero Bundled Third-Party Skills (Curated Upstream Links)

To keep licensing unambiguous and prevent context bloat, `agent-ops-kit` **does not bundle any third-party skills**. If you want complementary capabilities, install them directly from their upstream maintainers (always review licenses and run a static pre-filter first):

- **Empirical reliability & engineering review**: [`ttttsdaf/agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness) (MIT) — `npx skills add ttttsdaf/agent-research-harness --skill engineering-review`
- **Skill package manager (`agentskills.io`)**: [`vercel-labs/skills`](https://github.com/vercel-labs/skills) (MIT)
- **Lightweight cross-host memory (optional)**: [`Gentleman-Programming/engram`](https://github.com/Gentleman-Programming/engram) (MIT)
- **Structured debugging / TDD workflows (optional)**: [`obra/superpowers`](https://github.com/obra/superpowers) (MIT)
- **Solution evaluation / source-driven skills (optional)**: inspect upstream repos and licenses individually before installing.
