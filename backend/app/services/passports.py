"""Business logic for inspector field checks, JSON-only passports, and consents."""

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.models.identity import Farm, FarmMembership, User
from app.models.passports import FieldCheck, PassportConsent, WelfarePassport
from app.repositories import animals as animals_repo
from app.repositories import identity as identity_repo
from app.repositories import interventions as interventions_repo
from app.repositories import media as media_repo
from app.repositories import passports as passports_repo
from app.repositories import recovery as recovery_repo
from app.repositories import welfare as welfare_repo
from app.schemas.passports import (
    FieldCheckCreate,
    PassportConsentCreate,
    PassportConsentRevokeRequest,
    WelfarePassportCreate,
)
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import ConflictError, NotFoundError, UnprocessableError

_FUTURE_SKEW = timedelta(minutes=5)
_PASSPORT_CREATE_ROLES: frozenset[str] = frozenset({"owner", "veterinarian"})
_OWNER_ONLY_ROLES: frozenset[str] = frozenset({"owner"})


def _field_check_snapshot(item: FieldCheck) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "farm_id": str(item.farm_id),
        "inspector_user_id": str(item.inspector_user_id),
        "check_type": item.check_type,
        "outcome_status": item.outcome_status,
        "checked_at": item.checked_at.isoformat(),
    }


def _passport_snapshot(item: WelfarePassport) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "animal_id": str(item.animal_id),
        "farm_id": str(item.farm_id),
        "passport_code": item.passport_code,
        "rule_version_id": str(item.rule_version_id) if item.rule_version_id else None,
        "status": item.status,
        "generated_by_user_id": str(item.generated_by_user_id),
        "generated_at": item.generated_at.isoformat(),
        "expires_at": item.expires_at.isoformat() if item.expires_at else None,
    }


def _consent_snapshot(item: PassportConsent) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "passport_id": str(item.passport_id),
        "animal_id": str(item.animal_id),
        "farm_id": str(item.farm_id),
        "recipient_user_id": (
            str(item.recipient_user_id) if item.recipient_user_id else None
        ),
        "recipient_farm_id": (
            str(item.recipient_farm_id) if item.recipient_farm_id else None
        ),
        "recipient_label": item.recipient_label,
        "status": item.status,
        "expires_at": item.expires_at.isoformat() if item.expires_at else None,
        "revoked_at": item.revoked_at.isoformat() if item.revoked_at else None,
        "revoked_by_user_id": (
            str(item.revoked_by_user_id) if item.revoked_by_user_id else None
        ),
    }


def create_field_check(
    db: Session,
    *,
    actor: User,
    farm: Farm,
    actor_membership: FarmMembership,
    payload: FieldCheckCreate,
    request_id: str,
) -> FieldCheck:
    """Create an append-only inspector field check (`inspector` role enforced at router)."""
    now = datetime.now(timezone.utc)
    if payload.checked_at > now + _FUTURE_SKEW:
        raise UnprocessableError("checked_at cannot be in the future.")

    if payload.linked_case_id is not None:
        case = recovery_repo.get_recovery_case_by_id(db, payload.linked_case_id)
        if case is None or case.farm_id != farm.id:
            raise NotFoundError("Recovery case not found on this farm.")
    if payload.linked_animal_id is not None:
        animal = animals_repo.get_animal_by_id(db, payload.linked_animal_id)
        if animal is None or animal.current_farm_id != farm.id:
            raise NotFoundError("Animal not found on this farm.")
    if payload.linked_declaration_id is not None:
        decl = interventions_repo.get_drug_declaration_by_id(
            db, payload.linked_declaration_id
        )
        if decl is None or decl.farm_id != farm.id:
            raise NotFoundError("Drug declaration not found on this farm.")
    if payload.evidence_file_id is not None:
        media = media_repo.get_active_media_file_for_farm(
            db, payload.evidence_file_id, farm.id
        )
        if media is None:
            raise NotFoundError("Evidence media file not found on this farm.")

    item = FieldCheck(
        farm_id=farm.id,
        inspector_user_id=actor.id,
        check_type=payload.check_type,
        linked_case_id=payload.linked_case_id,
        linked_animal_id=payload.linked_animal_id,
        linked_declaration_id=payload.linked_declaration_id,
        checked_at=payload.checked_at,
        findings=payload.findings,
        outcome_status=payload.outcome_status,
        evidence_file_id=payload.evidence_file_id,
    )
    try:
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="field_check",
            entity_id=item.id,
            action="create",
            old_value=None,
            new_value=_field_check_snapshot(item),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(item)
    return item


