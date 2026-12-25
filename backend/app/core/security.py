"""Stateless Supabase JWT verification using asymmetric ES256 and JWKS.

Security invariants:
- Accepts **only** `ES256` tokens verified via the configured HTTPS JWKS endpoint.
- Explicitly checks that the selected JWKS key is an EC P-256 (`SECP256R1`) public key.
- Uses time-limited JWKS set caching (`cache_keys=False`) so revoked keys expire.
- Protects the JWKS endpoint with a refresh cooldown for repeated unknown `kid`s.
- Resolves signing keys via `PyJWKClient.get_signing_keys()` and `match_kid()` with
  zero exception-message string matching.
- No HS256 fallback and no `alg=none` tolerance.
- Enforces `exp`, `nbf`, `iat`, `iss`, `aud`, and strict non-empty `sub` claims.
- Never logs raw Authorization headers, tokens, or signing secrets.
- Does not query the database or encode VeriHerd business/tenant roles;
  active user and scoped membership checks live in `app.core.dependencies`.
"""

from functools import lru_cache
import threading
import time
from typing import Any
from urllib.parse import urlparse

from cryptography.hazmat.primitives.asymmetric import ec
import jwt
from jwt import PyJWK, PyJWKClient
from jwt.exceptions import (
    ExpiredSignatureError,
    PyJWKClientConnectionError,
    PyJWKClientError,
    PyJWKError,
    PyJWKSetError,
    PyJWTError,
)
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings, get_settings

ALLOWED_JWT_ALGORITHMS: tuple[str, ...] = ("ES256",)
DEFAULT_JWKS_COOLDOWN_SECONDS: float = 30.0
_MAX_SUBJECT_LENGTH = 255


class AuthError(Exception):
    """Base authentication error carrying a safe HTTP status code and message."""

    def __init__(self, detail: str, status_code: int = 401) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class AuthConfigurationError(AuthError):
    """Raised when JWT verification settings or JWKS keys are unavailable/invalid."""

    def __init__(self, detail: str = "Authentication service is not configured.") -> None:
        super().__init__(detail=detail, status_code=503)


class InvalidTokenError(AuthError):
    """Raised when a bearer token is missing, malformed, expired, or invalid."""

    def __init__(self, detail: str = "Invalid authentication token.") -> None:
        super().__init__(detail=detail, status_code=401)


class TokenClaims(BaseModel):
    """Immutable subset of verified claims extracted from a Supabase access token.

    `supabase_role` reflects only the token's Supabase `role` claim (e.g.,
    `"authenticated"`) and must never be trusted for VeriHerd farm/coop RBAC.
    """

    model_config = ConfigDict(frozen=True)

    sub: str
    iss: str
    aud: str | list[str]
    exp: int
    iat: int | None = None
    email: str | None = None
    full_name: str | None = None
    session_id: str | None = None
    supabase_role: str | None = None


