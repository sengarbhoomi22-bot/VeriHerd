"""Schema metadata, composite FK, CHECK, and PostgreSQL FOR UPDATE tests for Step 3."""

import uuid

from sqlalchemy.dialects import postgresql

import app.models  # noqa: F401 - register models on Base.metadata
from app.db.base import Base
from app.repositories import interventions as interventions_repo
from app.repositories import recovery as recovery_repo

EXPECTED_STEP3_ALL_TABLES = {
    # M1 (6)
    "users",
    "cooperatives",
    "farms",
    "farm_memberships",
    "cooperative_memberships",
    "audit_logs",
    # Step 2 (5)
    "animals",
    "animal_transfers",
    "complication_categories",
    "reproductive_events",
    "complications",
    # Step 3 (6)
    "media_files",
    "recovery_cases",
    "followups",
    "reminder_jobs",
    "intervention_logs",
    "drug_declarations",
}


def test_exact_step3_table_scope_and_no_future_or_phase2_tables() -> None:
    """Only M1 + Step 2 + Step 3 (17 tables) may be registered on Base.metadata."""
    assert set(Base.metadata.tables.keys()) == EXPECTED_STEP3_ALL_TABLES
    for excluded in (
        "ngo_organizations",
        "ngo_memberships",
        "calves",
        "calf_adoptions",
        "field_checks",
        "welfare_passports",
        "passport_consents",
        "welfare_rule_versions",
        "welfare_tiers",
        "cooperative_bonus_runs",
        "farm_bonus_lines",
        "milk_batches",
        "batch_farm_shares",
        "ai_summaries",
        "idempotency_keys",
        "plf_time_budgets",
    ):
        assert excluded not in Base.metadata.tables


def test_media_files_private_metadata_constraints() -> None:
    media = Base.metadata.tables["media_files"]
    checks = {c.name for c in media.constraints}
    assert "ck_media_files_visibility_private" in checks
    assert "ck_media_files_size_bytes_positive" in checks
    assert "uq_media_files_id_farm_id" in checks
    assert "uq_media_files_object_key" in checks


def test_recovery_cases_and_followups_decisions_1_2_6() -> None:
    cases = Base.metadata.tables["recovery_cases"]
    # Decision 2: linked_event_id NOT NULL
    assert cases.c.linked_event_id.nullable is False
    # Decision 6: no extra created_by_user_id column
    assert "created_by_user_id" not in cases.columns
    case_fks = {c.name for c in cases.constraints if c.name}
    assert "fk_recovery_cases_event_animal_farm" in case_fks

    followups = Base.metadata.tables["followups"]
    # Decision 6: no extra scheduled_by_user_id column
    assert "scheduled_by_user_id" not in followups.columns
    # Decision 1: 'cancelled' included in status CHECK
    status_ck = next(
        c for c in followups.constraints if c.name == "ck_followups_status"
    )
    assert "'cancelled'" in str(status_ck.sqltext)
    fup_fks = {c.name for c in followups.constraints if c.name}
    assert "fk_followups_case_farm_recovery" in fup_fks
    assert "fk_followups_evidence_farm_media" in fup_fks


def test_reminder_interventions_and_drugs_composite_fks() -> None:
    reminders = Base.metadata.tables["reminder_jobs"]
    rem_fks = {c.name for c in reminders.constraints if c.name}
    assert "fk_reminder_jobs_case_farm_recovery" in rem_fks
    assert "fk_reminder_jobs_followup_case_farm" in rem_fks
    assert "ix_reminder_jobs_pending_scheduled" in {
        idx.name for idx in reminders.indexes
    }

    interventions = Base.metadata.tables["intervention_logs"]
    int_fks = {c.name for c in interventions.constraints if c.name}
    assert "fk_intervention_logs_event_animal_farm" in int_fks
    assert "fk_intervention_logs_case_animal_farm" in int_fks
    assert "fk_intervention_logs_prescription_farm_media" in int_fks

    drugs = Base.metadata.tables["drug_declarations"]
    drug_fks = {c.name for c in drugs.constraints if c.name}
    assert "fk_drug_declarations_intervention_farm" in drug_fks
    drug_cks = {c.name for c in drugs.constraints if c.name}
    assert "ck_drug_declarations_intervention_required_for_drug_record" in drug_cks


def test_step3_for_update_statements_compile_for_postgresql() -> None:
    sample_id = uuid.uuid4()
    for stmt, table_name in (
        (recovery_repo._recovery_case_for_update_stmt(sample_id), "RECOVERY_CASES"),
        (recovery_repo._followup_for_update_stmt(sample_id), "FOLLOWUPS"),
        (recovery_repo._reminder_job_for_update_stmt(sample_id), "REMINDER_JOBS"),
        (interventions_repo._intervention_for_update_stmt(sample_id), "INTERVENTION_LOGS"),
        (interventions_repo._drug_declaration_for_update_stmt(sample_id), "DRUG_DECLARATIONS"),
    ):
        sql = str(stmt.compile(dialect=postgresql.dialect())).upper()
        assert "FOR UPDATE" in sql
        assert f"FROM {table_name}" in sql
