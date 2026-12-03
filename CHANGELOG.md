# Changelog

## Unreleased

## 1.2.0 - 2026-12-03

- Complete deterministic observation-only engineering insights with **short-term code churn &
  delivery stability (`churn-signals-v1`)** and versioned `schemas/insights/v2.json` (preserving
  `schemas/insights/v1.json` backward compatibility): computes 14-day path rework ratios, stable
  delivery ratios, and hot churn paths directly from existing SQLite indexes with zero migrations.
- Complete the built-in LLM Provider suite (8 providers) by adding native **Google Gemini**
  (`gemini` REST API passing keys strictly via `x-goog-api-key` headers) and isolated
  **`gemini-cli`** command provider.
- Add optional pure-stdlib **local loopback Streamable HTTP transport** for the read-only MCP 2.0
  server (`gca serve --mcp --transport http --host 127.0.0.1 --port 8765`), enforcing loopback-only
  binds (`127.0.0.1`/`localhost`/`::1`) and sharing the same workspace sandbox and 13 annotated
  read-only tools.
- Close the daily workflow loop with **batch outcome management & offline Forge snapshot import**
  (`gca outcome init`, `gca outcome import` for Markdown/YAML, and `gca outcome import-forge` for
  locally exported GitHub/GitLab PR Review & Release JSON with zero network calls) plus
  deterministic **Claim Audit compliant revision suggestions** (`gca audit --suggest` and MCP
  `gca_audit_claims(includeSuggestions=true)`, preserving `schemas/audit/v1.json` compatibility).
- Finish core codebase modularization across the remaining largest modules (`GuiController`,
  `cli/experience_commands.py`, `cli/app.py`, `sqlite/structural_baseline.py`, and
  `adapters/mcp/tools.py`), eliminating all 1,000+ line monoliths while maintaining 100% public API
  and CLI compatibility.

## 1.1.0 - 2026-12-03

- Harden `NativeGitHistory` against heterogeneous real-world repositories: safely skip non-commit
  tags (`blob`/`tree`) with transparent warnings instead of aborting indexing, discover refs across
  all custom remotes (`refs/remotes/`), and detect shallow clones (`git rev-parse --is-shallow-repository`)
  in `gca doctor`, `gca status`, `gca index`/`sync`, and insights gaps.
- Upgrade the zero-dependency read-only MCP 2.0 server to **13 tools** with standard MCP
  `2025-03-26` tool `annotations` (`readOnlyHint: true`, `destructiveHint: false`,
  `idempotentHint: true`, `openWorldHint: false`) on every tool, adding `gca_get_insights`.
- Expand `gca install-agent` from 4 to **9 AI Coding Agent clients**: `antigravity`, `codex`,
  `claude`, `cursor`, `vscode`, `windsurf`, `cline`, `zed`, and `gemini-cli`, and automate floating
  `v1` GitHub Action tag synchronization in `.github/workflows/release.yml`.
- Modularize five oversized core files with 100% backward-compatible public facades: split
  `adapters/reporting/html_report.py` into `adapters/reporting/html/`, `adapters/mcp/tools.py`
  with `sandbox.py` + `sanitizers.py`, `cli/app.py` with `cli/experience_commands.py`,
  `adapters/gui/controller.py` with `controller_helpers.py` + `i18n.py`, and `gui/qml/Main.qml`
  into `gui/qml/pages/*.qml`.
- Bring **Multi-Repository Portfolio Workbench** and **native Simplified Chinese (`zh-CN`) /
  English (`en-US`) live UI language switching** to `gca-gui` via `PortfolioPage.qml`,
  `GuiController`, and `SettingsPage.qml`.
- Add zero-migration, observation-only **Collaboration & Ownership Insights** (`gca insights`,
  `gca_get_insights`, and `schemas/insights/v1.json`): deterministic `Co-authored-by` /
  `Assisted-by` / AI coding agent attribution (`collaboration-signals-v1`) and module-level Bus
  Factor / Knowledge Silos (`ownership-signals-v1`), strictly decoupled from workload, difficulty,
  ranking, resume caps, and raw emails (`observationOnly: true`, `automaticDifficultyPromotion: false`).

