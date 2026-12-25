"""API unit tests for M2 Step 3 & Step 4 (user resolution and `/api/v1/auth/me`).

Uses `InMemoryStore` test doubles (no live PostgreSQL server in sandbox).
"""

from fastapi.testclient import TestClient

from app.main import app
from tests.step1_fakes import InMemoryStore, wired_app

client = TestClient(app)


def test_health_endpoint_remains_public() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_auth_me_rejects_missing_invalid_and_expired_tokens() -> None:
    store = InMemoryStore()
    store.make_user(auth_subject="sub-active", email="a@example.org")

    with wired_app(store) as keyring:
        # Missing bearer token
        r_missing = client.get("/api/v1/auth/me")
        assert r_missing.status_code == 401
        assert r_missing.headers.get("www-authenticate") == "Bearer"

        # Invalid JWT (HS256 disallowed)
        r_invalid = client.get(
            "/api/v1/auth/me",
            headers=keyring.auth_header("sub-active", alg="HS256"),
        )
        assert r_invalid.status_code == 401
        assert r_invalid.headers.get("www-authenticate") == "Bearer"

        # Expired JWT
        r_expired = client.get(
            "/api/v1/auth/me",
            headers=keyring.auth_header("sub-active", expired=True),
        )
        assert r_expired.status_code == 401
        assert r_expired.headers.get("www-authenticate") == "Bearer"


def test_auth_me_rejects_unregistered_and_inactive_users() -> None:
    store = InMemoryStore()
    store.make_user(auth_subject="sub-inactive", is_active=False)

    with wired_app(store) as keyring:
        r_unreg = client.get(
            "/api/v1/auth/me",
            headers=keyring.auth_header("sub-unknown"),
        )
        assert r_unreg.status_code == 401

        r_inactive = client.get(
            "/api/v1/auth/me",
            headers=keyring.auth_header("sub-inactive"),
        )
        assert r_inactive.status_code == 401


def test_auth_me_returns_safe_profile_and_active_memberships_only() -> None:
    store = InMemoryStore()
    user = store.make_user(
        auth_subject="sub-farmer-1",
        full_name="Asha Patil",
        email="asha@example.org",
        phone="+919800000001",
        language_pref="mr",
    )
    coop_active = store.make_cooperative(name="Active Co-op", code="ACT-1")
    coop_inactive = store.make_cooperative(name="Old Co-op", code="OLD-1", is_active=False)
    farm_active = store.make_farm(name="Active Farm", cooperative_id=coop_active.id)
    farm_revoked = store.make_farm(name="Revoked Farm")
    farm_inactive = store.make_farm(name="Closed Farm", is_active=False)

    store.make_farm_membership(user=user, farm=farm_active, role="owner", status="active")
    store.make_farm_membership(user=user, farm=farm_revoked, role="farmer", status="revoked")
    store.make_farm_membership(user=user, farm=farm_inactive, role="owner", status="active")
    store.make_coop_membership(
        user=user, cooperative=coop_active, role="coop_viewer", status="active"
    )
    store.make_coop_membership(
        user=user, cooperative=coop_inactive, role="coop_admin", status="active"
    )

    with wired_app(store) as keyring:
        response = client.get(
            "/api/v1/auth/me",
            headers=keyring.auth_header("sub-farmer-1"),
        )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(user.id)
    assert body["full_name"] == "Asha Patil"
    assert body["email"] == "asha@example.org"
    assert body["platform_role"] == "standard"
    assert body["language_pref"] == "mr"
    assert body["is_active"] is True

    # Sensitive/internal auth fields must never leak.
    assert "auth_subject" not in body
    assert "password" not in body
    assert "password_hash" not in body
    assert "sub-farmer-1" not in response.text

    assert len(body["farm_memberships"]) == 1
    assert body["farm_memberships"][0]["farm_id"] == str(farm_active.id)
    assert body["farm_memberships"][0]["membership_role"] == "owner"

    assert len(body["cooperative_memberships"]) == 1
    assert body["cooperative_memberships"][0]["cooperative_id"] == str(coop_active.id)


def test_provision_rejects_missing_invalid_and_expired_tokens() -> None:
    store = InMemoryStore()
    with wired_app(store) as keyring:
        assert client.post("/api/v1/auth/provision").status_code == 401
        assert (
            client.post(
                "/api/v1/auth/provision",
                headers=keyring.auth_header("sub-new", alg="HS256"),
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/v1/auth/provision",
                headers=keyring.auth_header("sub-new", expired=True),
            ).status_code
            == 401
        )
    assert len(store.users) == 0


