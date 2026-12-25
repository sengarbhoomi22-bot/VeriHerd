"""Real-PostgreSQL HTTP-level concurrency tests for M10 Idempotency.

This module tests idempotency at the FastAPI HTTP/ASGI layer using:
- Real FastAPI routes and middleware
- Real PostgreSQL database via TEST_DATABASE_URL
- Independent database sessions for each concurrent request
- Actual HTTP requests through FastAPI's TestClient

Run:
    TEST_DATABASE_URL=postgresql+psycopg://user:pass@127.0.0.1:5432/veriherd_test \
        pytest tests/test_idempotency_http_postgres.py -m postgres -v
"""

import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.main import app as main_app
from app.models.animals import Animal
from app.models.identity import Farm, FarmMembership, User
from app.models.recovery import RecoveryCase
from app.models.reproduction import ReproductiveEvent
from app.services import recovery as recovery_svc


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
_test_clients = []  # Track test clients for cleanup


def _session() -> Session:
    assert _Session is not None
    return _Session()


def _create_test_user(db: Session, auth_subject: str, role: str = "standard") -> User:
    """Create a test user with the given auth_subject."""
    user = User(
        auth_subject=auth_subject,
        full_name=f"Test User {auth_subject}",
        platform_role=role,
        language_pref="en",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _create_farm(db: Session, name: str = "Test Farm") -> Farm:
    """Create a test farm."""
    farm = Farm(
        name=name,
        housing_type="tied",
        is_active=True,
    )
    db.add(farm)
    db.commit()
    db.refresh(farm)
    return farm


def _create_farm_membership(
    db: Session, user: User, farm: Farm, role: str, granted_by: User = None
) -> FarmMembership:
    """Create a farm membership for the user."""
    granted_by = granted_by or user
    membership = FarmMembership(
        user_id=user.id,
        farm_id=farm.id,
        membership_role=role,
        status="active",
        granted_by_user_id=granted_by.id,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


def _create_animal(db: Session, farm: Farm, created_by: User, species: str = "cow", sex: str = "female") -> Animal:
    """Create a test animal."""
    animal = Animal(
        current_farm_id=farm.id,
        species=species,
        sex=sex,
        status="active",
        dob_is_estimated=False,
        death_verification_status="not_applicable",
        created_by_user_id=created_by.id,
        version=1,
    )
    db.add(animal)
    db.commit()
    db.refresh(animal)
    return animal


def _create_reproductive_event(
    db: Session, animal: Animal, farm: Farm, created_by: User
) -> ReproductiveEvent:
    """Create a reproductive event for testing."""
    event = ReproductiveEvent(
        animal_id=animal.id,
        farm_id=farm.id,
        event_type="calving",
        occurred_at=datetime.now(timezone.utc) - timedelta(days=10),
        created_by_user_id=created_by.id,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def _create_recovery_case(
    db: Session, event: ReproductiveEvent, farm: Farm, created_by: User, vet: User
) -> RecoveryCase:
    """Create a recovery case for testing."""
    case = RecoveryCase(
        linked_event_id=event.id,
        animal_id=event.animal_id,
        farm_id=farm.id,
        opened_at=datetime.now(timezone.utc) - timedelta(days=5),
        due_date=datetime.now(timezone.utc).date() + timedelta(days=5),
        assigned_vet_id=vet.id,
        status="planned",
        version=1,
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


def _make_auth_header(sub: str) -> dict:
    """Create authorization header with JWT token for the given subject.

    Note: This creates a mock JWT for testing. In real tests, this would
    need to match the Supabase JWT format. For HTTP-level tests without
    real Supabase, we override the dependency.
    """
    # Return a mock token - actual verification will be overridden in tests
    return {"Authorization": f"Bearer mock-token-{sub}"}


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture(scope="module")
def pg_engine():
    """Create PostgreSQL engine for the test database."""
    global _engine, _Session
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")

    _engine = create_engine(TEST_DATABASE_URL, pool_size=10, max_overflow=20)
    Base.metadata.create_all(_engine)
    _Session = sessionmaker(bind=_engine, expire_on_commit=False)

    yield _engine

    _engine.dispose()


@pytest.fixture(autouse=True)
def _cleanup_db(pg_engine):
    """Clean up test data after each test."""
    yield
    # Clean up in order respecting foreign keys
    # Delete children before parents to avoid RESTRICT violations
    with pg_engine.begin() as conn:
        # Level 1: Delete deepest children first
        conn.execute(text("DELETE FROM reminder_jobs"))

        # Level 2: Delete records that depend on recovery_cases or events
        conn.execute(text("DELETE FROM followups"))

        # Level 3: Delete recovery cases (depends on reproductive_events, animals, farms)
        conn.execute(text("DELETE FROM recovery_cases"))

        # Level 4: Delete reproductive events and field checks (depend on animals, farms)
        conn.execute(text("DELETE FROM reproductive_events"))
        conn.execute(text("DELETE FROM field_checks"))

        # Level 5: Delete animals (depends on farms, users)
        conn.execute(text("DELETE FROM animals"))

        # Level 6: Delete farm memberships (depends on farms, users)
        conn.execute(text("DELETE FROM farm_memberships"))

        # Level 7: Delete idempotency keys BEFORE farms and users (references both)
        conn.execute(text("DELETE FROM idempotency_keys"))

        # Level 8: Delete audit logs BEFORE farms and users (may reference both)
        conn.execute(text("DELETE FROM audit_logs"))

        # Level 9: Delete farms (referenced by many tables - must be after all dependents)
        conn.execute(text("DELETE FROM farms"))

        # Level 10: Delete users LAST (referenced by many tables)
        conn.execute(text("DELETE FROM users"))


@pytest.fixture
def test_data(pg_engine):
    """Create test data: users, farm, animal, recovery case."""
    # Generate unique identifiers for this test run to avoid collisions
    test_id = str(uuid.uuid4())[:8]

    db = _session()
    try:
        # Create users with unique auth_subjects
        owner = _create_test_user(db, f"http-test-owner-{test_id}", "standard")
        vet = _create_test_user(db, f"http-test-vet-{test_id}", "standard")
        inspector = _create_test_user(db, f"http-test-inspector-{test_id}", "standard")

        # Create farm with unique name
        farm = _create_farm(db, f"HTTP Test Farm {test_id}")

        # Create memberships (pass owner as granted_by)
        _create_farm_membership(db, owner, farm, "owner", owner)
        _create_farm_membership(db, vet, farm, "veterinarian", owner)
        _create_farm_membership(db, inspector, farm, "inspector", owner)

        # Create animal
        animal = _create_animal(db, farm, owner)

        # Create reproductive event
        event = _create_reproductive_event(db, animal, farm, owner)

        # Create recovery case
        case = _create_recovery_case(db, event, farm, owner, vet)

        return {
            "owner": owner,
            "vet": vet,
            "inspector": inspector,
            "farm": farm,
            "animal": animal,
            "event": event,
            "case": case,
            "test_id": test_id,  # Include test_id for reference in tests
        }
    finally:
        db.close()


@pytest.fixture
def auth_override():
    """Override authentication to allow mock tokens.

    This overrides get_current_claims to return a TokenClaims object
    extracted from the mock token. The actual get_current_user dependency
    then resolves the user from the real PostgreSQL database, preserving
    all authorization, RBAC, and membership checks.

    This also overrides get_db to use TEST_DATABASE_URL instead of
    DATABASE_URL, ensuring test fixtures and HTTP requests use the same
    disposable test database.
    """
    from app.core import dependencies
    from app.core.security import TokenClaims
    from app.db.session import get_db
    from fastapi import Header, HTTPException, status

    def override_get_db():
        """Override get_db to use TEST_DATABASE_URL for HTTP requests."""
        db = _session()
        try:
            yield db
        finally:
            db.close()

    def mock_get_current_claims(
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> TokenClaims:
        """Extract auth_subject from mock Bearer token and return TokenClaims."""
        if not authorization or not authorization.startswith("Bearer mock-token-"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Extract subject from mock token: "Bearer mock-token-{sub}" -> "{sub}"
        sub = authorization.replace("Bearer mock-token-", "")

        # Return a valid TokenClaims object with required fields
        # get_current_user will resolve this to an actual User from the database
        now = datetime.now(timezone.utc)
        return TokenClaims(
            sub=sub,
            iss="https://test.supabase.co/auth/v1",
            aud="authenticated",
            exp=int((now + timedelta(hours=1)).timestamp()),
            iat=int(now.timestamp()),
        )

    # Override both dependencies to use TEST_DATABASE_URL
    main_app.dependency_overrides[get_db] = override_get_db
    main_app.dependency_overrides[dependencies.get_current_claims] = mock_get_current_claims

    yield

    # Clean up both overrides
    main_app.dependency_overrides.pop(get_db, None)
    main_app.dependency_overrides.pop(dependencies.get_current_claims, None)


# ============================================================================
# Test A: Sequential Replay
# ============================================================================


def test_reproductive_event_sequential_replay(test_data, auth_override):
    """Test sequential replay for reproductive events endpoint."""
    from app.schemas.reproduction import ReproductiveEventCreate

    client = TestClient(main_app)

    animal_id = test_data["animal"].id
    idempotency_key = f"http-test-repro-{uuid.uuid4()}"
    occurred_at = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()

    body = {
        "event_type": "calving",
        "occurred_at": occurred_at,
    }

    # Use dynamic auth_subject from test_data
    owner_subject = test_data["owner"].auth_subject

    headers = {
        "Authorization": f"Bearer mock-token-{owner_subject}",
        "Idempotency-Key": idempotency_key,
    }

    # Count initial events (fixture creates 1)
    db = _session()
    try:
        initial_events = db.execute(
            select(ReproductiveEvent).where(
                ReproductiveEvent.animal_id == animal_id
            )
        ).scalars().all()
        initial_count = len(initial_events)
    finally:
        db.close()

    # First request
    r1 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json=body,
        headers=headers,
    )

    assert r1.status_code == 201, f"First request failed: {r1.text}"
    first_id = r1.json()["id"]

    # Second request (replay)
    r2 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json=body,
        headers=headers,
    )

    assert r2.status_code == 201, f"Replay failed: {r2.text}"
    assert r2.json()["id"] == first_id, "Replay should return same ID"

    # Verify exactly one NEW record was created (initial + 1)
    db = _session()
    try:
        final_events = db.execute(
            select(ReproductiveEvent).where(
                ReproductiveEvent.animal_id == animal_id
            )
        ).scalars().all()
        final_count = len(final_events)
        assert final_count == initial_count + 1, f"Expected {initial_count + 1} events, got {final_count}"
    finally:
        db.close()


def test_followup_sequential_replay(test_data, auth_override):
    """Test sequential replay for followups endpoint."""
    client = TestClient(main_app)

    case_id = test_data["case"].id
    idempotency_key = f"http-test-followup-{uuid.uuid4()}"
    owner_subject = test_data["owner"].auth_subject

    body = {
        "due_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "notes": "Test followup",
    }

    headers = {
        "Authorization": f"Bearer mock-token-{owner_subject}",
        "Idempotency-Key": idempotency_key,
    }

    # First request
    r1 = client.post(
        f"/api/v1/recovery-cases/{case_id}/followups",
        json=body,
        headers=headers,
    )

    assert r1.status_code == 201, f"First request failed: {r1.text}"
    first_id = r1.json()["id"]

    # Second request (replay)
    r2 = client.post(
        f"/api/v1/recovery-cases/{case_id}/followups",
        json=body,
        headers=headers,
    )

    assert r2.status_code == 201, f"Replay failed: {r2.text}"
    assert r2.json()["id"] == first_id, "Replay should return same ID"


def test_field_check_sequential_replay(test_data, auth_override):
    """Test sequential replay for field checks endpoint."""
    client = TestClient(main_app)

    farm_id = test_data["farm"].id
    idempotency_key = f"http-test-fieldcheck-{uuid.uuid4()}"
    inspector_subject = test_data["inspector"].auth_subject

    body = {
        "check_type": "routine_audit",
        "checked_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        "findings": "All records in order",
        "outcome_status": "verified",
    }

    headers = {
        "Authorization": f"Bearer mock-token-{inspector_subject}",
        "Idempotency-Key": idempotency_key,
    }

    # First request
    r1 = client.post(
        f"/api/v1/farms/{farm_id}/field-checks",
        json=body,
        headers=headers,
    )

    assert r1.status_code == 201, f"First request failed: {r1.text}"
    first_id = r1.json()["id"]

    # Second request (replay)
    r2 = client.post(
        f"/api/v1/farms/{farm_id}/field-checks",
        json=body,
        headers=headers,
    )

    assert r2.status_code == 201, f"Replay failed: {r2.text}"
    assert r2.json()["id"] == first_id, "Replay should return same ID"


# ============================================================================
# Test B: Concurrent Duplicate Requests
# ============================================================================


def test_reproductive_event_concurrent_duplicates(test_data, auth_override):
    """Test concurrent duplicate requests for reproductive events."""
    from app.models.reproduction import ReproductiveEvent

    animal_id = test_data["animal"].id
    idempotency_key = f"http-test-concurrent-{uuid.uuid4()}"
    occurred_at = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    owner_subject = test_data["owner"].auth_subject

    body = {
        "event_type": "calving",
        "occurred_at": occurred_at,
    }

    results = []
    barrier = threading.Barrier(2)
    errors = []

    def make_request():
        try:
            client = TestClient(main_app)
            barrier.wait(timeout=10)  # Synchronize start

            r = client.post(
                f"/api/v1/animals/{animal_id}/reproductive-events",
                json=body,
                headers={
                    "Authorization": f"Bearer mock-token-{owner_subject}",
                    "Idempotency-Key": idempotency_key,
                },
            )
            results.append(r)
        except Exception as e:
            errors.append(e)

    t1 = threading.Thread(target=make_request)
    t2 = threading.Thread(target=make_request)

    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)

    assert not errors, f"Request errors: {errors}"
    assert len(results) == 2, "Both requests should complete"

    # Both requests should succeed - one creates, one replays
    # Both should return 201 as per idempotency spec (replay returns cached response)
    for r in results:
        assert r.status_code == 201, f"Expected 201, got {r.status_code}: {r.text}"

    # Verify both got the same response (idempotent replay)
    ids = [r.json()["id"] for r in results]
    assert ids[0] == ids[1], "Both requests should return same ID (idempotent)"

    # Verify only one NEW record was created (fixture already has one)
    db = _session()
    try:
        events = db.execute(
            select(ReproductiveEvent).where(
                ReproductiveEvent.animal_id == animal_id
            )
        ).scalars().all()
        # Should have 2 total: 1 from fixture (10 days ago), 1 from this test (5 days ago)
        assert len(events) == 2, f"Expected 2 events total, got {len(events)}"
    finally:
        db.close()


def test_followup_concurrent_duplicates(test_data, auth_override):
    """Test concurrent duplicate requests for followups."""
    case_id = test_data["case"].id
    idempotency_key = f"http-test-concurrent-fu-{uuid.uuid4()}"
    owner_subject = test_data["owner"].auth_subject

    body = {
        "due_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "notes": "Concurrent test",
    }

    results = []
    barrier = threading.Barrier(2)
    errors = []

    def make_request():
        try:
            client = TestClient(main_app)
            barrier.wait(timeout=10)

            r = client.post(
                f"/api/v1/recovery-cases/{case_id}/followups",
                json=body,
                headers={
                    "Authorization": f"Bearer mock-token-{owner_subject}",
                    "Idempotency-Key": idempotency_key,
                },
            )
            results.append(r)
        except Exception as e:
            errors.append(e)

    t1 = threading.Thread(target=make_request)
    t2 = threading.Thread(target=make_request)

    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)

    assert not errors, f"Request errors: {errors}"
    assert len(results) == 2, "Both requests should complete"

    # Both should succeed with idempotent replay
    for r in results:
        assert r.status_code == 201, f"Expected 201, got {r.status_code}: {r.text}"

    # Verify both got the same response
    ids = [r.json()["id"] for r in results]
    assert ids[0] == ids[1], "Both requests should return same ID (idempotent)"


# ============================================================================
# Test C: Same Key, Different Payload
# ============================================================================


def test_reproductive_event_same_key_different_payload(test_data, auth_override):
    """Test that same key with different payload returns 409."""
    client = TestClient(main_app)

    animal_id = test_data["animal"].id
    idempotency_key = f"http-test-409-{uuid.uuid4()}"
    occurred_at = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    owner_subject = test_data["owner"].auth_subject

    # First request
    r1 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json={"event_type": "calving", "occurred_at": occurred_at},
        headers={
            "Authorization": f"Bearer mock-token-{owner_subject}",
            "Idempotency-Key": idempotency_key,
        },
    )
    assert r1.status_code == 201

    # Second request with different body
    r2 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json={"event_type": "service_ai", "occurred_at": occurred_at},
        headers={
            "Authorization": f"Bearer mock-token-{owner_subject}",
            "Idempotency-Key": idempotency_key,
        },
    )
    assert r2.status_code == 409, f"Expected 409, got {r2.status_code}"


