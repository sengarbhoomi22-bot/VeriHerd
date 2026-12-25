"""Unit/API tests for bonus run maker-checker and privacy-safe public milk batch QR."""

from datetime import date, datetime, timezone
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.models.welfare import WelfareRuleVersion, WelfareTier
from tests.step4_fakes import Step4Store, wired_step4_app

client = TestClient(app)


def _make_welfare_tier(
    store: Step4Store,
    *,
    farm,
    tier: str,
    period_start: date = date(2026, 11, 1),
    period_end: date = date(2026, 11, 30),
) -> WelfareTier:
    """Insert an authoritative persisted welfare-tier record for a farm."""
    now = datetime.now(timezone.utc)
    rule = WelfareRuleVersion(
        id=uuid.uuid4(),
        version_code=f"rv-{uuid.uuid4().hex[:12]}",
        name="Test welfare rules",
        status="approved",
        active_principles=[],
        deferred_principles=[],
        rule_config={},
        created_at=now,
        updated_at=now,
    )
    store.rule_versions[rule.id] = rule
    wt = WelfareTier(
        id=uuid.uuid4(),
        farm_id=farm.id,
        rule_version_id=rule.id,
        period_start=period_start,
        period_end=period_end,
        tier=tier,
        principle_scores={},
        indicator_inputs={},
        reasons=[],
        critical_floor_breached=False,
        calculated_at=now,
    )
    store.welfare_tiers[wt.id] = wt
    return wt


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
    gold_tier = _make_welfare_tier(store, farm=farm_a, tier="gold")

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
                        "welfare_tier_id": str(gold_tier.id),
                        "litres": "125.50",
                        "verification_state": "verified",
                    }
                ]
            },
        )
        assert r_calc.status_code == 200
        assert r_calc.json()["run"]["status"] == "pending_approval"
        assert r_calc.json()["run"]["total_amount"] == "251.00"
        calc_line = r_calc.json()["lines"][0]
        assert calc_line["eligible_tier"] == "gold"
        assert calc_line["rate_per_litre"] == "2.0000"
        assert calc_line["amount"] == "251.00"
        assert calc_line["welfare_tier_id"] == str(gold_tier.id)
        assert calc_line["calculation_snapshot"]["bonus_rule_config"] == {"gold": "2.00"}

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

        # Approved runs cannot be recalculated -> 409
        assert (
            client.post(
                f"/api/v1/bonus-runs/{run_id}/calculate",
                headers=kr.auth_header("sub-a2"),
                json={
                    "lines": [
                        {
                            "farm_id": str(farm_a.id),
                            "welfare_tier_id": str(gold_tier.id),
                            "litres": "1.00",
                        }
                    ]
                },
            ).status_code
            == 409
        )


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


