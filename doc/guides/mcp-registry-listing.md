# MCP Registry & Directory Listing Metadata (GCA 0.8.0)

This file provides copy-ready metadata for submitting GCA's zero-extra-dependency read-only MCP 2.0
server to MCP registries and community directories (Smithery, Glama, mcp.so, Awesome MCP Servers,
and `modelcontextprotocol/servers` community listings).

## Summary Fields

- **Name**: `git-contribution-analyzer` (Display: `Git Contribution Analyzer (GCA)`)
- **Tagline**: Local-first, read-only deterministic Git evidence & anti-hallucination MCP server
  for daily recaps, Brag Documents, and evidence-backed resumes.
- **Transport**: `stdio` (newline-delimited JSON-RPC 2.0, pure Python 3.12+ standard library)
- **Protocol Versions**: `2025-03-26`, `2024-11-05`
- **Capabilities**: 7 read-only tools, 4 built-in prompts, 2 sanitized resources
- **Security Model**: Explicit `--workspace` allowlist path sandbox, read-only queries, zero source
  code diffs, author emails and host absolute paths redacted.
- **License**: Apache-2.0
- **Repository**: `https://github.com/PANZERLEADER/git-contribution-analyzer`
- **Live Demo**: `https://panzerleader.github.io/git-contribution-analyzer/`

## Standard `server.json` Snippet

```json
{
  "name": "io.github.panzerleader/git-contribution-analyzer",
  "description": "Local-first, read-only Git contribution evidence & anti-hallucination MCP server for recaps, Brag Documents, and resumes.",
  "version": "0.8.0",
  "repository": {
    "url": "https://github.com/PANZERLEADER/git-contribution-analyzer",
    "source": "github"
  },
  "packages": [
    {
      "registryType": "pypi",
      "identifier": "git-contribution-analyzer",
      "version": "0.8.0",
      "transport": {
        "type": "stdio"
      },
      "runtimeHint": "uvx",
      "packageArguments": [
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

```powershell
gca install-agent --target antigravity --workspace . --apply
gca install-agent --target claude --workspace . --apply
gca install-agent --target codex --workspace . --apply
gca install-agent --target cursor --workspace . --apply
```
