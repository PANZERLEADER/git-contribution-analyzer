from __future__ import annotations

from dataclasses import dataclass
from typing import Any

COLLABORATION_RULE_VERSION = "collaboration-signals-v1"
OWNERSHIP_RULE_VERSION = "ownership-signals-v1"


@dataclass(frozen=True, slots=True)
class InsightsCommitInput:
    """供纯领域观察引擎消费的单个已索引落地提交输入(不含源码 diff)."""

    commit_hash: str
    author_key: str
    body: str
    is_merge: bool
    delivery_status: str
    paths: tuple[str, ...]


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
class RepositoryInsightsReport:
    """仓库协同轨迹与知识分布观察报告(observation-only, 零排名)."""

    repository_name: str
    language: str
    since: str | None
    until: str | None
    collaboration: CollaborationSummary
    ownership: OwnershipSummary
    gaps: tuple[str, ...]
    disclaimers: tuple[str, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": "1.0",
            "reportType": "REPOSITORY_INSIGHTS",
            "ruleVersions": {
                "collaboration": COLLABORATION_RULE_VERSION,
                "ownership": OWNERSHIP_RULE_VERSION,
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
            "gaps": list(self.gaps),
            "disclaimers": list(self.disclaimers),
        }
