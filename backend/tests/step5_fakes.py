"""Isolated in-memory transactional doubles for Step 5 unit/API tests.

IMPORTANT: These doubles do NOT connect to PostgreSQL and cannot simulate true
multi-connection row-lock contention, partial unique indexes, or DB-enforced
composite FKs. Live PostgreSQL integration tests remain required once
`DATABASE_URL` is configured.
"""

from contextlib import ExitStack, contextmanager
import copy
from datetime import datetime, timedelta, timezone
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
from app.models.ai import AiSummary
from app.models.animals import Animal
from app.models.audit import AuditLog
from app.models.calfcare import Calf, CalfAdoption, NgoMembership, NgoOrganization
from app.models.identity import Farm, FarmMembership, User
from app.models.interventions import InterventionLog
from app.models.recovery import RecoveryCase
from app.models.reproduction import Complication, ReproductiveEvent
from app.repositories import ai as ai_repo
from app.repositories import animals as animals_repo
from app.repositories import audit as audit_repo
from app.repositories import calfcare as calf_repo
from app.repositories import identity as identity_repo
from app.repositories import interventions as interventions_repo
from app.repositories import media as media_repo
from app.repositories import recovery as recovery_repo
from app.repositories import reproduction as repro_repo

TEST_SUPABASE_URL = "https://example-project.supabase.co"
TEST_ISSUER = f"{TEST_SUPABASE_URL}/auth/v1"
TEST_AUDIENCE = "authenticated"
TEST_KID = "step5-test-key"


class Step5Store:
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.farms: dict[uuid.UUID, Farm] = {}
        self.farm_memberships: dict[uuid.UUID, FarmMembership] = {}
        self.animals: dict[uuid.UUID, Animal] = {}
        self.events: dict[uuid.UUID, ReproductiveEvent] = {}
        self.complications: dict[uuid.UUID, Complication] = {}
        self.recovery_cases: dict[uuid.UUID, RecoveryCase] = {}
        self.interventions: dict[uuid.UUID, InterventionLog] = {}
        self.ngos: dict[uuid.UUID, NgoOrganization] = {}
        self.ngo_memberships: dict[uuid.UUID, NgoMembership] = {}
        self.calves: dict[uuid.UUID, Calf] = {}
        self.adoptions: dict[uuid.UUID, CalfAdoption] = {}
        self.ai_summaries: dict[uuid.UUID, AiSummary] = {}
        self.audit_logs: list[AuditLog] = []
        self.op_log: list[tuple[str, Any]] = []
        self.fail_on_audit_add = False

    def snapshot(self) -> dict[str, Any]:
        return {
            k: copy.deepcopy(v)
            for k, v in self.__dict__.items()
            if k not in ("fail_on_audit_add", "op_log")
        }

    def restore(self, snap: dict[str, Any]) -> None:
        for k, v in snap.items():
            setattr(self, k, v)

    def make_user(self, *, auth_subject: str, platform_role: str = "standard") -> User:
        now = datetime.now(timezone.utc)
        u = User(
            id=uuid.uuid4(),
            auth_subject=auth_subject,
            full_name=auth_subject,
            platform_role=platform_role,
            language_pref="en",
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self.users[u.id] = u
        return u

    def make_farm(self, *, name: str) -> Farm:
        now = datetime.now(timezone.utc)
        f = Farm(
            id=uuid.uuid4(),
            name=name,
            housing_type="tied",
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self.farms[f.id] = f
        return f

    def make_farm_membership(self, *, user: User, farm: Farm, role: str) -> FarmMembership:
        now = datetime.now(timezone.utc)
        m = FarmMembership(
            id=uuid.uuid4(),
            user_id=user.id,
            farm_id=farm.id,
            membership_role=role,
            status="active",
            granted_by_user_id=user.id,
            created_at=now,
            updated_at=now,
        )
        self.farm_memberships[m.id] = m
        return m

    def make_animal(self, *, farm: Farm, created_by: User, sex: str = "female") -> Animal:
        now = datetime.now(timezone.utc)
        a = Animal(
            id=uuid.uuid4(),
            current_farm_id=farm.id,
            species="cow",
            sex=sex,
            dob_is_estimated=False,
            status="active",
            death_verification_status="not_applicable",
            created_by_user_id=created_by.id,
            version=1,
            created_at=now,
            updated_at=now,
        )
        self.animals[a.id] = a
        return a

    def make_event(
        self,
        *,
        animal: Animal,
        farm: Farm,
        created_by: User,
        event_type: str = "calving",
    ) -> ReproductiveEvent:
        now = datetime.now(timezone.utc)
        e = ReproductiveEvent(
            id=uuid.uuid4(),
            animal_id=animal.id,
            farm_id=farm.id,
            event_type=event_type,
            occurred_at=now - timedelta(days=3),
            created_by_user_id=created_by.id,
            vet_verification_status="verified",
            verified_by_vet_id=created_by.id,
            verified_at=now - timedelta(days=2),
            version=1,
            created_at=now,
            updated_at=now,
        )
        self.events[e.id] = e
        return e


class _FakeSession:
    def __init__(self, store: Step5Store) -> None:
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
            if isinstance(obj, NgoOrganization):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.ngos[obj.id] = obj
            elif isinstance(obj, NgoMembership):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.ngo_memberships[obj.id] = obj
            elif isinstance(obj, Calf):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.calves[obj.id] = obj
            elif isinstance(obj, CalfAdoption):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.adoptions[obj.id] = obj
            elif isinstance(obj, AiSummary):
                obj.created_at = obj.created_at or now
                self.store.ai_summaries[obj.id] = obj
            elif isinstance(obj, AuditLog):
                obj.occurred_at = obj.occurred_at or now
                self.store.audit_logs.append(obj)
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
def wired_step5_app(store: Step5Store):
    keyring = _KeyRing()
    fake_client = keyring.fake_jwk_client()

    def _override_db():
        s = _FakeSession(store)
        try:
            yield s
        finally:
            s.close()

    def _verify(token: str, settings: Settings | None = None, jwk_client: Any = None):
        return verify_access_token(token, settings=keyring.settings, jwk_client=fake_client)

    def _add_audit_log(db: _FakeSession, entry: AuditLog) -> AuditLog:
        if store.fail_on_audit_add:
            raise RuntimeError("Simulated audit failure")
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
                "get_active_user_by_id",
                side_effect=lambda db, uid: (
                    u if (u := store.users.get(uid)) and u.is_active else None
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
                repro_repo,
                "get_reproductive_event_by_id",
                side_effect=lambda db, eid: store.events.get(eid),
            ),
            patch.object(
                repro_repo,
                "list_reproductive_events_for_animal_and_farm",
                side_effect=lambda db, aid, fid, *, limit, offset: (
                    (
                        rows := [
                            e
                            for e in store.events.values()
                            if e.animal_id == aid and e.farm_id == fid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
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
                recovery_repo,
                "list_farm_recovery_cases",
                side_effect=lambda db, fid, *, limit, offset, status=None, due_date=None, animal_id=None: (
                    (
                        rows := [
                            rc
                            for rc in store.recovery_cases.values()
                            if rc.farm_id == fid
                            and (animal_id is None or rc.animal_id == animal_id)
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                interventions_repo,
                "list_interventions_for_animal_and_farm",
                side_effect=lambda db, aid, fid, *, limit, offset: (
                    (
                        rows := [
                            i
                            for i in store.interventions.values()
                            if i.animal_id == aid and i.farm_id == fid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                media_repo,
                "get_active_media_file_for_farm",
                return_value=None,
            ),
            patch.object(
                calf_repo,
                "get_ngo_by_id",
                side_effect=lambda db, nid: store.ngos.get(nid),
            ),
            patch.object(
                calf_repo,
                "get_ngo_by_id_for_update",
                side_effect=lambda db, nid: (
                    store.op_log.append(("lock_ngo", nid))
                    or store.ngos.get(nid)
                ),
            ),
            patch.object(
                calf_repo,
                "get_ngo_by_registration_no",
                side_effect=lambda db, reg: next(
                    (n for n in store.ngos.values() if n.registration_no == reg), None
                ),
            ),
            patch.object(
                calf_repo,
                "list_ngo_organizations",
                side_effect=lambda db, *, verified_only, limit, offset: (
                    (
                        rows := [
                            n
                            for n in store.ngos.values()
                            if (
                                not verified_only
                                or (
                                    n.verification_status == "verified"
                                    and n.is_active
                                )
                            )
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                calf_repo,
                "get_ngo_membership",
                side_effect=lambda db, uid, nid: next(
                    (
                        m
                        for m in store.ngo_memberships.values()
                        if m.user_id == uid and m.ngo_organization_id == nid
                    ),
                    None,
                ),
            ),
            patch.object(
                calf_repo,
                "list_active_verified_ngo_ids_for_user",
                side_effect=lambda db, uid: [
                    m.ngo_organization_id
                    for m in store.ngo_memberships.values()
                    if m.user_id == uid
                    and m.status == "active"
                    and (n := store.ngos.get(m.ngo_organization_id))
                    and n.is_active
                    and n.verification_status == "verified"
                ],
            ),
            patch.object(
                calf_repo,
                "list_ngo_memberships",
                side_effect=lambda db, nid, *, limit, offset: (
                    (
                        rows := [
                            m
                            for m in store.ngo_memberships.values()
                            if m.ngo_organization_id == nid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                calf_repo,
                "get_calf_by_id",
                side_effect=lambda db, cid: store.calves.get(cid),
            ),
            patch.object(
                calf_repo,
                "get_calf_by_id_for_update",
                side_effect=lambda db, cid: store.calves.get(cid),
            ),
            patch.object(
                calf_repo,
                "list_farm_calves",
                side_effect=lambda db, fid, *, limit, offset: (
                    (rows := [c for c in store.calves.values() if c.farm_id == fid])[
                        offset : offset + limit
                    ],
                    len(rows),
                ),
            ),
            patch.object(
                calf_repo,
                "get_adoption_by_id_for_update",
                side_effect=lambda db, aid: (
                    store.op_log.append(("lock_adoption", aid))
                    or store.adoptions.get(aid)
                ),
            ),
            patch.object(
                calf_repo,
                "get_active_adoption_for_calf",
                side_effect=lambda db, cid: next(
                    (
                        a
                        for a in store.adoptions.values()
                        if a.calf_id == cid
                        and a.listing_status
                        in ("listed", "claimed", "handover_completed", "survival_confirmed")
                    ),
                    None,
                ),
            ),
            patch.object(
                calf_repo,
                "list_visible_adoptions",
                side_effect=lambda db, *, actor_farm_ids, actor_verified_ngo_ids, limit, offset: (
                    (
                        rows := [
                            a
                            for a in store.adoptions.values()
                            if (f := store.farms.get(a.farm_id))
                            and f.is_active
                            and (
                                a.farm_id in set(actor_farm_ids)
                                or (
                                    bool(actor_verified_ngo_ids)
                                    and (
                                        a.listing_status == "listed"
                                        or a.claiming_ngo_id in set(actor_verified_ngo_ids)
                                    )
                                )
                            )
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                ai_repo,
                "list_ai_summaries_for_animal_and_farm",
                side_effect=lambda db, aid, fid, *, limit, offset: (
                    (
                        rows := [
                            s
                            for s in store.ai_summaries.values()
                            if s.animal_id == aid and s.farm_id == fid
                        ]
                    )[offset : offset + limit],
                    len(rows),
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
