"""Schema metadata, composite FK, maker-checker CHECK, and FOR UPDATE tests for Step 4."""

import uuid

from sqlalchemy.dialects import postgresql

import app.models  # noqa: F401 - register models on Base.metadata
from app.db.base import Base
from app.repositories import passports as passports_repo
from app.repositories import traceability as trace_repo
from app.repositories import welfare as welfare_repo

EXPECTED_STEP4_ALL_TABLES = {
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
    # Step 4 (9)
    "welfare_rule_versions",
    "welfare_tiers",
    "field_checks",
    "welfare_passports",
    "passport_consents",
    "cooperative_bonus_runs",
    "farm_bonus_lines",
    "milk_batches",
    "batch_farm_shares",
}


def test_exact_step4_table_scope_and_no_m6_m9_m10_or_phase2_tables() -> None:
    assert set(Base.metadata.tables.keys()) == EXPECTED_STEP4_ALL_TABLES
    for excluded in (
        "ngo_organizations",
        "ngo_memberships",
        "calves",
        "calf_adoptions",
        "ai_summaries",
        "idempotency_keys",
        "plf_time_budgets",
    ):
        assert excluded not in Base.metadata.tables


def test_step4_composite_fks_and_append_only_field_checks() -> None:
    field_checks = Base.metadata.tables["field_checks"]
    assert "updated_at" not in field_checks.columns
    fc_fks = {c.name for c in field_checks.constraints if c.name}
    assert "fk_field_checks_case_farm_recovery" in fc_fks
    assert "fk_field_checks_declaration_farm_drugs" in fc_fks
    assert "fk_field_checks_evidence_farm_media" in fc_fks

    passports = Base.metadata.tables["welfare_passports"]
    assert passports.c.pdf_file_id.nullable is True
    consents = Base.metadata.tables["passport_consents"]
    assert "fk_passport_consents_passport_animal_farm" in {
        c.name for c in consents.constraints if c.name
    }

    bonus_runs = Base.metadata.tables["cooperative_bonus_runs"]
    assert "ck_cooperative_bonus_runs_maker_checker_distinct" in {
        c.name for c in bonus_runs.constraints if c.name
    }
    bonus_lines = Base.metadata.tables["farm_bonus_lines"]
    assert "fk_farm_bonus_lines_farm_coop" in {
        c.name for c in bonus_lines.constraints if c.name
    }
    shares = Base.metadata.tables["batch_farm_shares"]
    assert "fk_batch_farm_shares_farm_coop" in {
        c.name for c in shares.constraints if c.name
    }


def test_step4_for_update_statements_compile_for_postgresql() -> None:
    sample_id = uuid.uuid4()
    for stmt, table_name in (
        (welfare_repo._rule_version_for_update_stmt(sample_id), "WELFARE_RULE_VERSIONS"),
        (passports_repo._consent_for_update_stmt(sample_id), "PASSPORT_CONSENTS"),
        (trace_repo._bonus_run_for_update_stmt(sample_id), "COOPERATIVE_BONUS_RUNS"),
        (trace_repo._milk_batch_for_update_stmt(sample_id), "MILK_BATCHES"),
    ):
        sql = str(stmt.compile(dialect=postgresql.dialect())).upper()
        assert "FOR UPDATE" in sql
        assert f"FROM {table_name}" in sql