class _CooldownJWKClient(PyJWKClient):
    """`PyJWKClient` subclass exposing structured key lookup without message parsing.

    Tracks the timestamp of the last successful `fetch_data()` call using its
    own lock so unknown-`kid` refresh throttling relies exclusively on public
    `PyJWKClient` methods rather than private attributes or error text.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._refresh_lock = threading.RLock()
        self._last_fetch_monotonic: float | None = None

    def fetch_data(self) -> Any:
        data = super().fetch_data()
        self._last_fetch_monotonic = time.monotonic()
        return data

    def find_signing_key(self, kid: str) -> PyJWK | None:
        """Return the matching signing key or `None` when the `kid` is absent.

        Any exception raised by `get_signing_keys()` indicates a JWKS fetch,
        timeout, parse, or invalid-key-set failure and propagates to the caller
        for `503 AuthConfigurationError` classification.
        """
        with self._refresh_lock:
            signing_keys = self.get_signing_keys()
            signing_key = self.match_kid(signing_keys, kid)
            if signing_key is not None:
                return signing_key

            cooling_down = (
                self.jwk_set_cache is not None
                and self._last_fetch_monotonic is not None
                and time.monotonic() - self._last_fetch_monotonic < self.cooldown_duration
            )
            if cooling_down:
                return None

            # Cache already disabled means get_signing_keys() above fetched live data.
            if self.jwk_set_cache is None:
                return None

            signing_keys = self.get_signing_keys(refresh=True)
            return self.match_kid(signing_keys, kid)


def extract_bearer_token(authorization: str | None) -> str:
    """Extract a Bearer JWT from an HTTP `Authorization` header.

    Raises:
        InvalidTokenError: If the header is missing, uses another scheme, or is malformed.
    """
    if not authorization:
        raise InvalidTokenError("Authorization header is missing or malformed.")

    parts = authorization.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise InvalidTokenError("Authorization header is missing or malformed.")

    return parts[1]


def _validate_https_jwks_url(jwks_url: str) -> str:
    """Ensure the JWKS endpoint is a well-formed HTTPS URL."""
    parsed = urlparse(jwks_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise AuthConfigurationError("Authentication service JWKS URL must use HTTPS.")
    return jwks_url


def _is_p256_public_key(key: object) -> bool:
    """Return True only when `key` is an EC P-256 (SECP256R1) public key."""
    return isinstance(key, ec.EllipticCurvePublicKey) and isinstance(
        key.curve, ec.SECP256R1
    )


@lru_cache(maxsize=4)
def get_jwk_client(
    jwks_url: str,
    cache_seconds: int = 300,
    timeout_seconds: float = 5.0,
    cooldown_duration: float = DEFAULT_JWKS_COOLDOWN_SECONDS,
) -> PyJWKClient:
    """Return a cached `PyJWKClient` with TTL-bounded JWK Set caching only.

    `cache_keys=False` disables PyJWT's non-expiring per-key LRU cache so
    revoked or replaced signing keys expire according to `cache_seconds`.
    """
    validated_url = _validate_https_jwks_url(jwks_url)
    return _CooldownJWKClient(
        uri=validated_url,
        cache_keys=False,
        cache_jwk_set=cache_seconds > 0,
        lifespan=cache_seconds,
        timeout=timeout_seconds,
        cooldown_duration=cooldown_duration,
    )


def _resolve_signing_key(client: PyJWKClient, kid: str) -> PyJWK | None:
    """Look up a signing key by `kid` using public `PyJWKClient` methods only."""
    if isinstance(client, _CooldownJWKClient):
        return client.find_signing_key(kid)

    signing_keys = client.get_signing_keys()
    signing_key = client.match_kid(signing_keys, kid)
    if signing_key is not None:
        return signing_key

    if getattr(client, "jwk_set_cache", None) is None:
        return None

    signing_keys = client.get_signing_keys(refresh=True)
    return client.match_kid(signing_keys, kid)


def verify_access_token(
    token: str,
    settings: Settings | None = None,
    jwk_client: PyJWKClient | None = None,
) -> TokenClaims:
    """Verify a Supabase ES256 JWT access token against the configured JWKS.

    Args:
        token: Raw compact JWT string (without the `Bearer ` prefix).
        settings: Optional settings override (defaults to `get_settings()`).
        jwk_client: Optional `PyJWKClient` override for unit testing.

    Returns:
        TokenClaims containing verified identity and metadata fields.

    Raises:
        AuthConfigurationError: If verification settings are incomplete/non-HTTPS
            or the JWKS endpoint is unreachable or returns an invalid key set.
        InvalidTokenError: If the token is malformed, uses a disallowed algorithm
            or key type, fails signature/issuer/audience/time checks, references
            an unknown key ID, or carries invalid required claims.
    """
    active_settings = settings or get_settings()
    if not active_settings.is_jwt_verification_configured:
        raise AuthConfigurationError("Authentication service is not configured.")

    if not token or token.count(".") != 2:
        raise InvalidTokenError("Invalid authentication token.")

    try:
        header = jwt.get_unverified_header(token)
    except PyJWTError as exc:
        raise InvalidTokenError("Invalid authentication token.") from exc

    alg = header.get("alg")
    if alg not in ALLOWED_JWT_ALGORITHMS:
        raise InvalidTokenError("Invalid authentication token.")

    kid = header.get("kid")
    if not isinstance(kid, str) or not kid or kid != kid.strip():
        raise InvalidTokenError("Invalid authentication token.")

    client = jwk_client or get_jwk_client(
        jwks_url=active_settings.effective_jwks_url,
        cache_seconds=active_settings.JWT_JWKS_CACHE_SECONDS,
        timeout_seconds=active_settings.JWT_JWKS_TIMEOUT_SECONDS,
    )

    try:
        signing_key = _resolve_signing_key(client, kid)
    except (
        PyJWKClientConnectionError,
        PyJWKClientError,
        PyJWKSetError,
        PyJWKError,
        ValueError,
    ) as exc:
        raise AuthConfigurationError(
            "Unable to retrieve valid authentication signing keys."
        ) from exc

    if signing_key is None:
        raise InvalidTokenError("Invalid authentication token.")

    if not _is_p256_public_key(signing_key.key):
        raise InvalidTokenError("Invalid authentication token.")

    try:
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=list(ALLOWED_JWT_ALGORITHMS),
            audience=active_settings.SUPABASE_JWT_AUDIENCE,
            issuer=active_settings.effective_jwt_issuer,
            leeway=active_settings.JWT_LEEWAY_SECONDS,
            options={
                "require": ["exp", "sub", "aud", "iss"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
                "verify_aud": True,
                "verify_iss": True,
            },
        )
    except ExpiredSignatureError as exc:
        raise InvalidTokenError("Authentication token has expired.") from exc
    except PyJWTError as exc:
        raise InvalidTokenError("Invalid authentication token.") from exc

    subject = payload.get("sub")
    if (
        not isinstance(subject, str)
        or not subject
        or subject != subject.strip()
        or len(subject) > _MAX_SUBJECT_LENGTH
    ):
        raise InvalidTokenError("Invalid authentication token.")

    exp = payload.get("exp")
    if isinstance(exp, bool) or not isinstance(exp, (int, float)):
        raise InvalidTokenError("Invalid authentication token.")

    iat = payload.get("iat")
    if iat is not None and (isinstance(iat, bool) or not isinstance(iat, (int, float))):
        raise InvalidTokenError("Invalid authentication token.")

    email = payload.get("email")
    session_id = payload.get("session_id")
    supabase_role = payload.get("role")

    full_name: str | None = None
    user_metadata = payload.get("user_metadata")
    if isinstance(user_metadata, dict):
        raw_name = user_metadata.get("full_name")
        if isinstance(raw_name, str):
            stripped_name = raw_name.strip()
            if stripped_name:
                full_name = stripped_name[:160]

    return TokenClaims(
        sub=subject,
        iss=str(payload["iss"]),
        aud=payload["aud"],
        exp=int(exp),
        iat=int(iat) if iat is not None else None,
        email=email if isinstance(email, str) else None,
        full_name=full_name,
        session_id=session_id if isinstance(session_id, str) else None,
        supabase_role=supabase_role if isinstance(supabase_role, str) else None,
    )
