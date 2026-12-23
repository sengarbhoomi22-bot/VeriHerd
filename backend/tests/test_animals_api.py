"""Unit/API tests for animal registration, profiles, death verification, and transfers."""

from datetime import date, datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest

from app.main import app
from tests.step2_fakes import Step2Store, wired_step2_app

client = TestClient(app)


def test_animal_registration_duplicates_validation_and_mass_assignment() -> None:
    store = Step2Store()
    owner = store.make_user(auth_subject="sub-o")
    viewer = store.make_user(auth_subject="sub-v")
    outsider = store.make_user(auth_subject="sub-x")
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")

    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner, farm=farm_a, role="owner")
    store.make_farm_membership(user=viewer, farm=farm_a, role="viewer")
    store.make_farm_membership(user=outsider, farm=farm_b, role="owner")

    bull = store.make_animal(farm=farm_a, created_by=owner, sex="male", tag="TAG-BULL")

    with wired_step2_app(store) as kr:
        # Register valid cow
        r_ok = client.post(
            f"/api/v1/farms/{farm_a.id}/animals",
            headers={**kr.auth_header("sub-o"), "X-Request-ID": "req-an-1"},
            json={
                "pashu_aadhaar_tag": " IN-123456 ",
                "display_name": "Gauri",
                "species": "cow",
                "breed": "Gir",
                "sex": "female",
                "dob": "2022-05-01",
            },
        )
        assert r_ok.status_code == 201
        animal_id = r_ok.json()["id"]
        assert r_ok.json()["pashu_aadhaar_tag"] == "IN-123456"
        assert "colour" not in r_ok.json()
        assert any(
            a.entity_type == "animal"
            and a.entity_id == animal_id
            and a.request_id == "req-an-1"
            for a in store.audit_logs
        )

        # Duplicate Pashu Aadhaar tag -> 409
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/animals",
                headers=kr.auth_header("sub-o"),
                json={
                    "pashu_aadhaar_tag": "IN-123456",
                    "species": "cow",
                    "sex": "female",
                },
            ).status_code
            == 409
        )

        # Future dob -> 422
        future_dob = (datetime.now(timezone.utc).date() + timedelta(days=5)).isoformat()
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/animals",
                headers=kr.auth_header("sub-o"),
                json={"species": "cow", "sex": "female", "dob": future_dob},
            ).status_code
            == 422
        )

        # Male mother rejected -> 422
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/animals",
                headers=kr.auth_header("sub-o"),
                json={
                    "species": "cow",
                    "sex": "female",
                    "mother_animal_id": str(bull.id),
                },
            ).status_code
            == 422
        )

        # Spoofed colour / death / farm fields -> 422
        for bad_field in (
            {"colour": "brown"},
            {"death_verification_status": "verified"},
            {"current_farm_id": str(farm_b.id)},
        ):
            assert (
                client.post(
                    f"/api/v1/farms/{farm_a.id}/animals",
                    headers=kr.auth_header("sub-o"),
                    json={"species": "cow", "sex": "female", **bad_field},
                ).status_code
                == 422
            )

        # Viewer lacks write role -> 403
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/animals",
                headers=kr.auth_header("sub-v"),
                json={"species": "cow", "sex": "female"},
            ).status_code
            == 403
        )

        # Cross-farm outsider & platform_admin without farm membership -> 404
        assert (
            client.get(
                f"/api/v1/animals/{animal_id}",
                headers=kr.auth_header("sub-x"),
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/animals/{animal_id}",
                headers=kr.auth_header("sub-pa"),
            ).status_code
            == 404
        )

        # Optimistic concurrency version conflict -> 409
        r_patch = client.patch(
            f"/api/v1/animals/{animal_id}",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "display_name": "Gauri Updated"},
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["version"] == 2
        assert (
            client.patch(
                f"/api/v1/animals/{animal_id}",
                headers=kr.auth_header("sub-o"),
                json={"version": 1, "display_name": "Stale"},
            ).status_code
            == 409
        )


def test_animal_registration_rolls_back_on_audit_failure() -> None:
    store = Step2Store()
    owner = store.make_user(auth_subject="sub-o")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.fail_on_audit_add = True

    with wired_step2_app(store) as kr:
        with pytest.raises(RuntimeError, match="Simulated audit failure"):
            client.post(
                f"/api/v1/farms/{farm.id}/animals",
                headers=kr.auth_header("sub-o"),
                json={"species": "buffalo", "sex": "female"},
            )

    assert store.animals == {}
    assert store.audit_logs == []


