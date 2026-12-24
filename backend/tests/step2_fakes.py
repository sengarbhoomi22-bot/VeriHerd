"""Isolated in-memory transactional doubles for Step 2 unit/API tests.

IMPORTANT: These doubles do NOT connect to PostgreSQL and cannot simulate true
multi-connection row-lock contention, partial unique indexes, or composite FK
enforcement by the database engine. Live PostgreSQL integration tests remain
required once `DATABASE_URL` is configured.
"""

from contextlib import ExitStack, contextmanager
import copy
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch
import uuid

from cryptography.hazmat.primitives.asymmetric import ec
import jwt

from app.core.config import Settings
from app.core.dependencies import get_db
from app.core.security import verify_access_token
from app.main import app
from app.models.animals import Animal, AnimalTransfer
from app.models.audit import AuditLog
from app.models.idempotency import IdempotencyKey
from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)
from app.models.reproduction import (
    Complication,
    ComplicationCategory,
    ReproductiveEvent,
)
from app.repositories import animals as animals_repo
from app.repositories import audit as audit_repo
from app.repositories import idempotency as idem_repo
from app.repositories import identity as identity_repo
from app.repositories import reproduction as repro_repo
from tests.idempotency_fakes import (
    make_idem_fakes,
    persist_pending_idempotency,
)

TEST_SUPABASE_URL = "https://example-project.supabase.co"
TEST_ISSUER = f"{TEST_SUPABASE_URL}/auth/v1"
TEST_AUDIENCE = "authenticated"
TEST_KID = "step2-test-key"


class Step2Store:
    """In-memory backing store covering M1 + Step 2 tables with snapshot rollback."""

    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.cooperatives: dict[uuid.UUID, Cooperative] = {}
        self.farms: dict[uuid.UUID, Farm] = {}
        self.farm_memberships: dict[uuid.UUID, FarmMembership] = {}
        self.cooperative_memberships: dict[uuid.UUID, CooperativeMembership] = {}
        self.animals: dict[uuid.UUID, Animal] = {}
        self.transfers: dict[uuid.UUID, AnimalTransfer] = {}
        self.categories: dict[uuid.UUID, ComplicationCategory] = {}
        self.events: dict[uuid.UUID, ReproductiveEvent] = {}
        self.complications: dict[uuid.UUID, Complication] = {}
        self.audit_logs: list[AuditLog] = []
        self.idempotency_keys: dict[uuid.UUID, IdempotencyKey] = {}
        self.op_log: list[tuple[str, uuid.UUID]] = []
        self.fail_on_audit_add = False

    def snapshot(self) -> dict[str, Any]:
        return {
            "users": copy.deepcopy(self.users),
            "cooperatives": copy.deepcopy(self.cooperatives),
            "farms": copy.deepcopy(self.farms),
            "farm_memberships": copy.deepcopy(self.farm_memberships),
            "cooperative_memberships": copy.deepcopy(self.cooperative_memberships),
            "animals": copy.deepcopy(self.animals),
            "transfers": copy.deepcopy(self.transfers),
            "categories": copy.deepcopy(self.categories),
            "events": copy.deepcopy(self.events),
            "complications": copy.deepcopy(self.complications),
            "audit_logs": copy.deepcopy(self.audit_logs),
            "idempotency_keys": copy.deepcopy(self.idempotency_keys),
        }

    def restore(self, snap: dict[str, Any]) -> None:
        self.users = snap["users"]
        self.cooperatives = snap["cooperatives"]
        self.farms = snap["farms"]
        self.farm_memberships = snap["farm_memberships"]
        self.cooperative_memberships = snap["cooperative_memberships"]
        self.animals = snap["animals"]
        self.transfers = snap["transfers"]
        self.categories = snap["categories"]
        self.events = snap["events"]
        self.complications = snap["complications"]
        self.audit_logs = snap["audit_logs"]
        self.idempotency_keys = snap["idempotency_keys"]

    def make_user(
        self,
        *,
        auth_subject: str,
        full_name: str = "Test User",
        platform_role: str = "standard",
        is_active: bool = True,
    ) -> User:
        now = datetime.now(timezone.utc)
        user = User(
            id=uuid.uuid4(),
            auth_subject=auth_subject,
            full_name=full_name,
            platform_role=platform_role,
            language_pref="en",
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        self.users[user.id] = user
        return user

    def make_farm(
        self,
        *,
        name: str,
        is_active: bool = True,
    ) -> Farm:
        now = datetime.now(timezone.utc)
        farm = Farm(
            id=uuid.uuid4(),
            name=name,
            housing_type="tied",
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
    ) -> FarmMembership:
        now = datetime.now(timezone.utc)
        m = FarmMembership(
            id=uuid.uuid4(),
            user_id=user.id,
            farm_id=farm.id,
            membership_role=role,
            status=status,
            granted_by_user_id=user.id,
            created_at=now,
            updated_at=now,
        )
        self.farm_memberships[m.id] = m
        return m

    def make_animal(
        self,
        *,
        farm: Farm,
        created_by: User,
        species: str = "cow",
        sex: str = "female",
        tag: str | None = None,
        dob: date | None = None,
        status: str = "active",
    ) -> Animal:
        now = datetime.now(timezone.utc)
        a = Animal(
            id=uuid.uuid4(),
            current_farm_id=farm.id,
            pashu_aadhaar_tag=tag,
            display_name="Test Cow",
            species=species,
            sex=sex,
            dob=dob,
            dob_is_estimated=False,
            status=status,
            death_verification_status="not_applicable",
            created_by_user_id=created_by.id,
            version=1,
            created_at=now,
            updated_at=now,
        )
        self.animals[a.id] = a
        return a

    def make_category(
        self,
        *,
        code: str = "DYSTOCIA",
        label: str = "Dystocia",
        group_name: str = "Calving",
        is_active: bool = True,
    ) -> ComplicationCategory:
        now = datetime.now(timezone.utc)
        c = ComplicationCategory(
            id=uuid.uuid4(),
            code=code,
            label=label,
            group_name=group_name,
            is_vet_approved=False,
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        self.categories[c.id] = c
        return c


class _FakeSession:
    def __init__(self, store: Step2Store) -> None:
        self.store = store
        self._pending: list[Any] = []
        self._tx_snapshot = store.snapshot()

    def add(self, obj: Any) -> None:
        self._pending.append(obj)

    def flush(self) -> None:
        now = datetime.now(timezone.utc)
        for obj in list(self._pending):
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()
            if isinstance(obj, Animal):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.animals[obj.id] = obj
            elif isinstance(obj, AnimalTransfer):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.transfers[obj.id] = obj
            elif isinstance(obj, ComplicationCategory):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.categories[obj.id] = obj
            elif isinstance(obj, ReproductiveEvent):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.events[obj.id] = obj
            elif isinstance(obj, Complication):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.complications[obj.id] = obj
            elif isinstance(obj, AuditLog):
                obj.occurred_at = obj.occurred_at or now
                self.store.audit_logs.append(obj)
        persist_pending_idempotency(self, self.store)
        self._pending.clear()

    def commit(self) -> None:
        self.flush()
        self._tx_snapshot = self.store.snapshot()

    def rollback(self) -> None:
        self._pending.clear()
        self.store.restore(self._tx_snapshot)

    def refresh(self, obj: Any) -> None:
        if hasattr(obj, "updated_at"):
            obj.updated_at = datetime.now(timezone.utc)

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

    def auth_header(self, sub: str) -> dict[str, str]:
        now = datetime.now(timezone.utc)
        token = jwt.encode(
            {
                "sub": sub,
                "iss": TEST_ISSUER,
                "aud": TEST_AUDIENCE,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=15)).timestamp()),
                "role": "authenticated",
            },
            self.private_key,
            algorithm="ES256",
            headers={"kid": TEST_KID},
        )
        return {"Authorization": f"Bearer {token}"}

    def fake_jwk_client(self) -> Any:
        pub = self.public_key

        class _Client:
            jwk_set_cache = None

            def get_signing_keys(self, refresh: bool = False) -> list[Any]:
                return [SimpleNamespace(key=pub, key_id=TEST_KID)]

            @staticmethod
            def match_kid(signing_keys: list[Any], kid: str) -> Any:
                return next((k for k in signing_keys if k.key_id == kid), None)

        return _Client()