## 1.0.0 - 2026-12-03

- Graduate Git Contribution Analyzer to **1.0.0 (`Development Status :: 5 - Production/Stable`)**
  with formal `1.x` stability guarantees across CLI commands/exit codes, all 30 versioned JSON
  Schemas, additive SQLite migrations, 12-tool read-only MCP 2.0, and the root GitHub Action.
- Add root `glama.json` metadata and Glama MCP score badges to bilingual READMEs.
- Remove the obsolete `pydriller` runtime dependency (and 6 transitive packages: `gitpython`,
  `gitdb`, `smmap`, `lizard`, `pytz`, `types-pytz`) after replacing per-commit PyDriller blob
  loading on the hot indexing path with batched native `git log --raw --numstat -M -z` (also fixing
  false-positive `is_binary` detection on text files while preserving missing `160000` Gitlink
  handling), batched `git check-mailmap --stdin`, streamed `git patch-id --stable`, and single-pass
  DAG traversal for `first_release_tags`.
- Optimize SQLite write throughput and disk footprint: batch inserts with WAL-safe pragmas, skip
  unqueried quadratic `structural_edge_occurrences` row materialization while preserving
  `structural_commit_facts.edge_count` and full schema compatibility, and compact SQLite
  (`VACUUM` + `wal_checkpoint(TRUNCATE)`) on full rebuilds (`gca index`).
- Expand the zero-dependency read-only MCP 2.0 server from 8 to **12 tools** by adding
  `gca_list_outcomes`, `gca_generate_brag`, `gca_generate_wrapped`, and `gca_generate_spotlight`
  with full path/email redaction and single-repo/portfolio auto-detection.
- Bring `gca-gui` to full `1.0.0` feature parity via `GuiApplicationFacade`, `GuiController`, and
  `Main.qml`: add dedicated **Claim Audit** and **Wrapped & Spotlight** pages supporting
  SVG/HTML export and one-click local preview.
- Generate complete, deterministic Homebrew Formula runtime dependency `resource` blocks via
  `scripts/render_homebrew_formula.py`, refresh stale version references across installation
  guides, MCP registry docs, READMEs, `action.yml`, and SVG overview cards, and guard manifest/doc
  version parity in `tests/e2e/test_release_readiness.py`.

## 0.9.1 - 2026-12-02

- Shorten root `action.yml` `description` under 125 characters so the **GCA Release Engineering
  Spotlight** Composite Action passes GitHub Marketplace validation out of the box, and guard this
  constraint in `tests/integration/test_wrapped_and_spotlight_cli.py`.
- Fill verified `0.9.0` benchmark data into `doc/guides/launch-articles-0.9.0.md` and sync
  `packaging/mcp/server.json` and `integrations/claude-plugin/` version metadata to `0.9.1`.

## 0.9.0 - 2026-12-02

- Add shareable, anti-vanity Engineering Wrapped reports (`gca wrapped` and
  `gca portfolio wrapped`) backed by `schemas/wrapped/v1.json` (`wrapped-rules-v1`), separating
  `LANDED`/`RELEASED` from excluded `AUTHORED_ONLY` and `REVERTED` commits, supporting
  `--privacy public|strict` (strict mode anonymizes repo names and hides titles, raw evidence IDs,
  and outcome text for private repositories), and rendering zero-CDN `1200x630` SVG cards
  (`--theme dark|light`), interactive HTML, and Markdown.
- Add transparent, unranked Open-Source Release Engineering Spotlight (`gca spotlight`) backed by
  `schemas/spotlight/v1.json` (`spotlight-rules-v1`) with automatic latest-two-tag detection
  (`--since-tag`/`--until-tag` or date bounds), evidence-backed milestones, and alphabetical
  contributor acknowledgments (zero rankings, scores, or emails).
