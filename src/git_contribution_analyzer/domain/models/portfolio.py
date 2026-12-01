from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from git_contribution_analyzer.domain.models.resume import (
    ClaimStrength,
    OmittedClaim,
    ResumeClaim,
    ResumeLanguage,
    ResumeStyle,
)

REPO_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
QUALIFIED_EVIDENCE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+:EV-\d+$")
QUALIFIED_ITEM_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+$")
BARE_EVIDENCE_ID_PATTERN = re.compile(r"^EV-\d+$")


@dataclass(frozen=True, slots=True)
class PortfolioRepoSpec:
    repo_key: str
    group: str
    path: str
    target_branch: str | None = None

    def __post_init__(self) -> None:
        if not REPO_KEY_PATTERN.match(self.repo_key):
            raise ValueError(f"Invalid repo_key: {self.repo_key!r}")
        if not self.group.strip():
            raise ValueError("group must be non-empty")
        if not self.path.strip():
            raise ValueError("path must be non-empty")


@dataclass(frozen=True, slots=True)
class PortfolioIdentityAlias:
    email: str
    name: str | None = None

    def __post_init__(self) -> None:
        if not self.email.strip() or "@" not in self.email:
            raise ValueError(f"Alias requires an explicit email address: {self.email!r}")


@dataclass(frozen=True, slots=True)
class PortfolioIdentityRule:
    canonical_name: str
    canonical_email: str
    aliases: tuple[PortfolioIdentityAlias, ...] = ()

    def __post_init__(self) -> None:
        if not self.canonical_name.strip():
            raise ValueError("canonical_name must be non-empty")
        if not self.canonical_email.strip() or "@" not in self.canonical_email:
            raise ValueError(f"Invalid canonical_email: {self.canonical_email!r}")


@dataclass(frozen=True, slots=True)
class PortfolioManifest:
    name: str
    repositories: tuple[PortfolioRepoSpec, ...]
    identities: tuple[PortfolioIdentityRule, ...] = ()
    discovery_roots: tuple[str, ...] = ()
    exclude_patterns: tuple[str, ...] = ()
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Portfolio name must be non-empty")
        seen: set[str] = set()
        for repo in self.repositories:
            if repo.repo_key in seen:
                raise ValueError(f"Duplicate repo_key in portfolio manifest: {repo.repo_key!r}")
            seen.add(repo.repo_key)


@dataclass(frozen=True, slots=True)
class RepoDifficultyCounts:
    high_risk: int = 0
    standard: int = 0
    routine: int = 0
    complex: int = 0

    def __post_init__(self) -> None:
        for field_name, value in (
            ("high_risk", self.high_risk),
            ("standard", self.standard),
            ("routine", self.routine),
            ("complex", self.complex),
        ):
            if value < 0:
                raise ValueError(f"{field_name} must be non-negative")

    def to_schema_dict(self) -> dict[str, int]:
        return {
            "HIGH_RISK": self.high_risk,
            "STANDARD": self.standard,
            "ROUTINE": self.routine,
            "COMPLEX": self.complex,
        }


@dataclass(frozen=True, slots=True)
class RepoPortfolioObservation:
    repo_key: str
    group: str
    branch: str
    indexed_head_commit: str | None
    commits: int
    landed_commits: int
    released_commits: int
    authored_only_commits: int
    reverted_commits: int
    merge_commits: int
    file_change_records: int
    insertions: int
    deletions: int
    completed_items: int
    pending_items: int
    rework_items: int
    integration_items: int
    difficulty: RepoDifficultyCounts
    commits_by_email: Mapping[str, int]
    high_confidence_capabilities: tuple[str, ...] = ()
    has_hotspot_signal: bool = False
    has_coupling_signal: bool = False
    historical_baseline_builds: int = 0
    first_authored_at: str | None = None
    last_authored_at: str | None = None
    evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not REPO_KEY_PATTERN.match(self.repo_key):
            raise ValueError(f"Invalid repo_key: {self.repo_key!r}")
        if not self.group.strip():
            raise ValueError("group must be non-empty")
        if not self.branch.strip():
            raise ValueError("branch must be non-empty")
        for field_name, value in (
            ("commits", self.commits),
            ("landed_commits", self.landed_commits),
            ("released_commits", self.released_commits),
            ("authored_only_commits", self.authored_only_commits),
            ("reverted_commits", self.reverted_commits),
            ("merge_commits", self.merge_commits),
            ("file_change_records", self.file_change_records),
            ("insertions", self.insertions),
            ("deletions", self.deletions),
            ("completed_items", self.completed_items),
            ("pending_items", self.pending_items),
            ("rework_items", self.rework_items),
            ("integration_items", self.integration_items),
            ("historical_baseline_builds", self.historical_baseline_builds),
        ):
            if value < 0:
                raise ValueError(f"{field_name} must be non-negative")
        if self.delivered_commits > self.commits:
            raise ValueError("delivered_commits cannot exceed total commits")

    @property
    def delivered_commits(self) -> int:
        return self.landed_commits + self.released_commits


