"""Unit & API tests for farm, cooperative, membership, RBAC, and audit workflows.

Uses `InMemoryStore` transactional doubles (no live PostgreSQL server in sandbox).
"""

import uuid

from fastapi.testclient import TestClient
import pytest

from app.main import app
from tests.step1_fakes import InMemoryStore, wired_app

client = TestClient(app)


def test_independent_farm_creation_assigns_owner_and_writes_audit_logs() -> None:
    store = InMemoryStore()
    farmer = store.make_user(auth_subject="sub-f1", full_name="Ramesh")

    with wired_app(store) as keyring:
        response = client.post(
            "/api/v1/farms",
            headers={**keyring.auth_header("sub-f1"), "X-Request-ID": "req-farm-1"},
            json={"name": "Sunrise Dairy", "region": "Pune", "housing_type": "tied"},
        )

    assert response.status_code == 201
    farm_data = response.json()
    farm_id = uuid.UUID(farm_data["id"])
    assert farm_data["cooperative_id"] is None

    memberships = [m for m in store.farm_memberships.values() if m.farm_id == farm_id]
    assert len(memberships) == 1
    assert memberships[0].user_id == farmer.id
    assert memberships[0].membership_role == "owner"
    assert memberships[0].status == "active"

    audit_entries = [a for a in store.audit_logs if a.farm_id == farm_id]
    assert {a.entity_type for a in audit_entries} == {"farm", "farm_membership"}
    assert all(a.request_id == "req-farm-1" for a in audit_entries)
    assert all(a.actor_user_id == farmer.id for a in audit_entries)


def test_farm_creation_rolls_back_when_audit_log_fails() -> None:
    store = InMemoryStore()
    store.make_user(auth_subject="sub-f1")
    store.fail_on_audit_add = True

    with wired_app(store) as keyring:
        with pytest.raises(RuntimeError, match="Simulated audit write failure"):
            client.post(
                "/api/v1/farms",
                headers=keyring.auth_header("sub-f1"),
                json={"name": "Rollback Farm"},
            )

    assert store.farms == {}
    assert store.farm_memberships == {}
    assert store.audit_logs == []


def test_attaching_farm_to_cooperative_requires_coop_admin_or_platform_admin() -> None:
    store = InMemoryStore()
    standard = store.make_user(auth_subject="sub-std")
    coop_admin = store.make_user(auth_subject="sub-ca")
    platform_admin = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    coop = store.make_cooperative(name="Deccan Co-op", code="DEC-01")
    store.make_coop_membership(user=coop_admin, cooperative=coop, role="coop_admin")

    with wired_app(store) as keyring:
        r_denied = client.post(
            "/api/v1/farms",
            headers=keyring.auth_header("sub-std"),
            json={"name": "Unauthorized Attach", "cooperative_id": str(coop.id)},
        )
        assert r_denied.status_code == 403

        r_ca = client.post(
            "/api/v1/farms",
            headers=keyring.auth_header("sub-ca"),
            json={"name": "Coop Admin Farm", "cooperative_id": str(coop.id)},
        )
        assert r_ca.status_code == 201

        r_pa = client.post(
            "/api/v1/farms",
            headers=keyring.auth_header("sub-pa"),
            json={"name": "Platform Admin Farm", "cooperative_id": str(coop.id)},
        )
        assert r_pa.status_code == 201

        assert len(store.farms) == 2


