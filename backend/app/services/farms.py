"""Business logic for farm and scoped farm-membership management.

Policy invariants enforced here:
- Any active user may create an independent farm (`cooperative_id=None`) and
  atomically becomes its initial active `owner`.
- Attaching or detaching a farm from a cooperative requires either active
  `coop_admin` membership on that cooperative or `platform_admin` privilege.
- Only `platform_admin` may grant, modify, or revoke `veterinarian` and
  `inspector` farm memberships.
- Only active farm `owner`s may grant, modify, or revoke `owner`, `farmer`, and
  `viewer` farm memberships.
- `platform_admin` never automatically gains clinical/farm-owner privileges.
- The last active `owner` on a farm cannot be demoted or deactivated.
- Every sensitive mutation stages an immutable `AuditLog` in the same DB
  transaction so audit logs cannot be silently omitted.
"""

from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import Farm, FarmMembership, User
from app.repositories import identity as identity_repo
from app.schemas.farms import (
    FarmCreate,
    FarmMembershipCreate,
    FarmMembershipUpdate,
    FarmUpdate,
)
from app.services.audit import record_audit_event
from app.services.exceptions import ConflictError, ForbiddenError, NotFoundError

PRIVILEGED_FARM_ROLES: frozenset[str] = frozenset({"veterinarian", "inspector"})
OWNER_MANAGED_FARM_ROLES: frozenset[str] = frozenset({"owner", "farmer", "viewer"})


def _farm_snapshot(farm: Farm) -> dict[str, Any]:
    return {
        "id": str(farm.id),
        "cooperative_id": str(farm.cooperative_id) if farm.cooperative_id else None,
        "name": farm.name,
        "region": farm.region,
        "address_text": farm.address_text,
        "housing_type": farm.housing_type,
        "is_active": farm.is_active,
    }


def _membership_snapshot(membership: FarmMembership) -> dict[str, Any]:
    return {
        "id": str(membership.id),
        "user_id": str(membership.user_id),
        "farm_id": str(membership.farm_id),
        "membership_role": membership.membership_role,
        "status": membership.status,
        "granted_by_user_id": (
            str(membership.granted_by_user_id) if membership.granted_by_user_id else None
        ),
    }


def _require_cooperative_admin_for_link(
    db: Session,
    actor: User,
    cooperative_id: uuid.UUID,
    *,
    action_description: str = "link this cooperative",
    lock_for_update: bool = False,
) -> str:
    """Verify active cooperative exists and actor may link/unlink farms on it."""
    cooperative = (
        identity_repo.get_active_cooperative_by_id_for_update(db, cooperative_id)
        if lock_for_update
        else identity_repo.get_active_cooperative_by_id(db, cooperative_id)
    )
    if cooperative is None:
        raise NotFoundError("Cooperative not found.")

    if actor.platform_role == "platform_admin":
        return "platform_admin"

    coop_membership = identity_repo.get_cooperative_membership(
        db, actor.id, cooperative_id
    )
    if (
        coop_membership is None
        or coop_membership.status != "active"
        or coop_membership.membership_role != "coop_admin"
    ):
        raise ForbiddenError(
            "Cooperative administrator or platform administrator privileges are required "
            f"to {action_description}."
        )
    return coop_membership.membership_role


def create_farm(
    db: Session,
    *,
    actor: User,
    payload: FarmCreate,
    request_id: str,
) -> Farm:
    """Create a farm, assign creator as initial active `owner`, and write audit logs."""
    actor_role_snapshot = actor.platform_role
    if payload.cooperative_id is not None:
        actor_role_snapshot = _require_cooperative_admin_for_link(
            db, actor, payload.cooperative_id
        )

    farm = Farm(
        cooperative_id=payload.cooperative_id,
        name=payload.name,
        region=payload.region,
        address_text=payload.address_text,
        housing_type=payload.housing_type,
        is_active=True,
    )
    try:
        db.add(farm)
        db.flush()

        owner_membership = FarmMembership(
            user_id=actor.id,
            farm_id=farm.id,
            membership_role="owner",
            status="active",
            granted_by_user_id=actor.id,
        )
        db.add(owner_membership)
        db.flush()

        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_role_snapshot,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="farm",
            entity_id=farm.id,
            action="create",
            old_value=None,
            new_value=_farm_snapshot(farm),
            request_id=request_id,
        )
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_role_snapshot,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="farm_membership",
            entity_id=owner_membership.id,
            action="create",
            old_value=None,
            new_value=_membership_snapshot(owner_membership),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(farm)
    return farm


