"""Dual machine/user credential verification for internal query-api routes.

The machine token authenticates the MCP workload. A separately signed RS256
assertion delegates only the already-verified end-user identity. Never derive
TenantContext from unsigned request fields.
"""
from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from typing import Any

import jwt
from fastapi import Header, HTTPException, status
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError

from rag_contracts.auth import TenantContext


CLOCK_SKEW_SECONDS = 5
MAX_ASSERTION_LIFETIME_SECONDS = 60
IDENTITY_ASSERTION_HEADER = "X-RAG-Identity-Assertion"


class ReplayStoreUnavailable(RuntimeError):
    """Replay protection cannot be enforced; authentication must fail closed."""


class DualCredentialVerifier:
    """Verify independent service bearer and delegated-user assertion."""

    def __init__(
        self,
        *,
        service_issuer: str,
        service_audience: str,
        service_jwks_url: str,
        service_actor: str,
        delegation_issuer: str,
        delegation_audience: str,
        delegation_jwks_url: str,
        allowed_user_scopes: frozenset[str],
        replay_store: Any,
        service_jwks_client: PyJWKClient | None = None,
        delegation_jwks_client: PyJWKClient | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        required = (
            service_issuer, service_audience, service_jwks_url, service_actor,
            delegation_issuer, delegation_audience, delegation_jwks_url,
        )
        if any(not value or not value.strip() for value in required):
            raise ValueError("dual-credential issuer, audience, actor and JWKS settings are required")
        if not allowed_user_scopes or any(not scope.strip() for scope in allowed_user_scopes):
            raise ValueError("identity assertion user-scope allowlist must not be empty")
        if replay_store is None:
            raise ValueError("identity assertion replay store is required")
        self.service_issuer = service_issuer.rstrip("/")
        self.service_audience = service_audience
        self.service_actor = service_actor
        self.delegation_issuer = delegation_issuer.rstrip("/")
        self.delegation_audience = delegation_audience
        self.allowed_user_scopes = allowed_user_scopes
        self.replay_store = replay_store
        self.clock = clock
        self.service_jwks = service_jwks_client or PyJWKClient(service_jwks_url, cache_keys=True)
        self.delegation_jwks = delegation_jwks_client or PyJWKClient(
            delegation_jwks_url, cache_keys=True
        )

    @staticmethod
    def _exact_audience(claims: dict[str, Any], expected: str) -> None:
        # PyJWT accepts an audience member of an array. The internal contract
        # requires one exact canonical resource audience, not an audience set.
        if claims.get("aud") != expected:
            raise InvalidTokenError("Token audience must exactly match the configured resource")

    @staticmethod
    def _scope_set(value: object) -> frozenset[str]:
        if not isinstance(value, str):
            raise InvalidTokenError("scope must be a space-delimited string")
        scopes = frozenset(part for part in value.split(" ") if part)
        if not scopes:
            raise InvalidTokenError("scope must not be empty")
        return scopes

    def _decode(
        self,
        token: str,
        *,
        jwks: PyJWKClient,
        issuer: str,
        expected_typ: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not token or token.count(".") != 2:
            raise InvalidTokenError("Malformed JWT")
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256":
            raise InvalidTokenError("Only RS256 is accepted")
        if expected_typ is not None and header.get("typ") != expected_typ:
            raise InvalidTokenError("JWT typ is invalid")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise InvalidTokenError("JWT kid is required")
        try:
            key = jwks.get_signing_key_from_jwt(token)
        except PyJWKClientError as exc:
            raise ReplayStoreUnavailable("Signing-key service is unavailable") from exc
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            issuer=issuer,
            options={
                "require": ["iss", "sub", "aud", "iat", "nbf", "exp"],
                "verify_aud": False,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
            },
            leeway=CLOCK_SKEW_SECONDS,
        )
        if not isinstance(claims, dict):
            raise InvalidTokenError("JWT claims must be an object")
        return header, claims

    def verify_service_token(self, token: str) -> None:
        _, claims = self._decode(
            token, jwks=self.service_jwks, issuer=self.service_issuer
        )
        self._exact_audience(claims, self.service_audience)
        actor_claims = [claims.get("client_id"), claims.get("azp")]
        actors = {value for value in actor_claims if isinstance(value, str) and value}
        if actors != {self.service_actor}:
            raise InvalidTokenError("Service token actor is not allowlisted")
        if "rag:query" not in self._scope_set(claims.get("scope")):
            raise InvalidTokenError("Service token lacks rag:query scope")

    def verify_assertion(self, token: str) -> dict[str, Any]:
        _, claims = self._decode(
            token,
            jwks=self.delegation_jwks,
            issuer=self.delegation_issuer,
            expected_typ="rag-identity+jwt",
        )
        self._exact_audience(claims, self.delegation_audience)
        subject = claims.get("sub")
        tenant_id = claims.get("tenant_id")
        actor = claims.get("act")
        jti = claims.get("jti")
        if not isinstance(subject, str) or not subject.strip():
            raise InvalidTokenError("Assertion subject is invalid")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise InvalidTokenError("Assertion tenant is invalid")
        if not isinstance(actor, dict) or actor.get("sub") != self.service_actor:
            raise InvalidTokenError("Assertion actor is invalid")
        if not isinstance(jti, str) or len(jti) < 22:
            raise InvalidTokenError("Assertion jti must contain at least 128 bits of entropy")
        scopes = self._scope_set(claims.get("scope"))
        if not scopes.issubset(self.allowed_user_scopes):
            raise InvalidTokenError("Assertion contains a non-allowlisted user scope")
        issued = claims.get("iat")
        not_before = claims.get("nbf")
        expires = claims.get("exp")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (issued, not_before, expires)):
            raise InvalidTokenError("Assertion time claims are invalid")
        now = self.clock()
        if expires <= issued or expires - issued > MAX_ASSERTION_LIFETIME_SECONDS:
            raise InvalidTokenError("Assertion lifetime exceeds 60 seconds")
        if issued > now + CLOCK_SKEW_SECONDS or not_before > now + CLOCK_SKEW_SECONDS:
            raise InvalidTokenError("Assertion is not yet valid")
        if expires < now - CLOCK_SKEW_SECONDS:
            raise InvalidTokenError("Assertion has expired")
        return claims

    async def authenticate(self, service_token: str, assertion: str) -> TenantContext:
        self.verify_service_token(service_token)
        claims = self.verify_assertion(assertion)
        expires = float(claims["exp"])
        ttl = max(1, int(expires + CLOCK_SKEW_SECONDS - self.clock()))
        replay_key = "rag:identity-assertion:v1:" + hashlib.sha256(
            f"{self.delegation_issuer}\x00{claims['jti']}".encode()
        ).hexdigest()
        try:
            accepted = await self.replay_store.set(
                replay_key, b"1", nx=True, ex=ttl
            )
        except Exception as exc:
            raise ReplayStoreUnavailable("Identity assertion replay store is unavailable") from exc
        if not accepted:
            raise InvalidTokenError("Identity assertion replay detected")
        return TenantContext(
            issuer=self.delegation_issuer,
            subject=claims["sub"],
            tenant_id=claims["tenant_id"],
            audience=self.delegation_audience,
            scopes=self._scope_set(claims["scope"]),
            groups=frozenset(),
            acl_version=0,
        )


def dual_credential_dependency(verifier: DualCredentialVerifier):
    """FastAPI dependency requiring both independent credentials."""

    async def resolve(
        authorization: str | None = Header(default=None, alias="Authorization"),
        assertion: str | None = Header(default=None, alias=IDENTITY_ASSERTION_HEADER),
    ) -> TenantContext:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Service bearer required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not assertion:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Delegated identity assertion required",
            )
        try:
            return await verifier.authenticate(authorization[7:], assertion)
        except ReplayStoreUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Internal authentication is unavailable",
            ) from exc
        except (InvalidTokenError, PyJWKClientError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid internal credentials",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    return resolve
