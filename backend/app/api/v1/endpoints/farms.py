"""Farm and scoped farm-membership API endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    FarmAccess,
    get_current_user,
    get_db,
    get_request_id,
    is_demo_user,
    is_farm_in_demo_scope,
    require_farm_membership,
)
from app.models.identity import User
from app.repositories import identity as identity_repo
from app.schemas.farms import (
    FarmCreate,
    FarmListResponse,
    FarmMembershipCreate,
    FarmMembershipListResponse,
    FarmMembershipResponse,
    FarmMembershipUpdate,
    FarmResponse,
    FarmUpdate,
)
from app.services import farms as farm_service
from app.services.exceptions import ServiceError

router = APIRouter(prefix="/farms", tags=["Farms"])


def _raise_http(exc: ServiceError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "",
    response_model=FarmResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a farm",
)
def create_farm(
    payload: FarmCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> FarmResponse:
    """Create a farm and atomically grant the creator active `owner` membership."""
    try:
        farm = farm_service.create_farm(
            db, actor=current_user, payload=payload, request_id=request_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FarmResponse.model_validate(farm)


@router.get(
    "",
    response_model=FarmListResponse,
    summary="List accessible farms",
)
def list_farms(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmListResponse:
    """Return active farms where the authenticated user holds an active membership."""
    items, total = identity_repo.list_accessible_farms(
        db, current_user.id, limit=limit, offset=offset
    )
    if is_demo_user(current_user):
        items = [f for f in items if is_farm_in_demo_scope(current_user, f.id)]
        total = len(items)
    return FarmListResponse(
        items=[FarmResponse.model_validate(farm) for farm in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{farm_id}",
    response_model=FarmResponse,
    summary="Retrieve a farm by ID",
)
def get_farm(
    access: FarmAccess = Depends(require_farm_membership()),
) -> FarmResponse:
    """Return farm details for an active member of that farm (`404` otherwise)."""
    return FarmResponse.model_validate(access.farm)


@router.patch(
    "/{farm_id}",
    response_model=FarmResponse,
    summary="Update farm metadata",
)
def update_farm(
    payload: FarmUpdate,
    access: FarmAccess = Depends(require_farm_membership(allowed_roles={"owner"})),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> FarmResponse:
    """Update farm metadata (requires active `owner` membership on that farm)."""
    try:
        farm = farm_service.update_farm(
            db,
            actor=access.user,
            actor_membership=access.membership,
            farm=access.farm,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FarmResponse.model_validate(farm)


@router.get(
    "/{farm_id}/memberships",
    response_model=FarmMembershipListResponse,
    summary="List farm memberships",
)
def list_farm_memberships(
    farm_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmMembershipListResponse:
    """List farm memberships (all for active `owner`; vet/inspector view for `platform_admin`)."""
    try:
        items, total = farm_service.list_farm_memberships_for_actor(
            db,
            actor=current_user,
            farm_id=farm_id,
            limit=limit,
            offset=offset,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FarmMembershipListResponse(
        items=[FarmMembershipResponse.model_validate(m) for m in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{farm_id}/memberships",
    response_model=FarmMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Grant a farm membership",
)
def create_farm_membership(
    farm_id: uuid.UUID,
    payload: FarmMembershipCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> FarmMembershipResponse:
    """Grant a farm membership (`platform_admin` for vet/inspector; `owner` otherwise)."""
    try:
        membership = farm_service.create_farm_membership(
            db,
            actor=current_user,
            farm_id=farm_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FarmMembershipResponse.model_validate(membership)


@router.patch(
    "/{farm_id}/memberships/{membership_id}",
    response_model=FarmMembershipResponse,
    summary="Update a farm membership",
)
def update_farm_membership(
    farm_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: FarmMembershipUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> FarmMembershipResponse:
    """Update a farm membership role/status with Policy 1 and last-owner protection."""
    try:
        membership = farm_service.update_farm_membership(
            db,
            actor=current_user,
            farm_id=farm_id,
            membership_id=membership_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FarmMembershipResponse.model_validate(membership)
