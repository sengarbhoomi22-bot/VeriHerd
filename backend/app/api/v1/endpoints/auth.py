"""Authentication verification and idempotent identity provisioning endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_claims,
    get_current_user,
    get_db,
    get_request_id,
    is_coop_in_demo_scope,
    is_demo_claims,
    is_demo_user,
    is_farm_in_demo_scope,
)
from app.core.security import TokenClaims
from app.models.identity import User
from app.repositories import identity as identity_repo
from app.schemas.auth import (
    CooperativeMembershipSummary,
    CurrentUserResponse,
    FarmMembershipSummary,
    UserProvisionRequest,
)
from app.services import auth as auth_service
from app.services.exceptions import ServiceError

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _build_current_user_response(db: Session, user: User) -> CurrentUserResponse:
    demo = is_demo_user(user)
    farm_rows = [
        (m, f)
        for m, f in identity_repo.list_active_farm_memberships_for_user(db, user.id)
        if not demo or is_farm_in_demo_scope(user, f.id)
    ]
    coop_rows = [
        (m, c)
        for m, c in identity_repo.list_active_coop_memberships_for_user(db, user.id)
        if not demo or is_coop_in_demo_scope(user, c.id)
    ]

    return CurrentUserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        platform_role=user.platform_role,
        language_pref=user.language_pref,
        practitioner_license_no=user.practitioner_license_no,
        is_active=user.is_active,
        is_demo=demo,
        created_at=user.created_at,
        farm_memberships=[
            FarmMembershipSummary(
                membership_id=membership.id,
                farm_id=farm.id,
                farm_name=farm.name,
                membership_role=membership.membership_role,
                status="active",
            )
            for membership, farm in farm_rows
        ],
        cooperative_memberships=[
            CooperativeMembershipSummary(
                membership_id=membership.id,
                cooperative_id=coop.id,
                cooperative_name=coop.name,
                cooperative_code=coop.code,
                membership_role=membership.membership_role,
                status="active",
            )
            for membership, coop in coop_rows
        ],
    )


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    summary="Get authenticated user profile and active memberships",
    description=(
        "Returns the authenticated VeriHerd user's safe profile along with active "
        "farm and cooperative memberships. Never exposes `auth_subject`, tokens, "
        "or backend credentials."
    ),
)
def read_current_user(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CurrentUserResponse:
    """Return safe profile and active scoped memberships for the current user."""
    return _build_current_user_response(db, current_user)


@router.post(
    "/provision",
    response_model=CurrentUserResponse,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": CurrentUserResponse, "description": "Existing active user returned unchanged"}},
    summary="Idempotently provision a VeriHerd user from a verified Supabase identity",
    description=(
        "Creates a `standard` user row (with zero farm/cooperative/NGO memberships) "
        "linked to the verified ES256 JWT `sub` claim if one does not already exist. "
        "Returns `200 OK` unchanged if already provisioned and active, `401` if the "
        "account is inactive or the token is invalid, and `409` if the verified email "
        "already belongs to a different identity."
    ),
)
def provision_current_user(
    response: Response,
    payload: UserProvisionRequest | None = None,
    claims: TokenClaims = Depends(get_current_claims),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CurrentUserResponse:
    """Idempotently provision a standard VeriHerd user from verified JWT claims."""
    if is_demo_claims(claims):
        existing = identity_repo.get_user_by_auth_subject(db, claims.sub)
        if existing is None or not existing.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Demo account must be provisioned via the seed script.",
            )
        response.status_code = status.HTTP_200_OK
        return _build_current_user_response(db, existing)

    try:
        user, created = auth_service.provision_user_from_claims(
            db,
            claims=claims,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if exc.status_code == status.HTTP_401_UNAUTHORIZED
            else None
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
            headers=headers,
        ) from exc

    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return _build_current_user_response(db, user)
