from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Final

from git_contribution_analyzer.domain.models.claim_audit import (
    AuditedClaimItem,
    ClaimAuditEvidenceRecord,
    ClaimAuditFinding,
    ClaimAuditReport,
    ClaimAuditSummary,
)

CLAIM_AUDIT_RULE_VERSION: Final[str] = "claim-audit-rules-v1"

_PREFIXED_EV_RE = re.compile(r"([A-Za-z0-9_.-]+):(EV-\d+(?:/EV-\d+)*)")
_BARE_EV_RE = re.compile(r"(?<![:/A-Za-z0-9_-])(EV-\d+)")
_OUTCOME_ID_RE = re.compile(r"\b(OUT-\d+)\b", re.IGNORECASE)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")

# 常见无佐证量化指标模式(百分比、延迟/吞吐/倍数/金额及中文量化表达)
_METRIC_RE = re.compile(
    r"(?:"
    r"\b\d+(?:\.\d+)?%"
    r"|\b\d+(?:\.\d+)?\s*(?:ms|sec|secs|seconds|x|qps|rps|tps|mb/s|gb/s)\b"
    r"|\$\d+(?:[.,]\d+)?[kmb]?"
    r"|(?:提升|降低|减少|缩短|加快|节省|增长|下降)\s*\d+(?:\.\d+)?\s*(?:%|倍|ms|秒|万|亿)?"
    r")",
    re.IGNORECASE,
)

# 越级主导措辞(纯 Git 证据绝不解锁 LED 级别)
_LEADERSHIP_RE = re.compile(
    r"(?:"
    r"\b(?:led|spearheaded|architected|directed|championed|owned\s+end[- ]to[- ]end)\b"
    r"|(?:主导|牵头|统筹负责|负责整体架构|独立负责全链路)"
    r")",
    re.IGNORECASE,
)

DEFAULT_AUDIT_DISCLAIMERS: Final[tuple[str, ...]] = (
    "Claim Audit checks draft bullets deterministically against indexed Git delivery statuses "
    "(LANDED/RELEASED vs AUTHORED_ONLY/REVERTED) and local outcomes.yml records.",
    "Pure Git evidence never unlocks LED claims; quantitative metrics require a verified "
    "OUT-xxx entry in outcomes.yml.",
    "Audit results stay local-only and omit raw author emails, host paths, and source diffs.",
)


