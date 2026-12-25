"""Unit/API tests for complication categories, reproductive events, and complications."""

from datetime import date, datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest

from app.main import app
from tests.step2_fakes import Step2Store, wired_step2_app

client = TestClient(app)


def test_complication_categories_admin_only_write() -> None:
    store = Step2Store()
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    owner = store.make_user(auth_subject="sub-o")

    with wired_step2_app(store) as kr:
        assert (
            client.post(
                "/api/v1/complication-categories",
                headers=kr.auth_header("sub-o"),
                json={"code": "DYS", "label": "Dystocia", "group_name": "Calving"},
            ).status_code
            == 403
        )

        # Cannot create a pre-approved category via client-supplied flag -> 422
        assert (
            client.post(
                "/api/v1/complication-categories",
                headers=kr.auth_header("sub-pa"),
                json={
                    "code": "DYS_PRE",
                    "label": "Preapproved",
                    "group_name": "Calving",
                    "is_vet_approved": True,
                },
            ).status_code
            == 422
        )

        r_create = client.post(
            "/api/v1/complication-categories",
            headers=kr.auth_header("sub-pa"),
            json={"code": "DYS", "label": "Dystocia", "group_name": "Calving"},
        )
        assert r_create.status_code == 201
        cat_id = r_create.json()["id"]
        assert r_create.json()["is_vet_approved"] is False
        assert r_create.json()["approved_by_user_id"] is None

        # Duplicate code -> 409
        assert (
            client.post(
                "/api/v1/complication-categories",
                headers=kr.auth_header("sub-pa"),
                json={"code": "DYS", "label": "Dup", "group_name": "Calving"},
            ).status_code
            == 409
        )

        store.audit_logs.clear()

        # M3: platform_admin CANNOT set is_vet_approved=True, False, or None -> 422
        for bad_val in (True, False, None):
            r_bad = client.patch(
                f"/api/v1/complication-categories/{cat_id}",
                headers=kr.auth_header("sub-pa"),
                json={"is_vet_approved": bad_val},
            )
            assert r_bad.status_code == 422
        assert store.categories[uuid.UUID(cat_id)].is_vet_approved is False
        assert store.categories[uuid.UUID(cat_id)].approved_by_user_id is None
        assert store.audit_logs == []

        # Non-clinical metadata edit succeeds while preserving approval state
        r_meta = client.patch(
            f"/api/v1/complication-categories/{cat_id}",
            headers=kr.auth_header("sub-pa"),
            json={"description": "Difficult calving event"},
        )
        assert r_meta.status_code == 200
        assert r_meta.json()["description"] == "Difficult calving event"
        assert r_meta.json()["is_vet_approved"] is False
        assert len(store.audit_logs) == 1
        assert store.audit_logs[0].actor_user_id == pa.id
        assert store.audit_logs[0].actor_role_snapshot == "platform_admin"

        # Existing vet-approved category cannot be overwritten/revoked by admin PATCH
        existing = store.categories[uuid.UUID(cat_id)]
        vet_id = uuid.uuid4()
        approved_at = datetime.now(timezone.utc)
        existing.is_vet_approved = True
        existing.approved_by_user_id = vet_id
        existing.approved_at = approved_at
        store.audit_logs.clear()

        assert (
            client.patch(
                f"/api/v1/complication-categories/{cat_id}",
                headers=kr.auth_header("sub-pa"),
                json={"is_vet_approved": False},
            ).status_code
            == 422
        )
        assert existing.is_vet_approved is True
        assert existing.approved_by_user_id == vet_id
        assert existing.approved_at == approved_at
        assert store.audit_logs == []

        # Administrative description edit preserves existing clinical approval fields
        r_keep = client.patch(
            f"/api/v1/complication-categories/{cat_id}",
            headers=kr.auth_header("sub-pa"),
            json={"description": "Updated non-clinical note"},
        )
        assert r_keep.status_code == 200
        assert r_keep.json()["is_vet_approved"] is True
        assert r_keep.json()["approved_by_user_id"] == str(vet_id)

        # Standard user can list active categories
        r_list = client.get(
            "/api/v1/complication-categories",
            headers=kr.auth_header("sub-o"),
        )
        assert r_list.status_code == 200
        assert len(r_list.json()["items"]) == 1


