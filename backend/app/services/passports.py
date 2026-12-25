"""Business logic for inspector field checks, JSON-only passports, and consents."""

import copy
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
    FieldCheckResponse,
    PassportConsentCreate,
    PassportConsentRevokeRequest,
    SharedWelfarePassportResponse,
    WelfarePassportCreate,
    WelfarePassportResponse,
    normalize_shared_scope,
)
from app.services import idempotency as idempotency_svc
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import ConflictError, NotFoundError, UnprocessableError

_FUTURE_SKEW = timedelta(minutes=5)
_PASSPORT_CREATE_ROLES: frozenset[str] = frozenset({"owner", "veterinarian"})
_OWNER_ONLY_ROLES: frozenset[str] = frozenset({"owner"})
_SCOPE_FIELD_ALLOWLIST: dict[str, frozenset[str]] = {
    "summary": frozenset(
        {
            "species",
            "breed",
            "sex",
            "status",
            "death_verification_status",
            "format",
        }
    ),
}


def filter_passport_snapshot_by_scope(
    snapshot_payload: dict[str, Any],
    shared_scope: Any,
) -> tuple[dict[str, Any], list[str]]:
    """Return a new snapshot dict containing only fields allowed by `shared_scope`.

    Fails closed by raising `ValueError` if `snapshot_payload` or `shared_scope`
    is missing, malformed, empty, or contains unsupported keys/scopes. Never
    mutates the input snapshot dictionary.
    """
    if not isinstance(snapshot_payload, dict):
        raise ValueError("Passport snapshot_payload must be a dictionary.")

    normalized_scopes = normalize_shared_scope(shared_scope)
    allowed_fields: set[str] = set()
    for scope in normalized_scopes:
        allowed_fields.update(_SCOPE_FIELD_ALLOWLIST[scope])

    filtered = {
        key: copy.deepcopy(value)
        for key, value in snapshot_payload.items()
        if key in allowed_fields
    }
    return filtered, normalized_scopes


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
    idempotency: idempotency_svc.IdempotencyRequest | None = None,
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
        idem_begin = None
        if idempotency is not None:
            idem_begin = idempotency_svc.begin_idempotent_request(
                db, actor=actor, request=idempotency
            )
            if idem_begin.replay_body is not None:
                replay_farm_id = (
                    idem_begin.record.farm_id
                    if idem_begin.record is not None
                    else None
                ) or farm.id
                try:
                    require_active_farm_member(
                        db, actor, replay_farm_id, allowed_roles={"inspector"}
                    )
                except NotFoundError as exc:
                    raise NotFoundError("Farm not found.") from exc
                raise idempotency_svc.IdempotentReplay(
                    idem_begin.replay_status, idem_begin.replay_body
                )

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
        if idem_begin is not None and idem_begin.record is not None:
            idempotency_svc.complete_idempotency_record(
                db,
                idem_begin.record,
                response_status=201,
                response_body=FieldCheckResponse.model_validate(
                    item
                ).model_dump(mode="json"),
                resource_type="field_check",
                resource_id=item.id,
                farm_id=farm.id,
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
    request_id: str | None = None,
) -> WelfarePassportResponse | SharedWelfarePassportResponse:
    """Return full passport to owning-farm members, or scope-filtered snapshot via active consent.

    Shared consent reads enforce:
    - active, unexpired passport status
    - active, non-revoked, unexpired consent bound to the passport and actor/farm
    - strict allowlist projection of `snapshot_payload` from stored `consent.shared_scope`
    - transactional `passport.shared_read` audit logging without sensitive payloads
    """
    passport = passports_repo.get_passport_by_id(db, passport_id)
    if passport is None:
        raise NotFoundError("Welfare passport not found.")

    try:
        require_active_farm_member(db, actor, passport.farm_id)
        return WelfarePassportResponse.model_validate(passport)
    except NotFoundError:
        pass

    now = datetime.now(timezone.utc)
    if passport.status != "active" or (
        passport.expires_at is not None and passport.expires_at <= now
    ):
        raise NotFoundError("Welfare passport not found.")

    active_farms = identity_repo.list_active_farm_memberships_for_user(db, actor.id)
    actor_farm_ids = {f.id for _, f in active_farms}

    try:
        consent = passports_repo.get_valid_consent_for_actor(
            db,
            passport_id=passport.id,
            actor_user_id=actor.id,
            actor_farm_ids=actor_farm_ids,
            now=now,
        )
        if consent is None:
            raise NotFoundError("Welfare passport not found.")

        try:
            filtered_snapshot, normalized_scopes = filter_passport_snapshot_by_scope(
                passport.snapshot_payload,
                consent.shared_scope,
            )
        except ValueError as exc:
            raise NotFoundError("Welfare passport not found.") from exc

        response = SharedWelfarePassportResponse(
            id=passport.id,
            passport_code=passport.passport_code,
            snapshot_payload=filtered_snapshot,
            status=passport.status,
            generated_at=passport.generated_at,
            expires_at=passport.expires_at,
        )
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="consent_recipient",
            farm_id=passport.farm_id,
            entity_type="welfare_passport",
            entity_id=passport.id,
            action="passport.shared_read",
            old_value=None,
            new_value={
                "consent_id": str(consent.id),
                "shared_scope": {"sections": normalized_scopes},
                "access_mode": "shared_consent",
            },
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return response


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
