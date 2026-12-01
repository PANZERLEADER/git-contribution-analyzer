# Open-Source Release & Contributor Spotlight with GitHub Actions

[简体中文](../zh-CN/github-actions-spotlight.md)

Open-source maintainers can use GCA inside GitHub Actions to publish **auditable release
engineering summaries** or **quarterly contributor spotlight pages** as offline single-file HTML
reports — without ranking contributors or treating raw commit/LOC counts as individual scores.

## Principles

- **Transparency, not surveillance**: Publish repository-level delivery summaries and evidence
  links (`EV-xxx`) to celebrate delivered milestones, never employee performance rankings.
- **Offline & zero-CDN**: Generated HTML reports contain zero external scripts or trackers and can
  be attached directly to GitHub Releases or GitHub Pages.
- **Privacy-safe**: Author emails are omitted by default.

## Example Workflow: Release Engineering Spotlight

```yaml
name: Release Engineering Spotlight

on:
  release:
    types: [published]

permissions:
  contents: read

jobs:
  spotlight:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install GCA
        run: python -m pip install git-contribution-analyzer
      - name: Index repository and generate offline HTML summary
        run: |
          gca init .
          gca analyze . --all --no-llm --json > /dev/null
          gca report . --run latest --format html --output release-spotlight.html
      - name: Upload HTML Spotlight artifact
        uses: actions/upload-artifact@v4
        with:
          name: release-spotlight-html
          path: release-spotlight.html
```

Maintainers can link the generated `release-spotlight.html` from release notes or publish it to
GitHub Pages alongside project documentation.
