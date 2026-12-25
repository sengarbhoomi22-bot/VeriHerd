"""Pydantic schemas for intervention logs and drug declarations (Step 3 / Decision 4)."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

VerificationStatus = Literal["not_verified", "verified", "flagged"]
DrugDeclarationType = Literal[
    "intervention_drug_record",
    "zero_oxytocin_pledge",
    "withdrawal_notice",
    "other",
]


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


class InterventionCreate(BaseModel):
    """Record a performed intervention (no treatment recommendations or prescribing)."""

    model_config = ConfigDict(extra="forbid")

    reproductive_event_id: uuid.UUID | None = None
    recovery_case_id: uuid.UUID | None = None
    intervention_type: str = Field(min_length=1, max_length=80)
    clinical_reason: str = Field(min_length=1, max_length=2000)
    practitioner_user_id: uuid.UUID | None = None
    practitioner_reg_no: str | None = Field(default=None, max_length=100)
    pre_condition: str | None = Field(default=None, max_length=2000)
    outcome: str | None = Field(default=None, max_length=2000)
    prescription_file_id: uuid.UUID | None = None
    occurred_at: datetime

    _v_type = field_validator("intervention_type")(_strip_required)
    _v_reason = field_validator("clinical_reason")(_strip_required)
    _v_reg = field_validator("practitioner_reg_no")(_strip_optional)
    _v_pre = field_validator("pre_condition")(_strip_optional)
    _v_out = field_validator("outcome")(_strip_optional)
    _v_occ = field_validator("occurred_at")(_ensure_tz_aware)


class InterventionVerificationRequest(BaseModel):
    """Vet-only payload to verify or flag an intervention log."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    vet_verification_status: Literal["verified", "flagged"]


class InterventionResponse(BaseModel):
    """Intervention log response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    animal_id: uuid.UUID
    farm_id: uuid.UUID
    reproductive_event_id: uuid.UUID | None
    recovery_case_id: uuid.UUID | None
    intervention_type: str
    clinical_reason: str
    practitioner_user_id: uuid.UUID
    practitioner_reg_no: str | None
    pre_condition: str | None
    outcome: str | None
    prescription_file_id: uuid.UUID | None
    occurred_at: datetime
    recorded_by_user_id: uuid.UUID
    vet_verification_status: VerificationStatus
    verified_by_vet_id: uuid.UUID | None
    verified_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class InterventionListResponse(BaseModel):
    """Paginated list of animal intervention logs."""

    items: list[InterventionResponse]
    total: int
    limit: int
    offset: int


class DrugDeclarationCreate(BaseModel):
    """Create a farmer- or clinician-declared drug record (`not_verified` by default)."""

    model_config = ConfigDict(extra="forbid")

    declaration_type: DrugDeclarationType
    intervention_id: uuid.UUID | None = None
    drug_name: str | None = Field(default=None, max_length=160)
    dose_text: str | None = Field(default=None, max_length=160)
    route_text: str | None = Field(default=None, max_length=80)
    withdrawal_days: int | None = Field(default=None, ge=0)
    statement_text: str | None = Field(default=None, max_length=2000)
    declared_at: datetime | None = None

    _v_drug = field_validator("drug_name")(_strip_optional)
    _v_dose = field_validator("dose_text")(_strip_optional)
    _v_route = field_validator("route_text")(_strip_optional)
    _v_stmt = field_validator("statement_text")(_strip_optional)

    @field_validator("declared_at")
    @classmethod
    def check_declared_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_tz_aware(value)

    @model_validator(mode="after")
    def require_intervention_for_drug_record(self) -> "DrugDeclarationCreate":
        if (
            self.declaration_type == "intervention_drug_record"
            and self.intervention_id is None
        ):
            raise ValueError(
                "intervention_id is required when declaration_type is 'intervention_drug_record'."
            )
        return self


class DrugDeclarationVerificationRequest(BaseModel):
    """Vet-only payload to verify or flag a drug declaration."""

    model_config = ConfigDict(extra="forbid")

    verification_status: Literal["verified", "flagged"]


class DrugDeclarationResponse(BaseModel):
    """Drug declaration response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    farm_id: uuid.UUID
    intervention_id: uuid.UUID | None
    declaration_type: DrugDeclarationType
    drug_name: str | None
    dose_text: str | None
    route_text: str | None
    withdrawal_days: int | None
    statement_text: str | None
    declared_by_user_id: uuid.UUID
    declared_at: datetime
    verification_status: VerificationStatus
    verified_by_user_id: uuid.UUID | None
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DrugDeclarationListResponse(BaseModel):
    """Paginated list of farm drug declarations."""

    items: list[DrugDeclarationResponse]
    total: int
    limit: int
    offset: int
