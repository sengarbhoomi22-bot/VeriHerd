"""Schema metadata, constraint, index, and PostgreSQL DDL tests for Step 2."""

from sqlalchemy.dialects import postgresql

import app.models  # noqa: F401 - register models on Base.metadata
from app.db.base import Base
from app.repositories import animals as animals_repo
from app.repositories import reproduction as repro_repo

EXPECTED_TABLES = {
    # M1
    "users",
    "cooperatives",
    "farms",
    "farm_memberships",
    "cooperative_memberships",
    "audit_logs",
    # Step 2
    "animals",
    "animal_transfers",
    "complication_categories",
    "reproductive_events",
    "complications",
}


def test_exact_step2_table_scope_and_no_phase2_or_m4_tables() -> None:
    """Only M1 + Step 2 tables should be registered; M4+ and Phase 2 stay absent."""
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES
    for excluded in (
        "recovery_cases",
        "followups",
        "media_files",
        "ngo_organizations",
        "plf_time_budgets",
        "welfare_passports",
    ):
        assert excluded not in Base.metadata.tables


def test_animals_table_matches_approved_rev21_without_colour() -> None:
    """Approved Decision 1: no `colour` column on `animals`; death fields & checks present."""
    animals = Base.metadata.tables["animals"]
    assert "colour" not in animals.columns
    assert "color" not in animals.columns

    index_names = {idx.name for idx in animals.indexes}
    assert "uq_animals_pashu_aadhaar" in index_names
    assert "ix_animals_death_pending_verification" in index_names

    check_names = {c.name for c in animals.constraints}
    for required in (
        "ck_animals_species",
        "ck_animals_sex",
        "ck_animals_status",
        "ck_animals_death_verification_status",
        "ck_animals_mother_not_self",
        "ck_animals_deceased_fields_required",
        "ck_animals_non_deceased_fields_null",
        "ck_animals_death_verified_fields_required",
    ):
        assert required in check_names


def test_animal_transfers_partial_unique_and_decoupled_from_consents() -> None:
    """Approved Decision 2: one pending transfer partial unique index; no consent FK."""
    transfers = Base.metadata.tables["animal_transfers"]
    assert "consent_id" not in transfers.columns
    index_names = {idx.name for idx in transfers.indexes}
    assert "uq_animal_transfers_one_pending" in index_names

    check_names = {c.name for c in transfers.constraints}
    assert "ck_animal_transfers_distinct_farms" in check_names
    assert "ck_animal_transfers_completed_fields_required" in check_names


def test_reproductive_events_and_complications_composite_fk_and_enum() -> None:
    """Composite FK keeps complications bound to parent event's farm; no 'death' event_type."""
    repro = Base.metadata.tables["reproductive_events"]
    uniques = {c.name for c in repro.constraints}
    assert "uq_reproductive_events_id_farm_id" in uniques
    assert "uq_reproductive_events_id_animal_farm" in uniques

    event_check = next(
        c for c in repro.constraints if c.name == "ck_reproductive_events_event_type"
    )
    assert "death" not in str(event_check.sqltext).lower()

    complications = Base.metadata.tables["complications"]
    fk_names = {c.name for c in complications.constraints if c.name}
    assert "fk_complications_event_farm_repro" in fk_names


def test_step2_for_update_statements_compile_for_postgresql() -> None:
    """Verify Step 2 row-lock helpers emit PostgreSQL `FOR UPDATE` clauses."""
    import uuid

    sample_id = uuid.uuid4()
    for stmt, table_name in (
        (animals_repo._animal_for_update_stmt(sample_id), "ANIMALS"),
        (animals_repo._transfer_for_update_stmt(sample_id), "ANIMAL_TRANSFERS"),
        (repro_repo._reproductive_event_for_update_stmt(sample_id), "REPRODUCTIVE_EVENTS"),
    ):
        sql = str(stmt.compile(dialect=postgresql.dialect())).upper()
        assert "FOR UPDATE" in sql
        assert f"FROM {table_name}" in sql
