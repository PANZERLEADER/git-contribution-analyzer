from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ClaimAuditEvidenceRecord:
    evidence_id: str
    repo_key: str
    delivery_statuses: tuple[str, ...]
    summary: str = ""


@dataclass(frozen=True, slots=True)
class ClaimAuditFinding:
    code: str
    severity: str  # "BLOCKED" | "WARNING"
    message: str
    suggestion: str

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "suggestion": self.suggestion,
        }


@dataclass(frozen=True, slots=True)
class AuditedClaimItem:
    line_number: int
    text: str
    status: str  # "VERIFIED" | "WARNING" | "BLOCKED"
    evidence_ids: tuple[str, ...]
    outcome_ids: tuple[str, ...]
    findings: tuple[ClaimAuditFinding, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "lineNumber": self.line_number,
            "text": self.text,
            "status": self.status,
            "evidenceIds": list(self.evidence_ids),
            "outcomeIds": list(self.outcome_ids),
            "findings": [item.to_schema_dict() for item in self.findings],
        }


@dataclass(frozen=True, slots=True)
class ClaimAuditSummary:
    total_claims: int
    verified_claims: int
    warning_claims: int
    blocked_claims: int
    compliance_rate: float
    issues_by_code: tuple[tuple[str, int], ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "totalClaims": self.total_claims,
            "verifiedClaims": self.verified_claims,
            "warningClaims": self.warning_claims,
            "blockedClaims": self.blocked_claims,
            "complianceRate": self.compliance_rate,
            "issuesByCode": dict(self.issues_by_code),
        }


@dataclass(frozen=True, slots=True)
class ClaimAuditReport:
    generated_at: str
    scope_mode: str  # "REPOSITORY" | "PORTFOLIO"
    scope_name: str
    summary: ClaimAuditSummary
    claims: tuple[AuditedClaimItem, ...]
    disclaimers: tuple[str, ...]
    warnings: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.summary.blocked_claims == 0

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": "1.0",
            "ruleVersion": "claim-audit-rules-v1",
            "reportType": "CLAIM_AUDIT",
            "ok": self.ok,
            "generatedAt": self.generated_at,
            "scope": {
                "mode": self.scope_mode,
                "name": self.scope_name,
            },
            "summary": self.summary.to_schema_dict(),
            "claims": [claim.to_schema_dict() for claim in self.claims],
            "disclaimers": list(self.disclaimers),
            "warnings": list(self.warnings),
        }
