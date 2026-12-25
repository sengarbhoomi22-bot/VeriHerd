"""Business logic for animal registry, death verification, transfers, and timelines.

Strict authorization & isolation invariants:
- No implicit `platform_admin` bypass on any farm-scoped or clinical action.
- Non-members and inactive memberships receive `404` (never leaking record existence).
- Active members lacking required role receive `403`.
- Post-transfer historical visibility follows **Option A**: the destination farm
  sees the current animal profile and only its own farm's reproductive records;
  previous farms retain access to their own historical events without deletion.
- Global deadlock-free lock order across Step 1 & Step 2:
  `Farm (sorted UUID) -> Cooperative (sorted UUID) -> Animal -> AnimalTransfer`.
"""

from collections.abc import Collection
from datetime import date, datetime, timedelta, timezone
from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import is_demo_user
from app.models.animals import Animal, AnimalTransfer
from app.models.identity import Farm, FarmMembership, User
from app.repositories import animals as animals_repo
from app.repositories import identity as identity_repo
from app.repositories import reproduction as repro_repo
from app.schemas.animals import (
    AnimalCreate,
    AnimalDeathReportRequest,
    AnimalDeathVerificationRequest,
    AnimalTimelineResponse,
    AnimalTransferActionRequest,
    AnimalTransferCreate,
    AnimalUpdate,
    TimelineEntry,
)
from app.services.audit import record_audit_event
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)

_FUTURE_SKEW = timedelta(minutes=5)
_ANIMAL_WRITE_ROLES: frozenset[str] = frozenset({"owner", "farmer"})
_DEATH_REPORT_ROLES: frozenset[str] = frozenset({"owner", "farmer", "veterinarian"})
_VET_ONLY_ROLES: frozenset[str] = frozenset({"veterinarian"})
_OWNER_ONLY_ROLES: frozenset[str] = frozenset({"owner"})


def _animal_snapshot(animal: Animal) -> dict[str, Any]:
    return {
        "id": str(animal.id),
        "current_farm_id": str(animal.current_farm_id),
        "pashu_aadhaar_tag": animal.pashu_aadhaar_tag,
        "display_name": animal.display_name,
        "species": animal.species,
        "breed": animal.breed,
        "sex": animal.sex,
        "dob": animal.dob.isoformat() if animal.dob else None,
        "dob_is_estimated": animal.dob_is_estimated,
        "mother_animal_id": (
            str(animal.mother_animal_id) if animal.mother_animal_id else None
        ),
        "status": animal.status,
        "deceased_at": animal.deceased_at.isoformat() if animal.deceased_at else None,
        "death_reported_by_user_id": (
            str(animal.death_reported_by_user_id)
            if animal.death_reported_by_user_id
            else None
        ),
        "death_verification_status": animal.death_verification_status,
        "death_verified_by_vet_id": (
            str(animal.death_verified_by_vet_id)
            if animal.death_verified_by_vet_id
            else None
        ),
        "death_verified_at": (
            animal.death_verified_at.isoformat() if animal.death_verified_at else None
        ),
        "version": animal.version,
    }


def _transfer_snapshot(transfer: AnimalTransfer) -> dict[str, Any]:
    return {
        "id": str(transfer.id),
        "animal_id": str(transfer.animal_id),
        "from_farm_id": str(transfer.from_farm_id),
        "to_farm_id": str(transfer.to_farm_id),
        "status": transfer.status,
        "initiated_by_user_id": str(transfer.initiated_by_user_id),
        "approved_by_user_id": (
            str(transfer.approved_by_user_id) if transfer.approved_by_user_id else None
        ),
        "transferred_at": (
            transfer.transferred_at.isoformat() if transfer.transferred_at else None
        ),
        "notes": transfer.notes,
        "version": transfer.version,
    }


