from __future__ import annotations

from collections import defaultdict

from git_contribution_analyzer.domain.errors import LlmOutputError
from git_contribution_analyzer.domain.models.portfolio import (
    BARE_EVIDENCE_ID_PATTERN,
    QUALIFIED_EVIDENCE_ID_PATTERN,
    QUALIFIED_ITEM_ID_PATTERN,
    PortfolioResume,
    PortfolioResumeGroup,
    PortfolioSkillCoverage,
    PortfolioSummary,
    RepoResumeCandidateItem,
)
from git_contribution_analyzer.domain.models.resume import (
    ClaimStrength,
    OmittedClaim,
    ResumeClaim,
    ResumeLanguage,
    ResumeStyle,
    VerifiedOutcome,
)
from git_contribution_analyzer.domain.services.resume_claim_rules import (
    validate_resume_claim,
)

CONFIDENCE_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}

PENDING_SELF_INPUTS_ZH = (
    "补充正式任职时间、职位名称、团队规模与个人职责边界。",
    "补充可核验的系统指标(如请求量、延迟、数据量、可用性)与生产发布状态。",
    "补充已上线功能对应的业务结果、客户反馈与关键架构取舍。",
)

PENDING_SELF_INPUTS_EN = (
    "Add formal employment dates, role title, team size, and ownership boundaries.",
    "Add verifiable system metrics (traffic, latency, scale, reliability) and production status.",
    "Add verified business outcomes, stakeholder feedback, and key architectural trade-offs.",
)

RESUME_LIMITATIONS_ZH = (
    "以上内容基于 Git 历史与 GCA 确定性规则生成, 不代表工时、绩效评分或唯一所有权。",
    "已交付仅表示提交可从目标分支到达, 不等同于生产环境上线。",
    "未经本人或业务方核验的业务成效与线上指标不会自动写入简历。",
)

RESUME_LIMITATIONS_EN = (
    "Generated from Git history and deterministic GCA rules; does not prove hours, ratings, "
    "or sole ownership.",
    "Delivered means reachable from each repository's target branch, not production deployment.",
    "Business outcomes and online metrics are omitted unless backed by verified outcome files.",
)


def qualify_evidence_id(repo_key: str, evidence_id: str) -> str:
    """将单仓 Evidence ID 规范化为 `<repoKey>:EV-xxx`, 并阻止跨仓前缀错配."""
    if BARE_EVIDENCE_ID_PATTERN.match(evidence_id):
        return f"{repo_key}:{evidence_id}"
    if QUALIFIED_EVIDENCE_ID_PATTERN.match(evidence_id):
        prefix, _ = evidence_id.split(":", 1)
        if prefix != repo_key:
            raise ValueError(
                f"Evidence ID prefix {prefix!r} does not match repository {repo_key!r}"
            )
        return evidence_id
    raise ValueError(f"Invalid Evidence ID for repository {repo_key!r}: {evidence_id!r}")


def qualify_item_id(repo_key: str, item_id: str) -> str:
    """将单仓工作项 ID 规范化为 `<repoKey>:<itemId>`."""
    if ":" in item_id:
        if not QUALIFIED_ITEM_ID_PATTERN.match(item_id):
            raise ValueError(f"Invalid qualified item ID: {item_id!r}")
        prefix, _ = item_id.split(":", 1)
        if prefix != repo_key:
            raise ValueError(
                f"Contribution Item prefix {prefix!r} does not match repository {repo_key!r}"
            )
        return item_id
    qualified = f"{repo_key}:{item_id}"
    if not QUALIFIED_ITEM_ID_PATTERN.match(qualified):
        raise ValueError(f"Invalid item ID for repository {repo_key!r}: {item_id!r}")
    return qualified


def validate_portfolio_resume_claim(
    claim: ResumeClaim,
    *,
    allowed_item_ids: set[str],
    allowed_evidence_ids: set[str],
    strength_ceilings: dict[str, ClaimStrength],
    outcomes: tuple[VerifiedOutcome, ...],
) -> None:
    """校验跨仓简历声明: 强制 `<repoKey>:EV-xxx` 命名空间并复用单仓防幻觉规则."""
    for item_id in claim.contribution_item_ids:
        if not QUALIFIED_ITEM_ID_PATTERN.match(item_id):
            raise LlmOutputError(f"Portfolio claim requires qualified item ID: {item_id!r}")
    for evidence_id in claim.evidence_ids:
        if not QUALIFIED_EVIDENCE_ID_PATTERN.match(evidence_id):
            raise LlmOutputError(
                f"Portfolio claim requires <repoKey>:EV-xxx Evidence ID: {evidence_id!r}"
            )
    validate_resume_claim(
        claim,
        allowed_item_ids=allowed_item_ids,
        allowed_evidence_ids=allowed_evidence_ids,
        strength_ceilings=strength_ceilings,
        outcomes=outcomes,
    )


