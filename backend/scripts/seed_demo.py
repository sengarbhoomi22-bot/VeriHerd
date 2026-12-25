"""Idempotent demo dataset seeder for Vatasara – ReproCare 360.

Safety guarantees:
- Refuses to write unless `--confirm` is explicitly passed.
- Supports `--dry-run` to print the exact record plan without touching the DB.
- Uses deterministic UUID5 identifiers so repeated runs never create duplicates.
- Grants the demo user ONLY read-only roles (`viewer` on the demo farm,
  `coop_viewer` on the demo cooperative, `platform_role='standard'`).
- Attribution users for vet verification / maker-checker FKs are created with
  `is_active=False` and non-loginable `auth_subject` values.
- Leaves Smart Shed CCTV completely unseeded (no fake videos/detections).
- Clearly marks all records as illustrative (`[ILLUSTRATIVE DEMO]` / `DEMO-...`).

Usage (from `backend/`):
  .\\.venv\\Scripts\\python.exe scripts\\seed_demo.py --dry-run
  .\\.venv\\Scripts\\python.exe scripts\\seed_demo.py `
      --demo-email demo@example.org `
      --demo-auth-subject <SUPABASE_AUTH_USER_UUID> `
      --confirm
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.ai import AiSummary
from app.models.animals import Animal
from app.models.calfcare import Calf, CalfAdoption, NgoMembership, NgoOrganization
from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)
from app.models.interventions import DrugDeclaration, InterventionLog
from app.models.passports import FieldCheck, WelfarePassport
from app.models.recovery import Followup, RecoveryCase, ReminderJob
from app.models.reproduction import (
    Complication,
    ComplicationCategory,
    ReproductiveEvent,
)
from app.models.traceability import (
    BatchFarmShare,
    CooperativeBonusRun,
    FarmBonusLine,
    MilkBatch,
)
from app.models.welfare import WelfareRuleVersion, WelfareTier

_NS = uuid.UUID("9f3e2c4a-5b7d-4e8f-a1b2-3c4d5e6f7081")
DEMO_COOP_CODE = "DEMO-COOP-001"
DEMO_FARM_NAME = "VeriHerd Demo Dairy Farm [ILLUSTRATIVE DEMO]"
DEMO_COOP_NAME = "Sahyadri Demo Cooperative [ILLUSTRATIVE DEMO]"
DEMO_QR_CODE = "DEMO-QR-2026-001"
DEMO_RULE_CODE = "DEMO-RULE-V1"


def _id(label: str) -> uuid.UUID:
    return uuid.uuid5(_NS, label)


def _utc(days_ago: int, hour: int = 9) -> datetime:
    base = datetime.now(timezone.utc).replace(hour=hour, minute=0, second=0, microsecond=0)
    return base - timedelta(days=days_ago)


def _ensure(db, model, obj_id: uuid.UUID, **kwargs):
    existing = db.get(model, obj_id)
    if existing is not None:
        return existing, False
    obj = model(id=obj_id, **kwargs)
    db.add(obj)
    return obj, True


def seed_demo_data(
    db,
    *,
    demo_email: str,
    demo_auth_subject: str,
    attach_existing_user: bool = False,
    farm_role: str = "viewer",
    coop_role: str = "coop_viewer",
) -> dict[str, int]:
    """Seed the isolated illustrative demo dataset idempotently inside a session."""
    if farm_role not in {"owner", "farmer", "veterinarian", "inspector", "viewer"}:
        raise ValueError(f"Invalid farm_role: {farm_role}")
    if coop_role not in {"coop_admin", "coop_analyst", "coop_viewer"}:
        raise ValueError(f"Invalid coop_role: {coop_role}")
    counts: dict[str, int] = {}

    def track(bucket: str, created: bool) -> None:
        if created:
            counts[bucket] = counts.get(bucket, 0) + 1

    # 1. Non-loginable attribution users (for vet/maker/checker/inspector FKs)
    vet_user, c = _ensure(
        db,
        User,
        _id("user:vet"),
        auth_subject="seed-demo-vet-no-login",
        full_name="Dr. Meera Kulkarni [ILLUSTRATIVE DEMO]",
        email=None,
        platform_role="standard",
        language_pref="en",
        practitioner_license_no="DEMO-VET-001",
        is_active=False,
    )
    track("users", c)

    inspector_user, c = _ensure(
        db,
        User,
        _id("user:inspector"),
        auth_subject="seed-demo-inspector-no-login",
        full_name="Rohan Deshmukh [ILLUSTRATIVE DEMO]",
        email=None,
        platform_role="standard",
        language_pref="en",
        is_active=False,
    )
    track("users", c)

    admin_attr_user, c = _ensure(
        db,
        User,
        _id("user:admin_attr"),
        auth_subject="seed-demo-admin-no-login",
        full_name="VeriHerd Demo Governance [ILLUSTRATIVE DEMO]",
        email=None,
        platform_role="standard",
        language_pref="en",
        is_active=False,
    )
    track("users", c)

    # 2. Target user (either dedicated demo viewer or explicitly attached existing user)
    demo_email_norm = demo_email.strip().lower()
    demo_sub_norm = demo_auth_subject.strip()
    if attach_existing_user:
        from sqlalchemy import func

        demo_user = (
            db.query(User)
            .filter(func.lower(User.email) == demo_email_norm)
            .one_or_none()
        )
        if demo_user is None:
            raise RuntimeError(
                f"Existing user with email {demo_email_norm!r} not found in public.users."
            )
        if not demo_user.is_active:
            raise RuntimeError(
                f"Existing user {demo_email_norm!r} is inactive; refusing to attach."
            )
        # Never mutate existing user's platform_role, email, full_name, or auth_subject.
    else:
        try:
            uuid.UUID(demo_sub_norm)
        except ValueError as exc:
            raise ValueError(
                "DEMO_USER_AUTH_SUBJECT must be a valid Supabase Auth user UUID."
            ) from exc

        demo_user = db.query(User).filter(User.auth_subject == demo_sub_norm).one_or_none()
        if demo_user is not None:
            if demo_user.platform_role != "standard":
                raise RuntimeError(
                    "Refusing to attach demo farm to a privileged/platform_admin user."
                )
            if demo_user.email and demo_user.email.strip().lower() != demo_email_norm:
                raise RuntimeError(
                    "Existing user for --demo-auth-subject has a different email; refusing to overwrite."
                )
            other_farm_mems = [
                m
                for m in db.query(FarmMembership).filter(FarmMembership.user_id == demo_user.id).all()
                if m.farm_id != _id("farm:demo")
            ]
            other_coop_mems = [
                m
                for m in db.query(CooperativeMembership)
                .filter(CooperativeMembership.user_id == demo_user.id)
                .all()
                if m.cooperative_id != _id("coop:demo")
            ]
            if other_farm_mems or other_coop_mems:
                raise RuntimeError(
                    "Refusing to reuse an account that already belongs to non-demo farms or cooperatives."
                )
        else:
            from sqlalchemy import func

            email_conflict = (
                db.query(User)
                .filter(func.lower(User.email) == demo_email_norm)
                .one_or_none()
            )
            if email_conflict is not None:
                raise RuntimeError(
                    "Demo email already belongs to a different auth_subject; refusing to link accounts."
                )
            demo_user, c = _ensure(
                db,
                User,
                _id("user:demo_viewer"),
                auth_subject=demo_sub_norm,
                full_name="VeriHerd Demo Viewer",
                email=demo_email_norm,
                platform_role="standard",
                language_pref="en",
                is_active=True,
            )
            track("users", c)

    # 3. Demo cooperative & isolated demo farm
    coop, c = _ensure(
        db,
        Cooperative,
        _id("coop:demo"),
        name=DEMO_COOP_NAME,
        code=DEMO_COOP_CODE,
        region="Pune, Maharashtra",
        is_active=True,
    )
    track("cooperatives", c)

    farm, c = _ensure(
        db,
        Farm,
        _id("farm:demo"),
        cooperative_id=coop.id,
        name=DEMO_FARM_NAME,
        region="Pune, Maharashtra",
        address_text="Illustrative Demo Plot, Baramati Road (Not a Real Farm)",
        housing_type="loose",
        is_active=True,
    )
    track("farms", c)

    # Flush parent rows before scoped memberships
    db.flush()

    _, c = _ensure(
        db,
        FarmMembership,
        _id("fm:demo_viewer"),
        user_id=demo_user.id,
        farm_id=farm.id,
        membership_role=farm_role,
        status="active",
        granted_by_user_id=admin_attr_user.id,
    )
    track("farm_memberships", c)

    _, c = _ensure(
        db,
        CooperativeMembership,
        _id("cm:demo_viewer"),
        user_id=demo_user.id,
        cooperative_id=coop.id,
        membership_role=coop_role,
        status="active",
        granted_by_user_id=admin_attr_user.id,
    )
    track("cooperative_memberships", c)

    # 4. Eight realistic Indian dairy animals across species, ages, sexes, statuses
    today = date.today()
    animal_specs = [
        ("ganga", "DEMO-PA-001", "Ganga [DEMO]", "cow", "Gir", "female", today - timedelta(days=365 * 5 + 40), "active"),
        ("narmada", "DEMO-PA-002", "Narmada [DEMO]", "cow", "Sahiwal", "female", today - timedelta(days=365 * 4 + 120), "active"),
        ("kaveri", "DEMO-PA-003", "Kaveri [DEMO]", "cow", "HF Cross", "female", today - timedelta(days=365 * 3 + 200), "active"),
        ("kali", "DEMO-PA-004", "Kali [DEMO]", "buffalo", "Murrah", "female", today - timedelta(days=365 * 6 + 15), "active"),
        ("tara", "DEMO-PA-005", "Tara [DEMO]", "cow", "Jersey Cross", "female", today - timedelta(days=520), "active"),
        ("gopi", "DEMO-PA-006", "Gopi [DEMO]", "cow", "Gir", "female", today - timedelta(days=110), "active"),
        ("surya", "DEMO-PA-007", "Surya [DEMO]", "cow", "Sahiwal", "male", today - timedelta(days=75), "active"),
        ("laxmi", "DEMO-PA-008", "Laxmi [DEMO]", "buffalo", "Mehsana", "female", today - timedelta(days=365 * 9), "inactive"),
    ]
    animals: dict[str, Animal] = {}
    for key, tag, name, species, breed, sex, dob, status in animal_specs:
        mother_id = (
            animals["ganga"].id
            if key == "gopi"
            else animals["narmada"].id
            if key == "surya"
            else None
        )
        animal, c = _ensure(
            db,
            Animal,
            _id(f"animal:{key}"),
            current_farm_id=farm.id,
            pashu_aadhaar_tag=tag,
            display_name=name,
            species=species,
            breed=breed,
            sex=sex,
            dob=dob,
            dob_is_estimated=False,
            mother_animal_id=mother_id,
            status=status,
            created_by_user_id=admin_attr_user.id,
        )
        animals[key] = animal
        track("animals", c)

    db.flush()

    # 5. Complication categories
    cat_specs = [
        ("rfm", "DEMO_RFM", "Retained Fetal Membranes [DEMO]", "postpartum"),
        ("dystocia", "DEMO_DYSTOCIA", "Assisted Calving / Dystocia [DEMO]", "calving"),
        ("mastitis", "DEMO_MASTITIS", "Subclinical Udder Inflammation [DEMO]", "postpartum"),
    ]
    categories: dict[str, ComplicationCategory] = {}
    for key, code, label, group in cat_specs:
        cat, c = _ensure(
            db,
            ComplicationCategory,
            _id(f"cat:{key}"),
            code=code,
            label=label,
            group_name=group,
            description="Illustrative demo category for prototype walkthroughs.",
            is_vet_approved=True,
            approved_by_user_id=vet_user.id,
            approved_at=_utc(200),
            is_active=True,
        )
        categories[key] = cat
        track("complication_categories", c)

    db.flush()

    # 6. Reproductive events & complications spanning 6 months
    repro_specs = [
        ("ganga_ai", "ganga", "service_ai", 180, "verified", "Artificial insemination recorded [ILLUSTRATIVE DEMO]."),
        ("ganga_preg", "ganga", "pregnancy_check", 145, "verified", "Pregnancy check confirmed positive [ILLUSTRATIVE DEMO]."),
        ("ganga_calv", "ganga", "calving", 110, "verified", "Uncomplicated calving — female calf Gopi [ILLUSTRATIVE DEMO]."),
        ("narmada_calv", "narmada", "calving", 75, "verified", "Normal calving — male calf Surya [ILLUSTRATIVE DEMO]."),
        ("narmada_comp", "narmada", "complication", 72, "verified", "Mild postpartum retained membranes observed [ILLUSTRATIVE DEMO]."),
        ("kaveri_ai", "kaveri", "service_ai", 120, "verified", "Service AI recorded [ILLUSTRATIVE DEMO]."),
        ("kaveri_preg", "kaveri", "pregnancy_check", 80, "verified", "Pregnancy confirmed [ILLUSTRATIVE DEMO]."),
        ("kaveri_comp", "kaveri", "complication", 28, "not_verified", "Mild udder discomfort flagged for vet check [ILLUSTRATIVE DEMO]."),
        ("kali_ai", "kali", "service_ai", 160, "verified", "Murrah buffalo AI recorded [ILLUSTRATIVE DEMO]."),
        ("kali_calv", "kali", "calving", 18, "verified", "Assisted calving completed with vet present [ILLUSTRATIVE DEMO]."),
        ("kali_comp", "kali", "complication", 17, "verified", "Post-calving monitoring advised [ILLUSTRATIVE DEMO]."),
        ("tara_ai", "tara", "service_ai", 40, "not_verified", "First breeding service recorded [ILLUSTRATIVE DEMO]."),
    ]
    events: dict[str, ReproductiveEvent] = {}
    for key, akey, etype, days_ago, vstatus, notes in repro_specs:
        ev, c = _ensure(
            db,
            ReproductiveEvent,
            _id(f"repro:{key}"),
            animal_id=animals[akey].id,
            farm_id=farm.id,
            event_type=etype,
            occurred_at=_utc(days_ago),
            notes=notes,
            vet_verification_status=vstatus,
            verified_by_vet_id=vet_user.id if vstatus == "verified" else None,
            verified_at=_utc(max(days_ago - 1, 0)) if vstatus == "verified" else None,
            created_by_user_id=admin_attr_user.id,
        )
        events[key] = ev
        track("reproductive_events", c)

    db.flush()

    comp_specs = [
        ("narmada_rfm", "narmada_comp", "rfm", "mild", True),
        ("kaveri_mast", "kaveri_comp", "mastitis", "moderate", False),
        ("kali_dyst", "kali_comp", "dystocia", "moderate", True),
    ]
    for key, ekey, ckey, sev, vet_ok in comp_specs:
        _, c = _ensure(
            db,
            Complication,
            _id(f"comp:{key}"),
            reproductive_event_id=events[ekey].id,
            farm_id=farm.id,
            category_id=categories[ckey].id,
            severity=sev,
            description="Illustrative complication record for Demo Mode.",
            vet_approved_category=vet_ok,
            verified_by_vet_id=vet_user.id if vet_ok else None,
            verified_at=_utc(10) if vet_ok else None,
        )
        track("complications", c)

    # 7. Recovery cases, follow-ups, and reminders
    rc_done, c = _ensure(
        db,
        RecoveryCase,
        _id("rc:narmada"),
        animal_id=animals["narmada"].id,
        farm_id=farm.id,
        linked_event_id=events["narmada_comp"].id,
        status="completed",
        opened_at=_utc(72),
        due_date=today - timedelta(days=58),
        closed_at=_utc(55),
        closed_by_vet_id=vet_user.id,
    )
    track("recovery_cases", c)

    rc_overdue, c = _ensure(
        db,
        RecoveryCase,
        _id("rc:kaveri"),
        animal_id=animals["kaveri"].id,
        farm_id=farm.id,
        linked_event_id=events["kaveri_comp"].id,
        status="overdue",
        opened_at=_utc(28),
        due_date=today - timedelta(days=5),
    )
    track("recovery_cases", c)

    rc_planned, c = _ensure(
        db,
        RecoveryCase,
        _id("rc:kali"),
        animal_id=animals["kali"].id,
        farm_id=farm.id,
        linked_event_id=events["kali_comp"].id,
        status="planned",
        opened_at=_utc(17),
        due_date=today + timedelta(days=4),
    )
    track("recovery_cases", c)

    db.flush()

    fu_specs = [
        ("narmada_1", rc_done.id, 68, "completed", True, "Initial hydration and vet check [DEMO]."),
        ("narmada_2", rc_done.id, 60, "completed", True, "Full recovery confirmed by vet [DEMO]."),
        ("kaveri_1", rc_overdue.id, 14, "completed", False, "Temperature normal; follow-up scheduled [DEMO]."),
        ("kaveri_2", rc_overdue.id, 5, "overdue", False, "Overdue re-check reminder [DEMO]."),
        ("kali_1", rc_planned.id, -4, "planned", False, "Upcoming post-calving welfare review [DEMO]."),
    ]
    for key, rcid, days_ago, fstatus, vet_ok, notes in fu_specs:
        _, c = _ensure(
            db,
            Followup,
            _id(f"fu:{key}"),
            recovery_case_id=rcid,
            farm_id=farm.id,
            due_at=_utc(days_ago),
            completed_at=_utc(days_ago) if fstatus == "completed" else None,
            status=fstatus,
            performed_by_user_id=vet_user.id if fstatus == "completed" else None,
            verified_by_vet_id=vet_user.id if vet_ok else None,
            verified_at=_utc(days_ago) if vet_ok else None,
            notes=notes,
        )
        track("followups", c)

    _, c = _ensure(
        db,
        ReminderJob,
        _id("rem:kaveri_overdue"),
        recovery_case_id=rc_overdue.id,
        farm_id=farm.id,
        recipient_user_id=demo_user.id,
        reminder_type="overdue_followup",
        scheduled_for=_utc(5),
        status="pending",
        idempotency_key="demo-rem-kaveri-overdue",
    )
    track("reminder_jobs", c)

    _, c = _ensure(
        db,
        ReminderJob,
        _id("rem:kali_upcoming"),
        recovery_case_id=rc_planned.id,
        farm_id=farm.id,
        recipient_user_id=demo_user.id,
        reminder_type="upcoming_due",
        scheduled_for=_utc(-2),
        status="acknowledged",
        idempotency_key="demo-rem-kali-upcoming",
    )
    track("reminder_jobs", c)

    # 8. Interventions & drug declarations
    iv_specs = [
        ("narmada_iv", animals["narmada"].id, events["narmada_comp"].id, rc_done.id, "Supportive Therapy", "Postpartum recovery support [DEMO]", 71, "verified"),
        ("kaveri_iv", animals["kaveri"].id, events["kaveri_comp"].id, rc_overdue.id, "Udder Care Check", "Routine inflammation monitoring [DEMO]", 27, "not_verified"),
        ("kali_iv", animals["kali"].id, events["kali_comp"].id, rc_planned.id, "Assisted Calving Care", "Vet-attended delivery assistance [DEMO]", 18, "verified"),
        ("ganga_iv", animals["ganga"].id, events["ganga_calv"].id, None, "Post-Calving Nutrition", "Preventive wellness check [DEMO]", 109, "verified"),
    ]
    interventions: dict[str, InterventionLog] = {}
    for key, aid, eid, rcid, itype, reason, days_ago, vstatus in iv_specs:
        iv, c = _ensure(
            db,
            InterventionLog,
            _id(f"iv:{key}"),
            animal_id=aid,
            farm_id=farm.id,
            reproductive_event_id=eid,
            recovery_case_id=rcid,
            intervention_type=itype,
            clinical_reason=reason,
            practitioner_user_id=vet_user.id,
            practitioner_reg_no="DEMO-VET-001",
            occurred_at=_utc(days_ago),
            vet_verification_status=vstatus,
            verified_by_vet_id=vet_user.id if vstatus == "verified" else None,
            verified_at=_utc(max(days_ago - 1, 0)) if vstatus == "verified" else None,
            recorded_by_user_id=admin_attr_user.id,
        )
        interventions[key] = iv
        track("intervention_logs", c)

    db.flush()

    dd_specs = [
        ("oxytocin_pledge", "zero_oxytocin_pledge", None, None, None, "Illustrative zero-oxytocin farm welfare pledge [DEMO].", "verified"),
        ("iv_drug", "intervention_drug_record", interventions["narmada_iv"].id, "Electrolyte Solution [DEMO]", 0, "Supportive postpartum care [DEMO].", "verified"),
        ("withdrawal", "withdrawal_notice", None, "Illustrative Sample Course", 3, "Milk withdrawal observed per vet advice [DEMO].", "not_verified"),
    ]
    for key, dtype, ivid, dname, wdays, stmt, vstatus in dd_specs:
        _, c = _ensure(
            db,
            DrugDeclaration,
            _id(f"dd:{key}"),
            farm_id=farm.id,
            intervention_id=ivid,
            declaration_type=dtype,
            drug_name=dname,
            withdrawal_days=wdays,
            statement_text=stmt,
            declared_by_user_id=admin_attr_user.id,
            declared_at=_utc(30),
            verification_status=vstatus,
            verified_by_user_id=vet_user.id if vstatus == "verified" else None,
            verified_at=_utc(29) if vstatus == "verified" else None,
        )
        track("drug_declarations", c)

    # 9. Welfare rule version & historical monthly tiers
    rule, c = _ensure(
        db,
        WelfareRuleVersion,
        _id("rule:demo_v1"),
        version_code=DEMO_RULE_CODE,
        name="VeriHerd Illustrative Rule v1 [DEMO]",
        status="approved",
        active_principles=["reproductive_health", "calf_care"],
        deferred_principles=["feeding", "housing"],
        rule_config={
            "tier_cutoffs": {"gold": 85, "silver": 70, "bronze": 50},
            "note": "Illustrative prototype rule config — not production certification.",
        },
        approved_by_user_id=admin_attr_user.id,
        approved_at=_utc(180),
        effective_from=today - timedelta(days=180),
    )
    track("welfare_rule_versions", c)
    db.flush()

    tier_specs = [
        ("m3", today - timedelta(days=90), today - timedelta(days=61), "bronze", Decimal("0.68"), "62.0"),
        ("m2", today - timedelta(days=60), today - timedelta(days=31), "silver", Decimal("0.78"), "76.5"),
        ("m1", today - timedelta(days=30), today - timedelta(days=1), "gold", Decimal("0.86"), "88.0"),
    ]
    tiers: dict[str, WelfareTier] = {}
    for key, pstart, pend, tlabel, conf, rscore in tier_specs:
        wt, c = _ensure(
            db,
            WelfareTier,
            _id(f"tier:{key}"),
            farm_id=farm.id,
            rule_version_id=rule.id,
            period_start=pstart,
            period_end=pend,
            tier=tlabel,
            principle_scores={
                "reproductive_health": {"status": "scored", "score": float(rscore), "included_in_tier": True},
                "calf_care": {"status": "not_recorded", "score": None, "included_in_tier": False},
                "feeding": {"status": "not_recorded", "score": None, "included_in_tier": False},
                "housing": {"status": "not_recorded", "score": None, "included_in_tier": False},
            },
            indicator_inputs={"source": "illustrative_demo_seed"},
            confidence_score=conf,
            confidence_breakdown={"note": "Illustrative demo data coverage."},
            reasons=[f"[ILLUSTRATIVE DEMO] Period tier {tlabel} based on demo reproductive score {rscore}."],
            critical_floor_breached=False,
            calculated_by_user_id=admin_attr_user.id,
            verified_by_user_id=vet_user.id,
            verified_at=_utc(1),
        )
        tiers[key] = wt
        track("welfare_tiers", c)

    # 10. Inspector field checks & digital welfare passports
    _, c = _ensure(
        db,
        FieldCheck,
        _id("fc:1"),
        farm_id=farm.id,
        inspector_user_id=inspector_user.id,
        check_type="routine_audit",
        checked_at=_utc(45),
        findings="[ILLUSTRATIVE DEMO] Clean loose-housing shed, drinking troughs accessible.",
        outcome_status="verified",
    )
    track("field_checks", c)

    _, c = _ensure(
        db,
        FieldCheck,
        _id("fc:2"),
        farm_id=farm.id,
        inspector_user_id=inspector_user.id,
        check_type="drug_spot_check",
        checked_at=_utc(12),
        findings="[ILLUSTRATIVE DEMO] Zero-oxytocin declaration matched cabinet review.",
        outcome_status="verified",
    )
    track("field_checks", c)

    _, c = _ensure(
        db,
        WelfarePassport,
        _id("passport:ganga"),
        animal_id=animals["ganga"].id,
        farm_id=farm.id,
        passport_code="DEMO-PASS-001",
        snapshot_payload={
            "animal_tag": "DEMO-PA-001",
            "species": "cow",
            "breed": "Gir",
            "tier": "gold",
            "note": "[ILLUSTRATIVE DEMO] Snapshot for prototype walkthrough.",
        },
        rule_version_id=rule.id,
        status="active",
        generated_by_user_id=admin_attr_user.id,
        generated_at=_utc(10),
    )
    track("welfare_passports", c)

    # 11. Verified NGO, calves, and adoption records
    ngo, c = _ensure(
        db,
        NgoOrganization,
        _id("ngo:demo"),
        name="Kamdhenu Demo Gaushala [ILLUSTRATIVE DEMO]",
        registration_no="DEMO-NGO-001",
        region="Pune, Maharashtra",
        contact_name="Demo Coordinator",
        verification_status="verified",
        verified_by_user_id=admin_attr_user.id,
        verified_at=_utc(150),
        is_active=True,
    )
    track("ngo_organizations", c)
    db.flush()

    _, c = _ensure(
        db,
        NgoMembership,
        _id("ngom:admin"),
        user_id=admin_attr_user.id,
        ngo_organization_id=ngo.id,
        membership_role="ngo_admin",
        status="active",
        granted_by_user_id=admin_attr_user.id,
    )
    track("ngo_memberships", c)

    calf_gopi, c = _ensure(
        db,
        Calf,
        _id("calf:gopi"),
        farm_id=farm.id,
        mother_animal_id=animals["ganga"].id,
        calving_event_id=events["ganga_calv"].id,
        calf_animal_id=animals["gopi"].id,
        sex="female",
        born_at=_utc(110),
        registration_status="retained",
        created_by_user_id=admin_attr_user.id,
    )
    track("calves", c)

    calf_surya, c = _ensure(
        db,
        Calf,
        _id("calf:surya"),
        farm_id=farm.id,
        mother_animal_id=animals["narmada"].id,
        calving_event_id=events["narmada_calv"].id,
        calf_animal_id=animals["surya"].id,
        sex="male",
        born_at=_utc(75),
        registration_status="listed_for_adoption",
        created_by_user_id=admin_attr_user.id,
    )
    track("calves", c)

    calf_kali_male, c = _ensure(
        db,
        Calf,
        _id("calf:kali_m"),
        farm_id=farm.id,
        mother_animal_id=animals["kali"].id,
        calving_event_id=events["kali_calv"].id,
        sex="male",
        born_at=_utc(18),
        registration_status="adopted",
        created_by_user_id=admin_attr_user.id,
    )
    track("calves", c)
    db.flush()

    _, c = _ensure(
        db,
        CalfAdoption,
        _id("adopt:surya"),
        calf_id=calf_surya.id,
        farm_id=farm.id,
        listing_status="listed",
        listed_at=_utc(40),
        transport_notes="[ILLUSTRATIVE DEMO] Available for verified Gaushala care.",
        survival_check_status="pending",
    )
    track("calf_adoptions", c)

    _, c = _ensure(
        db,
        CalfAdoption,
        _id("adopt:kali_m"),
        calf_id=calf_kali_male.id,
        farm_id=farm.id,
        listing_status="survival_confirmed",
        claiming_ngo_id=ngo.id,
        claiming_ngo_user_id=admin_attr_user.id,
        listed_at=_utc(15),
        claimed_at=_utc(12),
        handover_at=_utc(10),
        transport_notes="[ILLUSTRATIVE DEMO] Handover documented with verified NGO.",
        survival_check_status="confirmed_alive",
        survival_checked_at=_utc(3),
        survival_notes="[ILLUSTRATIVE DEMO] Calf healthy at follow-up check.",
    )
    track("calf_adoptions", c)

    # 12. Cooperative bonus run (maker != checker) & published milk batch QR
    bonus_run, c = _ensure(
        db,
        CooperativeBonusRun,
        _id("bonus:demo_r1"),
        cooperative_id=coop.id,
        period_start=today - timedelta(days=30),
        period_end=today - timedelta(days=1),
        rule_version_id=rule.id,
        bonus_rule_config={"gold": 2.5, "silver": 1.5, "bronze": 0.5, "note": "DEMO"},
        run_number=1,
        status="approved",
        currency="INR",
        total_amount=Decimal("6250.00"),
        calculated_by_user_id=admin_attr_user.id,
        calculated_at=_utc(2),
        approved_by_user_id=inspector_user.id,
        approved_at=_utc(1),
        notes="[ILLUSTRATIVE DEMO] Approved bonus run demonstrating maker-checker.",
    )
    track("cooperative_bonus_runs", c)
    db.flush()

    _, c = _ensure(
        db,
        FarmBonusLine,
        _id("bline:demo_1"),
        bonus_run_id=bonus_run.id,
        cooperative_id=coop.id,
        farm_id=farm.id,
        welfare_tier_id=tiers["m1"].id,
        litres=Decimal("2500.00"),
        eligible_tier="gold",
        rate_per_litre=Decimal("2.50"),
        amount=Decimal("6250.00"),
        verification_state="verified",
        calculation_snapshot={"tier": "gold", "source": "illustrative_demo_seed"},
    )
    track("farm_bonus_lines", c)

    batch, c = _ensure(
        db,
        MilkBatch,
        _id("batch:demo_1"),
        cooperative_id=coop.id,
        batch_code="DEMO-BATCH-2026-01",
        public_qr_code=DEMO_QR_CODE,
        collection_period_start=_utc(7),
        collection_period_end=_utc(1),
        total_volume=Decimal("2500.00"),
        volume_unit="litres",
        status="published",
        published_by_user_id=admin_attr_user.id,
        published_at=_utc(1),
    )
    track("milk_batches", c)
    db.flush()

    _, c = _ensure(
        db,
        BatchFarmShare,
        _id("share:demo_1"),
        batch_id=batch.id,
        cooperative_id=coop.id,
        farm_id=farm.id,
        welfare_tier_id=tiers["m1"].id,
        tier_at_collection="gold",
        share_value=Decimal("100.00"),
        share_unit="percent",
    )
    track("batch_farm_shares", c)

    # 13. Grounded AI summary citing real seeded event UUIDs
    _, c = _ensure(
        db,
        AiSummary,
        _id("ai:ganga_summary"),
        animal_id=animals["ganga"].id,
        farm_id=farm.id,
        requested_by_user_id=admin_attr_user.id,
        question_text="Summarize recorded reproductive history for Ganga [DEMO].",
        summary_text=(
            "[ILLUSTRATIVE DEMO] Ganga (Gir, DEMO-PA-001) has 3 verified reproductive records: "
            "service AI (180 days ago), confirmed pregnancy check (145 days ago), and an "
            "uncomplicated calving producing female calf Gopi (110 days ago)."
        ),
        retrieval_method="deterministic_grounded_v1",
        retrieval_scope={"animal_id": str(animals["ganga"].id), "farm_id": str(farm.id)},
        source_event_ids=[
            str(events["ganga_ai"].id),
            str(events["ganga_preg"].id),
            str(events["ganga_calv"].id),
        ],
        is_insufficient_evidence=False,
        model_name="deterministic-template-v1",
        disclaimer_label="Illustrative demo summary — grounded in demo records only, not veterinary advice.",
        status="completed",
    )
    track("ai_summaries", c)

    return counts


_REGIONAL_NS = uuid.UUID("c4a7b2e1-8d3f-4c9a-9e6b-1f2a3b4c5d6e")
SAHYADRI_COOP_CODE = "SMPC-SAT-01"
SAHYADRI_FARM_NAME = "Sahyadri Dairy Farm"
SAHYADRI_QR_CODE = "SMPC-QR-2026-01"
GODAVARI_COOP_CODE = "GVDC-NSK-01"
GODAVARI_FARM_NAME = "Godavari Livestock Farm"
GODAVARI_QR_CODE = "GVDC-QR-2026-01"


def _rid(label: str) -> uuid.UUID:
    return uuid.uuid5(_REGIONAL_NS, label)


def seed_regional_farms(
    db,
    *,
    owner_email: str,
    farm_role: str = "owner",
    coop_role: str = "coop_viewer",
) -> dict[str, dict[str, int]]:
    """Idempotently seed Sahyadri Dairy Farm & Godavari Livestock Farm.

    - Zero occurrences of the word 'demo' in any inserted farm, animal, tag,
      record description, cooperative, NGO, rule, QR code, or summary.
    - Reuses the existing active `owner_email` row without modifying it.
    - Leaves Nandini Dairy Farm and any existing farms completely untouched.
    - Leaves Smart Shed CCTV unseeded (no fake videos or detections).
    """
    from sqlalchemy import func

    email_norm = owner_email.strip().lower()
    owner_user = (
        db.query(User).filter(func.lower(User.email) == email_norm).one_or_none()
    )
    if owner_user is None:
        raise RuntimeError(f"Existing user {email_norm!r} not found in public.users.")
    if not owner_user.is_active:
        raise RuntimeError(f"Existing user {email_norm!r} is inactive.")

    per_farm: dict[str, dict[str, int]] = {"shared": {}, "sahyadri": {}, "godavari": {}}

    def track(bucket: str, table: str, created: bool) -> None:
        if created:
            per_farm[bucket][table] = per_farm[bucket].get(table, 0) + 1

    # Non-loginable attribution users (zero 'demo' terminology)
    vet_sat, c = _ensure(
        db,
        User,
        _rid("user:vet_sat"),
        auth_subject="seed-regional-vet-sat-no-login",
        full_name="Dr. Anil Joshi",
        email=None,
        platform_role="standard",
        language_pref="mr",
        practitioner_license_no="MH-VET-SAT-402",
        is_active=False,
    )
    track("shared", "users", c)

    vet_nsk, c = _ensure(
        db,
        User,
        _rid("user:vet_nsk"),
        auth_subject="seed-regional-vet-nsk-no-login",
        full_name="Dr. Sunita Pawar",
        email=None,
        platform_role="standard",
        language_pref="mr",
        practitioner_license_no="MH-VET-NSK-518",
        is_active=False,
    )
    track("shared", "users", c)

    insp_reg, c = _ensure(
        db,
        User,
        _rid("user:inspector_reg"),
        auth_subject="seed-regional-inspector-no-login",
        full_name="Vikram Shinde",
        email=None,
        platform_role="standard",
        language_pref="en",
        is_active=False,
    )
    track("shared", "users", c)

    desk_user, c = _ensure(
        db,
        User,
        _rid("user:records_desk"),
        auth_subject="seed-regional-records-desk-no-login",
        full_name="Cooperative Records Desk",
        email=None,
        platform_role="standard",
        language_pref="en",
        is_active=False,
    )
    track("shared", "users", c)
    db.flush()

    # Standard complication categories (no 'demo' terminology)
    std_cats: dict[str, ComplicationCategory] = {}
    for key, code, label, group in [
        ("rfm", "RFM_STD", "Retained Fetal Membranes", "postpartum"),
        ("dystocia", "DYSTOCIA_STD", "Assisted Calving / Dystocia", "calving"),
        ("mastitis", "MASTITIS_STD", "Subclinical Udder Inflammation", "postpartum"),
    ]:
        existing_cat = db.query(ComplicationCategory).filter(ComplicationCategory.code == code).one_or_none()
        if existing_cat is not None:
            std_cats[key] = existing_cat
        else:
            cat, c = _ensure(
                db,
                ComplicationCategory,
                _rid(f"cat:{key}"),
                code=code,
                label=label,
                group_name=group,
                description="Standard veterinary-approved reproductive complication category.",
                is_vet_approved=True,
                approved_by_user_id=vet_sat.id,
                approved_at=_utc(240),
                is_active=True,
            )
            std_cats[key] = cat
            track("shared", "complication_categories", c)
    db.flush()

    today = date.today()

    # =========================================================================
    # FARM 1: Sahyadri Dairy Farm (Satara — 12 animals, strong welfare trend)
    # =========================================================================
    s_coop, c = _ensure(
        db,
        Cooperative,
        _rid("coop:sahyadri"),
        name="Sahyadri Milk Producers Cooperative",
        code=SAHYADRI_COOP_CODE,
        region="Satara, Maharashtra",
        is_active=True,
    )
    track("sahyadri", "cooperatives", c)

    s_farm, c = _ensure(
        db,
        Farm,
        _rid("farm:sahyadri"),
        cooperative_id=s_coop.id,
        name=SAHYADRI_FARM_NAME,
        region="Satara, Maharashtra",
        address_text="Plot 14, Karad Dairy Corridor, Satara District",
        housing_type="loose",
        is_active=True,
    )
    track("sahyadri", "farms", c)
    db.flush()

    _, c = _ensure(
        db,
        FarmMembership,
        _rid("fm:sahyadri_owner"),
        user_id=owner_user.id,
        farm_id=s_farm.id,
        membership_role=farm_role,
        status="active",
        granted_by_user_id=desk_user.id,
    )
    track("sahyadri", "farm_memberships", c)

    _, c = _ensure(
        db,
        CooperativeMembership,
        _rid("cm:sahyadri_owner"),
        user_id=owner_user.id,
        cooperative_id=s_coop.id,
        membership_role=coop_role,
        status="active",
        granted_by_user_id=desk_user.id,
    )
    track("sahyadri", "cooperative_memberships", c)

    s_specs = [
        ("s01", "MH-SAT-001", "Kaveri", "cow", "Gir", "female", today - timedelta(days=365 * 6 + 30), "active", None),
        ("s02", "MH-SAT-002", "Indrayani", "cow", "Gir", "female", today - timedelta(days=365 * 5 + 90), "active", None),
        ("s03", "MH-SAT-003", "Godai", "cow", "Gir", "female", today - timedelta(days=365 * 4 + 150), "active", None),
        ("s04", "MH-SAT-004", "Radha", "cow", "Sahiwal", "female", today - timedelta(days=365 * 5 + 10), "active", None),
        ("s05", "MH-SAT-005", "Gauri", "cow", "Sahiwal", "female", today - timedelta(days=365 * 3 + 210), "active", None),
        ("s06", "MH-SAT-006", "Nandita", "cow", "HF Cross", "female", today - timedelta(days=365 * 4 + 60), "active", None),
        ("s07", "MH-SAT-007", "Kalyani", "cow", "HF Cross", "female", today - timedelta(days=365 * 3 + 120), "active", None),
        ("s08", "MH-SAT-008", "Bhawani", "buffalo", "Murrah", "female", today - timedelta(days=365 * 6 + 110), "active", None),
        ("s09", "MH-SAT-009", "Tulja", "buffalo", "Murrah", "female", today - timedelta(days=365 * 4 + 45), "active", None),
        ("s10", "MH-SAT-010", "Yamuna", "buffalo", "Pandharpuri", "female", today - timedelta(days=365 * 5 + 200), "active", None),
        ("s11", "MH-SAT-011", "Rukmini", "cow", "Gir", "female", today - timedelta(days=135), "active", "s01"),
        ("s12", "MH-SAT-012", "Balram", "cow", "Sahiwal", "male", today - timedelta(days=88), "active", "s04"),
    ]
    s_animals: dict[str, Animal] = {}
    for key, tag, name, sp, breed, sex, dob, st, mkey in s_specs:
        a, c = _ensure(
            db,
            Animal,
            _rid(f"s:animal:{key}"),
            current_farm_id=s_farm.id,
            pashu_aadhaar_tag=tag,
            display_name=name,
            species=sp,
            breed=breed,
            sex=sex,
            dob=dob,
            dob_is_estimated=False,
            mother_animal_id=s_animals[mkey].id if mkey else None,
            status=st,
            created_by_user_id=desk_user.id,
        )
        s_animals[key] = a
        track("sahyadri", "animals", c)
    db.flush()

    s_repro_specs = [
        ("r1", "s01", "service_ai", 210, "verified", "Timed artificial insemination completed."),
        ("r2", "s01", "pregnancy_check", 175, "verified", "Ultrasound confirmed healthy gestation."),
        ("r3", "s01", "calving", 135, "verified", "Normal unassisted calving; female calf Rukmini."),
        ("r4", "s04", "service_ai", 160, "verified", "Sahiwal breeding service recorded."),
        ("r5", "s04", "calving", 88, "verified", "Healthy calving; male calf Balram."),
        ("r6", "s06", "complication", 62, "verified", "Mild retained fetal membranes addressed promptly."),
        ("r7", "s08", "service_ai", 190, "verified", "Murrah buffalo AI service logged."),
        ("r8", "s08", "calving", 24, "verified", "Normal calving attended by farm staff."),
        ("r9", "s09", "complication", 15, "verified", "Routine postpartum udder check flagged mild inflammation."),
        ("r10", "s05", "service_ai", 32, "not_verified", "Breeding service awaiting pregnancy check."),
    ]
    s_events: dict[str, ReproductiveEvent] = {}
    for key, akey, etype, dago, vst, notes in s_repro_specs:
        ev, c = _ensure(
            db,
            ReproductiveEvent,
            _rid(f"s:repro:{key}"),
            animal_id=s_animals[akey].id,
            farm_id=s_farm.id,
            event_type=etype,
            occurred_at=_utc(dago),
            notes=notes,
            vet_verification_status=vst,
            verified_by_vet_id=vet_sat.id if vst == "verified" else None,
            verified_at=_utc(max(dago - 1, 0)) if vst == "verified" else None,
            created_by_user_id=desk_user.id,
        )
        s_events[key] = ev
        track("sahyadri", "reproductive_events", c)
    db.flush()

    for key, ekey, ckey, sev in [
        ("c1", "r6", "rfm", "mild"),
        ("c2", "r9", "mastitis", "mild"),
    ]:
        _, c = _ensure(
            db,
            Complication,
            _rid(f"s:comp:{key}"),
            reproductive_event_id=s_events[ekey].id,
            farm_id=s_farm.id,
            category_id=std_cats[ckey].id,
            severity=sev,
            description="Postpartum observation logged and reviewed by attending veterinarian.",
            vet_approved_category=True,
            verified_by_vet_id=vet_sat.id,
            verified_at=_utc(12),
        )
        track("sahyadri", "complications", c)

    s_rc1, c = _ensure(
        db,
        RecoveryCase,
        _rid("s:rc:1"),
        animal_id=s_animals["s06"].id,
        farm_id=s_farm.id,
        linked_event_id=s_events["r6"].id,
        status="completed",
        opened_at=_utc(62),
        due_date=today - timedelta(days=48),
        closed_at=_utc(45),
        closed_by_vet_id=vet_sat.id,
    )
    track("sahyadri", "recovery_cases", c)

    s_rc2, c = _ensure(
        db,
        RecoveryCase,
        _rid("s:rc:2"),
        animal_id=s_animals["s09"].id,
        farm_id=s_farm.id,
        linked_event_id=s_events["r9"].id,
        status="planned",
        opened_at=_utc(15),
        due_date=today + timedelta(days=6),
    )
    track("sahyadri", "recovery_cases", c)
    db.flush()

    for key, rcid, dago, fst, vok, notes in [
        ("f1", s_rc1.id, 58, "completed", True, "Hydration and uterine recovery confirmed on track."),
        ("f2", s_rc1.id, 46, "completed", True, "Full recovery cleared by Dr. Joshi."),
        ("f3", s_rc2.id, 10, "completed", True, "Somatic check improving with supportive care."),
        ("f4", s_rc2.id, -6, "planned", False, "Final postpartum welfare clearance scheduled."),
    ]:
        _, c = _ensure(
            db,
            Followup,
            _rid(f"s:fu:{key}"),
            recovery_case_id=rcid,
            farm_id=s_farm.id,
            due_at=_utc(dago),
            completed_at=_utc(dago) if fst == "completed" else None,
            status=fst,
            performed_by_user_id=vet_sat.id if fst == "completed" else None,
            verified_by_vet_id=vet_sat.id if vok else None,
            verified_at=_utc(dago) if vok else None,
            notes=notes,
        )
        track("sahyadri", "followups", c)

    _, c = _ensure(
        db,
        ReminderJob,
        _rid("s:rem:1"),
        recovery_case_id=s_rc2.id,
        farm_id=s_farm.id,
        recipient_user_id=owner_user.id,
        reminder_type="upcoming_due",
        scheduled_for=_utc(-3),
        status="pending",
        idempotency_key="smpc-rem-s09-upcoming",
    )
    track("sahyadri", "reminder_jobs", c)

    s_iv1, c = _ensure(
        db,
        InterventionLog,
        _rid("s:iv:1"),
        animal_id=s_animals["s06"].id,
        farm_id=s_farm.id,
        reproductive_event_id=s_events["r6"].id,
        recovery_case_id=s_rc1.id,
        intervention_type="Postpartum Supportive Care",
        clinical_reason="Retained membrane clearance and oral electrolyte support.",
        practitioner_user_id=vet_sat.id,
        practitioner_reg_no="MH-VET-SAT-402",
        occurred_at=_utc(61),
        vet_verification_status="verified",
        verified_by_vet_id=vet_sat.id,
        verified_at=_utc(60),
        recorded_by_user_id=desk_user.id,
    )
    track("sahyadri", "intervention_logs", c)

    for key, aid, eid, rcid, itype, reason, dago in [
        ("iv2", s_animals["s09"].id, s_events["r9"].id, s_rc2.id, "Udder Hygiene Protocol", "Warm compress and routine monitoring for mild inflammation.", 14),
        ("iv3", s_animals["s01"].id, s_events["r3"].id, None, "Post-Calving Nutrition", "Mineral supplementation and colostrum management.", 134),
    ]:
        _, c = _ensure(
            db,
            InterventionLog,
            _rid(f"s:{key}"),
            animal_id=aid,
            farm_id=s_farm.id,
            reproductive_event_id=eid,
            recovery_case_id=rcid,
            intervention_type=itype,
            clinical_reason=reason,
            practitioner_user_id=vet_sat.id,
            practitioner_reg_no="MH-VET-SAT-402",
            occurred_at=_utc(dago),
            vet_verification_status="verified",
            verified_by_vet_id=vet_sat.id,
            verified_at=_utc(max(dago - 1, 0)),
            recorded_by_user_id=desk_user.id,
        )
        track("sahyadri", "intervention_logs", c)
    db.flush()

    for key, dtype, ivid, dname, wdays, stmt in [
        ("d1", "zero_oxytocin_pledge", None, None, None, "Annual zero-oxytocin pledge signed for Sahyadri Dairy Farm."),
        ("d2", "intervention_drug_record", s_iv1.id, "Calcium & Electrolyte Drench", 0, "Supportive postpartum mineral therapy; zero withdrawal."),
    ]:
        _, c = _ensure(
            db,
            DrugDeclaration,
            _rid(f"s:dd:{key}"),
            farm_id=s_farm.id,
            intervention_id=ivid,
            declaration_type=dtype,
            drug_name=dname,
            withdrawal_days=wdays,
            statement_text=stmt,
            declared_by_user_id=desk_user.id,
            declared_at=_utc(40),
            verification_status="verified",
            verified_by_user_id=vet_sat.id,
            verified_at=_utc(39),
        )
        track("sahyadri", "drug_declarations", c)

    s_rule, c = _ensure(
        db,
        WelfareRuleVersion,
        _rid("s:rule:v1"),
        version_code="SAHYADRI-RULE-V1",
        name="Sahyadri Cooperative Welfare Standard v1",
        status="approved",
        active_principles=["reproductive_health", "calf_care"],
        deferred_principles=["feeding", "housing"],
        rule_config={"tier_cutoffs": {"gold": 85, "silver": 70, "bronze": 50}},
        approved_by_user_id=desk_user.id,
        approved_at=_utc(200),
        effective_from=today - timedelta(days=200),
    )
    track("sahyadri", "welfare_rule_versions", c)
    db.flush()

    s_tiers: dict[str, WelfareTier] = {}
    for key, ps, pe, tl, conf, sc in [
        ("m3", today - timedelta(days=90), today - timedelta(days=61), "silver", Decimal("0.81"), 78.5),
        ("m2", today - timedelta(days=60), today - timedelta(days=31), "gold", Decimal("0.89"), 87.0),
        ("m1", today - timedelta(days=30), today - timedelta(days=1), "gold", Decimal("0.92"), 91.5),
    ]:
        wt, c = _ensure(
            db,
            WelfareTier,
            _rid(f"s:tier:{key}"),
            farm_id=s_farm.id,
            rule_version_id=s_rule.id,
            period_start=ps,
            period_end=pe,
            tier=tl,
            principle_scores={
                "reproductive_health": {"status": "scored", "score": sc, "included_in_tier": True},
                "calf_care": {"status": "not_recorded", "score": None, "included_in_tier": False},
                "feeding": {"status": "not_recorded", "score": None, "included_in_tier": False},
                "housing": {"status": "not_recorded", "score": None, "included_in_tier": False},
            },
            indicator_inputs={"herd_size": 12, "housing": "loose"},
            confidence_score=conf,
            confidence_breakdown={"verified_events_ratio": float(conf)},
            reasons=[f"Period tier {tl} from verified reproductive health score {sc}."],
            critical_floor_breached=False,
            calculated_by_user_id=desk_user.id,
            verified_by_user_id=vet_sat.id,
            verified_at=_utc(2),
        )
        s_tiers[key] = wt
        track("sahyadri", "welfare_tiers", c)

    for key, ctype, dago, findings in [
        ("fc1", "routine_audit", 50, "Loose housing clean and well-ventilated; bedding dry across stalls."),
        ("fc2", "calf_adoption_check", 16, "Verified Gaushala handover records and calf health certificates complete."),
    ]:
        _, c = _ensure(
            db,
            FieldCheck,
            _rid(f"s:{key}"),
            farm_id=s_farm.id,
            inspector_user_id=insp_reg.id,
            check_type=ctype,
            checked_at=_utc(dago),
            findings=findings,
            outcome_status="verified",
        )
        track("sahyadri", "field_checks", c)

    for key, akey, pcode, breed in [
        ("p1", "s01", "PASS-SAT-001", "Gir"),
        ("p2", "s08", "PASS-SAT-002", "Murrah"),
    ]:
        _, c = _ensure(
            db,
            WelfarePassport,
            _rid(f"s:{key}"),
            animal_id=s_animals[akey].id,
            farm_id=s_farm.id,
            passport_code=pcode,
            snapshot_payload={"farm": SAHYADRI_FARM_NAME, "breed": breed, "tier": "gold"},
            rule_version_id=s_rule.id,
            status="active",
            generated_by_user_id=desk_user.id,
            generated_at=_utc(8),
        )
        track("sahyadri", "welfare_passports", c)

    s_ngo, c = _ensure(
        db,
        NgoOrganization,
        _rid("s:ngo"),
        name="Kamdhenu Seva Trust",
        registration_no="NGO-SAT-2026",
        region="Satara, Maharashtra",
        contact_name="Prakash More",
        verification_status="verified",
        verified_by_user_id=desk_user.id,
        verified_at=_utc(190),
        is_active=True,
    )
    track("sahyadri", "ngo_organizations", c)
    db.flush()

    _, c = _ensure(
        db,
        NgoMembership,
        _rid("s:ngom"),
        user_id=desk_user.id,
        ngo_organization_id=s_ngo.id,
        membership_role="ngo_admin",
        status="active",
        granted_by_user_id=desk_user.id,
    )
    track("sahyadri", "ngo_memberships", c)

    s_c1, c = _ensure(
        db,
        Calf,
        _rid("s:calf:1"),
        farm_id=s_farm.id,
        mother_animal_id=s_animals["s01"].id,
        calving_event_id=s_events["r3"].id,
        calf_animal_id=s_animals["s11"].id,
        sex="female",
        born_at=_utc(135),
        registration_status="retained",
        created_by_user_id=desk_user.id,
    )
    track("sahyadri", "calves", c)

    s_c2, c = _ensure(
        db,
        Calf,
        _rid("s:calf:2"),
        farm_id=s_farm.id,
        mother_animal_id=s_animals["s04"].id,
        calving_event_id=s_events["r5"].id,
        calf_animal_id=s_animals["s12"].id,
        sex="male",
        born_at=_utc(88),
        registration_status="adopted",
        created_by_user_id=desk_user.id,
    )
    track("sahyadri", "calves", c)

    s_c3, c = _ensure(
        db,
        Calf,
        _rid("s:calf:3"),
        farm_id=s_farm.id,
        mother_animal_id=s_animals["s08"].id,
        calving_event_id=s_events["r8"].id,
        sex="male",
        born_at=_utc(24),
        registration_status="adopted",
        created_by_user_id=desk_user.id,
    )
    track("sahyadri", "calves", c)
    db.flush()

    _, c = _ensure(
        db,
        CalfAdoption,
        _rid("s:adopt:1"),
        calf_id=s_c2.id,
        farm_id=s_farm.id,
        listing_status="survival_confirmed",
        claiming_ngo_id=s_ngo.id,
        claiming_ngo_user_id=desk_user.id,
        listed_at=_utc(65),
        claimed_at=_utc(55),
        handover_at=_utc(50),
        transport_notes="Safe morning transfer in ventilated carrier.",
        survival_check_status="confirmed_alive",
        survival_checked_at=_utc(10),
        survival_notes="Healthy weight gain confirmed during 40-day follow-up.",
    )
    track("sahyadri", "calf_adoptions", c)

    _, c = _ensure(
        db,
        CalfAdoption,
        _rid("s:adopt:2"),
        calf_id=s_c3.id,
        farm_id=s_farm.id,
        listing_status="handover_completed",
        claiming_ngo_id=s_ngo.id,
        claiming_ngo_user_id=desk_user.id,
        listed_at=_utc(20),
        claimed_at=_utc(16),
        handover_at=_utc(12),
        transport_notes="Handover signed off at Kamdhenu Seva Trust shelter.",
        survival_check_status="pending",
    )
    track("sahyadri", "calf_adoptions", c)

    s_br, c = _ensure(
        db,
        CooperativeBonusRun,
        _rid("s:bonus:r1"),
        cooperative_id=s_coop.id,
        period_start=today - timedelta(days=30),
        period_end=today - timedelta(days=1),
        rule_version_id=s_rule.id,
        bonus_rule_config={"gold": 2.5, "silver": 1.5, "bronze": 0.5},
        run_number=1,
        status="approved",
        currency="INR",
        total_amount=Decimal("10500.00"),
        calculated_by_user_id=desk_user.id,
        calculated_at=_utc(3),
        approved_by_user_id=insp_reg.id,
        approved_at=_utc(2),
        notes="Monthly Gold-tier welfare incentive approved under maker-checker review.",
    )
    track("sahyadri", "cooperative_bonus_runs", c)
    db.flush()

    _, c = _ensure(
        db,
        FarmBonusLine,
        _rid("s:bline:1"),
        bonus_run_id=s_br.id,
        cooperative_id=s_coop.id,
        farm_id=s_farm.id,
        welfare_tier_id=s_tiers["m1"].id,
        litres=Decimal("4200.00"),
        eligible_tier="gold",
        rate_per_litre=Decimal("2.50"),
        amount=Decimal("10500.00"),
        verification_state="verified",
        calculation_snapshot={"tier": "gold", "period": "last_30_days"},
    )
    track("sahyadri", "farm_bonus_lines", c)

    s_batch, c = _ensure(
        db,
        MilkBatch,
        _rid("s:batch:1"),
        cooperative_id=s_coop.id,
        batch_code="SMPC-BATCH-2026-01",
        public_qr_code=SAHYADRI_QR_CODE,
        collection_period_start=_utc(7),
        collection_period_end=_utc(1),
        total_volume=Decimal("4200.00"),
        volume_unit="litres",
        status="published",
        published_by_user_id=desk_user.id,
        published_at=_utc(1),
    )
    track("sahyadri", "milk_batches", c)
    db.flush()

    _, c = _ensure(
        db,
        BatchFarmShare,
        _rid("s:share:1"),
        batch_id=s_batch.id,
        cooperative_id=s_coop.id,
        farm_id=s_farm.id,
        welfare_tier_id=s_tiers["m1"].id,
        tier_at_collection="gold",
        share_value=Decimal("100.00"),
        share_unit="percent",
    )
    track("sahyadri", "batch_farm_shares", c)

    _, c = _ensure(
        db,
        AiSummary,
        _rid("s:ai:1"),
        animal_id=s_animals["s01"].id,
        farm_id=s_farm.id,
        requested_by_user_id=desk_user.id,
        question_text="Summarize reproductive milestones for Kaveri (MH-SAT-001).",
        summary_text=(
            "Kaveri (Gir, MH-SAT-001) has 3 verified reproductive records: artificial "
            "insemination, confirmed healthy pregnancy check, and a normal unassisted "
            "calving producing female calf Rukmini."
        ),
        retrieval_method="deterministic_grounded_v1",
        retrieval_scope={"animal_id": str(s_animals["s01"].id), "farm_id": str(s_farm.id)},
        source_event_ids=[str(s_events["r1"].id), str(s_events["r2"].id), str(s_events["r3"].id)],
        is_insufficient_evidence=False,
        model_name="deterministic-template-v1",
        disclaimer_label="Grounded record summary only — not veterinary diagnosis or medical advice.",
        status="completed",
    )
    track("sahyadri", "ai_summaries", c)

    # =========================================================================
    # FARM 2: Godavari Livestock Farm (Nashik — 6 animals, recovering welfare)
    # =========================================================================
    g_coop, c = _ensure(
        db,
        Cooperative,
        _rid("coop:godavari"),
        name="Godavari Valley Dairy Cooperative",
        code=GODAVARI_COOP_CODE,
        region="Nashik, Maharashtra",
        is_active=True,
    )
    track("godavari", "cooperatives", c)

    g_farm, c = _ensure(
        db,
        Farm,
        _rid("farm:godavari"),
        cooperative_id=g_coop.id,
        name=GODAVARI_FARM_NAME,
        region="Nashik, Maharashtra",
        address_text="Survey 28, Niphad Livestock Lane, Nashik District",
        housing_type="mixed",
        is_active=True,
    )
    track("godavari", "farms", c)
    db.flush()

    _, c = _ensure(
        db,
        FarmMembership,
        _rid("fm:godavari_owner"),
        user_id=owner_user.id,
        farm_id=g_farm.id,
        membership_role=farm_role,
        status="active",
        granted_by_user_id=desk_user.id,
    )
    track("godavari", "farm_memberships", c)

    _, c = _ensure(
        db,
        CooperativeMembership,
        _rid("cm:godavari_owner"),
        user_id=owner_user.id,
        cooperative_id=g_coop.id,
        membership_role=coop_role,
        status="active",
        granted_by_user_id=desk_user.id,
    )
    track("godavari", "cooperative_memberships", c)

    g_specs = [
        ("g01", "MH-NSK-001", "Sitara", "cow", "Deoni", "female", today - timedelta(days=365 * 5 + 80), "active", None),
        ("g02", "MH-NSK-002", "Chandrika", "cow", "Red Sindhi", "female", today - timedelta(days=365 * 4 + 30), "active", None),
        ("g03", "MH-NSK-003", "Kaveri-N", "buffalo", "Mehsana", "female", today - timedelta(days=365 * 6 + 40), "active", None),
        ("g04", "MH-NSK-004", "Ragini", "cow", "Jersey Cross", "female", today - timedelta(days=365 * 3 + 90), "active", None),
        ("g05", "MH-NSK-005", "Veera", "cow", "Deoni", "male", today - timedelta(days=62), "active", "g01"),
        ("g06", "MH-NSK-006", "Savitri", "cow", "Red Sindhi", "female", today - timedelta(days=365 * 10), "inactive", None),
    ]
    g_animals: dict[str, Animal] = {}
    for key, tag, name, sp, breed, sex, dob, st, mkey in g_specs:
        a, c = _ensure(
            db,
            Animal,
            _rid(f"g:animal:{key}"),
            current_farm_id=g_farm.id,
            pashu_aadhaar_tag=tag,
            display_name=name,
            species=sp,
            breed=breed,
            sex=sex,
            dob=dob,
            dob_is_estimated=(key == "g06"),
            mother_animal_id=g_animals[mkey].id if mkey else None,
            status=st,
            created_by_user_id=desk_user.id,
        )
        g_animals[key] = a
        track("godavari", "animals", c)
    db.flush()

    g_repro_specs = [
        ("r1", "g01", "service_ai", 170, "verified", "Deoni cow artificial insemination."),
        ("r2", "g01", "calving", 62, "verified", "Assisted calving completed; male calf Veera born healthy."),
        ("r3", "g01", "complication", 61, "verified", "Assisted delivery recovery monitored closely."),
        ("r4", "g02", "calving", 44, "verified", "Normal calving event recorded."),
        ("r5", "g02", "complication", 39, "not_verified", "Retained membranes reported; awaiting vet sign-off."),
        ("r6", "g03", "service_ai", 95, "verified", "Mehsana buffalo AI recorded."),
        ("r7", "g04", "pregnancy_check", 21, "verified", "Pregnancy check negative; nutritional support advised."),
    ]
    g_events: dict[str, ReproductiveEvent] = {}
    for key, akey, etype, dago, vst, notes in g_repro_specs:
        ev, c = _ensure(
            db,
            ReproductiveEvent,
            _rid(f"g:repro:{key}"),
            animal_id=g_animals[akey].id,
            farm_id=g_farm.id,
            event_type=etype,
            occurred_at=_utc(dago),
            notes=notes,
            vet_verification_status=vst,
            verified_by_vet_id=vet_nsk.id if vst == "verified" else None,
            verified_at=_utc(max(dago - 1, 0)) if vst == "verified" else None,
            created_by_user_id=desk_user.id,
        )
        g_events[key] = ev
        track("godavari", "reproductive_events", c)
    db.flush()

    for key, ekey, ckey, sev, vok in [
        ("c1", "r3", "dystocia", "moderate", True),
        ("c2", "r5", "rfm", "moderate", False),
    ]:
        _, c = _ensure(
            db,
            Complication,
            _rid(f"g:comp:{key}"),
            reproductive_event_id=g_events[ekey].id,
            farm_id=g_farm.id,
            category_id=std_cats[ckey].id,
            severity=sev,
            description="Post-calving complication requiring scheduled veterinary follow-up.",
            vet_approved_category=vok,
            verified_by_vet_id=vet_nsk.id if vok else None,
            verified_at=_utc(50) if vok else None,
        )
        track("godavari", "complications", c)

    g_rc1, c = _ensure(
        db,
        RecoveryCase,
        _rid("g:rc:1"),
        animal_id=g_animals["g01"].id,
        farm_id=g_farm.id,
        linked_event_id=g_events["r3"].id,
        status="completed",
        opened_at=_utc(61),
        due_date=today - timedelta(days=40),
        closed_at=_utc(38),
        closed_by_vet_id=vet_nsk.id,
    )
    track("godavari", "recovery_cases", c)

    g_rc2, c = _ensure(
        db,
        RecoveryCase,
        _rid("g:rc:2"),
        animal_id=g_animals["g02"].id,
        farm_id=g_farm.id,
        linked_event_id=g_events["r5"].id,
        status="overdue",
        opened_at=_utc(39),
        due_date=today - timedelta(days=7),
    )
    track("godavari", "recovery_cases", c)

    g_rc3, c = _ensure(
        db,
        RecoveryCase,
        _rid("g:rc:3"),
        animal_id=g_animals["g04"].id,
        farm_id=g_farm.id,
        linked_event_id=g_events["r7"].id,
        status="planned",
        opened_at=_utc(21),
        due_date=today + timedelta(days=9),
    )
    track("godavari", "recovery_cases", c)
    db.flush()

    for key, rcid, dago, fst, vok, notes in [
        ("f1", g_rc1.id, 52, "completed", True, "Assisted calving recovery progressing well."),
        ("f2", g_rc1.id, 40, "completed", True, "Cleared for routine herd return."),
        ("f3", g_rc2.id, 7, "overdue", False, "Urgent veterinary re-check overdue."),
        ("f4", g_rc3.id, -9, "planned", False, "Nutritional review scheduled next week."),
    ]:
        _, c = _ensure(
            db,
            Followup,
            _rid(f"g:fu:{key}"),
            recovery_case_id=rcid,
            farm_id=g_farm.id,
            due_at=_utc(dago),
            completed_at=_utc(dago) if fst == "completed" else None,
            status=fst,
            performed_by_user_id=vet_nsk.id if fst == "completed" else None,
            verified_by_vet_id=vet_nsk.id if vok else None,
            verified_at=_utc(dago) if vok else None,
            notes=notes,
        )
        track("godavari", "followups", c)

    for key, rcid, rtype, dago, rst, ikey in [
        ("rem1", g_rc2.id, "overdue_followup", 6, "pending", "gvdc-rem-g02-overdue"),
        ("rem2", g_rc3.id, "upcoming_due", -2, "acknowledged", "gvdc-rem-g04-upcoming"),
    ]:
        _, c = _ensure(
            db,
            ReminderJob,
            _rid(f"g:{key}"),
            recovery_case_id=rcid,
            farm_id=g_farm.id,
            recipient_user_id=owner_user.id,
            reminder_type=rtype,
            scheduled_for=_utc(dago),
            status=rst,
            idempotency_key=ikey,
        )
        track("godavari", "reminder_jobs", c)

    g_iv1, c = _ensure(
        db,
        InterventionLog,
        _rid("g:iv:1"),
        animal_id=g_animals["g01"].id,
        farm_id=g_farm.id,
        reproductive_event_id=g_events["r2"].id,
        recovery_case_id=g_rc1.id,
        intervention_type="Assisted Calving",
        clinical_reason="Guided delivery support with postpartum monitoring.",
        practitioner_user_id=vet_nsk.id,
        practitioner_reg_no="MH-VET-NSK-518",
        occurred_at=_utc(62),
        vet_verification_status="verified",
        verified_by_vet_id=vet_nsk.id,
        verified_at=_utc(61),
        recorded_by_user_id=desk_user.id,
    )
    track("godavari", "intervention_logs", c)

    for key, aid, eid, rcid, itype, reason, dago, vst in [
        ("iv2", g_animals["g02"].id, g_events["r5"].id, g_rc2.id, "Veterinary Assessment", "Retained membranes evaluation pending final sign-off.", 37, "not_verified"),
        ("iv3", g_animals["g04"].id, g_events["r7"].id, g_rc3.id, "Mineral Supplementation", "Body-condition support after negative pregnancy check.", 19, "verified"),
    ]:
        _, c = _ensure(
            db,
            InterventionLog,
            _rid(f"g:{key}"),
            animal_id=aid,
            farm_id=g_farm.id,
            reproductive_event_id=eid,
            recovery_case_id=rcid,
            intervention_type=itype,
            clinical_reason=reason,
            practitioner_user_id=vet_nsk.id,
            practitioner_reg_no="MH-VET-NSK-518",
            occurred_at=_utc(dago),
            vet_verification_status=vst,
            verified_by_vet_id=vet_nsk.id if vst == "verified" else None,
            verified_at=_utc(max(dago - 1, 0)) if vst == "verified" else None,
            recorded_by_user_id=desk_user.id,
        )
        track("godavari", "intervention_logs", c)
    db.flush()

    for key, dtype, ivid, dname, wdays, stmt, vst in [
        ("d1", "intervention_drug_record", g_iv1.id, "Analgesic & Fluid Support", 2, "Prescribed following assisted calving; milk withheld 2 days.", "verified"),
        ("d2", "withdrawal_notice", None, "Antibiotic Course", 4, "Active milk withdrawal notice pending inspector closeout.", "not_verified"),
    ]:
        _, c = _ensure(
            db,
            DrugDeclaration,
            _rid(f"g:dd:{key}"),
            farm_id=g_farm.id,
            intervention_id=ivid,
            declaration_type=dtype,
            drug_name=dname,
            withdrawal_days=wdays,
            statement_text=stmt,
            declared_by_user_id=desk_user.id,
            declared_at=_utc(25),
            verification_status=vst,
            verified_by_user_id=vet_nsk.id if vst == "verified" else None,
            verified_at=_utc(24) if vst == "verified" else None,
        )
        track("godavari", "drug_declarations", c)

    g_rule, c = _ensure(
        db,
        WelfareRuleVersion,
        _rid("g:rule:v1"),
        version_code="GODAVARI-RULE-V1",
        name="Godavari Valley Welfare Standard v1",
        status="approved",
        active_principles=["reproductive_health", "calf_care"],
        deferred_principles=["feeding", "housing"],
        rule_config={"tier_cutoffs": {"gold": 85, "silver": 70, "bronze": 50}},
        approved_by_user_id=desk_user.id,
        approved_at=_utc(200),
        effective_from=today - timedelta(days=200),
    )
    track("godavari", "welfare_rule_versions", c)
    db.flush()

    g_tiers: dict[str, WelfareTier] = {}
    for key, ps, pe, tl, conf, sc, breached in [
        ("m3", today - timedelta(days=90), today - timedelta(days=61), "needs_support", Decimal("0.58"), 44.0, True),
        ("m2", today - timedelta(days=60), today - timedelta(days=31), "bronze", Decimal("0.67"), 58.5, False),
        ("m1", today - timedelta(days=30), today - timedelta(days=1), "silver", Decimal("0.74"), 71.0, False),
    ]:
        wt, c = _ensure(
            db,
            WelfareTier,
            _rid(f"g:tier:{key}"),
            farm_id=g_farm.id,
            rule_version_id=g_rule.id,
            period_start=ps,
            period_end=pe,
            tier=tl,
            principle_scores={
                "reproductive_health": {"status": "scored", "score": sc, "included_in_tier": True},
                "calf_care": {"status": "not_recorded", "score": None, "included_in_tier": False},
                "feeding": {"status": "not_recorded", "score": None, "included_in_tier": False},
                "housing": {"status": "not_recorded", "score": None, "included_in_tier": False},
            },
            indicator_inputs={"herd_size": 6, "housing": "mixed"},
            confidence_score=conf,
            confidence_breakdown={"verified_events_ratio": float(conf)},
            reasons=[
                "Overdue recovery follow-up triggered support tier."
                if breached
                else f"Recovering welfare trend — period tier {tl} (score {sc})."
            ],
            critical_floor_breached=breached,
            calculated_by_user_id=desk_user.id,
            verified_by_user_id=vet_nsk.id,
            verified_at=_utc(2),
        )
        g_tiers[key] = wt
        track("godavari", "welfare_tiers", c)

    for key, ctype, dago, outcome, findings in [
        ("fc1", "flagged_case_review", 30, "needs_followup", "Follow-up overdue on g02 retained membranes; vet revisit requested."),
        ("fc2", "drug_spot_check", 11, "verified", "Withdrawal register updated and segregated milk cans labelled."),
    ]:
        _, c = _ensure(
            db,
            FieldCheck,
            _rid(f"g:{key}"),
            farm_id=g_farm.id,
            inspector_user_id=insp_reg.id,
            check_type=ctype,
            checked_at=_utc(dago),
            findings=findings,
            outcome_status=outcome,
        )
        track("godavari", "field_checks", c)

    _, c = _ensure(
        db,
        WelfarePassport,
        _rid("g:p1"),
        animal_id=g_animals["g01"].id,
        farm_id=g_farm.id,
        passport_code="PASS-NSK-001",
        snapshot_payload={"farm": GODAVARI_FARM_NAME, "breed": "Deoni", "tier": "silver"},
        rule_version_id=g_rule.id,
        status="active",
        generated_by_user_id=desk_user.id,
        generated_at=_utc(7),
    )
    track("godavari", "welfare_passports", c)

    g_ngo, c = _ensure(
        db,
        NgoOrganization,
        _rid("g:ngo"),
        name="Narmada Gau Raksha Kendra",
        registration_no="NGO-NSK-2026",
        region="Nashik, Maharashtra",
        contact_name="Sandeep Kale",
        verification_status="verified",
        verified_by_user_id=desk_user.id,
        verified_at=_utc(170),
        is_active=True,
    )
    track("godavari", "ngo_organizations", c)
    db.flush()

    _, c = _ensure(
        db,
        NgoMembership,
        _rid("g:ngom"),
        user_id=desk_user.id,
        ngo_organization_id=g_ngo.id,
        membership_role="ngo_admin",
        status="active",
        granted_by_user_id=desk_user.id,
    )
    track("godavari", "ngo_memberships", c)

    g_c1, c = _ensure(
        db,
        Calf,
        _rid("g:calf:1"),
        farm_id=g_farm.id,
        mother_animal_id=g_animals["g01"].id,
        calving_event_id=g_events["r2"].id,
        calf_animal_id=g_animals["g05"].id,
        sex="male",
        born_at=_utc(62),
        registration_status="listed_for_adoption",
        created_by_user_id=desk_user.id,
    )
    track("godavari", "calves", c)

    _, c = _ensure(
        db,
        Calf,
        _rid("g:calf:2"),
        farm_id=g_farm.id,
        mother_animal_id=g_animals["g02"].id,
        calving_event_id=g_events["r4"].id,
        sex="female",
        born_at=_utc(44),
        registration_status="retained",
        created_by_user_id=desk_user.id,
    )
    track("godavari", "calves", c)
    db.flush()

    _, c = _ensure(
        db,
        CalfAdoption,
        _rid("g:adopt:1"),
        calf_id=g_c1.id,
        farm_id=g_farm.id,
        listing_status="listed",
        listed_at=_utc(35),
        transport_notes="Healthy male Deoni calf ready for verified shelter placement.",
        survival_check_status="pending",
    )
    track("godavari", "calf_adoptions", c)

    g_br, c = _ensure(
        db,
        CooperativeBonusRun,
        _rid("g:bonus:r1"),
        cooperative_id=g_coop.id,
        period_start=today - timedelta(days=30),
        period_end=today - timedelta(days=1),
        rule_version_id=g_rule.id,
        bonus_rule_config={"gold": 2.5, "silver": 1.5, "bronze": 0.5},
        run_number=1,
        status="approved",
        currency="INR",
        total_amount=Decimal("2775.00"),
        calculated_by_user_id=desk_user.id,
        calculated_at=_utc(3),
        approved_by_user_id=insp_reg.id,
        approved_at=_utc(2),
        notes="Monthly Silver-tier incentive run approved under maker-checker review.",
    )
    track("godavari", "cooperative_bonus_runs", c)
    db.flush()

    _, c = _ensure(
        db,
        FarmBonusLine,
        _rid("g:bline:1"),
        bonus_run_id=g_br.id,
        cooperative_id=g_coop.id,
        farm_id=g_farm.id,
        welfare_tier_id=g_tiers["m1"].id,
        litres=Decimal("1850.00"),
        eligible_tier="silver",
        rate_per_litre=Decimal("1.50"),
        amount=Decimal("2775.00"),
        verification_state="verified",
        calculation_snapshot={"tier": "silver", "period": "last_30_days"},
    )
    track("godavari", "farm_bonus_lines", c)

    g_batch, c = _ensure(
        db,
        MilkBatch,
        _rid("g:batch:1"),
        cooperative_id=g_coop.id,
        batch_code="GVDC-BATCH-2026-01",
        public_qr_code=GODAVARI_QR_CODE,
        collection_period_start=_utc(7),
        collection_period_end=_utc(1),
        total_volume=Decimal("1850.00"),
        volume_unit="litres",
        status="published",
        published_by_user_id=desk_user.id,
        published_at=_utc(1),
    )
    track("godavari", "milk_batches", c)
    db.flush()

    _, c = _ensure(
        db,
        BatchFarmShare,
        _rid("g:share:1"),
        batch_id=g_batch.id,
        cooperative_id=g_coop.id,
        farm_id=g_farm.id,
        welfare_tier_id=g_tiers["m1"].id,
        tier_at_collection="silver",
        share_value=Decimal("100.00"),
        share_unit="percent",
    )
    track("godavari", "batch_farm_shares", c)

    _, c = _ensure(
        db,
        AiSummary,
        _rid("g:ai:1"),
        animal_id=g_animals["g01"].id,
        farm_id=g_farm.id,
        requested_by_user_id=desk_user.id,
        question_text="Summarize assisted calving and recovery history for Sitara (MH-NSK-001).",
        summary_text=(
            "Sitara (Deoni, MH-NSK-001) has 3 verified reproductive records: artificial "
            "insemination, an assisted calving producing male calf Veera, and a linked "
            "recovery case closed after veterinary follow-up clearance."
        ),
        retrieval_method="deterministic_grounded_v1",
        retrieval_scope={"animal_id": str(g_animals["g01"].id), "farm_id": str(g_farm.id)},
        source_event_ids=[str(g_events["r1"].id), str(g_events["r2"].id), str(g_events["r3"].id)],
        is_insufficient_evidence=False,
        model_name="deterministic-template-v1",
        disclaimer_label="Grounded record summary only — not veterinary diagnosis or medical advice.",
        status="completed",
    )
    track("godavari", "ai_summaries", c)

    return per_farm


def main() -> int:
    parser = argparse.ArgumentParser(description="Idempotently seed Vatasara datasets.")
    parser.add_argument(
        "--seed-regional-farms",
        action="store_true",
        help="Seed Sahyadri Dairy Farm and Godavari Livestock Farm for an existing user.",
    )
    parser.add_argument("--owner-email", default="", help="Existing active user email for --seed-regional-farms.")
    parser.add_argument("--demo-email", default=os.getenv("DEMO_USER_EMAIL", ""))
    parser.add_argument(
        "--demo-auth-subject",
        default=os.getenv("DEMO_USER_AUTH_SUBJECT", ""),
    )
    parser.add_argument("--dry-run", action="store_true", help="Print plan without connecting to DB.")
    parser.add_argument("--confirm", action="store_true", help="Required flag to execute DB writes.")
    parser.add_argument(
        "--allow-production-env",
        action="store_true",
        help="Explicit override required if ENVIRONMENT=production.",
    )
    parser.add_argument(
        "--attach-existing-user",
        action="store_true",
        help="Attach illustrative farm/coop to an existing public.users account by email without Demo Mode restrictions.",
    )
    parser.add_argument(
        "--farm-role",
        default="viewer",
        choices=["owner", "farmer", "veterinarian", "inspector", "viewer"],
        help="Farm membership role on the illustrative farm (default: viewer).",
    )
    parser.add_argument(
        "--coop-role",
        default="coop_viewer",
        choices=["coop_admin", "coop_analyst", "coop_viewer"],
        help="Cooperative membership role on the illustrative cooperative (default: coop_viewer).",
    )
    args = parser.parse_args()

    settings = get_settings()
    if args.seed_regional_farms:
        owner_email = (args.owner_email or "").strip().lower()
        print(f"Sahyadri Farm ID        : {_rid('farm:sahyadri')}")
        print(f"Sahyadri Cooperative ID : {_rid('coop:sahyadri')} ({SAHYADRI_COOP_CODE})")
        print(f"Sahyadri Public QR Code : {SAHYADRI_QR_CODE}")
        print(f"Godavari Farm ID        : {_rid('farm:godavari')}")
        print(f"Godavari Cooperative ID : {_rid('coop:godavari')} ({GODAVARI_COOP_CODE})")
        print(f"Godavari Public QR Code : {GODAVARI_QR_CODE}")
        print(f"Owner Email             : {owner_email or '<unset>'}")
        print(f"Assigned Roles          : farm_role={args.farm_role}, coop_role={args.coop_role}")

        if args.dry_run:
            print("DRY RUN complete — no database writes performed.")
            return 0

        if not args.confirm:
            print("ABORTED: Pass --confirm to execute idempotent regional farm seeding.")
            return 2

        if settings.ENVIRONMENT.strip().lower() == "production" and not args.allow_production_env:
            print("ABORTED: ENVIRONMENT=production. Refusing to seed without --allow-production-env.")
            return 2

        if not owner_email:
            print("ABORTED: --owner-email is required with --seed-regional-farms.")
            return 2

        session_factory = get_session_factory()
        with session_factory() as db:
            try:
                per_farm = seed_regional_farms(
                    db,
                    owner_email=owner_email,
                    farm_role=args.farm_role,
                    coop_role=args.coop_role,
                )
                db.commit()
            except Exception:
                db.rollback()
                raise

        total_new = sum(sum(tbls.values()) for tbls in per_farm.values())
        print(f"Regional seed complete (newly inserted total: {total_new})")
        for bucket, tbls in per_farm.items():
            subtotal = sum(tbls.values())
            print(f"  [{bucket}] ({subtotal} new): {tbls or '0 (already seeded)'}")
        print("  NOTE: Keep DEMO_ENABLED=false so existing account stays unrestricted.")
        return 0

    demo_email = (args.demo_email or settings.DEMO_USER_EMAIL).strip().lower()
    demo_sub = (args.demo_auth_subject or settings.DEMO_USER_AUTH_SUBJECT).strip()

    print(f"Demo Cooperative ID : {_id('coop:demo')}")
    print(f"Demo Farm ID        : {_id('farm:demo')}")
    print(f"Demo Public QR Code : {DEMO_QR_CODE}")
    print(f"Demo Rule Code      : {DEMO_RULE_CODE}")
    print(f"Demo User Email     : {demo_email or '<unset>'}")

    if args.dry_run:
        print("DRY RUN complete — no database writes performed.")
        return 0

    if not args.confirm:
        print("ABORTED: Pass --confirm to execute idempotent demo seeding (never run on production).")
        return 2

    if settings.ENVIRONMENT.strip().lower() == "production" and not args.allow_production_env:
        print("ABORTED: ENVIRONMENT=production. Refusing to seed without --allow-production-env.")
        return 2

    if not args.attach_existing_user:
        if not demo_email or not demo_sub:
            print("ABORTED: Both --demo-email and --demo-auth-subject (Supabase auth.users.id UUID) are required.")
            return 2

        try:
            uuid.UUID(demo_sub)
        except ValueError:
            print("ABORTED: --demo-auth-subject must be a valid canonical UUID.")
            return 2
    elif not demo_email:
        print("ABORTED: --demo-email is required with --attach-existing-user.")
        return 2

    session_factory = get_session_factory()
    with session_factory() as db:
        try:
            counts = seed_demo_data(
                db,
                demo_email=demo_email,
                demo_auth_subject=demo_sub,
                attach_existing_user=args.attach_existing_user,
                farm_role=args.farm_role,
                coop_role=args.coop_role,
            )
            db.commit()
        except Exception:
            db.rollback()
            raise

    print("Seed complete (newly inserted counts):", counts or "0 (already seeded)")
    if args.attach_existing_user:
        print(f"Attached illustrative farm to existing user: {demo_email}")
        print(f"  farm_role={args.farm_role}, coop_role={args.coop_role}")
        print("  NOTE: Keep DEMO_ENABLED=false so existing account stays unrestricted.")
    else:
        print("Set these values in backend/.env:")
        print("  DEMO_ENABLED=true")
        print(f"  DEMO_USER_AUTH_SUBJECT={demo_sub}")
        print(f"  DEMO_USER_EMAIL={demo_email}")
        print(f"  DEMO_FARM_ID={_id('farm:demo')}")
        print(f"  DEMO_COOPERATIVE_ID={_id('coop:demo')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