def require_active_farm_member(
    db: Session,
    actor: User,
    farm_id: uuid.UUID,
    *,
    allowed_roles: Collection[str] | None = None,
) -> tuple[Farm, FarmMembership]:
    """Verify active farm and active membership (zero `platform_admin` bypass)."""
    settings = get_settings()
    if is_demo_user(actor, settings):
        pinned = settings.DEMO_FARM_ID.strip()
        if pinned and str(farm_id) != pinned:
            raise NotFoundError("Farm not found.")

    farm = identity_repo.get_active_farm_by_id(db, farm_id)
    if farm is None:
        raise NotFoundError("Farm not found.")

    membership = identity_repo.get_farm_membership(db, actor.id, farm_id)
    if membership is None or membership.status != "active":
        raise NotFoundError("Farm not found.")

    if allowed_roles is not None and membership.membership_role not in allowed_roles:
        raise ForbiddenError("Insufficient farm role for this action.")

    return farm, membership


def _validate_dob(dob: date | None) -> None:
    if dob is not None and dob > datetime.now(timezone.utc).date():
        raise UnprocessableError("Date of birth cannot be in the future.")


def _validate_mother(
    db: Session,
    *,
    farm_id: uuid.UUID,
    mother_animal_id: uuid.UUID | None,
    self_animal_id: uuid.UUID | None = None,
) -> None:
    if mother_animal_id is None:
        return
    if self_animal_id is not None and mother_animal_id == self_animal_id:
        raise UnprocessableError("An animal cannot be its own mother.")

    mother = animals_repo.get_animal_by_id(db, mother_animal_id)
    if mother is None or mother.current_farm_id != farm_id:
        raise NotFoundError("Mother animal not found on this farm.")
    if mother.sex != "female":
        raise UnprocessableError("Mother animal must have sex 'female'.")


def register_animal(
    db: Session,
    *,
    actor: User,
    farm: Farm,
    actor_membership: FarmMembership,
    payload: AnimalCreate,
    request_id: str,
) -> Animal:
    """Register a new animal under an authorized farm and write an audit log."""
    _validate_dob(payload.dob)
    _validate_mother(db, farm_id=farm.id, mother_animal_id=payload.mother_animal_id)

    if payload.pashu_aadhaar_tag is not None:
        if (
            animals_repo.get_animal_by_pashu_aadhaar_tag(db, payload.pashu_aadhaar_tag)
            is not None
        ):
            raise ConflictError(
                "An animal with this Pashu Aadhaar tag is already registered."
            )

    animal = Animal(
        current_farm_id=farm.id,
        pashu_aadhaar_tag=payload.pashu_aadhaar_tag,
        display_name=payload.display_name,
        species=payload.species,
        breed=payload.breed,
        sex=payload.sex,
        dob=payload.dob,
        dob_is_estimated=payload.dob_is_estimated,
        mother_animal_id=payload.mother_animal_id,
        status="active",
        death_verification_status="not_applicable",
        created_by_user_id=actor.id,
        version=1,
    )
    try:
        db.add(animal)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="animal",
            entity_id=animal.id,
            action="create",
            old_value=None,
            new_value=_animal_snapshot(animal),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An animal with this Pashu Aadhaar tag is already registered."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(animal)
    return animal


def get_animal_for_actor(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    allowed_roles: Collection[str] | None = None,
) -> tuple[Animal, Farm, FarmMembership]:
    """Return animal scoped strictly to active member of `animal.current_farm_id`."""
    animal = animals_repo.get_animal_by_id(db, animal_id)
    if animal is None:
        raise NotFoundError("Animal not found.")

    try:
        farm, membership = require_active_farm_member(
            db, actor, animal.current_farm_id, allowed_roles=allowed_roles
        )
    except NotFoundError as exc:
        raise NotFoundError("Animal not found.") from exc

    return animal, farm, membership


