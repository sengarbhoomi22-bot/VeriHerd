"""Security and reliability regression tests for read-only Demo Mode."""

import subprocess
import sys
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import app
from tests.step1_fakes import InMemoryStore, wired_app

client = TestClient(app)

DEMO_SUB = "11111111-2222-4333-8444-555555555555"


def _demo_settings(
    *,
    enabled: bool,
    auth_subject: str = DEMO_SUB,
    email: str = "demo@veriherd.local",
    farm_id: str = "",
    coop_id: str = "",
) -> Settings:
    return Settings(
        _env_file=None,
        DEMO_ENABLED=enabled,
        DEMO_USER_AUTH_SUBJECT=auth_subject,
        DEMO_USER_EMAIL=email,
        DEMO_FARM_ID=farm_id,
        DEMO_COOPERATIVE_ID=coop_id,
    )


def test_demo_immutable_sub_survives_email_change_and_blocks_all_writes() -> None:
    store = InMemoryStore()
    demo_coop = store.make_cooperative(name="Demo Coop", code="DEMO-COOP-001")
    other_coop = store.make_cooperative(name="Other Coop", code="OTHER-COOP-001")
    demo_farm = store.make_farm(name="Demo Farm", cooperative_id=demo_coop.id)
    other_farm = store.make_farm(name="Private Farm", cooperative_id=other_coop.id)

    # Demo user email changed in DB AND erroneously given platform_admin + stray memberships
    demo_user = store.make_user(
        auth_subject=DEMO_SUB,
        full_name="VeriHerd Demo Viewer",
        email="renamed-demo@example.org",
        platform_role="platform_admin",
    )
    normal_user = store.make_user(
        auth_subject="sub-normal-user",
        full_name="Real Farmer",
        email="farmer@example.org",
        platform_role="standard",
    )
    store.make_farm_membership(user=demo_user, farm=demo_farm, role="viewer", status="active")
    store.make_farm_membership(user=demo_user, farm=other_farm, role="owner", status="active")
    store.make_coop_membership(user=demo_user, cooperative=demo_coop, role="coop_viewer", status="active")
    store.make_coop_membership(user=demo_user, cooperative=other_coop, role="coop_admin", status="active")

    cfg = _demo_settings(
        enabled=True,
        auth_subject=DEMO_SUB,
        email="demo@veriherd.local",
        farm_id=str(demo_farm.id),
        coop_id=str(demo_coop.id),
    )

    with (
        wired_app(store) as kr,
        patch("app.core.dependencies.get_settings", return_value=cfg),
        patch("app.services.animals.get_settings", return_value=cfg),
    ):
        demo_headers = kr.auth_header(DEMO_SUB, email="renamed-demo@example.org")
        normal_headers = kr.auth_header("sub-normal-user", email="farmer@example.org")

        # 1. Still identified as demo strictly via immutable `sub`
        me_demo = client.get("/api/v1/auth/me", headers=demo_headers)
        assert me_demo.status_code == 200
        assert me_demo.json()["is_demo"] is True
        # List scoping hides stray non-demo farm & cooperative
        assert [f["farm_id"] for f in me_demo.json()["farm_memberships"]] == [str(demo_farm.id)]
        assert [c["cooperative_id"] for c in me_demo.json()["cooperative_memberships"]] == [str(demo_coop.id)]

        # 2. Normal user remains completely unaffected
        me_normal = client.get("/api/v1/auth/me", headers=normal_headers)
        assert me_normal.status_code == 200
        assert me_normal.json()["is_demo"] is False

        # 3. GET /farms and GET /cooperatives filter strictly to demo scope
        farms_res = client.get("/api/v1/farms", headers=demo_headers)
        assert farms_res.status_code == 200
        assert [f["id"] for f in farms_res.json()["items"]] == [str(demo_farm.id)]

        coops_res = client.get("/api/v1/cooperatives", headers=demo_headers)
        assert coops_res.status_code == 200
        assert [c["id"] for c in coops_res.json()["items"]] == [str(demo_coop.id)]

        # 4. Direct access to non-demo farm/coop returns 404
        assert client.get(f"/api/v1/farms/{demo_farm.id}", headers=demo_headers).status_code == 200
        assert client.get(f"/api/v1/farms/{other_farm.id}", headers=demo_headers).status_code == 404
        assert client.get(f"/api/v1/cooperatives/{demo_coop.id}", headers=demo_headers).status_code == 200
        assert client.get(f"/api/v1/cooperatives/{other_coop.id}", headers=demo_headers).status_code == 404

        # 5. Demo user cannot read farm memberships even if misconfigured as platform_admin
        assert (
            client.get(f"/api/v1/farms/{demo_farm.id}/memberships", headers=demo_headers).status_code
            == 403
        )

        # 6. ALL mutating operations (incl. admin, uploads, storage, AI, Smart Shed) blocked with 403
        write_calls = [
            client.post("/api/v1/farms", headers=demo_headers, json={"name": "Illegal Farm"}),
            client.patch(f"/api/v1/farms/{demo_farm.id}", headers=demo_headers, json={"name": "Hacked"}),
            client.post(
                f"/api/v1/farms/{demo_farm.id}/animals",
                headers=demo_headers,
                json={"species": "cow", "sex": "female"},
            ),
            client.post(
                "/api/v1/cooperatives",
                headers=demo_headers,
                json={"name": "Evil Coop", "code": "EVIL"},
            ),
            client.post("/api/v1/ngo-organizations", headers=demo_headers, json={"name": "Bad NGO"}),
            client.post(
                f"/api/v1/farms/{demo_farm.id}/media",
                headers=demo_headers,
                json={
                    "purpose": "prescription",
                    "original_filename": "x.png",
                    "mime_type": "image/png",
                    "size_bytes": 100,
                },
            ),
            client.post(
                f"/api/v1/animals/{uuid.uuid4()}/ai-summaries",
                headers=demo_headers,
                json={"question_text": "Summarize"},
            ),
            client.post(
                f"/api/v1/smart-shed/videos/upload?farm_id={demo_farm.id}",
                headers=demo_headers,
                files={"file": ("clip.mp4", b"fake", "video/mp4")},
            ),
        ]
        for res in write_calls:
            assert res.status_code == 403, f"Expected 403, got {res.status_code}: {res.text}"
            assert "read-only" in res.json()["detail"].lower()

        # 7. Normal user can still create farms normally
        rf = client.post(
            "/api/v1/farms",
            headers=normal_headers,
            json={"name": "Real Farmer Farm", "housing_type": "loose"},
        )
        assert rf.status_code == 201


