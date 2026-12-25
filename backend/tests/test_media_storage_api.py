"""Unit and API tests for private Supabase Storage signed URLs and tenant isolation."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import media as media_service
from tests.step3_fakes import Step3Store, wired_step3_app

client = TestClient(app)


class _FakeBucket:
    def __init__(self, *, fail_upload: bool = False, missing_download: bool = False) -> None:
        self.fail_upload = fail_upload
        self.missing_download = missing_download
        self.removed_keys: list[str] = []

    def create_signed_upload_url(self, path: str) -> dict[str, str]:
        if self.fail_upload:
            raise RuntimeError("Upstream storage timeout")
        return {
            "signed_url": f"https://example.supabase.co/storage/v1/upload/sign/{path}?token=up-tok",
            "token": "up-tok",
            "path": path,
        }

    def create_signed_url(self, path: str, expires_in: int) -> dict[str, str]:
        if self.missing_download:
            raise RuntimeError("Object not found (404)")
        return {
            "signedURL": f"https://example.supabase.co/storage/v1/object/sign/{path}?token=dl-{expires_in}",
        }

    def remove(self, paths: list[str]) -> list[dict[str, str]]:
        self.removed_keys.extend(paths)
        return [{"name": p} for p in paths]


class _FakeStorageClient:
    def __init__(self, bucket: _FakeBucket) -> None:
        self._bucket = bucket
        self.storage = self

    def from_(self, bucket_name: str) -> _FakeBucket:
        return self._bucket


def test_media_signed_urls_rbac_isolation_and_secret_safety() -> None:
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-m-owner")
    inspector = store.make_user(auth_subject="sub-m-insp")
    outsider = store.make_user(auth_subject="sub-m-out")

    farm = store.make_farm(name="Farm M")
    other_farm = store.make_farm(name="Farm Other")
    store.make_farm_membership(user=owner, farm=farm, role="owner")
    store.make_farm_membership(user=inspector, farm=farm, role="inspector")
    store.make_farm_membership(user=outsider, farm=other_farm, role="owner")

    bucket = _FakeBucket()
    fake_client = _FakeStorageClient(bucket)

    with wired_step3_app(store) as kr, patch.object(
        media_service, "get_supabase_storage_client", return_value=fake_client
    ):
        h_owner = kr.auth_header("sub-m-owner")
        h_insp = kr.auth_header("sub-m-insp")
        h_out = kr.auth_header("sub-m-out")

        # 1. Register metadata (owner allowed, inspector forbidden)
        assert (
            client.post(
                f"/api/v1/farms/{farm.id}/media",
                headers=h_insp,
                json={
                    "purpose": "followup_evidence",
                    "original_filename": "vet-note.pdf",
                    "mime_type": "application/pdf",
                    "size_bytes": 2048,
                },
            ).status_code
            == 403
        )
        reg = client.post(
            f"/api/v1/farms/{farm.id}/media",
            headers=h_owner,
            json={
                "purpose": "followup_evidence",
                "original_filename": "../../secret/vet-note.pdf",
                "mime_type": "application/pdf",
                "size_bytes": 2048,
            },
        )
        assert reg.status_code == 201
        media_id = reg.json()["id"]
        assert reg.json()["object_key"].startswith(f"farms/{farm.id}/followup_evidence/")

        # 2. Unauthenticated rejected -> 401
        assert client.post(f"/api/v1/media/{media_id}/upload-url").status_code == 401
        assert client.get(f"/api/v1/media/{media_id}/download-url").status_code == 401
        assert client.delete(f"/api/v1/media/{media_id}").status_code == 401

        # 3. Cross-farm outsider rejected with 404 on all operations
        assert client.get(f"/api/v1/media/{media_id}", headers=h_out).status_code == 404
        assert client.post(f"/api/v1/media/{media_id}/upload-url", headers=h_out).status_code == 404
        assert client.get(f"/api/v1/media/{media_id}/download-url", headers=h_out).status_code == 404
        assert client.delete(f"/api/v1/media/{media_id}", headers=h_out).status_code == 404

        # 4. Inspector cannot issue upload-url or delete -> 403, but can get download-url -> 200
        assert client.post(f"/api/v1/media/{media_id}/upload-url", headers=h_insp).status_code == 403
        assert client.delete(f"/api/v1/media/{media_id}", headers=h_insp).status_code == 403

        up = client.post(f"/api/v1/media/{media_id}/upload-url", headers=h_owner)
        assert up.status_code == 200
        assert up.json()["http_method"] == "PUT"
        assert up.json()["expires_in_seconds"] == 300
        assert "token=up-tok" in up.json()["signed_url"]

        dl = client.get(
            f"/api/v1/media/{media_id}/download-url?expires_in=120", headers=h_insp
        )
        assert dl.status_code == 200
        assert dl.json()["http_method"] == "GET"
        assert dl.json()["expires_in_seconds"] == 120
        assert "token=dl-120" in dl.json()["signed_url"]

        # TTL bounds enforced -> 422
        assert (
            client.get(
                f"/api/v1/media/{media_id}/download-url?expires_in=10", headers=h_owner
            ).status_code
            == 422
        )

        # Audit logs never store signed URLs
        for log in store.audit_logs:
            assert "signed_url" not in (log.new_value or {})
            assert "up-tok" not in str(log.new_value or "")
            assert "dl-120" not in str(log.new_value or "")

        # 5. Delete soft-deletes record and removes storage object; subsequent lookups return 404
        deleted = client.delete(f"/api/v1/media/{media_id}", headers=h_owner)
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "deleted"
        assert bucket.removed_keys == [reg.json()["object_key"]]
        assert client.get(f"/api/v1/media/{media_id}", headers=h_owner).status_code == 404
        assert client.get(f"/api/v1/media/{media_id}/download-url", headers=h_owner).status_code == 404


def test_media_storage_unconfigured_and_upstream_errors() -> None:
    store = Step3Store()
    owner = store.make_user(auth_subject="sub-m-err")
    farm = store.make_farm(name="Farm ME")
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    with wired_step3_app(store) as kr:
        h_owner = kr.auth_header("sub-m-err")
        media_id = client.post(
            f"/api/v1/farms/{farm.id}/media",
            headers=h_owner,
            json={
                "purpose": "prescription",
                "original_filename": "rx.png",
                "mime_type": "image/png",
                "size_bytes": 1024,
            },
        ).json()["id"]

        # Unconfigured Supabase URL/service key -> 503
        from app.core.config import Settings

        empty_settings = Settings(
            _env_file=None,
            SUPABASE_URL="",
            SUPABASE_SERVICE_ROLE_KEY="",
        )
        with patch.object(media_service, "get_settings", return_value=empty_settings):
            res_503 = client.post(f"/api/v1/media/{media_id}/upload-url", headers=h_owner)
        assert res_503.status_code == 503

        # Upstream missing object -> 404, upstream upload error -> 502
        failing_client = _FakeStorageClient(
            _FakeBucket(fail_upload=True, missing_download=True)
        )
        with patch.object(
            media_service, "get_supabase_storage_client", return_value=failing_client
        ):
            assert (
                client.post(f"/api/v1/media/{media_id}/upload-url", headers=h_owner).status_code
                == 502
            )
            assert (
                client.get(f"/api/v1/media/{media_id}/download-url", headers=h_owner).status_code
                == 404
            )