def update_animal(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: AnimalUpdate,
    request_id: str,
) -> Animal:
    """Update permitted animal metadata with optimistic concurrency and audit log."""
    try:
        animal = animals_repo.get_animal_by_id_for_update(db, animal_id)
        if animal is None:
            raise NotFoundError("Animal not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, animal.current_farm_id, allowed_roles=_ANIMAL_WRITE_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Animal not found.") from exc

        if animal.version != payload.version:
            raise ConflictError(
                "Animal record was modified by another request. Refresh and retry."
            )

        if animal.status == "deceased":
            raise ConflictError("Deceased animals cannot be edited via routine update.")

        updates = payload.model_dump(exclude_unset=True, exclude={"version"})
        if not updates:
            db.rollback()
            return animal

        if "dob" in updates and updates["dob"] != animal.dob:
            new_dob = updates["dob"]
            _validate_dob(new_dob)
            if new_dob is not None:
                earliest_event_at = (
                    repro_repo.get_earliest_reproductive_event_at_for_animal_and_farm(
                        db, animal.id, farm.id
                    )
                )
                if earliest_event_at is not None and new_dob > earliest_event_at.date():
                    raise UnprocessableError(
                        "Date of birth cannot be later than an existing reproductive event."
                    )

        if (
            "sex" in updates
            and updates["sex"] is not None
            and updates["sex"] != animal.sex
            and animal.sex == "female"
            and updates["sex"] != "female"
        ):
            if repro_repo.has_reproductive_events_for_animal_and_farm(
                db, animal.id, farm.id
            ):
                raise UnprocessableError(
                    "Cannot change sex away from 'female' for an animal with existing reproductive events."
                )
            if animals_repo.has_offspring_for_mother_on_farm(
                db, animal.id, farm.id
            ):
                raise UnprocessableError(
                    "Cannot change sex away from 'female' for an animal referenced as mother by another animal."
                )

        if "mother_animal_id" in updates:
            _validate_mother(
                db,
                farm_id=farm.id,
                mother_animal_id=updates["mother_animal_id"],
                self_animal_id=animal.id,
            )

        if (
            "pashu_aadhaar_tag" in updates
            and updates["pashu_aadhaar_tag"] is not None
            and updates["pashu_aadhaar_tag"] != animal.pashu_aadhaar_tag
        ):
            existing = animals_repo.get_animal_by_pashu_aadhaar_tag(
                db, updates["pashu_aadhaar_tag"]
            )
            if existing is not None and existing.id != animal.id:
                raise ConflictError(
                    "An animal with this Pashu Aadhaar tag is already registered."
                )

        old_snapshot = _animal_snapshot(animal)
        for field, value in updates.items():
            setattr(animal, field, value)
        animal.version += 1
        new_snapshot = _animal_snapshot(animal)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="animal",
            entity_id=animal.id,
            action="update",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An animal with this Pashu Aadhaar tag is already registered."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(animal)
    return animal


def report_animal_death(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: AnimalDeathReportRequest,
    request_id: str,
) -> Animal:
    """Report an animal death (`pending_vet_verification`) with atomic audit log."""
    now = datetime.now(timezone.utc)
    if payload.deceased_at > now + _FUTURE_SKEW:
        raise UnprocessableError("Death timestamp cannot be in the future.")

    try:
        animal = animals_repo.get_animal_by_id_for_update(db, animal_id)
        if animal is None:
            raise NotFoundError("Animal not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, animal.current_farm_id, allowed_roles=_DEATH_REPORT_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Animal not found.") from exc

        if animal.version != payload.version:
            raise ConflictError(
                "Animal record was modified by another request. Refresh and retry."
            )
        if animal.status == "deceased":
            raise ConflictError("Animal death has already been reported.")
        if animal.dob is not None and payload.deceased_at.date() < animal.dob:
            raise UnprocessableError(
                "Death timestamp cannot precede the animal's date of birth."
            )

        old_snapshot = _animal_snapshot(animal)
        animal.status = "deceased"
        animal.deceased_at = payload.deceased_at
        animal.death_reported_by_user_id = actor.id
        animal.death_verification_status = "pending_vet_verification"
        animal.death_verification_note = payload.note
        animal.version += 1
        new_snapshot = _animal_snapshot(animal)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="animal",
            entity_id=animal.id,
            action="report_death",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(animal)
    return animal


