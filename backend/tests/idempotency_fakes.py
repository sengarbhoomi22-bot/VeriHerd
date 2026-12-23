"""Shared in-memory doubles for the M10 idempotency repository.

These helpers give the Step 2/3/4 fake sessions enough fidelity to exercise
the service-owned idempotency lifecycle: pending objects are only persisted
on flush/commit and discarded on rollback, mirroring the real transaction.
They do NOT simulate PostgreSQL row locks, ``ON CONFLICT`` waits, or CHECK
constraint enforcement — see ``test_idempotency_postgres.py`` for the real
concurrency coverage.
"""

from datetime import datetime, timezone
from typing import Any, Callable
import uuid

from app.models.idempotency import IdempotencyKey


def _aware_now() -> datetime:
    return datetime.now(timezone.utc)


def _find(store: Any, db: Any, pred: Callable[[IdempotencyKey], bool]):
    """Locate a key row in the session's pending set first, then the store."""
    for obj in getattr(db, "_pending", []):
        if isinstance(obj, IdempotencyKey) and pred(obj):
            return obj
    return next(
        (k for k in store.idempotency_keys.values() if pred(k)), None
    )


def insert_idempotency_key(
    store: Any,
    db: Any,
    *,
    actor_user_id: uuid.UUID,
    idempotency_key: str,
    endpoint_scope: str,
    request_path: str,
    request_fingerprint: str,
    expires_at: datetime,
) -> uuid.UUID | None:
    existing = _find(
        store,
        db,
        lambda k: k.actor_user_id == actor_user_id
        and k.idempotency_key == idempotency_key,
    )
    if existing is not None:
        return None
    record = IdempotencyKey(
        id=uuid.uuid4(),
        actor_user_id=actor_user_id,
        idempotency_key=idempotency_key,
        endpoint_scope=endpoint_scope,
        request_path=request_path,
        request_fingerprint=request_fingerprint,
        expires_at=expires_at,
        created_at=_aware_now(),
    )
    db.add(record)
    return record.id


def make_idem_fakes(store: Any):
    """Return repo-function side effects bound to ``store``."""

    def _get_by_id(db: Any, key_id: uuid.UUID):
        for obj in getattr(db, "_pending", []):
            if isinstance(obj, IdempotencyKey) and obj.id == key_id:
                return obj
        return store.idempotency_keys.get(key_id)

    def _get_by_pair(db: Any, actor_user_id: uuid.UUID, idempotency_key: str):
        return _find(
            store,
            db,
            lambda k: k.actor_user_id == actor_user_id
            and k.idempotency_key == idempotency_key,
        )

    def _delete_expired(db: Any, key_id: uuid.UUID, now: datetime) -> bool:
        record = _get_by_id(db, key_id)
        if record is None or record.expires_at is None:
            return False
        if record.expires_at > now:
            return False
        if record in getattr(db, "_pending", []):
            db._pending.remove(record)
        else:
            store.idempotency_keys.pop(record.id, None)
        return True

    def _complete(
        record: IdempotencyKey,
        *,
        response_status: int,
        response_body: dict,
        farm_id: uuid.UUID | None,
        resource_type: str | None,
        resource_id: uuid.UUID | None,
        completed_at: datetime,
    ) -> None:
        record.response_status = response_status
        record.response_body = response_body
        record.farm_id = farm_id
        record.resource_type = resource_type
        record.resource_id = resource_id
        record.completed_at = completed_at

    return {
        "insert": lambda db, **kw: insert_idempotency_key(store, db, **kw),
        "get_by_id": _get_by_id,
        "get_by_pair": _get_by_pair,
        "delete_expired": _delete_expired,
        "complete": _complete,
    }


def persist_pending_idempotency(db: Any, store: Any) -> None:
    """Flush hook: move pending IdempotencyKey rows into the store."""
    for obj in getattr(db, "_pending", []):
        if isinstance(obj, IdempotencyKey):
            store.idempotency_keys[obj.id] = obj


def snapshot_idempotency(store: Any) -> dict:
    return {"idempotency_keys": dict(store.idempotency_keys)}


def restore_idempotency(store: Any, snap: dict) -> None:
    store.idempotency_keys = snap["idempotency_keys"]
