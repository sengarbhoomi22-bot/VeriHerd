"""Business logic for cooperative bonus runs and privacy-safe milk batch QR.

Approved Step 4 decisions enforced:
- Decision 4: Server-generated opaque `public_qr_code`; public endpoint returns
  ONLY published batch metadata and aggregate tier shares (zero farm PII or IDs).
- Decision 5: Bonus run maker-checker — `approved_by_user_id !=
  calculated_by_user_id`; both must hold active `coop_admin` membership.
"""

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import secrets
from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import Cooperative, CooperativeMembership, User
from app.models.traceability import (
    BatchFarmShare,
    CooperativeBonusRun,
    FarmBonusLine,
    MilkBatch,
)
from app.repositories import identity as identity_repo
from app.repositories import traceability as trace_repo
from app.repositories import welfare as welfare_repo
from app.schemas.traceability import (
    BatchFarmShareInput,
    BonusRunApproveRequest,
    BonusRunCalculateRequest,
    BonusRunCreate,
    MilkBatchCreate,
    PublicMilkBatchResponse,
    PublicTierAggregate,
)
from app.services.audit import record_audit_event
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)


def _run_snapshot(run: CooperativeBonusRun) -> dict[str, Any]:
    return {
        "id": str(run.id),
        "cooperative_id": str(run.cooperative_id),
        "period_start": run.period_start.isoformat(),
        "period_end": run.period_end.isoformat(),
        "run_number": run.run_number,
        "status": run.status,
        "total_amount": str(run.total_amount),
        "calculated_by_user_id": str(run.calculated_by_user_id),
        "approved_by_user_id": (
            str(run.approved_by_user_id) if run.approved_by_user_id else None
        ),
    }


def _batch_snapshot(batch: MilkBatch) -> dict[str, Any]:
    return {
        "id": str(batch.id),
        "cooperative_id": str(batch.cooperative_id),
        "batch_code": batch.batch_code,
        "status": batch.status,
        "total_volume": str(batch.total_volume),
        "volume_unit": batch.volume_unit,
        "published_by_user_id": (
            str(batch.published_by_user_id) if batch.published_by_user_id else None
        ),
    }


_BONUS_TIER_LABELS: frozenset[str] = frozenset(
    {"gold", "silver", "bronze", "needs_support", "not_verified"}
)


def _bonus_rates_from_config(config: Any) -> dict[str, Decimal]:
    """Validate the persisted `bonus_rule_config` as a `{tier: rate_per_litre}` map.

    Fails closed: the stored snapshot must be a non-empty object keyed only by
    known tier labels with finite, non-negative numeric rates. Callers never
    supply rates; only the run's persisted configuration is authoritative.
    """
    if not isinstance(config, dict) or not config:
        raise UnprocessableError(
            "Bonus run bonus_rule_config must define tier bonus rates."
        )
    rates: dict[str, Decimal] = {}
    for tier_name, raw_rate in config.items():
        if tier_name not in _BONUS_TIER_LABELS:
            raise UnprocessableError(
                "Bonus run bonus_rule_config contains an unsupported tier."
            )
        if isinstance(raw_rate, bool):
            raise UnprocessableError("Bonus rate must be a non-negative number.")
        try:
            rate = Decimal(str(raw_rate))
        except InvalidOperation as exc:
            raise UnprocessableError(
                "Bonus rate must be a non-negative number."
            ) from exc
        if not rate.is_finite() or rate < 0:
            raise UnprocessableError("Bonus rate must be a non-negative number.")
        try:
            rates[tier_name] = rate.quantize(Decimal("0.0001"))
        except InvalidOperation as exc:
            raise UnprocessableError(
                "Bonus rate must be a non-negative number."
            ) from exc
    return rates


def _require_coop_admin(
    db: Session,
    actor: User,
    cooperative_id: uuid.UUID,
) -> tuple[Cooperative, CooperativeMembership]:
    coop = identity_repo.get_active_cooperative_by_id(db, cooperative_id)
    if coop is None:
        raise NotFoundError("Cooperative not found.")
    membership = identity_repo.get_cooperative_membership(
        db, actor.id, cooperative_id
    )
    if membership is None or membership.status != "active":
        raise NotFoundError("Cooperative not found.")
    if membership.membership_role != "coop_admin":
        raise ForbiddenError("Active cooperative admin privileges are required.")
    return coop, membership