def verify_animal_death(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: AnimalDeathVerificationRequest,
    request_id: str,
) -> Animal:
    """Vet-only endpoint to verify or flag a reported death (no `platform_admin` bypass)."""
    try:
        animal = animals_repo.get_animal_by_id_for_update(db, animal_id)
        if animal is None:
            raise NotFoundError("Animal not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, animal.current_farm_id, allowed_roles=_VET_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Animal not found.") from exc

        if animal.version != payload.version:
            raise ConflictError(
                "Animal record was modified by another request. Refresh and retry."
            )
        if animal.status != "deceased":
            raise ConflictError("Cannot verify death for a non-deceased animal.")
        if animal.death_verification_status == "verified":
            raise ConflictError("Animal death has already been verified.")

        old_snapshot = _animal_snapshot(animal)
        animal.death_verification_status = payload.death_verification_status
        animal.death_verified_by_vet_id = actor.id
        animal.death_verified_at = datetime.now(timezone.utc)
        animal.death_verification_note = payload.death_verification_note
        animal.version += 1
        new_snapshot = _animal_snapshot(animal)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="animal",
            entity_id=animal.id,
            action="verify_death",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(animal)
    return animal


def initiate_transfer(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: AnimalTransferCreate,
    request_id: str,
) -> AnimalTransfer:
    """Create a pending transfer initiated by an active `owner` on the source farm."""
    try:
        animal = animals_repo.get_animal_by_id_for_update(db, animal_id)
        if animal is None:
            raise NotFoundError("Animal not found.")

        try:
            from_farm, membership = require_active_farm_member(
                db, actor, animal.current_farm_id, allowed_roles=_OWNER_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Animal not found.") from exc

        if animal.status != "active":
            raise ConflictError("Only active animals can be transferred.")

        if payload.to_farm_id == animal.current_farm_id:
            raise UnprocessableError("Destination farm must differ from source farm.")

        to_farm = identity_repo.get_active_farm_by_id(db, payload.to_farm_id)
        if to_farm is None:
            raise NotFoundError("Destination farm not found.")

        if animals_repo.get_pending_transfer_for_animal(db, animal.id) is not None:
            raise ConflictError("A pending transfer already exists for this animal.")

        transfer = AnimalTransfer(
            animal_id=animal.id,
            from_farm_id=from_farm.id,
            to_farm_id=to_farm.id,
            status="pending",
            initiated_by_user_id=actor.id,
            notes=payload.notes,
            version=1,
        )
        db.add(transfer)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=from_farm.id,
            cooperative_id=from_farm.cooperative_id,
            entity_type="animal_transfer",
            entity_id=transfer.id,
            action="initiate",
            old_value=None,
            new_value=_transfer_snapshot(transfer),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A pending transfer already exists for this animal.") from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(transfer)
    return transfer


def _lock_transfer_context(
    db: Session,
    transfer_id: uuid.UUID,
    *,
    lock_both_farms: bool,
) -> tuple[AnimalTransfer, Animal, Farm, Farm | None]:
    """Lock rows in strict global order: `Farm (sorted UUID) -> Animal -> Transfer`."""
    initial = animals_repo.get_transfer_by_id(db, transfer_id)
    if initial is None:
        raise NotFoundError("Animal transfer not found.")

    farm_ids = (
        sorted((initial.from_farm_id, initial.to_farm_id), key=str)
        if lock_both_farms
        else [initial.from_farm_id]
    )
    locked_farms: dict[uuid.UUID, Farm] = {}
    for fid in farm_ids:
        locked = identity_repo.get_active_farm_by_id_for_update(db, fid)
        if locked is not None:
            locked_farms[fid] = locked

    if not lock_both_farms:
        to_farm = identity_repo.get_active_farm_by_id(db, initial.to_farm_id)
        if to_farm is not None:
            locked_farms[initial.to_farm_id] = to_farm

    animal = animals_repo.get_animal_by_id_for_update(db, initial.animal_id)
    transfer = animals_repo.get_transfer_by_id_for_update(db, transfer_id)
    if animal is None or transfer is None:
        raise NotFoundError("Animal transfer not found.")

    from_farm = locked_farms.get(transfer.from_farm_id)
    to_farm = locked_farms.get(transfer.to_farm_id)
    if from_farm is None:
        raise NotFoundError("Source farm not found.")
    return transfer, animal, from_farm, to_farm


def accept_transfer(
    db: Session,
    *,
    actor: User,
    transfer_id: uuid.UUID,
    payload: AnimalTransferActionRequest,
    request_id: str,
) -> AnimalTransfer:
    """Accept a pending transfer as destination farm `owner` and move `current_farm_id`.

    Historical `reproductive_events.farm_id` and `complications.farm_id` rows are
    never rewritten or deleted.
    """
    try:
        transfer, animal, from_farm, to_farm = _lock_transfer_context(
            db, transfer_id, lock_both_farms=True
        )
        if to_farm is None:
            raise NotFoundError("Destination farm not found.")

        dest_membership = identity_repo.get_farm_membership(db, actor.id, to_farm.id)
        if dest_membership is None or dest_membership.status != "active":
            raise NotFoundError("Animal transfer not found.")
        if dest_membership.membership_role != "owner":
            raise ForbiddenError(
                "Destination farm owner privileges are required to accept this transfer."
            )

        if transfer.status != "pending":
            raise ConflictError("Only pending transfers can be accepted.")
        if animal.status != "active":
            raise ConflictError("Only active animals can be transferred.")
        if animal.current_farm_id != transfer.from_farm_id:
            raise ConflictError(
                "Animal is no longer located on the transfer's source farm."
            )

        old_transfer = _transfer_snapshot(transfer)
        old_animal = _animal_snapshot(animal)
        now = datetime.now(timezone.utc)

        transfer.status = "completed"
        transfer.approved_by_user_id = actor.id
        transfer.transferred_at = now
        if payload.notes is not None:
            transfer.notes = payload.notes
        transfer.version += 1

        animal.current_farm_id = to_farm.id
        animal.version += 1

        new_transfer = _transfer_snapshot(transfer)
        new_animal = _animal_snapshot(animal)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=dest_membership.membership_role,
            farm_id=to_farm.id,
            cooperative_id=to_farm.cooperative_id,
            entity_type="animal_transfer",
            entity_id=transfer.id,
            action="accept",
            old_value=old_transfer,
            new_value=new_transfer,
            request_id=request_id,
        )
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=dest_membership.membership_role,
            farm_id=to_farm.id,
            cooperative_id=to_farm.cooperative_id,
            entity_type="animal",
            entity_id=animal.id,
            action="transfer",
            old_value=old_animal,
            new_value=new_animal,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(transfer)
    return transfer


