"""Isolated in-memory transactional doubles for Step 3 unit/API tests.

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
from app.models.animals import Animal
from app.models.audit import AuditLog
from app.models.idempotency import IdempotencyKey
from app.models.identity import Farm, FarmMembership, User
from app.models.interventions import DrugDeclaration, InterventionLog
from app.models.media import MediaFile
from app.models.recovery import Followup, RecoveryCase, ReminderJob
from app.models.reproduction import ReproductiveEvent
from app.repositories import animals as animals_repo
from app.repositories import audit as audit_repo
from app.repositories import idempotency as idem_repo
from app.repositories import identity as identity_repo
from app.repositories import interventions as interventions_repo
from app.repositories import media as media_repo
from app.repositories import recovery as recovery_repo
from app.repositories import reproduction as repro_repo
from tests.idempotency_fakes import (
    make_idem_fakes,
    persist_pending_idempotency,
)

TEST_SUPABASE_URL = "https://example-project.supabase.co"
TEST_ISSUER = f"{TEST_SUPABASE_URL}/auth/v1"
TEST_AUDIENCE = "authenticated"
TEST_KID = "step3-test-key"


class Step3Store:
    """In-memory backing store covering M1 + Step 2 + Step 3 tables."""

    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.farms: dict[uuid.UUID, Farm] = {}
        self.farm_memberships: dict[uuid.UUID, FarmMembership] = {}
        self.animals: dict[uuid.UUID, Animal] = {}
        self.events: dict[uuid.UUID, ReproductiveEvent] = {}
        self.media_files: dict[uuid.UUID, MediaFile] = {}
        self.recovery_cases: dict[uuid.UUID, RecoveryCase] = {}
        self.followups: dict[uuid.UUID, Followup] = {}
        self.reminder_jobs: dict[uuid.UUID, ReminderJob] = {}
        self.interventions: dict[uuid.UUID, InterventionLog] = {}
        self.drug_declarations: dict[uuid.UUID, DrugDeclaration] = {}
        self.audit_logs: list[AuditLog] = []
        self.idempotency_keys: dict[uuid.UUID, IdempotencyKey] = {}
        self.op_log: list[tuple[str, Any]] = []
        self.fail_on_audit_add = False
        self.simulate_reminder_idempotency_conflict_once = False

    def snapshot(self) -> dict[str, Any]:
        return {
            "users": copy.deepcopy(self.users),
            "farms": copy.deepcopy(self.farms),
            "farm_memberships": copy.deepcopy(self.farm_memberships),
            "animals": copy.deepcopy(self.animals),
            "events": copy.deepcopy(self.events),
            "media_files": copy.deepcopy(self.media_files),
            "recovery_cases": copy.deepcopy(self.recovery_cases),
            "followups": copy.deepcopy(self.followups),
            "reminder_jobs": copy.deepcopy(self.reminder_jobs),
            "interventions": copy.deepcopy(self.interventions),
            "drug_declarations": copy.deepcopy(self.drug_declarations),
            "audit_logs": copy.deepcopy(self.audit_logs),
            "idempotency_keys": copy.deepcopy(self.idempotency_keys),
        }

    def restore(self, snap: dict[str, Any]) -> None:
        for k, v in snap.items():
            setattr(self, k, v)

    def make_user(
        self,
        *,
        auth_subject: str,
        full_name: str = "Test User",
        platform_role: str = "standard",
        is_active: bool = True,
    ) -> User:
        now = datetime.now(timezone.utc)
        u = User(
            id=uuid.uuid4(),
            auth_subject=auth_subject,
            full_name=full_name,
            platform_role=platform_role,
            language_pref="en",
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        self.users[u.id] = u
        return u

    def make_farm(self, *, name: str, is_active: bool = True) -> Farm:
        now = datetime.now(timezone.utc)
        f = Farm(
            id=uuid.uuid4(),
            name=name,
            housing_type="tied",
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        self.farms[f.id] = f
        return f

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
        dob: date | None = None,
    ) -> Animal:
        now = datetime.now(timezone.utc)
        a = Animal(
            id=uuid.uuid4(),
            current_farm_id=farm.id,
            species=species,
            sex=sex,
            dob=dob,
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
        occurred_at: datetime | None = None,
    ) -> ReproductiveEvent:
        now = datetime.now(timezone.utc)
        e = ReproductiveEvent(
            id=uuid.uuid4(),
            animal_id=animal.id,
            farm_id=farm.id,
            event_type=event_type,
            occurred_at=occurred_at or (now - timedelta(days=5)),
            created_by_user_id=created_by.id,
            vet_verification_status="not_verified",
            version=1,
            created_at=now,
            updated_at=now,
        )
        self.events[e.id] = e
        return e


class _FakeSession:
    def __init__(self, store: Step3Store) -> None:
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
            if isinstance(obj, MediaFile):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.media_files[obj.id] = obj
            elif isinstance(obj, RecoveryCase):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.recovery_cases[obj.id] = obj
            elif isinstance(obj, Followup):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.followups[obj.id] = obj
            elif isinstance(obj, ReminderJob):
                from sqlalchemy.exc import IntegrityError

                if self.store.simulate_reminder_idempotency_conflict_once:
                    self.store.simulate_reminder_idempotency_conflict_once = False
                    raise IntegrityError(
                        "INSERT INTO reminder_jobs ...",
                        {},
                        Exception("duplicate key value violates unique constraint uq_reminder_jobs_idempotency_key"),
                    )
                if any(
                    existing.idempotency_key == obj.idempotency_key
                    and existing.id != obj.id
                    for existing in self.store.reminder_jobs.values()
                ):
                    raise IntegrityError(
                        "INSERT INTO reminder_jobs ...",
                        {},
                        Exception("duplicate key value violates unique constraint uq_reminder_jobs_idempotency_key"),
                    )
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.reminder_jobs[obj.id] = obj
            elif isinstance(obj, InterventionLog):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.interventions[obj.id] = obj
            elif isinstance(obj, DrugDeclaration):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.drug_declarations[obj.id] = obj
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

    @contextmanager
    def begin_nested(self):
        snap = self.store.snapshot()
        pending_backup = list(self._pending)
        try:
            yield self
        except Exception:
            self._pending = pending_backup
            self.store.restore(snap)
            raise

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
def wired_step3_app(store: Step3Store):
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
                animals_repo,
                "get_animal_by_id",
                side_effect=lambda db, aid: store.animals.get(aid),
            ),
            patch.object(
                animals_repo,
                "get_animal_by_id_for_update",
                side_effect=lambda db, aid: store.animals.get(aid),
            ),
            patch.object(
                repro_repo,
                "get_reproductive_event_by_id",
                side_effect=lambda db, eid: store.events.get(eid),
            ),
            patch.object(
                media_repo,
                "get_media_file_by_id",
                side_effect=lambda db, mid: store.media_files.get(mid),
            ),
            patch.object(
                media_repo,
                "get_active_media_file_for_farm",
                side_effect=lambda db, mid, fid: (
                    m
                    if (m := store.media_files.get(mid))
                    and m.farm_id == fid
                    and m.status == "active"
                    else None
                ),
            ),
            patch.object(
                recovery_repo,
                "get_recovery_case_by_id",
                side_effect=lambda db, cid: store.recovery_cases.get(cid),
            ),
            patch.object(
                recovery_repo,
                "get_recovery_case_by_id_for_update",
                side_effect=lambda db, cid: store.recovery_cases.get(cid),
            ),
            patch.object(
                recovery_repo,
                "list_farm_recovery_cases",
                side_effect=lambda db, fid, *, limit, offset, status=None, due_date=None, animal_id=None: (
                    (
                        rows := [
                            c
                            for c in store.recovery_cases.values()
                            if c.farm_id == fid
                            and (status is None or c.status == status)
                            and (due_date is None or c.due_date == due_date)
                            and (animal_id is None or c.animal_id == animal_id)
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                recovery_repo,
                "get_followup_by_id",
                side_effect=lambda db, fid: store.followups.get(fid),
            ),
            patch.object(
                recovery_repo,
                "get_followup_by_id_for_update",
                side_effect=lambda db, fid: store.followups.get(fid),
            ),
            patch.object(
                recovery_repo,
                "list_followups_for_case_and_farm",
                side_effect=lambda db, cid, fid, *, limit, offset: (
                    (
                        rows := sorted(
                            [
                                f
                                for f in store.followups.values()
                                if f.recovery_case_id == cid and f.farm_id == fid
                            ],
                            key=lambda f: (f.due_at, str(f.id)),
                        )
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                recovery_repo,
                "list_overdue_planned_followups_for_farm",
                side_effect=lambda db, fid, now, *, for_update=False: (
                    store.op_log.append(("list_overdue_followups", for_update))
                    or [
                        f
                        for f in store.followups.values()
                        if f.farm_id == fid and f.status == "planned" and f.due_at < now
                    ]
                ),
            ),
            patch.object(
                recovery_repo,
                "list_overdue_planned_cases_for_farm",
                side_effect=lambda db, fid, today, *, for_update=False: (
                    store.op_log.append(("list_overdue_cases", for_update))
                    or [
                        c
                        for c in store.recovery_cases.values()
                        if c.farm_id == fid
                        and c.status == "planned"
                        and c.due_date is not None
                        and c.due_date < today
                    ]
                ),
            ),
            patch.object(
                recovery_repo,
                "list_pending_reminder_jobs_for_followup",
                side_effect=lambda db, fid, *, for_update=False: (
                    store.op_log.append(("list_pending_reminders", for_update))
                    or [
                        r
                        for r in store.reminder_jobs.values()
                        if r.followup_id == fid and r.status == "pending"
                    ]
                ),
            ),
            patch.object(
                recovery_repo,
                "get_reminder_job_by_id",
                side_effect=lambda db, rid: store.reminder_jobs.get(rid),
            ),
            patch.object(
                recovery_repo,
                "get_reminder_job_by_id_for_update",
                side_effect=lambda db, rid: store.reminder_jobs.get(rid),
            ),
            patch.object(
                recovery_repo,
                "get_reminder_job_by_idempotency_key",
                side_effect=lambda db, key: next(
                    (
                        r
                        for r in store.reminder_jobs.values()
                        if r.idempotency_key == key
                    ),
                    None,
                ),
            ),
            patch.object(
                recovery_repo,
                "list_farm_reminders",
                side_effect=lambda db, fid, *, limit, offset, status=None: (
                    (
                        rows := [
                            r
                            for r in store.reminder_jobs.values()
                            if r.farm_id == fid
                            and (status is None or r.status == status)
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                interventions_repo,
                "get_intervention_by_id",
                side_effect=lambda db, iid: store.interventions.get(iid),
            ),
            patch.object(
                interventions_repo,
                "get_intervention_by_id_for_update",
                side_effect=lambda db, iid: store.interventions.get(iid),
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
                interventions_repo,
                "get_drug_declaration_by_id",
                side_effect=lambda db, did: store.drug_declarations.get(did),
            ),
            patch.object(
                interventions_repo,
                "get_drug_declaration_by_id_for_update",
                side_effect=lambda db, did: store.drug_declarations.get(did),
            ),
            patch.object(
                interventions_repo,
                "list_farm_drug_declarations",
                side_effect=lambda db, fid, *, limit, offset, declaration_type=None, verification_status=None: (
                    (
                        rows := [
                            d
                            for d in store.drug_declarations.values()
                            if d.farm_id == fid
                            and (
                                declaration_type is None
                                or d.declaration_type == declaration_type
                            )
                            and (
                                verification_status is None
                                or d.verification_status == verification_status
                            )
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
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
