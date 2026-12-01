from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from tests.helpers.portfolio_fixture import build_golden_portfolio

ROOT = Path(__file__).parents[2]


def _load_schema(relative_path: str) -> dict[str, object]:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def test_portfolio_summary_schema_accepts_valid_payload() -> None:
    schema = _load_schema("schemas/portfolio-summary/v1.json")
    jsonschema.Draft202012Validator.check_schema(schema)

    payload = {
        "schemaVersion": "1.0",
        "reportType": "PORTFOLIO_SUMMARY",
        "portfolioSnapshotId": "a" * 64,
        "portfolioName": "backend-portfolio",
        "gcaVersion": "0.6.0",
        "mode": "deterministic-no-llm",
        "identity": {
            "canonicalName": "alice",
            "canonicalEmail": "alice@example.com",
            "mergedSelectors": ["alice", "alice@example.com", "alice-personal@example.org"],
            "commitsByEmail": {"alice@example.com": 3, "alice-personal@example.org": 1},
            "notes": ["Personal email commits are merged without double counting."],
        },
        "scope": {
            "discoveredRepositories": 3,
            "matchedRepositories": 2,
            "failedRepositories": 0,
            "firstAuthoredAt": "2026-02-01T09:00:00+00:00",
            "lastAuthoredAt": "2026-03-03T14:00:00+00:00",
        },
        "totals": {
            "commits": 4,
            "deliveredCommits": 3,
            "landedCommits": 1,
            "releasedCommits": 2,
            "authoredOnlyCommits": 1,
            "revertedCommits": 0,
            "mergeCommits": 1,
            "fileChangeRecords": 4,
            "insertions": 20,
            "deletions": 0,
            "completedItems": 2,
            "pendingItems": 1,
            "reworkItems": 0,
            "integrationItems": 1,
            "difficulty": {
                "HIGH_RISK": 1,
                "STANDARD": 1,
                "ROUTINE": 0,
                "COMPLEX": 0,
            },
        },
        "groups": [
            {
                "name": "core-platform",
                "repositories": 1,
                "commits": 3,
                "deliveredCommits": 2,
                "authoredOnlyCommits": 1,
                "mergeCommits": 0,
                "fileChangeRecords": 3,
                "insertions": 15,
                "deletions": 0,
                "completedItems": 1,
                "pendingItems": 1,
                "highRiskItems": 0,
            },
            {
                "name": "commerce",
                "repositories": 1,
                "commits": 1,
                "deliveredCommits": 1,
                "authoredOnlyCommits": 0,
                "mergeCommits": 1,
                "fileChangeRecords": 1,
                "insertions": 5,
                "deletions": 0,
                "completedItems": 1,
                "pendingItems": 0,
                "highRiskItems": 1,
            },
        ],
        "highConfidenceCapabilities": [{"capability": "API_DESIGN", "repositories": 2}],
        "structuralObservation": {
            "hotspotSignalRepositories": 1,
            "couplingSignalRepositories": 1,
            "historicalBaselineBuilds": 0,
            "affectsDifficultyRankingOrResume": False,
            "note": "Structural signals are observation-only.",
        },
        "repositories": [
            {
                "repoKey": "platform-api",
                "group": "core-platform",
                "branch": "main",
                "indexedHeadCommit": "1234567",
                "commits": 3,
                "delivered": 2,
                "authoredOnly": 1,
                "completedItems": 1,
                "pendingItems": 1,
            },
            {
                "repoKey": "billing-service",
                "group": "commerce",
                "branch": "main",
                "indexedHeadCommit": "abcdef0",
                "commits": 1,
                "delivered": 1,
                "authoredOnly": 0,
                "completedItems": 1,
                "pendingItems": 0,
            },
        ],
        "warnings": [],
        "limitations": ["Git evidence does not prove production deployment or business outcomes."],
    }

    jsonschema.validate(instance=payload, schema=schema)