def reject_transfer(
    db: Session,
    *,
    actor: User,
    transfer_id: uuid.UUID,
    payload: AnimalTransferActionRequest,
    request_id: str,
) -> AnimalTransfer:
    """Reject a pending transfer as an active `owner` on the destination farm."""
    try:
        transfer, _animal, _from_farm, to_farm = _lock_transfer_context(
            db, transfer_id, lock_both_farms=True
        )
        if to_farm is None:
            raise NotFoundError("Destination farm not found.")

        dest_membership = identity_repo.get_farm_membership(db, actor.id, to_farm.id)
        if dest_membership is None or dest_membership.status != "active":
            raise NotFoundError("Animal transfer not found.")
        if dest_membership.membership_role != "owner":
            raise ForbiddenError(
                "Destination farm owner privileges are required to reject this transfer."
            )

        if transfer.status != "pending":
            raise ConflictError("Only pending transfers can be rejected.")

        old_snapshot = _transfer_snapshot(transfer)
        transfer.status = "rejected"
        transfer.approved_by_user_id = actor.id
        if payload.notes is not None:
            transfer.notes = payload.notes
        transfer.version += 1
        new_snapshot = _transfer_snapshot(transfer)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=dest_membership.membership_role,
            farm_id=to_farm.id,
            cooperative_id=to_farm.cooperative_id,
            entity_type="animal_transfer",
            entity_id=transfer.id,
            action="reject",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(transfer)
    return transfer


