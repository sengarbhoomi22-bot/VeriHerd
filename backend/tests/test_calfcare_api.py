"""Unit/API tests for NGO registration/verification and male-calf adoption lifecycle."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest

from app.main import app
from tests.step5_fakes import Step5Store, wired_step5_app

client = TestClient(app)


def test_ngo_registration_verification_and_male_calf_adoption_lifecycle() -> None:
    store = Step5Store()
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    owner = store.make_user(auth_subject="sub-o")
    ngo_user = store.make_user(auth_subject="sub-ngo")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    mother = store.make_animal(farm=farm, created_by=owner, sex="female")
    calving = store.make_event(animal=mother, farm=farm, created_by=owner)
    now = datetime.now(timezone.utc)

    with wired_step5_app(store) as kr:
        # Decision 3: any active user may register an NGO; starts 'pending'
        r_ngo = client.post(
            "/api/v1/ngo-organizations",
            headers=kr.auth_header("sub-ngo"),
            json={"name": "Hope Gaushala", "registration_no": "NGO-001"},
        )
        assert r_ngo.status_code == 201
        ngo_id = r_ngo.json()["id"]
        assert r_ngo.json()["verification_status"] == "pending"

        # Register female calf & male calf
        r_fem = client.post(
            f"/api/v1/farms/{farm.id}/calves",
            headers=kr.auth_header("sub-o"),
            json={
                "mother_animal_id": str(mother.id),
                "sex": "female",
                "born_at": (now - timedelta(days=2)).isoformat(),
            },
        )
        assert r_fem.status_code == 201
        fem_id = r_fem.json()["id"]

        r_male = client.post(
            f"/api/v1/farms/{farm.id}/calves",
            headers=kr.auth_header("sub-o"),
            json={
                "mother_animal_id": str(mother.id),
                "calving_event_id": str(calving.id),
                "sex": "male",
                "born_at": (now - timedelta(days=2)).isoformat(),
            },
        )
        assert r_male.status_code == 201
        male_id = r_male.json()["id"]

        # Decision 2: female calf CANNOT be listed for adoption -> 422
        assert (
            client.post(
                f"/api/v1/calves/{fem_id}/adoptions",
                headers=kr.auth_header("sub-o"),
                json={},
            ).status_code
            == 422
        )

        # List male calf -> 201
        r_list = client.post(
            f"/api/v1/calves/{male_id}/adoptions",
            headers=kr.auth_header("sub-o"),
            json={"transport_notes": "Local pickup"},
        )
        assert r_list.status_code == 201
        adoption_id = r_list.json()["id"]

        # Duplicate active listing -> 409
        assert (
            client.post(
                f"/api/v1/calves/{male_id}/adoptions",
                headers=kr.auth_header("sub-o"),
                json={},
            ).status_code
            == 409
        )

        # Decision 3: pending unverified NGO CANNOT claim -> 403
        assert (
            client.post(
                f"/api/v1/calf-adoptions/{adoption_id}/claim",
                headers=kr.auth_header("sub-ngo"),
                json={"ngo_organization_id": ngo_id, "version": 1},
            ).status_code
            == 403
        )

        # Only platform_admin can verify NGO
        assert (
            client.patch(
                f"/api/v1/ngo-organizations/{ngo_id}/verification",
                headers=kr.auth_header("sub-ngo"),
                json={"verification_status": "verified"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/ngo-organizations/{ngo_id}/verification",
                headers=kr.auth_header("sub-pa"),
                json={"verification_status": "verified"},
            ).status_code
            == 200
        )

        # Verified NGO claims calf -> 200
        r_claim = client.post(
            f"/api/v1/calf-adoptions/{adoption_id}/claim",
            headers=kr.auth_header("sub-ngo"),
            json={"ngo_organization_id": ngo_id, "version": 1},
        )
        assert r_claim.status_code == 200
        assert r_claim.json()["listing_status"] == "claimed"

        # Handover -> 200
        r_hand = client.post(
            f"/api/v1/calf-adoptions/{adoption_id}/handover",
            headers=kr.auth_header("sub-o"),
            json={"version": 2, "transport_notes": "Handed over healthy"},
        )
        assert r_hand.status_code == 200
        assert r_hand.json()["listing_status"] == "handover_completed"

        # Survival check -> 200 (listing_status = survival_confirmed)
        r_surv = client.post(
            f"/api/v1/calf-adoptions/{adoption_id}/survival-check",
            headers=kr.auth_header("sub-ngo"),
            json={
                "version": 3,
                "survival_check_status": "confirmed_alive",
                "survival_notes": "Calf active and feeding well",
            },
        )
        assert r_surv.status_code == 200
        assert r_surv.json()["listing_status"] == "survival_confirmed"
        assert store.ngos[r_ngo.json()["id"] if False else __import__("uuid").UUID(ngo_id)].verified_by_user_id == pa.id


def _register_verified_ngo_and_list_calves(store, kr, farm_ids_owners):
    """Helper: verified NGO + one listed male calf per (label, farm, owner)."""
    ngo_user = store.make_user(auth_subject="sub-ngo")
    r_ngo = client.post(
        "/api/v1/ngo-organizations",
        headers=kr.auth_header("sub-ngo"),
        json={"name": "Hope Gaushala"},
    )
    assert r_ngo.status_code == 201
    ngo_id = r_ngo.json()["id"]
    pa = next(u for u in store.users.values() if u.platform_role == "platform_admin")
    assert (
        client.patch(
            f"/api/v1/ngo-organizations/{ngo_id}/verification",
            headers=kr.auth_header(pa.auth_subject),
            json={"verification_status": "verified"},
        ).status_code
        == 200
    )
    now = datetime.now(timezone.utc)
    adoption_ids = {}
    for label, farm, owner in farm_ids_owners:
        mother = store.make_animal(farm=farm, created_by=owner, sex="female")
        r_calf = client.post(
            f"/api/v1/farms/{farm.id}/calves",
            headers=kr.auth_header(owner.auth_subject),
            json={
                "mother_animal_id": str(mother.id),
                "sex": "male",
                "born_at": (now - timedelta(days=1)).isoformat(),
            },
        )
        assert r_calf.status_code == 201
        r_list = client.post(
            f"/api/v1/calves/{r_calf.json()['id']}/adoptions",
            headers=kr.auth_header(owner.auth_subject),
            json={},
        )
        assert r_list.status_code == 201
        adoption_ids[label] = r_list.json()["id"]
    return ngo_user, ngo_id, adoption_ids


def test_visible_adoptions_exclude_inactive_farm_records() -> None:
    """M8-A: adoption listings never expose records on inactive farms."""
    store = Step5Store()
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    owner_a = store.make_user(auth_subject="sub-oa")
    owner_b = store.make_user(auth_subject="sub-ob")
    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")
    farm_ids_owners = [("a", farm_a, owner_a), ("b", farm_b, owner_b)]

    with wired_step5_app(store) as kr:
        ngo_user, ngo_id, adoption_ids = _register_verified_ngo_and_list_calves(
            store, kr, farm_ids_owners
        )
        # Both adoptions visible while both farms are active.
        r_before = client.get("/api/v1/calf-adoptions", headers=kr.auth_header("sub-ngo"))
        assert r_before.status_code == 200
        assert {i["id"] for i in r_before.json()["items"]} == set(adoption_ids.values())

        # Deactivate farm B (Farm has no separate suspension state; is_active is
        # the single active/suspended representation).
        store.farms[farm_b.id].is_active = False

        # Verified NGO member: farm B adoption is now hidden; farm A remains.
        r_after = client.get("/api/v1/calf-adoptions", headers=kr.auth_header("sub-ngo"))
        assert r_after.status_code == 200
        ids = {i["id"] for i in r_after.json()["items"]}
        assert ids == {adoption_ids["a"]}
        assert adoption_ids["b"] not in ids
        # No private farm/owner/NGO fields leak in the response.
        for item in r_after.json()["items"]:
            assert "contact_phone" not in item
            assert "registration_no" not in item
            assert "mother_animal_id" not in item

        # Farm A owner still sees own adoption; deactivated farm B owner sees none.
        r_own_a = client.get("/api/v1/calf-adoptions", headers=kr.auth_header("sub-oa"))
        assert {i["id"] for i in r_own_a.json()["items"]} == {adoption_ids["a"]}
        r_own_b = client.get("/api/v1/calf-adoptions", headers=kr.auth_header("sub-ob"))
        assert r_own_b.json()["items"] == []

        # Historical records are preserved, not mutated or deleted.
        assert len(store.adoptions) == 2
        assert all(a.listing_status == "listed" for a in store.adoptions.values())


def test_adoption_workflow_locks_ngo_and_rejects_suspended_ngo() -> None:
    """M8-B: adoption workflows take the NGO row lock and re-check eligibility."""
    store = Step5Store()
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    owner = store.make_user(auth_subject="sub-o")
    ngo_user = store.make_user(auth_subject="sub-ngo")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    farm_ids_owners = [("a", farm, owner)]

    with wired_step5_app(store) as kr:
        _, ngo_id, adoption_ids = _register_verified_ngo_and_list_calves(
            store, kr, farm_ids_owners
        )
        adoption_id = adoption_ids["a"]
        aid = uuid.UUID(adoption_id)
        nid = uuid.UUID(ngo_id)
        store.op_log.clear()

        # Claim locks adoption BEFORE the NGO row (consistent lock order).
        r_claim = client.post(
            f"/api/v1/calf-adoptions/{adoption_id}/claim",
            headers=kr.auth_header("sub-ngo"),
            json={"ngo_organization_id": ngo_id, "version": 1},
        )
        assert r_claim.status_code == 200
        assert store.op_log == [
            ("lock_adoption", aid),
            ("lock_ngo", nid),
        ]

        # NGO-member handover also locks adoption then NGO.
        store.op_log.clear()
        r_hand = client.post(
            f"/api/v1/calf-adoptions/{adoption_id}/handover",
            headers=kr.auth_header("sub-ngo"),
            json={"version": 2},
        )
        assert r_hand.status_code == 200
        assert store.op_log == [
            ("lock_adoption", aid),
            ("lock_ngo", nid),
        ]

        # Audit failure rolls back the survival-check mutation atomically.
        store.fail_on_audit_add = True
        with pytest.raises(RuntimeError, match="Simulated audit failure"):
            client.post(
                f"/api/v1/calf-adoptions/{adoption_id}/survival-check",
                headers=kr.auth_header("sub-ngo"),
                json={"version": 3, "survival_check_status": "confirmed_alive"},
            )
        store.fail_on_audit_add = False
        assert store.adoptions[aid].listing_status == "handover_completed"
        assert store.adoptions[aid].version == 3

        # Suspend the NGO; a subsequent survival check by its member is rejected
        # (404) after re-reading the locked NGO row — no stale eligibility.
        assert (
            client.patch(
                f"/api/v1/ngo-organizations/{ngo_id}/verification",
                headers=kr.auth_header("sub-pa"),
                json={"verification_status": "suspended"},
            ).status_code
            == 200
        )
        store.op_log.clear()
        assert (
            client.post(
                f"/api/v1/calf-adoptions/{adoption_id}/survival-check",
                headers=kr.auth_header("sub-ngo"),
                json={"version": 3, "survival_check_status": "confirmed_alive"},
            ).status_code
            == 404
        )
        assert store.op_log == [
            ("lock_adoption", aid),
            ("lock_ngo", nid),
        ]
        assert store.adoptions[aid].listing_status == "handover_completed"
        assert store.adoptions[aid].survival_check_status == "pending"
        assert not any(a.action == "survival_check" for a in store.audit_logs)