def update_farm(
    db: Session,
    *,
    actor: User,
    actor_membership: FarmMembership,
    farm: Farm,
    payload: FarmUpdate,
    request_id: str,
) -> Farm:
    """Update allowed farm fields and record an atomic audit log entry.

    Lock ordering (deadlock-free):
    1. Lock the parent `Farm` row (`SELECT ... FOR UPDATE`).
    2. When `cooperative_id` changes, lock involved `Cooperative` rows in
       ascending UUID order before authorizing both source (if any) and target
       (if any) cooperatives.
    """
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return farm

    try:
        locked_farm = identity_repo.get_active_farm_by_id_for_update(db, farm.id)
        if locked_farm is None:
            raise NotFoundError("Farm not found.")

        old_snapshot = _farm_snapshot(locked_farm)
        source_coop_id = locked_farm.cooperative_id

        if "cooperative_id" in updates and updates["cooperative_id"] != source_coop_id:
            target_coop_id = updates["cooperative_id"]
            coop_ids_to_lock = sorted(
                {cid for cid in (source_coop_id, target_coop_id) if cid is not None},
                key=str,
            )
            # Lock involved cooperatives in deterministic UUID order to avoid
            # deadlocks during concurrent A -> B / B -> A reassignments.
            for cid in coop_ids_to_lock:
                coop = identity_repo.get_active_cooperative_by_id_for_update(db, cid)
                if coop is None:
                    raise NotFoundError("Cooperative not found.")

            if source_coop_id is not None:
                _require_cooperative_admin_for_link(
                    db,
                    actor,
                    source_coop_id,
                    action_description="unlink from the source cooperative",
                )
            if target_coop_id is not None:
                _require_cooperative_admin_for_link(
                    db,
                    actor,
                    target_coop_id,
                    action_description="link to the target cooperative",
                )

        for field, value in updates.items():
            setattr(locked_farm, field, value)

        new_snapshot = _farm_snapshot(locked_farm)
        if new_snapshot == old_snapshot:
            db.rollback()
            return locked_farm

        action = (
            "deactivate"
            if old_snapshot["is_active"] and not new_snapshot["is_active"]
            else "update"
        )
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            farm_id=locked_farm.id,
            cooperative_id=locked_farm.cooperative_id,
            entity_type="farm",
            entity_id=locked_farm.id,
            action=action,
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(locked_farm)
    return locked_farm


def list_farm_memberships_for_actor(
    db: Session,
    *,
    actor: User,
    farm_id: uuid.UUID,
    limit: int,
    offset: int,
) -> tuple[list[FarmMembership], int]:
    """List memberships for active farm owner, or privileged roles for platform_admin."""
    from app.core.dependencies import is_demo_user

    if is_demo_user(actor):
        raise ForbiddenError("Demo mode cannot view farm memberships.")

    farm = identity_repo.get_active_farm_by_id(db, farm_id)
    if farm is None:
        raise NotFoundError("Farm not found.")

    actor_membership = identity_repo.get_farm_membership(db, actor.id, farm_id)
    is_active_member = actor_membership is not None and actor_membership.status == "active"
    is_active_owner = is_active_member and actor_membership.membership_role == "owner"
    is_admin = actor.platform_role == "platform_admin"

    if is_active_owner:
        return identity_repo.list_farm_memberships(
            db, farm_id, limit=limit, offset=offset
        )

    if is_admin:
        # Governance-only visibility: platform admins see vet/inspector assignments.
        return identity_repo.list_farm_memberships(
            db,
            farm_id,
            limit=limit,
            offset=offset,
            roles_filter=tuple(sorted(PRIVILEGED_FARM_ROLES)),
        )

    if is_active_member:
        raise ForbiddenError("Farm owner privileges are required to view memberships.")

    raise NotFoundError("Farm not found.")