@contextmanager
def wired_step2_app(store: Step2Store):
    keyring = _KeyRing()
    fake_client = keyring.fake_jwk_client()

    def _override_db():
        session = _FakeSession(store)
        try:
            yield session
        finally:
            session.close()

    def _verify(token: str, settings: Settings | None = None, jwk_client: Any = None):
        return verify_access_token(token, settings=keyring.settings, jwk_client=fake_client)

    def _add_audit_log(db: _FakeSession, entry: AuditLog) -> AuditLog:
        if store.fail_on_audit_add:
            raise RuntimeError("Simulated audit failure")
        db.add(entry)
        return entry

    idem_fakes = make_idem_fakes(store)

    def _list_transfers(db, animal_id, authorized_farm_ids, *, limit, offset):
        farm_ids = set(authorized_farm_ids)
        rows = [
            t
            for t in store.transfers.values()
            if t.animal_id == animal_id
            and (t.from_farm_id in farm_ids or t.to_farm_id in farm_ids)
        ]
        rows.sort(key=lambda t: (t.created_at, str(t.id)), reverse=True)
        return rows[offset : offset + limit], len(rows)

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
                animals_repo,
                "get_animal_by_id",
                side_effect=lambda db, aid: store.animals.get(aid),
            ),
            patch.object(
                animals_repo,
                "get_animal_by_id_for_update",
                side_effect=lambda db, aid: (
                    store.op_log.append(("lock_animal", aid)) or store.animals.get(aid)
                ),
            ),
            patch.object(
                animals_repo,
                "get_animal_by_pashu_aadhaar_tag",
                side_effect=lambda db, tag: next(
                    (a for a in store.animals.values() if a.pashu_aadhaar_tag == tag),
                    None,
                ),
            ),
            patch.object(
                animals_repo,
                "has_offspring_for_mother_on_farm",
                side_effect=lambda db, mid, fid: any(
                    a.mother_animal_id == mid and a.current_farm_id == fid
                    for a in store.animals.values()
                ),
            ),
            patch.object(
                animals_repo,
                "list_farm_animals",
                side_effect=lambda db, fid, *, limit, offset, status=None, species=None: (
                    (
                        rows := [
                            a
                            for a in store.animals.values()
                            if a.current_farm_id == fid
                            and (status is None or a.status == status)
                            and (species is None or a.species == species)
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                animals_repo,
                "get_transfer_by_id",
                side_effect=lambda db, tid: store.transfers.get(tid),
            ),
            patch.object(
                animals_repo,
                "get_transfer_by_id_for_update",
                side_effect=lambda db, tid: (
                    store.op_log.append(("lock_transfer", tid))
                    or store.transfers.get(tid)
                ),
            ),
            patch.object(
                animals_repo,
                "get_pending_transfer_for_animal",
                side_effect=lambda db, aid: next(
                    (
                        t
                        for t in store.transfers.values()
                        if t.animal_id == aid and t.status == "pending"
                    ),
                    None,
                ),
            ),
            patch.object(
                animals_repo,
                "list_transfers_for_animal_and_farms",
                side_effect=_list_transfers,
            ),
            patch.object(
                repro_repo,
                "get_complication_category_by_id",
                side_effect=lambda db, cid: store.categories.get(cid),
            ),
            patch.object(
                repro_repo,
                "get_active_complication_category_by_id",
                side_effect=lambda db, cid: (
                    c if (c := store.categories.get(cid)) and c.is_active else None
                ),
            ),
            patch.object(
                repro_repo,
                "get_complication_category_by_code",
                side_effect=lambda db, code: next(
                    (c for c in store.categories.values() if c.code == code), None
                ),
            ),
            patch.object(
                repro_repo,
                "list_complication_categories",
                side_effect=lambda db, *, include_inactive, limit, offset: (
                    (
                        rows := [
                            c
                            for c in store.categories.values()
                            if include_inactive or c.is_active
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                repro_repo,
                "get_reproductive_event_by_id",
                side_effect=lambda db, eid: store.events.get(eid),
            ),
            patch.object(
                repro_repo,
                "get_reproductive_event_by_id_for_update",
                side_effect=lambda db, eid: (
                    store.op_log.append(("lock_event", eid)) or store.events.get(eid)
                ),
            ),
            patch.object(
                repro_repo,
                "list_reproductive_events_for_animal_and_farm",
                side_effect=lambda db, aid, fid, *, limit, offset: (
                    (
                        rows := sorted(
                            [
                                e
                                for e in store.events.values()
                                if e.animal_id == aid and e.farm_id == fid
                            ],
                            key=lambda e: (e.occurred_at, str(e.id)),
                            reverse=True,
                        )
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                repro_repo,
                "get_earliest_reproductive_event_at_for_animal_and_farm",
                side_effect=lambda db, aid, fid: min(
                    (
                        e.occurred_at
                        for e in store.events.values()
                        if e.animal_id == aid and e.farm_id == fid
                    ),
                    default=None,
                ),
            ),
            patch.object(
                repro_repo,
                "has_reproductive_events_for_animal_and_farm",
                side_effect=lambda db, aid, fid: any(
                    e.animal_id == aid and e.farm_id == fid
                    for e in store.events.values()
                ),
            ),
            patch.object(
                repro_repo,
                "get_complication_by_id",
                side_effect=lambda db, cid: store.complications.get(cid),
            ),
            patch.object(
                repro_repo,
                "get_complication_by_id_for_update",
                side_effect=lambda db, cid: store.complications.get(cid),
            ),
            patch.object(
                repro_repo,
                "list_complications_for_event_and_farm",
                side_effect=lambda db, eid, fid: [
                    c
                    for c in store.complications.values()
                    if c.reproductive_event_id == eid and c.farm_id == fid
                ],
            ),
            patch.object(
                repro_repo,
                "list_complications_for_events_and_farm",
                side_effect=lambda db, eids, fid: [
                    c
                    for c in store.complications.values()
                    if c.reproductive_event_id in set(eids) and c.farm_id == fid
                ],
            ),
            patch.object(
                idem_repo,
                "insert_idempotency_key",
                side_effect=idem_fakes["insert"],
            ),
            patch.object(
                idem_repo,
                "get_idempotency_key_by_id",
                side_effect=idem_fakes["get_by_id"],
            ),
            patch.object(
                idem_repo,
                "get_idempotency_key",
                side_effect=idem_fakes["get_by_pair"],
            ),
            patch.object(
                idem_repo,
                "delete_expired_idempotency_key",
                side_effect=idem_fakes["delete_expired"],
            ),
            patch.object(
                idem_repo,
                "complete_idempotency_key",
                side_effect=idem_fakes["complete"],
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