def test_provision_creates_standard_user_idempotently_with_audit_log() -> None:
    store = InMemoryStore()
    with wired_app(store) as keyring:
        headers = keyring.auth_header(
            "sub-new-farmer",
            email="NewFarmer@Example.ORG",
            user_metadata={"full_name": "JWT Name"},
        )
        # /auth/me remains 401 before explicit provisioning
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

        r1 = client.post(
            "/api/v1/auth/provision",
            headers=headers,
            json={"full_name": "  Asha Deshmukh  ", "language_pref": "hi"},
        )
        assert r1.status_code == 201
        b1 = r1.json()
        assert b1["full_name"] == "Asha Deshmukh"
        assert b1["email"] == "newfarmer@example.org"
        assert b1["platform_role"] == "standard"
        assert b1["language_pref"] == "hi"
        assert b1["is_active"] is True
        assert b1["farm_memberships"] == []
        assert b1["cooperative_memberships"] == []
        assert "auth_subject" not in b1
        assert "sub-new-farmer" not in r1.text

        # Second call is strictly idempotent: returns 200 and does not mutate
        r2 = client.post(
            "/api/v1/auth/provision",
            headers=headers,
            json={"full_name": "Different Name", "language_pref": "mr"},
        )
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["id"] == b1["id"]
        assert b2["full_name"] == "Asha Deshmukh"
        assert b2["language_pref"] == "hi"

        # Now /auth/me succeeds
        r_me = client.get("/api/v1/auth/me", headers=headers)
        assert r_me.status_code == 200
        assert r_me.json()["id"] == b1["id"]

    assert len(store.users) == 1
    assert len(store.farm_memberships) == 0
    assert len(store.cooperative_memberships) == 0
    assert len(store.audit_logs) == 1
    assert store.audit_logs[0].entity_type == "user"
    assert store.audit_logs[0].action == "provision"
    assert "auth_subject" not in (store.audit_logs[0].new_value or {})
    assert "sub-new-farmer" not in str(store.audit_logs[0].new_value)


def test_provision_uses_jwt_full_name_fallback_and_email_prefix() -> None:
    store = InMemoryStore()
    with wired_app(store) as keyring:
        r1 = client.post(
            "/api/v1/auth/provision",
            headers=keyring.auth_header(
                "sub-meta",
                email="meta@example.org",
                user_metadata={"full_name": "Meera Kulkarni", "platform_role": "platform_admin"},
            ),
        )
        assert r1.status_code == 201
        assert r1.json()["full_name"] == "Meera Kulkarni"
        # Never trust user_metadata for roles
        assert r1.json()["platform_role"] == "standard"

        r2 = client.post(
            "/api/v1/auth/provision",
            headers=keyring.auth_header("sub-prefix", email="ramesh.patel@example.org"),
        )
        assert r2.status_code == 201
        assert r2.json()["full_name"] == "ramesh.patel"

        r3 = client.post(
            "/api/v1/auth/provision",
            headers=keyring.auth_header("sub-bare"),
        )
        assert r3.status_code == 201
        assert r3.json()["full_name"] == "VeriHerd User"


def test_provision_blocks_inactive_and_email_collision_and_mass_assignment() -> None:
    store = InMemoryStore()
    store.make_user(auth_subject="sub-inactive", email="inactive@example.org", is_active=False)
    store.make_user(auth_subject="sub-existing", email="Taken@Example.org", is_active=True)

    with wired_app(store) as keyring:
        # Inactive user must fail closed and never be reactivated
        r_inactive = client.post(
            "/api/v1/auth/provision",
            headers=keyring.auth_header("sub-inactive", email="inactive@example.org"),
        )
        assert r_inactive.status_code == 401
        assert r_inactive.headers.get("www-authenticate") == "Bearer"
        assert next(u for u in store.users.values() if u.auth_subject == "sub-inactive").is_active is False

        # Different auth_subject with same email (case-insensitive) -> 409 Conflict
        r_conflict = client.post(
            "/api/v1/auth/provision",
            headers=keyring.auth_header("sub-attacker", email="taken@example.org"),
        )
        assert r_conflict.status_code == 409
        assert len(store.users) == 2

        # Mass assignment fields must be rejected (extra="forbid")
        r_spoof = client.post(
            "/api/v1/auth/provision",
            headers=keyring.auth_header("sub-spoof", email="spoof@example.org"),
            json={"full_name": "Spoofer", "platform_role": "platform_admin"},
        )
        assert r_spoof.status_code == 422
        assert len(store.users) == 2


def test_provision_rolls_back_on_audit_failure() -> None:
    store = InMemoryStore()
    store.fail_on_audit_add = True
    with wired_app(store) as keyring:
        import pytest

        with pytest.raises(RuntimeError, match="Simulated audit write failure"):
            client.post(
                "/api/v1/auth/provision",
                headers=keyring.auth_header("sub-rollback", email="rb@example.org"),
            )
    assert len(store.users) == 0
    assert len(store.audit_logs) == 0