def create_bonus_run(
    db: Session,
    *,
    actor: User,
    cooperative: Cooperative,
    actor_membership: CooperativeMembership,
    payload: BonusRunCreate,
    request_id: str,
) -> CooperativeBonusRun:
    """Create a draft cooperative bonus run with snapshotted rule config."""
    if payload.rule_version_id is not None:
        rule = welfare_repo.get_rule_version_by_id(db, payload.rule_version_id)
        if rule is None or rule.status != "approved":
            raise UnprocessableError(
                "rule_version_id must reference an approved welfare rule version."
            )

    run = CooperativeBonusRun(
        cooperative_id=cooperative.id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        rule_version_id=payload.rule_version_id,
        bonus_rule_config=payload.bonus_rule_config,
        run_number=payload.run_number,
        status="draft",
        currency=payload.currency,
        total_amount=Decimal("0.00"),
        calculated_by_user_id=actor.id,
        calculated_at=datetime.now(timezone.utc),
        notes=payload.notes,
    )
    try:
        db.add(run)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            cooperative_id=cooperative.id,
            entity_type="cooperative_bonus_run",
            entity_id=run.id,
            action="create",
            old_value=None,
            new_value=_run_snapshot(run),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A bonus run with this period and run_number already exists."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(run)
    return run


def calculate_bonus_run(
    db: Session,
    *,
    actor: User,
    run_id: uuid.UUID,
    payload: BonusRunCalculateRequest,
    request_id: str,
) -> tuple[CooperativeBonusRun, list[FarmBonusLine]]:
    """Calculate transparent bonus lines and snapshot inputs (active `coop_admin`)."""
    try:
        run = trace_repo.get_bonus_run_by_id_for_update(db, run_id)
        if run is None:
            raise NotFoundError("Bonus run not found.")
        coop, membership = _require_coop_admin(db, actor, run.cooperative_id)
        if run.status != "draft":
            raise ConflictError("Only draft bonus runs can be calculated.")

        rates = _bonus_rates_from_config(run.bonus_rule_config)

        seen_farms: set[uuid.UUID] = set()
        created_lines: list[FarmBonusLine] = []
        total = Decimal("0.00")

        for line_in in payload.lines:
            if line_in.farm_id in seen_farms:
                raise ConflictError("Duplicate farm_id in bonus run lines.")
            seen_farms.add(line_in.farm_id)

            farm = identity_repo.get_active_farm_by_id(db, line_in.farm_id)
            if farm is None or farm.cooperative_id != coop.id:
                raise NotFoundError("Farm not found in this cooperative.")

            tier_record = None
            if line_in.welfare_tier_id is not None:
                tier_record = welfare_repo.get_welfare_tier_by_id(
                    db, line_in.welfare_tier_id
                )
                if tier_record is None or tier_record.farm_id != farm.id:
                    raise NotFoundError("Welfare tier snapshot not found for this farm.")

            tier_label = (
                tier_record.tier if tier_record is not None else "not_verified"
            )
            rate = rates.get(tier_label)
            if rate is None:
                line_rate = Decimal("0.0000")
                amount = Decimal("0.00")
                verification_state = "ineligible"
            else:
                line_rate = rate
                amount = (line_in.litres * rate).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                verification_state = line_in.verification_state
            total += amount

            line = FarmBonusLine(
                bonus_run_id=run.id,
                cooperative_id=coop.id,
                farm_id=farm.id,
                welfare_tier_id=line_in.welfare_tier_id,
                litres=line_in.litres,
                eligible_tier=tier_label,
                rate_per_litre=line_rate,
                amount=amount,
                verification_state=verification_state,
                calculation_snapshot={
                    "litres": str(line_in.litres),
                    "rate_per_litre": str(line_rate),
                    "eligible_tier": tier_label,
                    "computed_amount": str(amount),
                    "bonus_rule_config": run.bonus_rule_config,
                },
            )
            db.add(line)
            created_lines.append(line)

        old_snapshot = _run_snapshot(run)
        run.total_amount = total
        run.status = "pending_approval"
        run.calculated_by_user_id = actor.id
        run.calculated_at = datetime.now(timezone.utc)
        new_snapshot = _run_snapshot(run)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            cooperative_id=coop.id,
            entity_type="cooperative_bonus_run",
            entity_id=run.id,
            action="calculate",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(run)
    for line in created_lines:
        db.refresh(line)
    return run, created_lines


