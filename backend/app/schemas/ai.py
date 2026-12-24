"""Pydantic schemas for deterministic grounded AI lifetime health summaries."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

AiSummaryStatus = Literal[
    "completed",
    "insufficient_evidence",
    "rejected_ungrounded",
    "failed",
]


class AiSummaryCreate(BaseModel):
    """Request payload for a farm-scoped deterministic record summary."""

    model_config = ConfigDict(extra="forbid")

    question_text: str = Field(min_length=1, max_length=1000)

    @field_validator("question_text")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("question_text must not be empty or whitespace.")
        return cleaned


class AiSummaryResponse(BaseModel):
    """Grounded summary response with validated Event ID citations and disclaimer."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    animal_id: uuid.UUID
    farm_id: uuid.UUID
    requested_by_user_id: uuid.UUID
    question_text: str
    summary_text: str
    retrieval_method: str
    retrieval_scope: dict[str, Any]
    source_event_ids: list[str]
    is_insufficient_evidence: bool
    model_name: str | None
    disclaimer_label: str
    status: AiSummaryStatus
    created_at: datetime


class AiSummaryListResponse(BaseModel):
    """Paginated list of grounded AI summaries for an animal."""

    items: list[AiSummaryResponse]
    total: int
    limit: int
    offset: int
