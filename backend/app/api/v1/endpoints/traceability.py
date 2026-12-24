"""Cooperative incentive bonus run and aggregate milk batch QR endpoints (Step 4)."""

from typing import NoReturn
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    CooperativeAccess,
    get_current_user,
    get_db,
    get_request_id,
    require_cooperative_membership,
)
from app.models.identity import User
from app.repositories import traceability as trace_repo
from app.schemas.traceability import (
    BatchFarmShareInput,
    BatchFarmShareResponse,
    BonusRunApproveRequest,
    BonusRunCalculateRequest,
    BonusRunCreate,
    BonusRunDetailResponse,
    BonusRunListResponse,
    BonusRunResponse,
    FarmBonusLineResponse,
    MilkBatchCreate,
    MilkBatchListResponse,
    MilkBatchResponse,
    PublicMilkBatchResponse,
)
from app.services import traceability as trace_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Cooperative Incentives & Batch QR"])


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/cooperatives/{cooperative_id}/bonus-runs",
    response_model=BonusRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft cooperative bonus run",
)
def create_bonus_run(
    payload: BonusRunCreate,
    access: CooperativeAccess = Depends(
        require_cooperative_membership(allowed_roles={"coop_admin"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> BonusRunResponse:
    """Create a draft cooperative incentive run (active `coop_admin` only)."""
    assert access.membership is not None
    try:
        run = trace_service.create_bonus_run(
            db,
            actor=access.user,
            cooperative=access.cooperative,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return BonusRunResponse.model_validate(run)


@router.get(
    "/cooperatives/{cooperative_id}/bonus-runs",
    response_model=BonusRunListResponse,
    summary="List cooperative bonus runs",
)
def list_cooperative_bonus_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: CooperativeAccess = Depends(require_cooperative_membership()),
    db: Session = Depends(get_db),
) -> BonusRunListResponse:
    """List bonus runs scoped to an authorized cooperative."""
    items, total = trace_repo.list_cooperative_bonus_runs(
        db, access.cooperative.id, limit=limit, offset=offset
    )
    return BonusRunListResponse(
        items=[BonusRunResponse.model_validate(r) for r in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/bonus-runs/{run_id}",
    response_model=BonusRunDetailResponse,
    summary="Retrieve a cooperative bonus run and its lines",
)
def get_bonus_run_detail(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BonusRunDetailResponse:
    """Return bonus run header and snapshotted lines for active coop members."""
    run = trace_repo.get_bonus_run_by_id(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Bonus run not found.")
    from app.repositories import identity as identity_repo

    membership = identity_repo.get_cooperative_membership(
        db, current_user.id, run.cooperative_id
    )
    if membership is None or membership.status != "active":
        raise HTTPException(status_code=404, detail="Bonus run not found.")
    lines = trace_repo.list_bonus_lines_for_run(db, run.id)
    return BonusRunDetailResponse(
        run=BonusRunResponse.model_validate(run),
        lines=[FarmBonusLineResponse.model_validate(line) for line in lines],
    )


@router.post(
    "/bonus-runs/{run_id}/calculate",
    response_model=BonusRunDetailResponse,
    summary="Calculate transparent farm bonus lines for a draft run",
)
def calculate_bonus_run(
    run_id: uuid.UUID,
    payload: BonusRunCalculateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> BonusRunDetailResponse:
    """Calculate bonus lines and advance run to `pending_approval` (`coop_admin`)."""
    try:
        run, lines = trace_service.calculate_bonus_run(
            db,
            actor=current_user,
            run_id=run_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return BonusRunDetailResponse(
        run=BonusRunResponse.model_validate(run),
        lines=[FarmBonusLineResponse.model_validate(line) for line in lines],
    )


@router.post(
    "/bonus-runs/{run_id}/approve",
    response_model=BonusRunResponse,
    summary="Approve a bonus run (maker-checker enforced)",
)
def approve_bonus_run(
    run_id: uuid.UUID,
    payload: BonusRunApproveRequest = BonusRunApproveRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> BonusRunResponse:
    """Approve a calculated bonus run (`approver != calculator`, both `coop_admin`)."""
    try:
        run = trace_service.approve_bonus_run(
            db,
            actor=current_user,
            run_id=run_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return BonusRunResponse.model_validate(run)


@router.post(
    "/cooperatives/{cooperative_id}/milk-batches",
    response_model=MilkBatchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft cooperative milk batch",
)
def create_milk_batch(
    payload: MilkBatchCreate,
    access: CooperativeAccess = Depends(
        require_cooperative_membership(allowed_roles={"coop_admin"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> MilkBatchResponse:
    """Create a draft milk batch with a server-generated opaque QR token."""
    assert access.membership is not None
    try:
        batch = trace_service.create_milk_batch(
            db,
            actor=access.user,
            cooperative=access.cooperative,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return MilkBatchResponse.model_validate(batch)


@router.get(
    "/cooperatives/{cooperative_id}/milk-batches",
    response_model=MilkBatchListResponse,
    summary="List cooperative milk batches",
)
def list_cooperative_milk_batches(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: CooperativeAccess = Depends(require_cooperative_membership()),
    db: Session = Depends(get_db),
) -> MilkBatchListResponse:
    """List milk batches scoped to an authorized cooperative."""
    items, total = trace_repo.list_cooperative_milk_batches(
        db, access.cooperative.id, limit=limit, offset=offset
    )
    return MilkBatchListResponse(
        items=[MilkBatchResponse.model_validate(b) for b in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/milk-batches/{batch_id}/shares",
    response_model=BatchFarmShareResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a cooperative farm share to a draft milk batch",
)
def add_batch_farm_share(
    batch_id: uuid.UUID,
    payload: BatchFarmShareInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> BatchFarmShareResponse:
    """Attach a farm contribution to a draft milk batch (`coop_admin` only)."""
    try:
        share = trace_service.add_batch_farm_share(
            db,
            actor=current_user,
            batch_id=batch_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return BatchFarmShareResponse.model_validate(share)


@router.post(
    "/milk-batches/{batch_id}/publish",
    response_model=MilkBatchResponse,
    summary="Reconcile shares and publish a milk batch",
)
def publish_milk_batch(
    batch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> MilkBatchResponse:
    """Publish a milk batch after reconciling share totals (`coop_admin` only)."""
    try:
        batch = trace_service.publish_milk_batch(
            db,
            actor=current_user,
            batch_id=batch_id,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return MilkBatchResponse.model_validate(batch)


@router.get(
    "/public/milk-batches/{public_qr_code}",
    response_model=PublicMilkBatchResponse,
    summary="Public aggregate batch QR traceability lookup",
)
def get_public_milk_batch(
    public_qr_code: str,
    db: Session = Depends(get_db),
) -> PublicMilkBatchResponse:
    """Public unauthenticated aggregate readout for published batches only."""
    try:
        return trace_service.get_public_milk_batch(db, public_qr_code=public_qr_code)
    except ServiceError as exc:
        _raise_http(exc)
