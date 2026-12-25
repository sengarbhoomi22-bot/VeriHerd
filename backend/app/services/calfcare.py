"""Business logic for NGO governance, calf registration, and male-calf adoption.

Approved Step 5 decisions enforced:
- Decision 2: Only `sex == 'male'` calves may be listed for NGO adoption.
- Decision 3: Any active authenticated user may submit an NGO registration
  (starts `'pending'`). Only `platform_admin` may verify, suspend, or reject.
  Unverified or suspended NGOs cannot claim calves.
- Zero `platform_admin` clinical bypass on farm calf/adoption operations.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.calfcare import Calf, CalfAdoption, NgoMembership, NgoOrganization
from app.models.identity import Farm, FarmMembership, User
from app.repositories import animals as animals_repo
from app.repositories import calfcare as calf_repo
from app.repositories import identity as identity_repo
from app.repositories import media as media_repo
from app.repositories import reproduction as repro_repo
from app.schemas.calfcare import (
    CalfAdoptionClaimRequest,
    CalfAdoptionCreate,
    CalfAdoptionHandoverRequest,
    CalfAdoptionSurvivalCheckRequest,
    CalfCreate,
    NgoMembershipCreate,
    NgoOrganizationCreate,
    NgoVerificationRequest,
)
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)

_FUTURE_SKEW = timedelta(minutes=5)
_OWNER_ONLY_ROLES: frozenset[str] = frozenset({"owner"})


def _ngo_snapshot(item: NgoOrganization) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "name": item.name,
        "registration_no": item.registration_no,
        "verification_status": item.verification_status,
        "verified_by_user_id": (
            str(item.verified_by_user_id) if item.verified_by_user_id else None
        ),
        "is_active": item.is_active,
    }


def _calf_snapshot(item: Calf) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "farm_id": str(item.farm_id),
        "mother_animal_id": str(item.mother_animal_id),
        "calving_event_id": (
            str(item.calving_event_id) if item.calving_event_id else None
        ),
        "sex": item.sex,
        "registration_status": item.registration_status,
        "version": item.version,
    }


def _adoption_snapshot(item: CalfAdoption) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "calf_id": str(item.calf_id),
        "farm_id": str(item.farm_id),
        "listing_status": item.listing_status,
        "claiming_ngo_id": (
            str(item.claiming_ngo_id) if item.claiming_ngo_id else None
        ),
        "claiming_ngo_user_id": (
            str(item.claiming_ngo_user_id) if item.claiming_ngo_user_id else None
        ),
        "survival_check_status": item.survival_check_status,
        "version": item.version,
    }


def register_ngo_organization(
    db: Session,
    *,
    actor: User,
    payload: NgoOrganizationCreate,
    request_id: str,
) -> NgoOrganization:
    """Register an NGO organization (always `'pending'`; creator becomes `'ngo_admin'`)."""
    if payload.registration_no is not None:
        if (
            calf_repo.get_ngo_by_registration_no(db, payload.registration_no)
            is not None
        ):
            raise ConflictError(
                "An NGO organization with this registration_no already exists."
            )

    ngo = NgoOrganization(
        name=payload.name,
        registration_no=payload.registration_no,
        region=payload.region,
        contact_name=payload.contact_name,
        contact_phone=payload.contact_phone,
        verification_status="pending",
        is_active=True,
    )
    try:
        db.add(ngo)
        db.flush()

        membership = NgoMembership(
            user_id=actor.id,
            ngo_organization_id=ngo.id,
            membership_role="ngo_admin",
            status="active",
            granted_by_user_id=actor.id,
        )
        db.add(membership)
        db.flush()

        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor.platform_role,
            entity_type="ngo_organization",
            entity_id=ngo.id,
            action="register",
            old_value=None,
            new_value=_ngo_snapshot(ngo),
            request_id=request_id,
        )
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="ngo_admin",
            entity_type="ngo_membership",
            entity_id=membership.id,
            action="create",
            old_value=None,
            new_value={
                "user_id": str(actor.id),
                "ngo_organization_id": str(ngo.id),
                "membership_role": "ngo_admin",
                "status": "active",
            },
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An NGO organization with this registration_no already exists."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(ngo)
    return ngo


def verify_ngo_organization(
    db: Session,
    *,
    actor: User,
    ngo_id: uuid.UUID,
    payload: NgoVerificationRequest,
    request_id: str,
) -> NgoOrganization:
    """Platform-admin verification/suspension/rejection of an NGO organization."""
    try:
        ngo = calf_repo.get_ngo_by_id_for_update(db, ngo_id)
        if ngo is None:
            raise NotFoundError("NGO organization not found.")

        old_snapshot = _ngo_snapshot(ngo)
        ngo.verification_status = payload.verification_status
        ngo.verified_by_user_id = actor.id
        ngo.verified_at = datetime.now(timezone.utc)
        ngo.verification_note = payload.verification_note
        new_snapshot = _ngo_snapshot(ngo)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="platform_admin",
            entity_type="ngo_organization",
            entity_id=ngo.id,
            action=f"verify_{payload.verification_status}",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(ngo)
    return ngo


def add_ngo_membership(
    db: Session,
    *,
    actor: User,
    ngo_id: uuid.UUID,
    payload: NgoMembershipCreate,
    request_id: str,
) -> NgoMembership:
    """Grant NGO membership (`platform_admin` or active `ngo_admin` on that NGO)."""
    ngo = calf_repo.get_ngo_by_id(db, ngo_id)
    if ngo is None:
        raise NotFoundError("NGO organization not found.")

    is_admin = actor.platform_role == "platform_admin"
    actor_membership = calf_repo.get_ngo_membership(db, actor.id, ngo_id)
    if not is_admin:
        if actor_membership is None or actor_membership.status != "active":
            raise NotFoundError("NGO organization not found.")
        if actor_membership.membership_role != "ngo_admin":
            raise ForbiddenError("Active NGO admin privileges are required.")

    target_user = identity_repo.get_active_user_by_id(db, payload.user_id)
    if target_user is None:
        raise NotFoundError("Target user not found or inactive.")

    if calf_repo.get_ngo_membership(db, payload.user_id, ngo_id) is not None:
        raise ConflictError("User already holds a membership in this NGO.")

    membership = NgoMembership(
        user_id=payload.user_id,
        ngo_organization_id=ngo_id,
        membership_role=payload.membership_role,
        status="active",
        granted_by_user_id=actor.id,
    )
    try:
        db.add(membership)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="platform_admin" if is_admin else "ngo_admin",
            entity_type="ngo_membership",
            entity_id=membership.id,
            action="create",
            old_value=None,
            new_value={
                "user_id": str(membership.user_id),
                "ngo_organization_id": str(ngo_id),
                "membership_role": membership.membership_role,
                "status": membership.status,
            },
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("User already holds a membership in this NGO.") from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(membership)
    return membership


def register_calf(
    db: Session,
    *,
    actor: User,
    farm: Farm,
    actor_membership: FarmMembership,
    payload: CalfCreate,
    request_id: str,
) -> Calf:
    """Register a newborn calf bound to its mother, farm, and optional calving event."""
    now = datetime.now(timezone.utc)
    if payload.born_at > now + _FUTURE_SKEW:
        raise UnprocessableError("born_at cannot be in the future.")

    mother = animals_repo.get_animal_by_id(db, payload.mother_animal_id)
    if mother is None or mother.current_farm_id != farm.id:
        raise NotFoundError("Mother animal not found on this farm.")
    if mother.sex != "female":
        raise UnprocessableError("Mother animal must have sex 'female'.")

    if payload.calving_event_id is not None:
        event = repro_repo.get_reproductive_event_by_id(db, payload.calving_event_id)
        if (
            event is None
            or event.animal_id != mother.id
            or event.farm_id != farm.id
        ):
            raise NotFoundError(
                "Calving event not found for this mother animal on this farm."
            )
        if event.event_type != "calving":
            raise UnprocessableError(
                "calving_event_id must reference a 'calving' reproductive event."
            )

    if payload.calf_animal_id is not None:
        calf_animal = animals_repo.get_animal_by_id(db, payload.calf_animal_id)
        if calf_animal is None or calf_animal.current_farm_id != farm.id:
            raise NotFoundError("Promoted calf animal profile not found on this farm.")

    calf = Calf(
        farm_id=farm.id,
        mother_animal_id=mother.id,
        calving_event_id=payload.calving_event_id,
        calf_animal_id=payload.calf_animal_id,
        sex=payload.sex,
        born_at=payload.born_at,
        registration_status="registered",
        created_by_user_id=actor.id,
        version=1,
    )
    try:
        db.add(calf)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="calf",
            entity_id=calf.id,
            action="create",
            old_value=None,
            new_value=_calf_snapshot(calf),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A calf is already linked to this calving_event_id or calf_animal_id."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(calf)
    return calf


def list_calf_for_adoption(
    db: Session,
    *,
    actor: User,
    calf_id: uuid.UUID,
    payload: CalfAdoptionCreate,
    request_id: str,
) -> CalfAdoption:
    """List a male calf for verified NGO adoption (owner only; Decision 2)."""
    try:
        calf = calf_repo.get_calf_by_id_for_update(db, calf_id)
        if calf is None:
            raise NotFoundError("Calf not found.")
        try:
            farm, membership = require_active_farm_member(
                db, actor, calf.farm_id, allowed_roles=_OWNER_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Calf not found.") from exc

        if calf.sex != "male":
            raise UnprocessableError(
                "Only male calves may be listed for NGO adoption (Decision 2)."
            )
        if calf_repo.get_active_adoption_for_calf(db, calf.id) is not None:
            raise ConflictError("An active adoption listing already exists for this calf.")

        now = datetime.now(timezone.utc)
        adoption = CalfAdoption(
            calf_id=calf.id,
            farm_id=farm.id,
            listing_status="listed",
            listed_at=now,
            transport_notes=payload.transport_notes,
            survival_check_status="pending",
            version=1,
        )
        old_calf = _calf_snapshot(calf)
        calf.registration_status = "listed_for_adoption"
        calf.version += 1

        db.add(adoption)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="calf_adoption",
            entity_id=adoption.id,
            action="list",
            old_value=None,
            new_value=_adoption_snapshot(adoption),
            request_id=request_id,
        )
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="calf",
            entity_id=calf.id,
            action="status_change",
            old_value=old_calf,
            new_value=_calf_snapshot(calf),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An active adoption listing already exists for this calf."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(adoption)
    return adoption


def claim_calf_adoption(
    db: Session,
    *,
    actor: User,
    adoption_id: uuid.UUID,
    payload: CalfAdoptionClaimRequest,
    request_id: str,
) -> CalfAdoption:
    """Claim a listed male calf as an active member of a **verified** NGO (Decision 3)."""
    try:
        # Lock order: CalfAdoption -> NgoOrganization (consistent with
        # handover/survival, which lock the adoption before the claiming NGO).
        adoption = calf_repo.get_adoption_by_id_for_update(db, adoption_id)
        if adoption is None:
            raise NotFoundError("Calf adoption listing not found.")

        ngo = calf_repo.get_ngo_by_id_for_update(db, payload.ngo_organization_id)
        if ngo is None or not ngo.is_active:
            raise NotFoundError("NGO organization not found.")
        ngo_membership = calf_repo.get_ngo_membership(db, actor.id, ngo.id)
        if ngo_membership is None or ngo_membership.status != "active":
            raise NotFoundError("NGO organization not found.")
        if ngo.verification_status != "verified":
            raise ForbiddenError(
                "Only verified NGO organizations may claim calves for adoption."
            )

        if adoption.version != payload.version:
            raise ConflictError(
                "Adoption listing was modified by another request. Refresh and retry."
            )
        if adoption.listing_status != "listed":
            raise ConflictError("Only listed calves can be claimed.")

        now = max(datetime.now(timezone.utc), adoption.listed_at)
        old_snapshot = _adoption_snapshot(adoption)
        adoption.listing_status = "claimed"
        adoption.claiming_ngo_id = ngo.id
        adoption.claiming_ngo_user_id = actor.id
        adoption.claimed_at = now
        if payload.transport_notes is not None:
            adoption.transport_notes = payload.transport_notes
        adoption.version += 1
        new_snapshot = _adoption_snapshot(adoption)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=ngo_membership.membership_role,
            farm_id=adoption.farm_id,
            entity_type="calf_adoption",
            entity_id=adoption.id,
            action="claim",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(adoption)
    return adoption


def record_adoption_handover(
    db: Session,
    *,
    actor: User,
    adoption_id: uuid.UUID,
    payload: CalfAdoptionHandoverRequest,
    request_id: str,
) -> CalfAdoption:
    """Record calf handover as owning farm `owner` or claiming verified NGO member."""
    try:
        adoption = calf_repo.get_adoption_by_id_for_update(db, adoption_id)
        if adoption is None:
            raise NotFoundError("Calf adoption listing not found.")

        role_snapshot = _authorize_handover_or_survival(
            db, actor=actor, adoption=adoption, allow_vet=False
        )
        if adoption.version != payload.version:
            raise ConflictError(
                "Adoption listing was modified by another request. Refresh and retry."
            )
        if adoption.listing_status != "claimed":
            raise ConflictError("Only claimed adoptions can complete handover.")

        now = datetime.now(timezone.utc)
        handover_at = payload.handover_at or now
        if adoption.claimed_at is not None and handover_at < adoption.claimed_at:
            raise UnprocessableError("handover_at cannot precede claimed_at.")

        if payload.handover_file_id is not None:
            media = media_repo.get_active_media_file_for_farm(
                db, payload.handover_file_id, adoption.farm_id
            )
            if media is None:
                raise NotFoundError("Handover media file not found on this farm.")

        old_snapshot = _adoption_snapshot(adoption)
        adoption.listing_status = "handover_completed"
        adoption.handover_at = handover_at
        if payload.transport_notes is not None:
            adoption.transport_notes = payload.transport_notes
        if payload.handover_file_id is not None:
            adoption.handover_file_id = payload.handover_file_id
        adoption.version += 1

        calf = calf_repo.get_calf_by_id_for_update(db, adoption.calf_id)
        if calf is not None:
            calf.registration_status = "adopted"
            calf.version += 1

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=role_snapshot,
            farm_id=adoption.farm_id,
            entity_type="calf_adoption",
            entity_id=adoption.id,
            action="handover",
            old_value=old_snapshot,
            new_value=_adoption_snapshot(adoption),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(adoption)
    return adoption


def record_survival_check(
    db: Session,
    *,
    actor: User,
    adoption_id: uuid.UUID,
    payload: CalfAdoptionSurvivalCheckRequest,
    request_id: str,
) -> CalfAdoption:
    """Record post-handover survival check as claiming NGO member or farm vet."""
    try:
        adoption = calf_repo.get_adoption_by_id_for_update(db, adoption_id)
        if adoption is None:
            raise NotFoundError("Calf adoption listing not found.")

        role_snapshot = _authorize_handover_or_survival(
            db, actor=actor, adoption=adoption, allow_vet=True
        )
        if adoption.version != payload.version:
            raise ConflictError(
                "Adoption listing was modified by another request. Refresh and retry."
            )
        if adoption.listing_status != "handover_completed":
            raise ConflictError(
                "Survival checks require a handover_completed adoption."
            )

        now = datetime.now(timezone.utc)
        checked_at = payload.survival_checked_at or now
        if adoption.handover_at is not None and checked_at < adoption.handover_at:
            raise UnprocessableError("survival_checked_at cannot precede handover_at.")

        if payload.survival_check_file_id is not None:
            media = media_repo.get_active_media_file_for_farm(
                db, payload.survival_check_file_id, adoption.farm_id
            )
            if media is None:
                raise NotFoundError("Survival check media file not found on this farm.")

        old_snapshot = _adoption_snapshot(adoption)
        adoption.survival_check_status = payload.survival_check_status
        adoption.survival_checked_at = checked_at
        if payload.survival_notes is not None:
            adoption.survival_notes = payload.survival_notes
        if payload.survival_check_file_id is not None:
            adoption.survival_check_file_id = payload.survival_check_file_id
        if payload.survival_check_status == "confirmed_alive":
            adoption.listing_status = "survival_confirmed"
        adoption.version += 1

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=role_snapshot,
            farm_id=adoption.farm_id,
            entity_type="calf_adoption",
            entity_id=adoption.id,
            action="survival_check",
            old_value=old_snapshot,
            new_value=_adoption_snapshot(adoption),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(adoption)
    return adoption


def _authorize_handover_or_survival(
    db: Session,
    *,
    actor: User,
    adoption: CalfAdoption,
    allow_vet: bool,
) -> str:
    farm_membership = identity_repo.get_farm_membership(db, actor.id, adoption.farm_id)
    if farm_membership is not None and farm_membership.status == "active":
        allowed = {"owner", "veterinarian"} if allow_vet else {"owner"}
        if farm_membership.membership_role in allowed:
            return farm_membership.membership_role

    if adoption.claiming_ngo_id is not None:
        ngo = calf_repo.get_ngo_by_id_for_update(db, adoption.claiming_ngo_id)
        ngo_m = calf_repo.get_ngo_membership(db, actor.id, adoption.claiming_ngo_id)
        if (
            ngo is not None
            and ngo.is_active
            and ngo.verification_status == "verified"
            and ngo_m is not None
            and ngo_m.status == "active"
        ):
            return ngo_m.membership_role

    raise NotFoundError("Calf adoption listing not found.")