def test_portfolio_summary_schema_rejects_structural_promotion_flag() -> None:
    schema = _load_schema("schemas/portfolio-summary/v1.json")
    invalid = {
        "schemaVersion": "1.0",
        "reportType": "PORTFOLIO_SUMMARY",
        "portfolioSnapshotId": "a" * 64,
        "portfolioName": "backend-portfolio",
        "gcaVersion": "0.6.0",
        "mode": "deterministic-no-llm",
        "identity": {
            "canonicalName": "alice",
            "canonicalEmail": "alice@example.com",
            "mergedSelectors": ["alice"],
            "commitsByEmail": {},
            "notes": [],
        },
        "scope": {
            "discoveredRepositories": 0,
            "matchedRepositories": 0,
            "failedRepositories": 0,
            "firstAuthoredAt": None,
            "lastAuthoredAt": None,
        },
        "totals": {
            "commits": 0,
            "deliveredCommits": 0,
            "landedCommits": 0,
            "releasedCommits": 0,
            "authoredOnlyCommits": 0,
            "revertedCommits": 0,
            "mergeCommits": 0,
            "fileChangeRecords": 0,
            "insertions": 0,
            "deletions": 0,
            "completedItems": 0,
            "pendingItems": 0,
            "reworkItems": 0,
            "integrationItems": 0,
            "difficulty": {"HIGH_RISK": 0, "STANDARD": 0, "ROUTINE": 0, "COMPLEX": 0},
        },
        "groups": [],
        "highConfidenceCapabilities": [],
        "structuralObservation": {
            "hotspotSignalRepositories": 0,
            "couplingSignalRepositories": 0,
            "historicalBaselineBuilds": 0,
            "affectsDifficultyRankingOrResume": True,
            "note": "invalid",
        },
        "repositories": [],
        "warnings": [],
        "limitations": ["Git evidence is bounded."],
    }

    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid, schema=schema)


def test_portfolio_resume_schema_enforces_qualified_evidence_ids() -> None:
    schema = _load_schema("schemas/portfolio-resume/v1.json")
    jsonschema.Draft202012Validator.check_schema(schema)

    valid_payload = {
        "schemaVersion": "1.0",
        "reportType": "PORTFOLIO_RESUME",
        "portfolioSnapshotId": "b" * 64,
        "person": {"name": "alice"},
        "targetRole": "Backend Engineer",
        "language": "zh-CN",
        "style": "star",
        "professionalSummary": "Backend development across 2 repositories.",
        "projectGroups": [
            {
                "group": "core-platform",
                "repositories": 1,
                "commits": 3,
                "deliveredCommits": 2,
                "bullets": [
                    {
                        "text": "Implemented core router endpoint in platform-api.",
                        "claimStrength": "IMPLEMENTED",
                        "contributionItemIds": ["platform-api:CI-001"],
                        "evidenceIds": ["platform-api:EV-001"],
                        "verifiedOutcomeIds": [],
                        "confidence": "HIGH",
                        "pending": False,
                    }
                ],
            }
        ],
        "representativeSkills": [
            {
                "capability": "API_DESIGN",
                "repositories": 1,
                "evidenceIds": ["platform-api:EV-001"],
            }
        ],
        "pendingSelfInputs": ["Add formal employment dates and production metrics."],
        "omittedClaims": [],
        "warnings": [],
        "limitations": ["Delivered means reachable from target branch, not production release."],
    }

    jsonschema.validate(instance=valid_payload, schema=schema)

    bare_ev_payload = json.loads(json.dumps(valid_payload))
    bare_ev_payload["projectGroups"][0]["bullets"][0]["evidenceIds"] = ["EV-001"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=bare_ev_payload, schema=schema)


def test_golden_portfolio_fixture_builds_three_repos(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)

    assert set(fixture.repos.keys()) == {"platform-api", "billing-service", "ops-tool"}
    for repo_path in fixture.repos.values():
        assert (repo_path / ".git").is_dir()
    assert fixture.outcomes_path.is_file()
