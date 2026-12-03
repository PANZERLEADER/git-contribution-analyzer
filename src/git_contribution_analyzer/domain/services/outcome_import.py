from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

_EVIDENCE_REF_RE = re.compile(r"(?:[A-Za-z0-9._-]+:)?EV-[A-Za-z0-9_-]+", re.IGNORECASE)
_TAG_RE = re.compile(r"(?<!\S)#([A-Za-z0-9_-]+)")
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+?)\s*$")


@dataclass(frozen=True, slots=True)
class OutcomeDraft:
    """从 Markdown / YAML / Forge 离线快照解析出的候选核验成果(纯确定性)."""

    text: str
    source: str
    verified_by: str
    verified_at: date
    kind: str = "OUTCOME"
    evidence_ids: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()


def parse_outcomes_from_markdown(
    markdown_text: str,
    *,
    default_source: str,
    default_verified_by: str,
    default_verified_at: date,
) -> tuple[OutcomeDraft, ...]:
    """从 Markdown 列表批量提取候选成果, 支持行内 [EV-xxx] 引用与 #tag 标签."""
    drafts: list[OutcomeDraft] = []
    for raw_line in markdown_text.splitlines():
        match = _BULLET_RE.match(raw_line)
        if not match:
            continue
        body = match.group(1).strip()
        if not body:
            continue
        evidence_ids = tuple(
            dict.fromkeys(
                (
                    f"{ref.split(':', 1)[0]}:{ref.split(':', 1)[1].upper()}"
                    if ":" in ref
                    else ref.upper()
                )
                for ref in _EVIDENCE_REF_RE.findall(body)
            )
        )
        tags = tuple(dict.fromkeys(m.group(1).lower() for m in _TAG_RE.finditer(body)))
        cleaned = _TAG_RE.sub("", body)
        cleaned = re.sub(r"\[(?:\s*(?:[A-Za-z0-9._-]+:)?EV-[A-Za-z0-9_-]+\s*,?\s*)+\]", "", cleaned)
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -·,;")
        if not cleaned:
            continue
        drafts.append(
            OutcomeDraft(
                text=cleaned,
                source=default_source,
                verified_by=default_verified_by,
                verified_at=default_verified_at,
                kind="OUTCOME",
                evidence_ids=evidence_ids,
                tags=tags,
            )
        )
    return tuple(drafts)


def parse_outcomes_from_yaml(
    raw_data: Any,
    *,
    default_source: str,
    default_verified_by: str,
    default_verified_at: date,
) -> tuple[OutcomeDraft, ...]:
    """从 YAML 文档(含 outcomes 列表或纯列表)提取候选核验成果."""
    entries: Any = raw_data.get("outcomes") if isinstance(raw_data, dict) else raw_data
    if not isinstance(entries, list):
        return ()
    drafts: list[OutcomeDraft] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        source = str(item.get("source") or default_source).strip() or default_source
        verified_by = (
            str(item.get("verifiedBy") or item.get("verified_by") or default_verified_by).strip()
            or default_verified_by
        )
        raw_date = item.get("verifiedAt") or item.get("verified_at")
        verified_at = default_verified_at
        if isinstance(raw_date, date):
            verified_at = raw_date
        elif isinstance(raw_date, str) and raw_date.strip():
            verified_at = date.fromisoformat(raw_date.strip()[:10])
        kind = str(item.get("kind") or "OUTCOME").strip().upper() or "OUTCOME"
        raw_evs = item.get("evidenceIds") or item.get("evidence_ids") or []
        evidence_ids = tuple(
            dict.fromkeys(str(ev).strip() for ev in raw_evs if str(ev).strip())
        ) if isinstance(raw_evs, list) else ()
        raw_tags = item.get("tags") or []
        tags = tuple(
            dict.fromkeys(str(tag).strip().lower() for tag in raw_tags if str(tag).strip())
        ) if isinstance(raw_tags, list) else ()
        drafts.append(
            OutcomeDraft(
                text=text,
                source=source,
                verified_by=verified_by,
                verified_at=verified_at,
                kind=kind,
                evidence_ids=evidence_ids,
                tags=tags,
            )
        )
    return tuple(drafts)


def _extract_iso_date(raw: Any, fallback: date) -> date:
    if isinstance(raw, str) and len(raw.strip()) >= 10:
        try:
            return date.fromisoformat(raw.strip()[:10])
        except ValueError:
            return fallback
    return fallback


def parse_forge_snapshot(
    payload: Any,
    *,
    source_name: str,
    default_verified_by: str,
    default_verified_at: date,
) -> tuple[OutcomeDraft, ...]:
    """离线解析本地导出的 GitHub/GitLab PR/MR Review 或 Release JSON 快照(零联网、零邮箱泄露)."""
    items: Any = payload
    if isinstance(payload, dict):
        for key in ("items", "pullRequests", "mergeRequests", "releases", "reviews", "data"):
            if isinstance(payload.get(key), list):
                items = payload[key]
                break
        else:
            items = [payload]
    if not isinstance(items, list):
        return ()

    drafts: list[OutcomeDraft] = []
    source_label = f"forge-snapshot:{source_name}"

    for entry in items:
        if not isinstance(entry, dict):
            continue
        # 1. Release 快照 (GitHub/GitLab release JSON: tag_name / tagName)
        tag_name = str(entry.get("tag_name") or entry.get("tagName") or "").strip()
        if tag_name:
            rel_name = str(entry.get("name") or tag_name).strip()
            when = _extract_iso_date(
                entry.get("published_at")
                or entry.get("publishedAt")
                or entry.get("released_at")
                or entry.get("created_at"),
                default_verified_at,
            )
            text = f"Published release {tag_name}: {rel_name}" if rel_name != tag_name else (
                f"Published release {tag_name}"
            )
            drafts.append(
                OutcomeDraft(
                    text=text,
                    source=source_label,
                    verified_by=default_verified_by,
                    verified_at=when,
                    kind="RELEASE",
                    tags=("forge", "release"),
                )
            )
            continue

        # 2. PR / MR 或 Code Review 快照
        title = str(entry.get("title") or "").strip()
        if not title:
            continue
        number = entry.get("number") or entry.get("iid")
        ref_prefix = f"#{number} " if number is not None else ""
        state = str(entry.get("state") or "").strip().upper()
        review_decision = str(
            entry.get("reviewDecision") or entry.get("review_state") or ""
        ).strip().upper()
        is_review = bool(entry.get("isReview")) or review_decision in {
            "APPROVED",
            "CHANGES_REQUESTED",
            "COMMENTED",
        }
        when = _extract_iso_date(
            entry.get("mergedAt")
            or entry.get("merged_at")
            or entry.get("submitted_at")
            or entry.get("updatedAt")
            or entry.get("updated_at")
            or entry.get("createdAt")
            or entry.get("created_at"),
            default_verified_at,
        )
        if is_review:
            verb = (
                f"Reviewed ({review_decision.lower()})"
                if review_decision
                else "Reviewed change"
            )
            drafts.append(
                OutcomeDraft(
                    text=f"{verb} {ref_prefix}{title}",
                    source=source_label,
                    verified_by=default_verified_by,
                    verified_at=when,
                    kind="REVIEW",
                    tags=("forge", "code-review"),
                )
            )
        else:
            status_note = f" [{state}]" if state else ""
            drafts.append(
                OutcomeDraft(
                    text=f"Delivered change {ref_prefix}{title}{status_note}",
                    source=source_label,
                    verified_by=default_verified_by,
                    verified_at=when,
                    kind="OUTCOME",
                    tags=("forge", "pr"),
                )
            )

    return tuple(drafts)