def create_farm_membership(
    db: Session,
    *,
    actor: User,
    farm_id: uuid.UUID,
    payload: FarmMembershipCreate,
    request_id: str,
) -> FarmMembership:
    """Grant a farm membership enforcing Policy Decision 1 role boundaries."""
    farm = identity_repo.get_active_farm_by_id(db, farm_id)
    if farm is None:
        raise NotFoundError("Farm not found.")

    is_admin = actor.platform_role == "platform_admin"
    actor_membership = identity_repo.get_farm_membership(db, actor.id, farm_id)
    is_active_member = actor_membership is not None and actor_membership.status == "active"
    is_active_owner = is_active_member and actor_membership.membership_role == "owner"

    if payload.membership_role in PRIVILEGED_FARM_ROLES:
        if not is_admin:
            if not is_active_member:
                raise NotFoundError("Farm not found.")
            raise ForbiddenError(
                "Only platform administrators can grant veterinarian or inspector memberships."
            )
        actor_role_snapshot = "platform_admin"
    else:
        if not is_active_member:
            raise NotFoundError("Farm not found.")
        if not is_active_owner:
            raise ForbiddenError(
                "Farm owner privileges are required to manage this membership role."
            )
        actor_role_snapshot = actor_membership.membership_role

    target_user = identity_repo.get_active_user_by_id(db, payload.user_id)
    if target_user is None:
        raise NotFoundError("Target user not found or inactive.")

    existing = identity_repo.get_farm_membership(db, payload.user_id, farm_id)
    if existing is not None:
        raise ConflictError("Membership already exists for this user and farm.")

    membership = FarmMembership(
        user_id=payload.user_id,
        farm_id=farm_id,
        membership_role=payload.membership_role,
        status=payload.status,
        granted_by_user_id=actor.id,
    )
    try:
        db.add(membership)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_role_snapshot,
            farm_id=farm_id,
            cooperative_id=farm.cooperative_id,
            entity_type="farm_membership",
            entity_id=membership.id,
            action="create",
            old_value=None,
            new_value=_membership_snapshot(membership),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Membership already exists for this user and farm.") from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(membership)
    return membership


def update_farm_membership(
    db: Session,
    *,
    actor: User,
    farm_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: FarmMembershipUpdate,
    request_id: str,
) -> FarmMembership:
    """Update a farm membership role or status with Policy 1 and last-owner guards.

    Serializes concurrent owner-removal/demotion checks by locking the parent
    `Farm` row (`SELECT ... FOR UPDATE`) before counting active owners and
    updating the membership inside a single transaction.
    """
    try:
        farm = identity_repo.get_active_farm_by_id_for_update(db, farm_id)
        if farm is None:
            raise NotFoundError("Farm not found.")

        is_admin = actor.platform_role == "platform_admin"
        actor_membership = identity_repo.get_farm_membership(db, actor.id, farm_id)
        is_active_member = (
            actor_membership is not None and actor_membership.status == "active"
        )
        is_active_owner = (
            is_active_member and actor_membership.membership_role == "owner"
        )

        if not is_admin and not is_active_member:
            raise NotFoundError("Farm not found.")

        target = identity_repo.get_farm_membership_by_id(db, farm_id, membership_id)
        if target is None:
            raise NotFoundError("Farm membership not found.")

        requested_role = (
            payload.membership_role
            if payload.membership_role is not None
            else target.membership_role
        )
        requested_status = (
            payload.status if payload.status is not None else target.status
        )

        involves_privileged_role = (
            target.membership_role in PRIVILEGED_FARM_ROLES
            or requested_role in PRIVILEGED_FARM_ROLES
        )

        if involves_privileged_role:
            if not is_admin:
                raise ForbiddenError(
                    "Only platform administrators can modify or revoke veterinarian or inspector memberships."
                )
            actor_role_snapshot = "platform_admin"
        else:
            if not is_active_member:
                raise NotFoundError("Farm not found.")
            if not is_active_owner:
                raise ForbiddenError(
                    "Farm owner privileges are required to modify this membership."
                )
            actor_role_snapshot = actor_membership.membership_role

        if (
            target.membership_role == "owner"
            and target.status == "active"
            and (requested_role != "owner" or requested_status != "active")
        ):
            if identity_repo.count_active_farm_owners(db, farm_id) <= 1:
                raise ConflictError("Cannot remove or demote the last active farm owner.")

        old_snapshot = _membership_snapshot(target)
        target.membership_role = requested_role
        target.status = requested_status
        new_snapshot = _membership_snapshot(target)

        if new_snapshot == old_snapshot:
            db.rollback()
            return target

        action = (
            "revoke"
            if old_snapshot["status"] == "active" and new_snapshot["status"] == "revoked"
            else "update"
        )
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_role_snapshot,
            farm_id=farm_id,
            cooperative_id=farm.cooperative_id,
            entity_type="farm_membership",
            entity_id=target.id,
            action=action,
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(target)
    return target