def cancel_transfer(
    db: Session,
    *,
    actor: User,
    transfer_id: uuid.UUID,
    payload: AnimalTransferActionRequest,
    request_id: str,
) -> AnimalTransfer:
    """Cancel a pending transfer as an active `owner` on the source farm."""
    try:
        transfer, _animal, from_farm, _to_farm = _lock_transfer_context(
            db, transfer_id, lock_both_farms=False
        )
        source_membership = identity_repo.get_farm_membership(
            db, actor.id, from_farm.id
        )
        if source_membership is None or source_membership.status != "active":
            raise NotFoundError("Animal transfer not found.")
        if source_membership.membership_role != "owner":
            raise ForbiddenError(
                "Source farm owner privileges are required to cancel this transfer."
            )

        if transfer.status != "pending":
            raise ConflictError("Only pending transfers can be cancelled.")

        old_snapshot = _transfer_snapshot(transfer)
        transfer.status = "cancelled"
        if payload.notes is not None:
            transfer.notes = payload.notes
        transfer.version += 1
        new_snapshot = _transfer_snapshot(transfer)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=source_membership.membership_role,
            farm_id=from_farm.id,
            cooperative_id=from_farm.cooperative_id,
            entity_type="animal_transfer",
            entity_id=transfer.id,
            action="cancel",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(transfer)
    return transfer


def list_animal_transfers_for_actor(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    limit: int,
    offset: int,
) -> tuple[list[AnimalTransfer], int]:
    """List transfers for `animal_id` involving any farm where caller has active membership."""
    animal = animals_repo.get_animal_by_id(db, animal_id)
    if animal is None:
        raise NotFoundError("Animal not found.")

    active_farms = identity_repo.list_active_farm_memberships_for_user(db, actor.id)
    authorized_farm_ids = {farm.id for _, farm in active_farms}
    if not authorized_farm_ids:
        raise NotFoundError("Animal not found.")

    items, total = animals_repo.list_transfers_for_animal_and_farms(
        db,
        animal.id,
        authorized_farm_ids,
        limit=limit,
        offset=offset,
    )
    if animal.current_farm_id not in authorized_farm_ids and total == 0:
        raise NotFoundError("Animal not found.")
    return items, total


def get_animal_timeline(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    limit: int,
    offset: int,
) -> AnimalTimelineResponse:
    """Return animal profile + Option A timeline (current-farm clinical records only)."""
    animal, current_farm, _membership = get_animal_for_actor(
        db, actor=actor, animal_id=animal_id
    )

    events, _ = repro_repo.list_reproductive_events_for_animal_and_farm(
        db,
        animal.id,
        current_farm.id,
        limit=limit,
        offset=offset,
    )
    event_ids = [e.id for e in events]
    complications = repro_repo.list_complications_for_events_and_farm(
        db, event_ids, current_farm.id
    )
    active_farms = identity_repo.list_active_farm_memberships_for_user(db, actor.id)
    authorized_farm_ids = {farm.id for _, farm in active_farms}
    transfers, _ = animals_repo.list_transfers_for_animal_and_farms(
        db,
        animal.id,
        authorized_farm_ids,
        limit=limit,
        offset=offset,
    )

    event_time_map = {e.id: e.occurred_at for e in events}
    entries: list[TimelineEntry] = [
        TimelineEntry(
            entry_type="reproductive_event",
            entry_id=e.id,
            farm_id=e.farm_id,
            occurred_at=e.occurred_at,
            summary=f"{e.event_type} ({e.vet_verification_status})",
            status=e.vet_verification_status,
        )
        for e in events
    ]
    for c in complications:
        entries.append(
            TimelineEntry(
                entry_type="complication",
                entry_id=c.id,
                farm_id=c.farm_id,
                occurred_at=event_time_map.get(c.reproductive_event_id, c.created_at),
                summary=f"complication ({c.severity})",
                status="approved" if c.vet_approved_category else "not_verified",
                parent_event_id=c.reproductive_event_id,
            )
        )
    for t in transfers:
        entries.append(
            TimelineEntry(
                entry_type="transfer",
                entry_id=t.id,
                farm_id=t.to_farm_id if t.status == "completed" else t.from_farm_id,
                occurred_at=t.transferred_at or t.created_at,
                summary=f"transfer ({t.status})",
                status=t.status,
            )
        )
    entries.sort(key=lambda item: (item.occurred_at, str(item.entry_id)), reverse=True)

    return AnimalTimelineResponse(
        animal=animal,  # type: ignore[arg-type]
        entries=entries,
        visibility_note=(
            "Clinical records are scoped to the animal's current farm (Option A). "
            "Prior-farm reproductive records remain preserved and private until "
            "Digital Welfare Passport consent is granted."
        ),
    )
