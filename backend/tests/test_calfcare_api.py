"""Unit/API tests for NGO registration/verification and male-calf adoption lifecycle."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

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