- Ship a turnkey root GitHub Composite Action (`action.yml`) with SHA-pinned `actions/setup-python`
  that generates `spotlight.{md,html,svg,json}`, writes `$GITHUB_STEP_SUMMARY`, and optionally
  attaches offline HTML/SVG artifacts to GitHub Releases.
- Upgrade `scripts/build_public_demo.py` to publish Wrapped (Public & Strict SVG/HTML) and
  Release Spotlight pages to the GitHub Pages Live Demo Gallery with privacy verification.
- Add line-by-line Anti-Hallucination Claim Audit (`gca audit --file <draft.md>|--text <claim>`,
  `schemas/audit/v1.json`, `claim-audit-rules-v1`) and read-only MCP 2.0 tool `gca_audit_claims`
  (8 read-only tools total), catching unmerged/reverted evidence (`AUTHORED_ONLY`/`REVERTED`),
  unverified metrics without `outcomes.yml`, leadership (`LED`) overclaims, and broken/bare EV IDs
  across single repositories and portfolios.
- Ship native AI Coding Agent plugin & distribution manifests: Official MCP Registry
  `packaging/mcp/server.json`, Claude Code plugin (`integrations/claude-plugin/`), Cursor rule &
  MCP template (`integrations/cursor/`), cross-platform Agent Skill (`integrations/agent-skill/`),
  and Homebrew Formula template (`packaging/homebrew/`).
- Refocus bilingual READMEs around developer-owned verifiable Git memory (collapsing advanced
  team/structural CLI reference under expandable sections), add `doc/assets/claim-audit-demo.svg`,
  upgrade `scripts/build_public_demo.py` with `claim-audit-demo.html`, and add the reproducible
  offline benchmark `scripts/benchmark_anti_hallucination.py` (5/5 traps deterministically blocked).

## 0.8.1 - 2026-12-02

- Add the `git-contribution-analyzer` console script alias in `pyproject.toml` alongside `gca`,
  update the GitHub Pages Live Demo hero command to
  `uvx --from git-contribution-analyzer gca recap --open`, and sync demo banners with `__version__`.
- Fix `gca install-agent --command uvx` so generated JSON and TOML MCP configs automatically expand
  args to `["--from", "git-contribution-analyzer", "gca", "serve", "--mcp", ...]`.
- Auto-detect default output language from `GCA_LANGUAGE`, POSIX locale variables, or host system
  locale (`zh-CN` on Chinese locales, `en-US` elsewhere) when `--language` is omitted across CLI
  and MCP tools/prompts.
- Rename macOS `macos-latest` standalone release artifacts from `x86_64` to `arm64`
  (`gca-macos-arm64`, `gca-gui-macos-arm64.app.zip`) and document macOS Gatekeeper guidance.
- Add PyPI/CI/Python/License badges and cross-platform `bash` Quick Start blocks to bilingual
  READMEs, and refresh stale `0.7.0` mentions across guides and the Chinese documentation index.

## 0.8.0 - 2026-12-02

- Add 10-second zero-friction `gca recap --open` workflow with read-only local `git config`
  identity detection (`--me`), automatic `.gca/` initialization & incremental sync (`--auto-sync` /
  `--no-auto-sync`), and browser HTML launch (`--open`); enrich `pyproject.toml` with PyPI URLs,
  keywords, and `4 - Beta` classifier.
- Upgrade the pure-stdlib read-only MCP server to MCP 2.0: add `prompts/list`, `prompts/get`,
  `resources/list`, and `resources/read`, add `gca_workspace_overview` (7 tools total), unify all
  tools to support both single repositories and multi-repo portfolios with optional `person`
  fallback, and ship 4 built-in prompts and 2 sanitized resources.
