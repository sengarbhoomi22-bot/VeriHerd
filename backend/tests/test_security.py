"""Unit tests for stateless ES256 + JWKS JWT verification (M2 Step 2).

Uses ephemeral in-memory EC/RSA keys, real `PyJWKClient` parsing over mocked
HTTP responses, and zero live network calls or real credentials.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import io
import json
from types import SimpleNamespace
from unittest.mock import patch
import urllib.request

from cryptography.hazmat.primitives.asymmetric import ec, rsa
import jwt
from jwt.algorithms import ECAlgorithm
from jwt.exceptions import (
    PyJWKClientConnectionError,
    PyJWKClientError,
    PyJWKSetError,
)
from pydantic import ValidationError
import pytest

from app.core.config import Settings
from app.core.security import (
    AuthConfigurationError,
    InvalidTokenError,
    extract_bearer_token,
    get_jwk_client,
    verify_access_token,
)

TEST_SUPABASE_URL = "https://example-project.supabase.co"
TEST_ISSUER = f"{TEST_SUPABASE_URL}/auth/v1"
TEST_JWKS_URL = f"{TEST_ISSUER}/.well-known/jwks.json"
TEST_AUDIENCE = "authenticated"
TEST_KID = "test-ec-key-1"
TEST_KID_2 = "test-ec-key-2"


def _make_settings(**overrides: object) -> Settings:
    """Build an isolated Settings instance without reading any local .env file."""
    defaults: dict[str, object] = {
        "SUPABASE_URL": TEST_SUPABASE_URL,
        "SUPABASE_JWT_AUDIENCE": TEST_AUDIENCE,
        "SUPABASE_JWT_ISSUER": "",
        "SUPABASE_JWKS_URL": "",
        "SUPABASE_JWT_ALGORITHMS": ["ES256"],
        "JWT_LEEWAY_SECONDS": 10,
        "JWT_JWKS_CACHE_SECONDS": 300,
        "JWT_JWKS_TIMEOUT_SECONDS": 5.0,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)


def _generate_ec_keypair(
    curve: ec.EllipticCurve | None = None,
) -> tuple[ec.EllipticCurvePrivateKey, ec.EllipticCurvePublicKey]:
    private_key = ec.generate_private_key(curve or ec.SECP256R1())
    return private_key, private_key.public_key()


def _public_key_to_jwk(
    public_key: ec.EllipticCurvePublicKey,
    kid: str,
    use: str = "sig",
    alg: str = "ES256",
) -> dict[str, object]:
    jwk_dict = json.loads(ECAlgorithm.to_jwk(public_key))
    jwk_dict["kid"] = kid
    jwk_dict["use"] = use
    jwk_dict["alg"] = alg
    return jwk_dict


def _sign_es256(
    private_key: ec.EllipticCurvePrivateKey,
    overrides: dict[str, object] | None = None,
    headers: dict[str, object] | None = None,
    remove_claims: tuple[str, ...] = (),
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, object] = {
        "sub": "11111111-2222-3333-4444-555555555555",
        "iss": TEST_ISSUER,
        "aud": TEST_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
        "email": "vet@example.org",
        "role": "authenticated",
        "session_id": "sess-abc",
    }
    if overrides:
        payload.update(overrides)
    for key in remove_claims:
        payload.pop(key, None)
    token_headers = {"kid": TEST_KID} if headers is None else headers
    return jwt.encode(payload, private_key, algorithm="ES256", headers=token_headers)


class _FakeJWKClient:
    def __init__(
        self,
        public_key: object = None,
        exc: Exception | None = None,
        kid: str = TEST_KID,
    ) -> None:
        self._public_key = public_key
        self._exc = exc
        self._kid = kid
        self.jwk_set_cache = None
        self.calls = 0

    def get_signing_keys(self, refresh: bool = False) -> list[object]:
        self.calls += 1
        if self._exc is not None:
            raise self._exc
        if self._public_key is None:
            return []
        return [SimpleNamespace(key=self._public_key, key_id=self._kid)]

    @staticmethod
    def match_kid(signing_keys: list[object], kid: str) -> object | None:
        for key in signing_keys:
            if getattr(key, "key_id", None) == kid:
                return key
        return None


class _MockJWKSHTTP:
    """Mock urllib opener serving a sequence of JWKS JSON/raw responses or errors."""

    def __init__(self, responses: list[bytes | Exception]) -> None:
        self._responses = list(responses)
        self.fetch_count = 0

    def build_opener(self, *handlers: object) -> object:
        parent = self

        class _Opener:
            @contextmanager
            def open(self, request: object, timeout: float = 0.0):
                idx = min(parent.fetch_count, len(parent._responses) - 1)
                item = parent._responses[idx]
                parent.fetch_count += 1
                if isinstance(item, Exception):
                    raise item
                yield io.BytesIO(item)

        return _Opener()


def test_config_derives_issuer_and_jwks_from_supabase_url() -> None:
    settings = _make_settings(SUPABASE_URL=f"{TEST_SUPABASE_URL}/")
    assert settings.effective_jwt_issuer == TEST_ISSUER
    assert settings.effective_jwks_url == TEST_JWKS_URL
    assert settings.is_jwt_verification_configured is True


def test_config_supports_explicit_issuer_and_jwks_overrides() -> None:
    settings = _make_settings(
        SUPABASE_URL="",
        SUPABASE_JWT_ISSUER="https://custom-auth.example.org/auth/v1/",
        SUPABASE_JWKS_URL="https://custom-auth.example.org/keys/jwks.json",
    )
    assert settings.effective_jwt_issuer == "https://custom-auth.example.org/auth/v1"
    assert settings.effective_jwks_url == "https://custom-auth.example.org/keys/jwks.json"
    assert settings.is_jwt_verification_configured is True


def test_config_readiness_rejects_non_https_jwks_url() -> None:
    http_jwks = _make_settings(
        SUPABASE_JWKS_URL="http://example-project.supabase.co/auth/v1/.well-known/jwks.json"
    )
    assert http_jwks.is_jwt_verification_configured is False

    http_base = _make_settings(SUPABASE_URL="http://example-project.supabase.co")
    assert http_base.is_jwt_verification_configured is False


@pytest.mark.parametrize("bad_alg", ["HS256", "RS256", "none", ["ES256", "HS256"], []])
def test_config_rejects_non_es256_algorithms(bad_alg: object) -> None:
    with pytest.raises(ValidationError):
        _make_settings(SUPABASE_JWT_ALGORITHMS=bad_alg)


@pytest.mark.parametrize(
    "field,value",
    [
        ("JWT_LEEWAY_SECONDS", -1),
        ("JWT_LEEWAY_SECONDS", 61),
        ("JWT_JWKS_CACHE_SECONDS", -1),
        ("JWT_JWKS_CACHE_SECONDS", 3601),
        ("JWT_JWKS_TIMEOUT_SECONDS", 0),
        ("JWT_JWKS_TIMEOUT_SECONDS", 31),
    ],
)
def test_config_rejects_invalid_numeric_bounds(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _make_settings(**{field: value})


def test_extract_bearer_token_valid_and_invalid() -> None:
    assert extract_bearer_token("Bearer abc.def.ghi") == "abc.def.ghi"
    assert extract_bearer_token("bearer abc.def.ghi") == "abc.def.ghi"
    for bad_header in [None, "", "   ", "Basic abc.def.ghi", "Bearer ", "Bearer a b"]:
        with pytest.raises(InvalidTokenError):
            extract_bearer_token(bad_header)


def test_get_jwk_client_disables_non_expiring_key_cache() -> None:
    get_jwk_client.cache_clear()
    client = get_jwk_client(TEST_JWKS_URL, cache_seconds=120, timeout_seconds=4.0)
    assert client.jwk_set_cache is not None
    assert client.jwk_set_cache.lifespan == 120
    assert client.timeout == 4.0
    assert client.cooldown_duration == 30.0
    # Tier 2 LRU cache has no TTL and must remain disabled so revoked keys expire.
    assert not hasattr(client.get_signing_key, "cache_info")


def test_default_cooldown_throttles_unknown_kid_refreshes_and_allows_rotation_after() -> None:
    get_jwk_client.cache_clear()
    priv_1, pub_1 = _generate_ec_keypair()
    priv_2, pub_2 = _generate_ec_keypair()
    jwks_1 = json.dumps({"keys": [_public_key_to_jwk(pub_1, TEST_KID)]}).encode()
    jwks_2 = json.dumps({"keys": [_public_key_to_jwk(pub_2, TEST_KID_2)]}).encode()
    mock_http = _MockJWKSHTTP([jwks_1, jwks_2])
    settings = _make_settings(JWT_JWKS_CACHE_SECONDS=300)
    client = get_jwk_client(TEST_JWKS_URL, cache_seconds=300, timeout_seconds=5.0)
    assert client.cooldown_duration == 30.0

    token_1 = _sign_es256(priv_1, headers={"kid": TEST_KID})
    token_unknown = _sign_es256(priv_2, headers={"kid": "unknown-kid"})
    token_2 = _sign_es256(priv_2, headers={"kid": TEST_KID_2})

    clock = [100.0]
    with (
        patch.object(urllib.request, "build_opener", side_effect=mock_http.build_opener),
        patch("time.monotonic", side_effect=lambda: clock[0]),
    ):
        verify_access_token(token_1, settings=settings, jwk_client=client)
        assert mock_http.fetch_count == 1

        # Within 30s default cooldown, unknown kid returns 401 without re-fetching JWKS.
        clock[0] = 110.0
        with pytest.raises(InvalidTokenError):
            verify_access_token(token_unknown, settings=settings, jwk_client=client)
        assert mock_http.fetch_count == 1

        # After 30s cooldown elapses, unknown kid refreshes JWKS and picks up rotated key.
        clock[0] = 131.0
        claims_2 = verify_access_token(token_2, settings=settings, jwk_client=client)
        assert claims_2.sub == "11111111-2222-3333-4444-555555555555"
        assert mock_http.fetch_count == 2


def test_real_pyjwk_client_parses_p256_jwks_and_rotates_on_unknown_kid() -> None:
    get_jwk_client.cache_clear()
    priv_1, pub_1 = _generate_ec_keypair()
    priv_2, pub_2 = _generate_ec_keypair()
    jwks_1 = json.dumps({"keys": [_public_key_to_jwk(pub_1, TEST_KID)]}).encode()
    jwks_2 = json.dumps({"keys": [_public_key_to_jwk(pub_2, TEST_KID_2)]}).encode()
    mock_http = _MockJWKSHTTP([jwks_1, jwks_2])
    settings = _make_settings(JWT_JWKS_CACHE_SECONDS=300)

    client = get_jwk_client(
        TEST_JWKS_URL,
        cache_seconds=300,
        timeout_seconds=5.0,
        cooldown_duration=0,
    )

    with patch.object(urllib.request, "build_opener", side_effect=mock_http.build_opener):
        token_1 = _sign_es256(priv_1, headers={"kid": TEST_KID})
        claims_1 = verify_access_token(token_1, settings=settings, jwk_client=client)
        assert claims_1.sub == "11111111-2222-3333-4444-555555555555"
        assert mock_http.fetch_count == 1

        # Cached JWKS serves a second request for the same kid without re-fetching.
        verify_access_token(token_1, settings=settings, jwk_client=client)
        assert mock_http.fetch_count == 1

        # Unknown kid triggers JWKS refresh and succeeds with rotated key.
        token_2 = _sign_es256(priv_2, headers={"kid": TEST_KID_2})
        claims_2 = verify_access_token(token_2, settings=settings, jwk_client=client)
        assert claims_2.sub == "11111111-2222-3333-4444-555555555555"
        assert mock_http.fetch_count == 2

        # Old revoked kid is no longer trusted once the JWKS response rotates it out.
        with pytest.raises(InvalidTokenError):
            verify_access_token(token_1, settings=settings, jwk_client=client)


def test_real_pyjwk_client_cache_expiration_refetches_and_drops_revoked_key() -> None:
    get_jwk_client.cache_clear()
    priv_1, pub_1 = _generate_ec_keypair()
    priv_2, pub_2 = _generate_ec_keypair()
    jwks_1 = json.dumps({"keys": [_public_key_to_jwk(pub_1, TEST_KID)]}).encode()
    jwks_2 = json.dumps({"keys": [_public_key_to_jwk(pub_2, TEST_KID)]}).encode()
    mock_http = _MockJWKSHTTP([jwks_1, jwks_2])
    settings = _make_settings(JWT_JWKS_CACHE_SECONDS=1)
    token_old = _sign_es256(priv_1, headers={"kid": TEST_KID})
    token_new = _sign_es256(priv_2, headers={"kid": TEST_KID})

    client = get_jwk_client(
        TEST_JWKS_URL,
        cache_seconds=1,
        timeout_seconds=5.0,
        cooldown_duration=0,
    )

    clock = [100.0]
    with (
        patch.object(urllib.request, "build_opener", side_effect=mock_http.build_opener),
        patch("time.monotonic", side_effect=lambda: clock[0]),
    ):
        verify_access_token(token_old, settings=settings, jwk_client=client)
        assert mock_http.fetch_count == 1

        # Within cache TTL, old key remains cached.
        verify_access_token(token_old, settings=settings, jwk_client=client)
        assert mock_http.fetch_count == 1

        # After cache TTL expires, same kid resolves to replacement key material.
        clock[0] = 102.0
        verify_access_token(token_new, settings=settings, jwk_client=client)
        assert mock_http.fetch_count == 2

        with pytest.raises(InvalidTokenError):
            verify_access_token(token_old, settings=settings, jwk_client=client)


def test_real_pyjwk_client_provider_errors_return_503() -> None:
    import urllib.error

    get_jwk_client.cache_clear()
    priv_1, _ = _generate_ec_keypair()
    token = _sign_es256(priv_1, headers={"kid": TEST_KID})
    settings = _make_settings()

    error_responses: list[bytes | Exception] = [
        b"not-json",
        b"[]",
        b'{"keys": []}',
        b'{"keys": [{"kty": "EC", "crv": "P-256", "kid": "bad"}]}',
        urllib.error.URLError("connection refused"),
        urllib.error.HTTPError(TEST_JWKS_URL, 502, "Bad Gateway", None, None),  # type: ignore[arg-type]
        TimeoutError("timed out"),
    ]
    for bad_response in error_responses:
        client = get_jwk_client(TEST_JWKS_URL, cache_seconds=0, timeout_seconds=5.0)
        mock_http = _MockJWKSHTTP([bad_response])
        with patch.object(urllib.request, "build_opener", side_effect=mock_http.build_opener):
            with pytest.raises(AuthConfigurationError) as exc_info:
                verify_access_token(token, settings=settings, jwk_client=client)
            assert exc_info.value.status_code == 503
            assert token not in exc_info.value.detail


def test_verify_access_token_classifies_jwks_exceptions_correctly() -> None:
    private_key, public_key = _generate_ec_keypair()
    token = _sign_es256(private_key, headers={"kid": "missing-kid"})
    settings = _make_settings()

    # Even arbitrary PyJWKClientError text (including the old prefix) returns 503
    # because provider exceptions are never parsed by message string.
    for upstream_exc in (
        PyJWKClientConnectionError("network down"),
        PyJWKSetError("bad jwk set"),
        PyJWKClientError("The JWKS endpoint did not contain any signing keys"),
        PyJWKClientError('Unable to find a signing key that matches: "anything"'),
    ):
        with pytest.raises(AuthConfigurationError) as exc_info:
            verify_access_token(
                token,
                settings=settings,
                jwk_client=_FakeJWKClient(exc=upstream_exc),  # type: ignore[arg-type]
            )
        assert exc_info.value.status_code == 503
        assert token not in exc_info.value.detail

    # Valid JWKS loaded cleanly, but no key matches the token's kid -> 401.
    with pytest.raises(InvalidTokenError) as key_exc:
        verify_access_token(
            token,
            settings=settings,
            jwk_client=_FakeJWKClient(public_key=public_key, kid=TEST_KID),  # type: ignore[arg-type]
        )
    assert key_exc.value.status_code == 401
    assert token not in key_exc.value.detail


def test_verify_access_token_accepts_valid_es256_token_and_list_audience() -> None:
    private_key, public_key = _generate_ec_keypair()
    token = _sign_es256(private_key, overrides={"aud": [TEST_AUDIENCE, "other"]})
    claims = verify_access_token(
        token,
        settings=_make_settings(),
        jwk_client=_FakeJWKClient(public_key),  # type: ignore[arg-type]
    )

    assert claims.sub == "11111111-2222-3333-4444-555555555555"
    assert claims.iss == TEST_ISSUER
    assert claims.aud == [TEST_AUDIENCE, "other"]
    assert claims.email == "vet@example.org"
    assert claims.session_id == "sess-abc"
    assert claims.supabase_role == "authenticated"


def test_verify_access_token_rejects_expired_token() -> None:
    private_key, public_key = _generate_ec_keypair()
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    token = _sign_es256(
        private_key,
        overrides={
            "iat": int((past - timedelta(minutes=10)).timestamp()),
            "exp": int(past.timestamp()),
        },
    )
    with pytest.raises(InvalidTokenError, match="expired"):
        verify_access_token(
            token,
            settings=_make_settings(),
            jwk_client=_FakeJWKClient(public_key),  # type: ignore[arg-type]
        )


def test_verify_access_token_rejects_future_nbf_and_future_iat() -> None:
    private_key, public_key = _generate_ec_keypair()
    settings = _make_settings()
    client = _FakeJWKClient(public_key)
    future = datetime.now(timezone.utc) + timedelta(minutes=5)

    future_nbf = _sign_es256(private_key, overrides={"nbf": int(future.timestamp())})
    with pytest.raises(InvalidTokenError):
        verify_access_token(future_nbf, settings=settings, jwk_client=client)  # type: ignore[arg-type]

    future_iat = _sign_es256(private_key, overrides={"iat": int(future.timestamp())})
    with pytest.raises(InvalidTokenError):
        verify_access_token(future_iat, settings=settings, jwk_client=client)  # type: ignore[arg-type]


@pytest.mark.parametrize("missing_claim", ["exp", "sub", "aud", "iss"])
def test_verify_access_token_rejects_missing_required_claims(missing_claim: str) -> None:
    private_key, public_key = _generate_ec_keypair()
    token = _sign_es256(private_key, remove_claims=(missing_claim,))
    with pytest.raises(InvalidTokenError):
        verify_access_token(
            token,
            settings=_make_settings(),
            jwk_client=_FakeJWKClient(public_key),  # type: ignore[arg-type]
        )


def test_verify_access_token_rejects_boolean_iat_and_whitespace_padded_sub() -> None:
    private_key, public_key = _generate_ec_keypair()
    settings = _make_settings()
    client = _FakeJWKClient(public_key)

    bool_iat = _sign_es256(private_key, overrides={"iat": True})
    with pytest.raises(InvalidTokenError):
        verify_access_token(bool_iat, settings=settings, jwk_client=client)  # type: ignore[arg-type]

    padded_sub = _sign_es256(private_key, overrides={"sub": " user-123 "})
    with pytest.raises(InvalidTokenError):
        verify_access_token(padded_sub, settings=settings, jwk_client=client)  # type: ignore[arg-type]


def test_verify_access_token_rejects_wrong_elliptic_curve_key() -> None:
    p256_private, _ = _generate_ec_keypair(curve=ec.SECP256R1())
    p384_private, p384_public = _generate_ec_keypair(curve=ec.SECP384R1())
    settings = _make_settings()

    # Valid ES256 header/token presented against a P-384 JWKS key must be rejected.
    es256_token = _sign_es256(p256_private)
    with pytest.raises(InvalidTokenError):
        verify_access_token(
            es256_token,
            settings=settings,
            jwk_client=_FakeJWKClient(p384_public),  # type: ignore[arg-type]
        )

    # Genuine ES384 token must be rejected before JWKS lookup.
    now = datetime.now(timezone.utc)
    es384_token = jwt.encode(
        {
            "sub": "user-1",
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        p384_private,
        algorithm="ES384",
        headers={"kid": TEST_KID},
    )
    client = _FakeJWKClient(p384_public)
    with pytest.raises(InvalidTokenError):
        verify_access_token(es384_token, settings=settings, jwk_client=client)  # type: ignore[arg-type]
    assert client.calls == 0


def test_verify_access_token_rejects_wrong_signature() -> None:
    signer_private, _ = _generate_ec_keypair()
    _, other_public = _generate_ec_keypair()
    token = _sign_es256(signer_private)
    with pytest.raises(InvalidTokenError):
        verify_access_token(
            token,
            settings=_make_settings(),
            jwk_client=_FakeJWKClient(other_public),  # type: ignore[arg-type]
        )


def test_verify_access_token_rejects_wrong_audience_and_issuer() -> None:
    private_key, public_key = _generate_ec_keypair()
    settings = _make_settings()
    client = _FakeJWKClient(public_key)

    bad_aud = _sign_es256(private_key, overrides={"aud": "other-app"})
    with pytest.raises(InvalidTokenError):
        verify_access_token(bad_aud, settings=settings, jwk_client=client)  # type: ignore[arg-type]

    bad_iss = _sign_es256(private_key, overrides={"iss": "https://other.supabase.co/auth/v1"})
    with pytest.raises(InvalidTokenError):
        verify_access_token(bad_iss, settings=settings, jwk_client=client)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad_sub", ["", "   ", 12345])
def test_verify_access_token_rejects_invalid_subject(bad_sub: object) -> None:
    private_key, public_key = _generate_ec_keypair()
    token = _sign_es256(private_key, overrides={"sub": bad_sub})
    with pytest.raises(InvalidTokenError):
        verify_access_token(
            token,
            settings=_make_settings(),
            jwk_client=_FakeJWKClient(public_key),  # type: ignore[arg-type]
        )


def test_verify_access_token_rejects_hs256_rs256_and_alg_none_without_jwks_lookup() -> None:
    _, public_key = _generate_ec_keypair()
    settings = _make_settings()
    client = _FakeJWKClient(public_key)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "user-1",
        "iss": TEST_ISSUER,
        "aud": TEST_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }

    hs_token = jwt.encode(
        payload,
        "legacy-secret-value-at-least-32-bytes",
        algorithm="HS256",
        headers={"kid": TEST_KID},
    )
    none_token = jwt.encode(payload, key="", algorithm="none", headers={"kid": TEST_KID})
    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    rs_token = jwt.encode(payload, rsa_key, algorithm="RS256", headers={"kid": TEST_KID})

    for token in (hs_token, none_token, rs_token):
        with pytest.raises(InvalidTokenError):
            verify_access_token(token, settings=settings, jwk_client=client)  # type: ignore[arg-type]

    assert client.calls == 0


def test_verify_access_token_rejects_missing_kid_and_malformed_token() -> None:
    private_key, public_key = _generate_ec_keypair()
    settings = _make_settings()
    client = _FakeJWKClient(public_key)

    no_kid = _sign_es256(private_key, headers={})
    with pytest.raises(InvalidTokenError):
        verify_access_token(no_kid, settings=settings, jwk_client=client)  # type: ignore[arg-type]

    padded_kid = _sign_es256(private_key, headers={"kid": f" {TEST_KID} "})
    with pytest.raises(InvalidTokenError):
        verify_access_token(padded_kid, settings=settings, jwk_client=client)  # type: ignore[arg-type]

    with pytest.raises(InvalidTokenError):
        verify_access_token("not-a-jwt", settings=settings, jwk_client=client)  # type: ignore[arg-type]

    assert client.calls == 0



def test_verify_access_token_fails_closed_when_unconfigured_or_non_https() -> None:
    private_key, _ = _generate_ec_keypair()
    token = _sign_es256(private_key)

    with pytest.raises(AuthConfigurationError):
        verify_access_token(token, settings=_make_settings(SUPABASE_URL=""))

    with pytest.raises(AuthConfigurationError):
        verify_access_token(
            token,
            settings=_make_settings(
                SUPABASE_JWKS_URL="http://example-project.supabase.co/auth/v1/.well-known/jwks.json"
            ),
        )


def test_get_jwk_client_rejects_non_https_url() -> None:
    with pytest.raises(AuthConfigurationError, match="HTTPS"):
        get_jwk_client("http://example-project.supabase.co/auth/v1/.well-known/jwks.json")
