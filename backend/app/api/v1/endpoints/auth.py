"""Authentication verification endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db
from app.models.identity import User
from app.repositories import identity as identity_repo
from app.schemas.auth import (
    CooperativeMembershipSummary,
    CurrentUserResponse,
    FarmMembershipSummary,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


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
    farm_rows = identity_repo.list_active_farm_memberships_for_user(db, current_user.id)
    coop_rows = identity_repo.list_active_coop_memberships_for_user(db, current_user.id)

    return CurrentUserResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        phone=current_user.phone,
        platform_role=current_user.platform_role,
        language_pref=current_user.language_pref,
        practitioner_license_no=current_user.practitioner_license_no,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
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
