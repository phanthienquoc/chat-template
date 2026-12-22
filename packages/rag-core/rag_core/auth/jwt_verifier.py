"""JWT verification against an OAuth issuer's JWKS endpoint."""

from __future__ import annotations

from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError

from rag_contracts.auth import TenantContext
from rag_contracts.cognito_scopes import CognitoScopeMapper


class JwksUnavailable(RuntimeError):
    """The issuer signing-key endpoint could not be reached or parsed."""


class JwtVerifier:
    """Verify bearer JWTs; never trust tenant or group data from request bodies."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str,
        jwks_client: PyJWKClient | None = None,
        scope_mapper: CognitoScopeMapper | None = None,
    ) -> None:
        if not issuer or not audience or not jwks_url:
            raise ValueError("issuer, audience, and jwks_url are required")
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.jwks_url = jwks_url
        self._jwks_client = jwks_client or PyJWKClient(jwks_url, cache_keys=True)
        self._scope_mapper = scope_mapper

    def verify(self, token: str) -> TenantContext:
        if not token or token.count(".") != 2:
            raise InvalidTokenError("Malformed bearer token")
        try:
            signing_key = self._jwks_client.get_signing_key_from_jwt(token)
        except PyJWKClientError as exc:
            raise JwksUnavailable("OAuth issuer signing keys are unavailable") from exc
        claims: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=self.issuer,
            audience=self.audience,
            options={"require": ["exp", "iss", "sub", "aud", "tenant_id"]},
        )
        tenant_id = claims.get("tenant_id")
        subject = claims.get("sub")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise InvalidTokenError("tenant_id claim must be a non-empty string")
        if not isinstance(subject, str) or not subject.strip():
            raise InvalidTokenError("sub claim must be a non-empty string")
        raw_scope = claims.get("scope", "")
        if not isinstance(raw_scope, str):
            raise InvalidTokenError("scope claim must be a space-delimited string")
        scopes = (
            self._scope_mapper.to_canonical(raw_scope.split())
            if self._scope_mapper is not None
            else frozenset(raw_scope.split())
        )
        return TenantContext(
            issuer=self.issuer,
            subject=subject,
            tenant_id=tenant_id,
            audience=self.audience,
            scopes=scopes,
            # groups and acl_version are resolved from doc-service, never JWT.
            groups=frozenset(),
            acl_version=0,
        )