@dataclass(frozen=True, slots=True)
class PortfolioIdentitySummary:
    canonical_name: str
    canonical_email: str
    merged_selectors: tuple[str, ...]
    commits_by_email: Mapping[str, int]
    notes: tuple[str, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "canonicalName": self.canonical_name,
            "canonicalEmail": self.canonical_email,
            "mergedSelectors": list(self.merged_selectors),
            "commitsByEmail": dict(sorted(self.commits_by_email.items())),
            "notes": list(self.notes),
        }


@dataclass(frozen=True, slots=True)
class PortfolioScopeSummary:
    discovered_repositories: int
    matched_repositories: int
    failed_repositories: int
    first_authored_at: str | None
    last_authored_at: str | None

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "discoveredRepositories": self.discovered_repositories,
            "matchedRepositories": self.matched_repositories,
            "failedRepositories": self.failed_repositories,
            "firstAuthoredAt": self.first_authored_at,
            "lastAuthoredAt": self.last_authored_at,
        }


@dataclass(frozen=True, slots=True)
class PortfolioTotals:
    commits: int
    delivered_commits: int
    landed_commits: int
    released_commits: int
    authored_only_commits: int
    reverted_commits: int
    merge_commits: int
    file_change_records: int
    insertions: int
    deletions: int
    completed_items: int
    pending_items: int
    rework_items: int
    integration_items: int
    difficulty: RepoDifficultyCounts

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "commits": self.commits,
            "deliveredCommits": self.delivered_commits,
            "landedCommits": self.landed_commits,
            "releasedCommits": self.released_commits,
            "authoredOnlyCommits": self.authored_only_commits,
            "revertedCommits": self.reverted_commits,
            "mergeCommits": self.merge_commits,
            "fileChangeRecords": self.file_change_records,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "completedItems": self.completed_items,
            "pendingItems": self.pending_items,
            "reworkItems": self.rework_items,
            "integrationItems": self.integration_items,
            "difficulty": self.difficulty.to_schema_dict(),
        }


@dataclass(frozen=True, slots=True)
class PortfolioGroupSummary:
    name: str
    repositories: int
    commits: int
    delivered_commits: int
    authored_only_commits: int
    merge_commits: int
    file_change_records: int
    insertions: int
    deletions: int
    completed_items: int
    pending_items: int
    high_risk_items: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "repositories": self.repositories,
            "commits": self.commits,
            "deliveredCommits": self.delivered_commits,
            "authoredOnlyCommits": self.authored_only_commits,
            "mergeCommits": self.merge_commits,
            "fileChangeRecords": self.file_change_records,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "completedItems": self.completed_items,
            "pendingItems": self.pending_items,
            "highRiskItems": self.high_risk_items,
        }


@dataclass(frozen=True, slots=True)
class PortfolioCapabilityCoverage:
    capability: str
    repositories: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "capability": self.capability,
            "repositories": self.repositories,
        }


@dataclass(frozen=True, slots=True)
class PortfolioStructuralObservation:
    hotspot_signal_repositories: int
    coupling_signal_repositories: int
    historical_baseline_builds: int
    affects_difficulty_ranking_or_resume: bool = False
    note: str = "Structural signals are observation-only and do not alter difficulty or ranking."

    def __post_init__(self) -> None:
        if self.affects_difficulty_ranking_or_resume:
            raise ValueError("Portfolio structural observations must remain observation-only")

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "hotspotSignalRepositories": self.hotspot_signal_repositories,
            "couplingSignalRepositories": self.coupling_signal_repositories,
            "historicalBaselineBuilds": self.historical_baseline_builds,
            "affectsDifficultyRankingOrResume": False,
            "note": self.note,
        }


@dataclass(frozen=True, slots=True)
class PortfolioRepoSummary:
    repo_key: str
    group: str
    branch: str
    indexed_head_commit: str | None
    commits: int
    delivered: int
    authored_only: int
    completed_items: int
    pending_items: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "repoKey": self.repo_key,
            "group": self.group,
            "branch": self.branch,
            "indexedHeadCommit": self.indexed_head_commit,
            "commits": self.commits,
            "delivered": self.delivered,
            "authoredOnly": self.authored_only,
            "completedItems": self.completed_items,
            "pendingItems": self.pending_items,
        }