def approve_bonus_run(
    db: Session,
    *,
    actor: User,
    run_id: uuid.UUID,
    payload: BonusRunApproveRequest,
    request_id: str,
) -> CooperativeBonusRun:
    """Maker-checker approval (`approver != calculator`, both active `coop_admin`)."""
    try:
        run = trace_repo.get_bonus_run_by_id_for_update(db, run_id)
        if run is None:
            raise NotFoundError("Bonus run not found.")
        coop, membership = _require_coop_admin(db, actor, run.cooperative_id)

        if run.status not in {"calculated", "pending_approval"}:
            raise ConflictError(
                "Only calculated or pending_approval bonus runs can be approved."
            )
        if run.calculated_by_user_id == actor.id:
            raise ForbiddenError(
                "Maker-checker policy: a calculator cannot approve their own bonus run."
            )

        old_snapshot = _run_snapshot(run)
        run.status = "approved"
        run.approved_by_user_id = actor.id
        run.approved_at = datetime.now(timezone.utc)
        if payload.notes is not None:
            run.notes = payload.notes
        new_snapshot = _run_snapshot(run)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            cooperative_id=coop.id,
            entity_type="cooperative_bonus_run",
            entity_id=run.id,
            action="approve",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(run)
    return run


def create_milk_batch(
    db: Session,
    *,
    actor: User,
    cooperative: Cooperative,
    actor_membership: CooperativeMembership,
    payload: MilkBatchCreate,
    request_id: str,
) -> MilkBatch:
    """Create a draft cooperative milk batch with an opaque high-entropy QR token."""
    batch = MilkBatch(
        cooperative_id=cooperative.id,
        batch_code=payload.batch_code,
        public_qr_code=secrets.token_urlsafe(32),
        collection_period_start=payload.collection_period_start,
        collection_period_end=payload.collection_period_end,
        total_volume=payload.total_volume,
        volume_unit=payload.volume_unit,
        status="draft",
    )
    try:
        db.add(batch)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            cooperative_id=cooperative.id,
            entity_type="milk_batch",
            entity_id=batch.id,
            action="create",
            old_value=None,
            new_value=_batch_snapshot(batch),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A milk batch with this batch_code already exists in this cooperative."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(batch)
    return batch


def add_batch_farm_share(
    db: Session,
    *,
    actor: User,
    batch_id: uuid.UUID,
    payload: BatchFarmShareInput,
    request_id: str,
) -> BatchFarmShare:
    """Attach a cooperative member farm share to a draft milk batch."""
    try:
        batch = trace_repo.get_milk_batch_by_id_for_update(db, batch_id)
        if batch is None:
            raise NotFoundError("Milk batch not found.")
        coop, membership = _require_coop_admin(db, actor, batch.cooperative_id)

        if batch.status != "draft":
            raise ConflictError("Shares can only be added to draft milk batches.")

        farm = identity_repo.get_active_farm_by_id(db, payload.farm_id)
        if farm is None or farm.cooperative_id != coop.id:
            raise NotFoundError("Farm not found in this cooperative.")

        if payload.welfare_tier_id is not None:
            tier = welfare_repo.get_welfare_tier_by_id(db, payload.welfare_tier_id)
            if tier is None or tier.farm_id != farm.id:
                raise NotFoundError("Welfare tier snapshot not found for this farm.")

        share = BatchFarmShare(
            batch_id=batch.id,
            cooperative_id=coop.id,
            farm_id=farm.id,
            welfare_tier_id=payload.welfare_tier_id,
            tier_at_collection=payload.tier_at_collection,
            share_value=payload.share_value,
            share_unit=payload.share_unit,
        )
        db.add(share)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            cooperative_id=coop.id,
            entity_type="batch_farm_share",
            entity_id=share.id,
            action="add",
            old_value=None,
            new_value={
                "batch_id": str(batch.id),
                "farm_id": str(farm.id),
                "tier_at_collection": share.tier_at_collection,
                "share_value": str(share.share_value),
                "share_unit": share.share_unit,
            },
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A share for this farm already exists in the milk batch."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(share)
    return share


