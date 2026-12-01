from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import jsonschema
import pytest

from git_contribution_analyzer.domain.errors import LlmOutputError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityRule,
    RepoDifficultyCounts,
    RepoPortfolioObservation,
    RepoResumeCandidateItem,
)
from git_contribution_analyzer.domain.models.resume import (
    ClaimStrength,
    ResumeClaim,
    ResumeLanguage,
    ResumeStyle,
    VerifiedOutcome,
)
from git_contribution_analyzer.domain.services.portfolio_aggregation import (
    aggregate_portfolio_summary,
)
from git_contribution_analyzer.domain.services.portfolio_resume_rules import (
    build_deterministic_portfolio_resume,
    qualify_evidence_id,
    qualify_item_id,
    validate_portfolio_resume_claim,
)

ROOT = Path(__file__).parents[2]


def _make_summary():
    identity = PortfolioIdentityRule(
        canonical_name="alice",
        canonical_email="alice@example.com",
    )
    observations = (
        RepoPortfolioObservation(
            repo_key="platform-api",
            group="core-platform",
            branch="main",
            indexed_head_commit="1111111",
            commits=4,
            landed_commits=3,
            released_commits=0,
            authored_only_commits=1,
            reverted_commits=0,
            merge_commits=0,
            file_change_records=8,
            insertions=90,
            deletions=20,
            completed_items=2,
            pending_items=1,
            rework_items=0,
            integration_items=0,
            difficulty=RepoDifficultyCounts(high_risk=1, standard=1),
            commits_by_email={"alice@example.com": 4},
            high_confidence_capabilities=("API_DESIGN",),
        ),
        RepoPortfolioObservation(
            repo_key="billing-service",
            group="commerce",
            branch="main",
            indexed_head_commit="2222222",
            commits=2,
            landed_commits=2,
            released_commits=0,
            authored_only_commits=0,
            reverted_commits=0,
            merge_commits=0,
            file_change_records=4,
            insertions=50,
            deletions=5,
            completed_items=1,
            pending_items=0,
            rework_items=0,
            integration_items=0,
            difficulty=RepoDifficultyCounts(standard=1),
            commits_by_email={"alice@example.com": 2},
            high_confidence_capabilities=("API_DESIGN", "DATABASE"),
        ),
    )
    return aggregate_portfolio_summary(
        portfolio_name="backend-portfolio",
        gca_version="0.6.0",
        identity=identity,
        observations=observations,
    )


def test_deterministic_portfolio_resume_validates_against_schema_and_omits_pending() -> None:
    summary = _make_summary()
    candidates = (
        RepoResumeCandidateItem(
            repo_key="platform-api",
            group="core-platform",
            item_id="CI-001",
            evidence_ids=("EV-001", "EV-002"),
            summary_text="实现核心路由与请求校验链路, 覆盖单元测试。",
            claim_strength=ClaimStrength.LED,  # 无 OWNERSHIP 核验时应自动降级为 IMPLEMENTED
            confidence="HIGH",
            pending=False,
            capabilities=("API_DESIGN",),
        ),
        RepoResumeCandidateItem(
            repo_key="platform-api",
            group="core-platform",
            item_id="CI-002",
            evidence_ids=("EV-003",),
            summary_text="探索响应缓存原型(仅作者分支)。",
            claim_strength=ClaimStrength.CONTRIBUTED,
            confidence="MEDIUM",
            pending=True,
            capabilities=("PERFORMANCE",),
        ),
        RepoResumeCandidateItem(
            repo_key="billing-service",
            group="commerce",
            item_id="CI-001",
            evidence_ids=("billing-service:EV-001",),
            summary_text="实现幂等退款流程并完善数据库事务边界。",
            claim_strength=ClaimStrength.IMPLEMENTED,
            confidence="HIGH",
            pending=False,
            capabilities=("API_DESIGN", "DATABASE"),
        ),
    )

    resume = build_deterministic_portfolio_resume(
        summary=summary,
        candidates=candidates,
        target_role="Backend Engineer",
        language=ResumeLanguage.ZH_CN,
        style=ResumeStyle.STAR,
    )

    schema = json.loads(
        (ROOT / "schemas/portfolio-resume/v1.json").read_text(encoding="utf-8")
    )
    payload = resume.to_schema_dict()
    jsonschema.validate(instance=payload, schema=schema)

    assert payload["person"] == {"name": "alice"}
    assert len(resume.project_groups) == 2
    core_bullet = resume.project_groups[0].bullets[0]
    assert core_bullet.claim_strength is ClaimStrength.IMPLEMENTED
    assert core_bullet.evidence_ids == ("platform-api:EV-001", "platform-api:EV-002")
    assert any(o.reason_code == "PENDING_NOT_DELIVERED" for o in resume.omitted_claims)
    assert resume.representative_skills[0].capability == "API_DESIGN"
    assert resume.representative_skills[0].repositories == 2


