"""Fake-session API tests for M10 Idempotency-Key behaviour.

Covers replay, mismatch 409s, invalid keys, expiry takeover, side-effect
counts, and replay-time authorization rechecks for the three opted-in
endpoints. These doubles cannot simulate PostgreSQL row-lock concurrency —
see `test_idempotency_postgres.py` for that coverage.
"""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from tests.step2_fakes import Step2Store, wired_step2_app
from tests.step3_fakes import Step3Store, wired_step3_app
from tests.step4_fakes import Step4Store, wired_step4_app

client = TestClient(app)

_KEY = "5d35e58b-8ef3-4b8c-9e2e-5e0d6f18e410"


def _headers(kr, sub: str, key: str | None = _KEY) -> dict[str, str]:
    h = dict(kr.auth_header(sub))
    if key is not None:
        h["Idempotency-Key"] = key
    return h


def _stable(body: dict) -> dict:
    """Drop fake-session refresh artifacts (`updated_at` is bumped by the
    in-memory `db.refresh()`; real PostgreSQL refresh reloads identical
    values, so stored and fresh responses match exactly there)."""
    return {k: v for k, v in body.items() if k != "updated_at"}


def _stored_body(store, actor) -> dict:
    rec = next(
        k for k in store.idempotency_keys.values() if k.actor_user_id == actor.id
    )
    return rec.response_body


def test_reproductive_event_idempotency_lifecycle() -> None:
    store = Step2Store()
    owner = store.make_user(auth_subject="sub-o")
    owner2 = store.make_user(auth_subject="sub-o2")
    farm = store.make_farm(name="Farm A")
    m1 = store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=owner2, farm=farm, role="owner")
    cow = store.make_animal(
        farm=farm, created_by=owner, sex="female", dob=None
    )
    cow2 = store.make_animal(
        farm=farm, created_by=owner, sex="female", dob=None
    )
    occurred = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    body = {"event_type": "calving", "occurred_at": occurred}
    url = f"/api/v1/animals/{cow.id}/reproductive-events"

    with wired_step2_app(store) as kr:
        # Invalid keys -> 422
        for bad in ("", "   ", "k" * 201):
            r = client.post(
                url,
                headers=_headers(kr, "sub-o", bad),
                json=body,
            )
            assert r.status_code == 422, bad

        # First request -> 201
        r1 = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r1.status_code == 201
        event_id = r1.json()["id"]
        assert len(store.events) == 1
        audits_after_first = len(store.audit_logs)

        # Exact replay -> identical status/body, no new side effects
        r2 = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r2.status_code == 201
        assert r2.json() == _stored_body(store, owner)
        assert _stable(r2.json()) == _stable(r1.json())
        assert len(store.events) == 1
        assert len(store.audit_logs) == audits_after_first
        assert len(store.idempotency_keys) == 1

        # Same key, different body -> 409
        r_diff = client.post(
            url,
            headers=_headers(kr, "sub-o"),
            json={"event_type": "service_ai", "occurred_at": occurred},
        )
        assert r_diff.status_code == 409

        # Same key, different concrete path -> 409
        r_path = client.post(
            f"/api/v1/animals/{cow2.id}/reproductive-events",
            headers=_headers(kr, "sub-o"),
            json=body,
        )
        assert r_path.status_code == 409

        # Different actor, same key -> independent request
        r_actor = client.post(url, headers=_headers(kr, "sub-o2"), json=body)
        assert r_actor.status_code == 201
        assert r_actor.json()["id"] != event_id
        assert len(store.events) == 2

        # Role downgrade -> replay denied, stored body not disclosed.
        # NB: fake commit() deep-copies the store, so re-fetch the row first.
        m1 = store.farm_memberships[m1.id]
        m1.membership_role = "viewer"
        r_denied = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r_denied.status_code == 403
        assert r_denied.json() != r1.json()

        # Membership suspension -> replay denied
        m1 = store.farm_memberships[m1.id]
        m1.membership_role = "owner"
        m1.status = "suspended"
        r_susp = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r_susp.status_code == 404
        m1 = store.farm_memberships[m1.id]
        m1.status = "active"

        # Expired key may be reused -> fresh mutation executes
        rec_owner = next(
            k
            for k in store.idempotency_keys.values()
            if k.actor_user_id == owner.id
        )
        rec_owner.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        r_reuse = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r_reuse.status_code == 201
        assert r_reuse.json()["id"] != event_id
        assert len(store.events) == 3