def publish_milk_batch(
    db: Session,
    *,
    actor: User,
    batch_id: uuid.UUID,
    request_id: str,
) -> MilkBatch:
    """Reconcile share totals and publish a milk batch for public aggregate QR reads."""
    try:
        batch = trace_repo.get_milk_batch_by_id_for_update(db, batch_id)
        if batch is None:
            raise NotFoundError("Milk batch not found.")
        coop, membership = _require_coop_admin(db, actor, batch.cooperative_id)

        if batch.status != "draft":
            raise ConflictError("Only draft milk batches can be published.")

        shares = trace_repo.list_shares_for_batch(db, batch.id)
        if not shares:
            raise UnprocessableError(
                "At least one farm share is required before publishing a batch."
            )

        units = {s.share_unit for s in shares}
        if len(units) != 1:
            raise UnprocessableError(
                "All batch farm shares must use the same share_unit."
            )
        unit = next(iter(units))
        total_shares = sum((s.share_value for s in shares), Decimal("0"))
        if unit == "percent":
            if total_shares != Decimal("100"):
                raise UnprocessableError(
                    "Percent batch shares must sum exactly to 100."
                )
        else:
            if unit != batch.volume_unit:
                raise UnprocessableError(
                    "Volume share_unit must match batch volume_unit."
                )
            if total_shares != batch.total_volume:
                raise UnprocessableError(
                    "Batch farm shares must sum exactly to batch total_volume."
                )

        old_snapshot = _batch_snapshot(batch)
        batch.status = "published"
        batch.published_at = datetime.now(timezone.utc)
        batch.published_by_user_id = actor.id
        new_snapshot = _batch_snapshot(batch)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            cooperative_id=coop.id,
            entity_type="milk_batch",
            entity_id=batch.id,
            action="publish",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(batch)
    return batch


def get_public_milk_batch(
    db: Session,
    *,
    public_qr_code: str,
) -> PublicMilkBatchResponse:
    """Return strictly aggregate, privacy-safe traceability data for published batches."""
    batch = trace_repo.get_published_batch_by_qr_code(db, public_qr_code)
    if batch is None or batch.published_at is None:
        raise NotFoundError("Published milk batch not found.")

    shares = trace_repo.list_shares_for_batch(db, batch.id)
    totals_by_tier: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    share_unit = shares[0].share_unit if shares else batch.volume_unit
    for share in shares:
        totals_by_tier[share.tier_at_collection] += share.share_value

    grand_total = sum(totals_by_tier.values(), Decimal("0"))
    aggregates: list[PublicTierAggregate] = []
    for tier_name in ("gold", "silver", "bronze", "needs_support", "not_verified"):
        if tier_name not in totals_by_tier:
            continue
        tier_val = totals_by_tier[tier_name]
        pct = (
            (tier_val * Decimal("100") / grand_total).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if grand_total > 0
            else Decimal("0.00")
        )
        aggregates.append(
            PublicTierAggregate(
                tier=tier_name,  # type: ignore[arg-type]
                share_unit=share_unit,  # type: ignore[arg-type]
                total_share_value=tier_val,
                share_percent=pct,
            )
        )

    return PublicMilkBatchResponse(
        batch_code=batch.batch_code,
        collection_period_start=batch.collection_period_start,
        collection_period_end=batch.collection_period_end,
        total_volume=batch.total_volume,
        volume_unit=batch.volume_unit,  # type: ignore[arg-type]
        published_at=batch.published_at,
        tier_aggregates=aggregates,
        privacy_note=(
            "Aggregate batch-level welfare shares only. Individual farm names, "
            "IDs, addresses, personal data, and animal provenance are never exposed."
        ),
    )