# ============================================================================
# Test D: Actor Isolation
# ============================================================================


def test_different_actor_same_key_independent(test_data, auth_override):
    """Test that different actors can use the same key independently."""
    client = TestClient(main_app)

    animal_id = test_data["animal"].id
    idempotency_key = f"http-test-actor-{uuid.uuid4()}"
    occurred_at = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    owner_subject = test_data["owner"].auth_subject
    vet_subject = test_data["vet"].auth_subject

    body = {
        "event_type": "calving",
        "occurred_at": occurred_at,
    }

    # Owner request
    r1 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json=body,
        headers={
            "Authorization": f"Bearer mock-token-{owner_subject}",
            "Idempotency-Key": idempotency_key,
        },
    )
    assert r1.status_code == 201

    # Vet uses same key - should get independent result (not 409)
    r2 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json=body,
        headers={
            "Authorization": f"Bearer mock-token-{vet_subject}",
            "Idempotency-Key": idempotency_key,
        },
    )

    # According to M10 design, same key = conflict for same actor
    # But different actors should be independent
    # This depends on implementation - either 201 (independent) or 409
    # The key is actor-scoped, so both should succeed
    assert r2.status_code == 201, f"Different actor should get independent result: {r2.status_code}"
    assert r2.json()["id"] != r1.json()["id"], "Different actors should create different records"