def generate_passport(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: WelfarePassportCreate,
    request_id: str,
) -> WelfarePassport:
    """Generate a JSON-snapshot-only Digital Welfare Passport (Decision 3)."""
    animal = animals_repo.get_animal_by_id(db, animal_id)
    if animal is None:
        raise NotFoundError("Animal not found.")
    try:
        farm, membership = require_active_farm_member(
            db, actor, animal.current_farm_id, allowed_roles=_PASSPORT_CREATE_ROLES
        )
    except NotFoundError as exc:
        raise NotFoundError("Animal not found.") from exc

    now = datetime.now(timezone.utc)
    if payload.expires_at is not None and payload.expires_at <= now:
        raise UnprocessableError("expires_at must be in the future.")

    rule_version_id = payload.rule_version_id
    if rule_version_id is not None:
        rule = welfare_repo.get_rule_version_by_id(db, rule_version_id)
        if rule is None or rule.status != "approved":
            raise UnprocessableError(
                "rule_version_id must reference an approved welfare rule version."
            )

    snapshot_payload: dict[str, Any] = {
        "animal_id": str(animal.id),
        "species": animal.species,
        "breed": animal.breed,
        "sex": animal.sex,
        "status": animal.status,
        "death_verification_status": animal.death_verification_status,
        "farm_id": str(farm.id),
        "rule_version_id": str(rule_version_id) if rule_version_id else None,
        "principles": {
            "calf_care": {
                "status": "not_recorded",
                "score": None,
                "included_in_tier": False,
            },
            "feeding": {
                "status": "not_recorded",
                "score": None,
                "included_in_tier": False,
            },
            "housing": {
                "status": "not_recorded",
                "score": None,
                "included_in_tier": False,
            },
        },
        "notes": payload.notes,
        "format": "json_snapshot_only",
    }

    passport = WelfarePassport(
        animal_id=animal.id,
        farm_id=farm.id,
        passport_code=f"VHP-{secrets.token_urlsafe(12)}",
        pdf_file_id=None,
        snapshot_payload=snapshot_payload,
        rule_version_id=rule_version_id,
        status="active",
        generated_by_user_id=actor.id,
        generated_at=now,
        expires_at=payload.expires_at,
    )
    try:
        db.add(passport)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="welfare_passport",
            entity_id=passport.id,
            action="generate",
            old_value=None,
            new_value=_passport_snapshot(passport),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(passport)
    return passport


def get_passport_for_actor(
    db: Session,
    *,
    actor: User,
    passport_id: uuid.UUID,
) -> WelfarePassport:
    """Allow access to active owning-farm members OR holders of active valid consent."""
    passport = passports_repo.get_passport_by_id(db, passport_id)
    if passport is None:
        raise NotFoundError("Welfare passport not found.")

    try:
        require_active_farm_member(db, actor, passport.farm_id)
        return passport
    except NotFoundError:
        pass

    active_farms = identity_repo.list_active_farm_memberships_for_user(db, actor.id)
    actor_farm_ids = {f.id for _, f in active_farms}
    now = datetime.now(timezone.utc)
    consent = passports_repo.get_valid_consent_for_actor(
        db,
        passport_id=passport.id,
        actor_user_id=actor.id,
        actor_farm_ids=actor_farm_ids,
        now=now,
    )
    if consent is None:
        raise NotFoundError("Welfare passport not found.")
    return passport


def grant_passport_consent(
    db: Session,
    *,
    actor: User,
    passport_id: uuid.UUID,
    payload: PassportConsentCreate,
    request_id: str,
) -> PassportConsent:
    """Grant independent, explicit, revocable sharing consent (owner only)."""
    passport = passports_repo.get_passport_by_id(db, passport_id)
    if passport is None:
        raise NotFoundError("Welfare passport not found.")
    try:
        farm, membership = require_active_farm_member(
            db, actor, passport.farm_id, allowed_roles=_OWNER_ONLY_ROLES
        )
    except NotFoundError as exc:
        raise NotFoundError("Welfare passport not found.") from exc

    if passport.status != "active":
        raise ConflictError("Consent can only be granted for active passports.")

    now = datetime.now(timezone.utc)
    if payload.expires_at is not None and payload.expires_at <= now:
        raise UnprocessableError("expires_at must be in the future.")

    consent = PassportConsent(
        passport_id=passport.id,
        animal_id=passport.animal_id,
        farm_id=passport.farm_id,
        granted_by_user_id=actor.id,
        recipient_user_id=payload.recipient_user_id,
        recipient_farm_id=payload.recipient_farm_id,
        recipient_label=payload.recipient_label,
        shared_scope=payload.shared_scope,
        status="active",
        granted_at=now,
        expires_at=payload.expires_at,
    )
    try:
        db.add(consent)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="passport_consent",
            entity_id=consent.id,
            action="grant",
            old_value=None,
            new_value=_consent_snapshot(consent),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(consent)
    return consent


def revoke_passport_consent(
    db: Session,
    *,
    actor: User,
    consent_id: uuid.UUID,
    payload: PassportConsentRevokeRequest,
    request_id: str,
) -> PassportConsent:
    """Explicitly revoke a passport consent (owner on granting farm only)."""
    try:
        consent = passports_repo.get_consent_by_id_for_update(db, consent_id)
        if consent is None:
            raise NotFoundError("Passport consent not found.")
        try:
            farm, membership = require_active_farm_member(
                db, actor, consent.farm_id, allowed_roles=_OWNER_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Passport consent not found.") from exc

        if consent.status == "revoked":
            raise ConflictError("Passport consent has already been revoked.")

        old_snapshot = _consent_snapshot(consent)
        consent.status = "revoked"
        consent.revoked_at = datetime.now(timezone.utc)
        consent.revoked_by_user_id = actor.id
        consent.revocation_reason = payload.reason
        new_snapshot = _consent_snapshot(consent)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="passport_consent",
            entity_id=consent.id,
            action="revoke",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(consent)
    return consent
