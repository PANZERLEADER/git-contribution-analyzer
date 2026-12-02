---
name: gca-memory
description: >-
  Local-first deterministic Git evidence & anti-hallucination skill for standups, weekly updates,
  resume claim auditing, Brag Documents, anti-vanity Wrapped cards, and unranked Release Spotlights.
---

# Git Contribution Analyzer (GCA) Agent Skill

Use this skill whenever a developer asks to summarize Git work, write a standup/weekly report,
assemble a Brag Document, audit a resume draft for hallucinations, generate an Engineering Wrapped
card, or prepare open-source Release Notes.

## Guardrails

- Prefer GCA read-only MCP 2.0 tools (`gca_generate_recap`, `gca_audit_claims`,
  `gca_verify_citations`, `gca_get_evidence`, `gca_portfolio_summary`, `gca_workspace_overview`)
  or local `gca` CLI over scraping raw `git log`.
- Separate `LANDED` / `RELEASED` work from `AUTHORED_ONLY` (unmerged) and `REVERTED` commits.
- Never invent performance percentages or business metrics without a verified `OUT-xxx` entry in
  `outcomes.yml`.
- Never claim `LED` leadership strength from pure Git history alone.
- Never generate employee rankings, commit/LOC leaderboards, or expose raw author emails.

## Quick Commands

```bash
# 10-second zero-friction recap
uvx --from git-contribution-analyzer gca recap --open

# Audit an existing resume or weekly update draft line-by-line
gca audit . --file resume.md --open

# Generate a shareable anti-vanity Wrapped card (public or strict private-repo mode)
gca wrapped . --year 2026 --privacy strict --format svg --output wrapped.svg

# Generate an unranked Open-Source Release Spotlight
gca spotlight . --open

# Install read-only MCP 2.0 server into Antigravity / Claude / Codex / Cursor
gca install-agent --target antigravity --workspace . --apply
```
