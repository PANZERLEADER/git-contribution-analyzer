from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from git_contribution_analyzer.domain.models.recap import (
    RecapItemEntry,
    RecapPreviousTotals,
    RecapScope,
    RecapStructuralObservation,
    RecapTotals,
)
from git_contribution_analyzer.domain.services.recap_rules import (
    build_recap_report,
    resolve_recap_window,
)

ROOT = Path(__file__).parents[2]


def _load_schema() -> dict[str, Any]:
    return json.loads((ROOT / "schemas/recap/v1.json").read_text(encoding="utf-8"))


def _sample_recap_payload(report_type: str = "RECAP") -> dict[str, Any]:
    window = resolve_recap_window(
        "today",
        reference_now=datetime(2026, 7, 17, 16, 30, tzinfo=UTC),
    )
    report = build_recap_report(
        report_type=report_type,
        window=window,
        scope=RecapScope(
            mode="PORTFOLIO" if report_type == "PORTFOLIO_RECAP" else "REPOSITORY",
            name="demo-scope",
            repositories=2 if report_type == "PORTFOLIO_RECAP" else 1,
            matched_repositories=1,
        ),
        person_name="Alice",
        totals=RecapTotals(
            commits=4,
            delivered_commits=3,
            authored_only_commits=1,
            completed_items=2,
            pending_items=1,
            rework_items=0,
            integration_items=1,
        ),
        previous_totals=RecapPreviousTotals(
            commits=2,
            delivered_commits=2,
            authored_only_commits=0,
            completed_items=1,
            pending_items=0,
        ),
        items=(
            RecapItemEntry(
                repo_key="core-api",
                group="platform",
                item_id="ITEM-001",
                title="Add idempotent payment retry guard",
                evidence_ids=("EV-001", "EV-002"),
                commits=3,
                pending=False,
                difficulty="HIGH_RISK",
                size="M",
            ),
            RecapItemEntry(
                repo_key="core-api",
                group="platform",
                item_id="ITEM-002",
                title="WIP webhook circuit breaker",
                evidence_ids=("EV-003",),
                commits=1,
                pending=True,
            ),
        ),
        structural_observation=RecapStructuralObservation(
            hotspot_signal_repositories=1,
            coupling_signal_repositories=0,
        ),
    )
    return report.to_schema_dict()


def test_recap_schema_accepts_repository_and_portfolio_payloads() -> None:
    schema = _load_schema()
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)

    validator.validate(_sample_recap_payload("RECAP"))
    validator.validate(_sample_recap_payload("PORTFOLIO_RECAP"))


def test_recap_schema_rejects_scoring_structural_observation() -> None:
    schema = _load_schema()
    validator = jsonschema.Draft202012Validator(schema)
    payload = _sample_recap_payload("RECAP")
    payload["structuralObservation"]["affectsDifficultyRankingOrResume"] = True

    with pytest.raises(jsonschema.ValidationError):
        validator.validate(payload)


def test_recap_schema_rejects_email_in_person_and_empty_evidence_ids() -> None:
    schema = _load_schema()
    validator = jsonschema.Draft202012Validator(schema)

    with_email = _sample_recap_payload("RECAP")
    with_email["person"]["email"] = "alice@example.com"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(with_email)

    empty_ev = _sample_recap_payload("RECAP")
    empty_ev["deliveredHighlights"][0]["evidenceIds"] = []
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(empty_ev)


def test_recap_schema_rejects_unknown_granularity() -> None:
    schema = _load_schema()
    validator = jsonschema.Draft202012Validator(schema)
    payload = _sample_recap_payload("RECAP")
    payload["window"]["granularity"] = "yearly"

    with pytest.raises(jsonschema.ValidationError):
        validator.validate(payload)
