# MCP Registry & Directory Listing Metadata (GCA 1.2.0)

This file provides copy-ready metadata for submitting GCA's zero-extra-dependency read-only MCP 2.0
server to MCP registries and community directories (Official MCP Registry, Smithery, Glama, mcp.so,
Awesome MCP Servers, and `modelcontextprotocol/servers` community listings).

## Summary Fields

- **Name**: `git-contribution-analyzer` (Display: `Git Contribution Analyzer (GCA)`)
- **Tagline**: Local-first, read-only deterministic Git evidence & anti-hallucination MCP server
  for daily recaps, anti-vanity Wrapped cards, Brag Documents, engineering insights, and resumes.
- **Transport**: `stdio` (newline-delimited JSON-RPC 2.0, pure Python 3.12+ standard library)
- **Protocol Versions**: `2025-03-26`, `2024-11-05`
- **Capabilities**: 13 read-only tools with MCP `2025-03-26` `annotations` (`readOnlyHint: true`, including `gca_audit_claims`, `gca_list_outcomes`, `gca_generate_brag`, `gca_generate_wrapped`, `gca_generate_spotlight`, and `gca_get_insights`), 4 built-in prompts, 2 sanitized resources
- **Security Model**: Explicit `--workspace` allowlist path sandbox, read-only queries, zero source
  code diffs, author emails and host absolute paths redacted.
- **License**: Apache-2.0
- **Repository**: `https://github.com/PANZERLEADER/git-contribution-analyzer`
- **Live Demo**: `https://panzerleader.github.io/git-contribution-analyzer/`

## Standard `server.json` Snippet

```json
{
  "name": "io.github.panzerleader/git-contribution-analyzer",
  "description": "Developer-owned, local-first read-only Git evidence & anti-hallucination MCP 2.0 server for recaps, claim audits, Wrapped cards, Brag Documents, and resumes.",
  "version": "1.2.0",
  "repository": {
    "url": "https://github.com/PANZERLEADER/git-contribution-analyzer",
    "source": "github"
  },
  "packages": [
    {
      "registryType": "pypi",
      "identifier": "git-contribution-analyzer",
      "version": "1.2.0",
      "transport": {
        "type": "stdio"
      },
      "runtimeHint": "uvx",
      "packageArguments": [
        { "type": "positional", "value": "--from" },
        { "type": "positional", "value": "git-contribution-analyzer" },
        { "type": "positional", "value": "gca" },
        { "type": "positional", "value": "serve" },
        { "type": "positional", "value": "--mcp" },
        { "type": "named", "name": "--workspace", "value": "." }
      ]
    }
  ]
}
```

## One-Line Client Install Commands

```bash
gca install-agent --target antigravity --workspace . --apply
gca install-agent --target claude --workspace . --apply
gca install-agent --target codex --workspace . --apply
gca install-agent --target cursor --workspace . --apply
gca install-agent --target vscode --workspace . --apply
gca install-agent --target windsurf --workspace . --apply
gca install-agent --target cline --workspace . --apply
gca install-agent --target zed --workspace . --apply
gca install-agent --target gemini-cli --workspace . --apply
```

## Directory Submission Checklist

1. **Official MCP Registry**: Submit `server.json` via `mcp-publisher` after PyPI `1.0.0` is live.
2. **Smithery / Glama / mcp.so**: Submit repository URL + `uvx --from git-contribution-analyzer gca serve --mcp --workspace .` command.
3. **Awesome MCP Servers**: PR under Developer Tools / Version Control with zero-dependency & read-only sandbox highlights.
4. **GitHub Marketplace**: Publish root `action.yml` ("GCA Release Engineering Spotlight") when drafting the `v1.0.0` GitHub Release (and maintain floating `v1` tag).
