"""Shared FastAPI dependencies for DB sessions, authentication, and scoped RBAC.

Authorization model:
- `get_current_claims()` delegates strictly to the existing ES256 JWKS verifier
  in `app.core.security`.
- `get_current_user()` resolves `TokenClaims.sub` to an active `User` row and
  rejects unregistered or inactive accounts with HTTP `401`.
- Farm- and cooperative-scoped checks return `404` when the target resource is
  missing, inactive, or lacks an active membership (preventing cross-tenant
  existence leakage) and `403` when an active member lacks the required role.
- `platform_admin` is strictly a governance role and never automatically
  satisfies farm-level membership or clinical role requirements.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass
import uuid

from fastapi import Depends, Header, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.core.security import (
    AuthError,
    TokenClaims,
    extract_bearer_token,
    verify_access_token,
)
from app.db.session import get_db
from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)
from app.repositories import identity as identity_repo

_MAX_REQUEST_ID_LENGTH = 128
_BEARER_HEADERS = {"WWW-Authenticate": "Bearer"}


@dataclass(frozen=True)
class FarmAccess:
    """Resolved active user, farm, and active farm membership context."""

    user: User
    farm: Farm
    membership: FarmMembership


@dataclass(frozen=True)
class CooperativeAccess:
    """Resolved active user, cooperative, and optional active membership context."""

    user: User
    cooperative: Cooperative
    membership: CooperativeMembership | None


def get_request_id(
    x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
) -> str:
    """Return a sanitized correlation ID from `X-Request-ID` or generate a UUID4."""
    if x_request_id:
        candidate = x_request_id.strip()
        if candidate and len(candidate) <= _MAX_REQUEST_ID_LENGTH and candidate.isprintable():
            return candidate
    return str(uuid.uuid4())


def get_current_claims(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> TokenClaims:
    """Extract and verify the incoming Supabase ES256 Bearer JWT."""
    try:
        token = extract_bearer_token(authorization)
        return verify_access_token(token)
    except AuthError as exc:
        headers = _BEARER_HEADERS if exc.status_code == status.HTTP_401_UNAUTHORIZED else None
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
            headers=headers,
        ) from exc


def get_current_user(
    claims: TokenClaims = Depends(get_current_claims),
    db: Session = Depends(get_db),
) -> User:
    """Resolve verified JWT `sub` to an active VeriHerd `User` or raise `401`."""
    user = identity_repo.get_user_by_auth_subject(db, claims.sub)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication account is unregistered or inactive.",
            headers=_BEARER_HEADERS,
        )
    return user


def require_platform_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Require `platform_role == 'platform_admin'` for governance-only routes."""
    if current_user.platform_role != "platform_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator privileges are required.",
        )
    return current_user


def _get_active_farm_and_membership(
    db: Session,
    user_id: uuid.UUID,
    farm_id: uuid.UUID,
) -> tuple[Farm, FarmMembership]:
    """Fetch active farm + caller's active membership, or raise `404`."""
    farm = identity_repo.get_active_farm_by_id(db, farm_id)
    if farm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farm not found.",
        )

    membership = identity_repo.get_farm_membership(db, user_id, farm_id)
    if membership is None or membership.status != "active":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farm not found.",
        )

    return farm, membership


def require_farm_membership(
    allowed_roles: Collection[str] | None = None,
) -> Callable[..., FarmAccess]:
    """Build a FastAPI dependency enforcing active farm membership and optional role."""
    role_set = frozenset(allowed_roles) if allowed_roles is not None else None

    def _dependency(
        farm_id: uuid.UUID = Path(...),
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> FarmAccess:
        farm, membership = _get_active_farm_and_membership(db, current_user.id, farm_id)
        if role_set is not None and membership.membership_role not in role_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient farm role for this action.",
            )
        return FarmAccess(user=current_user, farm=farm, membership=membership)

    return _dependency


def _get_active_cooperative_and_membership(
    db: Session,
    user_id: uuid.UUID,
    cooperative_id: uuid.UUID,
    *,
    allow_platform_admin: bool = False,
    is_platform_admin: bool = False,
) -> tuple[Cooperative, CooperativeMembership | None]:
    """Fetch active cooperative + caller's active membership, or raise `404`."""
    cooperative = identity_repo.get_active_cooperative_by_id(db, cooperative_id)
    if cooperative is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cooperative not found.",
        )

    membership = identity_repo.get_cooperative_membership(db, user_id, cooperative_id)
    if membership is not None and membership.status != "active":
        membership = None

    if membership is None and not (allow_platform_admin and is_platform_admin):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cooperative not found.",
        )

    return cooperative, membership


def require_cooperative_membership(
    allowed_roles: Collection[str] | None = None,
    *,
    allow_platform_admin: bool = False,
) -> Callable[..., CooperativeAccess]:
    """Build a FastAPI dependency enforcing active cooperative membership and role."""
    role_set = frozenset(allowed_roles) if allowed_roles is not None else None

    def _dependency(
        cooperative_id: uuid.UUID = Path(...),
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> CooperativeAccess:
        is_admin = current_user.platform_role == "platform_admin"
        cooperative, membership = _get_active_cooperative_and_membership(
            db,
            current_user.id,
            cooperative_id,
            allow_platform_admin=allow_platform_admin,
            is_platform_admin=is_admin,
        )
        if role_set is not None and not (allow_platform_admin and is_admin):
            if membership is None or membership.membership_role not in role_set:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient cooperative role for this action.",
                )
        return CooperativeAccess(
            user=current_user,
            cooperative=cooperative,
            membership=membership,
        )

    return _dependency


__all__ = [
    "CooperativeAccess",
    "FarmAccess",
    "get_current_claims",
    "get_current_user",
    "get_db",
    "get_request_id",
    "require_cooperative_membership",
    "require_farm_membership",
    "require_platform_admin",
]