def test_followup_idempotency_lifecycle() -> None:
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    vet = store.make_user(auth_subject="sub-vet")
    farm = store.make_farm(name="Farm A")
    m1 = store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")
    cow = store.make_animal(farm=farm, created_by=owner)
    now = datetime.now(timezone.utc)
    event = store.make_event(
        animal=cow, farm=farm, created_by=owner, occurred_at=now - timedelta(days=10)
    )

    with wired_step3_app(store) as kr:
        r_case = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-o"),
            json={
                "opened_at": (now - timedelta(days=5)).isoformat(),
                "due_date": (now.date() + timedelta(days=5)).isoformat(),
                "assigned_vet_id": str(vet.id),
            },
        )
        assert r_case.status_code == 201
        case_id = r_case.json()["id"]

        url = f"/api/v1/recovery-cases/{case_id}/followups"
        body = {
            "due_at": (now + timedelta(days=1)).isoformat(),
            "notes": "Recheck",
            "reminder_recipient_user_id": str(vet.id),
        }

        r1 = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r1.status_code == 201
        assert len(store.followups) == 1
        assert len(store.reminder_jobs) == 1
        audits_after = len(store.audit_logs)

        # Replay: identical response, no new followup/reminder/audit
        r2 = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r2.status_code == 201
        assert r2.json() == _stored_body(store, owner)
        assert _stable(r2.json()) == _stable(r1.json())
        assert len(store.followups) == 1
        assert len(store.reminder_jobs) == 1
        assert len(store.audit_logs) == audits_after

        # Different body under same key -> 409
        r_diff = client.post(
            url,
            headers=_headers(kr, "sub-o"),
            json={"due_at": (now + timedelta(days=2)).isoformat()},
        )
        assert r_diff.status_code == 409

        # Suspended membership -> replay denied before stored body returned
        m1 = store.farm_memberships[m1.id]
        m1.status = "suspended"
        r_denied = client.post(url, headers=_headers(kr, "sub-o"), json=body)
        assert r_denied.status_code == 404
        assert r_denied.json() != r1.json()


def test_field_check_idempotency_lifecycle() -> None:
    store = Step4Store()
    owner = store.make_user(auth_subject="sub-o")
    inspector = store.make_user(auth_subject="sub-insp")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    m_insp = store.make_farm_membership(user=inspector, farm=farm, role="inspector")

    now = datetime.now(timezone.utc)
    url = f"/api/v1/farms/{farm.id}/field-checks"
    body = {
        "check_type": "routine_audit",
        "checked_at": (now - timedelta(hours=1)).isoformat(),
        "findings": "Records checked",
        "outcome_status": "verified",
    }

    with wired_step4_app(store) as kr:
        # Key possession does not bypass endpoint role gate
        r_owner = client.post(
            url, headers=_headers(kr, "sub-o"), json=body
        )
        assert r_owner.status_code == 403

        r1 = client.post(url, headers=_headers(kr, "sub-insp"), json=body)
        assert r1.status_code == 201
        assert len(store.field_checks) == 1
        audits_after = len(store.audit_logs)

        r2 = client.post(url, headers=_headers(kr, "sub-insp"), json=body)
        assert r2.status_code == 201
        assert r2.json() == _stored_body(store, inspector)
        assert _stable(r2.json()) == _stable(r1.json())
        assert len(store.field_checks) == 1
        assert len(store.audit_logs) == audits_after

        r_diff = client.post(
            url,
            headers=_headers(kr, "sub-insp"),
            json={**body, "findings": "Different findings"},
        )
        assert r_diff.status_code == 409

        # Revoked inspector membership -> replay denied
        m_insp = store.farm_memberships[m_insp.id]
        m_insp.status = "revoked"
        r_denied = client.post(url, headers=_headers(kr, "sub-insp"), json=body)
        assert r_denied.status_code in (403, 404)
        assert r_denied.json() != r1.json()
