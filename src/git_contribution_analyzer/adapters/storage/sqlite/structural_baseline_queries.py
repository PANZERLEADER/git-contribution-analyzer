from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select

from git_contribution_analyzer.adapters.storage.sqlite.database import create_database_engine
from git_contribution_analyzer.adapters.storage.sqlite.models import (
    repositories,
    structural_baselines,
    structural_commit_facts,
    structural_materializations,
)
from git_contribution_analyzer.domain.models.git_history import GitCommit
from git_contribution_analyzer.domain.models.structural_baseline import (
    StructuralBaseline,
)
from git_contribution_analyzer.domain.services.contribution_rules import is_generated_path
from git_contribution_analyzer.domain.services.structural_baseline import (
    STRUCTURAL_FACT_RULE_VERSION,
    STRUCTURAL_METRIC_RULE_VERSION,
    STRUCTURAL_THRESHOLD_VERSION,
)


class SqliteStructuralBaselineQueriesMixin:
    database_path: Path
    repository_root: str

    def _repository_id(self, connection: Any) -> str:
        raise NotImplementedError

    def find_completed(
        self,
        *,
        branch: str,
        scope: str | None,
        cutoff: datetime,
        baseline_commit: str | None,
        filter_fingerprint: str,
        time_strategy: str,
    ) -> dict[str, Any] | None:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = connection.execute(
                    select(repositories.c.id).where(
                        repositories.c.root_path == self.repository_root
                    )
                ).scalar_one()
                scope_filter = (
                    structural_baselines.c.scope.is_(None)
                    if scope is None
                    else structural_baselines.c.scope == scope
                )
                rows = connection.execute(
                    select(
                        structural_baselines.c.baseline_commit,
                        structural_materializations.c.result_json,
                    )
                    .join(
                        structural_materializations,
                        structural_materializations.c.baseline_id
                        == structural_baselines.c.id,
                    )
                    .where(
                        structural_baselines.c.repository_id == repository_id,
                        structural_baselines.c.status == "COMPLETED",
                        structural_baselines.c.branch == branch,
                        scope_filter,
                        structural_baselines.c.cutoff_at == cutoff.astimezone(UTC),
                        structural_baselines.c.filter_fingerprint == filter_fingerprint,
                        structural_baselines.c.time_strategy == time_strategy,
                        structural_baselines.c.fact_rule_version
                        == STRUCTURAL_FACT_RULE_VERSION,
                        structural_baselines.c.metric_rule_version
                        == STRUCTURAL_METRIC_RULE_VERSION,
                        structural_baselines.c.threshold_version
                        == STRUCTURAL_THRESHOLD_VERSION,
                    )
                    .order_by(structural_baselines.c.completed_at.desc())
                )
                for stored_baseline_commit, encoded in rows:
                    commit = (
                        str(stored_baseline_commit) if stored_baseline_commit else None
                    )
                    if commit == baseline_commit:
                        return dict(json.loads(str(encoded)))
                return None
        finally:
            engine.dispose()

    def show(self, baseline_id: str) -> dict[str, Any] | None:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = connection.execute(
                    select(repositories.c.id).where(
                        repositories.c.root_path == self.repository_root
                    )
                ).scalar_one()
                value = connection.execute(
                    select(structural_materializations.c.result_json)
                    .join(
                        structural_baselines,
                        structural_baselines.c.id == structural_materializations.c.baseline_id,
                    )
                    .where(
                        structural_baselines.c.repository_id == repository_id,
                        structural_materializations.c.baseline_id == baseline_id,
                    )
                ).scalar_one_or_none()
                return dict(json.loads(str(value))) if value else None
        finally:
            engine.dispose()

    def status(self) -> dict[str, Any]:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = connection.execute(
                    select(repositories.c.id).where(
                        repositories.c.root_path == self.repository_root
                    )
                ).scalar_one()
                count = int(
                    connection.execute(
                        select(func.count()).select_from(structural_baselines).where(
                            structural_baselines.c.repository_id == repository_id,
                            structural_baselines.c.status == "COMPLETED",
                        )
                    ).scalar_one()
                )
                latest = connection.execute(
                    select(structural_baselines.c.id)
                    .where(
                        structural_baselines.c.repository_id == repository_id,
                        structural_baselines.c.status == "COMPLETED",
                    )
                    .order_by(
                        structural_baselines.c.cutoff_at.desc(),
                        structural_baselines.c.created_at.desc(),
                    )
                    .limit(1)
                ).scalar_one_or_none()
                facts = int(
                    connection.execute(
                        select(func.count()).select_from(structural_commit_facts).where(
                            structural_commit_facts.c.repository_id == repository_id
                        )
                    ).scalar_one()
                )
                status_counts = {
                    status: int(
                        connection.execute(
                            select(func.count()).select_from(structural_baselines).where(
                                structural_baselines.c.repository_id == repository_id,
                                structural_baselines.c.status == status,
                            )
                        ).scalar_one()
                    )
                    for status in ("BUILDING", "FAILED", "CANCELLED", "STALE")
                }
                orphan = int(
                    connection.execute(
                        select(func.count())
                        .select_from(
                            structural_baselines.outerjoin(
                                structural_materializations,
                                structural_materializations.c.baseline_id
                                == structural_baselines.c.id,
                            )
                        )
                        .where(
                            structural_baselines.c.repository_id == repository_id,
                            structural_baselines.c.status == "COMPLETED",
                            structural_materializations.c.baseline_id.is_(None),
                        )
                    ).scalar_one()
                )
                latest_diagnostic = connection.execute(
                    select(structural_baselines.c.id)
                    .where(
                        structural_baselines.c.repository_id == repository_id,
                        structural_baselines.c.status.in_(
                            ("BUILDING", "FAILED", "CANCELLED", "STALE")
                        ),
                    )
                    .order_by(structural_baselines.c.created_at.desc())
                    .limit(1)
                ).scalar_one_or_none()
                return {
                    "baselineCount": count,
                    "latestBaselineId": str(latest) if latest else None,
                    "processedCommits": facts,
                    "factRuleVersion": STRUCTURAL_FACT_RULE_VERSION,
                    "unhealthyBaselines": (
                        status_counts["BUILDING"] + status_counts["FAILED"] + orphan
                    ),
                    "orphanBaselines": orphan,
                    "buildingBaselines": status_counts["BUILDING"],
                    "failedBaselines": status_counts["FAILED"],
                    "cancelledBaselines": status_counts["CANCELLED"],
                    "staleBaselines": status_counts["STALE"],
                    "latestDiagnosticId": (
                        str(latest_diagnostic) if latest_diagnostic else None
                    ),
                }
        finally:
            engine.dispose()

    def completed_baseline_refs(self) -> tuple[dict[str, str | None], ...]:
        engine = create_database_engine(self.database_path)
        try:
            with engine.connect() as connection:
                repository_id = connection.execute(
                    select(repositories.c.id).where(
                        repositories.c.root_path == self.repository_root
                    )
                ).scalar_one()
                rows = connection.execute(
                    select(
                        structural_baselines.c.id,
                        structural_baselines.c.branch,
                        structural_baselines.c.baseline_commit,
                    ).where(
                        structural_baselines.c.repository_id == repository_id,
                        structural_baselines.c.status == "COMPLETED",
                    )
                ).mappings()
                return tuple(
                    {
                        "baselineId": str(row["id"]),
                        "branch": str(row["branch"]),
                        "baselineCommit": (
                            str(row["baseline_commit"])
                            if row["baseline_commit"]
                            else None
                        ),
                    }
                    for row in rows
                )
        finally:
            engine.dispose()

    def prune(self, keep: int) -> dict[str, int]:
        if keep < 0:
            raise ValueError("keep must not be negative")
        engine = create_database_engine(self.database_path)
        try:
            with engine.begin() as connection:
                repository_id = connection.execute(
                    select(repositories.c.id).where(
                        repositories.c.root_path == self.repository_root
                    )
                ).scalar_one()
                ids = list(
                    connection.execute(
                        select(structural_baselines.c.id)
                        .where(structural_baselines.c.repository_id == repository_id)
                        .order_by(
                            structural_baselines.c.cutoff_at.desc(),
                            structural_baselines.c.created_at.desc(),
                        )
                    ).scalars()
                )
                deleted = ids[keep:]
                if deleted:
                    connection.execute(
                        delete(structural_baselines).where(
                            structural_baselines.c.id.in_(deleted)
                        )
                    )
                return {"deletedBaselines": len(deleted), "remainingBaselines": len(ids[:keep])}
        finally:
            engine.dispose()