@dataclass(frozen=True, slots=True)
class PortfolioSummary:
    portfolio_snapshot_id: str
    portfolio_name: str
    gca_version: str
    mode: str
    identity: PortfolioIdentitySummary
    scope: PortfolioScopeSummary
    totals: PortfolioTotals
    groups: tuple[PortfolioGroupSummary, ...]
    high_confidence_capabilities: tuple[PortfolioCapabilityCoverage, ...]
    structural_observation: PortfolioStructuralObservation
    repositories: tuple[PortfolioRepoSummary, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    schema_version: str = "1.0"
    report_type: str = "PORTFOLIO_SUMMARY"

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "reportType": self.report_type,
            "portfolioSnapshotId": self.portfolio_snapshot_id,
            "portfolioName": self.portfolio_name,
            "gcaVersion": self.gca_version,
            "mode": self.mode,
            "identity": self.identity.to_schema_dict(),
            "scope": self.scope.to_schema_dict(),
            "totals": self.totals.to_schema_dict(),
            "groups": [group.to_schema_dict() for group in self.groups],
            "highConfidenceCapabilities": [
                item.to_schema_dict() for item in self.high_confidence_capabilities
            ],
            "structuralObservation": self.structural_observation.to_schema_dict(),
            "repositories": [repo.to_schema_dict() for repo in self.repositories],
            "warnings": list(self.warnings),
            "limitations": list(self.limitations),
        }


@dataclass(frozen=True, slots=True)
class RepoResumeCandidateItem:
    repo_key: str
    group: str
    item_id: str
    evidence_ids: tuple[str, ...]
    summary_text: str
    claim_strength: ClaimStrength
    confidence: str
    pending: bool
    capabilities: tuple[str, ...] = ()
    verified_outcome_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not REPO_KEY_PATTERN.match(self.repo_key):
            raise ValueError(f"Invalid repo_key: {self.repo_key!r}")
        if not self.item_id.strip():
            raise ValueError("item_id must be non-empty")
        if not self.evidence_ids:
            raise ValueError("evidence_ids must be non-empty")
        if not self.summary_text.strip():
            raise ValueError("summary_text must be non-empty")


@dataclass(frozen=True, slots=True)
class PortfolioResumeGroup:
    group: str
    repositories: int
    commits: int
    delivered_commits: int
    bullets: tuple[ResumeClaim, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "group": self.group,
            "repositories": self.repositories,
            "commits": self.commits,
            "deliveredCommits": self.delivered_commits,
            "bullets": [
                {
                    "text": bullet.text,
                    "claimStrength": bullet.claim_strength.value,
                    "contributionItemIds": list(bullet.contribution_item_ids),
                    "evidenceIds": list(bullet.evidence_ids),
                    "verifiedOutcomeIds": list(bullet.verified_outcome_ids),
                    "confidence": bullet.confidence,
                    "pending": bullet.pending,
                }
                for bullet in self.bullets
            ],
        }


@dataclass(frozen=True, slots=True)
class PortfolioSkillCoverage:
    capability: str
    repositories: int
    evidence_ids: tuple[str, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "capability": self.capability,
            "repositories": self.repositories,
            "evidenceIds": list(self.evidence_ids),
        }


@dataclass(frozen=True, slots=True)
class PortfolioResume:
    portfolio_snapshot_id: str
    person_name: str
    target_role: str
    language: ResumeLanguage
    style: ResumeStyle
    professional_summary: str
    project_groups: tuple[PortfolioResumeGroup, ...]
    representative_skills: tuple[PortfolioSkillCoverage, ...]
    pending_self_inputs: tuple[str, ...]
    omitted_claims: tuple[OmittedClaim, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    schema_version: str = "1.0"
    report_type: str = "PORTFOLIO_RESUME"

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "reportType": self.report_type,
            "portfolioSnapshotId": self.portfolio_snapshot_id,
            "person": {"name": self.person_name},
            "targetRole": self.target_role,
            "language": self.language.value,
            "style": self.style.value,
            "professionalSummary": self.professional_summary,
            "projectGroups": [group.to_schema_dict() for group in self.project_groups],
            "representativeSkills": [
                skill.to_schema_dict() for skill in self.representative_skills
            ],
            "pendingSelfInputs": list(self.pending_self_inputs),
            "omittedClaims": [
                {
                    "candidate": omitted.candidate,
                    "reasonCode": omitted.reason_code,
                    "missingEvidence": list(omitted.missing_evidence),
                }
                for omitted in self.omitted_claims
            ],
            "warnings": list(self.warnings),
            "limitations": list(self.limitations),
        }


@dataclass(frozen=True, slots=True)
class PortfolioVerificationIssue:
    code: str
    message: str
    location: str | None = None


@dataclass(frozen=True, slots=True)
class PortfolioVerificationReport:
    ok: bool
    issues: tuple[PortfolioVerificationIssue, ...]
    checked_repositories: int
    checked_evidence_references: int