# ============================================================================
# Test E: Authorization on Replay
# ============================================================================


def test_replay_authorization_enforced(test_data, auth_override):
    """Test that replay rechecks current authorization."""
    from app.models.identity import FarmMembership

    client = TestClient(main_app)

    animal_id = test_data["animal"].id
    idempotency_key = f"http-test-auth-{uuid.uuid4()}"
    occurred_at = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    owner_subject = test_data["owner"].auth_subject

    body = {
        "event_type": "calving",
        "occurred_at": occurred_at,
    }

    headers = {
        "Authorization": f"Bearer mock-token-{owner_subject}",
        "Idempotency-Key": idempotency_key,
    }

    # First request succeeds
    r1 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json=body,
        headers=headers,
    )
    assert r1.status_code == 201

    # Revoke owner's membership
    db = _session()
    try:
        membership = db.execute(
            select(FarmMembership).where(
                FarmMembership.user_id == test_data["owner"].id,
                FarmMembership.farm_id == test_data["farm"].id,
            )
        ).scalar_one()
        membership.status = "suspended"
        db.commit()
    finally:
        db.close()

    # Replay should fail due to authorization
    r2 = client.post(
        f"/api/v1/animals/{animal_id}/reproductive-events",
        json=body,
        headers=headers,
    )

    # Should be denied (404 or 403 depending on implementation)
    assert r2.status_code in (403, 404), f"Expected auth error, got {r2.status_code}"

    # Restore membership for cleanup
    db = _session()
    try:
        membership = db.execute(
            select(FarmMembership).where(
                FarmMembership.user_id == test_data["owner"].id,
                FarmMembership.farm_id == test_data["farm"].id,
            )
        ).scalar_one()
        membership.status = "active"
        db.commit()
    finally:
        db.close()