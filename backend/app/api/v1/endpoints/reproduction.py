"""Complication categories, reproductive events, and complications endpoints."""

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    get_db,
    get_request_id,
    require_platform_admin,
)
from app.models.identity import User
from app.repositories import reproduction as repro_repo
from app.schemas.reproduction import (
    ComplicationCategoryCreate,
    ComplicationCategoryListResponse,
    ComplicationCategoryResponse,
    ComplicationCategoryUpdate,
    ComplicationCreate,
    ComplicationListResponse,
    ComplicationResponse,
    ComplicationVerificationRequest,
    ReproductiveEventCreate,
    ReproductiveEventListResponse,
    ReproductiveEventResponse,
    ReproductiveEventVerificationRequest,
)
from app.services import idempotency as idempotency_svc
from app.services import reproduction as repro_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Reproductive Records"])


def _raise_http(exc: ServiceError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get(
    "/complication-categories",
    response_model=ComplicationCategoryListResponse,
    summary="List complication categories",
)
def list_complication_categories(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    include_inactive: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplicationCategoryListResponse:
    """List controlled complication categories (inactive visible to `platform_admin` only)."""
    allow_inactive = (
        include_inactive and current_user.platform_role == "platform_admin"
    )
    items, total = repro_repo.list_complication_categories(
        db,
        include_inactive=allow_inactive,
        limit=limit,
        offset=offset,
    )
    return ComplicationCategoryListResponse(
        items=[ComplicationCategoryResponse.model_validate(c) for c in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/complication-categories",
    response_model=ComplicationCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a complication category",
)
def create_complication_category(
    payload: ComplicationCategoryCreate,
    current_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ComplicationCategoryResponse:
    """Create a controlled complication category (`platform_admin` only)."""
    try:
        category = repro_service.create_complication_category(
            db, actor=current_user, payload=payload, request_id=request_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ComplicationCategoryResponse.model_validate(category)


@router.patch(
    "/complication-categories/{category_id}",
    response_model=ComplicationCategoryResponse,
    summary="Update non-clinical complication category metadata",
)
def update_complication_category(
    category_id: uuid.UUID,
    payload: ComplicationCategoryUpdate,
    current_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ComplicationCategoryResponse:
    """Update non-clinical metadata for a complication category (`platform_admin` only)."""
    try:
        category = repro_service.update_complication_category(
            db,
            actor=current_user,
            category_id=category_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ComplicationCategoryResponse.model_validate(category)


@router.post(
    "/animals/{animal_id}/reproductive-events",
    response_model=ReproductiveEventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a reproductive event",
)
def create_reproductive_event(
    animal_id: uuid.UUID,
    payload: ReproductiveEventCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ReproductiveEventResponse | JSONResponse:
    """Record a reproductive event permanently linked to the animal and current farm."""
    try:
        idem_request = (
            idempotency_svc.build_idempotency_request(
                key=idempotency_key,
                method=request.method,
                path=request.url.path,
                query_items=request.query_params.multi_items(),
                payload=payload,
                endpoint_scope=(
                    "POST /api/v1/animals/{animal_id}/reproductive-events"
                ),
            )
            if idempotency_key is not None
            else None
        )
        event = repro_service.create_reproductive_event(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
            idempotency=idem_request,
        )
    except idempotency_svc.IdempotentReplay as replay:
        return JSONResponse(status_code=replay.status_code, content=replay.body)
    except ServiceError as exc:
        _raise_http(exc)
    return ReproductiveEventResponse.model_validate(event)


@router.get(
    "/animals/{animal_id}/reproductive-events",
    response_model=ReproductiveEventListResponse,
    summary="List reproductive events for an animal (Option A)",
)
def list_reproductive_events(
    animal_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReproductiveEventListResponse:
    """List reproductive events scoped to the animal's current farm (Option A)."""
    try:
        items, total = repro_service.list_reproductive_events_for_actor(
            db,
            actor=current_user,
            animal_id=animal_id,
            limit=limit,
            offset=offset,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ReproductiveEventListResponse(
        items=[ReproductiveEventResponse.model_validate(e) for e in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/reproductive-events/{event_id}",
    response_model=ReproductiveEventResponse,
    summary="Retrieve a reproductive event by ID",
)
def get_reproductive_event(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReproductiveEventResponse:
    """Return a reproductive event scoped strictly to `event.farm_id`."""
    try:
        event = repro_service.get_reproductive_event_for_actor(
            db, actor=current_user, event_id=event_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ReproductiveEventResponse.model_validate(event)


@router.patch(
    "/reproductive-events/{event_id}/verification",
    response_model=ReproductiveEventResponse,
    summary="Verify or flag a reproductive event (vet only)",
)
def verify_reproductive_event(
    event_id: uuid.UUID,
    payload: ReproductiveEventVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ReproductiveEventResponse:
    """Verify/flag a reproductive event (active `veterinarian` on `event.farm_id` only)."""
    try:
        event = repro_service.verify_reproductive_event(
            db,
            actor=current_user,
            event_id=event_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ReproductiveEventResponse.model_validate(event)


@router.post(
    "/reproductive-events/{event_id}/complications",
    response_model=ComplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a complication linked to a reproductive event",
)
def create_complication(
    event_id: uuid.UUID,
    payload: ComplicationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ComplicationResponse:
    """Record a complication bound to `event.farm_id` and a controlled category."""
    try:
        complication = repro_service.create_complication(
            db,
            actor=current_user,
            event_id=event_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ComplicationResponse.model_validate(complication)


@router.get(
    "/reproductive-events/{event_id}/complications",
    response_model=ComplicationListResponse,
    summary="List complications linked to a reproductive event",
)
def list_complications(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplicationListResponse:
    """Return complications for an accessible reproductive event."""
    try:
        items = repro_service.list_complications_for_actor(
            db, actor=current_user, event_id=event_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ComplicationListResponse(
        items=[ComplicationResponse.model_validate(c) for c in items]
    )


@router.patch(
    "/complications/{complication_id}/verification",
    response_model=ComplicationResponse,
    summary="Verify or approve a complication category (vet only)",
)
def verify_complication(
    complication_id: uuid.UUID,
    payload: ComplicationVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ComplicationResponse:
    """Approve/verify a complication category (active farm `veterinarian` only)."""
    try:
        complication = repro_service.verify_complication(
            db,
            actor=current_user,
            complication_id=complication_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ComplicationResponse.model_validate(complication)
