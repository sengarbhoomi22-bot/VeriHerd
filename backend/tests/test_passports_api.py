"""Unit/API tests for inspector field checks, JSON-only passports, and consent revocation."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from tests.step4_fakes import Step4Store, wired_step4_app

client = TestClient(app)


def test_inspector_boundaries_and_passport_consent_lifecycle() -> None:
    store = Step4Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    inspector = store.make_user(auth_subject="sub-insp")
    owner_b = store.make_user(auth_subject="sub-ob")
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")

    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=inspector, farm=farm_a, role="inspector")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    cow = store.make_animal(farm=farm_a, created_by=owner_a)
    now = datetime.now(timezone.utc)

    with wired_step4_app(store) as kr:
        # Only inspector can create field checks (owner -> 403, platform_admin -> 404)
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/field-checks",
                headers=kr.auth_header("sub-oa"),
                json={
                    "check_type": "routine_audit",
                    "checked_at": (now - timedelta(hours=1)).isoformat(),
                    "findings": "All clear",
                    "outcome_status": "verified",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/field-checks",
                headers=kr.auth_header("sub-pa"),
                json={
                    "check_type": "routine_audit",
                    "checked_at": (now - timedelta(hours=1)).isoformat(),
                    "findings": "Bypass attempt",
                    "outcome_status": "verified",
                },
            ).status_code
            == 404
        )
        r_fc = client.post(
            f"/api/v1/farms/{farm_a.id}/field-checks",
            headers=kr.auth_header("sub-insp"),
            json={
                "check_type": "routine_audit",
                "linked_animal_id": str(cow.id),
                "checked_at": (now - timedelta(hours=1)).isoformat(),
                "findings": "Records checked",
                "outcome_status": "verified",
            },
        )
        assert r_fc.status_code == 201

        # Inspector cannot generate a welfare passport -> 403
        assert (
            client.post(
                f"/api/v1/animals/{cow.id}/passports",
                headers=kr.auth_header("sub-insp"),
                json={},
            ).status_code
            == 403
        )

        # Owner generates JSON-snapshot-only passport (pdf_file_id is None)
        r_pass = client.post(
            f"/api/v1/animals/{cow.id}/passports",
            headers=kr.auth_header("sub-oa"),
            json={"notes": "Initial welfare snapshot"},
        )
        assert r_pass.status_code == 201
        passport_id = r_pass.json()["id"]
        assert r_pass.json()["pdf_file_id"] is None
        assert r_pass.json()["snapshot_payload"]["format"] == "json_snapshot_only"

        # Outsider farm B cannot read passport without consent -> 404
        assert (
            client.get(
                f"/api/v1/passports/{passport_id}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )

        # Owner A grants expiring consent to Farm B
        r_cons = client.post(
            f"/api/v1/passports/{passport_id}/consents",
            headers=kr.auth_header("sub-oa"),
            json={
                "recipient_farm_id": str(farm_b.id),
                "expires_at": (now + timedelta(days=7)).isoformat(),
            },
        )
        assert r_cons.status_code == 201
        consent_id = r_cons.json()["id"]

        # Farm B can now read passport via active valid consent -> 200
        assert (
            client.get(
                f"/api/v1/passports/{passport_id}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 200
        )

        # Owner A revokes consent -> Farm B immediately loses access (404)
        r_rev = client.post(
            f"/api/v1/passport-consents/{consent_id}/revoke",
            headers=kr.auth_header("sub-oa"),
            json={"reason": "Sharing window closed"},
        )
        assert r_rev.status_code == 200
        assert r_rev.json()["status"] == "revoked"
        assert (
            client.get(
                f"/api/v1/passports/{passport_id}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )
