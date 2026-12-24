"""Isolated in-memory transactional doubles for Step 4 unit/API tests.

IMPORTANT: These doubles do NOT connect to PostgreSQL and cannot simulate true
multi-connection row-lock contention or DB-enforced composite FKs. Live
PostgreSQL integration tests remain required once `DATABASE_URL` is configured.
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
from app.models.animals import Animal
from app.models.audit import AuditLog
from app.models.idempotency import IdempotencyKey
from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)
from app.models.passports import FieldCheck, PassportConsent, WelfarePassport
from app.models.traceability import (
    BatchFarmShare,
    CooperativeBonusRun,
    FarmBonusLine,
    MilkBatch,
)
from app.models.welfare import WelfareRuleVersion, WelfareTier
from app.repositories import animals as animals_repo
from app.repositories import audit as audit_repo
from app.repositories import idempotency as idem_repo
from app.repositories import identity as identity_repo
from app.repositories import interventions as interventions_repo
from app.repositories import media as media_repo
from app.repositories import passports as passports_repo
from app.repositories import recovery as recovery_repo
from app.repositories import traceability as trace_repo
from app.repositories import welfare as welfare_repo
from tests.idempotency_fakes import (
    make_idem_fakes,
    persist_pending_idempotency,
)

TEST_SUPABASE_URL = "https://example-project.supabase.co"
TEST_ISSUER = f"{TEST_SUPABASE_URL}/auth/v1"
TEST_AUDIENCE = "authenticated"
TEST_KID = "step4-test-key"


class Step4Store:
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.cooperatives: dict[uuid.UUID, Cooperative] = {}
        self.farms: dict[uuid.UUID, Farm] = {}
        self.farm_memberships: dict[uuid.UUID, FarmMembership] = {}
        self.coop_memberships: dict[uuid.UUID, CooperativeMembership] = {}
        self.animals: dict[uuid.UUID, Animal] = {}
        self.rule_versions: dict[uuid.UUID, WelfareRuleVersion] = {}
        self.welfare_tiers: dict[uuid.UUID, WelfareTier] = {}
        self.field_checks: dict[uuid.UUID, FieldCheck] = {}
        self.passports: dict[uuid.UUID, WelfarePassport] = {}
        self.consents: dict[uuid.UUID, PassportConsent] = {}
        self.bonus_runs: dict[uuid.UUID, CooperativeBonusRun] = {}
        self.bonus_lines: dict[uuid.UUID, FarmBonusLine] = {}
        self.milk_batches: dict[uuid.UUID, MilkBatch] = {}
        self.batch_shares: dict[uuid.UUID, BatchFarmShare] = {}
        self.audit_logs: list[AuditLog] = []
        self.idempotency_keys: dict[uuid.UUID, IdempotencyKey] = {}
        self.fail_on_audit_add = False

    def snapshot(self) -> dict[str, Any]:
        return {k: copy.deepcopy(v) for k, v in self.__dict__.items() if k != "fail_on_audit_add"}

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

    def make_coop(self, *, name: str, code: str) -> Cooperative:
        now = datetime.now(timezone.utc)
        c = Cooperative(
            id=uuid.uuid4(),
            name=name,
            code=code,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self.cooperatives[c.id] = c
        return c

    def make_coop_membership(
        self,
        *,
        user: User,
        coop: Cooperative,
        role: str = "coop_admin",
    ) -> CooperativeMembership:
        now = datetime.now(timezone.utc)
        m = CooperativeMembership(
            id=uuid.uuid4(),
            user_id=user.id,
            cooperative_id=coop.id,
            membership_role=role,
            status="active",
            granted_by_user_id=user.id,
            created_at=now,
            updated_at=now,
        )
        self.coop_memberships[m.id] = m
        return m

    def make_farm(self, *, name: str, coop: Cooperative | None = None) -> Farm:
        now = datetime.now(timezone.utc)
        f = Farm(
            id=uuid.uuid4(),
            cooperative_id=coop.id if coop else None,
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

    def make_animal(self, *, farm: Farm, created_by: User) -> Animal:
        now = datetime.now(timezone.utc)
        a = Animal(
            id=uuid.uuid4(),
            current_farm_id=farm.id,
            species="cow",
            sex="female",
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


class _FakeSession:
    def __init__(self, store: Step4Store) -> None:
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
            if isinstance(obj, WelfareRuleVersion):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.rule_versions[obj.id] = obj
            elif isinstance(obj, WelfareTier):
                obj.calculated_at = obj.calculated_at or now
                self.store.welfare_tiers[obj.id] = obj
            elif isinstance(obj, FieldCheck):
                obj.created_at = obj.created_at or now
                self.store.field_checks[obj.id] = obj
            elif isinstance(obj, WelfarePassport):
                obj.generated_at = obj.generated_at or now
                self.store.passports[obj.id] = obj
            elif isinstance(obj, PassportConsent):
                obj.granted_at = obj.granted_at or now
                self.store.consents[obj.id] = obj
            elif isinstance(obj, CooperativeBonusRun):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.bonus_runs[obj.id] = obj
            elif isinstance(obj, FarmBonusLine):
                obj.created_at = obj.created_at or now
                self.store.bonus_lines[obj.id] = obj
            elif isinstance(obj, MilkBatch):
                obj.created_at = obj.created_at or now
                obj.updated_at = now
                self.store.milk_batches[obj.id] = obj
            elif isinstance(obj, BatchFarmShare):
                obj.created_at = obj.created_at or now
                self.store.batch_shares[obj.id] = obj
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
def wired_step4_app(store: Step4Store):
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
                identity_repo,
                "get_active_cooperative_by_id",
                side_effect=lambda db, cid: (
                    c if (c := store.cooperatives.get(cid)) and c.is_active else None
                ),
            ),
            patch.object(
                identity_repo,
                "get_cooperative_membership",
                side_effect=lambda db, uid, cid: next(
                    (
                        m
                        for m in store.coop_memberships.values()
                        if m.user_id == uid and m.cooperative_id == cid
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
                welfare_repo,
                "get_rule_version_by_id",
                side_effect=lambda db, rid: store.rule_versions.get(rid),
            ),
            patch.object(
                welfare_repo,
                "get_rule_version_by_id_for_update",
                side_effect=lambda db, rid: store.rule_versions.get(rid),
            ),
            patch.object(
                welfare_repo,
                "get_rule_version_by_code",
                side_effect=lambda db, code: next(
                    (r for r in store.rule_versions.values() if r.version_code == code),
                    None,
                ),
            ),
            patch.object(
                welfare_repo,
                "list_rule_versions",
                side_effect=lambda db, *, approved_only, limit, offset: (
                    (
                        rows := [
                            r
                            for r in store.rule_versions.values()
                            if (not approved_only or r.status == "approved")
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                welfare_repo,
                "get_welfare_tier_by_id",
                side_effect=lambda db, tid: store.welfare_tiers.get(tid),
            ),
            patch.object(
                welfare_repo,
                "list_farm_welfare_tiers",
                side_effect=lambda db, fid, *, limit, offset: (
                    (
                        rows := [
                            t for t in store.welfare_tiers.values() if t.farm_id == fid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                passports_repo,
                "list_farm_field_checks",
                side_effect=lambda db, fid, *, limit, offset: (
                    (
                        rows := [
                            fc for fc in store.field_checks.values() if fc.farm_id == fid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                passports_repo,
                "get_passport_by_id",
                side_effect=lambda db, pid: store.passports.get(pid),
            ),
            patch.object(
                passports_repo,
                "get_consent_by_id_for_update",
                side_effect=lambda db, cid: store.consents.get(cid),
            ),
            patch.object(
                passports_repo,
                "get_valid_consent_for_actor",
                side_effect=lambda db, *, passport_id, actor_user_id, actor_farm_ids, now: next(
                    (
                        c
                        for c in store.consents.values()
                        if c.passport_id == passport_id
                        and c.status == "active"
                        and c.revoked_at is None
                        and (c.expires_at is None or c.expires_at > now)
                        and (
                            c.recipient_user_id == actor_user_id
                            or (
                                c.recipient_farm_id is not None
                                and c.recipient_farm_id in actor_farm_ids
                            )
                        )
                    ),
                    None,
                ),
            ),
            patch.object(
                trace_repo,
                "get_bonus_run_by_id",
                side_effect=lambda db, rid: store.bonus_runs.get(rid),
            ),
            patch.object(
                trace_repo,
                "get_bonus_run_by_id_for_update",
                side_effect=lambda db, rid: store.bonus_runs.get(rid),
            ),
            patch.object(
                trace_repo,
                "list_cooperative_bonus_runs",
                side_effect=lambda db, cid, *, limit, offset: (
                    (
                        rows := [
                            r
                            for r in store.bonus_runs.values()
                            if r.cooperative_id == cid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                trace_repo,
                "list_bonus_lines_for_run",
                side_effect=lambda db, rid: [
                    ln for ln in store.bonus_lines.values() if ln.bonus_run_id == rid
                ],
            ),
            patch.object(
                trace_repo,
                "get_milk_batch_by_id",
                side_effect=lambda db, bid: store.milk_batches.get(bid),
            ),
            patch.object(
                trace_repo,
                "get_milk_batch_by_id_for_update",
                side_effect=lambda db, bid: store.milk_batches.get(bid),
            ),
            patch.object(
                trace_repo,
                "get_published_batch_by_qr_code",
                side_effect=lambda db, code: next(
                    (
                        b
                        for b in store.milk_batches.values()
                        if b.public_qr_code == code and b.status == "published"
                    ),
                    None,
                ),
            ),
            patch.object(
                trace_repo,
                "list_cooperative_milk_batches",
                side_effect=lambda db, cid, *, limit, offset: (
                    (
                        rows := [
                            b
                            for b in store.milk_batches.values()
                            if b.cooperative_id == cid
                        ]
                    )[offset : offset + limit],
                    len(rows),
                ),
            ),
            patch.object(
                trace_repo,
                "list_shares_for_batch",
                side_effect=lambda db, bid: [
                    s for s in store.batch_shares.values() if s.batch_id == bid
                ],
            ),
            patch.object(recovery_repo, "get_recovery_case_by_id", return_value=None),
            patch.object(
                interventions_repo, "get_drug_declaration_by_id", return_value=None
            ),
            patch.object(media_repo, "get_active_media_file_for_farm", return_value=None),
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