def test_death_report_and_vet_only_verification_workflow() -> None:
    store = Step2Store()
    owner = store.make_user(auth_subject="sub-o")
    vet = store.make_user(auth_subject="sub-vet")
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")

    animal = store.make_animal(
        farm=farm, created_by=owner, dob=date(2022, 1, 1)
    )
    death_time = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()

    with wired_step2_app(store) as kr:
        # Routine PATCH cannot set status='deceased' -> 422
        assert (
            client.patch(
                f"/api/v1/animals/{animal.id}",
                headers=kr.auth_header("sub-o"),
                json={"version": 1, "status": "deceased"},
            ).status_code
            == 422
        )

        # Report death before dob -> 422
        assert (
            client.post(
                f"/api/v1/animals/{animal.id}/report-death",
                headers=kr.auth_header("sub-o"),
                json={"version": 1, "deceased_at": "2021-06-01T00:00:00Z"},
            ).status_code
            == 422
        )

        # Owner reports death -> pending_vet_verification
        r_rep = client.post(
            f"/api/v1/animals/{animal.id}/report-death",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "deceased_at": death_time, "note": "Sudden collapse"},
        )
        assert r_rep.status_code == 200
        assert r_rep.json()["status"] == "deceased"
        assert r_rep.json()["death_verification_status"] == "pending_vet_verification"
        assert r_rep.json()["version"] == 2

        # Owner cannot verify death -> 403
        assert (
            client.patch(
                f"/api/v1/animals/{animal.id}/death-verification",
                headers=kr.auth_header("sub-o"),
                json={"version": 2, "death_verification_status": "verified"},
            ).status_code
            == 403
        )

        # Platform admin WITHOUT farm vet membership cannot verify -> 404
        assert (
            client.patch(
                f"/api/v1/animals/{animal.id}/death-verification",
                headers=kr.auth_header("sub-pa"),
                json={"version": 2, "death_verification_status": "verified"},
            ).status_code
            == 404
        )

        # Assigned farm veterinarian verifies death -> 200
        r_ver = client.patch(
            f"/api/v1/animals/{animal.id}/death-verification",
            headers=kr.auth_header("sub-vet"),
            json={
                "version": 2,
                "death_verification_status": "verified",
                "death_verification_note": "Confirmed on visit",
            },
        )
        assert r_ver.status_code == 200
        assert r_ver.json()["death_verification_status"] == "verified"
        assert r_ver.json()["death_verified_by_vet_id"] == str(vet.id)
        assert r_ver.json()["version"] == 3

        # Re-verifying already-verified death -> 409
        assert (
            client.patch(
                f"/api/v1/animals/{animal.id}/death-verification",
                headers=kr.auth_header("sub-vet"),
                json={"version": 3, "death_verification_status": "flagged"},
            ).status_code
            == 409
        )


