"""NGO governance, calf registration, and male-calf adoption endpoints (Step 5)."""

from typing import NoReturn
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
    require_platform_admin,
)
from app.models.identity import User
from app.repositories import calfcare as calf_repo
from app.repositories import identity as identity_repo
from app.schemas.calfcare import (
    CalfAdoptionClaimRequest,
    CalfAdoptionCreate,
    CalfAdoptionHandoverRequest,
    CalfAdoptionListResponse,
    CalfAdoptionResponse,
    CalfAdoptionSurvivalCheckRequest,
    CalfCreate,
    CalfListResponse,
    CalfResponse,
    NgoMembershipCreate,
    NgoMembershipListResponse,
    NgoMembershipResponse,
    NgoOrganizationCreate,
    NgoOrganizationListResponse,
    NgoOrganizationResponse,
    NgoVerificationRequest,
)
from app.services import calfcare as calf_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["CalfCare & NGOs"])


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/ngo-organizations",
    response_model=NgoOrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit an NGO / Gaushala registration (starts pending)",
)
def register_ngo(
    payload: NgoOrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> NgoOrganizationResponse:
    """Any active authenticated user may submit a pending NGO registration (Decision 3)."""
    try:
        ngo = calf_service.register_ngo_organization(
            db, actor=current_user, payload=payload, request_id=request_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return NgoOrganizationResponse.model_validate(ngo)


@router.get(
    "/ngo-organizations",
    response_model=NgoOrganizationListResponse,
    summary="List NGO organizations",
)
def list_ngos(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NgoOrganizationListResponse:
    """List verified active NGOs (all NGOs visible to `platform_admin`)."""
    verified_only = current_user.platform_role != "platform_admin"
    items, total = calf_repo.list_ngo_organizations(
        db, verified_only=verified_only, limit=limit, offset=offset
    )
    return NgoOrganizationListResponse(
        items=[NgoOrganizationResponse.model_validate(n) for n in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/ngo-organizations/{ngo_id}/verification",
    response_model=NgoOrganizationResponse,
    summary="Verify, suspend, or reject an NGO organization (platform_admin only)",
)
def verify_ngo(
    ngo_id: uuid.UUID,
    payload: NgoVerificationRequest,
    current_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> NgoOrganizationResponse:
    """Governance verification endpoint (`platform_admin` only)."""
    try:
        ngo = calf_service.verify_ngo_organization(
            db,
            actor=current_user,
            ngo_id=ngo_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return NgoOrganizationResponse.model_validate(ngo)


@router.post(
    "/ngo-organizations/{ngo_id}/memberships",
    response_model=NgoMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Grant membership in an NGO organization",
)
def add_ngo_membership(
    ngo_id: uuid.UUID,
    payload: NgoMembershipCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> NgoMembershipResponse:
    """Assign user to an NGO (`platform_admin` or active `ngo_admin`)."""
    try:
        m = calf_service.add_ngo_membership(
            db,
            actor=current_user,
            ngo_id=ngo_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return NgoMembershipResponse.model_validate(m)


@router.get(
    "/ngo-organizations/{ngo_id}/memberships",
    response_model=NgoMembershipListResponse,
    summary="List memberships for an NGO organization",
)
def list_ngo_memberships(
    ngo_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NgoMembershipListResponse:
    """List NGO memberships (`platform_admin` or active member of that NGO)."""
    if current_user.platform_role != "platform_admin":
        m = calf_repo.get_ngo_membership(db, current_user.id, ngo_id)
        if m is None or m.status != "active":
            raise HTTPException(status_code=404, detail="NGO organization not found.")
    items, total = calf_repo.list_ngo_memberships(
        db, ngo_id, limit=limit, offset=offset
    )
    return NgoMembershipListResponse(
        items=[NgoMembershipResponse.model_validate(x) for x in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/farms/{farm_id}/calves",
    response_model=CalfResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a newborn calf on a farm",
)
def register_calf(
    payload: CalfCreate,
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"owner", "farmer", "veterinarian"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CalfResponse:
    """Register a calf linked to its mother animal and farm."""
    try:
        calf = calf_service.register_calf(
            db,
            actor=access.user,
            farm=access.farm,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CalfResponse.model_validate(calf)


@router.get(
    "/farms/{farm_id}/calves",
    response_model=CalfListResponse,
    summary="List calves registered on a farm",
)
def list_farm_calves(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    access: FarmAccess = Depends(require_farm_membership()),
    db: Session = Depends(get_db),
) -> CalfListResponse:
    """Return paginated calves scoped to `farm_id`."""
    items, total = calf_repo.list_farm_calves(
        db, access.farm.id, limit=limit, offset=offset
    )
    return CalfListResponse(
        items=[CalfResponse.model_validate(c) for c in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/calves/{calf_id}/adoptions",
    response_model=CalfAdoptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="List a male calf for verified NGO adoption",
)
def list_calf_for_adoption(
    calf_id: uuid.UUID,
    payload: CalfAdoptionCreate = CalfAdoptionCreate(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CalfAdoptionResponse:
    """Create an adoption listing (owning farm `owner`, male calves only)."""
    try:
        adoption = calf_service.list_calf_for_adoption(
            db,
            actor=current_user,
            calf_id=calf_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CalfAdoptionResponse.model_validate(adoption)


@router.get(
    "/calf-adoptions",
    response_model=CalfAdoptionListResponse,
    summary="List visible calf adoption records",
)
def list_calf_adoptions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalfAdoptionListResponse:
    """Farm members see own farm; verified active NGO members see listed + own claims."""
    active_farms = identity_repo.list_active_farm_memberships_for_user(
        db, current_user.id
    )
    demo = is_demo_user(current_user)
    farm_ids = {
        f.id
        for _, f in active_farms
        if not demo or is_farm_in_demo_scope(current_user, f.id)
    }
    verified_ngo_ids = (
        set()
        if demo
        else calf_repo.list_active_verified_ngo_ids_for_user(db, current_user.id)
    )
    items, total = calf_repo.list_visible_adoptions(
        db,
        actor_farm_ids=farm_ids,
        actor_verified_ngo_ids=verified_ngo_ids,
        limit=limit,
        offset=offset,
    )
    return CalfAdoptionListResponse(
        items=[CalfAdoptionResponse.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/calf-adoptions/{adoption_id}/claim",
    response_model=CalfAdoptionResponse,
    summary="Claim a listed male calf (verified NGO only)",
)
def claim_calf_adoption(
    adoption_id: uuid.UUID,
    payload: CalfAdoptionClaimRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CalfAdoptionResponse:
    """Claim a listed calf as active member of a verified NGO."""
    try:
        adoption = calf_service.claim_calf_adoption(
            db,
            actor=current_user,
            adoption_id=adoption_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CalfAdoptionResponse.model_validate(adoption)


@router.post(
    "/calf-adoptions/{adoption_id}/handover",
    response_model=CalfAdoptionResponse,
    summary="Record handover of a claimed calf",
)
def record_adoption_handover(
    adoption_id: uuid.UUID,
    payload: CalfAdoptionHandoverRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CalfAdoptionResponse:
    """Record handover as owning farm `owner` or claiming verified NGO member."""
    try:
        adoption = calf_service.record_adoption_handover(
            db,
            actor=current_user,
            adoption_id=adoption_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CalfAdoptionResponse.model_validate(adoption)


@router.post(
    "/calf-adoptions/{adoption_id}/survival-check",
    response_model=CalfAdoptionResponse,
    summary="Record post-handover survival check",
)
def record_survival_check(
    adoption_id: uuid.UUID,
    payload: CalfAdoptionSurvivalCheckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> CalfAdoptionResponse:
    """Record survival check as claiming verified NGO member or farm vet."""
    try:
        adoption = calf_service.record_survival_check(
            db,
            actor=current_user,
            adoption_id=adoption_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return CalfAdoptionResponse.model_validate(adoption)
