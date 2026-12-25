"""Comprehensive deterministic tests for Task 6: Evidence-Based Welfare Assessment Engine."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
import pytest

from app.api.v1.endpoints.smart_shed import get_job_manager
from app.core.config import Settings
from app.main import app
from tests.step4_fakes import Step4Store, wired_step4_app
from app.schemas.smart_shed import (
    BehaviorLabel,
    BehaviorObservation,
    ClassificationMethod,
    EvidenceQuality,
    SmartShedBehaviorsResponse,
    SmartShedJobResponse,
)
from app.schemas.smart_shed_welfare import WelfareAssessmentConfig
from app.services.smart_shed import (
    LocalVideoStorage,
    SmartShedJobManager,
    UltralyticsYoloByteTrackEngine,
    aggregate_welfare_features,
    assess_animal_welfare,
    assess_job_welfare,
)


def _obs(
    tid: int,
    ts: float,
    behavior: BehaviorLabel,
    *,
    frame: int | None = None,
    conf: float = 0.85,
    method: ClassificationMethod = "model",
    quality: EvidenceQuality = "high",
    notes: str | None = None,
) -> BehaviorObservation:
    return BehaviorObservation(
        track_id=tid,
        frame_number=frame if frame is not None else int(round(ts * 2)),
        timestamp_seconds=ts,
        behavior=behavior,
        raw_behavior=behavior,
        confidence=conf,
        evidence_quality=quality,
        classification_method=method,
        evidence_source="unit_test",
        notes=notes,
    )


def _cfg(**overrides: Any) -> WelfareAssessmentConfig:
    defaults: dict[str, Any] = {
        "min_observation_duration_seconds": 10.0,
        "min_known_behavior_percent": 60.0,
        "min_average_confidence": 0.50,
        "min_observation_count": 6,
        "max_gap_seconds": 5.0,
        "attention_lying_bout_seconds": 15.0,
        "attention_inactive_seconds": 12.0,
        "alert_min_confidence": 0.65,
        "alert_min_reliable_observations": 3,
        "scoring_enabled": False,
    }
    defaults.update(overrides)
    return WelfareAssessmentConfig(**defaults)


def _seed_completed_job(
    storage: LocalVideoStorage,
    job_id: str,
    video_id: str,
    observations: list[BehaviorObservation],
    *,
    behavior_available: bool = True,
    farm_id: Any = None,
) -> None:
    out_dir = storage.build_output_dir(job_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    if behavior_available:
        payload = SmartShedBehaviorsResponse(
            job_id=job_id,
            video_id=video_id,
            total_observations=len(observations),
            returned_observations=len(observations),
            observations=observations,
        )
        storage.write_json_atomic(out_dir / "behaviors.json", payload.model_dump_json(indent=2))

    job = SmartShedJobResponse(
        job_id=job_id,
        video_id=video_id,
        farm_id=farm_id,
        status="completed",
        created_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        output_available=True,
        behavior_available=behavior_available,
    )
    storage.write_json_atomic(storage.build_job_path(job_id), job.model_dump_json(indent=2))


def test_sufficient_observations_multiple_behaviors_no_default_score() -> None:
    """Multiple reliable behaviours yield OBSERVATIONS_AVAILABLE with scoring off by default."""
    obs = [
        _obs(1, 0.0, "STANDING"),
        _obs(1, 3.0, "STANDING"),
        _obs(1, 6.0, "WALKING"),
        _obs(1, 9.0, "WALKING"),
        _obs(1, 12.0, "FEEDING"),
        _obs(1, 15.0, "DRINKING"),
        _obs(1, 18.0, "LYING"),
    ]
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res.status == "OBSERVATIONS_AVAILABLE"
    assert res.provisional_score is None
    assert res.scoring_enabled is False
    assert res.evidence.evidence_quality == "moderate"
    assert res.total_observed_duration_seconds == pytest.approx(18.0)
    assert res.known_behavior_percent == 100.0
    assert res.assessed_at.tzinfo == timezone.utc
    assert res.potential_concerns == []


def test_very_short_duration_returns_insufficient_evidence() -> None:
    obs = [_obs(1, i * 0.5, "STANDING") for i in range(6)]  # only 2.5s
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=_cfg(scoring_enabled=True))
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert res.provisional_score is None  # NEVER assign low score for missing data!
    assert any("duration is too short" in r.lower() for r in res.insufficiency_reasons)
    assert "absence of evidence" in res.explanation.lower()


def test_mostly_unknown_behavior_returns_insufficient_evidence() -> None:
    obs = [
        _obs(1, 0.0, "UNKNOWN", conf=0.25, quality="insufficient"),
        _obs(1, 3.0, "UNKNOWN", conf=0.25, quality="insufficient"),
        _obs(1, 6.0, "UNKNOWN", conf=0.25, quality="insufficient"),
        _obs(1, 9.0, "UNKNOWN", conf=0.25, quality="insufficient"),
        _obs(1, 12.0, "STANDING", conf=0.80, quality="moderate"),
        _obs(1, 15.0, "UNKNOWN", conf=0.25, quality="insufficient"),
    ]
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert res.known_behavior_percent < 60.0
    assert any("known behaviour coverage" in r.lower() for r in res.insufficiency_reasons)


def test_low_classification_confidence_returns_insufficient_evidence() -> None:
    obs = [
        _obs(1, i * 3.0, "STANDING", conf=0.32, quality="low")
        for i in range(6)
    ]
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert any("confidence" in r.lower() for r in res.insufficiency_reasons)


def test_missing_feeding_and_drinking_never_inferred_from_zones() -> None:
    """Heuristic mode with zone-overlap notes keeps feeding/drinking indicators unavailable."""
    obs = [
        _obs(
            1,
            i * 3.0,
            "STANDING",
            conf=0.70,
            method="heuristic",
            quality="moderate",
            notes="Overlaps feeding zone f1 (80%); overlaps water zone w1 (60%).",
        )
        for i in range(6)
    ]
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    by_name = {ind.indicator: ind for ind in res.indicators}
    assert by_name["feeding_activity"].available is False
    assert by_name["feeding_activity"].status == "unavailable"
    assert by_name["drinking_activity"].available is False
    assert by_name["drinking_activity"].status == "unavailable"
    assert res.behavior_breakdown["FEEDING"].duration_seconds == 0.0
    assert res.behavior_breakdown["DRINKING"].duration_seconds == 0.0
    assert res.evidence.evidence_quality == "moderate"  # capped for heuristic-only


def test_repeated_prolonged_lying_reliable_vs_heuristic() -> None:
    """Reliable model-based prolonged lying triggers ATTENTION_REQUIRED; heuristic does not."""
    model_obs = [
        _obs(1, i * 3.0, "LYING", conf=0.88, method="model", quality="high")
        for i in range(7)  # 18.0s continuous lying > 15.0s threshold
    ]
    res_model = assess_animal_welfare(model_obs, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res_model.status == "ATTENTION_REQUIRED"
    assert any("lying" in c.lower() for c in res_model.potential_concerns)
    assert "human review recommended" in res_model.recommended_action.lower()
    # Non-diagnostic check
    joined = (res_model.explanation + " " + res_model.recommended_action).lower()
    for forbidden in ("sick", "mastitis", "definitely stressed"):
        assert forbidden not in joined

    # Heuristic-only prolonged lying must NOT trigger false alert
    heur_obs = [
        _obs(1, i * 3.0, "LYING", conf=0.70, method="heuristic", quality="low")
        for i in range(7)
    ]
    res_heur = assess_animal_welfare(heur_obs, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res_heur.status == "OBSERVATIONS_AVAILABLE"
    lying_ind = next(i for i in res_heur.indicators if i.indicator == "resting_pattern")
    assert lying_ind.status == "monitor"


def test_repeated_standing_is_neutral_descriptive() -> None:
    obs = [_obs(1, i * 3.0, "STANDING", conf=0.85) for i in range(7)]
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res.status == "OBSERVATIONS_AVAILABLE"
    mv = next(i for i in res.indicators if i.indicator == "movement_pattern")
    assert mv.status == "within_observed_norm"


def test_overlapping_duplicate_out_of_order_and_missing_timestamps() -> None:
    """Aggregator must sort, deduplicate, never double-count overlaps, and skip invalid rows."""
    valid_unordered = [
        _obs(1, 9.0, "WALKING", conf=0.80),
        _obs(1, 0.0, "STANDING", conf=0.75),
        _obs(1, 3.0, "STANDING", conf=0.60, method="heuristic", quality="low"),
        _obs(1, 3.0, "STANDING", conf=0.92, method="model", quality="high"),  # duplicate better
        _obs(1, 6.0, "WALKING", conf=0.85),
        _obs(1, 12.0, "WALKING", conf=0.85),
        _obs(1, 15.0, "WALKING", conf=0.85),
    ]
    invalid_row = SimpleNamespace(track_id=1, timestamp_seconds=None, confidence=0.9)
    mixed: list[Any] = [*valid_unordered, invalid_row]

    feats = aggregate_welfare_features(mixed, track_id=1, config=_cfg())
    assert feats.invalid_observations_skipped == 1
    assert feats.duplicate_observations_removed == 1
    assert feats.overlapping_intervals_collapsed == 1
    assert feats.total_observations == 6
    # Total duration strictly 0..15 => 15.0s (NOT 18.0s!)
    assert feats.total_observed_duration_seconds == pytest.approx(15.0)
    assert feats.by_behavior["STANDING"].duration_seconds == pytest.approx(6.0)
    assert feats.by_behavior["WALKING"].duration_seconds == pytest.approx(9.0)
    assert feats.transition_count == 1
    # Duplicate winner kept higher-quality model observation
    assert feats.model_based_observations == 6


def test_sustained_inactivity_alert_and_no_false_alert_from_low_confidence() -> None:
    # Reliable prolonged inactivity -> ATTENTION_REQUIRED
    obs_inact = [_obs(1, i * 3.0, "INACTIVE", conf=0.86) for i in range(6)]  # 15s >= 12s
    res = assess_animal_welfare(obs_inact, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res.status == "ATTENTION_REQUIRED"
    assert any("inactivity" in c.lower() for c in res.potential_concerns)

    # Mostly normal with one isolated low-conf INACTIVE -> NO false alert
    obs_isolated = [
        _obs(1, 0.0, "STANDING", conf=0.85),
        _obs(1, 3.0, "STANDING", conf=0.85),
        _obs(1, 6.0, "WALKING", conf=0.85),
        _obs(1, 9.0, "INACTIVE", conf=0.45, quality="low"),  # isolated low-conf
        _obs(1, 12.0, "STANDING", conf=0.85),
        _obs(1, 15.0, "WALKING", conf=0.85),
    ]
    res_iso = assess_animal_welfare(obs_isolated, job_id="j1", video_id="v1", track_id=1, config=_cfg())
    assert res_iso.status == "OBSERVATIONS_AVAILABLE"
    assert res_iso.potential_concerns == []


def test_missing_gap_never_counted_as_inactivity_or_observed_duration() -> None:
    """Gap > max_gap_seconds splits into distinct intervals without inflating duration."""
    obs = [
        _obs(1, 0.0, "STANDING"),
        _obs(1, 3.0, "STANDING"),
        _obs(1, 6.0, "STANDING"),
        # 24-second missing gap (must NOT count as observed or INACTIVE!)
        _obs(1, 30.0, "WALKING"),
        _obs(1, 33.0, "WALKING"),
        _obs(1, 36.0, "WALKING"),
    ]
    feats = aggregate_welfare_features(obs, track_id=1, config=_cfg(max_gap_seconds=5.0))
    assert feats.distinct_observation_intervals == 2
    assert feats.total_observed_duration_seconds == pytest.approx(12.0)  # 6s + 6s
    assert feats.by_behavior["INACTIVE"].duration_seconds == 0.0


def test_optional_scoring_renormalizes_without_penalizing_unavailable() -> None:
    obs = [_obs(1, i * 3.0, "STANDING", conf=0.80, method="heuristic", quality="moderate") for i in range(6)]
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=_cfg(scoring_enabled=True))
    assert res.status == "OBSERVATIONS_AVAILABLE"
    assert res.provisional_score == pytest.approx(80.0)
    by_name = {i.indicator: i for i in res.indicators}
    assert by_name["feeding_activity"].score is None
    assert by_name["drinking_activity"].score is None


def test_multiple_track_ids_and_welfare_api_endpoints(tmp_path: Path) -> None:
    """Verify all 3 new API endpoints, window filtering, 400/404/409, and regression safety."""
    settings = Settings(
        SMART_SHED_ENABLED=True,
        SMART_SHED_STORAGE_DIR=str(tmp_path / "storage"),
        SMART_SHED_WELFARE_MIN_DURATION_SECONDS=10.0,
        SMART_SHED_WELFARE_MIN_OBSERVATIONS=5,
        SMART_SHED_WELFARE_MIN_KNOWN_PERCENT=60.0,
        SMART_SHED_WELFARE_MIN_CONFIDENCE=0.50,
        SMART_SHED_WELFARE_MAX_GAP_SECONDS=5.0,
        SMART_SHED_WELFARE_ATTENTION_INACTIVE_SECONDS=12.0,
        SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE=0.65,
    )
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    job_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    job_off_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    vid_id = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

    observations = [
        # Track 1: sufficient OBSERVATIONS_AVAILABLE
        *[_obs(1, i * 3.0, "STANDING" if i < 3 else "WALKING", conf=0.85) for i in range(6)],
        # Track 2: short INSUFFICIENT_EVIDENCE
        _obs(2, 0.0, "UNKNOWN", conf=0.25, quality="insufficient"),
        _obs(2, 2.0, "UNKNOWN", conf=0.25, quality="insufficient"),
        # Track 3: sustained reliable INACTIVE -> ATTENTION_REQUIRED
        *[_obs(3, i * 3.0, "INACTIVE", conf=0.88) for i in range(6)],
    ]
    store = Step4Store()
    owner = store.make_user(auth_subject="sub-welf-owner")
    coop = store.make_coop(name="Coop Welf", code="CWLF")
    farm = store.make_farm(name="Farm Welf", coop=coop)
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    _seed_completed_job(storage, job_id, vid_id, observations, behavior_available=True, farm_id=farm.id)
    _seed_completed_job(storage, job_off_id, vid_id, [], behavior_available=False, farm_id=farm.id)

    manager = SmartShedJobManager(
        storage=storage,
        engine=UltralyticsYoloByteTrackEngine(),
        settings=settings,
    )

    with wired_step4_app(store) as kr:
        app.dependency_overrides[get_job_manager] = lambda: manager
        headers = kr.auth_header("sub-welf-owner")
        client = TestClient(app)

        # 1. Single animal welfare
        r1 = client.get(
            f"/api/v1/smart-shed/animals/1/welfare?job_id={job_id}",
            headers=headers,
        )
        assert r1.status_code == 200
        assert r1.json()["status"] == "OBSERVATIONS_AVAILABLE"
        assert r1.json()["provisional_score"] is None

        # Window filter narrowing Track 1 below min duration -> INSUFFICIENT_EVIDENCE
        r1_short = client.get(
            f"/api/v1/smart-shed/animals/1/welfare?job_id={job_id}&window_start=0&window_end=3",
            headers=headers,
        )
        assert r1_short.status_code == 200
        assert r1_short.json()["status"] == "INSUFFICIENT_EVIDENCE"

        # Invalid window bounds -> 400
        assert (
            client.get(
                f"/api/v1/smart-shed/animals/1/welfare?job_id={job_id}&window_start=10&window_end=2",
                headers=headers,
            ).status_code
            == 400
        )

        # Unknown track -> 404
        assert (
            client.get(
                f"/api/v1/smart-shed/animals/999/welfare?job_id={job_id}",
                headers=headers,
            ).status_code
            == 404
        )

        # Disabled behaviour job -> 409
        assert (
            client.get(
                f"/api/v1/smart-shed/jobs/{job_off_id}/welfare",
                headers=headers,
            ).status_code
            == 409
        )

        # 2. Job welfare (all 3 tracks)
        rj = client.get(f"/api/v1/smart-shed/jobs/{job_id}/welfare", headers=headers)
        assert rj.status_code == 200
        jdata = rj.json()
        assert jdata["total_tracks_assessed"] == 3
        assert jdata["status_counts"] == {
            "INSUFFICIENT_EVIDENCE": 1,
            "OBSERVATIONS_AVAILABLE": 1,
            "ATTENTION_REQUIRED": 1,
        }

        # 3. Aggregate analytics across jobs
        ra = client.get("/api/v1/smart-shed/analytics/welfare", headers=headers)
        assert ra.status_code == 200
        adata = ra.json()
        assert adata["total_jobs_evaluated"] == 1
        assert adata["total_tracks_assessed"] == 3
        assert adata["status_counts"]["INSUFFICIENT_EVIDENCE"] == 1
        assert adata["status_counts"]["ATTENTION_REQUIRED"] == 1
        assert str(tmp_path) not in ra.text


def test_recover_interrupted_jobs_marks_pending_and_processing_failed(tmp_path: Path) -> None:
    """Orphaned in-flight jobs must transition to failed on manager recovery."""
    settings = Settings(
        _env_file=None,
        SMART_SHED_ENABLED=True,
        SMART_SHED_STORAGE_DIR=str(tmp_path / "storage"),
    )
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    manager = SmartShedJobManager(
        storage=storage,
        engine=UltralyticsYoloByteTrackEngine(),
        settings=settings,
    )
    video_id = "11111111-1111-4111-8111-111111111111"
    from uuid import uuid4
    farm_id = uuid4()
    now = datetime.now(timezone.utc)
    jobs = [
        ("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "pending"),
        ("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "processing"),
        ("cccccccc-cccc-4ccc-8ccc-cccccccccccc", "completed"),
        ("dddddddd-dddd-4ddd-8ddd-dddddddddddd", "failed"),
    ]
    for jid, jstatus in jobs:
        job = SmartShedJobResponse(
            job_id=jid,
            video_id=video_id,
            farm_id=farm_id,
            status=jstatus,
            created_at=now,
            output_available=(jstatus == "completed"),
        )
        storage.write_json_atomic(storage.build_job_path(jid), job.model_dump_json(indent=2))

    recovered = manager.recover_interrupted_jobs()
    assert recovered == 2

    assert manager.get_job(jobs[0][0]).status == "failed"
    assert "restarted" in (manager.get_job(jobs[0][0]).error_message or "").lower()
    assert manager.get_job(jobs[1][0]).status == "failed"
    assert manager.get_job(jobs[2][0]).status == "completed"
    assert manager.get_job(jobs[3][0]).status == "failed"
