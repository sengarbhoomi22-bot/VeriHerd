"""Unit/API tests for welfare rule governance and farm tier snapshot permissions."""

from fastapi.testclient import TestClient

from app.main import app
from tests.step4_fakes import Step4Store, wired_step4_app

client = TestClient(app)


def test_welfare_rules_non_zeroed_principles_and_decision_6_permissions() -> None:
    store = Step4Store()
    pa = store.make_user(auth_subject="sub-pa", platform_role="platform_admin")
    owner = store.make_user(auth_subject="sub-o")
    farmer = store.make_user(auth_subject="sub-f")
    vet = store.make_user(auth_subject="sub-vet")
    coop_admin = store.make_user(auth_subject="sub-ca")

    coop = store.make_coop(name="Coop A", code="CA")
    store.make_coop_membership(user=coop_admin, coop=coop, role="coop_admin")
    farm = store.make_farm(name="Farm A", coop=coop)
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=farmer, farm=farm, role="farmer")
    store.make_farm_membership(user=vet, farm=farm, role="veterinarian")

    with wired_step4_app(store) as kr:
        # Only platform_admin can create rule versions
        assert (
            client.post(
                "/api/v1/welfare-rule-versions",
                headers=kr.auth_header("sub-o"),
                json={
                    "version_code": "v1",
                    "name": "Phase 1 Draft",
                    "active_principles": ["reproductive_health", "calf_care"],
                    "deferred_principles": ["feeding", "housing"],
                    "rule_config": {},
                },
            ).status_code
            == 403
        )

        r_rule = client.post(
            "/api/v1/welfare-rule-versions",
            headers=kr.auth_header("sub-pa"),
            json={
                "version_code": "v1",
                "name": "Phase 1 Config",
                "active_principles": ["reproductive_health", "calf_care"],
                "deferred_principles": ["feeding", "housing"],
                "rule_config": {"tier_cutoffs": {"gold": 85, "silver": 70, "bronze": 50}},
            },
        )
        assert r_rule.status_code == 201
        rule_id = r_rule.json()["id"]

        # Unapproved draft rule cannot be used for calculation -> 422
        assert (
            client.post(
                f"/api/v1/farms/{farm.id}/welfare-tiers/calculate",
                headers=kr.auth_header("sub-o"),
                json={
                    "rule_version_id": rule_id,
                    "period_start": "2026-11-01",
                    "period_end": "2026-11-30",
                    "reproductive_health_score": 88,
                },
            ).status_code
            == 422
        )

        # Platform admin approves rule -> 200
        r_app = client.patch(
            f"/api/v1/welfare-rule-versions/{rule_id}/approve",
            headers=kr.auth_header("sub-pa"),
        )
        assert r_app.status_code == 200
        assert r_app.json()["status"] == "approved"
        assert r_app.json()["approved_by_user_id"] == str(pa.id)

        # Decision 6: farmer (403), coop_admin (404), platform_admin (404) CANNOT calculate
        assert (
            client.post(
                f"/api/v1/farms/{farm.id}/welfare-tiers/calculate",
                headers=kr.auth_header("sub-f"),
                json={
                    "rule_version_id": rule_id,
                    "period_start": "2026-11-01",
                    "period_end": "2026-11-30",
                    "reproductive_health_score": 88,
                },
            ).status_code
            == 403
        )
        for denied_sub in ("sub-ca", "sub-pa"):
            assert (
                client.post(
                    f"/api/v1/farms/{farm.id}/welfare-tiers/calculate",
                    headers=kr.auth_header(denied_sub),
                    json={
                        "rule_version_id": rule_id,
                        "period_start": "2026-11-01",
                        "period_end": "2026-11-30",
                        "reproductive_health_score": 88,
                    },
                ).status_code
                == 404
            )

        # Vet calculates tier -> 201; calf_care, feeding, housing remain not_recorded/null
        r_tier = client.post(
            f"/api/v1/farms/{farm.id}/welfare-tiers/calculate",
            headers=kr.auth_header("sub-vet"),
            json={
                "rule_version_id": rule_id,
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "reproductive_health_score": 88,
            },
        )
        assert r_tier.status_code == 201
        body = r_tier.json()
        assert body["tier"] == "gold"
        for missing in ("calf_care", "feeding", "housing"):
            assert body["principle_scores"][missing]["status"] == "not_recorded"
            assert body["principle_scores"][missing]["score"] is None
            assert body["principle_scores"][missing]["included_in_tier"] is False
