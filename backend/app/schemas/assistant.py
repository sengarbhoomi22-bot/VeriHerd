"""Pydantic schemas for the authenticated Vatasara AI Assistant chat API (Step 2)."""

from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

AssistantLanguage = Literal["en", "hi", "mr"]
AssistantMessageRole = Literal["user", "assistant"]


class AssistantHistoryMessage(BaseModel):
    """Single prior conversation turn supplied by the client for context."""

    model_config = ConfigDict(extra="forbid")

    role: AssistantMessageRole
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("History message content must not be empty.")
        return cleaned


class AssistantChatRequest(BaseModel):
    """Authenticated chat request with optional validated farm context selector."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=8000)
    language: AssistantLanguage = "en"
    farm_id: uuid.UUID | None = None
    history: list[AssistantHistoryMessage] = Field(default_factory=list, max_length=60)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message must not be empty or whitespace.")
        return cleaned


class AssistantChatResponse(BaseModel):
    """Normalized AI assistant chat response without internal provider metadata."""

    reply: str
    language: AssistantLanguage
    provider: str
    request_id: str
    context_used: bool = False
    citations: list[str] = Field(default_factory=list)
    farm_id: uuid.UUID | None = None


class AssistantStatusResponse(BaseModel):
    """Publicly safe readiness indicator for the authenticated assistant UI."""

    enabled: bool
    configured: bool
    provider: str


class AssistantTranscribeResponse(BaseModel):
    """Normalized speech-to-text response (never auto-submitted to chat)."""

    transcript: str
    language: AssistantLanguage
    provider: str
    request_id: str


class AssistantSpeakRequest(BaseModel):
    """Authenticated text-to-speech synthesis request (opt-in, never autoplay)."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=5000)
    language: AssistantLanguage = "en"

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("text must not be empty or whitespace.")
        return cleaned