def extract_draft_claims(markdown_text: str) -> tuple[tuple[int, str], ...]:
    """从 Markdown 或纯文本草稿中提取待审计声明条目及 1-based 行号."""
    claims: list[tuple[int, str]] = []
    in_code_fence = False

    for line_no, raw_line in enumerate(markdown_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence or not stripped:
            continue
        # 跳过标题、分割线、表格线、纯引用注脚与 HTML 注释
        if (
            stripped.startswith("#")
            or stripped.startswith(">")
            or stripped.startswith("|")
            or stripped.startswith("<!--")
            or set(stripped) <= {"-", "_", "*", "="}
        ):
            continue

        bullet_match = _BULLET_PREFIX_RE.match(raw_line)
        if bullet_match:
            candidate = bullet_match.group(1).strip()
            if candidate:
                claims.append((line_no, candidate))
            continue

        # 非列表正文仅纳入具备一定语义长度的陈述句
        if len(stripped) >= 12:
            claims.append((line_no, stripped))

    return tuple(claims)


def audit_markdown_claims(
    *,
    markdown_text: str,
    scope_mode: str,
    scope_name: str,
    evidence_records: Sequence[ClaimAuditEvidenceRecord],
    known_repos: Sequence[str],
    verified_outcome_ids: Sequence[str],
    outcome_evidence_map: Mapping[str, Sequence[str]] | None = None,
    warnings: Sequence[str] = (),
    generated_at: datetime | None = None,
) -> ClaimAuditReport:
    """对简历/周报/述职草稿执行纯确定性防幻觉审计(4 道红线校验)."""
    is_portfolio = scope_mode == "PORTFOLIO"
    known_repo_set = {name.strip() for name in known_repos if name.strip()}
    valid_outcomes = {oid.strip().upper() for oid in verified_outcome_ids if oid.strip()}
    _ = outcome_evidence_map

    # 构建证据查询表
    records_by_qualified: dict[str, ClaimAuditEvidenceRecord] = {}
    records_by_bare: dict[str, ClaimAuditEvidenceRecord] = {}
    for rec in evidence_records:
        ev_upper = rec.evidence_id.strip().upper()
        q_key = f"{rec.repo_key}:{ev_upper}" if ":" not in ev_upper else ev_upper
        records_by_qualified[q_key] = rec
        bare_ev = ev_upper.split(":", maxsplit=1)[-1]
        records_by_bare.setdefault(bare_ev, rec)

    extracted = extract_draft_claims(markdown_text)
    audited_items: list[AuditedClaimItem] = []
    issue_counter: Counter[str] = Counter()

    for line_no, text in extracted:
        findings: list[ClaimAuditFinding] = []
        found_ev_ids: list[str] = []
        matched_records: list[ClaimAuditEvidenceRecord] = []

        # 1. 解析 <repoKey>:EV-xxx 引用
        for match in _PREFIXED_EV_RE.finditer(text):
            repo_key = match.group(1)
            for ev_part in match.group(2).split("/"):
                ev_norm = ev_part.upper()
                qualified = f"{repo_key}:{ev_norm}"
                found_ev_ids.append(qualified)
                if is_portfolio and repo_key not in known_repo_set:
                    findings.append(
                        ClaimAuditFinding(
                            code="UNKNOWN_REPOSITORY",
                            severity="BLOCKED",
                            message=f"Evidence reference uses unknown repository {repo_key!r}.",
                            suggestion="Use a valid repoKey declared in portfolio.yml.",
                        )
                    )
                    continue
                matched_rec = records_by_qualified.get(qualified)
                if matched_rec is None:
                    findings.append(
                        ClaimAuditFinding(
                            code="UNKNOWN_EVIDENCE_ID",
                            severity="BLOCKED",
                            message=f"Evidence ID {qualified!r} was not found in indexed GCA data.",
                            suggestion=(
                                "Replace with a real EV-xxx ID from `gca recap` or `gca brag`."
                            ),
                        )
                    )
                else:
                    matched_records.append(matched_rec)

        # 2. 解析裸 EV-xxx 引用
        for bare_match in _BARE_EV_RE.finditer(text):
            bare_ev = bare_match.group(1).upper()
            found_ev_ids.append(bare_ev)
            if is_portfolio:
                findings.append(
                    ClaimAuditFinding(
                        code="BARE_EVIDENCE_ID",
                        severity="BLOCKED",
                        message=f"Evidence ID {bare_ev!r} is missing required '<repoKey>:' prefix.",
                        suggestion="Qualify evidence references as `<repoKey>:EV-xxx`.",
                    )
                )
            else:
                bare_rec = records_by_bare.get(bare_ev)
                if bare_rec is None:
                    findings.append(
                        ClaimAuditFinding(
                            code="UNKNOWN_EVIDENCE_ID",
                            severity="BLOCKED",
                            message=f"Evidence ID {bare_ev!r} was not found in repository index.",
                            suggestion="Verify the EV-xxx ID against persisted GCA runs.",
                        )
                    )
                else:
                    matched_records.append(bare_rec)

        # 3. 交付状态检查: 拦截未合入 (AUTHORED_ONLY) 与已回滚 (REVERTED)
        for rec in matched_records:
            statuses = {s.upper() for s in rec.delivery_statuses if s}
            if not statuses:
                continue
            has_delivered = bool(statuses & {"LANDED", "RELEASED"})
            if not has_delivered or ("REVERTED" in statuses and not statuses & {"RELEASED"}):
                status_str = "/".join(sorted(statuses))
                findings.append(
                    ClaimAuditFinding(
                        code="UNMERGED_OR_REVERTED_EVIDENCE",
                        severity="BLOCKED",
                        message=(
                            f"Cited evidence {rec.evidence_id!r} maps to non-shipped status "
                            f"({status_str})."
                        ),
                        suggestion=(
                            "Move unmerged work to pending follow-ups or remove reverted changes "
                            "from shipped achievements."
                        ),
                    )
                )

        if not found_ev_ids:
            findings.append(
                ClaimAuditFinding(
                    code="MISSING_EVIDENCE_CITATION",
                    severity="WARNING",
                    message="Claim has no GCA evidence citation (`EV-xxx` or `<repoKey>:EV-xxx`).",
                    suggestion=(
                        "Attach a deterministic EV-xxx reference to make this claim auditable."
                    ),
                )
            )

        # 4. 解析并校验 OUT-xxx 核验成果引用
        cited_outcomes = tuple(
            dict.fromkeys(m.group(1).upper() for m in _OUTCOME_ID_RE.finditer(text))
        )
        valid_cited_outcomes: list[str] = []
        for oid in cited_outcomes:
            if oid not in valid_outcomes:
                findings.append(
                    ClaimAuditFinding(
                        code="UNKNOWN_OUTCOME_ID",
                        severity="BLOCKED",
                        message=f"Outcome ID {oid!r} does not exist in local outcomes.yml.",
                        suggestion="Record the verified metric via `gca outcome add` first.",
                    )
                )
            else:
                valid_cited_outcomes.append(oid)

        # 量化指标与越级主导声明必须显式引用 outcomes.yml 中存在的有效 OUT-xxx
        has_verified_outcome_citation = bool(valid_cited_outcomes)

        # 5. 无佐证量化指标拦截
        if _METRIC_RE.search(text) and not has_verified_outcome_citation:
            findings.append(
                ClaimAuditFinding(
                    code="UNVERIFIED_METRIC",
                    severity="BLOCKED",
                    message="Quantitative impact metric lacks a verified OUT-xxx outcome record.",
                    suggestion=(
                        "Bind this metric via `gca outcome add --evidence EV-xxx` "
                        "or remove the unverified number."
                    ),
                )
            )

        # 6. 纯 Git 越级宣称主导 (LED) 拦截
        if _LEADERSHIP_RE.search(text) and not has_verified_outcome_citation:
            findings.append(
                ClaimAuditFinding(
                    code="OVERCLAIMED_LEADERSHIP",
                    severity="BLOCKED",
                    message=(
                        "Leadership claim (LED-level wording) cannot be unlocked by pure Git "
                        "evidence alone."
                    ),
                    suggestion=(
                        "Downgrade phrasing to IMPLEMENTED/CONTRIBUTED or link a verified "
                        "OUT-xxx leadership record in outcomes.yml."
                    ),
                )
            )

        for finding in findings:
            issue_counter[finding.code] += 1

        if any(f.severity == "BLOCKED" for f in findings):
            status = "BLOCKED"
        elif findings:
            status = "WARNING"
        else:
            status = "VERIFIED"

        audited_items.append(
            AuditedClaimItem(
                line_number=line_no,
                text=text,
                status=status,
                evidence_ids=tuple(dict.fromkeys(found_ev_ids)),
                outcome_ids=cited_outcomes,
                findings=tuple(findings),
            )
        )

    total = len(audited_items)
    verified = sum(1 for item in audited_items if item.status == "VERIFIED")
    warning_cnt = sum(1 for item in audited_items if item.status == "WARNING")
    blocked = sum(1 for item in audited_items if item.status == "BLOCKED")
    compliance = round(verified / total, 4) if total > 0 else 1.0

    ts = (generated_at or datetime.now(UTC)).astimezone(UTC).isoformat()
    return ClaimAuditReport(
        generated_at=ts,
        scope_mode=scope_mode,
        scope_name=scope_name,
        summary=ClaimAuditSummary(
            total_claims=total,
            verified_claims=verified,
            warning_claims=warning_cnt,
            blocked_claims=blocked,
            compliance_rate=compliance,
            issues_by_code=tuple(sorted(issue_counter.items())),
        ),
        claims=tuple(audited_items),
        disclaimers=DEFAULT_AUDIT_DISCLAIMERS,
        warnings=tuple(warnings),
    )


_ZH_LED_RE = re.compile(r"(?:主导|牵头|负责整体|统筹架构|总体负责)")
_EN_LED_RE = re.compile(
    r"\b(led|spearheaded|architected|directed|owned\s+end-to-end)\b",
    re.IGNORECASE,
)


def build_safe_revision_suggestions(
    report: dict[str, Any],
    *,
    language: str = "zh-CN",
) -> list[dict[str, Any]]:
    """为审计未通过/有警告的声明纯确定性生成合规改写建议草稿(严守声明上限与证据链)."""
    is_zh = language.lower().startswith("zh")
    suggestions: list[dict[str, Any]] = []
    for claim in report.get("claims", []):
        if not isinstance(claim, dict):
            continue
        status = str(claim.get("status") or "")
        if status == "VERIFIED":
            continue
        original = str(claim.get("text") or "")
        findings = [item for item in claim.get("findings", []) if isinstance(item, dict)]
        codes = {str(item.get("code") or "") for item in findings}
        revised = original
        actions: list[str] = []

        if "OVERCLAIMED_LEADERSHIP" in codes:
            if _ZH_LED_RE.search(revised):
                revised = _ZH_LED_RE.sub("参与并实现", revised)
            elif _EN_LED_RE.search(revised):
                revised = _EN_LED_RE.sub("implemented", revised)
            actions.append(
                "已将越级主导措辞(LED)降级为实现/参与(IMPLEMENTED/CONTRIBUTED)"
                if is_zh
                else "Downgraded LED-level wording to IMPLEMENTED/CONTRIBUTED"
            )

        if "UNVERIFIED_METRIC" in codes:
            revised = _METRIC_RE.sub(
                "[待补充已核验指标 OUT-xxx]" if is_zh else "[VERIFIED_METRIC_OUT-xxx]",
                revised,
            )
            actions.append(
                "已移除无佐证量化数字, 请通过 `gca outcome add` 绑定 OUT-xxx 后再填写"
                if is_zh
                else "Replaced unbacked metric; bind via `gca outcome add` (OUT-xxx) before citing"
            )

        if "UNMERGED_EVIDENCE" in codes or "REVERTED_EVIDENCE" in codes:
            prefix = (
                "[待合入/已回滚, 建议移出已交付成果] "
                if is_zh
                else "[UNMERGED/REVERTED - remove from shipped claims] "
            )
            revised = prefix + revised
            actions.append(
                "涉及未合入或已回滚提交, 不应作为已上线成果写入简历"
                if is_zh
                else "References unmerged or reverted commits; exclude from shipped claims"
            )

        if "MISSING_EVIDENCE_CITATION" in codes:
            suffix = " [EV-xxx]"
            if suffix.strip() not in revised:
                revised = revised.rstrip() + suffix
            actions.append(
                "请补充真实已落地的 EV-xxx 或 <repoKey>:EV-xxx 证据编号"
                if is_zh
                else "Attach a deterministic EV-xxx or <repoKey>:EV-xxx citation"
            )

        if not actions:
            actions.append(
                "请核对并替换为本地 GCA 索引中真实存在的证据或成果编号"
                if is_zh
                else "Verify and replace with real evidence/outcome IDs from local GCA runs"
            )

        suggestions.append(
            {
                "lineNumber": int(claim.get("lineNumber", 0)),
                "status": status,
                "original": original,
                "suggested": revised,
                "appliedRules": sorted(codes),
                "notes": actions,
            }
        )
    return suggestions
