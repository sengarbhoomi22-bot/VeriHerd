"""Unit/API tests for inspector field checks, JSON-only passports, and consent revocation."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.dialects import postgresql

from app.main import app
from app.repositories import passports as passports_repo
from app.services.passports import filter_passport_snapshot_by_scope
from tests.step4_fakes import Step4Store, wired_step4_app

client = TestClient(app)

_SUMMARY_KEYS = {
    "species",
    "breed",
    "sex",
    "status",
    "death_verification_status",
    "format",
}
_PRIVATE_SNAPSHOT_KEYS = {
    "animal_id",
    "farm_id",
    "rule_version_id",
    "principles",
    "notes",
}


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

        # Farm B can now read passport via active valid consent -> 200 (filtered to summary only)
        store.audit_logs.clear()
        r_shared = client.get(
            f"/api/v1/passports/{passport_id}",
            headers={**kr.auth_header("sub-ob"), "X-Request-ID": "req-m4-shared-1"},
        )
        assert r_shared.status_code == 200
        shared_body = r_shared.json()
        assert set(shared_body.keys()) == {
            "id",
            "passport_code",
            "snapshot_payload",
            "status",
            "generated_at",
            "expires_at",
        }
        for private_key in (
            "animal_id",
            "farm_id",
            "generated_by_user_id",
            "rule_version_id",
            "pdf_file_id",
        ):
            assert private_key not in shared_body
        shared_snapshot = shared_body["snapshot_payload"]
        assert set(shared_snapshot.keys()) == _SUMMARY_KEYS
        assert _PRIVATE_SNAPSHOT_KEYS.isdisjoint(shared_snapshot.keys())

        # Exactly one minimal shared-read audit entry created atomically
        assert len(store.audit_logs) == 1
        audit = store.audit_logs[0]
        assert audit.actor_user_id == owner_b.id
        assert audit.actor_role_snapshot == "consent_recipient"
        assert audit.farm_id == farm_a.id
        assert audit.entity_type == "welfare_passport"
        assert audit.entity_id == passport_id
        assert audit.action == "passport.shared_read"
        assert audit.request_id == "req-m4-shared-1"
        assert audit.old_value is None
        assert audit.new_value == {
            "consent_id": consent_id,
            "shared_scope": {"sections": ["summary"]},
            "access_mode": "shared_consent",
        }

        # Owner A still receives full snapshot and does NOT emit shared_read audit
        store.audit_logs.clear()
        r_owner = client.get(
            f"/api/v1/passports/{passport_id}",
            headers=kr.auth_header("sub-oa"),
        )
        assert r_owner.status_code == 200
        owner_body = r_owner.json()
        assert {
            "animal_id",
            "farm_id",
            "generated_by_user_id",
            "rule_version_id",
            "pdf_file_id",
        } <= set(owner_body.keys())
        assert owner_body["animal_id"] == str(cow.id)
        assert owner_body["farm_id"] == str(farm_a.id)
        assert _PRIVATE_SNAPSHOT_KEYS.issubset(owner_body["snapshot_payload"].keys())
        assert owner_body["snapshot_payload"]["notes"] == "Initial welfare snapshot"
        assert store.audit_logs == []

        # Stored snapshot remains completely intact in store
        stored_passport = store.passports[uuid.UUID(passport_id)]
        assert _PRIVATE_SNAPSHOT_KEYS.issubset(stored_passport.snapshot_payload.keys())
        assert stored_passport.snapshot_payload["notes"] == "Initial welfare snapshot"

        # Owner A revokes consent -> Farm B immediately loses access (404), no audit written
        store.audit_logs.clear()
        r_rev = client.post(
            f"/api/v1/passport-consents/{consent_id}/revoke",
            headers=kr.auth_header("sub-oa"),
            json={"reason": "Sharing window closed"},
        )
        assert r_rev.status_code == 200
        assert r_rev.json()["status"] == "revoked"
        store.audit_logs.clear()
        assert (
            client.get(
                f"/api/v1/passports/{passport_id}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )
        assert store.audit_logs == []


def test_shared_passport_consent_scope_validation_and_fail_closed() -> None:
    store = Step4Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    owner_b = store.make_user(auth_subject="sub-ob")
    outsider = store.make_user(auth_subject="sub-out")
    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    cow = store.make_animal(farm=farm_a, created_by=owner_a)
    cow2 = store.make_animal(farm=farm_a, created_by=owner_a)
    now = datetime.now(timezone.utc)

    with wired_step4_app(store) as kr:
        p1 = client.post(
            f"/api/v1/animals/{cow.id}/passports",
            headers=kr.auth_header("sub-oa"),
            json={"notes": "Private farm A note"},
        ).json()
        p2 = client.post(
            f"/api/v1/animals/{cow2.id}/passports",
            headers=kr.auth_header("sub-oa"),
            json={"notes": "Second animal note"},
        ).json()

        # Invalid/unknown/empty/extra-key shared_scope rejected at grant time -> 422
        bad_scopes = [
            {"sections": []},
            {"sections": ["full"]},
            {"sections": ["summary", "notes"]},
            {"sections": [" summary"]},
            {"sections": ["summary"], "allow_all": True},
            {"other": ["summary"]},
        ]
        for bad_scope in bad_scopes:
            assert (
                client.post(
                    f"/api/v1/passports/{p1['id']}/consents",
                    headers=kr.auth_header("sub-oa"),
                    json={"recipient_farm_id": str(farm_b.id), "shared_scope": bad_scope},
                ).status_code
                == 422
            )

        # Grant valid consent on p1 for owner_b ONLY
        r_c = client.post(
            f"/api/v1/passports/{p1['id']}/consents",
            headers=kr.auth_header("sub-oa"),
            json={
                "recipient_user_id": str(owner_b.id),
                "shared_scope": {"sections": ["summary", "summary"]},
                "expires_at": (now + timedelta(days=2)).isoformat(),
            },
        )
        assert r_c.status_code == 201
        assert r_c.json()["shared_scope"] == {"sections": ["summary"]}
        consent_id = uuid.UUID(r_c.json()["id"])

        # Query parameters cannot expand scope or impersonate owner
        store.audit_logs.clear()
        r_q = client.get(
            f"/api/v1/passports/{p1['id']}?scope=full&sections=notes,principles&farm_id={farm_a.id}",
            headers=kr.auth_header("sub-ob"),
        )
        assert r_q.status_code == 200
        assert set(r_q.json()["snapshot_payload"].keys()) == _SUMMARY_KEYS
        assert len(store.audit_logs) == 1

        # Different recipient cannot use owner_b's consent -> 404, no audit
        store.audit_logs.clear()
        assert (
            client.get(
                f"/api/v1/passports/{p1['id']}",
                headers=kr.auth_header("sub-out"),
            ).status_code
            == 404
        )
        assert store.audit_logs == []

        # Consent for p1 does not grant access to p2 -> 404, no audit
        assert (
            client.get(
                f"/api/v1/passports/{p2['id']}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )
        assert store.audit_logs == []

        # Legacy/corrupted stored scope values fail closed (404, no audit)
        consent = store.consents[consent_id]
        for corrupted in (
            None,
            "summary",
            {},
            {"sections": []},
            {"sections": ["unknown"]},
            {"sections": ["summary", "unknown"]},
            {"sections": ["summary"], "extra": True},
        ):
            consent.shared_scope = corrupted  # type: ignore[assignment]
            assert (
                client.get(
                    f"/api/v1/passports/{p1['id']}",
                    headers=kr.auth_header("sub-ob"),
                ).status_code
                == 404
            )
            assert store.audit_logs == []
        consent.shared_scope = {"sections": ["summary"]}

        # Expired consent denies access -> 404, no audit
        consent.expires_at = now - timedelta(seconds=1)
        assert (
            client.get(
                f"/api/v1/passports/{p1['id']}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )
        assert store.audit_logs == []
        consent.expires_at = now + timedelta(days=2)

        # Superseded/revoked/expired passport denies shared access -> 404, no audit
        stored_p1 = store.passports[uuid.UUID(p1["id"])]
        stored_p1.status = "superseded"
        assert (
            client.get(
                f"/api/v1/passports/{p1['id']}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )
        stored_p1.status = "active"
        stored_p1.expires_at = now - timedelta(seconds=1)
        assert (
            client.get(
                f"/api/v1/passports/{p1['id']}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )
        assert store.audit_logs == []


def test_shared_passport_audit_failure_rolls_back() -> None:
    store = Step4Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    owner_b = store.make_user(auth_subject="sub-ob")
    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")
    cow = store.make_animal(farm=farm_a, created_by=owner_a)

    with wired_step4_app(store) as kr:
        p = client.post(
            f"/api/v1/animals/{cow.id}/passports",
            headers=kr.auth_header("sub-oa"),
            json={"notes": "Sensitive note"},
        ).json()
        client.post(
            f"/api/v1/passports/{p['id']}/consents",
            headers=kr.auth_header("sub-oa"),
            json={"recipient_farm_id": str(farm_b.id)},
        )

        fail_client = TestClient(app, raise_server_exceptions=False)
        with patch(
            "app.services.passports.record_audit_event",
            side_effect=RuntimeError("audit write failed"),
        ):
            r_fail = fail_client.get(
                f"/api/v1/passports/{p['id']}",
                headers=kr.auth_header("sub-ob"),
            )
        assert r_fail.status_code == 500


def test_filter_passport_snapshot_by_scope_and_for_update_sql() -> None:
    original = {
        "animal_id": str(uuid.uuid4()),
        "farm_id": str(uuid.uuid4()),
        "rule_version_id": str(uuid.uuid4()),
        "species": "cattle",
        "breed": "Gir",
        "sex": "female",
        "status": "active",
        "death_verification_status": "not_applicable",
        "format": "json_snapshot_only",
        "notes": "Private",
        "principles": {"calf_care": {"status": "not_recorded"}},
    }
    filtered, scopes = filter_passport_snapshot_by_scope(
        original, {"sections": ["summary", "summary"]}
    )
    assert scopes == ["summary"]
    assert set(filtered.keys()) == _SUMMARY_KEYS
    assert _PRIVATE_SNAPSHOT_KEYS.issubset(original.keys())

    for bad_scope in (None, [], {}, {"sections": []}, {"sections": ["unknown"]}):
        with pytest.raises(ValueError):
            filter_passport_snapshot_by_scope(original, bad_scope)

    sql = str(
        passports_repo._valid_consent_for_actor_stmt(
            passport_id=uuid.uuid4(),
            actor_user_id=uuid.uuid4(),
            actor_farm_ids={uuid.uuid4()},
            now=datetime.now(timezone.utc),
        ).compile(dialect=postgresql.dialect())
    ).upper()
    assert "FOR UPDATE" in sql
    assert "PASSPORT_CONSENTS" in sql
