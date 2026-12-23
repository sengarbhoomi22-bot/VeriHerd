"""Real-PostgreSQL concurrency tests for M10 idempotency (marker: ``postgres``).

Requires ``TEST_DATABASE_URL`` pointing at a DISPOSABLE local PostgreSQL
database (never production/Supabase). The module creates the schema via
``Base.metadata.create_all`` plus a scratch ``m10_race_markers`` table used to
count business-mutation executions; it only writes ``users`` fixture rows
(FK target) and ``idempotency_keys``.

Run::

    TEST_DATABASE_URL=postgresql+psycopg://user:pass@127.0.0.1:5432/veriherd_test \
        pytest tests/test_idempotency_postgres.py -m postgres
"""

import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models.idempotency import IdempotencyKey
from app.models.identity import User
from app.services import idempotency as idem_svc

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        not TEST_DATABASE_URL,
        reason="TEST_DATABASE_URL not set; real PostgreSQL unavailable",
    ),
]

_engine = None
_Session = None


def _session() -> Session:
    assert _Session is not None
    return _Session()


def _make_user(db: Session) -> User:
    user = User(
        auth_subject=f"m10-{uuid.uuid4()}",
        full_name="M10 Test User",
        platform_role="standard",
        language_pref="en",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _request(key: str, *, path: str = "/m10/race", body=None):
    return idem_svc.build_idempotency_request(
        key=key,
        method="POST",
        path=path,
        query_items=[],
        payload=body if body is not None else {"n": 1},
        endpoint_scope="M10 TEST",
    )


def _markers(db: Session) -> int:
    return db.execute(
        text("SELECT count(*) FROM m10_race_markers")
    ).scalar_one()


def _seed_expired_key(db: Session, *, actor_id, key: str, request) -> IdempotencyKey:
    record = IdempotencyKey(
        actor_user_id=actor_id,
        idempotency_key=key,
        endpoint_scope=request.endpoint_scope,
        request_path=request.path,
        request_fingerprint=request.fingerprint,
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
        response_status=201,
        response_body={"seeded": True},
        completed_at=datetime.now(timezone.utc) - timedelta(hours=25),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def _run_race(workers: list) -> list:
    """Start all workers simultaneously and collect their result dicts."""
    barrier = threading.Barrier(len(workers))
    results: list[dict] = [dict() for _ in workers]
    threads = [
        threading.Thread(target=w, args=(barrier, results[i]))
        for i, w in enumerate(workers)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
        assert not t.is_alive(), "race worker deadlocked"
    return results


def _worker_acquire_complete(req, actor, delay: float, tag: str):
    """Acquire key -> mark 'business mutation' -> complete -> commit."""

    def worker(barrier, out):
        db = _session()
        try:
            barrier.wait(timeout=30)
            begin = idem_svc.begin_idempotent_request(
                db, actor=actor, request=req
            )
            if begin.replay_body is not None:
                out["replay"] = (begin.replay_status, begin.replay_body)
                db.rollback()
                return
            assert begin.record is not None, "expected key ownership"
            time.sleep(delay)  # hold txn open so the loser waits on the index
            db.execute(
                text("INSERT INTO m10_race_markers (t) VALUES (:t)"),
                {"t": tag},
            )
            idem_svc.complete_idempotency_record(
                db,
                begin.record,
                response_status=201,
                response_body={"winner": tag},
                resource_type="m10_marker",
                resource_id=uuid.uuid4(),
                farm_id=None,
            )
            db.commit()
            out["acquired"] = tag
        except Exception as exc:
            out["error"] = exc
            try:
                db.rollback()
            except Exception:
                pass
        finally:
            db.close()

    return worker


def _worker_acquire_rollback(req, actor, delay: float, acquired_event=None):
    """Acquire key -> mark mutation -> roll back without completing.

    When ``acquired_event`` is given it is set once the provisional row is
    held, so a contender can be released only after the lock is taken.
    """

    def worker(barrier, out):
        db = _session()
        try:
            barrier.wait(timeout=30)
            begin = idem_svc.begin_idempotent_request(
                db, actor=actor, request=req
            )
            if begin.replay_body is not None:
                out["replay"] = True
                db.rollback()
                return
            assert begin.record is not None, "expected key ownership"
            if acquired_event is not None:
                acquired_event.set()
            db.execute(text("INSERT INTO m10_race_markers (t) VALUES ('W')"))
            time.sleep(delay)
            db.rollback()
            out["rolled_back"] = True
        except Exception as exc:
            out["error"] = exc
            try:
                db.rollback()
            except Exception:
                pass
        finally:
            db.close()

    return worker


def _worker_acquire_complete_simple(req, actor, body_tag: str, wait_event=None):
    """Acquire key -> complete with a fixed body -> commit (no delay).

    When ``wait_event`` is given the worker blocks on it after the barrier so
    the intended lock holder deterministically wins the insert first.
    """

    def worker(barrier, out):
        db = _session()
        try:
            barrier.wait(timeout=30)
            if wait_event is not None:
                assert wait_event.wait(timeout=30), "acquired event never set"
            begin = idem_svc.begin_idempotent_request(
                db, actor=actor, request=req
            )
            if begin.replay_body is not None:
                out["replay"] = True
                db.rollback()
                return
            assert begin.record is not None, "expected key ownership"
            idem_svc.complete_idempotency_record(
                db,
                begin.record,
                response_status=201,
                response_body={body_tag: True},
                resource_type="m10_marker",
                resource_id=uuid.uuid4(),
                farm_id=None,
            )
            db.commit()
            out["acquired"] = True
        except Exception as exc:
            out["error"] = exc
            try:
                db.rollback()
            except Exception:
                pass
        finally:
            db.close()

    return worker


@pytest.fixture(scope="module")
def pg_engine():
    global _engine, _Session
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")
    _engine = create_engine(TEST_DATABASE_URL, pool_size=8)
    Base.metadata.create_all(_engine)
    with _engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS m10_race_markers ("
                "id uuid PRIMARY KEY DEFAULT gen_random_uuid(),"
                "t text NOT NULL,"
                "created_at timestamptz NOT NULL DEFAULT now())"
            )
        )
    _Session = sessionmaker(bind=_engine, expire_on_commit=False)
    yield _engine
    _engine.dispose()


@pytest.fixture(autouse=True)
def _clean_markers(pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text("DELETE FROM m10_race_markers"))


@pytest.fixture()
def pg_actor(pg_engine):
    db = _session()
    try:
        user = _make_user(db)
        yield SimpleNamespace(id=user.id)
    finally:
        db.close()


def _idem_rows(actor_id) -> list[IdempotencyKey]:
    db = _session()
    try:
        return list(
            db.execute(
                select(IdempotencyKey).where(
                    IdempotencyKey.actor_user_id == actor_id
                )
            ).scalars()
        )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Concurrency races
# ---------------------------------------------------------------------------


def test_concurrent_same_key_winner_commits_loser_replays(pg_actor) -> None:
    """Two connections, same new key: winner commits, loser replays."""
    key = f"race-win-{uuid.uuid4()}"
    req = _request(key)
    results = _run_race(
        [
            _worker_acquire_complete(req, pg_actor, 0.4, "A"),
            _worker_acquire_complete(req, pg_actor, 0.4, "B"),
        ]
    )
    for r in results:
        assert "error" not in r, r.get("error")
    winners = [r for r in results if r.get("acquired")]
    replayers = [r for r in results if "replay" in r]
    assert len(winners) == 1
    assert len(replayers) == 1
    status, body = replayers[0]["replay"]
    assert status == 201
    assert body == {"winner": winners[0]["acquired"]}

    db = _session()
    try:
        assert _markers(db) == 1  # exactly one business mutation
        rows = _idem_rows(pg_actor.id)
        assert len(rows) == 1
        assert rows[0].response_status == 201
        assert rows[0].completed_at is not None
    finally:
        db.close()


def test_concurrent_same_key_winner_rolls_back_loser_acquires(pg_actor) -> None:
    """Loser waits on the unique index, then acquires after winner rollback."""
    key = f"race-rb-{uuid.uuid4()}"
    req = _request(key)
    acquired = threading.Event()
    results = _run_race(
        [
            _worker_acquire_rollback(req, pg_actor, 0.4, acquired),
            _worker_acquire_complete_simple(
                req, pg_actor, "loser", wait_event=acquired
            ),
        ]
    )
    for r in results:
        assert "error" not in r, r.get("error")
    assert results[0].get("rolled_back")
    assert results[1].get("acquired")

    db = _session()
    try:
        # The rolled-back 'W' marker is gone; only committed state remains.
        assert _markers(db) == 0
        rows = _idem_rows(pg_actor.id)
        assert len(rows) == 1
        assert rows[0].response_body == {"loser": True}
    finally:
        db.close()


def test_expired_key_taker_commits_waiter_replays(pg_actor) -> None:
    """Two takers race an expired row; committed winner's row is replayed."""
    key = f"race-exp-{uuid.uuid4()}"
    req = _request(key)
    db = _session()
    try:
        _seed_expired_key(db, actor_id=pg_actor.id, key=key, request=req)
    finally:
        db.close()

    results = _run_race(
        [
            _worker_acquire_complete(req, pg_actor, 0.4, "A"),
            _worker_acquire_complete(req, pg_actor, 0.4, "B"),
        ]
    )
    for r in results:
        assert "error" not in r, r.get("error")
    winners = [r for r in results if r.get("acquired")]
    replayers = [r for r in results if "replay" in r]
    assert len(winners) == 1
    assert len(replayers) == 1
    status, body = replayers[0]["replay"]
    assert status == 201
    assert body == {"winner": winners[0]["acquired"]}

    rows = _idem_rows(pg_actor.id)
    live = [r for r in rows if r.completed_at is not None]
    # The expired seed was deleted; exactly one live replacement exists.
    assert len(live) == 1


def test_expired_key_taker_rolls_back_waiter_acquires(pg_actor) -> None:
    """If the expired-key taker rolls back, the waiter safely acquires."""
    key = f"race-exprb-{uuid.uuid4()}"
    req = _request(key)
    db = _session()
    try:
        _seed_expired_key(db, actor_id=pg_actor.id, key=key, request=req)
    finally:
        db.close()

    acquired = threading.Event()
    results = _run_race(
        [
            _worker_acquire_rollback(req, pg_actor, 0.4, acquired),
            _worker_acquire_complete_simple(
                req, pg_actor, "waiter", wait_event=acquired
            ),
        ]
    )
    for r in results:
        assert "error" not in r, r.get("error")
    assert results[0].get("rolled_back")
    assert results[1].get("acquired")

    rows = _idem_rows(pg_actor.id)
    live = [r for r in rows if r.completed_at is not None]
    assert len(live) == 1
    assert live[0].response_body == {"waiter": True}


def test_provisional_row_removed_on_rollback(pg_actor) -> None:
    """A rolled-back transaction leaves no idempotency_keys row behind."""
    key = f"race-prov-{uuid.uuid4()}"
    db = _session()
    try:
        begin = idem_svc.begin_idempotent_request(
            db, actor=pg_actor, request=_request(key)
        )
        assert begin.record is not None
        db.rollback()
    finally:
        db.close()
    assert _idem_rows(pg_actor.id) == []


def test_session_recovers_after_real_db_failure(pg_actor) -> None:
    """CHECK-violation mid-transaction -> rollback -> session reusable."""
    key = f"race-fail-{uuid.uuid4()}"
    req = _request(key)
    db = _session()
    try:
        begin = idem_svc.begin_idempotent_request(
            db, actor=pg_actor, request=req
        )
        assert begin.record is not None
        # Partial completion violates ck_idempotency_keys_response_complete.
        begin.record.response_status = 201
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        # Same key acquires cleanly on the recovered session.
        begin2 = idem_svc.begin_idempotent_request(
            db, actor=pg_actor, request=req
        )
        assert begin2.record is not None
        idem_svc.complete_idempotency_record(
            db,
            begin2.record,
            response_status=201,
            response_body={"recovered": True},
            resource_type="m10_marker",
            resource_id=uuid.uuid4(),
            farm_id=None,
        )
        db.commit()
    finally:
        db.close()
    rows = _idem_rows(pg_actor.id)
    assert len(rows) == 1
    assert rows[0].response_body == {"recovered": True}


def test_check_constraint_rejects_partial_completion(pg_actor) -> None:
    """PostgreSQL itself rejects a partially-populated response triple."""
    key = f"race-ck-{uuid.uuid4()}"
    db = _session()
    try:
        begin = idem_svc.begin_idempotent_request(
            db, actor=pg_actor, request=_request(key)
        )
        assert begin.record is not None
        begin.record.response_status = 201  # body + completed_at stay NULL
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()
    assert _idem_rows(pg_actor.id) == []
