"""Unit/API tests for deterministic Option-A-scoped grounded AI summaries."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.step5_fakes import Step5Store, wired_step5_app

client = TestClient(app)


def test_grounded_ai_citations_insufficient_evidence_and_option_a_isolation() -> None:
    store = Step5Store()
    owner_a = store.make_user(auth_subject="sub-oa")
    owner_b = store.make_user(auth_subject="sub-ob")
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")

    farm_a = store.make_farm(name="Farm A")
    farm_b = store.make_farm(name="Farm B")
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    cow_empty = store.make_animal(farm=farm_a, created_by=owner_a)
    cow_hist = store.make_animal(farm=farm_a, created_by=owner_a)
    ev = store.make_event(animal=cow_hist, farm=farm_a, created_by=owner_a)

    with wired_step5_app(store) as kr:
        # Platform admin without farm membership blocked -> 404
        assert (
            client.post(
                f"/api/v1/animals/{cow_hist.id}/ai-summaries",
                headers=kr.auth_header("sub-pa"),
                json={"question_text": "Summarize lifetime history"},
            ).status_code
            == 404
        )

        # Insufficient evidence when no records exist
        r_empty = client.post(
            f"/api/v1/animals/{cow_empty.id}/ai-summaries",
            headers=kr.auth_header("sub-oa"),
            json={"question_text": "Any prior calving issues?"},
        )
        assert r_empty.status_code == 201
        assert r_empty.json()["status"] == "insufficient_evidence"
        assert r_empty.json()["is_insufficient_evidence"] is True
        assert r_empty.json()["model_name"] is None
        assert r_empty.json()["source_event_ids"] == []
        assert "not veterinary advice" in r_empty.json()["disclaimer_label"].lower()

        # Grounded summary cites exact Event ID
        r_ok = client.post(
            f"/api/v1/animals/{cow_hist.id}/ai-summaries",
            headers=kr.auth_header("sub-oa"),
            json={"question_text": "Summarize calving records"},
        )
        assert r_ok.status_code == 201
        assert r_ok.json()["status"] == "completed"
        assert r_ok.json()["is_insufficient_evidence"] is False
        assert str(ev.id) in r_ok.json()["source_event_ids"]
        assert str(ev.id) in r_ok.json()["summary_text"]

        # Option A: after transfer to Farm B, Farm B's summary MUST NOT leak Farm A events
        store.animals[cow_hist.id].current_farm_id = farm_b.id
        r_b = client.post(
            f"/api/v1/animals/{cow_hist.id}/ai-summaries",
            headers=kr.auth_header("sub-ob"),
            json={"question_text": "Summarize history"},
        )
        assert r_b.status_code == 201
        assert r_b.json()["status"] == "insufficient_evidence"
        assert r_b.json()["source_event_ids"] == []
        assert str(ev.id) not in r_b.json()["summary_text"]


def _read_audits(store: Step5Store):
    return [a for a in store.audit_logs if a.action == "ai_summary.read"]


def test_ai_summary_get_audits_each_successful_read() -> None:
    store = Step5Store()
    owner = store.make_user(auth_subject="sub-read")
    farm = store.make_farm(name="Read Farm")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    animal = store.make_animal(farm=farm, created_by=owner)
    store.make_event(animal=animal, farm=farm, created_by=owner)

    with wired_step5_app(store) as kr:
        r_gen = client.post(
            f"/api/v1/animals/{animal.id}/ai-summaries",
            headers=kr.auth_header("sub-read"),
            json={"question_text": "Summarize history"},
        )
        assert r_gen.status_code == 201
        summary_id = r_gen.json()["id"]

        headers = {**kr.auth_header("sub-read"), "X-Request-ID": "req-read-1"}
        r_get = client.get(
            f"/api/v1/animals/{animal.id}/ai-summaries", headers=headers
        )
        assert r_get.status_code == 200
        body = r_get.json()
        assert body["total"] == 1
        assert body["items"][0]["id"] == summary_id
        assert body["items"][0]["status"] == "completed"

        reads = _read_audits(store)
        assert len(reads) == 1
        audit = reads[0]
        assert str(audit.actor_user_id) == str(owner.id)
        assert audit.actor_role_snapshot == "owner"
        assert str(audit.farm_id) == str(farm.id)
        assert audit.entity_type == "ai_summary"
        assert audit.entity_id == summary_id
        assert audit.request_id == "req-read-1"
        assert audit.new_value == {
            "animal_id": str(animal.id),
            "access_mode": "read",
        }
        # Privacy: no summary text, citations, or request/response bodies persisted.
        blob = repr(audit.new_value) + repr(audit.old_value)
        assert body["items"][0]["summary_text"] not in blob
        assert "question_text" not in blob
        assert "source_event_ids" not in blob

        # Repeated GET produces a second, distinct read audit for the same summary.
        r_get2 = client.get(
            f"/api/v1/animals/{animal.id}/ai-summaries",
            headers=kr.auth_header("sub-read"),
        )
        assert r_get2.status_code == 200
        reads = _read_audits(store)
        assert len(reads) == 2
        assert {a.entity_id for a in reads} == {summary_id}
        assert len({a.request_id for a in reads}) == 2


def test_ai_summary_get_audit_requires_authorized_existing_summary() -> None:
    store = Step5Store()
    owner = store.make_user(auth_subject="sub-own")
    intruder = store.make_user(auth_subject="sub-int")
    farm = store.make_farm(name="Own Farm")
    other_farm = store.make_farm(name="Other Farm")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=intruder, farm=other_farm, role="owner")
    animal = store.make_animal(farm=farm, created_by=owner)

    with wired_step5_app(store) as kr:
        assert (
            client.post(
                f"/api/v1/animals/{animal.id}/ai-summaries",
                headers=kr.auth_header("sub-own"),
                json={"question_text": "Summarize"},
            ).status_code
            == 201
        )

        # Unauthorized cross-farm read -> 404, no successful-read audit.
        assert (
            client.get(
                f"/api/v1/animals/{animal.id}/ai-summaries",
                headers=kr.auth_header("sub-int"),
            ).status_code
            == 404
        )
        # Nonexistent animal -> 404, no successful-read audit.
        assert (
            client.get(
                f"/api/v1/animals/{uuid.uuid4()}/ai-summaries",
                headers=kr.auth_header("sub-own"),
            ).status_code
            == 404
        )
        # Animal with no summaries -> 200 empty page, still no read audit.
        empty_animal = store.make_animal(farm=farm, created_by=owner)
        r_empty = client.get(
            f"/api/v1/animals/{empty_animal.id}/ai-summaries",
            headers=kr.auth_header("sub-own"),
        )
        assert r_empty.status_code == 200
        assert r_empty.json()["items"] == []
        assert _read_audits(store) == []


def test_ai_summary_get_audit_failure_rolls_back() -> None:
    store = Step5Store()
    owner = store.make_user(auth_subject="sub-rb")
    farm = store.make_farm(name="RB Farm")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    animal = store.make_animal(farm=farm, created_by=owner)

    with wired_step5_app(store) as kr:
        assert (
            client.post(
                f"/api/v1/animals/{animal.id}/ai-summaries",
                headers=kr.auth_header("sub-rb"),
                json={"question_text": "Summarize"},
            ).status_code
            == 201
        )
        summaries_before = set(store.ai_summaries)
        audits_before = len(store.audit_logs)

        store.fail_on_audit_add = True
        with pytest.raises(RuntimeError, match="Simulated audit failure"):
            client.get(
                f"/api/v1/animals/{animal.id}/ai-summaries",
                headers=kr.auth_header("sub-rb"),
            )
        store.fail_on_audit_add = False

        # Rollback: no read audit persisted, summary rows untouched.
        assert _read_audits(store) == []
        assert len(store.audit_logs) == audits_before
        assert set(store.ai_summaries) == summaries_before
