"""Pydantic schemas for inspector field checks, passports (JSON-only), and consents."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FieldCheckType = Literal[
    "routine_audit",
    "flagged_case_review",
    "drug_spot_check",
    "calf_adoption_check",
]
FieldCheckOutcome = Literal[
    "verified",
    "needs_followup",
    "not_verified",
    "escalated",
]
PassportStatus = Literal["active", "superseded", "revoked"]
ConsentStatus = Literal["active", "revoked", "expired"]

ALLOWED_PASSPORT_SCOPE_SECTIONS: frozenset[str] = frozenset({"summary"})


def normalize_shared_scope(shared_scope: Any) -> list[str]:
    """Validate and normalize `passport_consents.shared_scope`.

    Only the repository's approved scope format `{"sections": [...]}` with
    allowlisted string entries is accepted. Missing, malformed, empty, extra-key,
    or unknown scopes raise `ValueError` so callers fail closed.
    """
    if not isinstance(shared_scope, dict):
        raise ValueError("shared_scope must be an object containing a 'sections' list.")
    if set(shared_scope.keys()) != {"sections"}:
        raise ValueError("shared_scope must contain only the 'sections' key.")
    sections = shared_scope["sections"]
    if not isinstance(sections, list) or not sections:
        raise ValueError("shared_scope.sections must be a non-empty list.")

    normalized: set[str] = set()
    for item in sections:
        if not isinstance(item, str) or item != item.strip() or not item:
            raise ValueError("shared_scope.sections entries must be non-empty strings.")
        if item not in ALLOWED_PASSPORT_SCOPE_SECTIONS:
            raise ValueError(f"Unsupported passport consent scope: {item!r}.")
        normalized.add(item)
    return sorted(normalized)


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be empty or whitespace.")
    return cleaned


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _ensure_tz_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must include timezone information.")
    return value


class FieldCheckCreate(BaseModel):
    """Append-only inspector field check report."""

    model_config = ConfigDict(extra="forbid")

    check_type: FieldCheckType
    linked_case_id: uuid.UUID | None = None
    linked_animal_id: uuid.UUID | None = None
    linked_declaration_id: uuid.UUID | None = None
    checked_at: datetime
    findings: str = Field(min_length=1, max_length=4000)
    outcome_status: FieldCheckOutcome
    evidence_file_id: uuid.UUID | None = None

    _v_findings = field_validator("findings")(_strip_required)
    _v_checked = field_validator("checked_at")(_ensure_tz_aware)


class FieldCheckResponse(BaseModel):
    """Append-only field check response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    farm_id: uuid.UUID
    inspector_user_id: uuid.UUID
    check_type: FieldCheckType
    linked_case_id: uuid.UUID | None
    linked_animal_id: uuid.UUID | None
    linked_declaration_id: uuid.UUID | None
    checked_at: datetime
    findings: str
    outcome_status: FieldCheckOutcome
    evidence_file_id: uuid.UUID | None
    created_at: datetime


class FieldCheckListResponse(BaseModel):
    """Paginated list of farm field checks."""

    items: list[FieldCheckResponse]
    total: int
    limit: int
    offset: int


class WelfarePassportCreate(BaseModel):
    """Create a JSON-snapshot-only Digital Welfare Passport (Decision 3)."""

    model_config = ConfigDict(extra="forbid")

    rule_version_id: uuid.UUID | None = None
    expires_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=1000)

    _clean_notes = field_validator("notes")(_strip_optional)

    @field_validator("expires_at")
    @classmethod
    def check_expires_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_tz_aware(value)


class WelfarePassportResponse(BaseModel):
    """Digital Welfare Passport metadata response (no PDF bytes or signed URLs)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    animal_id: uuid.UUID
    farm_id: uuid.UUID
    passport_code: str
    pdf_file_id: uuid.UUID | None
    snapshot_payload: dict[str, Any]
    rule_version_id: uuid.UUID | None
    status: PassportStatus
    generated_by_user_id: uuid.UUID
    generated_at: datetime
    expires_at: datetime | None


class SharedWelfarePassportResponse(BaseModel):
    """Redacted Digital Welfare Passport response for consent-based shared reads.

    Intentionally omits private top-level identifiers (`animal_id`, `farm_id`,
    `generated_by_user_id`, `rule_version_id`, `pdf_file_id`) so the shared
    envelope matches the consent boundary enforced on `snapshot_payload`.
    """

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    passport_code: str
    snapshot_payload: dict[str, Any]
    status: PassportStatus
    generated_at: datetime
    expires_at: datetime | None


class PassportConsentCreate(BaseModel):
    """Explicit owner-granted sharing consent decoupled from animal transfers."""

    model_config = ConfigDict(extra="forbid")

    recipient_user_id: uuid.UUID | None = None
    recipient_farm_id: uuid.UUID | None = None
    recipient_label: str | None = Field(default=None, max_length=200)
    shared_scope: dict[str, Any] = Field(default_factory=lambda: {"sections": ["summary"]})
    expires_at: datetime | None = None

    _clean_label = field_validator("recipient_label")(_strip_optional)

    @field_validator("shared_scope")
    @classmethod
    def check_shared_scope(cls, value: dict[str, Any]) -> dict[str, Any]:
        return {"sections": normalize_shared_scope(value)}

    @field_validator("expires_at")
    @classmethod
    def check_expires_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_tz_aware(value)

    @model_validator(mode="after")
    def require_recipient(self) -> "PassportConsentCreate":
        if (
            self.recipient_user_id is None
            and self.recipient_farm_id is None
            and self.recipient_label is None
        ):
            raise ValueError(
                "At least one of recipient_user_id, recipient_farm_id, or recipient_label is required."
            )
        return self


class PassportConsentRevokeRequest(BaseModel):
    """Explicit revocation payload for an active passport consent."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=1000)

    _clean_reason = field_validator("reason")(_strip_optional)


class PassportConsentResponse(BaseModel):
    """Passport consent response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    passport_id: uuid.UUID
    animal_id: uuid.UUID
    farm_id: uuid.UUID
    granted_by_user_id: uuid.UUID
    recipient_user_id: uuid.UUID | None
    recipient_farm_id: uuid.UUID | None
    recipient_label: str | None
    shared_scope: dict[str, Any]
    status: ConsentStatus
    granted_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    revoked_by_user_id: uuid.UUID | None
    revocation_reason: str | None