def test_reproductive_events_validation_chronology_no_arbitrary_180day_rule() -> None:
    store = Step2Store()
    owner = store.make_user(auth_subject="sub-o")
    vet = store.make_user(auth_subject="sub-vet")
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")

    cow = store.make_animal(farm=farm, created_by=owner, sex="female", dob=date(2022, 1, 1))
    bull = store.make_animal(farm=farm, created_by=owner, sex="male", dob=date(2022, 1, 1))

    now = datetime.now(timezone.utc)
    t_past_1 = (now - timedelta(days=90)).isoformat()
    t_past_2 = (now - timedelta(days=10)).isoformat()
    t_future = (now + timedelta(days=2)).isoformat()

    with wired_step2_app(store) as kr:
        # Male animal rejected -> 422
        assert (
            client.post(
                f"/api/v1/animals/{bull.id}/reproductive-events",
                headers=kr.auth_header("sub-o"),
                json={"event_type": "calving", "occurred_at": t_past_1},
            ).status_code
            == 422
        )

        # Future event rejected -> 422
        assert (
            client.post(
                f"/api/v1/animals/{cow.id}/reproductive-events",
                headers=kr.auth_header("sub-o"),
                json={"event_type": "service_ai", "occurred_at": t_future},
            ).status_code
            == 422
        )

        # Pre-dob event rejected -> 422
        assert (
            client.post(
                f"/api/v1/animals/{cow.id}/reproductive-events",
                headers=kr.auth_header("sub-o"),
                json={"event_type": "service_ai", "occurred_at": "2021-12-01T00:00:00Z"},
            ).status_code
            == 422
        )

        # 'death' is NOT a valid reproductive event_type -> 422
        assert (
            client.post(
                f"/api/v1/animals/{cow.id}/reproductive-events",
                headers=kr.auth_header("sub-o"),
                json={"event_type": "death", "occurred_at": t_past_1},
            ).status_code
            == 422
        )

        # Two calving events within 80 days succeed (Approved Decision 4: no 180-day hard cap)
        r_c1 = client.post(
            f"/api/v1/animals/{cow.id}/reproductive-events",
            headers=kr.auth_header("sub-o"),
            json={"event_type": "calving", "occurred_at": t_past_1},
        )
        r_c2 = client.post(
            f"/api/v1/animals/{cow.id}/reproductive-events",
            headers=kr.auth_header("sub-o"),
            json={"event_type": "calving", "occurred_at": t_past_2},
        )
        assert r_c1.status_code == 201
        assert r_c2.status_code == 201
        ev_id = r_c1.json()["id"]

        # Owner cannot self-verify -> 403
        assert (
            client.patch(
                f"/api/v1/reproductive-events/{ev_id}/verification",
                headers=kr.auth_header("sub-o"),
                json={"version": 1, "vet_verification_status": "verified"},
            ).status_code
            == 403
        )

        # Platform admin cannot bypass vet verification -> 404
        assert (
            client.patch(
                f"/api/v1/reproductive-events/{ev_id}/verification",
                headers=kr.auth_header("sub-pa"),
                json={"version": 1, "vet_verification_status": "verified"},
            ).status_code
            == 404
        )

        # Farm veterinarian verifies event -> 200
        r_ver = client.patch(
            f"/api/v1/reproductive-events/{ev_id}/verification",
            headers=kr.auth_header("sub-vet"),
            json={
                "version": 1,
                "vet_verification_status": "verified",
                "verification_note": "Checked",
            },
        )
        assert r_ver.status_code == 200
        assert r_ver.json()["vet_verification_status"] == "verified"
        assert r_ver.json()["verified_by_vet_id"] == str(vet.id)

        # Report death and confirm post-death reproductive event is blocked -> 409
        death_ts = (now - timedelta(days=5)).isoformat()
        assert (
            client.post(
                f"/api/v1/animals/{cow.id}/report-death",
                headers=kr.auth_header("sub-o"),
                json={"version": 1, "deceased_at": death_ts},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/animals/{cow.id}/reproductive-events",
                headers=kr.auth_header("sub-o"),
                json={
                    "event_type": "service_ai",
                    "occurred_at": (now - timedelta(days=1)).isoformat(),
                },
            ).status_code
            == 409
        )


def test_complications_isolation_verification_and_audit_rollback() -> None:
    store = Step2Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    vet_a = store.make_user(auth_subject="sub-va")
    owner_b = store.make_user(auth_subject="sub-ob")
    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=vet_a, farm=farm_a, role="veterinarian")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    cow = store.make_animal(farm=farm_a, created_by=owner_a)
    cat_active = store.make_category(code="PROL", label="Prolapse")
    cat_inactive = store.make_category(code="OLD", label="Old", is_active=False)

    with wired_step2_app(store) as kr:
        ev_id = client.post(
            f"/api/v1/animals/{cow.id}/reproductive-events",
            headers=kr.auth_header("sub-oa"),
            json={
                "event_type": "complication",
                "occurred_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            },
        ).json()["id"]

        # Inactive or missing category -> 404
        assert (
            client.post(
                f"/api/v1/reproductive-events/{ev_id}/complications",
                headers=kr.auth_header("sub-oa"),
                json={"category_id": str(cat_inactive.id)},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/reproductive-events/{ev_id}/complications",
                headers=kr.auth_header("sub-oa"),
                json={"category_id": str(uuid.uuid4())},
            ).status_code
            == 404
        )

        # Cross-farm complication insert -> 404
        assert (
            client.post(
                f"/api/v1/reproductive-events/{ev_id}/complications",
                headers=kr.auth_header("sub-ob"),
                json={"category_id": str(cat_active.id)},
            ).status_code
            == 404
        )

        # Valid complication insert -> 201
        r_comp = client.post(
            f"/api/v1/reproductive-events/{ev_id}/complications",
            headers=kr.auth_header("sub-oa"),
            json={
                "category_id": str(cat_active.id),
                "severity": "severe",
                "description": "Post-calving prolapse",
            },
        )
        assert r_comp.status_code == 201
        comp_id = r_comp.json()["id"]
        assert r_comp.json()["farm_id"] == str(farm_a.id)

        # Owner cannot verify complication -> 403; vet verifies -> 200
        assert (
            client.patch(
                f"/api/v1/complications/{comp_id}/verification",
                headers=kr.auth_header("sub-oa"),
                json={"vet_approved_category": True},
            ).status_code
            == 403
        )
        r_ver = client.patch(
            f"/api/v1/complications/{comp_id}/verification",
            headers=kr.auth_header("sub-va"),
            json={"vet_approved_category": True},
        )
        assert r_ver.status_code == 200
        assert r_ver.json()["vet_approved_category"] is True
        assert r_ver.json()["verified_by_vet_id"] == str(vet_a.id)

        # Audit failure rolls back complication insert cleanly
        store.fail_on_audit_add = True
        with pytest.raises(RuntimeError, match="Simulated audit failure"):
            client.post(
                f"/api/v1/reproductive-events/{ev_id}/complications",
                headers=kr.auth_header("sub-oa"),
                json={"category_id": str(cat_active.id), "severity": "mild"},
            )
        assert len(store.complications) == 1
