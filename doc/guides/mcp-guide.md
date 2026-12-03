# GCA Read-Only Evidence MCP Server Guide

[简体中文](../zh-CN/mcp-guide.md)

GCA `1.2.0` ships a zero-extra-dependency, read-only **Model Context Protocol (MCP 2.0)** `stdio`
and loopback Streamable HTTP server (`gca serve --mcp [--transport http --host 127.0.0.1 --port 8765]`)
with standard MCP `2025-03-26` tool `annotations` (`readOnlyHint: true`)
so AI coding agents (**Antigravity**, **Claude Code**, **OpenAI Codex**, **Cursor**, **VS Code**,
**Windsurf**, **Cline**, **Zed**, and **Gemini CLI**) can query deterministic Git contribution
evidence and verify `<repoKey>:EV-xxx` citations locally without hallucinating metrics or reading
raw source code diffs.

## Why Use GCA as an MCP Server?

- **Deterministic Facts First**: Agents call structured tools backed by GCA's SQLite index and
  pure domain rules rather than scraping noisy `git log` output.
- **Anti-Hallucination Citation Verification**: After drafting a resume, weekly update, or promotion
  doc, the agent can call `gca_verify_citations` to catch bare `EV-xxx` tags, nonexistent IDs, or
  unbacked claims before presenting the text.
- **Strict Read-Only & Privacy Boundaries**:
  - Every target path is validated against explicit `--workspace` allowlist roots (path traversal
    and out-of-workspace directories are rejected).
  - Tool responses omit raw source diffs, host absolute paths, and personal author email addresses.

## Quick Setup with `gca install-agent`

Preview the configuration snippet first (default `--dry-run`, no files modified):

```powershell
gca install-agent --target antigravity --workspace ./my-portfolio
gca install-agent --target codex --workspace ./my-portfolio
gca install-agent --target claude --workspace ./my-portfolio
gca install-agent --target cursor --workspace ./my-portfolio
```

Apply directly to the client configuration file (existing configs are automatically backed up and
merged idempotently):

```powershell
gca install-agent --target antigravity --workspace ./my-portfolio --apply
```

If you run GCA via `uvx` or a custom binary path, pass `--command` (passing `--command uvx`
automatically expands args to `["--from", "git-contribution-analyzer", "gca", "serve", "--mcp", ...]`):

```bash
gca install-agent --target cursor --workspace ./my-portfolio --command uvx --apply
```

## Exposed 13 Read-Only Tools (Single Repo & Portfolio)

All tools emit MCP `2025-03-26` read-only `annotations` (`readOnlyHint: true`,
`destructiveHint: false`, `idempotentHint: true`, `openWorldHint: false`), accept either a single
Git repository or a portfolio directory (defaulting to the first configured `--workspace` root), and
infer `person` automatically from local `git config user.email` or a unique portfolio identity when
omitted:

| Tool | Purpose | Key Inputs |
|---|---|---|
| `gca_workspace_overview` | Auto-detect single repository or portfolio status (no host paths) | `targetDir?` |
| `gca_portfolio_status` | Inspect portfolio or single-repo index health and persisted runs | `portfolioDir?`, `targetDir?` |
| `gca_portfolio_summary` | Deterministic summary (emails redacted, delivered vs authored-only) | `portfolioDir?`, `targetDir?`, `person?`, `since?`, `until?` |
| `gca_get_evidence` | Search persisted `EV-xxx` / `<repoKey>:EV-xxx` evidence metadata (no diffs) | `targetDir?`, `evidenceId?`, `query?`, `limit?` |
| `gca_generate_recap` | Daily/weekly/monthly/quarterly recap (`today`, `yesterday`, `7d`, `week`, `month`, `quarter`) | `targetDir?`, `person?`, `window?`, `since?`, `until?`, `language?` |
| `gca_generate_portfolio_resume` | Evidence-backed resume for portfolio or single repo under claim ceilings | `portfolioDir?`, `targetDir?`, `person?`, `targetRole?`, `language?`, `style?` |
| `gca_verify_citations` | Offline check for portfolio (`<repoKey>:EV-xxx`) or single-repo (`EV-xxx`) citations | `portfolioDir?`, `targetDir?`, `markdownText`, `runId?` |
| `gca_audit_claims` | Line-by-line anti-hallucination audit of resume/weekly drafts against Git delivery & `outcomes.yml` | `portfolioDir?`, `targetDir?`, `markdownText`, `person?`, `language?` |
| `gca_list_outcomes` | Read-only listing of verified `outcomes.yml` (`OUT-xxx`) entries without host paths | `portfolioDir?`, `targetDir?` |
| `gca_generate_brag` | Evidence-backed annual/quarterly Brag Document combining landed Git work & `outcomes.yml` | `portfolioDir?`, `targetDir?`, `person?`, `year?`, `quarter?`, `since?`, `until?`, `language?` |
| `gca_generate_wrapped` | Shareable anti-vanity Engineering Wrapped (`public`/`strict` privacy, optional inline SVG) | `portfolioDir?`, `targetDir?`, `person?`, `year?`, `quarter?`, `privacy?`, `theme?`, `includeSvg?`, `language?` |
| `gca_generate_spotlight` | Transparent, unranked Open-Source Release Spotlight across two tags (optional inline SVG) | `targetDir?`, `sinceTag?`, `untilTag?`, `since?`, `until?`, `branch?`, `maxHighlights?`, `theme?`, `includeSvg?`, `language?` |
| `gca_get_insights` | Observation-only collaboration trailers (`Co-authored-by`/AI) and module Bus Factor / Knowledge Silos | `targetDir?`, `since?`, `until?`, `maxModules?`, `language?` |

## Built-In MCP Prompts & Read-Only Resources (`0.8.0`)

- **Prompts (`prompts/list`, `prompts/get`)**:
  - `standup-recap`: Daily standup summary separating landed vs unmerged work.
  - `weekly-report`: 7-day engineering recap with evidence IDs and `outcomes.yml` suggestions.
  - `brag-doc`: Quarterly/annual Brag Document workflow grounded in deterministic evidence.
  - `audit-resume-claims`: Audit resume or review drafts via `gca_verify_citations`.
- **Resources (`resources/list`, `resources/read`)**:
  - `gca://workspace/overview`: Sanitized JSON inventory of allowlisted workspaces (no host paths).
  - `gca://workspace/outcomes-template`: Schema-compliant `outcomes.yml` template with `evidenceIds` & `tags`.

## Manual Client Configuration

### Antigravity / Claude Code / Cursor (JSON)

```json
{
  "mcpServers": {
    "gca": {
      "command": "gca",
      "args": ["serve", "--mcp", "--workspace", "./my-portfolio"]
    }
  }
}
```

### OpenAI Codex (TOML)

```toml
[mcp_servers.gca]
command = "gca"
args = ["serve", "--mcp", "--workspace", "./my-portfolio"]
```

## PyPI Trusted Publishing (Maintainer Note)

For tag-triggered PyPI releases via `.github/workflows/release.yml`:

1. Configure a PyPI Trusted Publisher for `PANZERLEADER/git-contribution-analyzer` pointing to
   workflow `release.yml` and GitHub environment `pypi`.
2. In GitHub Repository Settings -> Variables, set `ENABLE_PYPI_PUBLISH=true`.
3. Push a signed `v*` tag; `publish-pypi` runs after three-platform standalone artifacts and GitHub
   Release creation succeed.
