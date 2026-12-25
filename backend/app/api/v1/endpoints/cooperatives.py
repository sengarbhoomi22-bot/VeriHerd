"""Cooperative and scoped cooperative-membership API endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    CooperativeAccess,
    get_current_user,
    get_db,
    get_request_id,
    is_coop_in_demo_scope,
    is_demo_user,
    require_cooperative_membership,
    require_platform_admin,
)
from app.models.identity import User
from app.repositories import identity as identity_repo
from app.schemas.cooperatives import (
    CooperativeCreate,
    CooperativeListResponse,
    CooperativeMembershipCreate,
    CooperativeMembershipListResponse,
    CooperativeMembershipResponse,
    CooperativeMembershipUpdate,
    CooperativeResponse,
    CooperativeUpdate,
)
from app.services import cooperatives as coop_service
from app.services.exceptions import ServiceError

router = APIRouter(prefix="/cooperatives", tags=["Cooperatives"])


def _raise_http(exc: ServiceError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "",
    response_model=CooperativeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a cooperative",
)
def create_cooperative(
    payload: CooperativeCreate,
    current_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CooperativeResponse:
    """Create a cooperative (`platform_admin` only)."""
    try:
        coop = coop_service.create_cooperative(
            db, actor=current_user, payload=payload, request_id=request_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CooperativeResponse.model_validate(coop)


@router.get(
    "",
    response_model=CooperativeListResponse,
    summary="List accessible cooperatives",
)
def list_cooperatives(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CooperativeListResponse:
    """List active cooperatives visible to the caller (`platform_admin` sees all active)."""
    demo = is_demo_user(current_user)
    items, total = identity_repo.list_accessible_cooperatives(
        db,
        current_user.id,
        is_platform_admin=False if demo else current_user.platform_role == "platform_admin",
        limit=limit,
        offset=offset,
    )
    if demo:
        items = [c for c in items if is_coop_in_demo_scope(current_user, c.id)]
        total = len(items)
    return CooperativeListResponse(
        items=[CooperativeResponse.model_validate(c) for c in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{cooperative_id}",
    response_model=CooperativeResponse,
    summary="Retrieve a cooperative by ID",
)
def get_cooperative(
    access: CooperativeAccess = Depends(
        require_cooperative_membership(allow_platform_admin=True)
    ),
) -> CooperativeResponse:
    """Return cooperative details for an active member or `platform_admin`."""
    return CooperativeResponse.model_validate(access.cooperative)


@router.patch(
    "/{cooperative_id}",
    response_model=CooperativeResponse,
    summary="Update cooperative metadata",
)
def update_cooperative(
    payload: CooperativeUpdate,
    access: CooperativeAccess = Depends(
        require_cooperative_membership(
            allowed_roles={"coop_admin"}, allow_platform_admin=True
        )
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CooperativeResponse:
    """Update cooperative metadata (`coop_admin` or `platform_admin`)."""
    try:
        coop = coop_service.update_cooperative(
            db,
            actor=access.user,
            actor_membership=access.membership,
            cooperative=access.cooperative,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CooperativeResponse.model_validate(coop)


@router.get(
    "/{cooperative_id}/memberships",
    response_model=CooperativeMembershipListResponse,
    summary="List cooperative memberships",
)
def list_cooperative_memberships(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: CooperativeAccess = Depends(
        require_cooperative_membership(
            allowed_roles={"coop_admin"}, allow_platform_admin=True
        )
    ),
    db: Session = Depends(get_db),
) -> CooperativeMembershipListResponse:
    """List memberships for a cooperative (`coop_admin` or `platform_admin`)."""
    items, total = identity_repo.list_cooperative_memberships(
        db, access.cooperative.id, limit=limit, offset=offset
    )
    return CooperativeMembershipListResponse(
        items=[CooperativeMembershipResponse.model_validate(m) for m in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{cooperative_id}/memberships",
    response_model=CooperativeMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Grant a cooperative membership",
)
def create_cooperative_membership(
    payload: CooperativeMembershipCreate,
    access: CooperativeAccess = Depends(
        require_cooperative_membership(
            allowed_roles={"coop_admin"}, allow_platform_admin=True
        )
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CooperativeMembershipResponse:
    """Grant a cooperative membership (`coop_admin` or `platform_admin`)."""
    try:
        membership = coop_service.create_cooperative_membership(
            db,
            actor=access.user,
            actor_membership=access.membership,
            cooperative=access.cooperative,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CooperativeMembershipResponse.model_validate(membership)


@router.patch(
    "/{cooperative_id}/memberships/{membership_id}",
    response_model=CooperativeMembershipResponse,
    summary="Update a cooperative membership",
)
def update_cooperative_membership(
    membership_id: uuid.UUID,
    payload: CooperativeMembershipUpdate,
    access: CooperativeAccess = Depends(
        require_cooperative_membership(
            allowed_roles={"coop_admin"}, allow_platform_admin=True
        )
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CooperativeMembershipResponse:
    """Update cooperative membership role/status with last-admin protection."""
    try:
        membership = coop_service.update_cooperative_membership(
            db,
            actor=access.user,
            actor_membership=access.membership,
            cooperative=access.cooperative,
            membership_id=membership_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CooperativeMembershipResponse.model_validate(membership)