- Add personal Brag Document & Verified Outcomes ledger (`gca outcome add|list|remove`, `gca brag`,
  `gca portfolio brag`, versioned `schemas/brag/v1.json`, bilingual Markdown & interactive HTML
  views), backward-compatible `evidenceIds`/`tags` in `outcomes.yml`, and automatic default
  outcomes discovery in `gca resume` and `gca portfolio resume`.
- Align `gca-gui` with Recap & Brag generation, Outcomes ledger management, and interactive HTML
  export/open through `GuiApplicationFacade` while keeping `domain`, `application`, and CLI
  standalone artifacts strictly Qt-free.
- Add `.github/workflows/pages.yml` for GitHub Pages Live Demo deployment, upgrade
  `scripts/build_public_demo.py` with Brag Document and anti-hallucination comparison pages, add
  offline SVG visual cards (`doc/assets/`), open-source Spotlight Actions guide, and MCP Registry
  listing metadata.

## 0.7.0 - 2026-12-01

- Add daily, weekly, monthly, and quarterly recap workflows (`gca recap` and `gca portfolio recap`)
  backed by `schemas/recap/v1.json`, local-calendar shortcut windows (`today`/`yesterday`/`1d`/
  `7d`/`14d`/`30d`/`week`/`month`/`quarter`), previous-period deltas, separated `AUTHORED_ONLY`
  follow-ups, and copy-ready `verified-outcomes.yml` templates.
- Add zero-CDN self-contained interactive HTML report exports (`--format html`) across `gca report`,
  `gca recap`, and `gca portfolio assess|resume|recap` with theme toggle, SVG charts, search/group
  filters, clickable `EV-xxx` / `<repoKey>:EV-xxx` evidence drawer, print styles, and strict XSS
  escaping.
- Add a pure-stdlib read-only MCP `stdio` server (`gca serve --mcp --workspace <dir>`) exposing 6
  workspace-allowlisted, privacy-redacted evidence tools and `gca install-agent` (`--dry-run` /
  `--apply`) for Antigravity, OpenAI Codex, Claude Code, and Cursor.
- Add OIDC `publish-pypi` workflow job (zero third-party actions via SHA-pinned GitHub actions and
  `uv publish --trusted-publishing always` under `environment: pypi`), `scripts/build_public_demo.py`
  sanitized offline demo generator, bilingual MCP guides, and upgraded README quick-start tables.

## 0.6.1 - 2026-12-01

- Fix `gca portfolio assess` `commitsByEmail` counting to include merge commits in the filtered
  commit set so per-email totals reconcile exactly with `totals.commits`.
- Add `--concurrency` parallel synchronization and `--verbose` stderr per-repository progress
  reporting to `gca portfolio sync` with deterministic manifest-ordered results.
- Refresh transitive dependencies in `uv.lock` so standalone CLI and GUI artifacts ship with the
  latest security fixes and zero open Dependabot alerts.

## 0.6.0 - 2026-12-01

- Add native multi-repository portfolio workflow (`gca portfolio init|status|sync|assess|resume|verify`)
  backed by declarative `portfolio.yml` manifests and isolated `.gca-portfolio/` workspaces.
- Add versioned `schemas/portfolio-summary/v1.json` and `schemas/portfolio-resume/v1.json` contracts
  enforcing qualified `<repoKey>:EV-xxx` evidence namespaces, observation-only structural counts,
  and deterministic accounting verification.
- Add portfolio-level exact email/alias identity synchronization, Markdown summary and cross-project
  resume renderers, `GuiApplicationFacade` portfolio routing, and `scripts/benchmark_portfolio.py`.
- Add single-source multi-platform AI agent rules (`AGENTS.md`, thin bridges, `.agents/skills/`) and
  tighten release-readiness privacy and anti-drift checks.
- Consolidate Python dependency and GitHub Actions upgrades (`pytest 9`, `mypy 2`, `rich 15`,
  `portalocker 4`, `gitpython 3.2`, `actions/checkout v7`, `actions/setup-python v7`).

## 0.5.1 - 2026-07-17

