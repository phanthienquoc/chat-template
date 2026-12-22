"""Dual-credential query-api authentication for MCP delegation."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urlparse

import jwt
from fastapi import HTTPException, Request
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError

from rag_contracts.auth import TenantContext
from rag_core.auth.identity_assertion import (
    IdentityAssertionReplayRejected,
    IdentityAssertionReplayStoreUnavailable,
    IdentityAssertionVerifier,
)


class RedisAssertionReplayStore:
    def __init__(self, client: Any) -> None:
        self.client = client

    async def consume(self, key: str, *, ttl_seconds: int) -> bool:
        result = await self.client.set(key, "1", nx=True, ex=ttl_seconds)
        return bool(result)


class DualCredentialTenantProvider:
    """Require a machine token and one-time signed user identity assertion."""

    def __init__(
        self,
        *,
        service_issuer: str,
        service_audience: str,
        service_client_id: str,
        service_jwks_url: str,
        service_client_id_claim: Literal["azp", "client_id"] = "azp",
        assertion_verifier: IdentityAssertionVerifier,
        service_jwks_client: PyJWKClient | None = None,
    ) -> None:
        if not all((service_issuer, service_audience, service_client_id, service_jwks_url)):
            raise ValueError("service token verifier configuration is incomplete")
        if service_client_id_claim not in {"azp", "client_id"}:
            raise ValueError("service_client_id_claim must be azp or client_id")
        for name, value in (
            ("service_issuer", service_issuer),
            ("service_audience", service_audience),
            ("service_jwks_url", service_jwks_url),
        ):
            parsed = urlparse(value)
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError(f"{name} must be an absolute HTTPS URL")
        self.service_issuer = service_issuer
        self.service_audience = service_audience
        self.service_client_id = service_client_id
        self.service_client_id_claim = service_client_id_claim
        self._service_jwks = service_jwks_client or PyJWKClient(service_jwks_url, cache_keys=True)
        self._assertion_verifier = assertion_verifier

    async def __call__(self, request: Request) -> TenantContext:
        service_token = self._bearer(request.headers.get("authorization"))
        assertion = request.headers.get("x-rag-identity-assertion")
        if not assertion:
            raise HTTPException(status_code=401, detail="Signed identity assertion required")
        try:
            key = self._service_jwks.get_signing_key_from_jwt(service_token)
            service_claims = jwt.decode(
                service_token,
                key.key,
                algorithms=["RS256"],
                issuer=self.service_issuer,
                audience=self.service_audience,
                options={"require": ["exp", "iss", "sub", self.service_client_id_claim, "scope"]},
            )
            if service_claims.get("aud") != self.service_audience:
                raise InvalidTokenError("Service token audience must be the exact query-api resource")
            if service_claims.get(self.service_client_id_claim) != self.service_client_id:
                raise InvalidTokenError("Unexpected service client actor")
            scopes = service_claims.get("scope")
            if not isinstance(scopes, str):
                raise InvalidTokenError("Service token scope must be a space-delimited string")
            # Service M2M uses the resource-capable OIDC issuer and canonical
            # application scopes. Cognito wire-scope normalization is inbound-user only.
            if "rag:query" not in frozenset(scopes.split()):
                raise InvalidTokenError("Missing service scope")
            tenant = await self._assertion_verifier.verify(assertion)
        except IdentityAssertionReplayRejected as exc:
            raise HTTPException(status_code=401, detail="Identity assertion replay rejected") from exc
        except IdentityAssertionReplayStoreUnavailable as exc:
            raise HTTPException(status_code=503, detail="Identity replay protection unavailable") from exc
        except (InvalidTokenError, PyJWKClientError) as exc:
            raise HTTPException(status_code=401, detail="Invalid downstream credentials") from exc
        request.state.tenant_context = tenant
        return tenant

    @staticmethod
    def _bearer(value: str | None) -> str:
        scheme, separator, token = (value or "").partition(" ")
        if not separator or scheme.casefold() != "bearer" or not token.strip():
            raise HTTPException(status_code=401, detail="Service bearer token required")
        return token.strip()
