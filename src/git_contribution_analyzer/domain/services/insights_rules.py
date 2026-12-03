from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from git_contribution_analyzer.domain.models.insights import (
    ChurnFileObservation,
    ChurnSummary,
    CollaborationSummary,
    InsightsCommitInput,
    ModuleOwnershipObservation,
    OwnershipSummary,
    RepositoryInsightsReport,
)

_TRAILER_RE = re.compile(
    r"^\s*(Co-authored-by|Reviewed-by|Signed-off-by|Acked-by|Tested-by|Assisted-by)\s*:\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_NAME_EMAIL_RE = re.compile(r"^(.*?)\s*<([^>]+)>\s*$")

_AI_AGENT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Claude", re.compile(r"\bclaude\b|@anthropic\.com", re.IGNORECASE)),
    ("GitHub Copilot", re.compile(r"\bcopilot\b|copilot@github\.com", re.IGNORECASE)),
    ("OpenAI Codex", re.compile(r"\bcodex\b|\bchatgpt\b|@openai\.com", re.IGNORECASE)),
    ("Gemini", re.compile(r"\bgemini\b|\bantigravity\b|gemini-code-assist", re.IGNORECASE)),
    ("Cursor", re.compile(r"\bcursor\b|cursoragent@cursor\.com", re.IGNORECASE)),
    ("Aider", re.compile(r"\baider\b|aider@aider\.chat", re.IGNORECASE)),
    ("Devin", re.compile(r"\bdevin\b|@cognition\.ai", re.IGNORECASE)),
    ("Amazon Q", re.compile(r"amazon\s*q|codewhisperer", re.IGNORECASE)),
)


def parse_commit_trailers(body: str) -> dict[str, list[tuple[str, str]]]:
    """从提交正文解析标准 Git trailers, 返回小写键 -> [(name, email)] 映射."""
    parsed: dict[str, list[tuple[str, str]]] = defaultdict(list)
    if not body:
        return parsed
    for match in _TRAILER_RE.finditer(body):
        key = match.group(1).strip().lower()
        raw_value = match.group(2).strip()
        identity_match = _NAME_EMAIL_RE.match(raw_value)
        if identity_match:
            name = identity_match.group(1).strip()
            email = identity_match.group(2).strip().lower()
        else:
            name = raw_value
            email = ""
        parsed[key].append((name, email))
    return parsed


def classify_ai_coauthor(name: str, email: str) -> str | None:
    """按确定性规则识别已知 AI Coding Agent 署名, 未命中则返回 None."""
    combined = f"{name} {email}".strip()
    if not combined:
        return None
    for label, pattern in _AI_AGENT_PATTERNS:
        if pattern.search(combined):
            return label
    return None


def _module_from_path(raw_path: str) -> str:
    normalized = raw_path.strip().replace("\\", "/").lstrip("/")
    if not normalized:
        return "(root)"
    parts = [part for part in normalized.split("/") if part]
    if len(parts) <= 1:
        return "(root)"
    if parts[0] in {"src", "packages", "apps", "services", "modules", "libs"} and len(parts) >= 3:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]


def compute_bus_factor(contributor_counts: Counter[str], *, coverage_threshold: float = 0.5) -> int:
    """计算达到指定提交覆盖阈值(默认 50%)所需的最小核心贡献者数量(Bus Factor)."""
    total = sum(contributor_counts.values())
    if total <= 0:
        return 0
    target = math.ceil(total * coverage_threshold)
    cumulative = 0
    count = 0
    for _, commits in contributor_counts.most_common():
        cumulative += commits
        count += 1
        if cumulative >= target:
            return count
    return count