def test_bonus_calculation_uses_persisted_config_and_welfare_tier() -> None:
    """M5: rates, eligibility, and amounts derive from stored records only."""
    store = Step4Store()
    admin1 = store.make_user(auth_subject="sub-m5-a1")
    admin2 = store.make_user(auth_subject="sub-m5-a2")
    coop = store.make_coop(name="Coop M5", code="CM5")
    store.make_coop_membership(user=admin1, coop=coop, role="coop_admin")
    store.make_coop_membership(user=admin2, coop=coop, role="coop_admin")

    farm_gold = store.make_farm(name="Gold Farm", coop=coop)
    farm_silver = store.make_farm(name="Silver Farm", coop=coop)
    farm_bronze = store.make_farm(name="Bronze Farm", coop=coop)
    farm_none = store.make_farm(name="No Tier Farm", coop=coop)
    gold_tier = _make_welfare_tier(store, farm=farm_gold, tier="gold")
    silver_tier = _make_welfare_tier(store, farm=farm_silver, tier="silver")
    bronze_tier = _make_welfare_tier(store, farm=farm_bronze, tier="bronze")

    with wired_step4_app(store) as kr:
        r_run = client.post(
            f"/api/v1/cooperatives/{coop.id}/bonus-runs",
            headers=kr.auth_header("sub-m5-a1"),
            json={
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "run_number": 1,
                "bonus_rule_config": {"gold": "2.00", "silver": "1.00"},
            },
        )
        assert r_run.status_code == 201
        run_id = r_run.json()["id"]

        # Caller cannot inject rate/tier/eligibility fields -> schema 422
        for forbidden in (
            {"rate_per_litre": "99.0000"},
            {"eligible_tier": "gold"},
            {"eligible_tier": "gold", "rate_per_litre": "0.01"},
        ):
            line = {
                "farm_id": str(farm_gold.id),
                "welfare_tier_id": str(gold_tier.id),
                "litres": "10.00",
            }
            line.update(forbidden)
            assert (
                client.post(
                    f"/api/v1/bonus-runs/{run_id}/calculate",
                    headers=kr.auth_header("sub-m5-a1"),
                    json={"lines": [line]},
                ).status_code
                == 422
            )

        # Welfare tier record belonging to a different farm -> 404
        assert (
            client.post(
                f"/api/v1/bonus-runs/{run_id}/calculate",
                headers=kr.auth_header("sub-m5-a1"),
                json={
                    "lines": [
                        {
                            "farm_id": str(farm_gold.id),
                            "welfare_tier_id": str(silver_tier.id),
                            "litres": "10.00",
                        }
                    ]
                },
            ).status_code
            == 404
        )

        # Persisted config + actual tiers decide every line
        r_calc = client.post(
            f"/api/v1/bonus-runs/{run_id}/calculate",
            headers=kr.auth_header("sub-m5-a1"),
            json={
                "lines": [
                    {
                        "farm_id": str(farm_gold.id),
                        "welfare_tier_id": str(gold_tier.id),
                        "litres": "100.00",
                        "verification_state": "verified",
                    },
                    {
                        "farm_id": str(farm_silver.id),
                        "welfare_tier_id": str(silver_tier.id),
                        "litres": "50.00",
                    },
                    {
                        "farm_id": str(farm_bronze.id),
                        "welfare_tier_id": str(bronze_tier.id),
                        "litres": "50.00",
                        "verification_state": "verified",
                    },
                    {
                        "farm_id": str(farm_none.id),
                        "litres": "50.00",
                        "verification_state": "verified",
                    },
                ]
            },
        )
        assert r_calc.status_code == 200
        body = r_calc.json()
        assert body["run"]["status"] == "pending_approval"
        # gold 100*2.00 + silver 50*1.00 + bronze 0 + none 0 = 250.00
        assert body["run"]["total_amount"] == "250.00"
        lines = {ln["farm_id"]: ln for ln in body["lines"]}

        gl = lines[str(farm_gold.id)]
        assert gl["eligible_tier"] == "gold"
        assert gl["rate_per_litre"] == "2.0000"
        assert gl["amount"] == "200.00"
        assert gl["verification_state"] == "verified"
        assert gl["welfare_tier_id"] == str(gold_tier.id)

        sl = lines[str(farm_silver.id)]
        assert sl["eligible_tier"] == "silver"
        assert sl["rate_per_litre"] == "1.0000"
        assert sl["amount"] == "50.00"

        # Bronze tier is valid but absent from config -> ineligible, zero bonus
        bl = lines[str(farm_bronze.id)]
        assert bl["eligible_tier"] == "bronze"
        assert bl["rate_per_litre"] == "0.0000"
        assert bl["amount"] == "0.00"
        assert bl["verification_state"] == "ineligible"

        # No welfare-tier record -> never silently eligible
        nl = lines[str(farm_none.id)]
        assert nl["eligible_tier"] == "not_verified"
        assert nl["welfare_tier_id"] is None
        assert nl["rate_per_litre"] == "0.0000"
        assert nl["amount"] == "0.00"
        assert nl["verification_state"] == "ineligible"

        # Persisted lines match the response and stored config snapshot
        stored = {
            str(ln.farm_id): ln for ln in store.bonus_lines.values()
        }
        assert set(stored) == {str(f.id) for f in (farm_gold, farm_silver, farm_bronze, farm_none)}
        assert str(stored[str(farm_gold.id)].amount) == gl["amount"]
        assert stored[str(farm_bronze.id)].verification_state == "ineligible"

        # Calculation does not approve the run (maker-checker preserved)
        assert body["run"]["status"] == "pending_approval"
        assert body["run"]["approved_by_user_id"] is None
        # Calculator still cannot approve own run
        assert (
            client.post(
                f"/api/v1/bonus-runs/{run_id}/approve",
                headers=kr.auth_header("sub-m5-a1"),
                json={},
            ).status_code
            == 403
        )


