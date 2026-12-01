from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.ports.cancellation import (
    CancellationToken,
    NeverCancelledToken,
)
from git_contribution_analyzer.application.ports.progress import (
    NullProgressReporter,
    ProgressReporter,
)
from git_contribution_analyzer.application.use_cases.assess_portfolio import (
    assess_portfolio_with_observations,
)
from git_contribution_analyzer.application.use_cases.generate_resume import generate_resume
from git_contribution_analyzer.domain.errors import ConfigurationError, IdentityResolutionError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.models.portfolio import RepoResumeCandidateItem
from git_contribution_analyzer.domain.models.resume import (
    ClaimStrength,
    ResumeLanguage,
    ResumeStyle,
    VerifiedOutcome,
)
from git_contribution_analyzer.domain.services.portfolio_resume_rules import (
    build_deterministic_portfolio_resume,
)

Clock = Callable[[], datetime]
IdGenerator = Callable[[], str]


def generate_portfolio_resume(
    portfolio_dir: Path,
    *,
    person_selector: str,
    filters: AnalysisFilters | None = None,
    target_role: str = "",
    language: str = "zh-CN",
    style: str = "star",
    max_bullets_per_group: int = 6,
    include_pending: bool = False,
    outcomes: tuple[VerifiedOutcome, ...] = (),
    refresh: bool = False,
    continue_on_error: bool = True,
    clock: Clock | None = None,
    id_generator: IdGenerator | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """基于成员仓确定性证据合成按项目组组织的跨项目简历(`portfolio-resume/v1`)."""
    if not 1 <= max_bullets_per_group <= 20:
        raise ConfigurationError("max_bullets_per_group must be between 1 and 20")
    try:
        selected_language = ResumeLanguage(language)
        selected_style = ResumeStyle(style)
    except ValueError as exc:
        raise ConfigurationError("Unsupported resume language or style") from exc

    active_filters = filters or AnalysisFilters()
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    next_id = id_generator or (lambda: str(uuid4()))

    summary_run_id, summary, observations, failed = assess_portfolio_with_observations(
        portfolio_dir,
        person_selector=person_selector,
        filters=active_filters,
        refresh=refresh,
        continue_on_error=continue_on_error,
        clock=clock or (lambda: datetime.now(UTC)),
        id_generator=next_id,
        progress=active_progress,
        cancellation=active_cancellation,
    )

    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()
    spec_by_key = {spec.repo_key: spec for spec in manifest.repositories}
    obs_by_key = {obs.repo_key: obs for obs in observations}

    candidates: list[RepoResumeCandidateItem] = []
    for repo_summary in summary.repositories:
        active_cancellation.raise_if_cancelled()
        spec = spec_by_key[repo_summary.repo_key]
        repo_path = store.resolve_repo_path(spec)
        try:
            single_resume = generate_resume(
                repo_path,
                person_selector=summary.identity.canonical_email,
                filters=active_filters,
                target_role=target_role,
                language=selected_language.value,
                style=selected_style.value,
                max_bullets=max_bullets_per_group,
                include_pending=include_pending,
                outcomes=outcomes,
                llm_provider=None,
            )
        except IdentityResolutionError:
            continue

        obs = obs_by_key[repo_summary.repo_key]
        for bullet in single_resume.get("experienceBullets", []):
            item_ids = bullet.get("contributionItemIds") or []
            ev_ids = tuple(str(ev).split(":")[-1] for ev in bullet.get("evidenceIds", []))
            if not item_ids or not ev_ids:
                continue
            candidates.append(
                RepoResumeCandidateItem(
                    repo_key=repo_summary.repo_key,
                    group=repo_summary.group,
                    item_id=str(item_ids[0]),
                    evidence_ids=ev_ids,
                    summary_text=str(bullet["text"]),
                    claim_strength=ClaimStrength(str(bullet["claimStrength"])),
                    confidence=str(bullet["confidence"]),
                    pending=bool(bullet.get("pending", False)),
                    capabilities=obs.high_confidence_capabilities,
                    verified_outcome_ids=tuple(
                        str(oid) for oid in bullet.get("verifiedOutcomeIds", [])
                    ),
                )
            )

    portfolio_resume = build_deterministic_portfolio_resume(
        summary=summary,
        candidates=tuple(candidates),
        target_role=target_role,
        language=selected_language,
        style=selected_style,
        max_bullets_per_group=max_bullets_per_group,
        include_pending=include_pending,
        outcomes=outcomes,
    )
    payload = portfolio_resume.to_schema_dict()
    resume_run_id = next_id()
    store.save_run(resume_run_id, "PORTFOLIO_RESUME", payload)

    return {
        "runId": resume_run_id,
        "summaryRunId": summary_run_id,
        "status": "COMPLETED" if not failed else "PARTIAL",
        "failed": failed,
        "report": payload,
    }
