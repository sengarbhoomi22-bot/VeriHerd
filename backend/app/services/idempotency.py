"""General HTTP idempotency support for opted-in mutation endpoints (M10).

Design (approved v3):
- `UNIQUE (actor_user_id, idempotency_key)` scopes one logical request per
  actor; `endpoint_scope`/`request_path`/`request_fingerprint` are validation
  metadata compared on conflict.
- The provisional row, business mutation, audit events, and stored response
  commit in the caller service's single transaction.
- `INSERT ... ON CONFLICT DO NOTHING` arbitrates concurrent same-key requests
  via the unique index; the loser observes the committed winner and replays.
- Expired rows may be taken over through a bounded delete-and-reinsert loop.
- Replay never trusts the key: the calling service must re-run its current
  authorization before raising `IdempotentReplay`.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional
from urllib.parse import urlencode
import uuid

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.idempotency import IdempotencyKey
from app.models.identity import User
from app.repositories import idempotency as idem_repo
from app.services.exceptions import ConflictError, UnprocessableError

IDEMPOTENCY_HEADER = "Idempotency-Key"
_MAX_KEY_LENGTH = 200
_KEY_TTL = timedelta(hours=24)
_MAX_ACQUIRE_ATTEMPTS = 3


class IdempotentReplay(Exception):
    """Carries the stored response of a previously completed idempotent request.

    Not a `ServiceError`: endpoints catch it separately and return
    `JSONResponse(status_code, body)` preserving the original result.
    """

    def __init__(self, status_code: int, body: dict[str, Any]) -> None:
        super().__init__(f"Idempotent replay of stored response ({status_code}).")
        self.status_code = status_code
        self.body = body


@dataclass(frozen=True)
class IdempotencyRequest:
    """Validated client idempotency context for one logical mutation."""

    key: str
    method: str
    path: str
    query: str
    body_canonical: str
    endpoint_scope: str
    fingerprint: str


@dataclass
class IdempotencyBegin:
    """Result of key acquisition: provisional record or replay candidate."""

    record: Optional[IdempotencyKey] = None
    replay_status: Optional[int] = None
    replay_body: Optional[dict[str, Any]] = None


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def canonical_body(payload: Any) -> str:
    """Canonical JSON for the validated request payload.

    `None` (absent body) serializes to `""`, distinct from a JSON `null` body.
    """
    if payload is None:
        return ""
    if isinstance(payload, BaseModel):
        return _canonical_json(payload.model_dump(mode="json"))
    return _canonical_json(payload)


def canonical_query(query_items: Iterable[tuple[str, str]]) -> str:
    """Deterministic query string preserving duplicate parameters."""
    return urlencode(sorted(query_items))


def compute_fingerprint(
    *,
    method: str,
    path: str,
    query: str,
    body_canonical: str,
) -> str:
    """SHA-256 over method, concrete path, canonical query, and body."""
    raw = "\n".join([method.upper(), path, query, body_canonical])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_idempotency_request(
    *,
    key: str,
    method: str,
    path: str,
    query_items: Iterable[tuple[str, str]],
    payload: Any,
    endpoint_scope: str,
) -> IdempotencyRequest:
    """Validate the client key and compute the request fingerprint."""
    if not key or not key.strip() or len(key) > _MAX_KEY_LENGTH:
        raise UnprocessableError(
            "Idempotency-Key must be a non-empty string of at most "
            f"{_MAX_KEY_LENGTH} characters."
        )
    query = canonical_query(query_items)
    body = canonical_body(payload)
    return IdempotencyRequest(
        key=key,
        method=method.upper(),
        path=path,
        query=query,
        body_canonical=body,
        endpoint_scope=endpoint_scope,
        fingerprint=compute_fingerprint(
            method=method, path=path, query=query, body_canonical=body
        ),
    )


def _begin_from_existing(
    existing: IdempotencyKey, request: IdempotencyRequest
) -> IdempotencyBegin:
    """Compare a committed record; replay on match, 409 on mismatch.

    The stored record is returned alongside the replay candidate so the
    calling service can re-run authorization against the farm that owns the
    stored response (`record.farm_id`), not merely the request's current
    resource location.
    """
    if (
        existing.endpoint_scope == request.endpoint_scope
        and existing.request_path == request.path
        and existing.request_fingerprint == request.fingerprint
    ):
        if (
            existing.response_status is None
            or existing.response_body is None
            or existing.completed_at is None
        ):
            # All-NULL triple committed despite the CHECK constraint;
            # treat as contention rather than replaying an empty body.
            raise ConflictError(
                "Idempotency-Key request is temporarily contended; "
                "please retry."
            )
        return IdempotencyBegin(
            record=existing,
            replay_status=existing.response_status,
            replay_body=existing.response_body,
        )
    raise ConflictError(
        "Idempotency-Key was already used for a different request."
    )


def begin_idempotent_request(
    db: Session,
    *,
    actor: User,
    request: IdempotencyRequest,
) -> IdempotencyBegin:
    """Acquire the key or return a replay candidate for the same request.

    Returns `IdempotencyBegin(record=...)` when this request owns the key
    (provisional row staged in the current transaction), or
    `IdempotencyBegin(replay_status=..., replay_body=...)` when a committed
    matching record exists. Raises `ConflictError` on fingerprint/scope/path
    mismatch or when bounded contention is exhausted.
    """
    expires_at = datetime.now(timezone.utc) + _KEY_TTL
    for _ in range(_MAX_ACQUIRE_ATTEMPTS):
        new_id = idem_repo.insert_idempotency_key(
            db,
            actor_user_id=actor.id,
            idempotency_key=request.key,
            endpoint_scope=request.endpoint_scope,
            request_path=request.path,
            request_fingerprint=request.fingerprint,
            expires_at=expires_at,
        )
        if new_id is not None:
            record = idem_repo.get_idempotency_key_by_id(db, new_id)
            if record is None:  # pragma: no cover - defensive
                raise ConflictError("Idempotency record could not be staged.")
            return IdempotencyBegin(record=record)

        existing = idem_repo.get_idempotency_key(db, actor.id, request.key)
        if existing is None:
            continue

        now = datetime.now(timezone.utc)
        if existing.expires_at > now:
            return _begin_from_existing(existing, request)

        if idem_repo.delete_expired_idempotency_key(
            db, existing.id, now=now
        ):
            continue

        fresh = idem_repo.get_idempotency_key(db, actor.id, request.key)
        if fresh is None:
            continue
        if fresh.id == existing.id and fresh.expires_at <= now:
            continue
        return _begin_from_existing(fresh, request)

    raise ConflictError(
        "Idempotency-Key request is temporarily contended; please retry."
    )


def complete_idempotency_record(
    db: Session,
    record: IdempotencyKey,
    *,
    response_status: int,
    response_body: dict[str, Any],
    resource_type: Optional[str],
    resource_id: Optional[uuid.UUID],
    farm_id: Optional[uuid.UUID],
) -> None:
    """Populate the response triple on the provisional record before commit."""
    idem_repo.complete_idempotency_key(
        record,
        response_status=response_status,
        response_body=response_body,
        resource_type=resource_type,
        resource_id=resource_id,
        farm_id=farm_id,
        completed_at=datetime.now(timezone.utc),
    )
    db.flush()
