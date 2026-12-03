"""Supabase access-token verification (asymmetric keys only).

Keys come from the project's JWKS endpoint (ES256/RS256) so there is no shared secret to leak and
rotation is automatic. HS256 is never accepted. ``jwt`` (PyJWT) is imported lazily: self-hosted
installs without the SaaS extras never load it.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.core.exceptions import AuthenticationError

ALGORITHMS = ["ES256", "RS256"]
JWKS_TIMEOUT_SECONDS = 5
REFETCH_EVERY_SECONDS = 30
UNKNOWN_KID_TTL_SECONDS = 60
FETCH_BACKOFF_SECONDS = 30


@dataclass(frozen=True)
class AuthClaims:
    sub: str
    email: str


class SupabaseTokenVerifier:
    def __init__(
        self, *, jwks_url: str, issuer: str, audience: str, jwk_client: object | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._jwks_url = jwks_url
        self._issuer = issuer
        self._audience = audience
        self._jwk_client = jwk_client
        self._clock = clock
        self._last_refetch = float("-inf")
        self._unknown_kids: dict[str, float] = {}
        self._keys: list = []
        self._backoff_until = float("-inf")
        self._lock = threading.Lock()

    def _client(self) -> object:
        if self._jwk_client is None:
            from jwt import PyJWKClient

            self._jwk_client = PyJWKClient(
                self._jwks_url, cache_keys=True, lifespan=600, timeout=JWKS_TIMEOUT_SECONDS
            )
        return self._jwk_client

    def _fetch_keys(self, client: object, *, refresh: bool = False) -> list:
        """After a failed fetch, serve the last good keys for 30 s instead of making every request wait on Supabase."""
        import jwt

        now = self._clock()
        if now < self._backoff_until:
            return self._keys
        try:
            self._keys = list(client.get_signing_keys(refresh=refresh))
        except jwt.PyJWKClientError:
            self._backoff_until = now + FETCH_BACKOFF_SECONDS
        return self._keys

    def _signing_key(self, token: str) -> object | None:
        """Unknown ``kid``s trigger at most one JWKS refetch per 30 s, so forged headers cannot hammer Supabase."""
        import jwt

        kid = jwt.get_unverified_header(token).get("kid")
        if not isinstance(kid, str):
            return None
        client = self._client()
        with self._lock:
            key = next((k.key for k in self._fetch_keys(client) if k.key_id == kid), None)
            now = self._clock()
            recently_unknown = self._unknown_kids.get(kid, now) > now
            if key is not None or recently_unknown or now - self._last_refetch < REFETCH_EVERY_SECONDS:
                return key
            self._last_refetch = now
            key = next((k.key for k in self._fetch_keys(client, refresh=True) if k.key_id == kid), None)
            if key is None:
                self._unknown_kids = {k: t for k, t in self._unknown_kids.items() if t > now}
                self._unknown_kids[kid] = now + UNKNOWN_KID_TTL_SECONDS
            return key

    def verify(self, token: str) -> AuthClaims:
        import jwt

        try:
            key = self._signing_key(token)
            if key is None:
                raise jwt.InvalidKeyError("unknown kid")
            payload = jwt.decode(
                token,
                key,
                algorithms=ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError:
            raise AuthenticationError("Token inválido o caducado.", "AUTH_INVALID_TOKEN") from None
        email = payload.get("email")
        # Anonymous sessions have no verified email; D2: a non-anonymous token implies a confirmed one.
        if payload.get("is_anonymous") or not isinstance(email, str) or not email:
            raise AuthenticationError("Token inválido o caducado.", "AUTH_INVALID_TOKEN")
        return AuthClaims(sub=str(payload["sub"]), email=email.strip().lower())