- Apply additive SQLite migrations when `status`, `doctor`, `sync` or `index` opens an existing
  workspace, and refresh workspace tool-version metadata after a successful index.
- Preserve confirmed identities and active reversible identity merges across incremental sync and
  full index rebuilds.
- Build combined GitHub Release notes with explicit UTF-8 decoding and reject invalid replacement
  characters before publication.
- Use tag-pinned absolute English and Simplified Chinese links in release notes so links remain
  valid both in the repository and on GitHub Release pages.

## 0.5.0 - 2026-07-17

- Add observation-only historical structural baselines with strict cutoffs, lifetime/rolling/dual
  windows, hotspot percentiles, hub-aware coupling metrics and content-addressed identities.
- Persist structural commit/file/edge occurrences and immutable baseline caches in SQLite, with
  `structural status/rebuild/show/prune`, repository status/doctor diagnostics and GUI controls.
- Publish repository status as `status/v2` while preserving the original `status/v1` contract, and
  retain sanitized BUILDING/FAILED/CANCELLED/STALE structural diagnostics without exposing paths.
- Add the conservative `community-baseline-v1` workspace profile with complete cache fingerprinting,
  explicit hub filtering and automatic difficulty promotion fixed to `false`.
- Preserve `difficulty-rules-v1` and all assessment/ranking/resume behavior; human calibration and
  repository-disjoint holdout are required only before a future automatic promotion rule. No Forge
  API, Hercules runtime, project-health or AI-provenance dependency is introduced.
- Add a deterministic public-repository calibration package builder with 80-item stratified
  sampling, three time-strategy evidence views, independent Reviewer A/B sheets and adjudication
  templates while keeping holdout repositories untouched.
- Treat Gitlink/submodule changes as external binary context so repositories with valid missing
  submodule objects can be indexed without weakening ordinary Blob validation.

## 0.4.1 - 2026-07-15

- Keep CLI standalone artifacts free of PySide6, shiboken6 and QML resources when GUI build
  dependencies are installed in the same release environment.
- Verify the final CLI PyInstaller archive before release and fail if Qt runtime entries are found.
- Read the macOS GUI bundle version from project metadata instead of hard-coding it in the spec.

## 0.4.0 - 2026-07-15

- Add an optional PySide6/QML desktop application for Windows, Linux and macOS.
- Add background repository task scheduling, progress, cooperative cancellation and run recovery.
- Add GUI views for assessments, trends, identities, Evidence, historical comparisons and exports.
- Share system-time-zone boundary validation between the CLI and GUI application facade.
- Add GUI PyInstaller artifacts, smoke tests and third-party Qt notices.

## 0.3.0 - 2026-07-15

- Add calendar week/month/quarter assessment series with persisted child runs, workload and
  difficulty trends, period-over-period changes, and year-over-year changes when the matching
  prior-year period is present.
- Add authored, committed, merged, landed, and released assessment time bases derived from Git
  timestamps, first-parent integration points, and release tag creation times.
- Add `gca runs compare` for deterministic comparison of two historical work assessment runs.
- Reject reversed `--since`/`--until` boundaries, interpret offset-free inputs in the system time
  zone, preserve explicit offsets, and normalize indexed Git timestamps and SQLite query bindings
  to UTC. Existing workspaces should run `gca index` once after upgrading.

## 0.2.0 - 2026-07-15

- Add repeatable person selection, all-scope exclusions, reversible identity
  merge/unmerge events, deterministic workload/difficulty/delivery dense ranking, optional
  Decimal-based weighted composite scores, and persisted UTF-8 BOM CSV export.
- Add `work-assessment/v2` while preserving v1 JSON and Markdown replay compatibility.
- Default team assessment to active, confirmed `HUMAN` identities and record explicit exclusion
  reasons; keep ranking data out of LLM prompts and email out of CSV unless explicitly requested.
