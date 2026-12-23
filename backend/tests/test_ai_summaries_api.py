"""Unit/API tests for deterministic Option-A-scoped grounded AI summaries."""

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
