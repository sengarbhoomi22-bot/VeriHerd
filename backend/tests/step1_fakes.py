"""Shared in-memory test doubles for Step 1 unit/API tests.

IMPORTANT: These doubles exercise FastAPI routing, Pydantic validation, ES256
JWT verification, RBAC/tenant isolation logic, service transactions, and audit
logging WITHOUT a live PostgreSQL server. Live PostgreSQL integration tests
(checking SQL constraints, partial indexes, and Alembic migrations) must be run
separately once `DATABASE_URL` is configured.
"""

from contextlib import ExitStack, contextmanager
import copy
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch
import uuid

from cryptography.hazmat.primitives.asymmetric import ec
import jwt
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.dependencies import get_db
from app.core.security import verify_access_token
from app.main import app
from app.models.audit import AuditLog
from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)
from app.repositories import audit as audit_repo
from app.repositories import identity as identity_repo

TEST_SUPABASE_URL = "https://example-project.supabase.co"
TEST_ISSUER = f"{TEST_SUPABASE_URL}/auth/v1"
TEST_AUDIENCE = "authenticated"
TEST_KID = "step1-test-key"


class InMemoryStore:
    """Transactional in-memory backing store mirroring the 6 M1 tables."""

    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.cooperatives: dict[uuid.UUID, Cooperative] = {}
        self.farms: dict[uuid.UUID, Farm] = {}
        self.farm_memberships: dict[uuid.UUID, FarmMembership] = {}
        self.cooperative_memberships: dict[uuid.UUID, CooperativeMembership] = {}
        self.audit_logs: list[AuditLog] = []
        self.op_log: list[tuple[str, uuid.UUID]] = []
        self.fail_on_audit_add = False

    def snapshot(self) -> dict[str, Any]:
        return {
            "users": copy.deepcopy(self.users),
            "cooperatives": copy.deepcopy(self.cooperatives),
            "farms": copy.deepcopy(self.farms),
            "farm_memberships": copy.deepcopy(self.farm_memberships),
            "cooperative_memberships": copy.deepcopy(self.cooperative_memberships),
            "audit_logs": copy.deepcopy(self.audit_logs),
        }

    def restore(self, snap: dict[str, Any]) -> None:
        self.users = snap["users"]
        self.cooperatives = snap["cooperatives"]
        self.farms = snap["farms"]
        self.farm_memberships = snap["farm_memberships"]
        self.cooperative_memberships = snap["cooperative_memberships"]
        self.audit_logs = snap["audit_logs"]

    def make_user(
        self,
        *,
        auth_subject: str,
        full_name: str = "Test User",
        email: str | None = None,
        phone: str | None = None,
        platform_role: str = "standard",
        language_pref: str = "en",
        is_active: bool = True,
    ) -> User:
        now = datetime.now(timezone.utc)
        user = User(
            id=uuid.uuid4(),
            auth_subject=auth_subject,
            full_name=full_name,
            email=email,
            phone=phone,
            platform_role=platform_role,
            language_pref=language_pref,
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        self.users[user.id] = user
        return user

    def make_cooperative(
        self,
        *,
        name: str = "Sahyadri Co-op",
        code: str = "COOP-001",
        region: str | None = "Pune",
        is_active: bool = True,
    ) -> Cooperative:
        now = datetime.now(timezone.utc)
        coop = Cooperative(
            id=uuid.uuid4(),
            name=name,
            code=code,
            region=region,
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        self.cooperatives[coop.id] = coop
        return coop

    def make_farm(
        self,
        *,
        name: str = "Green Pasture Farm",
        cooperative_id: uuid.UUID | None = None,
        region: str | None = "Satara",
        housing_type: str = "tied",
        is_active: bool = True,
    ) -> Farm:
        now = datetime.now(timezone.utc)
        farm = Farm(
            id=uuid.uuid4(),
            cooperative_id=cooperative_id,
            name=name,
            region=region,
            address_text="Village Road 1",
            housing_type=housing_type,
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        self.farms[farm.id] = farm
        return farm

    def make_farm_membership(
        self,
        *,
        user: User,
        farm: Farm,
        role: str,
        status: str = "active",
        granted_by: User | None = None,
    ) -> FarmMembership:
        now = datetime.now(timezone.utc)
        m = FarmMembership(
            id=uuid.uuid4(),
            user_id=user.id,
            farm_id=farm.id,
            membership_role=role,
            status=status,
            granted_by_user_id=granted_by.id if granted_by else user.id,
            created_at=now,
            updated_at=now,
        )
        self.farm_memberships[m.id] = m
        return m

    def make_coop_membership(
        self,
        *,
        user: User,
        cooperative: Cooperative,
        role: str,
        status: str = "active",
        granted_by: User | None = None,
    ) -> CooperativeMembership:
        now = datetime.now(timezone.utc)
        m = CooperativeMembership(
            id=uuid.uuid4(),
            user_id=user.id,
            cooperative_id=cooperative.id,
            membership_role=role,
            status=status,
            granted_by_user_id=granted_by.id if granted_by else user.id,
            created_at=now,
            updated_at=now,
        )
        self.cooperative_memberships[m.id] = m
        return m


class FakeSession:
    """Minimal session double with true snapshot-based rollback semantics."""

    def __init__(self, store: InMemoryStore) -> None:
        self.store = store
        self._pending: list[Any] = []
        self._tx_snapshot: dict[str, Any] = store.snapshot()
        self.committed = False
        self.rolled_back = False

    def add(self, obj: Any) -> None:
        self._pending.append(obj)

    def flush(self) -> None:
        now = datetime.now(timezone.utc)
        for obj in list(self._pending):
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()
            if isinstance(obj, User):
                for existing in self.store.users.values():
                    if existing.id == obj.id:
                        continue
                    if existing.auth_subject == obj.auth_subject:
                        raise IntegrityError("duplicate auth_subject", None, Exception("uq_users_auth_subject"))
                    if (
                        obj.email is not None
                        and existing.email is not None
                        and existing.email.lower() == obj.email.lower()
                    ):
                        raise IntegrityError("duplicate email", None, Exception("uq_users_email_lower_not_null"))
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.users[obj.id] = obj
            elif isinstance(obj, Farm):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.farms[obj.id] = obj
            elif isinstance(obj, FarmMembership):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.farm_memberships[obj.id] = obj
            elif isinstance(obj, Cooperative):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.cooperatives[obj.id] = obj
            elif isinstance(obj, CooperativeMembership):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.cooperative_memberships[obj.id] = obj
            elif isinstance(obj, AuditLog):
                obj.occurred_at = obj.occurred_at or now
                self.store.audit_logs.append(obj)
        self._pending.clear()

    def commit(self) -> None:
        self.flush()
        self.committed = True
        self._tx_snapshot = self.store.snapshot()

    def rollback(self) -> None:
        self._pending.clear()
        self.store.restore(self._tx_snapshot)
        self.rolled_back = True

    def refresh(self, obj: Any) -> None:
        now = datetime.now(timezone.utc)
        if hasattr(obj, "updated_at"):
            obj.updated_at = now

    def close(self) -> None:
        pass


class _KeyRing:
    def __init__(self) -> None:
        self.private_key = ec.generate_private_key(ec.SECP256R1())
        self.public_key = self.private_key.public_key()
        self.settings = Settings(
            _env_file=None,
            SUPABASE_URL=TEST_SUPABASE_URL,
            SUPABASE_JWT_AUDIENCE=TEST_AUDIENCE,
        )

    def sign(
        self,
        sub: str,
        *,
        expired: bool = False,
        alg: str = "ES256",
        email: str | None = None,
        user_metadata: dict[str, Any] | None = None,
    ) -> str:
        now = datetime.now(timezone.utc)
        if expired:
            iat = now - timedelta(minutes=20)
            exp = now - timedelta(minutes=5)
        else:
            iat = now
            exp = now + timedelta(minutes=15)
        payload: dict[str, Any] = {
            "sub": sub,
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "iat": int(iat.timestamp()),
            "exp": int(exp.timestamp()),
            "role": "authenticated",
        }
        if email is not None:
            payload["email"] = email
        if user_metadata is not None:
            payload["user_metadata"] = user_metadata
        key: Any = self.private_key if alg == "ES256" else "fake-hs256-secret-32-bytes-long!"
        return jwt.encode(payload, key, algorithm=alg, headers={"kid": TEST_KID})

    def auth_header(
        self,
        sub: str,
        *,
        expired: bool = False,
        alg: str = "ES256",
        email: str | None = None,
        user_metadata: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.sign(sub, expired=expired, alg=alg, email=email, user_metadata=user_metadata)}"
        }

    def fake_jwk_client(self) -> Any:
        pub = self.public_key

        class _Client:
            jwk_set_cache = None

            def get_signing_keys(self, refresh: bool = False) -> list[Any]:
                from types import SimpleNamespace

                return [SimpleNamespace(key=pub, key_id=TEST_KID)]

            @staticmethod
            def match_kid(signing_keys: list[Any], kid: str) -> Any:
                for k in signing_keys:
                    if k.key_id == kid:
                        return k
                return None

        return _Client()


@contextmanager
def wired_app(store: InMemoryStore):
    """Yield `(keyring, store)` with `get_db`, JWT key client, and repos wired in-memory."""
    keyring = _KeyRing()
    fake_client = keyring.fake_jwk_client()

    def _override_db():
        session = FakeSession(store)
        try:
            yield session
        finally:
            session.close()

    def _verify(token: str, settings: Settings | None = None, jwk_client: Any = None):
        return verify_access_token(
            token,
            settings=keyring.settings,
            jwk_client=fake_client,
        )

    def _add_audit_log(db: FakeSession, entry: AuditLog) -> AuditLog:
        if store.fail_on_audit_add:
            raise RuntimeError("Simulated audit write failure")
        db.add(entry)
        return entry

    app.dependency_overrides[get_db] = _override_db
    try:
        patches = [
            patch("app.core.dependencies.verify_access_token", side_effect=_verify),
            patch.object(
                identity_repo,
                "get_user_by_auth_subject",
                side_effect=lambda db, sub: next(
                    (u for u in store.users.values() if u.auth_subject == sub), None
                ),
            ),
            patch.object(
                identity_repo,
                "get_user_by_email_ci",
                side_effect=lambda db, email: next(
                    (
                        u
                        for u in store.users.values()
                        if u.email is not None and u.email.lower() == email.strip().lower()
                    ),
                    None,
                ),
            ),
            patch.object(
                identity_repo,
                "get_active_user_by_id",
                side_effect=lambda db, uid: (
                    u if (u := store.users.get(uid)) and u.is_active else None
                ),
            ),
            patch.object(
                identity_repo,
                "list_active_farm_memberships_for_user",
                side_effect=lambda db, uid: [
                    (m, f)
                    for m in store.farm_memberships.values()
                    if m.user_id == uid
                    and m.status == "active"
                    and (f := store.farms.get(m.farm_id))
                    and f.is_active
                ],
            ),
            patch.object(
                identity_repo,
                "list_active_coop_memberships_for_user",
                side_effect=lambda db, uid: [
                    (m, c)
                    for m in store.cooperative_memberships.values()
                    if m.user_id == uid
                    and m.status == "active"
                    and (c := store.cooperatives.get(m.cooperative_id))
                    and c.is_active
                ],
            ),
            patch.object(
                identity_repo,
                "get_active_farm_by_id",
                side_effect=lambda db, fid: (
                    f if (f := store.farms.get(fid)) and f.is_active else None
                ),
            ),
            patch.object(
                identity_repo,
                "get_active_farm_by_id_for_update",
                side_effect=lambda db, fid: (
                    store.op_log.append(("lock_farm", fid))
                    or (f if (f := store.farms.get(fid)) and f.is_active else None)
                ),
            ),
            patch.object(
                identity_repo,
                "get_farm_membership",
                side_effect=lambda db, uid, fid: next(
                    (
                        m
                        for m in store.farm_memberships.values()
                        if m.user_id == uid and m.farm_id == fid
                    ),
                    None,
                ),
            ),
            patch.object(
                identity_repo,
                "get_farm_membership_by_id",
                side_effect=lambda db, fid, mid: (
                    m
                    if (m := store.farm_memberships.get(mid)) and m.farm_id == fid
                    else None
                ),
            ),
            patch.object(
                identity_repo,
                "list_accessible_farms",
                side_effect=lambda db, uid, *, limit, offset: (
                    (
                        rows := [
                            f
                            for f in store.farms.values()
                            if f.is_active
                            and any(
                                m.user_id == uid
                                and m.farm_id == f.id
                                and m.status == "active"
                                for m in store.farm_memberships.values()
                            )
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                identity_repo,
                "list_farm_memberships",
                side_effect=lambda db, fid, *, limit, offset, roles_filter=None: (
                    (
                        rows := [
                            m
                            for m in store.farm_memberships.values()
                            if m.farm_id == fid
                            and (roles_filter is None or m.membership_role in roles_filter)
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                identity_repo,
                "count_active_farm_owners",
                side_effect=lambda db, fid: (
                    store.op_log.append(("count_farm_owners", fid))
                    or sum(
                        1
                        for m in store.farm_memberships.values()
                        if m.farm_id == fid
                        and m.membership_role == "owner"
                        and m.status == "active"
                    )
                ),
            ),
            patch.object(
                identity_repo,
                "get_active_cooperative_by_id",
                side_effect=lambda db, cid: (
                    c if (c := store.cooperatives.get(cid)) and c.is_active else None
                ),
            ),
            patch.object(
                identity_repo,
                "get_active_cooperative_by_id_for_update",
                side_effect=lambda db, cid: (
                    store.op_log.append(("lock_coop", cid))
                    or (
                        c
                        if (c := store.cooperatives.get(cid)) and c.is_active
                        else None
                    )
                ),
            ),
            patch.object(
                identity_repo,
                "get_cooperative_by_code",
                side_effect=lambda db, code: next(
                    (c for c in store.cooperatives.values() if c.code == code), None
                ),
            ),
            patch.object(
                identity_repo,
                "get_cooperative_membership",
                side_effect=lambda db, uid, cid: next(
                    (
                        m
                        for m in store.cooperative_memberships.values()
                        if m.user_id == uid and m.cooperative_id == cid
                    ),
                    None,
                ),
            ),
            patch.object(
                identity_repo,
                "get_cooperative_membership_by_id",
                side_effect=lambda db, cid, mid: (
                    m
                    if (m := store.cooperative_memberships.get(mid))
                    and m.cooperative_id == cid
                    else None
                ),
            ),
            patch.object(
                identity_repo,
                "list_accessible_cooperatives",
                side_effect=lambda db, uid, *, is_platform_admin, limit, offset: (
                    (
                        rows := [
                            c
                            for c in store.cooperatives.values()
                            if c.is_active
                            and (
                                is_platform_admin
                                or any(
                                    m.user_id == uid
                                    and m.cooperative_id == c.id
                                    and m.status == "active"
                                    for m in store.cooperative_memberships.values()
                                )
                            )
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                identity_repo,
                "list_cooperative_memberships",
                side_effect=lambda db, cid, *, limit, offset: (
                    (
                        rows := [
                            m
                            for m in store.cooperative_memberships.values()
                            if m.cooperative_id == cid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                identity_repo,
                "count_active_cooperative_admins",
                side_effect=lambda db, cid: (
                    store.op_log.append(("count_coop_admins", cid))
                    or sum(
                        1
                        for m in store.cooperative_memberships.values()
                        if m.cooperative_id == cid
                        and m.membership_role == "coop_admin"
                        and m.status == "active"
                    )
                ),
            ),
            patch.object(audit_repo, "add_audit_log", side_effect=_add_audit_log),
            patch("app.services.audit.add_audit_log", side_effect=_add_audit_log),
        ]
        with ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            yield keyring
    finally:
        app.dependency_overrides.pop(get_db, None)