def serialize_baseline(
    baseline: StructuralBaseline,
    *,
    branch: str,
    scope: str | None,
    baseline_commit: str | None,
    status: str,
) -> dict[str, Any]:
    return {
        "schemaVersion": "1.0",
        "baselineId": baseline.id,
        "status": status,
        "baselineCommit": baseline_commit,
        "cutoff": baseline.cutoff.isoformat(),
        "branch": branch,
        "scope": scope,
        "timeStrategy": baseline.config.time_strategy.value,
        "configuration": {
            "minimumBaselineCommits": baseline.config.minimum_baseline_commits,
            "hotspotPercentile": baseline.config.hotspot_percentile,
            "minimumCoChangeCount": baseline.config.minimum_co_change_count,
            "minimumSubsetRatio": baseline.config.minimum_subset_ratio,
            "minimumJaccard": baseline.config.minimum_jaccard,
            "minimumHubPenalty": baseline.config.minimum_hub_penalty,
            "maximumContextPaths": baseline.config.maximum_context_paths,
            "rollingWindowDays": baseline.config.rolling_window_days,
        },
        "ruleVersions": {
            "facts": STRUCTURAL_FACT_RULE_VERSION,
            "metrics": STRUCTURAL_METRIC_RULE_VERSION,
            "thresholds": STRUCTURAL_THRESHOLD_VERSION,
        },
        "summary": {
            "eligibleCommits": baseline.summary.eligible_commits,
            "eligibleFiles": baseline.summary.eligible_files,
            "rawEdges": baseline.summary.raw_edges,
            "cappedCommits": baseline.summary.capped_commits,
        },
        "materialization": {
            "hotspots": [
                {
                    "path": value.path,
                    "changeCount": value.change_count,
                    "percentile": value.percentile,
                    "recentPercentile": value.recent_percentile,
                    "confidence": value.confidence,
                }
                for value in baseline.materialization.file_metrics
            ],
            "couplings": [
                {
                    "leftPath": value.left_path,
                    "rightPath": value.right_path,
                    "coChangeCount": value.co_change_count,
                    "subsetRatio": value.subset_ratio,
                    "leftConditional": value.left_conditional,
                    "rightConditional": value.right_conditional,
                    "jaccard": value.jaccard,
                    "hubPenalty": value.hub_penalty,
                    "crossModule": value.cross_module,
                    "confidence": value.confidence,
                }
                for value in baseline.materialization.edge_metrics
            ],
            "confidence": baseline.materialization.confidence,
            "gaps": list(baseline.materialization.gaps),
            "limitations": list(baseline.materialization.limitations),
        },
    }


def _eligible_git_paths(commit: GitCommit) -> tuple[tuple[str, ...], str | None]:
    if commit.is_merge:
        return (), "MERGE"
    normalized = tuple(
        sorted(
            {
                path
                for change in commit.changes
                for path in (change.new_path or change.old_path,)
                if path and not is_generated_path(path)
            }
        )
    )
    if not normalized:
        return (), "NOISE_ONLY"
    if (
        all(change.is_binary for change in commit.changes)
        and commit.insertions + commit.deletions == 0
    ):
        return (), "BINARY_ONLY"
    return normalized, None


def _module(path: str) -> str:
    normalized = path.replace("\\", "/").strip("/")
    return normalized.split("/", maxsplit=1)[0] if "/" in normalized else "root"


def _aware_utc(value: Any) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("Expected datetime")
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
