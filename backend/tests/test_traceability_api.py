"""Unit/API tests for bonus run maker-checker and privacy-safe public milk batch QR."""

from fastapi.testclient import TestClient

from app.main import app
from tests.step4_fakes import Step4Store, wired_step4_app

client = TestClient(app)


def test_bonus_run_maker_checker_and_cross_coop_isolation() -> None:
    store = Step4Store()
    admin1 = store.make_user(auth_subject="sub-a1")
    admin2 = store.make_user(auth_subject="sub-a2")
    coop_a = store.make_coop(name="Coop A", code="CA")
    coop_b = store.make_coop(name="Coop B", code="CB")
    store.make_coop_membership(user=admin1, coop=coop_a, role="coop_admin")
    store.make_coop_membership(user=admin2, coop=coop_a, role="coop_admin")

    farm_a = store.make_farm(name="Farm A", coop=coop_a)
    farm_b = store.make_farm(name="Farm B", coop=coop_b)

    with wired_step4_app(store) as kr:
        r_run = client.post(
            f"/api/v1/cooperatives/{coop_a.id}/bonus-runs",
            headers=kr.auth_header("sub-a1"),
            json={
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "run_number": 1,
                "bonus_rule_config": {"gold": "2.00"},
            },
        )
        assert r_run.status_code == 201
        run_id = r_run.json()["id"]

        # Cross-coop farm rejected during calculation -> 404
        assert (
            client.post(
                f"/api/v1/bonus-runs/{run_id}/calculate",
                headers=kr.auth_header("sub-a1"),
                json={
                    "lines": [
                        {
                            "farm_id": str(farm_b.id),
                            "litres": "100.00",
                            "eligible_tier": "gold",
                            "rate_per_litre": "2.0000",
                        }
                    ]
                },
            ).status_code
            == 404
        )

        # Admin 1 calculates run -> pending_approval
        r_calc = client.post(
            f"/api/v1/bonus-runs/{run_id}/calculate",
            headers=kr.auth_header("sub-a1"),
            json={
                "lines": [
                    {
                        "farm_id": str(farm_a.id),
                        "litres": "125.50",
                        "eligible_tier": "gold",
                        "rate_per_litre": "2.0000",
                    }
                ]
            },
        )
        assert r_calc.status_code == 200
        assert r_calc.json()["run"]["status"] == "pending_approval"
        assert r_calc.json()["run"]["total_amount"] == "251.00"

        # Maker-checker: Admin 1 CANNOT approve own run -> 403
        assert (
            client.post(
                f"/api/v1/bonus-runs/{run_id}/approve",
                headers=kr.auth_header("sub-a1"),
                json={},
            ).status_code
            == 403
        )

        # Separate active coop_admin (Admin 2) approves -> 200
        r_app = client.post(
            f"/api/v1/bonus-runs/{run_id}/approve",
            headers=kr.auth_header("sub-a2"),
            json={"notes": "Reviewed and approved"},
        )
        assert r_app.status_code == 200
        assert r_app.json()["status"] == "approved"
        assert r_app.json()["approved_by_user_id"] == str(admin2.id)


def test_milk_batch_reconciliation_and_privacy_safe_public_qr() -> None:
    store = Step4Store()
    admin = store.make_user(auth_subject="sub-ca")
    coop = store.make_coop(name="Coop A", code="CA")
    store.make_coop_membership(user=admin, coop=coop, role="coop_admin")
    farm_1 = store.make_farm(name="Secret Farm One", coop=coop)
    farm_2 = store.make_farm(name="Secret Farm Two", coop=coop)

    with wired_step4_app(store) as kr:
        r_batch = client.post(
            f"/api/v1/cooperatives/{coop.id}/milk-batches",
            headers=kr.auth_header("sub-ca"),
            json={
                "batch_code": "BATCH-2026-11-01",
                "collection_period_start": "2026-11-01",
                "collection_period_end": "2026-11-01",
                "total_volume": "100.00",
                "volume_unit": "litres",
            },
        )
        assert r_batch.status_code == 201
        batch_id = r_batch.json()["id"]
        qr_token = r_batch.json()["public_qr_code"]

        # Draft batch is NOT publicly accessible -> 404
        assert client.get(f"/api/v1/public/milk-batches/{qr_token}").status_code == 404

        # Add share summing to 60 -> publishing must fail (422)
        client.post(
            f"/api/v1/milk-batches/{batch_id}/shares",
            headers=kr.auth_header("sub-ca"),
            json={
                "farm_id": str(farm_1.id),
                "tier_at_collection": "gold",
                "share_value": "60.0000",
                "share_unit": "litres",
            },
        )
        assert (
            client.post(
                f"/api/v1/milk-batches/{batch_id}/publish",
                headers=kr.auth_header("sub-ca"),
            ).status_code
            == 422
        )

        # Add remaining 40 -> publishing succeeds (200)
        client.post(
            f"/api/v1/milk-batches/{batch_id}/shares",
            headers=kr.auth_header("sub-ca"),
            json={
                "farm_id": str(farm_2.id),
                "tier_at_collection": "silver",
                "share_value": "40.0000",
                "share_unit": "litres",
            },
        )
        assert (
            client.post(
                f"/api/v1/milk-batches/{batch_id}/publish",
                headers=kr.auth_header("sub-ca"),
            ).status_code
            == 200
        )

        # Public QR endpoint (no auth header) returns aggregate tiers ONLY (zero farm PII)
        r_pub = client.get(f"/api/v1/public/milk-batches/{qr_token}")
        assert r_pub.status_code == 200
        raw_text = r_pub.text
        assert "Secret Farm One" not in raw_text
        assert "Secret Farm Two" not in raw_text
        assert str(farm_1.id) not in raw_text
        assert str(farm_2.id) not in raw_text
        assert r_pub.json()["tier_aggregates"] == [
            {
                "tier": "gold",
                "share_unit": "litres",
                "total_share_value": "60.0000",
                "share_percent": "60.00",
            },
            {
                "tier": "silver",
                "share_unit": "litres",
                "total_share_value": "40.0000",
                "share_percent": "40.00",
            },
        ]