def compute_churn_summary(
    eligible_commits: list[InsightsCommitInput],
    *,
    churn_window_days: int = 14,
    max_hot_paths: int = 10,
) -> ChurnSummary:
    """按时间顺序统计同一路径在 churn_window_days 天内被重复改动的短期返工率(observation-only)."""
    window = timedelta(days=max(1, churn_window_days))
    touches_by_path: dict[str, list[datetime | None]] = defaultdict(list)
    for commit in eligible_commits:
        for raw_path in set(commit.paths):
            normalized = raw_path.strip().replace("\\", "/")
            if normalized:
                touches_by_path[normalized].append(commit.authored_at)

    total_touches = 0
    churn_touches = 0
    hot_observations: list[ChurnFileObservation] = []

    for path, timestamps in touches_by_path.items():
        count = len(timestamps)
        total_touches += count
        dated = sorted(ts for ts in timestamps if ts is not None)
        path_churn = 0
        for idx in range(1, len(dated)):
            if dated[idx] - dated[idx - 1] <= window:
                path_churn += 1
        churn_touches += path_churn
        if path_churn > 0:
            hot_observations.append(
                ChurnFileObservation(
                    path=path,
                    total_touches=count,
                    short_term_churn_touches=path_churn,
                    churn_ratio=round(path_churn / count, 4),
                )
            )

    hot_observations.sort(
        key=lambda item: (-item.short_term_churn_touches, -item.total_touches, item.path)
    )
    churn_ratio = round(churn_touches / total_touches, 4) if total_touches else 0.0
    stable_ratio = round(1.0 - churn_ratio, 4) if total_touches else 1.0
    return ChurnSummary(
        churn_window_days=max(1, churn_window_days),
        evaluated_file_touches=total_touches,
        short_term_churn_touches=churn_touches,
        churn_ratio=churn_ratio,
        stable_delivery_ratio=stable_ratio,
        hot_churn_paths=tuple(hot_observations[:max_hot_paths]),
    )


