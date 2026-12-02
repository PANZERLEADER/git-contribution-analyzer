# GCA Data Model

[简体中文](../zh-CN/data-model.md)

## Workspace

Each analyzed repository owns a `.gca/` workspace:

```text
.gca/
  config.yml
  meta.json
  index.sqlite
  locks/
```

The database is rebuildable from Git except for manual identity confirmation, persisted runs,
verified external inputs and LLM audit/cache records. Back up `index.sqlite` before downgrading.

## Git Index Tables

| Table | Purpose |
|---|---|
| `repositories` | Repository root, Git directory and default branch |
| `refs` | Observed branches/tags and active state |
| `commits` | Author, timestamps, message, patch/revert metadata and diff totals |
| `commit_parents` | Ordered parent relationships, including merges |
| `file_changes` | Per-commit paths, change type, binary flag and effective line counts |
| `commit_delivery` | `AUTHORED_ONLY`, `LANDED`, `RELEASED` and `REVERTED` evidence |
| `persons` | Canonical repository-scoped identities |
| `identity_aliases` | Exact-email, mailmap and manual alias evidence |
| `identity_merge_events` | Reversible Person merge snapshots and alias movements |

Identity aliases are not fuzzily merged. A Person must be explicitly confirmed before resume
generation. Reversible merges retain inactive source Persons with a redirect to the active target;
historical run JSON remains immutable.

## Analysis Tables

| Table | Purpose |
|---|---|
| `analysis_runs` | Versioned `ANALYSIS`, `WORK_ASSESSMENT`, `WORK_ASSESSMENT_SERIES` or `RESUME` run and result JSON |
| `contribution_items` | Stable grouped work items for analysis runs |
| `evidence` | Commit/path/metric references used by claims |
| `capability_assessments` | Evidence-backed technical capability signals |
| `llm_invocations` | Provider/model/prompt/schema/status audit without API keys |
| `llm_cache` | Validated structured provider responses keyed by request hash |

Work assessment and resume results are persisted in `analysis_runs.result_json`. They remain
replayable even if later rule versions change.

New person and project analysis reports may include the backward-compatible `structuralSignals`
field. It records its rule version, analyzed scope counts, repeated co-change pairs, hotspots,
supporting commit hashes and interpretation limits. Older persisted v1 reports remain valid when
the field is absent.

## Structural Baseline Tables

| Table | Purpose |
|---|---|
| `structural_commit_facts` | Eligible indexed commit metadata and fact-rule version |
| `structural_file_occurrences` | Every nonzero eligible file occurrence by commit |
| `structural_edge_occurrences` | Legacy optional file-pair occurrence table retained for backward-compatible migrations; left unmaterialized by default since pair couplings are computed on demand from `structural_file_occurrences` to keep SQLite compact |
| `structural_baselines` | Immutable repository/branch/scope/cutoff baseline identity and state |
| `structural_file_counts` | Lifetime and recent file counts for one baseline |
| `structural_edge_counts` | Lifetime and recent pair counts for one baseline |
| `structural_materializations` | Versioned hotspot/coupling JSON and content hash |

Occurrences are rebuildable local observations and are intentionally retained below display
thresholds. `COMPLETED` baselines are consumable; incomplete states are diagnostic only. Prune
removes rebuildable baseline aggregates, not Git facts or historical analysis runs.

## Migrations

- `0001_initial`: repository and initial run state.
- `0002_git_index`: refs, commits, file changes, delivery and identities.
- `0003_analysis`: contribution items, Evidence and capability results.
- `0004_llm_audit`: invocation audit and response cache.
- `0005_run_types`: explicit run type and optional parent run.
- `0006_identity_merges`: reversible Person merge events and redirects.
- `0007_structural_baselines`: structural facts, occurrences, baselines and materializations.

Upgrade is automatic during workspace open. Downgrade is a maintenance operation and must use a
database backup. Migration and repository lifecycle paths are covered by integration tests.

## Brag Document Schema And Outcomes Ledger (`0.8.0`)

- **Brag Document Contract (`schemas/brag/v1.json`)**: Versioned JSON contract covering both
  single-repository (`BRAG_DOCUMENT`) and multi-repository (`PORTFOLIO_BRAG_DOCUMENT`) annual or
  quarterly impact documents (`ruleVersion: "brag-rules-v1"`). Raw author emails and comparative
  team rankings are intentionally excluded.
- **Outcomes Ledger (`.gca/outcomes.yml` & `.gca-portfolio/outcomes.yml`)**: Backward-compatible
  extension of verified outcomes YAML adding optional `evidenceIds` (`EV-xxx` or
  `<repoKey>:EV-xxx`) and `tags` fields, written atomically under workspace file locks via
  `gca outcome add|list|remove` and auto-discovered by `gca brag`, `gca wrapped`, and `gca resume`.
- **Engineering Wrapped (`schemas/wrapped/v1.json`)**: Versioned JSON contract for shareable
  single-repository (`WRAPPED`) and cross-repository (`PORTFOLIO_WRAPPED`) annual/quarterly
  engineering cards (`ruleVersion: "wrapped-rules-v1"`). Enforces `public` and `strict` privacy
  redaction modes inside the domain layer, separates `LANDED`/`RELEASED` from `AUTHORED_ONLY` and
  `REVERTED`, and renders to zero-CDN `1200x630` SVG cards, interactive HTML, and Markdown.
- **Release Engineering Spotlight (`schemas/spotlight/v1.json`)**: Versioned JSON contract for
  open-source release summaries (`RELEASE_SPOTLIGHT`, `ruleVersion: "spotlight-rules-v1"`).
  Resolves release tag ranges (`--since-tag`/`--until-tag` or latest two tags), aggregates
  evidence-backed highlights and area breakdown, and sorts contributor acknowledgments
  alphabetically without individual scores, emails, or leaderboards.
- **Anti-Hallucination Claim Audit (`schemas/audit/v1.json`)**: Versioned JSON contract for
  line-by-line draft verification (`CLAIM_AUDIT`, `ruleVersion: "claim-audit-rules-v1"`). Checks
  resume, Brag Document, or weekly update drafts against single-repo or portfolio Git delivery
  statuses (`LANDED`/`RELEASED` vs `AUTHORED_ONLY`/`REVERTED`), `EV-xxx`/`<repoKey>:EV-xxx`
  citations, `outcomes.yml` verified metrics, and leadership (`LED`) ceilings.