def test_transfer_lifecycle_locking_order_and_option_a_historical_isolation() -> None:
    store = Step2Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    owner_b = store.make_user(auth_subject="sub-ob")
    farmer_a = store.make_user(auth_subject="sub-fa")
    outsider = store.make_user(auth_subject="sub-x")

    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    farm_c = store.make_farm(name="Farm C")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=farmer_a, farm=farm_a, role="farmer")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")
    store.make_farm_membership(user=outsider, farm=farm_c, role="owner")

    animal = store.make_animal(farm=farm_a, created_by=owner_a, dob=date(2021, 1, 1))
    cat = store.make_category(code="METRITIS", label="Metritis")

    expected_farm_lock_order = [
        ("lock_farm", fid) for fid in sorted((farm_a.id, farm_b.id), key=str)
    ]

    with wired_step2_app(store) as kr:
        # Record reproductive event + complication on Farm A before transfer
        ev_time = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        r_ev = client.post(
            f"/api/v1/animals/{animal.id}/reproductive-events",
            headers=kr.auth_header("sub-oa"),
            json={"event_type": "calving", "occurred_at": ev_time},
        )
        assert r_ev.status_code == 201
        event_id = r_ev.json()["id"]

        r_comp = client.post(
            f"/api/v1/reproductive-events/{event_id}/complications",
            headers=kr.auth_header("sub-oa"),
            json={"category_id": str(cat.id), "severity": "moderate"},
        )
        assert r_comp.status_code == 201
        comp_id = r_comp.json()["id"]

        # Farmer cannot initiate transfer -> 403
        assert (
            client.post(
                f"/api/v1/animals/{animal.id}/transfers",
                headers=kr.auth_header("sub-fa"),
                json={"to_farm_id": str(farm_b.id)},
            ).status_code
            == 403
        )

        # Self-transfer -> 422
        assert (
            client.post(
                f"/api/v1/animals/{animal.id}/transfers",
                headers=kr.auth_header("sub-oa"),
                json={"to_farm_id": str(farm_a.id)},
            ).status_code
            == 422
        )

        # Owner A initiates transfer to Farm B -> 201
        r_t1 = client.post(
            f"/api/v1/animals/{animal.id}/transfers",
            headers=kr.auth_header("sub-oa"),
            json={"to_farm_id": str(farm_b.id), "notes": "Sale handover"},
        )
        assert r_t1.status_code == 201
        t1_id = r_t1.json()["id"]

        # Duplicate pending transfer -> 409
        assert (
            client.post(
                f"/api/v1/animals/{animal.id}/transfers",
                headers=kr.auth_header("sub-oa"),
                json={"to_farm_id": str(farm_c.id)},
            ).status_code
            == 409
        )

        # Source owner cannot accept own transfer -> 404
        assert (
            client.post(
                f"/api/v1/animal-transfers/{t1_id}/accept",
                headers=kr.auth_header("sub-oa"),
            ).status_code
            == 404
        )

        # Destination owner rejects first transfer -> 200; source can now initiate a new one
        r_rej = client.post(
            f"/api/v1/animal-transfers/{t1_id}/reject",
            headers=kr.auth_header("sub-ob"),
            json={"notes": "Wrong date"},
        )
        assert r_rej.status_code == 200
        assert r_rej.json()["status"] == "rejected"

        # Cancel flow
        r_t2 = client.post(
            f"/api/v1/animals/{animal.id}/transfers",
            headers=kr.auth_header("sub-oa"),
            json={"to_farm_id": str(farm_b.id)},
        )
        assert r_t2.status_code == 201
        t2_id = r_t2.json()["id"]
        assert (
            client.post(
                f"/api/v1/animal-transfers/{t2_id}/cancel",
                headers=kr.auth_header("sub-oa"),
            ).status_code
            == 200
        )

        # Final transfer accepted with deterministic lock order verification
        r_t3 = client.post(
            f"/api/v1/animals/{animal.id}/transfers",
            headers=kr.auth_header("sub-oa"),
            json={"to_farm_id": str(farm_b.id)},
        )
        assert r_t3.status_code == 201
        t3_id = r_t3.json()["id"]

        store.op_log.clear()
        r_acc = client.post(
            f"/api/v1/animal-transfers/{t3_id}/accept",
            headers=kr.auth_header("sub-ob"),
        )
        assert r_acc.status_code == 200
        assert r_acc.json()["status"] == "completed"
        assert store.op_log == [
            *expected_farm_lock_order,
            ("lock_animal", animal.id),
            ("lock_transfer", uuid.UUID(t3_id)),
        ]

        # Accepting again -> 409
        assert (
            client.post(
                f"/api/v1/animal-transfers/{t3_id}/accept",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 409
        )

        # Animal moved to Farm B; historical event/complication stay bound to Farm A
        assert store.animals[animal.id].current_farm_id == farm_b.id
        assert store.events[uuid.UUID(event_id)].farm_id == farm_a.id
        assert store.complications[uuid.UUID(comp_id)].farm_id == farm_a.id

        # Option A: Farm B sees animal profile + empty current-farm reproductive events
        assert (
            client.get(
                f"/api/v1/animals/{animal.id}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 200
        )
        r_b_events = client.get(
            f"/api/v1/animals/{animal.id}/reproductive-events",
            headers=kr.auth_header("sub-ob"),
        )
        assert r_b_events.status_code == 200
        assert r_b_events.json()["items"] == []

        # Option A: Farm B CANNOT directly read Farm A's historical event -> 404
        assert (
            client.get(
                f"/api/v1/reproductive-events/{event_id}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )
        # Option A: Farm A RETAINS read access to its own historical event & complications
        assert (
            client.get(
                f"/api/v1/reproductive-events/{event_id}",
                headers=kr.auth_header("sub-oa"),
            ).status_code
            == 200
        )
        assert (
            len(
                client.get(
                    f"/api/v1/reproductive-events/{event_id}/complications",
                    headers=kr.auth_header("sub-oa"),
                ).json()["items"]
            )
            == 1
        )
        # Outsider Farm C sees neither animal nor transfers -> 404
        assert (
            client.get(
                f"/api/v1/animals/{animal.id}/transfers",
                headers=kr.auth_header("sub-x"),
            ).status_code
            == 404
        )
        # Timeline for Farm B includes transfer history but excludes Farm A clinical entries
        r_timeline = client.get(
            f"/api/v1/animals/{animal.id}/timeline",
            headers=kr.auth_header("sub-ob"),
        )
        assert r_timeline.status_code == 200
        entry_types = {e["entry_type"] for e in r_timeline.json()["entries"]}
        assert entry_types == {"transfer"}
