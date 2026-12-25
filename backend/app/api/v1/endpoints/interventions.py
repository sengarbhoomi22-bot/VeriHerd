"""Intervention logs and drug declarations API endpoints (Step 3 / Decision 4)."""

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
)
from app.models.identity import User
from app.repositories import interventions as interventions_repo
from app.schemas.interventions import (
    DrugDeclarationCreate,
    DrugDeclarationListResponse,
    DrugDeclarationResponse,
    DrugDeclarationType,
    DrugDeclarationVerificationRequest,
    InterventionCreate,
    InterventionListResponse,
    InterventionResponse,
    InterventionVerificationRequest,
    VerificationStatus,
)
from app.services import interventions as intervention_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Interventions & Drug Declarations"])


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/animals/{animal_id}/interventions",
    response_model=InterventionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a performed intervention",
)
def create_intervention(
    animal_id: uuid.UUID,
    payload: InterventionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> InterventionResponse:
    """Record a traceable intervention on `animal.current_farm_id`."""
    try:
        item = intervention_service.create_intervention(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return InterventionResponse.model_validate(item)


@router.get(
    "/animals/{animal_id}/interventions",
    response_model=InterventionListResponse,
    summary="List interventions for an animal (Option A)",
)
def list_interventions(
    animal_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InterventionListResponse:
    """Return interventions scoped strictly to `animal.current_farm_id`."""
    try:
        items, total = intervention_service.list_interventions_for_actor(
            db,
            actor=current_user,
            animal_id=animal_id,
            limit=limit,
            offset=offset,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return InterventionListResponse(
        items=[InterventionResponse.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/interventions/{intervention_id}/verification",
    response_model=InterventionResponse,
    summary="Verify or flag an intervention log (vet only)",
)
def verify_intervention(
    intervention_id: uuid.UUID,
    payload: InterventionVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> InterventionResponse:
    """Verify/flag an intervention log (active farm `veterinarian` only)."""
    try:
        item = intervention_service.verify_intervention(
            db,
            actor=current_user,
            intervention_id=intervention_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return InterventionResponse.model_validate(item)


@router.post(
    "/farms/{farm_id}/drug-declarations",
    response_model=DrugDeclarationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a drug declaration or pledge",
)
def create_drug_declaration(
    payload: DrugDeclarationCreate,
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"owner", "farmer", "veterinarian"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> DrugDeclarationResponse:
    """Create a declared drug record (`not_verified` until vet review)."""
    try:
        item = intervention_service.create_drug_declaration(
            db,
            actor=access.user,
            farm=access.farm,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return DrugDeclarationResponse.model_validate(item)


@router.get(
    "/farms/{farm_id}/drug-declarations",
    response_model=DrugDeclarationListResponse,
    summary="List drug declarations for a farm",
)
def list_drug_declarations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    declaration_type: DrugDeclarationType | None = Query(default=None),
    verification_status: VerificationStatus | None = Query(default=None),
    access: FarmAccess = Depends(require_farm_membership()),
    db: Session = Depends(get_db),
) -> DrugDeclarationListResponse:
    """Return drug declarations strictly scoped to `farm_id`."""
    items, total = interventions_repo.list_farm_drug_declarations(
        db,
        access.farm.id,
        limit=limit,
        offset=offset,
        declaration_type=declaration_type,
        verification_status=verification_status,
    )
    return DrugDeclarationListResponse(
        items=[DrugDeclarationResponse.model_validate(d) for d in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/drug-declarations/{declaration_id}/verification",
    response_model=DrugDeclarationResponse,
    summary="Verify or flag a drug declaration (vet only)",
)
def verify_drug_declaration(
    declaration_id: uuid.UUID,
    payload: DrugDeclarationVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> DrugDeclarationResponse:
    """Verify/flag a drug declaration (active farm `veterinarian` only)."""
    try:
        item = intervention_service.verify_drug_declaration(
            db,
            actor=current_user,
            declaration_id=declaration_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return DrugDeclarationResponse.model_validate(item)
