from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

COLLABORATION_RULE_VERSION = "collaboration-signals-v1"
OWNERSHIP_RULE_VERSION = "ownership-signals-v1"
CHURN_RULE_VERSION = "churn-signals-v1"


@dataclass(frozen=True, slots=True)
class InsightsCommitInput:
    """供纯领域观察引擎消费的单个已索引落地提交输入(不含源码 diff)."""

    commit_hash: str
    author_key: str
    body: str
    is_merge: bool
    delivery_status: str
    paths: tuple[str, ...]
    authored_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CollaborationSummary:
    """协同署名与 AI 协同轨迹确定性统计(绝不泄露原始邮箱, 绝不改变工作量/难度)."""

    evaluated_landed_commits: int
    coauthored_commits: int
    coauthored_ratio: float
    ai_assisted_commits: int
    ai_assisted_ratio: float
    human_coauthored_commits: int
    reviewed_by_commits: int
    signed_off_commits: int
    ai_tools: dict[str, int]
    distinct_human_coauthors: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "evaluatedLandedCommits": self.evaluated_landed_commits,
            "coauthoredCommits": self.coauthored_commits,
            "coauthoredRatio": self.coauthored_ratio,
            "aiAssistedCommits": self.ai_assisted_commits,
            "aiAssistedRatio": self.ai_assisted_ratio,
            "humanCoauthoredCommits": self.human_coauthored_commits,
            "reviewedByCommits": self.reviewed_by_commits,
            "signedOffCommits": self.signed_off_commits,
            "aiTools": dict(sorted(self.ai_tools.items())),
            "distinctHumanCoauthors": self.distinct_human_coauthors,
        }


@dataclass(frozen=True, slots=True)
class ModuleOwnershipObservation:
    """单模块 Bus Factor 与知识孤岛观察(严禁输出个人排行榜或员工评分)."""

    module: str
    landed_commits: int
    distinct_contributors: int
    bus_factor: int
    top_share_ratio: float
    is_knowledge_silo: bool
    risk_level: str

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "module": self.module,
            "landedCommits": self.landed_commits,
            "distinctContributors": self.distinct_contributors,
            "busFactor": self.bus_factor,
            "topShareRatio": self.top_share_ratio,
            "isKnowledgeSilo": self.is_knowledge_silo,
            "riskLevel": self.risk_level,
        }


@dataclass(frozen=True, slots=True)
class OwnershipSummary:
    """仓库级 Bus Factor 与知识孤岛汇总(observation-only)."""

    repository_bus_factor: int
    distinct_contributors: int
    total_modules: int
    knowledge_silo_modules: int
    silo_ratio: float
    modules: tuple[ModuleOwnershipObservation, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "repositoryBusFactor": self.repository_bus_factor,
            "distinctContributors": self.distinct_contributors,
            "totalModules": self.total_modules,
            "knowledgeSiloModules": self.knowledge_silo_modules,
            "siloRatio": self.silo_ratio,
            "modules": [item.to_schema_dict() for item in self.modules],
        }


@dataclass(frozen=True, slots=True)
class ChurnFileObservation:
    """单文件短期返工热点观察(同一路径在短期窗口内反复被修改)."""

    path: str
    total_touches: int
    short_term_churn_touches: int
    churn_ratio: float

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "totalTouches": self.total_touches,
            "shortTermChurnTouches": self.short_term_churn_touches,
            "churnRatio": self.churn_ratio,
        }


@dataclass(frozen=True, slots=True)
class ChurnSummary:
    """短期代码返工与稳定交付率观察(observation-only, 绝不影响工作量/难度)."""

    churn_window_days: int
    evaluated_file_touches: int
    short_term_churn_touches: int
    churn_ratio: float
    stable_delivery_ratio: float
    hot_churn_paths: tuple[ChurnFileObservation, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "churnWindowDays": self.churn_window_days,
            "evaluatedFileTouches": self.evaluated_file_touches,
            "shortTermChurnTouches": self.short_term_churn_touches,
            "churnRatio": self.churn_ratio,
            "stableDeliveryRatio": self.stable_delivery_ratio,
            "hotChurnPaths": [item.to_schema_dict() for item in self.hot_churn_paths],
        }


@dataclass(frozen=True, slots=True)
class RepositoryInsightsReport:
    """仓库协同轨迹、知识分布与短期返工观察报告(observation-only, 零排名)."""

    repository_name: str
    language: str
    since: str | None
    until: str | None
    collaboration: CollaborationSummary
    ownership: OwnershipSummary
    churn: ChurnSummary
    gaps: tuple[str, ...]
    disclaimers: tuple[str, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": "2.0",
            "reportType": "REPOSITORY_INSIGHTS",
            "ruleVersions": {
                "collaboration": COLLABORATION_RULE_VERSION,
                "ownership": OWNERSHIP_RULE_VERSION,
                "churn": CHURN_RULE_VERSION,
            },
            "observationOnly": True,
            "automaticDifficultyPromotion": False,
            "repositoryName": self.repository_name,
            "language": self.language,
            "window": {
                "since": self.since,
                "until": self.until,
            },
            "collaboration": self.collaboration.to_schema_dict(),
            "ownership": self.ownership.to_schema_dict(),
            "churn": self.churn.to_schema_dict(),
            "gaps": list(self.gaps),
            "disclaimers": list(self.disclaimers),
        }
