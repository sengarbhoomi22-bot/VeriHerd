"""Unit/API tests for interventions, drug declarations, Option A isolation, and rollback."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest

from app.main import app
from tests.step3_fakes import Step3Store, wired_step3_app

client = TestClient(app)


def test_interventions_and_drug_declarations_vet_only_verification() -> None:
    store = Step3Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    farmer_a = store.make_user(auth_subject="sub-fa")
    vet_a = store.make_user(auth_subject="sub-va")
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    owner_b = store.make_user(auth_subject="sub-ob")

    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=farmer_a, farm=farm_a, role="farmer")
    store.make_farm_membership(user=vet_a, farm=farm_a, role="veterinarian")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    cow = store.make_animal(farm=farm_a, created_by=owner_a)
    event = store.make_event(animal=cow, farm=farm_a, created_by=owner_a)
    now = datetime.now(timezone.utc)

    with wired_step3_app(store) as kr:
        # Cross-farm media file cannot be linked as prescription -> 404
        r_media_b = client.post(
            f"/api/v1/farms/{farm_b.id}/media",
            headers=kr.auth_header("sub-ob"),
            json={
                "purpose": "prescription",
                "original_filename": "rx_b.pdf",
                "mime_type": "application/pdf",
                "size_bytes": 512,
            },
        )
        assert r_media_b.status_code == 201
        media_b_id = r_media_b.json()["id"]

        assert (
            client.post(
                f"/api/v1/animals/{cow.id}/interventions",
                headers=kr.auth_header("sub-fa"),
                json={
                    "reproductive_event_id": str(event.id),
                    "intervention_type": "uterine_flush",
                    "clinical_reason": "Post-calving metritis",
                    "prescription_file_id": media_b_id,
                    "occurred_at": (now - timedelta(hours=2)).isoformat(),
                },
            ).status_code
            == 404
        )

        # Valid intervention starts 'not_verified'
        r_int = client.post(
            f"/api/v1/animals/{cow.id}/interventions",
            headers=kr.auth_header("sub-fa"),
            json={
                "reproductive_event_id": str(event.id),
                "intervention_type": "uterine_flush",
                "clinical_reason": "Post-calving metritis",
                "occurred_at": (now - timedelta(hours=2)).isoformat(),
            },
        )
        assert r_int.status_code == 201
        int_id = r_int.json()["id"]
        assert r_int.json()["vet_verification_status"] == "not_verified"

        # Farmer / owner / platform_admin cannot verify intervention
        assert (
            client.patch(
                f"/api/v1/interventions/{int_id}/verification",
                headers=kr.auth_header("sub-oa"),
                json={"version": 1, "vet_verification_status": "verified"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/interventions/{int_id}/verification",
                headers=kr.auth_header("sub-pa"),
                json={"version": 1, "vet_verification_status": "verified"},
            ).status_code
            == 404
        )

        # Farm vet verifies intervention -> 200
        r_int_ver = client.patch(
            f"/api/v1/interventions/{int_id}/verification",
            headers=kr.auth_header("sub-va"),
            json={"version": 1, "vet_verification_status": "verified"},
        )
        assert r_int_ver.status_code == 200
        assert r_int_ver.json()["verified_by_vet_id"] == str(vet_a.id)

        # Drug declaration of type intervention_drug_record requires intervention_id -> 422
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/drug-declarations",
                headers=kr.auth_header("sub-fa"),
                json={
                    "declaration_type": "intervention_drug_record",
                    "drug_name": "Example Antibiotic",
                },
            ).status_code
            == 422
        )

        # Farmer creates drug declaration -> starts 'not_verified'
        r_drug = client.post(
            f"/api/v1/farms/{farm_a.id}/drug-declarations",
            headers=kr.auth_header("sub-fa"),
            json={
                "declaration_type": "intervention_drug_record",
                "intervention_id": int_id,
                "drug_name": "Declared Med",
                "withdrawal_days": 5,
            },
        )
        assert r_drug.status_code == 201
        drug_id = r_drug.json()["id"]
        assert r_drug.json()["verification_status"] == "not_verified"

        # Farmer cannot self-verify drug declaration -> 403; vet verifies -> 200
        assert (
            client.patch(
                f"/api/v1/drug-declarations/{drug_id}/verification",
                headers=kr.auth_header("sub-fa"),
                json={"verification_status": "verified"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/drug-declarations/{drug_id}/verification",
                headers=kr.auth_header("sub-pa"),
                json={"verification_status": "verified"},
            ).status_code
            == 404
        )
        r_drug_ver = client.patch(
            f"/api/v1/drug-declarations/{drug_id}/verification",
            headers=kr.auth_header("sub-va"),
            json={"verification_status": "verified"},
        )
        assert r_drug_ver.status_code == 200
        assert r_drug_ver.json()["verified_by_user_id"] == str(vet_a.id)

        # Re-verifying already-verified declaration -> 409
        assert (
            client.patch(
                f"/api/v1/drug-declarations/{drug_id}/verification",
                headers=kr.auth_header("sub-va"),
                json={"verification_status": "flagged"},
            ).status_code
            == 409
        )

        # Zero oxytocin pledge works without intervention_id
        r_pledge = client.post(
            f"/api/v1/farms/{farm_a.id}/drug-declarations",
            headers=kr.auth_header("sub-oa"),
            json={
                "declaration_type": "zero_oxytocin_pledge",
                "statement_text": "No oxytocin used on this farm.",
            },
        )
        assert r_pledge.status_code == 201
        assert r_pledge.json()["verification_status"] == "not_verified"

        # Option A isolation after simulated animal transfer to Farm B
        store.animals[cow.id].current_farm_id = farm_b.id
        r_b_list = client.get(
            f"/api/v1/animals/{cow.id}/interventions",
            headers=kr.auth_header("sub-ob"),
        )
        assert r_b_list.status_code == 200
        assert r_b_list.json()["items"] == []
        assert store.interventions[uuid.UUID(int_id)].farm_id == farm_a.id

        # Audit failure rolls back drug declaration cleanly
        store.fail_on_audit_add = True
        with pytest.raises(RuntimeError, match="Simulated audit failure"):
            client.post(
                f"/api/v1/farms/{farm_a.id}/drug-declarations",
                headers=kr.auth_header("sub-oa"),
                json={"declaration_type": "other", "statement_text": "Rollback test"},
            )
        assert len(store.drug_declarations) == 2


def test_intervention_after_recorded_death_rejected() -> None:
    """M7-C: interventions dated after the animal's recorded death are rejected."""
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    vet = store.make_user(auth_subject="sub-vet")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")

    cow = store.make_animal(farm=farm, created_by=owner)
    now = datetime.now(timezone.utc)
    death_ts = now - timedelta(days=2)

    with wired_step3_app(store) as kr:
        # Report death (pending vet verification) -> recorded death timestamp.
        r_death = client.post(
            f"/api/v1/animals/{cow.id}/report-death",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "deceased_at": death_ts.isoformat()},
        )
        assert r_death.status_code == 200
        assert store.animals[cow.id].death_verification_status == (
            "pending_vet_verification"
        )

        def _intervene(occurred_at: datetime):
            return client.post(
                f"/api/v1/animals/{cow.id}/interventions",
                headers=kr.auth_header("sub-o"),
                json={
                    "intervention_type": "postmortem_check",
                    "clinical_reason": "Record check",
                    "occurred_at": occurred_at.isoformat(),
                },
            )

        # Intervention after the recorded death timestamp -> 409, even though the
        # death is still pending vet verification.
        assert _intervene(now - timedelta(days=1)).status_code == 409
        assert len(store.interventions) == 0

        # Intervention exactly at the death timestamp -> allowed (inclusive).
        assert _intervene(death_ts).status_code == 201

        # Intervention before the death timestamp -> allowed.
        assert _intervene(death_ts - timedelta(hours=1)).status_code == 201
        assert len(store.interventions) == 2
