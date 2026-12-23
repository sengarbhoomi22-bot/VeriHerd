"""Unit tests for M10 idempotency fingerprinting and key lifecycle.

These tests exercise `app.services.idempotency` against in-memory repository
doubles — no database is involved. Real PostgreSQL concurrency coverage lives
in `test_idempotency_postgres.py`.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import uuid

import pytest

from app.models.idempotency import IdempotencyKey
from app.services import idempotency as idem
from app.services.exceptions import ConflictError, UnprocessableError
from tests.idempotency_fakes import make_idem_fakes


def _store():
    return SimpleNamespace(idempotency_keys={})


def _db():
    class _Db:
        def __init__(self) -> None:
            self._pending: list = []

        def add(self, obj) -> None:
            self._pending.append(obj)

        def flush(self) -> None:
            pass

    return _Db()


def _actor():
    return SimpleNamespace(id=uuid.uuid4())


def _request(**overrides):
    base = dict(
        key="key-1",
        method="POST",
        path="/api/v1/animals/111/reproductive-events",
        query_items=[],
        payload={"event_type": "calving", "occurred_at": "2024-01-01T00:00:00Z"},
        endpoint_scope="POST /api/v1/animals/{animal_id}/reproductive-events",
    )
    base.update(overrides)
    return idem.build_idempotency_request(**base)


def _completed_record(request, *, actor_id, farm_id=None):
    return IdempotencyKey(
        id=uuid.uuid4(),
        actor_user_id=actor_id,
        idempotency_key=request.key,
        endpoint_scope=request.endpoint_scope,
        request_path=request.path,
        request_fingerprint=request.fingerprint,
        farm_id=farm_id,
        resource_type="reproductive_event",
        resource_id=uuid.uuid4(),
        response_status=201,
        response_body={"id": str(uuid.uuid4())},
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        completed_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Fingerprint / canonicalization
# ---------------------------------------------------------------------------


def test_fingerprint_key_order_and_whitespace_insensitive() -> None:
    p1 = {"event_type": "calving", "occurred_at": "2024-01-01T00:00:00Z"}
    p2 = {"occurred_at": "2024-01-01T00:00:00Z", "event_type": "calving"}
    r1 = _request(payload=p1)
    r2 = _request(payload=p2)
    assert r1.fingerprint == r2.fingerprint


def test_fingerprint_unicode_deterministic() -> None:
    payload = {"notes": "Bőhémia 🐄 résumé"}
    r1 = _request(payload=payload)
    r2 = _request(payload=payload)
    assert r1.fingerprint == r2.fingerprint
    assert len(r1.fingerprint) == 64


def test_fingerprint_differs_on_method_path_query_body() -> None:
    base = _request()
    variants = [
        _request(method="PUT"),
        _request(path="/api/v1/animals/222/reproductive-events"),
        _request(query_items=[("x", "1")]),
        _request(payload={"event_type": "service_ai"}),
    ]
    for v in variants:
        assert v.fingerprint != base.fingerprint


def test_canonical_query_sorts_and_preserves_duplicates() -> None:
    q1 = idem.canonical_query([("b", "2"), ("a", "1"), ("b", "3")])
    q2 = idem.canonical_query([("a", "1"), ("b", "3"), ("b", "2")])
    # Tuple sort normalizes ordering; both `b` values are preserved.
    assert q1 == "a=1&b=2&b=3"
    assert q2 == q1


def test_absent_body_distinct_from_json_null() -> None:
    assert idem.canonical_body(None) == ""
    assert idem.canonical_body({"x": None}) != ""
    assert "null" in idem.canonical_body({"x": None})


def test_invalid_key_rejected() -> None:
    for bad in ("", "   ", "x" * 201):
        with pytest.raises(UnprocessableError):
            _request(key=bad)


def test_max_length_key_accepted() -> None:
    req = _request(key="k" * 200)
    assert req.key == "k" * 200


# ---------------------------------------------------------------------------
# Key lifecycle (in-memory repo doubles)
# ---------------------------------------------------------------------------


def _patched(monkeypatch, store):
    fakes = make_idem_fakes(store)
    monkeypatch.setattr(idem.idem_repo, "insert_idempotency_key", fakes["insert"])
    monkeypatch.setattr(
        idem.idem_repo, "get_idempotency_key_by_id", fakes["get_by_id"]
    )
    monkeypatch.setattr(
        idem.idem_repo, "get_idempotency_key", fakes["get_by_pair"]
    )
    monkeypatch.setattr(
        idem.idem_repo, "delete_expired_idempotency_key", fakes["delete_expired"]
    )
    monkeypatch.setattr(
        idem.idem_repo, "complete_idempotency_key", fakes["complete"]
    )
    return fakes


def test_begin_acquires_new_key(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    db = _db()
    actor = _actor()
    req = _request()

    begin = idem.begin_idempotent_request(db, actor=actor, request=req)
    assert begin.record is not None
    assert begin.replay_body is None
    assert begin.record.actor_user_id == actor.id
    assert begin.record.request_fingerprint == req.fingerprint


def test_begin_replays_completed_match(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    actor = _actor()
    req = _request()
    rec = _completed_record(req, actor_id=actor.id)
    store.idempotency_keys[rec.id] = rec

    begin = idem.begin_idempotent_request(_db(), actor=actor, request=req)
    assert begin.record is rec
    assert begin.replay_status == 201
    assert begin.replay_body == rec.response_body


def test_begin_rejects_fingerprint_mismatch(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    actor = _actor()
    req = _request()
    rec = _completed_record(req, actor_id=actor.id)
    store.idempotency_keys[rec.id] = rec

    different = _request(payload={"event_type": "service_ai"})
    with pytest.raises(ConflictError):
        idem.begin_idempotent_request(_db(), actor=actor, request=different)


def test_begin_rejects_path_mismatch(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    actor = _actor()
    req = _request()
    rec = _completed_record(req, actor_id=actor.id)
    store.idempotency_keys[rec.id] = rec

    other_path = _request(path="/api/v1/animals/999/reproductive-events")
    with pytest.raises(ConflictError):
        idem.begin_idempotent_request(_db(), actor=actor, request=other_path)


def test_begin_rejects_scope_mismatch(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    actor = _actor()
    req = _request()
    rec = _completed_record(req, actor_id=actor.id)
    store.idempotency_keys[rec.id] = rec

    other_scope = _request(
        endpoint_scope="POST /api/v1/farms/{farm_id}/field-checks"
    )
    with pytest.raises(ConflictError):
        idem.begin_idempotent_request(_db(), actor=actor, request=other_scope)


def test_different_actor_same_key_is_independent(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    actor_a = _actor()
    actor_b = _actor()
    req = _request()
    rec = _completed_record(req, actor_id=actor_a.id)
    store.idempotency_keys[rec.id] = rec

    begin = idem.begin_idempotent_request(_db(), actor=actor_b, request=req)
    assert begin.record is not None
    assert begin.record.actor_user_id == actor_b.id
    assert begin.replay_body is None


def test_expired_key_takeover(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    actor = _actor()
    req = _request()
    rec = _completed_record(req, actor_id=actor.id)
    rec.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    store.idempotency_keys[rec.id] = rec

    begin = idem.begin_idempotent_request(_db(), actor=actor, request=req)
    assert begin.record is not None
    assert begin.record.id != rec.id
    assert rec.id not in store.idempotency_keys


def test_contention_bound_exceeded(monkeypatch) -> None:
    store = _store()
    _patched(monkeypatch, store)
    # Insert always conflicts and the existing row is never visible: the
    # bounded acquisition loop must exhaust and raise a controlled 409.
    monkeypatch.setattr(
        idem.idem_repo, "insert_idempotency_key", lambda *a, **k: None
    )
    monkeypatch.setattr(
        idem.idem_repo, "get_idempotency_key", lambda *a, **k: None
    )

    with pytest.raises(ConflictError):
        idem.begin_idempotent_request(
            _db(), actor=_actor(), request=_request()
        )


def test_complete_populates_response_triple() -> None:
    store = _store()
    fakes = make_idem_fakes(store)
    db = _db()
    record = IdempotencyKey(
        id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        idempotency_key="k",
        endpoint_scope="s",
        request_path="/p",
        request_fingerprint="f" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        created_at=datetime.now(timezone.utc),
    )
    fakes["complete"](
        record,
        response_status=201,
        response_body={"ok": True},
        farm_id=uuid.uuid4(),
        resource_type="reproductive_event",
        resource_id=uuid.uuid4(),
        completed_at=datetime.now(timezone.utc),
    )
    assert record.response_status == 201
    assert record.response_body == {"ok": True}
    assert record.completed_at is not None
