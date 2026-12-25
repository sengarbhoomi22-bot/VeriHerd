"""Append-only repository helper for `audit_logs`."""

from sqlalchemy.orm import Session

from app.models.audit import AuditLog


def add_audit_log(db: Session, entry: AuditLog) -> AuditLog:
    """Stage an append-only `AuditLog` row in the caller's active transaction."""
    db.add(entry)
    return entry