def compute_repository_insights(
    commits: tuple[InsightsCommitInput, ...],
    *,
    repository_name: str,
    language: str = "zh-CN",
    since: str | None = None,
    until: str | None = None,
    extra_gaps: tuple[str, ...] = (),
    max_modules: int = 30,
    churn_window_days: int = 14,
) -> RepositoryInsightsReport:
    """基于已落地非 merge 提交计算协同署名轨迹与 Bus Factor 知识孤岛观察(纯确定性)."""
    eligible = [
        commit
        for commit in commits
        if not commit.is_merge and commit.delivery_status in {"LANDED", "RELEASED"}
    ]
    total_landed = len(eligible)

    coauthored_commits = 0
    ai_assisted_commits = 0
    human_coauthored_commits = 0
    reviewed_by_commits = 0
    signed_off_commits = 0
    ai_tool_counts: Counter[str] = Counter()
    human_coauthor_keys: set[str] = set()

    repo_contributors: Counter[str] = Counter()
    module_contributors: dict[str, Counter[str]] = defaultdict(Counter)
    module_commit_counts: Counter[str] = Counter()

    for commit in eligible:
        repo_contributors[commit.author_key] += 1
        trailers = parse_commit_trailers(commit.body)
        coauthors = trailers.get("co-authored-by", []) + trailers.get("assisted-by", [])
        if coauthors:
            coauthored_commits += 1
            seen_ai_in_commit: set[str] = set()
            has_human_coauthor = False
            for name, email in coauthors:
                ai_label = classify_ai_coauthor(name, email)
                if ai_label is not None:
                    seen_ai_in_commit.add(ai_label)
                else:
                    has_human_coauthor = True
                    dedup_key = email or name.casefold()
                    if dedup_key:
                        human_coauthor_keys.add(dedup_key)
            if seen_ai_in_commit:
                ai_assisted_commits += 1
                for label in sorted(seen_ai_in_commit):
                    ai_tool_counts[label] += 1
            if has_human_coauthor:
                human_coauthored_commits += 1
        if trailers.get("reviewed-by"):
            reviewed_by_commits += 1
        if trailers.get("signed-off-by"):
            signed_off_commits += 1

        touched_modules = {_module_from_path(path) for path in commit.paths}
        for module in touched_modules:
            module_commit_counts[module] += 1
            module_contributors[module][commit.author_key] += 1

    coauthored_ratio = round(coauthored_commits / total_landed, 4) if total_landed else 0.0
    ai_assisted_ratio = round(ai_assisted_commits / total_landed, 4) if total_landed else 0.0

    collaboration = CollaborationSummary(
        evaluated_landed_commits=total_landed,
        coauthored_commits=coauthored_commits,
        coauthored_ratio=coauthored_ratio,
        ai_assisted_commits=ai_assisted_commits,
        ai_assisted_ratio=ai_assisted_ratio,
        human_coauthored_commits=human_coauthored_commits,
        reviewed_by_commits=reviewed_by_commits,
        signed_off_commits=signed_off_commits,
        ai_tools=dict(ai_tool_counts),
        distinct_human_coauthors=len(human_coauthor_keys),
    )

    module_observations: list[ModuleOwnershipObservation] = []
    for module, commit_count in module_commit_counts.items():
        contrib_counter = module_contributors[module]
        bus_factor = compute_bus_factor(contrib_counter)
        top_commits = contrib_counter.most_common(1)[0][1] if contrib_counter else 0
        top_share = round(top_commits / commit_count, 4) if commit_count else 0.0
        is_silo = bus_factor == 1 and commit_count >= 3
        if is_silo and top_share >= 0.8:
            risk_level = "HIGH"
        elif is_silo or (bus_factor == 1 and commit_count >= 1):
            risk_level = "MODERATE"
        else:
            risk_level = "LOW"
        module_observations.append(
            ModuleOwnershipObservation(
                module=module,
                landed_commits=commit_count,
                distinct_contributors=len(contrib_counter),
                bus_factor=bus_factor,
                top_share_ratio=top_share,
                is_knowledge_silo=is_silo,
                risk_level=risk_level,
            )
        )

    risk_order = {"HIGH": 0, "MODERATE": 1, "LOW": 2}
    module_observations.sort(
        key=lambda item: (risk_order[item.risk_level], -item.landed_commits, item.module)
    )

    total_modules = len(module_observations)
    silo_count = sum(1 for item in module_observations if item.is_knowledge_silo)
    silo_ratio = round(silo_count / total_modules, 4) if total_modules else 0.0

    ownership = OwnershipSummary(
        repository_bus_factor=compute_bus_factor(repo_contributors),
        distinct_contributors=len(repo_contributors),
        total_modules=total_modules,
        knowledge_silo_modules=silo_count,
        silo_ratio=silo_ratio,
        modules=tuple(module_observations[:max_modules]),
    )

    gaps = list(extra_gaps)
    if total_landed == 0:
        gaps.append(
            "No non-merge landed/released commits were found in the selected window."
        )
    elif total_landed < 10:
        gaps.append(
            "Fewer than 10 landed commits in scope; Bus Factor and silo signals may be noisy."
        )

    is_zh = language.lower().startswith("zh")
    disclaimers = (
        (
            "本报告仅用于工程协作与知识分布观察(observation-only), "
            "不改变工作量、工程难度、排名、简历声明上限或 LLM 上下文。",
            "Bus Factor 与知识孤岛用于辅助识别模块维护风险与交接缺口, "
            "不代表个人绩效或贡献排名, 且不含原始邮箱。",
            "AI 协同轨迹仅基于提交正文中的显式 Co-authored-by / Assisted-by trailer 统计, "
            "不推断未署名的工具使用情况。",
        )
        if is_zh
        else (
            "Observation-only signals: collaboration and ownership metrics never alter workload, "
            "difficulty, ranking, resume claim caps, or LLM context.",
            "Bus Factor and knowledge silos highlight maintenance concentration risks only; "
            "no individual rankings, scores, or raw emails are emitted.",
            "AI-assisted counts reflect explicit Co-authored-by / Assisted-by Git trailers only "
            "and do not infer unattributed tool usage.",
        )
    )

    churn = compute_churn_summary(eligible, churn_window_days=churn_window_days)

    return RepositoryInsightsReport(
        repository_name=repository_name,
        language=language,
        since=since,
        until=until,
        collaboration=collaboration,
        ownership=ownership,
        churn=churn,
        gaps=tuple(gaps),
        disclaimers=disclaimers,
    )