def test_demo_provision_blocks_unseeded_by_sub_or_email() -> None:
    store = InMemoryStore()
    cfg = _demo_settings(enabled=True, auth_subject=DEMO_SUB, email="demo@veriherd.local")

    with (
        wired_app(store) as kr,
        patch("app.core.dependencies.get_settings", return_value=cfg),
    ):
        # Unseeded matching sub (different email) -> 403
        assert (
            client.post(
                "/api/v1/auth/provision",
                headers=kr.auth_header(DEMO_SUB, email="other@example.org"),
            ).status_code
            == 403
        )
        # Unseeded matching email (different sub) -> 403
        assert (
            client.post(
                "/api/v1/auth/provision",
                headers=kr.auth_header("99999999-9999-4999-8999-999999999999", email="demo@veriherd.local"),
            ).status_code
            == 403
        )
        assert len(store.users) == 0

        # Already-seeded demo user -> 200 read-only replay
        store.make_user(auth_subject=DEMO_SUB, email="demo@veriherd.local", platform_role="standard")
        r_seeded = client.post(
            "/api/v1/auth/provision",
            headers=kr.auth_header(DEMO_SUB, email="demo@veriherd.local"),
        )
        assert r_seeded.status_code == 200
        assert r_seeded.json()["is_demo"] is True