def test_deterministic_portfolio_resume_rejects_unverified_result_numbers_into_omitted() -> None:
    summary = _make_summary()
    candidates = (
        RepoResumeCandidateItem(
            repo_key="platform-api",
            group="core-platform",
            item_id="CI-001",
            evidence_ids=("EV-001",),
            summary_text="Reduced P95 latency by 55% to 120ms without verified outcome.",
            claim_strength=ClaimStrength.IMPLEMENTED,
            confidence="HIGH",
            pending=False,
        ),
    )

    resume = build_deterministic_portfolio_resume(
        summary=summary,
        candidates=candidates,
        language=ResumeLanguage.EN_US,
    )

    assert resume.project_groups[0].bullets == ()
    assert len(resume.omitted_claims) == 1
    assert resume.omitted_claims[0].reason_code == "CLAIM_VALIDATION_REJECTED"


def test_validate_portfolio_resume_claim_rejects_bare_ev_and_accepts_verified_led() -> None:
    bare_claim = ResumeClaim(
        text="Implemented core router.",
        claim_strength=ClaimStrength.IMPLEMENTED,
        contribution_item_ids=("platform-api:CI-001",),
        evidence_ids=("EV-001",),
        verified_outcome_ids=(),
        confidence="HIGH",
        pending=False,
    )
    with pytest.raises(LlmOutputError, match="<repoKey>:EV-xxx"):
        validate_portfolio_resume_claim(
            bare_claim,
            allowed_item_ids={"platform-api:CI-001"},
            allowed_evidence_ids={"EV-001"},
            strength_ceilings={"platform-api:CI-001": ClaimStrength.IMPLEMENTED},
            outcomes=(),
        )

    ownership = VerifiedOutcome(
        id="OWN-001",
        text="Led core platform router redesign",
        source="perf-review-2026.md",
        verified_by="engineering-manager",
        verified_at=date(2026, 4, 1),
        kind="OWNERSHIP",
    )
    led_claim = ResumeClaim(
        text="Led core platform router redesign and cut latency by 40%.",
        claim_strength=ClaimStrength.LED,
        contribution_item_ids=("platform-api:CI-001",),
        evidence_ids=("platform-api:EV-001",),
        verified_outcome_ids=("OWN-001",),
        confidence="HIGH",
        pending=False,
    )
    validate_portfolio_resume_claim(
        led_claim,
        allowed_item_ids={"platform-api:CI-001"},
        allowed_evidence_ids={"platform-api:EV-001"},
        strength_ceilings={"platform-api:CI-001": ClaimStrength.LED},
        outcomes=(ownership,),
    )


def test_qualifiers_reject_mismatched_prefixes() -> None:
    assert qualify_evidence_id("platform-api", "EV-007") == "platform-api:EV-007"
    assert qualify_evidence_id("platform-api", "platform-api:EV-007") == "platform-api:EV-007"
    assert qualify_item_id("platform-api", "CI-001") == "platform-api:CI-001"
    assert qualify_item_id("platform-api", "platform-api:CI-001") == "platform-api:CI-001"

    with pytest.raises(ValueError, match="does not match"):
        qualify_evidence_id("platform-api", "billing-service:EV-001")
    with pytest.raises(ValueError, match="Invalid Evidence ID"):
        qualify_evidence_id("platform-api", "bad-id")
    with pytest.raises(ValueError, match="does not match"):
        qualify_item_id("platform-api", "billing-service:CI-001")
