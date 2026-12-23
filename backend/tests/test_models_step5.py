"""Schema metadata, composite FK, partial unique, and FOR UPDATE tests for Step 5."""

import uuid

from sqlalchemy.dialects import postgresql

import app.models  # noqa: F401 - register models on Base.metadata
from app.db.base import Base
from app.repositories import calfcare as calf_repo

EXPECTED_STEP5_ALL_TABLES = {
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
    # Step 5 (5)
    "ngo_organizations",
    "ngo_memberships",
    "calves",
    "calf_adoptions",
    "ai_summaries",
    # M10 (1)
    "idempotency_keys",
}


def test_exact_step5_table_scope_32_tables_no_phase2() -> None:
    """32 tables registered incl. M10 `idempotency_keys`; Phase 2 absent."""
    assert len(EXPECTED_STEP5_ALL_TABLES) == 32
    assert set(Base.metadata.tables.keys()) == EXPECTED_STEP5_ALL_TABLES
    assert "plf_time_budgets" not in Base.metadata.tables


def test_step5_calfcare_and_ngo_constraints() -> None:
    ngo = Base.metadata.tables["ngo_organizations"]
    assert "uq_ngo_organizations_reg_no" in {idx.name for idx in ngo.indexes}
    assert "ck_ngo_organizations_verified_fields_required" in {
        c.name for c in ngo.constraints
    }
    assert "ck_ngo_organizations_rejected_requires_note" in {
        c.name for c in ngo.constraints
    }

    ngo_m = Base.metadata.tables["ngo_memberships"]
    assert "uq_ngo_memberships_user_ngo" in {c.name for c in ngo_m.constraints}

    calves = Base.metadata.tables["calves"]
    assert "fk_calves_calving_mother_farm" in {c.name for c in calves.constraints if c.name}
    assert "uq_calves_calving_event_id" in {idx.name for idx in calves.indexes}

    adoptions = Base.metadata.tables["calf_adoptions"]
    assert "uq_calf_adoptions_one_active" in {idx.name for idx in adoptions.indexes}
    adoption_fks = {c.name for c in adoptions.constraints if c.name}
    assert "fk_calf_adoptions_calf_farm" in adoption_fks
    assert "fk_calf_adoptions_claiming_ngo_member" in adoption_fks
    assert "fk_calf_adoptions_handover_file_farm" in adoption_fks
    assert "fk_calf_adoptions_survival_file_farm" in adoption_fks


def test_ai_summaries_constraints_and_defaults() -> None:
    ai = Base.metadata.tables["ai_summaries"]
    assert "ck_ai_summaries_insufficient_flag_required" in {
        c.name for c in ai.constraints
    }
    assert ai.c.model_name.nullable is True


def test_m10_idempotency_keys_constraints() -> None:
    tbl = Base.metadata.tables["idempotency_keys"]
    constraint_names = {c.name for c in tbl.constraints if c.name}
    assert "uq_idempotency_keys_actor_key" in constraint_names
    assert "ck_idempotency_keys_response_complete" in constraint_names
    assert "fk_idempotency_keys_actor_user_id_users" in constraint_names
    assert "fk_idempotency_keys_farm_id_farms" in constraint_names
    assert "ix_idempotency_keys_expires_at" in {i.name for i in tbl.indexes}
    # Response triple columns are nullable (provisional rows have NULLs).
    for col in ("response_status", "response_body", "completed_at"):
        assert tbl.c[col].nullable is True
    assert tbl.c.farm_id.nullable is True


def test_step5_for_update_statements_compile_for_postgresql() -> None:
    sample_id = uuid.uuid4()
    for stmt, table_name in (
        (calf_repo._ngo_for_update_stmt(sample_id), "NGO_ORGANIZATIONS"),
        (calf_repo._calf_for_update_stmt(sample_id), "CALVES"),
        (calf_repo._adoption_for_update_stmt(sample_id), "CALF_ADOPTIONS"),
    ):
        sql = str(stmt.compile(dialect=postgresql.dialect())).upper()
        assert "FOR UPDATE" in sql
        assert f"FROM {table_name}" in sql
