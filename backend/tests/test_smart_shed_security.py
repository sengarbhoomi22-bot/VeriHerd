"""Security and farm-tenant isolation tests for Phase 2 Smart Shed endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import uuid

import cv2
from fastapi.testclient import TestClient
import numpy as np

from app.api.v1.endpoints.smart_shed import get_job_manager
from app.core.config import Settings
from app.main import app
from app.schemas.smart_shed import (
    BehaviorObservation,
    SmartShedBehaviorsResponse,
    SmartShedJobResponse,
    SmartShedVideoMetadata,
)
from app.services.smart_shed import LocalVideoStorage, SmartShedJobManager
from app.services.smart_shed.detector import UltralyticsYoloByteTrackEngine
from tests.step4_fakes import Step4Store, wired_step4_app


def _make_video(path: Path) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, 5.0, (160, 120))
    assert writer.isOpened()
    try:
        for _ in range(4):
            frame = np.full((120, 160, 3), (30, 50, 40), dtype=np.uint8)
            writer.write(frame)
    finally:
        writer.release()
    return path


def _seed_job(
    storage: LocalVideoStorage,
    *,
    job_id: str,
    video_id: str,
    farm_id: uuid.UUID | None,
) -> None:
    obs = [
        BehaviorObservation(
            track_id=1,
            frame_number=i,
            timestamp_seconds=float(i * 3),
            behavior="STANDING",
            raw_behavior="STANDING",
            confidence=0.88,
            evidence_quality="high",
            classification_method="heuristic",
            evidence_source="unit_test",
        )
        for i in range(6)
    ]
    out_dir = storage.build_output_dir(job_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = SmartShedBehaviorsResponse(
        job_id=job_id,
        video_id=video_id,
        total_observations=len(obs),
        returned_observations=len(obs),
        observations=obs,
    )
    storage.write_json_atomic(out_dir / "behaviors.json", payload.model_dump_json())
    job = SmartShedJobResponse(
        job_id=job_id,
        video_id=video_id,
        farm_id=farm_id,
        status="completed",
        created_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        output_available=True,
        behavior_available=True,
    )
    storage.write_json_atomic(storage.build_job_path(job_id), job.model_dump_json())


def test_smart_shed_requires_es256_jwt_on_all_12_routes(tmp_path: Path) -> None:
    """Every Smart Shed endpoint must reject unauthenticated requests with 401."""
    settings = Settings(
        SMART_SHED_ENABLED=False,
        SMART_SHED_STORAGE_DIR=str(tmp_path / "storage"),
    )
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    manager = SmartShedJobManager(
        storage=storage, engine=UltralyticsYoloByteTrackEngine(), settings=settings
    )
    store = Step4Store()
    farm_id = uuid.uuid4()
    vid = "11111111-1111-4111-8111-111111111111"
    jid = "22222222-2222-4222-8222-222222222222"

    with wired_step4_app(store):
        app.dependency_overrides[get_job_manager] = lambda: manager
        client = TestClient(app)

        assert (
            client.post(
                f"/api/v1/smart-shed/videos/upload?farm_id={farm_id}",
                files={"file": ("clip.mp4", b"data", "video/mp4")},
            ).status_code
            == 401
        )
        assert client.get(f"/api/v1/smart-shed/videos/{vid}").status_code == 401
        assert client.post(f"/api/v1/smart-shed/videos/{vid}/process").status_code == 401
        assert client.get(f"/api/v1/smart-shed/jobs/{jid}").status_code == 401
        assert client.get(f"/api/v1/smart-shed/jobs/{jid}/detections").status_code == 401
        assert client.get(f"/api/v1/smart-shed/jobs/{jid}/output").status_code == 401
        assert client.get(f"/api/v1/smart-shed/jobs/{jid}/behaviors").status_code == 401
        assert (
            client.get(f"/api/v1/smart-shed/jobs/{jid}/animals/1/timeline").status_code
            == 401
        )
        assert client.get(f"/api/v1/smart-shed/jobs/{jid}/analytics").status_code == 401
        assert (
            client.get(f"/api/v1/smart-shed/animals/1/welfare?job_id={jid}").status_code
            == 401
        )
        assert client.get(f"/api/v1/smart-shed/jobs/{jid}/welfare").status_code == 401
        assert client.get("/api/v1/smart-shed/analytics/welfare").status_code == 401


def test_smart_shed_farm_tenant_isolation_and_role_enforcement(tmp_path: Path) -> None:
    """Enforce 404 cross-farm isolation, 403 write-role checks, and analytics scoping."""
    settings = Settings(
        SMART_SHED_ENABLED=True,
        SMART_SHED_STORAGE_DIR=str(tmp_path / "storage"),
        SMART_SHED_WELFARE_MIN_DURATION_SECONDS=5.0,
        SMART_SHED_WELFARE_MIN_OBSERVATIONS=3,
    )
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    manager = SmartShedJobManager(
        storage=storage, engine=UltralyticsYoloByteTrackEngine(), settings=settings
    )

    store = Step4Store()
    owner_a = store.make_user(auth_subject="sub-owner-a")
    inspector_a = store.make_user(auth_subject="sub-insp-a")
    owner_b = store.make_user(auth_subject="sub-owner-b")

    coop = store.make_coop(name="Coop Sec", code="CSEC")
    farm_a = store.make_farm(name="Farm A", coop=coop)
    farm_b = store.make_farm(name="Farm B", coop=coop)
    store.make_farm_membership(user=owner_a, farm=farm_a, role="owner")
    store.make_farm_membership(user=inspector_a, farm=farm_a, role="inspector")
    store.make_farm_membership(user=owner_b, farm=farm_b, role="owner")

    vid_a = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"
    job_a = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2"
    vid_legacy = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1"
    job_legacy = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2"

    # Seed Farm A completed job + metadata and an unscoped legacy job + metadata
    storage.save_metadata(
        SmartShedVideoMetadata(
            video_id=vid_a,
            farm_id=farm_a.id,
            original_filename="farm_a.mp4",
            stored_filename=f"{vid_a}.mp4",
            file_size_bytes=1024,
            duration_seconds=10.0,
            fps=5.0,
            total_frame_count=50,
            width=160,
            height=120,
            uploaded_at=datetime.now(timezone.utc),
        )
    )
    _seed_job(storage, job_id=job_a, video_id=vid_a, farm_id=farm_a.id)

    storage.save_metadata(
        SmartShedVideoMetadata(
            video_id=vid_legacy,
            farm_id=None,
            original_filename="legacy.mp4",
            stored_filename=f"{vid_legacy}.mp4",
            file_size_bytes=1024,
            duration_seconds=10.0,
            fps=5.0,
            total_frame_count=50,
            width=160,
            height=120,
            uploaded_at=datetime.now(timezone.utc),
        )
    )
    _seed_job(storage, job_id=job_legacy, video_id=vid_legacy, farm_id=None)

    with wired_step4_app(store) as kr:
        app.dependency_overrides[get_job_manager] = lambda: manager
        client = TestClient(app)
        h_a = kr.auth_header("sub-owner-a")
        h_insp = kr.auth_header("sub-insp-a")
        h_b = kr.auth_header("sub-owner-b")

        clip = _make_video(tmp_path / "sec.mp4")

        # Inspector cannot upload or start processing -> 403
        with open(clip, "rb") as fh:
            assert (
                client.post(
                    f"/api/v1/smart-shed/videos/upload?farm_id={farm_a.id}",
                    headers=h_insp,
                    files={"file": ("sec.mp4", fh, "video/mp4")},
                ).status_code
                == 403
            )
        assert (
            client.post(
                f"/api/v1/smart-shed/videos/{vid_a}/process",
                headers=h_insp,
            ).status_code
            == 403
        )
        # Inspector CAN read Farm A job welfare & metadata -> 200
        assert (
            client.get(f"/api/v1/smart-shed/videos/{vid_a}", headers=h_insp).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/v1/smart-shed/jobs/{job_a}/welfare", headers=h_insp
            ).status_code
            == 200
        )

        # Farm B owner gets 404 (not 403) on all Farm A resources
        with open(clip, "rb") as fh:
            assert (
                client.post(
                    f"/api/v1/smart-shed/videos/upload?farm_id={farm_a.id}",
                    headers=h_b,
                    files={"file": ("sec.mp4", fh, "video/mp4")},
                ).status_code
                == 404
            )
        for url in (
            f"/api/v1/smart-shed/videos/{vid_a}",
            f"/api/v1/smart-shed/jobs/{job_a}",
            f"/api/v1/smart-shed/jobs/{job_a}/detections",
            f"/api/v1/smart-shed/jobs/{job_a}/output",
            f"/api/v1/smart-shed/jobs/{job_a}/behaviors",
            f"/api/v1/smart-shed/jobs/{job_a}/animals/1/timeline",
            f"/api/v1/smart-shed/jobs/{job_a}/analytics",
            f"/api/v1/smart-shed/animals/1/welfare?job_id={job_a}",
            f"/api/v1/smart-shed/jobs/{job_a}/welfare",
            f"/api/v1/smart-shed/analytics/welfare?farm_id={farm_a.id}",
            f"/api/v1/smart-shed/analytics/welfare?job_id={job_a}",
        ):
            assert client.get(url, headers=h_b).status_code == 404, f"Expected 404 for {url}"

        assert (
            client.post(
                f"/api/v1/smart-shed/videos/{vid_a}/process", headers=h_b
            ).status_code
            == 404
        )

        # Legacy unscoped artifacts (farm_id=None) are inaccessible -> 404
        assert (
            client.get(f"/api/v1/smart-shed/videos/{vid_legacy}", headers=h_a).status_code
            == 404
        )
        assert (
            client.get(f"/api/v1/smart-shed/jobs/{job_legacy}", headers=h_a).status_code
            == 404
        )

        # Cross-job analytics only aggregates caller's authorized farms (excludes Farm A and legacy for Farm B)
        an_b = client.get("/api/v1/smart-shed/analytics/welfare", headers=h_b)
        assert an_b.status_code == 200
        assert an_b.json()["total_jobs_evaluated"] == 0
        assert an_b.json()["total_tracks_assessed"] == 0

        an_a = client.get("/api/v1/smart-shed/analytics/welfare", headers=h_a)
        assert an_a.status_code == 200
        assert an_a.json()["total_jobs_evaluated"] == 1
        assert an_a.json()["total_tracks_assessed"] == 1
