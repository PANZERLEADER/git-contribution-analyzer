---
name: gca-memory
description: >-
  Use when drafting daily standups, weekly updates, Brag Documents, resumes, or auditing existing
  engineering claims against local Git repositories or GCA portfolios without hallucinating
  unmerged branches, reverted commits, leadership levels, or unverified impact percentages.
---

# GCA Verifiable Git Memory & Claim Audit Skill

## Core Guardrails (Non-Negotiable)

1. **Always query deterministic GCA evidence before drafting** — never invent metrics, treat
   unmerged branches (`AUTHORED_ONLY`) as shipped, or praise `REVERTED` commits.
2. **Respect claim-strength ceilings**: pure Git evidence only supports `CONTRIBUTED` or
   `IMPLEMENTED` — never unlock `LED` without a verified `OUT-xxx` entry in `outcomes.yml`.
3. **Never fabricate numbers**: percentages, latency reductions, or revenue figures must cite a
   signed `OUT-xxx` record in `outcomes.yml`.
4. **Stay developer-owned & privacy-safe**: never output raw author emails, host absolute paths,
   or team performance rankings.

## High-Frequency Workflows

### 1. Daily Standup or Weekly Report
- Call MCP tool `gca_generate_recap` (`window: "today"` or `"7d"`).
- Present `LANDED` / `RELEASED` highlights separately from `AUTHORED_ONLY` pending follow-ups.
- Cite every bullet with its exact `EV-xxx` or `<repoKey>:EV-xxx` ID.

### 2. Audit an Existing Resume or Weekly Draft (Kill Hallucinations)
- Call MCP tool `gca_audit_claims` with the user's draft `markdownText` (or run
  `gca audit . --file resume.md --open`).
- Report every `BLOCKED` and `WARNING` line verbatim along with its concrete fix:
  - `UNMERGED_OR_REVERTED_EVIDENCE` -> move to pending or remove;
  - `UNVERIFIED_METRIC` -> prompt user to run `gca outcome add --evidence EV-xxx`;
  - `OVERCLAIMED_LEADERSHIP` -> downgrade to `IMPLEMENTED` / `CONTRIBUTED`;
  - `UNKNOWN_EVIDENCE_ID` / `BARE_EVIDENCE_ID` -> replace with real qualified evidence IDs.

### 3. Annual Brag Document & Shareable Engineering Wrapped
- Use `gca brag --year <YYYY> --open` for private performance reviews.
- Use `gca wrapped --year <YYYY> --privacy strict --format svg --output wrapped.svg` to create a
  safe, anonymized public card for private repositories.