def test_farm_isolation_404_vs_wrong_role_403_and_platform_admin_no_clinical_bypass() -> None:
    store = InMemoryStore()
    owner_a = store.make_user(auth_subject="sub-oa")
    farmer_a = store.make_user(auth_subject="sub-fa")
    suspended_a = store.make_user(auth_subject="sub-sa")
    owner_b = store.make_user(auth_subject="sub-ob")
    platform_admin = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")

    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=farmer_a, farm=farm_a, role="farmer")
    store.make_farm_membership(
        user=suspended_a, farm=farm_a, role="farmer", status="suspended"
    )
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    with wired_app(store) as keyring:
        # Active member can read Farm A
        assert (
            client.get(
                f"/api/v1/farms/{farm_a.id}",
                headers=keyring.auth_header("sub-fa"),
            ).status_code
            == 200
        )

        # Active farmer cannot update Farm A -> 403
        assert (
            client.patch(
                f"/api/v1/farms/{farm_a.id}",
                headers=keyring.auth_header("sub-fa"),
                json={"name": "Renamed"},
            ).status_code
            == 403
        )

        # Suspended member -> 404
        assert (
            client.get(
                f"/api/v1/farms/{farm_a.id}",
                headers=keyring.auth_header("sub-sa"),
            ).status_code
            == 404
        )

        # Cross-farm access attempt (Owner A accessing Farm B) -> 404
        assert (
            client.get(
                f"/api/v1/farms/{farm_b.id}",
                headers=keyring.auth_header("sub-oa"),
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/api/v1/farms/{farm_b.id}",
                headers=keyring.auth_header("sub-oa"),
                json={"name": "Hijack"},
            ).status_code
            == 404
        )

        # Missing farm -> 404
        assert (
            client.get(
                f"/api/v1/farms/{uuid.uuid4()}",
                headers=keyring.auth_header("sub-oa"),
            ).status_code
            == 404
        )

        # Platform admin WITHOUT farm membership does NOT bypass farm access -> 404
        assert (
            client.get(
                f"/api/v1/farms/{farm_a.id}",
                headers=keyring.auth_header("sub-pa"),
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/api/v1/farms/{farm_a.id}",
                headers=keyring.auth_header("sub-pa"),
                json={"name": "Admin Override"},
            ).status_code
            == 404
        )

        # Owner A lists only Farm A
        list_resp = client.get(
            "/api/v1/farms",
            headers=keyring.auth_header("sub-oa"),
        )
        assert list_resp.status_code == 200
        assert [i["id"] for i in list_resp.json()["items"]] == [str(farm_a.id)]


def test_policy1_vet_and_inspector_memberships_platform_admin_only() -> None:
    store = InMemoryStore()
    owner = store.make_user(auth_subject="sub-owner")
    farmer = store.make_user(auth_subject="sub-farmer")
    vet_user = store.make_user(auth_subject="sub-vet")
    inspector_user = store.make_user(auth_subject="sub-insp")
    platform_admin = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")

    farm = store.make_farm(name="Policy Farm")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    farmer_m = store.make_farm_membership(user=farmer, farm=farm, role="farmer")

    with wired_app(store) as keyring:
        # Owner cannot grant veterinarian or inspector -> 403
        for role in ("veterinarian", "inspector"):
            r = client.post(
                f"/api/v1/farms/{farm.id}/memberships",
                headers=keyring.auth_header("sub-owner"),
                json={"user_id": str(vet_user.id), "membership_role": role},
            )
            assert r.status_code == 403

        # Owner cannot promote existing farmer to veterinarian -> 403
        r_promote = client.patch(
            f"/api/v1/farms/{farm.id}/memberships/{farmer_m.id}",
            headers=keyring.auth_header("sub-owner"),
            json={"membership_role": "veterinarian"},
        )
        assert r_promote.status_code == 403

        # Platform admin CAN grant veterinarian and inspector
        r_vet = client.post(
            f"/api/v1/farms/{farm.id}/memberships",
            headers=keyring.auth_header("sub-pa"),
            json={"user_id": str(vet_user.id), "membership_role": "veterinarian"},
        )
        assert r_vet.status_code == 201
        vet_membership_id = r_vet.json()["id"]

        r_insp = client.post(
            f"/api/v1/farms/{farm.id}/memberships",
            headers=keyring.auth_header("sub-pa"),
            json={"user_id": str(inspector_user.id), "membership_role": "inspector"},
        )
        assert r_insp.status_code == 201

        # Platform admin governance list shows ONLY vet/inspector roles
        r_admin_list = client.get(
            f"/api/v1/farms/{farm.id}/memberships",
            headers=keyring.auth_header("sub-pa"),
        )
        assert r_admin_list.status_code == 200
        assert {i["membership_role"] for i in r_admin_list.json()["items"]} == {
            "veterinarian",
            "inspector",
        }

        # Farm owner CANNOT revoke veterinarian membership -> 403
        r_owner_revoke = client.patch(
            f"/api/v1/farms/{farm.id}/memberships/{vet_membership_id}",
            headers=keyring.auth_header("sub-owner"),
            json={"status": "revoked"},
        )
        assert r_owner_revoke.status_code == 403

        # Platform admin CANNOT grant farmer/owner/viewer on a farm they do not own -> 404
        r_admin_farmer = client.post(
            f"/api/v1/farms/{farm.id}/memberships",
            headers=keyring.auth_header("sub-pa"),
            json={"user_id": str(vet_user.id), "membership_role": "viewer"},
        )
        assert r_admin_farmer.status_code == 404

        # Platform admin CAN revoke veterinarian membership -> 200 + audit
        r_admin_revoke = client.patch(
            f"/api/v1/farms/{farm.id}/memberships/{vet_membership_id}",
            headers=keyring.auth_header("sub-pa"),
            json={"status": "revoked"},
        )
        assert r_admin_revoke.status_code == 200
        assert r_admin_revoke.json()["status"] == "revoked"
        assert any(
            a.entity_type == "farm_membership"
            and a.entity_id == vet_membership_id
            and a.action == "revoke"
            and a.actor_role_snapshot == "platform_admin"
            for a in store.audit_logs
        )


