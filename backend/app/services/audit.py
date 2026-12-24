"""Transactional audit-logging helper with defensive secret/PII redaction."""

from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.repositories.audit import add_audit_log

_REDACTED_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "secret",
        "api_key",
        "service_role_key",
        "supabase_service_role_key",
        "auth_subject",
        "signed_url",
    }
)


def _redact_snapshot(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """Strip sensitive keys recursively before persisting audit snapshots."""
    if payload is None:
        return None
    sanitized: dict[str, Any] = {}
    for key, value in payload.items():
        if key.lower() in _REDACTED_KEYS:
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = _redact_snapshot(value)
        elif isinstance(value, uuid.UUID):
            sanitized[key] = str(value)
        else:
            sanitized[key] = value
    return sanitized


def record_audit_event(
    db: Session,
    *,
    actor_user_id: uuid.UUID | None,
    actor_role_snapshot: str | None,
    entity_type: str,
    entity_id: str | uuid.UUID,
    action: str,
    farm_id: uuid.UUID | None = None,
    cooperative_id: uuid.UUID | None = None,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """Stage an immutable audit record within the caller's database transaction.

    Callers MUST commit after staging the domain mutation and audit entry
    together so a sensitive mutation can never succeed without its audit log.
    """
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_role_snapshot=actor_role_snapshot,
        farm_id=farm_id,
        cooperative_id=cooperative_id,
        entity_type=entity_type,
        entity_id=str(entity_id),
        action=action,
        old_value=_redact_snapshot(old_value),
        new_value=_redact_snapshot(new_value),
        request_id=request_id,
    )
    return add_audit_log(db, entry)
