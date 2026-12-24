"""Inspector field check, Digital Welfare Passport (JSON-only), and consent routes."""

from typing import NoReturn
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.dependencies import (
    FarmAccess,
    get_current_user,
    get_db,
    get_request_id,
    require_farm_membership,
)
from app.models.identity import User
from app.repositories import passports as passports_repo
from app.schemas.passports import (
    FieldCheckCreate,
    FieldCheckListResponse,
    FieldCheckResponse,
    PassportConsentCreate,
    PassportConsentResponse,
    PassportConsentRevokeRequest,
    SharedWelfarePassportResponse,
    WelfarePassportCreate,
    WelfarePassportResponse,
)
from app.services import idempotency as idempotency_svc
from app.services import passports as passport_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Inspector & Digital Passport"])


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/farms/{farm_id}/field-checks",
    response_model=FieldCheckResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an append-only inspector field check",
)
def create_field_check(
    payload: FieldCheckCreate,
    request: Request,
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"inspector"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> FieldCheckResponse | JSONResponse:
    """Record an append-only field check (active farm `inspector` only)."""
    try:
        idem_request = (
            idempotency_svc.build_idempotency_request(
                key=idempotency_key,
                method=request.method,
                path=request.url.path,
                query_items=request.query_params.multi_items(),
                payload=payload,
                endpoint_scope=(
                    "POST /api/v1/farms/{farm_id}/field-checks"
                ),
            )
            if idempotency_key is not None
            else None
        )
        item = passport_service.create_field_check(
            db,
            actor=access.user,
            farm=access.farm,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
            idempotency=idem_request,
        )
    except idempotency_svc.IdempotentReplay as replay:
        return JSONResponse(status_code=replay.status_code, content=replay.body)
    except ServiceError as exc:
        _raise_http(exc)
    return FieldCheckResponse.model_validate(item)


@router.get(
    "/farms/{farm_id}/field-checks",
    response_model=FieldCheckListResponse,
    summary="List field checks for a farm",
)
def list_farm_field_checks(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"owner", "veterinarian", "inspector"})
    ),
    db: Session = Depends(get_db),
) -> FieldCheckListResponse:
    """Return append-only field checks for an authorized farm."""
    items, total = passports_repo.list_farm_field_checks(
        db, access.farm.id, limit=limit, offset=offset
    )
    return FieldCheckListResponse(
        items=[FieldCheckResponse.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/animals/{animal_id}/passports",
    response_model=WelfarePassportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a JSON-snapshot-only Digital Welfare Passport",
)
def generate_passport(
    animal_id: uuid.UUID,
    payload: WelfarePassportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> WelfarePassportResponse:
    """Generate JSON snapshot metadata (no PDF generation per Decision 3)."""
    try:
        passport = passport_service.generate_passport(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return WelfarePassportResponse.model_validate(passport)


@router.get(
    "/passports/{passport_id}",
    response_model=WelfarePassportResponse | SharedWelfarePassportResponse,
    summary="Retrieve a Digital Welfare Passport (farm member or active consent)",
)
def get_passport(
    passport_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> WelfarePassportResponse | SharedWelfarePassportResponse:
    """Return full passport to owning-farm members, or scope-filtered snapshot via active consent."""
    try:
        return passport_service.get_passport_for_actor(
            db,
            actor=current_user,
            passport_id=passport_id,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)


@router.post(
    "/passports/{passport_id}/consents",
    response_model=PassportConsentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Grant independent sharing consent for a welfare passport",
)
def grant_passport_consent(
    passport_id: uuid.UUID,
    payload: PassportConsentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> PassportConsentResponse:
    """Grant explicit, expiring, revocable consent (owning farm `owner` only)."""
    try:
        consent = passport_service.grant_passport_consent(
            db,
            actor=current_user,
            passport_id=passport_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return PassportConsentResponse.model_validate(consent)


@router.post(
    "/passport-consents/{consent_id}/revoke",
    response_model=PassportConsentResponse,
    summary="Revoke a passport sharing consent",
)
def revoke_passport_consent(
    consent_id: uuid.UUID,
    payload: PassportConsentRevokeRequest = PassportConsentRevokeRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> PassportConsentResponse:
    """Explicitly revoke consent (owning farm `owner` only)."""
    try:
        consent = passport_service.revoke_passport_consent(
            db,
            actor=current_user,
            consent_id=consent_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return PassportConsentResponse.model_validate(consent)