- Make `identities map` create reversible `ALIAS_MAP` events while preserving its CLI contract.
- Add Simplified Chinese documentation for installation, CLI usage, architecture, data model,
  assessment/resume methodology, privacy, LLM Providers, golden tests, and the 0.1.0 release.

## 0.1.0 - 2026-07-15

- Add a generated golden Git repository and complete analyze/assess/resume/run/report E2E lifecycle
  covering merge, authored-only work, duplicate patches, revert, migration, docs, generated files,
  binary files, lockfiles, release tags, and Unicode paths.
- Expand the Windows/Linux/macOS CI gate with core-layer coverage, package build, isolated wheel
  installation, repository lifecycle verification, and Git-history credential scanning.
- Add a three-platform PyInstaller and pipx release workflow with standalone artifact smoke tests.
- Make human and JSON CLI output safe on non-UTF-8 Windows stdout while preserving JSON Unicode
  semantics.
- Add architecture, data model, CLI, installation, methodology, privacy, golden dataset, release,
  performance, and security audit documentation for the 0.1.0 release candidate.

- Add immutable, content-addressed `EvidenceSnapshot` values shared by analysis, work assessment,
  and resume generation.
- Add explicit `ANALYSIS`, `WORK_ASSESSMENT`, and `RESUME` run types, optional parent lineage,
  and the additive `0005_run_types` migration.
- Add deterministic workload completion buckets, effective size bands, difficulty dimensions,
  Evidence references, confidence, and gaps without employee totals or rankings.
- Add `gca assess --person|--all`, independent assessment JSON/Markdown reports, and optional
  `assessment-explanation-v1` Provider output.
- Add `gca resume --person` with confirmed identity enforcement, conservative no-LLM templates,
  claim-strength ceilings, verified outcome YAML, and independent JSON/Markdown reports.
- Add independent `resume-v1` Prompt/Schema validation with Item/Evidence/outcome allowlists and
  rejection of unsupported result numbers or ownership claims.
- Mark legacy `semantic.resumeBullets` deprecated while preserving 1.x read compatibility.

- Establish the CLI-first project and workspace lifecycle.
- Add full and incremental Git indexing with refs, commits, parents, and file changes.
- Add deterministic identity normalization using exact email, `.mailmap`, and manual mappings.
- Add delivery classification for target-branch reachability, release tags, patch duplicates,
  and reverts.
- Batch Git metadata, patch ID, ref, reachability, and PyDriller operations for large repositories.
- Add deterministic no-LLM analysis with date, branch, release, scope, and delivery filters.
- Add issue/scope/module Contribution Item clustering with stable Evidence references.
- Add evidence-backed capability rules without employee scoring or unsupported outcome claims.
- Add persisted AnalysisRun state, replayable runs, and Markdown/JSON report rendering.
- Add versioned analysis and report JSON Schemas and the `0003_analysis` migration.
- Add a vendor-neutral `LlmProvider` SPI with Mock, OpenAI-compatible, Anthropic, and Ollama
  adapters.
- Add evidence-constrained semantic summaries, capability explanations, and resume candidates.
- Add timeout, authentication, rate-limit, server retry, and one-shot JSON repair contracts.
- Add `providers list/test`, environment-only secret resolution, and repository LLM settings.
- Add `0004_llm_audit`, deterministic request hashing, response caching, and invocation auditing.
- Add `COMPLETED`, `PARTIAL`, and failed Provider paths with stable exit code `6`.
- Add `codex-cli` and `claude-cli` Providers for reusing authenticated local coding CLIs or their
  configured non-official model gateways without repository access.
- Add deterministic `analyze --all --no-llm` project reports covering every indexed Git identity,
  with explicit warnings for identities that have not been confirmed.
- Add separate technical and business summaries to person and project reports, with business
  domains derived from commit scopes, issue keys, and conservative module clusters.
- Add isolated command execution, stdin prompts, structured CLI output, native Windows Codex
  discovery, tool/MCP disabling, timeout mapping, and configurable executable paths.
