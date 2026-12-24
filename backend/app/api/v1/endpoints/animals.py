"""Animal registry, lifetime profile, death verification, and transfer endpoints."""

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
from app.repositories import animals as animals_repo
from app.schemas.animals import (
    AnimalCreate,
    AnimalDeathReportRequest,
    AnimalDeathVerificationRequest,
    AnimalListResponse,
    AnimalResponse,
    AnimalStatus,
    AnimalTimelineResponse,
    AnimalTransferActionRequest,
    AnimalTransferCreate,
    AnimalTransferListResponse,
    AnimalTransferResponse,
    AnimalUpdate,
    Species,
)
from app.services import animals as animal_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Animals & Transfers"])


def _raise_http(exc: ServiceError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/farms/{farm_id}/animals",
    response_model=AnimalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register an animal under a farm",
)
def register_animal(
    payload: AnimalCreate,
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"owner", "farmer"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalResponse:
    """Register a permanent UUID animal profile under an authorized farm."""
    try:
        animal = animal_service.register_animal(
            db,
            actor=access.user,
            farm=access.farm,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalResponse.model_validate(animal)


@router.get(
    "/farms/{farm_id}/animals",
    response_model=AnimalListResponse,
    summary="List animals on a farm",
)
def list_farm_animals(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    animal_status: AnimalStatus | None = Query(default=None, alias="status"),
    species: Species | None = Query(default=None),
    access: FarmAccess = Depends(require_farm_membership()),
    db: Session = Depends(get_db),
) -> AnimalListResponse:
    """Return paginated animals currently belonging to an authorized farm."""
    items, total = animals_repo.list_farm_animals(
        db,
        access.farm.id,
        limit=limit,
        offset=offset,
        status=animal_status,
        species=species,
    )
    return AnimalListResponse(
        items=[AnimalResponse.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/animals/{animal_id}",
    response_model=AnimalResponse,
    summary="Retrieve an animal profile",
)
def get_animal(
    animal_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnimalResponse:
    """Return an animal profile scoped to active members of its current farm."""
    try:
        animal, _, _ = animal_service.get_animal_for_actor(
            db, actor=current_user, animal_id=animal_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalResponse.model_validate(animal)


@router.patch(
    "/animals/{animal_id}",
    response_model=AnimalResponse,
    summary="Update routine animal profile fields",
)
def update_animal(
    animal_id: uuid.UUID,
    payload: AnimalUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalResponse:
    """Update allowed animal metadata (excludes death verification & farm transfer)."""
    try:
        animal = animal_service.update_animal(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalResponse.model_validate(animal)


@router.get(
    "/animals/{animal_id}/timeline",
    response_model=AnimalTimelineResponse,
    summary="Get animal profile and Option A timeline",
)
def get_animal_timeline(
    animal_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnimalTimelineResponse:
    """Return animal profile with current-farm clinical history (Option A)."""
    try:
        return animal_service.get_animal_timeline(
            db,
            actor=current_user,
            animal_id=animal_id,
            limit=limit,
            offset=offset,
        )
    except ServiceError as exc:
        _raise_http(exc)
    raise AssertionError("Unreachable")


@router.post(
    "/animals/{animal_id}/report-death",
    response_model=AnimalResponse,
    summary="Report an animal death (pending vet verification)",
)
def report_animal_death(
    animal_id: uuid.UUID,
    payload: AnimalDeathReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalResponse:
    """Record a death report placing the animal in `pending_vet_verification`."""
    try:
        animal = animal_service.report_animal_death(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalResponse.model_validate(animal)


@router.patch(
    "/animals/{animal_id}/death-verification",
    response_model=AnimalResponse,
    summary="Verify or flag a reported animal death (vet only)",
)
def verify_animal_death(
    animal_id: uuid.UUID,
    payload: AnimalDeathVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalResponse:
    """Verify/flag a reported death (active farm `veterinarian` only)."""
    try:
        animal = animal_service.verify_animal_death(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalResponse.model_validate(animal)


@router.post(
    "/animals/{animal_id}/transfers",
    response_model=AnimalTransferResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initiate an animal farm transfer",
)
def initiate_transfer(
    animal_id: uuid.UUID,
    payload: AnimalTransferCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalTransferResponse:
    """Create a pending transfer initiated by an active source-farm `owner`."""
    try:
        transfer = animal_service.initiate_transfer(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalTransferResponse.model_validate(transfer)


@router.get(
    "/animals/{animal_id}/transfers",
    response_model=AnimalTransferListResponse,
    summary="List visible transfer records for an animal",
)
def list_animal_transfers(
    animal_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnimalTransferListResponse:
    """List transfers involving farms where the caller has active membership."""
    try:
        items, total = animal_service.list_animal_transfers_for_actor(
            db,
            actor=current_user,
            animal_id=animal_id,
            limit=limit,
            offset=offset,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalTransferListResponse(
        items=[AnimalTransferResponse.model_validate(t) for t in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/animal-transfers/{transfer_id}/accept",
    response_model=AnimalTransferResponse,
    summary="Accept a pending animal transfer",
)
def accept_transfer(
    transfer_id: uuid.UUID,
    payload: AnimalTransferActionRequest = AnimalTransferActionRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalTransferResponse:
    """Accept a pending transfer as destination farm `owner` (atomic move + audit)."""
    try:
        transfer = animal_service.accept_transfer(
            db,
            actor=current_user,
            transfer_id=transfer_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalTransferResponse.model_validate(transfer)


@router.post(
    "/animal-transfers/{transfer_id}/reject",
    response_model=AnimalTransferResponse,
    summary="Reject a pending animal transfer",
)
def reject_transfer(
    transfer_id: uuid.UUID,
    payload: AnimalTransferActionRequest = AnimalTransferActionRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalTransferResponse:
    """Reject a pending transfer as destination farm `owner`."""
    try:
        transfer = animal_service.reject_transfer(
            db,
            actor=current_user,
            transfer_id=transfer_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalTransferResponse.model_validate(transfer)


@router.post(
    "/animal-transfers/{transfer_id}/cancel",
    response_model=AnimalTransferResponse,
    summary="Cancel a pending animal transfer",
)
def cancel_transfer(
    transfer_id: uuid.UUID,
    payload: AnimalTransferActionRequest = AnimalTransferActionRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AnimalTransferResponse:
    """Cancel a pending transfer as source farm `owner`."""
    try:
        transfer = animal_service.cancel_transfer(
            db,
            actor=current_user,
            transfer_id=transfer_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AnimalTransferResponse.model_validate(transfer)