def test_owner_membership_management_and_last_owner_protection() -> None:
    store = InMemoryStore()
    owner = store.make_user(auth_subject="sub-owner")
    helper = store.make_user(auth_subject="sub-helper")
    farm = store.make_farm(name="Owner Farm")
    owner_m = store.make_farm_membership(user=owner, farm=farm, role="owner")

    with wired_app(store) as keyring:
        # Grant farmer
        r_create = client.post(
            f"/api/v1/farms/{farm.id}/memberships",
            headers=keyring.auth_header("sub-owner"),
            json={"user_id": str(helper.id), "membership_role": "farmer"},
        )
        assert r_create.status_code == 201
        helper_m_id = r_create.json()["id"]

        # Duplicate membership -> 409
        r_dup = client.post(
            f"/api/v1/farms/{farm.id}/memberships",
            headers=keyring.auth_header("sub-owner"),
            json={"user_id": str(helper.id), "membership_role": "viewer"},
        )
        assert r_dup.status_code == 409

        # Cannot demote or revoke last active owner -> 409
        assert (
            client.patch(
                f"/api/v1/farms/{farm.id}/memberships/{owner_m.id}",
                headers=keyring.auth_header("sub-owner"),
                json={"membership_role": "farmer"},
            ).status_code
            == 409
        )
        assert (
            client.patch(
                f"/api/v1/farms/{farm.id}/memberships/{owner_m.id}",
                headers=keyring.auth_header("sub-owner"),
                json={"status": "revoked"},
            ).status_code
            == 409
        )

        # Promote helper to second owner -> now first owner can step down
        assert (
            client.patch(
                f"/api/v1/farms/{farm.id}/memberships/{helper_m_id}",
                headers=keyring.auth_header("sub-owner"),
                json={"membership_role": "owner"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/farms/{farm.id}/memberships/{owner_m.id}",
                headers=keyring.auth_header("sub-owner"),
                json={"membership_role": "farmer"},
            ).status_code
            == 200
        )


def test_cooperative_rbac_isolation_and_last_coop_admin_protection() -> None:
    store = InMemoryStore()
    platform_admin = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    coop_admin_a = store.make_user(auth_subject="sub-caa")
    coop_viewer_a = store.make_user(auth_subject="sub-cva")
    coop_admin_b = store.make_user(auth_subject="sub-cab")

    with wired_app(store) as keyring:
        # Standard user cannot create cooperative -> 403
        assert (
            client.post(
                "/api/v1/cooperatives",
                headers=keyring.auth_header("sub-caa"),
                json={"name": "Blocked", "code": "BLK-1"},
            ).status_code
            == 403
        )

        # Platform admin creates two cooperatives
        r_a = client.post(
            "/api/v1/cooperatives",
            headers=keyring.auth_header("sub-pa"),
            json={"name": "Co-op A", "code": "COOP-A"},
        )
        assert r_a.status_code == 201
        coop_a_id = r_a.json()["id"]

        # Duplicate code -> 409
        assert (
            client.post(
                "/api/v1/cooperatives",
                headers=keyring.auth_header("sub-pa"),
                json={"name": "Dup", "code": "COOP-A"},
            ).status_code
            == 409
        )

        r_b = client.post(
            "/api/v1/cooperatives",
            headers=keyring.auth_header("sub-pa"),
            json={"name": "Co-op B", "code": "COOP-B"},
        )
        assert r_b.status_code == 201
        coop_b_id = r_b.json()["id"]

        # Grant initial coop_admin on A and B, viewer on A
        r_caa = client.post(
            f"/api/v1/cooperatives/{coop_a_id}/memberships",
            headers=keyring.auth_header("sub-pa"),
            json={"user_id": str(coop_admin_a.id), "membership_role": "coop_admin"},
        )
        assert r_caa.status_code == 201
        caa_membership_id = r_caa.json()["id"]

        client.post(
            f"/api/v1/cooperatives/{coop_a_id}/memberships",
            headers=keyring.auth_header("sub-caa"),
            json={"user_id": str(coop_viewer_a.id), "membership_role": "coop_viewer"},
        )
        client.post(
            f"/api/v1/cooperatives/{coop_b_id}/memberships",
            headers=keyring.auth_header("sub-pa"),
            json={"user_id": str(coop_admin_b.id), "membership_role": "coop_admin"},
        )

        # Viewer can read A but cannot update A or modify memberships -> 403
        assert (
            client.get(
                f"/api/v1/cooperatives/{coop_a_id}",
                headers=keyring.auth_header("sub-cva"),
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/cooperatives/{coop_a_id}",
                headers=keyring.auth_header("sub-cva"),
                json={"name": "Nope"},
            ).status_code
            == 403
        )

        # Cross-cooperative access attempt (Admin A -> Co-op B) -> 404
        assert (
            client.get(
                f"/api/v1/cooperatives/{coop_b_id}",
                headers=keyring.auth_header("sub-caa"),
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/cooperatives/{coop_b_id}/memberships",
                headers=keyring.auth_header("sub-caa"),
            ).status_code
            == 404
        )

        # Last active coop_admin protection -> 409
        assert (
            client.patch(
                f"/api/v1/cooperatives/{coop_a_id}/memberships/{caa_membership_id}",
                headers=keyring.auth_header("sub-caa"),
                json={"status": "revoked"},
            ).status_code
            == 409
        )

        # Inactive cooperative membership -> 404
        suspended = store.make_user(auth_subject="sub-csusp")
        coop_a = store.cooperatives[uuid.UUID(coop_a_id)]
        store.make_coop_membership(
            user=suspended, cooperative=coop_a, role="coop_viewer", status="suspended"
        )
        assert (
            client.get(
                f"/api/v1/cooperatives/{coop_a_id}",
                headers=keyring.auth_header("sub-csusp"),
            ).status_code
            == 404
        )

        # Audit logs recorded for cooperative create & membership grants
        assert any(
            a.entity_type == "cooperative"
            and a.entity_id == coop_a_id
            and a.action == "create"
            for a in store.audit_logs
        )


def test_mass_assignment_spoofing_and_pagination_bounds_rejected() -> None:
    store = InMemoryStore()
    owner = store.make_user(auth_subject="sub-o")
    farm = store.make_farm(name="Safe Farm")
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    with wired_app(store) as keyring:
        # Spoofed extra fields rejected with 422
        assert (
            client.post(
                "/api/v1/farms",
                headers=keyring.auth_header("sub-o"),
                json={"name": "Spoof", "owner_id": str(uuid.uuid4())},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/farms/{farm.id}/memberships",
                headers=keyring.auth_header("sub-o"),
                json={
                    "user_id": str(owner.id),
                    "membership_role": "farmer",
                    "granted_by_user_id": str(uuid.uuid4()),
                },
            ).status_code
            == 422
        )
        # Pagination bounds enforced
        assert (
            client.get(
                "/api/v1/farms?limit=101",
                headers=keyring.auth_header("sub-o"),
            ).status_code
            == 422
        )


def test_for_update_statements_compile_with_postgresql_for_update() -> None:
    """Verify repository lock helpers emit real PostgreSQL `FOR UPDATE` SQL."""
    from sqlalchemy.dialects import postgresql

    from app.repositories import identity as identity_repo

    sample_id = uuid.uuid4()
    farm_sql = str(
        identity_repo._active_farm_for_update_stmt(sample_id).compile(
            dialect=postgresql.dialect()
        )
    )
    coop_sql = str(
        identity_repo._active_cooperative_for_update_stmt(sample_id).compile(
            dialect=postgresql.dialect()
        )
    )
    assert "FOR UPDATE" in farm_sql.upper()
    assert "FROM FARMS" in farm_sql.upper()
    assert "FOR UPDATE" in coop_sql.upper()
    assert "FROM COOPERATIVES" in coop_sql.upper()


def test_membership_updates_lock_parent_row_before_counting() -> None:
    """Verify lock-before-count ordering (note: fake store cannot test live DB contention)."""
    store = InMemoryStore()
    owner = store.make_user(auth_subject="sub-owner")
    coop_admin = store.make_user(auth_subject="sub-ca")
    coop = store.make_cooperative(name="Lock Co-op", code="LCK-1")
    farm = store.make_farm(name="Lock Farm", cooperative_id=coop.id)
    owner_m = store.make_farm_membership(user=owner, farm=farm, role="owner")
    ca_m = store.make_coop_membership(
        user=coop_admin, cooperative=coop, role="coop_admin"
    )

    with wired_app(store) as keyring:
        store.op_log.clear()
        r_farm = client.patch(
            f"/api/v1/farms/{farm.id}/memberships/{owner_m.id}",
            headers=keyring.auth_header("sub-owner"),
            json={"status": "revoked"},
        )
        assert r_farm.status_code == 409
        assert store.op_log == [
            ("lock_farm", farm.id),
            ("count_farm_owners", farm.id),
        ]

        store.op_log.clear()
        r_coop = client.patch(
            f"/api/v1/cooperatives/{coop.id}/memberships/{ca_m.id}",
            headers=keyring.auth_header("sub-ca"),
            json={"status": "revoked"},
        )
        assert r_coop.status_code == 409
        assert store.op_log == [
            ("lock_coop", coop.id),
            ("count_coop_admins", coop.id),
        ]


def test_farm_cooperative_reassignment_and_unlinking_authorization() -> None:
    """Reassigning A -> B requires auth on BOTH source A and target B; unlink requires A."""
    store = InMemoryStore()
    owner_a_only = store.make_user(auth_subject="sub-oa")
    owner_b_only = store.make_user(auth_subject="sub-ob")
    owner_both = store.make_user(auth_subject="sub-oboth")
    owner_pa = store.make_user(auth_subject="sub-opa", platform_role="platform_admin")

    coop_a = store.make_cooperative(name="Co-op A", code="RE-A")
    coop_b = store.make_cooperative(name="Co-op B", code="RE-B")
    coop_inactive = store.make_cooperative(
        name="Inactive Co-op", code="RE-OFF", is_active=False
    )
    farm = store.make_farm(name="Moving Farm", cooperative_id=coop_a.id)

    for u in (owner_a_only, owner_b_only, owner_both, owner_pa):
        store.make_farm_membership(user=u, farm=farm, role="owner")

    store.make_coop_membership(user=owner_a_only, cooperative=coop_a, role="coop_admin")
    store.make_coop_membership(user=owner_b_only, cooperative=coop_b, role="coop_admin")
    store.make_coop_membership(user=owner_both, cooperative=coop_a, role="coop_admin")
    store.make_coop_membership(user=owner_both, cooperative=coop_b, role="coop_admin")

    expected_coop_lock_order = [
        ("lock_coop", cid)
        for cid in sorted((coop_a.id, coop_b.id), key=str)
    ]

    with wired_app(store) as keyring:
        # Unauthorized on source A (authorized only on target B) -> 403
        r_no_src = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-ob"),
            json={"cooperative_id": str(coop_b.id)},
        )
        assert r_no_src.status_code == 403
        assert store.farms[farm.id].cooperative_id == coop_a.id

        # Unauthorized on target B (authorized only on source A) -> 403
        r_no_tgt = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-oa"),
            json={"cooperative_id": str(coop_b.id)},
        )
        assert r_no_tgt.status_code == 403
        assert store.farms[farm.id].cooperative_id == coop_a.id

        # Inactive target cooperative -> 404
        r_inactive_tgt = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-opa"),
            json={"cooperative_id": str(coop_inactive.id)},
        )
        assert r_inactive_tgt.status_code == 404
        assert store.farms[farm.id].cooperative_id == coop_a.id

        # No audit logs should have been written by failed attempts
        assert store.audit_logs == []

        # Authorized on both A and B -> 200, deadlock-free lock order, audit logged
        store.op_log.clear()
        r_reassign = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-oboth"),
            json={"cooperative_id": str(coop_b.id)},
        )
        assert r_reassign.status_code == 200
        assert r_reassign.json()["cooperative_id"] == str(coop_b.id)
        assert store.op_log == [("lock_farm", farm.id), *expected_coop_lock_order]
        assert len(store.audit_logs) == 1
        assert store.audit_logs[0].old_value["cooperative_id"] == str(coop_a.id)
        assert store.audit_logs[0].new_value["cooperative_id"] == str(coop_b.id)

        # Unlinking from B by unauthorized actor (A-only admin) -> 403
        r_unlink_denied = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-oa"),
            json={"cooperative_id": None},
        )
        assert r_unlink_denied.status_code == 403
        assert store.farms[farm.id].cooperative_id == coop_b.id

        # Unlinking from B by platform_admin who is also farm owner -> 200 + audit
        r_unlink_ok = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-opa"),
            json={"cooperative_id": None},
        )
        assert r_unlink_ok.status_code == 200
        assert r_unlink_ok.json()["cooperative_id"] is None
        assert len(store.audit_logs) == 2
        assert store.audit_logs[1].old_value["cooperative_id"] == str(coop_b.id)
        assert store.audit_logs[1].new_value["cooperative_id"] is None

        # Linking back to A by A-only admin (independent -> A) -> 200
        r_link_back = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-oa"),
            json={"cooperative_id": str(coop_a.id)},
        )
        assert r_link_back.status_code == 200
        assert r_link_back.json()["cooperative_id"] == str(coop_a.id)

        # Reassignment A -> B by platform_admin who is also farm owner -> 200
        r_pa_reassign = client.patch(
            f"/api/v1/farms/{farm.id}",
            headers=keyring.auth_header("sub-opa"),
            json={"cooperative_id": str(coop_b.id)},
        )
        assert r_pa_reassign.status_code == 200
        assert r_pa_reassign.json()["cooperative_id"] == str(coop_b.id)
