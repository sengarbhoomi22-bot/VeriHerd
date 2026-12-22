"""Schema contract tests for Migration 0001 (M1 identity, tenants, and audit spine)."""

import app.models  # noqa: F401 - register models on Base.metadata
from app.db.base import Base


EXPECTED_M1_TABLES = {
    "users",
    "cooperatives",
    "farms",
    "farm_memberships",
    "cooperative_memberships",
    "audit_logs",
}


def test_only_migration_0001_tables_registered() -> None:
    """Premature later-milestone and Phase 2 tables must not be registered yet."""
    assert set(Base.metadata.tables.keys()) == EXPECTED_M1_TABLES
    assert "plf_time_budgets" not in Base.metadata.tables
    assert "ngo_organizations" not in Base.metadata.tables
    assert "animals" not in Base.metadata.tables


def test_users_uses_platform_role_without_circular_ngo_fk() -> None:
    """Users must keep global role minimal and free of circular NGO references."""
    users = Base.metadata.tables["users"]
    assert "platform_role" in users.columns
    assert "role" not in users.columns
    assert "ngo_organization_id" not in users.columns

    index_names = {idx.name for idx in users.indexes}
    assert "uq_users_phone_not_null" in index_names
    assert "uq_users_email_lower_not_null" in index_names


def test_all_foreign_keys_use_restrict_on_delete() -> None:
    """Welfare, identity, membership, and audit history must never cascade delete."""
    for table_name, table in Base.metadata.tables.items():
        for fk in table.foreign_keys:
            assert fk.ondelete == "RESTRICT", (
                f"{table_name}.{fk.parent.name} expected ON DELETE RESTRICT, got {fk.ondelete}"
            )


def test_composite_and_membership_unique_constraints_present() -> None:
    """Required unique targets for authorization and future composite FKs must exist."""
    farms_uniques = {c.name for c in Base.metadata.tables["farms"].constraints}
    assert "uq_farms_id_cooperative_id" in farms_uniques

    fm_uniques = {c.name for c in Base.metadata.tables["farm_memberships"].constraints}
    assert "uq_farm_memberships_user_id_farm_id" in fm_uniques

    cm_uniques = {
        c.name for c in Base.metadata.tables["cooperative_memberships"].constraints
    }
    assert "uq_cooperative_memberships_user_coop" in cm_uniques


def test_audit_logs_is_append_only_and_timestamps_are_tz_aware() -> None:
    """Audit logs must omit updated_at, and all DateTime columns must be TIMESTAMPTZ."""
    audit_logs = Base.metadata.tables["audit_logs"]
    assert "updated_at" not in audit_logs.columns
    assert "occurred_at" in audit_logs.columns

    for table_name, table in Base.metadata.tables.items():
        for col in table.columns:
            if col.type.__class__.__name__ == "DateTime":
                assert col.type.timezone is True, (
                    f"{table_name}.{col.name} must be timezone-aware (TIMESTAMPTZ)"
                )


def test_check_constraints_present_on_enum_columns() -> None:
    """Controlled vocabulary columns must enforce CHECK constraints."""
    expected_checks = {
        "users": {"ck_users_platform_role", "ck_users_language_pref"},
        "farms": {"ck_farms_housing_type"},
        "farm_memberships": {
            "ck_farm_memberships_membership_role",
            "ck_farm_memberships_status",
        },
        "cooperative_memberships": {
            "ck_cooperative_memberships_membership_role",
            "ck_cooperative_memberships_status",
        },
    }
    for table_name, required_names in expected_checks.items():
        constraint_names = {c.name for c in Base.metadata.tables[table_name].constraints}
        assert required_names.issubset(constraint_names), (
            f"Missing CHECK constraints on {table_name}: {required_names - constraint_names}"
        )
