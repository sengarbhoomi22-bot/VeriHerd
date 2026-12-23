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
