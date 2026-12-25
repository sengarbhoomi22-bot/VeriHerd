"""Idempotent user provisioning from verified Supabase Auth identities.

Security invariants:
- Accepts only a verified `TokenClaims` object from ES256 JWKS verification.
- Always creates new users with `platform_role='standard'`, `is_active=True`,
  and zero farm/cooperative/NGO memberships.
- Never modifies existing users' roles, active state, email, or memberships.
- Never reactivates a deactivated (`is_active=False`) account (fails closed `401`).
- Never links/merges accounts across different `auth_subject` values by email
  (raises `409 Conflict` to prevent account takeover).
- Handles concurrent duplicate provisioning via the DB unique constraint on
  `auth_subject` (`IntegrityError` rollback + re-read).
- Stages an immutable `AuditLog` entry in the same transaction without storing
  `auth_subject`, tokens, or secrets.
"""

from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import TokenClaims
from app.models.identity import User
from app.repositories import identity as identity_repo
from app.schemas.auth import UserProvisionRequest
from app.services.audit import record_audit_event
from app.services.exceptions import ConflictError, ServiceError

_DEFAULT_FULL_NAME = "VeriHerd User"
_MAX_FULL_NAME_LENGTH = 160
_MAX_EMAIL_LENGTH = 255


def _user_provision_snapshot(user: User) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "platform_role": user.platform_role,
        "language_pref": user.language_pref,
        "is_active": user.is_active,
        "has_email": user.email is not None,
    }


def _resolve_email(claims: TokenClaims) -> str | None:
    if not claims.email:
        return None
    normalized = claims.email.strip().lower()
    if not normalized or len(normalized) > _MAX_EMAIL_LENGTH:
        return None
    return normalized


def _resolve_full_name(
    claims: TokenClaims,
    payload: UserProvisionRequest | None,
    email: str | None,
) -> str:
    if payload is not None and payload.full_name:
        return payload.full_name[:_MAX_FULL_NAME_LENGTH]
    if claims.full_name:
        return claims.full_name[:_MAX_FULL_NAME_LENGTH]
    if email and "@" in email:
        local_part = email.split("@", 1)[0].strip()
        if local_part:
            return local_part[:_MAX_FULL_NAME_LENGTH]
    return _DEFAULT_FULL_NAME


def _ensure_existing_user_active(user: User) -> User:
    if not user.is_active:
        raise ServiceError(
            "Authentication account is inactive.",
            status_code=401,
        )
    return user


def provision_user_from_claims(
    db: Session,
    *,
    claims: TokenClaims,
    payload: UserProvisionRequest | None = None,
    request_id: str,
) -> tuple[User, bool]:
    """Idempotently provision a VeriHerd `User` row from verified JWT claims.

    Returns:
        `(user, created)` where `created` is `True` when a new row was inserted
        and `False` when an existing active row was returned unchanged.
    """
    existing = identity_repo.get_user_by_auth_subject(db, claims.sub)
    if existing is not None:
        return _ensure_existing_user_active(existing), False

    email = _resolve_email(claims)
    if email is not None:
        email_owner = identity_repo.get_user_by_email_ci(db, email)
        if email_owner is not None:
            raise ConflictError(
                "An account with this email is already registered under a different identity."
            )

    full_name = _resolve_full_name(claims, payload, email)
    language_pref = (
        payload.language_pref
        if payload is not None and payload.language_pref is not None
        else "en"
    )

    user = User(
        auth_subject=claims.sub,
        full_name=full_name,
        email=email,
        phone=None,
        platform_role="standard",
        language_pref=language_pref,
        practitioner_license_no=None,
        is_active=True,
    )

    try:
        db.add(user)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=user.id,
            actor_role_snapshot="standard",
            entity_type="user",
            entity_id=user.id,
            action="provision",
            old_value=None,
            new_value=_user_provision_snapshot(user),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raced = identity_repo.get_user_by_auth_subject(db, claims.sub)
        if raced is not None:
            return _ensure_existing_user_active(raced), False
        raise ConflictError(
            "An account with this email is already registered under a different identity."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(user)
    return user, True
