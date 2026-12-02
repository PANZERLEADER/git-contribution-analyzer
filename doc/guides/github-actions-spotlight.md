# Open-Source Release & Contributor Spotlight with GitHub Actions

[简体中文](../zh-CN/github-actions-spotlight.md)

Open-source maintainers can use GCA's turnkey **GitHub Composite Action (`action.yml`)** or the
`gca spotlight` CLI to publish **auditable release engineering summaries**, **1200×630 SVG
release cards**, and **offline interactive HTML reports** — without ranking contributors or
treating raw commit/LOC counts as individual scores.

## Principles

- **Transparency, not surveillance**: Summarize delivered milestones (`LANDED` / `RELEASED`),
  touched modules, and deterministic `EV-xxx` evidence links; sort contributor acknowledgments
  alphabetically with zero rankings or leaderboards.
- **Offline & zero-CDN**: Generated HTML and SVG artifacts contain zero external scripts, fonts,
  or trackers and can be attached directly to GitHub Releases or GitHub Pages.
- **Privacy-safe**: Author emails and host paths are omitted by default.

## Quick Start: Turnkey Composite Action

Add the following workflow to `.github/workflows/release-spotlight.yml`:

```yaml
name: Release Engineering Spotlight

on:
  release:
    types: [published]
  workflow_dispatch:

permissions:
  contents: write  # Use 'read' if attach-to-release is false

jobs:
  spotlight:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: Generate Release Engineering Spotlight
        id: spotlight
        uses: PANZERLEADER/git-contribution-analyzer@main
        with:
          language: en-US
          theme: dark
          write-step-summary: "true"
          attach-to-release: "true"
      - name: Upload Spotlight artifacts
        uses: actions/upload-artifact@v4
        with:
          name: release-spotlight
          path: dist/release-spotlight
```

When `--since-tag` and `--until-tag` are omitted, `gca spotlight` automatically detects the
latest two release tags (`prev_tag..latest_tag`). On a release event with
`attach-to-release: "true"`, the action also uploads `spotlight.html` and `spotlight.svg`
directly to the GitHub Release assets and writes the Markdown summary to `$GITHUB_STEP_SUMMARY`.

## Running Locally via CLI

```bash
# Auto-detect the latest two release tags and preview Markdown
gca spotlight .

# Specify explicit release tags and export all shareable formats
gca spotlight . --since-tag v0.8.0 --until-tag v0.8.1 --format svg --output spotlight.svg
gca spotlight . --since-tag v0.8.0 --until-tag v0.8.1 --format html --open
```

## Action Inputs & Outputs

| Input | Default | Description |
|---|---|---|
| `repository-path` | `.` | Checked-out Git repository path (`fetch-depth: 0` required) |
| `since-tag` / `until-tag` | auto | Explicit tag range (auto-detects latest two tags when omitted) |
| `since` / `until` | `""` | Optional ISO time range (mutually exclusive with tags) |
| `max-highlights` | `12` | Maximum engineering highlights shown |
| `language` | `en-US` | `en-US` or `zh-CN` |
| `theme` | `dark` | SVG card theme: `dark` or `light` |
| `output-dir` | `dist/release-spotlight` | Directory for `spotlight.{md,html,svg,json}` |
| `write-step-summary` | `"true"` | Append Markdown summary to `$GITHUB_STEP_SUMMARY` |
| `attach-to-release` | `"false"` | Upload `spotlight.html` and `spotlight.svg` to the GitHub Release |