def test_provision_concurrent_integrity_error_races_and_validation() -> None:
    """Handle DB IntegrityError races safely (200 replay, 401 inactive, 409 email)."""
    from unittest.mock import patch
    from sqlalchemy.exc import IntegrityError
    from app.repositories import identity as identity_repo
    from app.schemas.auth import UserProvisionRequest
    from app.services import auth as auth_service
    from app.services.exceptions import ConflictError, ServiceError
    from tests.step1_fakes import FakeSession, TEST_AUDIENCE, TEST_ISSUER
    from app.core.security import TokenClaims
    import pytest

    # 1. Race on same auth_subject where winner inserted an active user -> 200 replay
    store = InMemoryStore()
    winner = store.make_user(auth_subject="sub-race-ok", email="race@example.org", full_name="Winner")
    claims = TokenClaims(
        sub="sub-race-ok", iss=TEST_ISSUER, aud=TEST_AUDIENCE, exp=9999999999, email="race@example.org"
    )
    calls = {"n": 0}

    def _get_sub_race(db, sub):
        calls["n"] += 1
        return None if calls["n"] == 1 else winner

    class _RaceSession(FakeSession):
        def flush(self):
            raise IntegrityError("dup", None, Exception("uq_users_auth_subject"))

    with (
        patch.object(identity_repo, "get_user_by_auth_subject", side_effect=_get_sub_race),
        patch.object(identity_repo, "get_user_by_email_ci", return_value=None),
    ):
        user, created = auth_service.provision_user_from_claims(
            _RaceSession(store), claims=claims, payload=None, request_id="req-race-1"
        )
    assert created is False
    assert user.id == winner.id

    # 2. Race on same auth_subject where winner row is inactive -> fail closed 401
    inactive_winner = store.make_user(
        auth_subject="sub-race-inactive", email="ri@example.org", is_active=False
    )
    claims_inact = TokenClaims(
        sub="sub-race-inactive", iss=TEST_ISSUER, aud=TEST_AUDIENCE, exp=9999999999, email="ri@example.org"
    )
    calls2 = {"n": 0}

    def _get_sub_inact(db, sub):
        calls2["n"] += 1
        return None if calls2["n"] == 1 else inactive_winner

    with (
        patch.object(identity_repo, "get_user_by_auth_subject", side_effect=_get_sub_inact),
        patch.object(identity_repo, "get_user_by_email_ci", return_value=None),
    ):
        with pytest.raises(ServiceError) as exc_inact:
            auth_service.provision_user_from_claims(
                _RaceSession(store), claims=claims_inact, payload=None, request_id="req-race-2"
            )
    assert exc_inact.value.status_code == 401

    # 3. Race on email collision with a DIFFERENT auth_subject -> 409 Conflict
    claims_col = TokenClaims(
        sub="sub-race-col", iss=TEST_ISSUER, aud=TEST_AUDIENCE, exp=9999999999, email="col@example.org"
    )
    with (
        patch.object(identity_repo, "get_user_by_auth_subject", return_value=None),
        patch.object(identity_repo, "get_user_by_email_ci", return_value=None),
    ):
        with pytest.raises(ConflictError):
            auth_service.provision_user_from_claims(
                _RaceSession(store),
                claims=claims_col,
                payload=UserProvisionRequest(full_name="   "),
                request_id="req-race-3",
            )


def test_provisioned_user_farm_isolation_and_explicit_first_farm_ownership() -> None:
    """Provisioned user gets zero access to existing farms and owns only what they create."""
    store = InMemoryStore()
    existing_owner = store.make_user(auth_subject="sub-owner-a", email="ownera@example.org")
    farm_a = store.make_farm(name="Farm A")
    store.make_farm_membership(user=existing_owner, farm=farm_a, role="owner", status="active")

    with wired_app(store) as keyring:
        new_headers = keyring.auth_header("sub-new-b", email="newb@example.org")
        rp = client.post(
            "/api/v1/auth/provision",
            headers=new_headers,
            json={"full_name": "   ", "language_pref": "en"},
        )
        assert rp.status_code == 201
        assert rp.json()["full_name"] == "newb"
        assert rp.json()["farm_memberships"] == []

        # Invalid language_pref rejected
        assert (
            client.post(
                "/api/v1/auth/provision",
                headers=keyring.auth_header("sub-bad-lang", email="bl@example.org"),
                json={"language_pref": "xx"},
            ).status_code
            == 422
        )

        # Strictly isolated from Farm A (404 anti-enumeration)
        assert client.get("/api/v1/farms", headers=new_headers).json()["items"] == []
        assert client.get(f"/api/v1/farms/{farm_a.id}", headers=new_headers).status_code == 404
        assert (
            client.get(f"/api/v1/farms/{farm_a.id}/memberships", headers=new_headers).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/memberships",
                headers=new_headers,
                json={"user_id": rp.json()["id"], "membership_role": "owner"},
            ).status_code
            == 404
        )

        # Explicit independent farm creation grants ownership on Farm B ONLY
        rf = client.post(
            "/api/v1/farms",
            headers=new_headers,
            json={"name": "Farm B", "housing_type": "loose"},
        )
        assert rf.status_code == 201
        farm_b_id = rf.json()["id"]
        assert client.get(f"/api/v1/farms/{farm_b_id}", headers=new_headers).status_code == 200
        assert client.get(f"/api/v1/farms/{farm_a.id}", headers=new_headers).status_code == 404

        # Owner A cannot see Farm B either
        owner_a_headers = keyring.auth_header("sub-owner-a", email="ownera@example.org")
        assert client.get(f"/api/v1/farms/{farm_b_id}", headers=owner_a_headers).status_code == 404
