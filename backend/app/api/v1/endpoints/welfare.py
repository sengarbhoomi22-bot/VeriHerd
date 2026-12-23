"""Welfare rule governance and farm tier snapshot endpoints (Step 4)."""

from typing import NoReturn
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    FarmAccess,
    get_current_user,
    get_db,
    get_request_id,
    require_farm_membership,
    require_platform_admin,
)
from app.models.identity import User
from app.repositories import welfare as welfare_repo
from app.schemas.welfare import (
    WelfareRuleVersionCreate,
    WelfareRuleVersionListResponse,
    WelfareRuleVersionResponse,
    WelfareTierCalculateRequest,
    WelfareTierListResponse,
    WelfareTierResponse,
)
from app.services import welfare as welfare_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Welfare Intelligence"])


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/welfare-rule-versions",
    response_model=WelfareRuleVersionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft welfare rule version",
)
def create_rule_version(
    payload: WelfareRuleVersionCreate,
    current_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> WelfareRuleVersionResponse:
    """Create a configurable draft rule version (`platform_admin` only)."""
    try:
        rule = welfare_service.create_rule_version(
            db, actor=current_user, payload=payload, request_id=request_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return WelfareRuleVersionResponse.model_validate(rule)


@router.patch(
    "/welfare-rule-versions/{rule_version_id}/approve",
    response_model=WelfareRuleVersionResponse,
    summary="Approve a draft welfare rule version",
)
def approve_rule_version(
    rule_version_id: uuid.UUID,
    current_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> WelfareRuleVersionResponse:
    """Approve a draft rule version before use (`platform_admin` only)."""
    try:
        rule = welfare_service.approve_rule_version(
            db,
            actor=current_user,
            rule_version_id=rule_version_id,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return WelfareRuleVersionResponse.model_validate(rule)


@router.get(
    "/welfare-rule-versions",
    response_model=WelfareRuleVersionListResponse,
    summary="List welfare rule versions",
)
def list_rule_versions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WelfareRuleVersionListResponse:
    """List approved rule versions (all versions visible to `platform_admin`)."""
    approved_only = current_user.platform_role != "platform_admin"
    items, total = welfare_repo.list_rule_versions(
        db, approved_only=approved_only, limit=limit, offset=offset
    )
    return WelfareRuleVersionListResponse(
        items=[WelfareRuleVersionResponse.model_validate(r) for r in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/farms/{farm_id}/welfare-tiers/calculate",
    response_model=WelfareTierResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Calculate an immutable welfare tier snapshot for a farm",
)
def calculate_welfare_tier(
    payload: WelfareTierCalculateRequest,
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"owner", "veterinarian"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> WelfareTierResponse:
    """Calculate welfare tier snapshot (active farm `owner` or `veterinarian` only)."""
    try:
        snapshot = welfare_service.calculate_welfare_tier(
            db,
            actor=access.user,
            farm=access.farm,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return WelfareTierResponse.model_validate(snapshot)


@router.get(
    "/farms/{farm_id}/welfare-tiers",
    response_model=WelfareTierListResponse,
    summary="List welfare tier snapshots for a farm",
)
def list_farm_welfare_tiers(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: FarmAccess = Depends(require_farm_membership()),
    db: Session = Depends(get_db),
) -> WelfareTierListResponse:
    """List immutable welfare snapshots scoped to `farm_id`."""
    items, total = welfare_repo.list_farm_welfare_tiers(
        db, access.farm.id, limit=limit, offset=offset
    )
    return WelfareTierListResponse(
        items=[WelfareTierResponse.model_validate(t) for t in items],
        total=total,
        limit=limit,
        offset=offset,
    )
