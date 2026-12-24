"""Business logic for cooperative and cooperative-membership management."""

from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import Cooperative, CooperativeMembership, User
from app.repositories import identity as identity_repo
from app.schemas.cooperatives import (
    CooperativeCreate,
    CooperativeMembershipCreate,
    CooperativeMembershipUpdate,
    CooperativeUpdate,
)
from app.services.audit import record_audit_event
from app.services.exceptions import ConflictError, NotFoundError


def _coop_snapshot(coop: Cooperative) -> dict[str, Any]:
    return {
        "id": str(coop.id),
        "name": coop.name,
        "code": coop.code,
        "region": coop.region,
        "is_active": coop.is_active,
    }


def _coop_membership_snapshot(membership: CooperativeMembership) -> dict[str, Any]:
    return {
        "id": str(membership.id),
        "user_id": str(membership.user_id),
        "cooperative_id": str(membership.cooperative_id),
        "membership_role": membership.membership_role,
        "status": membership.status,
        "granted_by_user_id": (
            str(membership.granted_by_user_id) if membership.granted_by_user_id else None
        ),
    }


def _actor_coop_role_snapshot(
    actor: User,
    membership: CooperativeMembership | None,
) -> str:
    if actor.platform_role == "platform_admin":
        return "platform_admin"
    return membership.membership_role if membership is not None else actor.platform_role


def create_cooperative(
    db: Session,
    *,
    actor: User,
    payload: CooperativeCreate,
    request_id: str,
) -> Cooperative:
    """Create a cooperative (`platform_admin` enforced at router) and log audit."""
    if identity_repo.get_cooperative_by_code(db, payload.code) is not None:
        raise ConflictError("A cooperative with this code already exists.")

    coop = Cooperative(
        name=payload.name,
        code=payload.code,
        region=payload.region,
        is_active=True,
    )
    try:
        db.add(coop)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="platform_admin",
            cooperative_id=coop.id,
            entity_type="cooperative",
            entity_id=coop.id,
            action="create",
            old_value=None,
            new_value=_coop_snapshot(coop),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A cooperative with this code already exists.") from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(coop)
    return coop


def update_cooperative(
    db: Session,
    *,
    actor: User,
    actor_membership: CooperativeMembership | None,
    cooperative: Cooperative,
    payload: CooperativeUpdate,
    request_id: str,
) -> Cooperative:
    """Update cooperative metadata and record an atomic audit log entry."""
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return cooperative

    old_snapshot = _coop_snapshot(cooperative)
    for field, value in updates.items():
        setattr(cooperative, field, value)
    new_snapshot = _coop_snapshot(cooperative)

    if new_snapshot == old_snapshot:
        return cooperative

    action = (
        "deactivate"
        if old_snapshot["is_active"] and not new_snapshot["is_active"]
        else "update"
    )
    try:
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=_actor_coop_role_snapshot(actor, actor_membership),
            cooperative_id=cooperative.id,
            entity_type="cooperative",
            entity_id=cooperative.id,
            action=action,
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(cooperative)
    return cooperative


def create_cooperative_membership(
    db: Session,
    *,
    actor: User,
    actor_membership: CooperativeMembership | None,
    cooperative: Cooperative,
    payload: CooperativeMembershipCreate,
    request_id: str,
) -> CooperativeMembership:
    """Grant a cooperative membership to an active user and log audit."""
    target_user = identity_repo.get_active_user_by_id(db, payload.user_id)
    if target_user is None:
        raise NotFoundError("Target user not found or inactive.")

    if (
        identity_repo.get_cooperative_membership(db, payload.user_id, cooperative.id)
        is not None
    ):
        raise ConflictError("Membership already exists for this user and cooperative.")

    membership = CooperativeMembership(
        user_id=payload.user_id,
        cooperative_id=cooperative.id,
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
            actor_role_snapshot=_actor_coop_role_snapshot(actor, actor_membership),
            cooperative_id=cooperative.id,
            entity_type="cooperative_membership",
            entity_id=membership.id,
            action="create",
            old_value=None,
            new_value=_coop_membership_snapshot(membership),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Membership already exists for this user and cooperative."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(membership)
    return membership


def update_cooperative_membership(
    db: Session,
    *,
    actor: User,
    actor_membership: CooperativeMembership | None,
    cooperative: Cooperative,
    membership_id: uuid.UUID,
    payload: CooperativeMembershipUpdate,
    request_id: str,
) -> CooperativeMembership:
    """Update a cooperative membership while protecting the last active `coop_admin`.

    Serializes concurrent admin-removal/demotion checks by locking the parent
    `Cooperative` row (`SELECT ... FOR UPDATE`) before counting active admins
    and updating the membership inside a single transaction.
    """
    try:
        locked_coop = identity_repo.get_active_cooperative_by_id_for_update(
            db, cooperative.id
        )
        if locked_coop is None:
            raise NotFoundError("Cooperative not found.")

        target = identity_repo.get_cooperative_membership_by_id(
            db, locked_coop.id, membership_id
        )
        if target is None:
            raise NotFoundError("Cooperative membership not found.")

        requested_role = (
            payload.membership_role
            if payload.membership_role is not None
            else target.membership_role
        )
        requested_status = (
            payload.status if payload.status is not None else target.status
        )

        if (
            target.membership_role == "coop_admin"
            and target.status == "active"
            and (requested_role != "coop_admin" or requested_status != "active")
        ):
            if identity_repo.count_active_cooperative_admins(db, locked_coop.id) <= 1:
                raise ConflictError(
                    "Cannot remove or demote the last active cooperative administrator."
                )

        old_snapshot = _coop_membership_snapshot(target)
        target.membership_role = requested_role
        target.status = requested_status
        new_snapshot = _coop_membership_snapshot(target)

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
            actor_role_snapshot=_actor_coop_role_snapshot(actor, actor_membership),
            cooperative_id=locked_coop.id,
            entity_type="cooperative_membership",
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
