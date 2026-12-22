"""Provider-neutral OAuth 2.0 Client Credentials token acquisition."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlparse

import httpx

from rag_contracts.cognito_scopes import CognitoScopeMapper
from rag_contracts.ports.interfaces import AccessToken


@dataclass(frozen=True, slots=True)
class ClientCredentialsConfig:
    token_endpoint: str
    client_id: str
    client_secret: str = field(repr=False)
    auth_method: Literal["client_secret_basic", "client_secret_post"] = "client_secret_basic"
    safety_skew_seconds: int = 30
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        parsed = urlparse(self.token_endpoint)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("token_endpoint must be an absolute HTTPS URL")
        if not self.client_id or not self.client_secret:
            raise ValueError("client credentials are required")
        if self.auth_method not in {"client_secret_basic", "client_secret_post"}:
            raise ValueError("unsupported client authentication method")
        if not 0 <= self.safety_skew_seconds <= 300:
            raise ValueError("safety_skew_seconds must be between 0 and 300")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")


class OAuthTokenRequestError(RuntimeError):
    """A token endpoint rejected or malformed a Client Credentials request."""


class OAuthTokenEndpointUnavailable(RuntimeError):
    """The token endpoint could not be reached or returned a server error."""


class ClientCredentialsTokenProvider:
    def __init__(
        self,
        config: ClientCredentialsConfig,
        *,
        client: httpx.AsyncClient | None = None,
        scope_mapper: CognitoScopeMapper | None = None,
    ) -> None:
        self.config = config
        self.scope_mapper = scope_mapper
        self._client = client or httpx.AsyncClient(timeout=config.timeout_seconds)
        self._owns_client = client is None
        self._cache: dict[tuple[str, str, str, tuple[str, ...]], tuple[AccessToken, float]] = {}
        self._lock = asyncio.Lock()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def get_token(self, resource: str, scopes: tuple[str, ...]) -> AccessToken:
        parsed = urlparse(resource)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("resource must be an absolute HTTPS URL")
        normalized_scopes = tuple(sorted(set(scope.strip() for scope in scopes if scope.strip())))
        if not normalized_scopes:
            raise ValueError("at least one non-empty scope is required")
        key = (
            self.config.token_endpoint,
            self.config.client_id,
            resource.rstrip("/"),
            normalized_scopes,
        )
        now = time.monotonic()
        cached = self._cache.get(key)
        if cached is not None and cached[1] > now:
            return cached[0]

        async with self._lock:
            now = time.monotonic()
            cached = self._cache.get(key)
            if cached is not None and cached[1] > now:
                return cached[0]
            wire_scopes = (
                self.scope_mapper.to_provider(normalized_scopes)
                if self.scope_mapper is not None
                else normalized_scopes
            )
            token = await self._request_token(key[2], wire_scopes)
            usable_lifetime = max(0, token.expires_in - self.config.safety_skew_seconds)
            if usable_lifetime > 0:
                self._cache[key] = (token, time.monotonic() + usable_lifetime)
            return token

    async def _request_token(
        self, resource: str, scopes: tuple[str, ...]
    ) -> AccessToken:
        data = {
            "grant_type": "client_credentials",
            "resource": resource,
            "scope": " ".join(scopes),
        }
        auth: httpx.Auth | None = None
        if self.config.auth_method == "client_secret_basic":
            auth = httpx.BasicAuth(self.config.client_id, self.config.client_secret)
        else:
            data["client_id"] = self.config.client_id
            data["client_secret"] = self.config.client_secret
        try:
            response = await self._client.post(
                self.config.token_endpoint, data=data, auth=auth
            )
        except httpx.HTTPError as exc:
            raise OAuthTokenEndpointUnavailable("OAuth token endpoint request failed") from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise OAuthTokenEndpointUnavailable(
                f"OAuth token endpoint returned HTTP {response.status_code}"
            )
        if not response.is_success:
            raise OAuthTokenRequestError(
                f"OAuth token endpoint returned unexpected HTTP {response.status_code}"
            )
        try:
            payload = response.json()
            if not isinstance(payload, dict):
                raise TypeError("token response must be an object")
            access_token = payload["access_token"]
            token_type = payload.get("token_type", "Bearer")
            expires_in = int(payload["expires_in"])
        except (ValueError, TypeError, KeyError) as exc:
            raise OAuthTokenRequestError("OAuth token response is malformed") from exc
        if (
            not isinstance(access_token, str)
            or not access_token
            or not isinstance(token_type, str)
            or token_type.casefold() != "bearer"
            or expires_in <= 0
        ):
            raise OAuthTokenRequestError("OAuth token response has invalid fields")
        return AccessToken(value=access_token, token_type="Bearer", expires_in=expires_in)
