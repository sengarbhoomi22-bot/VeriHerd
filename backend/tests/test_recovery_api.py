"""Unit/API tests for recovery cases, follow-ups, reminders, and private media metadata."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest

from app.main import app
from tests.step3_fakes import Step3Store, wired_step3_app

client = TestClient(app)


def test_recovery_case_lifecycle_vet_only_close_and_platform_admin_blocked() -> None:
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    farmer = store.make_user(auth_subject="sub-f")
    vet = store.make_user(auth_subject="sub-vet")
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    outsider = store.make_user(auth_subject="sub-x")

    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner, farm=farm_a, role="owner")
    store.make_farm_membership(user=farmer, farm=farm_a, role="farmer")
    store.make_farm_membership(user=vet, farm=farm_a, role="veterinarian")
    store.make_farm_membership(user=outsider, farm=farm_b, role="owner")

    cow = store.make_animal(farm=farm_a, created_by=owner)
    event = store.make_event(animal=cow, farm=farm_a, created_by=owner)
    due_date = (datetime.now(timezone.utc).date() + timedelta(days=7)).isoformat()

    with wired_step3_app(store) as kr:
        # Cross-farm open blocked -> 404
        assert (
            client.post(
                f"/api/v1/reproductive-events/{event.id}/recovery-cases",
                headers=kr.auth_header("sub-x"),
                json={"due_date": due_date},
            ).status_code
            == 404
        )

        # Farmer opens recovery case -> 201 (creator recorded in audit_logs)
        r_open = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-f"),
            json={"due_date": due_date, "assigned_vet_id": str(vet.id)},
        )
        assert r_open.status_code == 201
        case_id = r_open.json()["id"]
        assert r_open.json()["linked_event_id"] == str(event.id)
        assert r_open.json()["status"] == "planned"
        assert any(
            a.entity_type == "recovery_case"
            and a.entity_id == case_id
            and a.action == "create"
            and a.actor_user_id == farmer.id
            for a in store.audit_logs
        )

        # Routine PATCH cannot close or pass server-controlled fields -> 422
        assert (
            client.patch(
                f"/api/v1/recovery-cases/{case_id}",
                headers=kr.auth_header("sub-o"),
                json={"version": 1, "status": "completed"},
            ).status_code
            == 422
        )

        # Owner cannot close case -> 403
        assert (
            client.post(
                f"/api/v1/recovery-cases/{case_id}/close",
                headers=kr.auth_header("sub-o"),
                json={"version": 1},
            ).status_code
            == 403
        )

        # Platform admin WITHOUT farm vet membership cannot close -> 404
        assert (
            client.post(
                f"/api/v1/recovery-cases/{case_id}/close",
                headers=kr.auth_header("sub-pa"),
                json={"version": 1},
            ).status_code
            == 404
        )

        # Assigned farm vet closes case -> 200
        r_close = client.post(
            f"/api/v1/recovery-cases/{case_id}/close",
            headers=kr.auth_header("sub-vet"),
            json={"version": 1, "closure_note": "Clinically recovered"},
        )
        assert r_close.status_code == 200
        assert r_close.json()["status"] == "completed"
        assert r_close.json()["closed_by_vet_id"] == str(vet.id)
        assert r_close.json()["version"] == 2

        # Re-closing completed case -> 409
        assert (
            client.post(
                f"/api/v1/recovery-cases/{case_id}/close",
                headers=kr.auth_header("sub-vet"),
                json={"version": 2},
            ).status_code
            == 409
        )


def test_followup_cancel_complete_overdue_sync_and_reminder_ack() -> None:
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    vet = store.make_user(auth_subject="sub-vet")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")

    cow = store.make_animal(farm=farm, created_by=owner)
    now = datetime.now(timezone.utc)
    event = store.make_event(
        animal=cow, farm=farm, created_by=owner, occurred_at=now - timedelta(days=10)
    )

    with wired_step3_app(store) as kr:
        # Open case in the past with past due_date so overdue sync catches it
        r_case = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-o"),
            json={
                "opened_at": (now - timedelta(days=5)).isoformat(),
                "due_date": (now.date() - timedelta(days=2)).isoformat(),
                "assigned_vet_id": str(vet.id),
            },
        )
        assert r_case.status_code == 201
        case_id = r_case.json()["id"]

        # Schedule follow-up 1 (overdue) with reminder
        r_f1 = client.post(
            f"/api/v1/recovery-cases/{case_id}/followups",
            headers=kr.auth_header("sub-o"),
            json={
                "due_at": (now - timedelta(days=1)).isoformat(),
                "notes": "Recheck temperature",
                "reminder_recipient_user_id": str(vet.id),
            },
        )
        assert r_f1.status_code == 201
        f1_id = r_f1.json()["id"]

        # Schedule follow-up 2 and explicitly cancel it (Decision 1)
        r_f2 = client.post(
            f"/api/v1/recovery-cases/{case_id}/followups",
            headers=kr.auth_header("sub-o"),
            json={"due_at": (now + timedelta(days=1)).isoformat()},
        )
        assert r_f2.status_code == 201
        f2_id = r_f2.json()["id"]

        r_cancel = client.post(
            f"/api/v1/followups/{f2_id}/cancel",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "reason": "Rescheduled with vet"},
        )
        assert r_cancel.status_code == 200
        assert r_cancel.json()["status"] == "cancelled"
        assert r_cancel.json()["completed_at"] is None
        assert r_cancel.json()["verified_by_vet_id"] is None

        # Cancelled follow-up cannot be completed or verified -> 409
        assert (
            client.post(
                f"/api/v1/followups/{f2_id}/complete",
                headers=kr.auth_header("sub-o"),
                json={"version": 2},
            ).status_code
            == 409
        )
        assert (
            client.patch(
                f"/api/v1/followups/{f2_id}/verification",
                headers=kr.auth_header("sub-vet"),
                json={"version": 2},
            ).status_code
            == 409
        )

        # Idempotent overdue sync marks f1 & case overdue and creates 1 overdue reminder
        r_sync1 = client.post(
            f"/api/v1/farms/{farm.id}/reminders/sync-overdue",
            headers=kr.auth_header("sub-o"),
        )
        assert r_sync1.status_code == 200
        assert r_sync1.json() == {
            "overdue_followups_marked": 1,
            "overdue_cases_marked": 1,
            "reminders_created": 1,
        }
        r_sync2 = client.post(
            f"/api/v1/farms/{farm.id}/reminders/sync-overdue",
            headers=kr.auth_header("sub-o"),
        )
        assert r_sync2.json() == {
            "overdue_followups_marked": 0,
            "overdue_cases_marked": 0,
            "reminders_created": 0,
        }

        # Acknowledge reminder: does NOT complete f1 or close case!
        rem_list = client.get(
            f"/api/v1/farms/{farm.id}/reminders",
            headers=kr.auth_header("sub-vet"),
        ).json()["items"]
        assert len(rem_list) == 2
        overdue_rem = next(
            r for r in rem_list if r["reminder_type"] == "overdue_followup"
        )
        assert (
            client.post(
                f"/api/v1/reminders/{overdue_rem['id']}/acknowledge",
                headers=kr.auth_header("sub-vet"),
            ).status_code
            == 200
        )
        assert store.followups[uuid.UUID(f1_id)].status == "overdue"
        assert store.recovery_cases[uuid.UUID(case_id)].status == "overdue"

        # Complete f1 -> does NOT close parent case automatically
        r_comp = client.post(
            f"/api/v1/followups/{f1_id}/complete",
            headers=kr.auth_header("sub-o"),
            json={"version": 2, "notes": "Appetite normal"},
        )
        assert r_comp.status_code == 200
        assert r_comp.json()["status"] == "completed"
        assert store.recovery_cases[uuid.UUID(case_id)].status == "overdue"

        # Owner cannot verify follow-up -> 403; vet verifies -> 200
        assert (
            client.patch(
                f"/api/v1/followups/{f1_id}/verification",
                headers=kr.auth_header("sub-o"),
                json={"version": 3},
            ).status_code
            == 403
        )
        r_ver = client.patch(
            f"/api/v1/followups/{f1_id}/verification",
            headers=kr.auth_header("sub-vet"),
            json={"version": 3, "notes": "Reviewed"},
        )
        assert r_ver.status_code == 200
        assert r_ver.json()["verified_by_vet_id"] == str(vet.id)


def test_media_metadata_private_isolation_and_audit_rollback() -> None:
    store = Step3Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    owner_b = store.make_user(auth_subject="sub-ob")
    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    with wired_step3_app(store) as kr:
        # Unsupported MIME or client-supplied object_key rejected -> 422
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/media",
                headers=kr.auth_header("sub-oa"),
                json={
                    "purpose": "followup_evidence",
                    "original_filename": "bad.exe",
                    "mime_type": "application/x-msdownload",
                    "size_bytes": 100,
                },
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/farms/{farm_a.id}/media",
                headers=kr.auth_header("sub-oa"),
                json={
                    "purpose": "followup_evidence",
                    "original_filename": "ok.jpg",
                    "mime_type": "image/jpeg",
                    "size_bytes": 100,
                    "object_key": "spoofed/key",
                },
            ).status_code
            == 422
        )

        # Valid private metadata registration -> 201
        r_media = client.post(
            f"/api/v1/farms/{farm_a.id}/media",
            headers=kr.auth_header("sub-oa"),
            json={
                "purpose": "followup_evidence",
                "original_filename": "visit.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 1024,
            },
        )
        assert r_media.status_code == 201
        media_id = r_media.json()["id"]
        assert r_media.json()["visibility"] == "private"
        assert r_media.json()["object_key"].startswith(
            f"farms/{farm_a.id}/followup_evidence/"
        )

        # Cross-farm read -> 404
        assert (
            client.get(
                f"/api/v1/media/{media_id}",
                headers=kr.auth_header("sub-ob"),
            ).status_code
            == 404
        )

        # Audit failure rolls back metadata insert cleanly
        store.fail_on_audit_add = True
        with pytest.raises(RuntimeError, match="Simulated audit failure"):
            client.post(
                f"/api/v1/farms/{farm_a.id}/media",
                headers=kr.auth_header("sub-oa"),
                json={
                    "purpose": "prescription",
                    "original_filename": "rx.pdf",
                    "mime_type": "application/pdf",
                    "size_bytes": 2048,
                },
            )
        assert len(store.media_files) == 1


def test_sync_overdue_locks_rows_and_isolates_duplicate_reminder_integrity_error() -> None:
    from sqlalchemy.dialects import postgresql

    from app.repositories import recovery as recovery_repo

    sample_farm_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    for stmt, table_name in (
        (
            recovery_repo._overdue_planned_cases_stmt(
                sample_farm_id, now.date(), for_update=True
            ),
            "RECOVERY_CASES",
        ),
        (
            recovery_repo._overdue_planned_followups_stmt(
                sample_farm_id, now, for_update=True
            ),
            "FOLLOWUPS",
        ),
    ):
        sql = str(stmt.compile(dialect=postgresql.dialect())).upper()
        assert "FOR UPDATE" in sql
        assert f"FROM {table_name}" in sql

    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    cow = store.make_animal(farm=farm, created_by=owner)
    event = store.make_event(
        animal=cow, farm=farm, created_by=owner, occurred_at=now - timedelta(days=10)
    )

    with wired_step3_app(store) as kr:
        r_case = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-o"),
            json={
                "opened_at": (now - timedelta(days=5)).isoformat(),
                "due_date": (now.date() - timedelta(days=1)).isoformat(),
            },
        )
        assert r_case.status_code == 201
        case_id = r_case.json()["id"]

        r_f = client.post(
            f"/api/v1/recovery-cases/{case_id}/followups",
            headers=kr.auth_header("sub-o"),
            json={"due_at": (now - timedelta(hours=2)).isoformat()},
        )
        assert r_f.status_code == 201
        followup_id = uuid.UUID(r_f.json()["id"])

        # Simulate concurrent duplicate reminder_jobs.idempotency_key conflict.
        store.op_log.clear()
        store.audit_logs.clear()
        store.simulate_reminder_idempotency_conflict_once = True

        r_sync1 = client.post(
            f"/api/v1/farms/{farm.id}/reminders/sync-overdue",
            headers=kr.auth_header("sub-o"),
        )
        assert r_sync1.status_code == 200
        assert r_sync1.json() == {
            "overdue_followups_marked": 1,
            "overdue_cases_marked": 1,
            "reminders_created": 0,
        }
        assert store.op_log == [
            ("lock_farm", farm.id),
            ("list_overdue_cases", True),
            ("list_overdue_followups", True),
        ]
        assert store.followups[followup_id].status == "overdue"
        assert store.recovery_cases[uuid.UUID(case_id)].status == "overdue"
        assert [a.entity_type for a in store.audit_logs] == [
            "recovery_case",
            "followup",
        ]

        # Repeated sync creates zero duplicate audit logs or overdue updates.
        r_sync2 = client.post(
            f"/api/v1/farms/{farm.id}/reminders/sync-overdue",
            headers=kr.auth_header("sub-o"),
        )
        assert r_sync2.status_code == 200
        assert r_sync2.json() == {
            "overdue_followups_marked": 0,
            "overdue_cases_marked": 0,
            "reminders_created": 0,
        }
        assert len(store.audit_logs) == 2


def test_overdue_recovery_case_cannot_transition_back_via_update() -> None:
    """M6: `overdue` is terminal for routine updates; only vet closure resolves it."""
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    vet = store.make_user(auth_subject="sub-vet")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")

    cow = store.make_animal(farm=farm, created_by=owner)
    now = datetime.now(timezone.utc)
    event = store.make_event(
        animal=cow, farm=farm, created_by=owner, occurred_at=now - timedelta(days=10)
    )

    with wired_step3_app(store) as kr:
        # Case with past due_date -> sync marks it overdue
        r_case = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-o"),
            json={
                "opened_at": (now - timedelta(days=5)).isoformat(),
                "due_date": (now.date() - timedelta(days=2)).isoformat(),
            },
        )
        assert r_case.status_code == 201
        case_id = r_case.json()["id"]
        case_uuid = uuid.UUID(case_id)

        r_sync = client.post(
            f"/api/v1/farms/{farm.id}/reminders/sync-overdue",
            headers=kr.auth_header("sub-o"),
        )
        assert r_sync.status_code == 200
        assert store.recovery_cases[case_uuid].status == "overdue"
        overdue_version = store.recovery_cases[case_uuid].version

        store.audit_logs.clear()

        # overdue -> planned rejected (409); status, version, audit unchanged
        assert (
            client.patch(
                f"/api/v1/recovery-cases/{case_id}",
                headers=kr.auth_header("sub-o"),
                json={"version": overdue_version, "status": "planned"},
            ).status_code
            == 409
        )
        assert store.recovery_cases[case_uuid].status == "overdue"
        assert store.recovery_cases[case_uuid].version == overdue_version
        assert store.audit_logs == []

        # overdue -> not_verified also rejected (blocks two-step laundering)
        assert (
            client.patch(
                f"/api/v1/recovery-cases/{case_id}",
                headers=kr.auth_header("sub-o"),
                json={"version": overdue_version, "status": "not_verified"},
            ).status_code
            == 409
        )
        assert store.recovery_cases[case_uuid].status == "overdue"
        assert store.recovery_cases[case_uuid].version == overdue_version
        assert store.audit_logs == []

        # Non-status updates on an overdue case remain allowed
        new_due = (now.date() + timedelta(days=3)).isoformat()
        r_patch = client.patch(
            f"/api/v1/recovery-cases/{case_id}",
            headers=kr.auth_header("sub-o"),
            json={"version": overdue_version, "due_date": new_due},
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["status"] == "overdue"
        assert store.recovery_cases[case_uuid].due_date.isoformat() == new_due

        # Vet closure remains the legitimate exit from overdue -> completed
        r_close = client.post(
            f"/api/v1/recovery-cases/{case_id}/close",
            headers=kr.auth_header("sub-vet"),
            json={"version": overdue_version + 1},
        )
        assert r_close.status_code == 200
        assert r_close.json()["status"] == "completed"

        # planned <-> not_verified corrections still work on a fresh case
        r_case2 = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-o"),
            json={"due_date": (now.date() + timedelta(days=7)).isoformat()},
        )
        assert r_case2.status_code == 201
        case2_id = r_case2.json()["id"]

        r_nv = client.patch(
            f"/api/v1/recovery-cases/{case2_id}",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "status": "not_verified"},
        )
        assert r_nv.status_code == 200
        assert r_nv.json()["status"] == "not_verified"

        r_back = client.patch(
            f"/api/v1/recovery-cases/{case2_id}",
            headers=kr.auth_header("sub-o"),
            json={"version": 2, "status": "planned"},
        )
        assert r_back.status_code == 200
        assert r_back.json()["status"] == "planned"


def test_followup_completion_and_cancel_cancel_pending_reminders() -> None:
    """M7-A: completing/cancelling a follow-up cancels its pending reminder jobs."""
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    vet = store.make_user(auth_subject="sub-vet")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")

    cow = store.make_animal(farm=farm, created_by=owner)
    now = datetime.now(timezone.utc)
    event = store.make_event(
        animal=cow, farm=farm, created_by=owner, occurred_at=now - timedelta(days=10)
    )

    def _open_case() -> str:
        r = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-o"),
            json={"due_date": (now.date() + timedelta(days=7)).isoformat()},
        )
        assert r.status_code == 201
        return r.json()["id"]

    def _schedule(case_id: str, *, with_reminder: bool = True) -> str:
        body: dict = {"due_at": (now + timedelta(days=1)).isoformat()}
        if with_reminder:
            body["reminder_recipient_user_id"] = str(vet.id)
        r = client.post(
            f"/api/v1/recovery-cases/{case_id}/followups",
            headers=kr.auth_header("sub-o"),
            json=body,
        )
        assert r.status_code == 201
        return r.json()["id"]

    def _reminder_for(followup_id: str) -> uuid.UUID | None:
        return next(
            (
                rid
                for rid, r in store.reminder_jobs.items()
                if str(r.followup_id) == followup_id
            ),
            None,
        )

    with wired_step3_app(store) as kr:
        case_id = _open_case()
        f1_id = _schedule(case_id)  # completed -> pending reminder cancelled
        f2_id = _schedule(case_id)  # cancelled -> acknowledged reminder untouched
        f3_id = _schedule(case_id)  # cancelled -> pending reminder cancelled
        f4_id = _schedule(case_id)  # audit failure -> nothing changes

        other_case_id = _open_case()
        other_f_id = _schedule(other_case_id)  # unrelated reminder untouched

        r1_id = _reminder_for(f1_id)
        r2_id = _reminder_for(f2_id)
        r3_id = _reminder_for(f3_id)
        r4_id = _reminder_for(other_f_id)
        r5_id = _reminder_for(f4_id)
        assert all(r is not None for r in (r1_id, r2_id, r3_id, r4_id, r5_id))

        # Acknowledge f2's reminder first: acknowledged is terminal and must not
        # be rewritten when the follow-up is later cancelled.
        assert (
            client.post(
                f"/api/v1/reminders/{r2_id}/acknowledge",
                headers=kr.auth_header("sub-vet"),
            ).status_code
            == 200
        )
        assert store.reminder_jobs[r2_id].status == "acknowledged"

        # Complete f1 -> r1 cancelled; r2/r3/r4/r5 and unrelated r_other pending.
        r_comp = client.post(
            f"/api/v1/followups/{f1_id}/complete",
            headers=kr.auth_header("sub-o"),
            json={"version": 1},
        )
        assert r_comp.status_code == 200
        assert r_comp.json()["status"] == "completed"
        assert store.reminder_jobs[r1_id].status == "cancelled"
        assert store.reminder_jobs[r2_id].status == "acknowledged"
        assert store.reminder_jobs[r3_id].status == "pending"
        assert store.reminder_jobs[r4_id].status == "pending"
        assert store.reminder_jobs[r5_id].status == "pending"
        assert any(
            a.entity_type == "reminder_job"
            and a.entity_id == str(r1_id)
            and a.action == "cancel"
            for a in store.audit_logs
        )

        # Repeated completion is still rejected (idempotent semantics preserved).
        assert (
            client.post(
                f"/api/v1/followups/{f1_id}/complete",
                headers=kr.auth_header("sub-o"),
                json={"version": 2},
            ).status_code
            == 409
        )

        # Cancel f3 -> its pending reminder is cancelled.
        r_cancel = client.post(
            f"/api/v1/followups/{f3_id}/cancel",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "reason": "No longer needed"},
        )
        assert r_cancel.status_code == 200
        assert r_cancel.json()["status"] == "cancelled"
        assert store.reminder_jobs[r3_id].status == "cancelled"

        # Cancel f2 -> acknowledged reminder r2 remains unchanged.
        assert (
            client.post(
                f"/api/v1/followups/{f2_id}/cancel",
                headers=kr.auth_header("sub-o"),
                json={"version": 1},
            ).status_code
            == 200
        )
        assert store.reminder_jobs[r2_id].status == "acknowledged"

        # Unrelated follow-up reminder stays pending.
        assert store.reminder_jobs[r4_id].status == "pending"

        # Audit failure rolls back both the follow-up transition and reminder
        # cancellations atomically.
        store.fail_on_audit_add = True
        with pytest.raises(RuntimeError, match="Simulated audit failure"):
            client.post(
                f"/api/v1/followups/{f4_id}/complete",
                headers=kr.auth_header("sub-o"),
                json={"version": 1},
            )
        assert store.followups[uuid.UUID(f4_id)].status == "planned"
        assert store.reminder_jobs[r5_id].status == "pending"


def test_followup_completion_cannot_precede_case_opened_at() -> None:
    """M7-B: completed_at earlier than RecoveryCase.opened_at is rejected (422)."""
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-o")
    farm = store.make_farm(name="Farm A")
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    cow = store.make_animal(farm=farm, created_by=owner)
    now = datetime.now(timezone.utc)
    event = store.make_event(
        animal=cow, farm=farm, created_by=owner, occurred_at=now - timedelta(days=30)
    )
    opened_at = now - timedelta(days=10)

    with wired_step3_app(store) as kr:
        r_case = client.post(
            f"/api/v1/reproductive-events/{event.id}/recovery-cases",
            headers=kr.auth_header("sub-o"),
            json={
                "opened_at": opened_at.isoformat(),
                "due_date": (now.date() + timedelta(days=7)).isoformat(),
            },
        )
        assert r_case.status_code == 201
        case_id = r_case.json()["id"]

        def _schedule() -> str:
            r = client.post(
                f"/api/v1/recovery-cases/{case_id}/followups",
                headers=kr.auth_header("sub-o"),
                json={"due_at": (now + timedelta(days=1)).isoformat()},
            )
            assert r.status_code == 201
            return r.json()["id"]

        # completed_at before opened_at -> 422; follow-up stays planned.
        f1_id = _schedule()
        assert (
            client.post(
                f"/api/v1/followups/{f1_id}/complete",
                headers=kr.auth_header("sub-o"),
                json={
                    "version": 1,
                    "completed_at": (opened_at - timedelta(hours=1)).isoformat(),
                },
            ).status_code
            == 422
        )
        assert store.followups[uuid.UUID(f1_id)].status == "planned"

        # completed_at exactly at opened_at -> allowed (inclusive boundary).
        r_exact = client.post(
            f"/api/v1/followups/{f1_id}/complete",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "completed_at": opened_at.isoformat()},
        )
        assert r_exact.status_code == 200

        # completed_at after opened_at -> allowed; equivalent instant expressed in
        # a non-UTC offset compares correctly.
        f2_id = _schedule()
        offset_ts = opened_at.astimezone(timezone(timedelta(hours=5, minutes=30)))
        r_after = client.post(
            f"/api/v1/followups/{f2_id}/complete",
            headers=kr.auth_header("sub-o"),
            json={"version": 1, "completed_at": offset_ts.isoformat()},
        )
        assert r_after.status_code == 200