def build_deterministic_portfolio_resume(
    *,
    summary: PortfolioSummary,
    candidates: tuple[RepoResumeCandidateItem, ...],
    target_role: str = "",
    language: ResumeLanguage = ResumeLanguage.ZH_CN,
    style: ResumeStyle = ResumeStyle.STAR,
    max_bullets_per_group: int = 6,
    include_pending: bool = False,
    outcomes: tuple[VerifiedOutcome, ...] = (),
) -> PortfolioResume:
    """基于 PortfolioSummary 与成员仓候选证据生成保守、离线、可回溯的跨项目简历。"""
    if max_bullets_per_group < 1:
        raise ValueError("max_bullets_per_group must be positive")

    outcomes_by_id = {outcome.id: outcome for outcome in outcomes}
    has_ownership_outcome = {
        outcome.id for outcome in outcomes if outcome.kind == "OWNERSHIP"
    }

    candidates_by_group: dict[str, list[RepoResumeCandidateItem]] = defaultdict(list)
    skill_evidence: dict[str, list[str]] = defaultdict(list)
    skill_repos: dict[str, set[str]] = defaultdict(set)
    omitted_claims: list[OmittedClaim] = []

    for candidate in candidates:
        if candidate.pending and not include_pending:
            omitted_claims.append(
                OmittedClaim(
                    candidate=f"{candidate.repo_key}:{candidate.item_id}",
                    reason_code="PENDING_NOT_DELIVERED",
                    missing_evidence=("target_branch_delivery",),
                )
            )
            continue
        candidates_by_group[candidate.group].append(candidate)

    project_groups: list[PortfolioResumeGroup] = []
    for group_summary in summary.groups:
        group_items = sorted(
            candidates_by_group.get(group_summary.name, []),
            key=lambda item: (
                item.pending,
                CONFIDENCE_RANK.get(item.confidence, 3),
                item.repo_key,
                item.item_id,
            ),
        )
        bullets: list[ResumeClaim] = []
        for item in group_items:
            if len(bullets) >= max_bullets_per_group:
                break
            q_item_id = qualify_item_id(item.repo_key, item.item_id)
            q_ev_ids = tuple(
                qualify_evidence_id(item.repo_key, ev_id) for ev_id in item.evidence_ids
            )
            valid_outcomes = tuple(
                oid for oid in item.verified_outcome_ids if oid in outcomes_by_id
            )
            effective_strength = item.claim_strength
            if effective_strength is ClaimStrength.LED and not any(
                oid in has_ownership_outcome for oid in valid_outcomes
            ):
                effective_strength = ClaimStrength.IMPLEMENTED

            claim = ResumeClaim(
                text=item.summary_text.strip(),
                claim_strength=effective_strength,
                contribution_item_ids=(q_item_id,),
                evidence_ids=q_ev_ids,
                verified_outcome_ids=valid_outcomes,
                confidence=item.confidence,
                pending=item.pending,
            )
            try:
                validate_portfolio_resume_claim(
                    claim,
                    allowed_item_ids={q_item_id},
                    allowed_evidence_ids=set(q_ev_ids),
                    strength_ceilings={q_item_id: effective_strength},
                    outcomes=outcomes,
                )
            except LlmOutputError as exc:
                omitted_claims.append(
                    OmittedClaim(
                        candidate=q_item_id,
                        reason_code="CLAIM_VALIDATION_REJECTED",
                        missing_evidence=(str(exc),),
                    )
                )
                continue

            bullets.append(claim)
            for capability in item.capabilities:
                skill_repos[capability].add(item.repo_key)
                for ev_id in q_ev_ids:
                    if ev_id not in skill_evidence[capability]:
                        skill_evidence[capability].append(ev_id)

        project_groups.append(
            PortfolioResumeGroup(
                group=group_summary.name,
                repositories=group_summary.repositories,
                commits=group_summary.commits,
                delivered_commits=group_summary.delivered_commits,
                bullets=tuple(bullets),
            )
        )

    representative_skills = tuple(
        PortfolioSkillCoverage(
            capability=capability,
            repositories=len(repo_set),
            evidence_ids=tuple(skill_evidence[capability]),
        )
        for capability, repo_set in sorted(
            skill_repos.items(),
            key=lambda pair: (-len(pair[1]), pair[0]),
        )
        if skill_evidence[capability]
    )

    if language is ResumeLanguage.ZH_CN:
        professional_summary = (
            f"Git 与 GCA 确定性证据覆盖 {summary.scope.matched_repositories} 个仓库、"
            f"{summary.totals.commits} 条提交, 其中 {summary.totals.delivered_commits} 条"
            "可从配置的目标分支到达。"
        )
        pending_self_inputs = PENDING_SELF_INPUTS_ZH
        limitations = RESUME_LIMITATIONS_ZH
    else:
        professional_summary = (
            f"Deterministic Git and GCA evidence covers {summary.scope.matched_repositories} "
            f"repositories and {summary.totals.commits} commits, of which "
            f"{summary.totals.delivered_commits} are reachable from configured target branches."
        )
        pending_self_inputs = PENDING_SELF_INPUTS_EN
        limitations = RESUME_LIMITATIONS_EN

    return PortfolioResume(
        portfolio_snapshot_id=summary.portfolio_snapshot_id,
        person_name=summary.identity.canonical_name,
        target_role=target_role,
        language=language,
        style=style,
        professional_summary=professional_summary,
        project_groups=tuple(project_groups),
        representative_skills=representative_skills,
        pending_self_inputs=pending_self_inputs,
        omitted_claims=tuple(omitted_claims),
        warnings=summary.warnings,
        limitations=limitations,
    )