def test_bonus_calculation_rejects_malformed_stored_config() -> None:
    """M5: missing/malformed persisted bonus_rule_config fails safely."""
    store = Step4Store()
    admin = store.make_user(auth_subject="sub-m5c-a")
    coop = store.make_coop(name="Coop Cfg", code="CCFG")
    store.make_coop_membership(user=admin, coop=coop, role="coop_admin")
    farm = store.make_farm(name="Farm C", coop=coop)
    tier = _make_welfare_tier(store, farm=farm, tier="gold")

    bad_configs = [
        {},
        {"gold": "not-a-number"},
        {"platinum": "1.00"},
        {"gold": -1},
        {"gold": True},
        {"gold": {"nested": "rate"}},
    ]
    with wired_step4_app(store) as kr:
        for idx, bad in enumerate(bad_configs):
            r_run = client.post(
                f"/api/v1/cooperatives/{coop.id}/bonus-runs",
                headers=kr.auth_header("sub-m5c-a"),
                json={
                    "period_start": "2026-11-01",
                    "period_end": "2026-11-30",
                    "run_number": idx + 1,
                    "bonus_rule_config": bad,
                },
            )
            assert r_run.status_code == 201
            run_id = r_run.json()["id"]
            store.audit_logs.clear()
            r_calc = client.post(
                f"/api/v1/bonus-runs/{run_id}/calculate",
                headers=kr.auth_header("sub-m5c-a"),
                json={
                    "lines": [
                        {
                            "farm_id": str(farm.id),
                            "welfare_tier_id": str(tier.id),
                            "litres": "10.00",
                        }
                    ]
                },
            )
            assert r_calc.status_code == 422
            # No partial bonus lines persisted; run remains draft; no audit
            assert not any(
                ln.bonus_run_id == uuid.UUID(run_id)
                for ln in store.bonus_lines.values()
            )
            assert store.bonus_runs[uuid.UUID(run_id)].status == "draft"
            assert store.audit_logs == []


def test_bonus_calculation_audit_failure_rolls_back() -> None:
    """M5: audit persistence failure leaves no partial calculation."""
    store = Step4Store()
    admin = store.make_user(auth_subject="sub-m5r-a")
    coop = store.make_coop(name="Coop Roll", code="CROLL")
    store.make_coop_membership(user=admin, coop=coop, role="coop_admin")
    farm = store.make_farm(name="Farm R", coop=coop)
    tier = _make_welfare_tier(store, farm=farm, tier="gold")

    with wired_step4_app(store) as kr:
        r_run = client.post(
            f"/api/v1/cooperatives/{coop.id}/bonus-runs",
            headers=kr.auth_header("sub-m5r-a"),
            json={
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "run_number": 1,
                "bonus_rule_config": {"gold": "2.00"},
            },
        )
        run_id = uuid.UUID(r_run.json()["id"])

        store.fail_on_audit_add = True
        fail_client = TestClient(app, raise_server_exceptions=False)
        r_fail = fail_client.post(
            f"/api/v1/bonus-runs/{run_id}/calculate",
            headers=kr.auth_header("sub-m5r-a"),
            json={
                "lines": [
                    {
                        "farm_id": str(farm.id),
                        "welfare_tier_id": str(tier.id),
                        "litres": "10.00",
                    }
                ]
            },
        )
        store.fail_on_audit_add = False
        assert r_fail.status_code == 500
        assert store.bonus_runs[run_id].status == "draft"
        assert store.bonus_runs[run_id].total_amount == 0
        assert not any(ln.bonus_run_id == run_id for ln in store.bonus_lines.values())

        # Retry succeeds cleanly after the failed attempt
        r_ok = client.post(
            f"/api/v1/bonus-runs/{run_id}/calculate",
            headers=kr.auth_header("sub-m5r-a"),
            json={
                "lines": [
                    {
                        "farm_id": str(farm.id),
                        "welfare_tier_id": str(tier.id),
                        "litres": "10.00",
                    }
                ]
            },
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["run"]["total_amount"] == "20.00"


def test_bonus_amount_uses_decimal_half_up_rounding() -> None:
    """M5: financial formula keeps Decimal precision and ROUND_HALF_UP."""
    store = Step4Store()
    admin = store.make_user(auth_subject="sub-m5d-a")
    coop = store.make_coop(name="Coop Dec", code="CDEC")
    store.make_coop_membership(user=admin, coop=coop, role="coop_admin")
    farm = store.make_farm(name="Farm D", coop=coop)
    tier = _make_welfare_tier(store, farm=farm, tier="gold")

    with wired_step4_app(store) as kr:
        r_run = client.post(
            f"/api/v1/cooperatives/{coop.id}/bonus-runs",
            headers=kr.auth_header("sub-m5d-a"),
            json={
                "period_start": "2026-11-01",
                "period_end": "2026-11-30",
                "run_number": 1,
                "bonus_rule_config": {"gold": "1.00"},
            },
        )
        run_id = r_run.json()["id"]
        # 2.685 * 1.00 = 2.685 -> HALF_UP 2.69 (banker's rounding would give 2.68)
        r_calc = client.post(
            f"/api/v1/bonus-runs/{run_id}/calculate",
            headers=kr.auth_header("sub-m5d-a"),
            json={
                "lines": [
                    {
                        "farm_id": str(farm.id),
                        "welfare_tier_id": str(tier.id),
                        "litres": "2.685",
                    }
                ]
            },
        )
        assert r_calc.status_code == 200
        assert r_calc.json()["lines"][0]["amount"] == "2.69"
        assert r_calc.json()["run"]["total_amount"] == "2.69"