def test_seed_demo_script_safety_gates() -> None:
    dry = subprocess.run(
        [sys.executable, "scripts/seed_demo.py", "--dry-run"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert dry.returncode == 0
    assert "DRY RUN complete" in dry.stdout

    noconfirm = subprocess.run(
        [sys.executable, "scripts/seed_demo.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert noconfirm.returncode == 2
    assert "--confirm" in noconfirm.stdout

    bad_uuid = subprocess.run(
        [
            sys.executable,
            "scripts/seed_demo.py",
            "--demo-email",
            "demo@veriherd.local",
            "--demo-auth-subject",
            "not-a-uuid",
            "--confirm",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_uuid.returncode == 2
    assert "uuid" in bad_uuid.stdout.lower()


def test_seed_demo_idempotency_and_schema_fk_integrity() -> None:
    from scripts.seed_demo import seed_demo_data

    class _MiniDb:
        def __init__(self) -> None:
            self.rows: dict[tuple[type, uuid.UUID], object] = {}

        def get(self, model, obj_id):
            return self.rows.get((model, obj_id))

        def query(self, model):
            rows = [v for (m, _), v in self.rows.items() if m is model]

            class _Q:
                def filter(self, expr):
                    self._expr = str(expr)
                    return self

                def one_or_none(self):
                    return next(
                        (r for r in rows if getattr(r, "auth_subject", None) == DEMO_SUB),
                        None,
                    )

                def all(self):
                    return list(rows)

            return _Q()

        def add(self, obj) -> None:
            # Verify every NOT NULL column without default is explicitly set
            for col in obj.__table__.columns:
                if (
                    not col.nullable
                    and col.server_default is None
                    and col.default is None
                    and not col.primary_key
                ):
                    assert getattr(obj, col.name) is not None, (
                        f"{type(obj).__name__}.{col.name} must not be None"
                    )
            self.rows[(type(obj), obj.id)] = obj

        def flush(self) -> None:
            pass

    db = _MiniDb()
    first = seed_demo_data(db, demo_email="demo@veriherd.local", demo_auth_subject=DEMO_SUB)
    total_first = len(db.rows)
    assert first["animals"] == 8
    assert first["welfare_tiers"] == 3
    assert first["calves"] == 3
    assert first["milk_batches"] == 1
    assert first["ai_summaries"] == 1

    # Second run inserts zero duplicates
    second = seed_demo_data(db, demo_email="demo@veriherd.local", demo_auth_subject=DEMO_SUB)
    assert second == {}
    assert len(db.rows) == total_first


def test_seed_demo_refuses_privileged_or_non_demo_user() -> None:
    from app.models.identity import FarmMembership, User
    from scripts.seed_demo import seed_demo_data

    class _ConflictDb:
        def __init__(self, existing_user, existing_mems=None) -> None:
            self.existing_user = existing_user
            self.existing_mems = existing_mems or []
            self.rows = {}

        def get(self, model, obj_id):
            return self.rows.get((model, obj_id))

        def query(self, model):
            user = self.existing_user
            mems = self.existing_mems

            class _Q:
                def filter(self, *_args):
                    return self

                def one_or_none(self):
                    return user if model is User else None

                def all(self):
                    return mems if model is FarmMembership else []

            return _Q()

        def add(self, obj) -> None:
            self.rows[(type(obj), obj.id)] = obj

        def flush(self) -> None:
            pass

    admin_user = User(
        id=uuid.uuid4(),
        auth_subject=DEMO_SUB,
        full_name="Real Admin",
        email="demo@veriherd.local",
        platform_role="platform_admin",
        is_active=True,
    )
    with pytest.raises(RuntimeError, match="privileged"):
        seed_demo_data(
            _ConflictDb(admin_user),
            demo_email="demo@veriherd.local",
            demo_auth_subject=DEMO_SUB,
        )

    other_member_user = User(
        id=uuid.uuid4(),
        auth_subject=DEMO_SUB,
        full_name="Real Farmer",
        email="demo@veriherd.local",
        platform_role="standard",
        is_active=True,
    )
    stray_mem = FarmMembership(
        id=uuid.uuid4(),
        user_id=other_member_user.id,
        farm_id=uuid.uuid4(),
        membership_role="owner",
        status="active",
    )
    with pytest.raises(RuntimeError, match="non-demo farms"):
        seed_demo_data(
            _ConflictDb(other_member_user, existing_mems=[stray_mem]),
            demo_email="demo@veriherd.local",
            demo_auth_subject=DEMO_SUB,
        )
