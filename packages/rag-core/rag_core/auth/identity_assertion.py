"""Short-lived signed end-user identity assertions for trusted service delegation."""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError

from rag_contracts.auth import TenantContext


ASSERTION_TYPE = "rag-identity+jwt"
MAX_ASSERTION_LIFETIME_SECONDS = 60
MAX_CLOCK_TOLERANCE_SECONDS = 5


@dataclass(frozen=True, slots=True)
class IdentityAssertionConfig:
    issuer: str
    audience: str
    actor_subject: str
    key_id: str
    private_key_pem: str = field(repr=False)
    allowed_user_scopes: frozenset[str]
    lifetime_seconds: int = 45

    def __post_init__(self) -> None:
        if not all((self.issuer, self.audience, self.actor_subject, self.key_id, self.private_key_pem)):
            raise ValueError("identity assertion signing configuration is incomplete")
        if not 1 <= self.lifetime_seconds <= MAX_ASSERTION_LIFETIME_SECONDS:
            raise ValueError("identity assertion lifetime must be between 1 and 60 seconds")
        if not self.allowed_user_scopes:
            raise ValueError("identity assertion user scopes allowlist is required")


class IdentityAssertionSigner:
    """Sign only a previously verified TenantContext; private key stays MCP-side."""

    def __init__(self, config: IdentityAssertionConfig) -> None:
        self.config = config

    def sign(self, tenant: TenantContext, *, now: int | None = None) -> str:
        scopes = sorted(tenant.scopes.intersection(self.config.allowed_user_scopes))
        if not tenant.subject or not tenant.tenant_id or not scopes:
            raise ValueError("verified tenant identity and allowlisted user scopes are required")
        issued_at = int(time.time()) if now is None else now
        claims: dict[str, Any] = {
            "iss": self.config.issuer,
            "aud": self.config.audience,
            "sub": tenant.subject,
            "tenant_id": tenant.tenant_id,
            "scope": " ".join(scopes),
            "iat": issued_at,
            "nbf": issued_at,
            "exp": issued_at + self.config.lifetime_seconds,
            "jti": secrets.token_urlsafe(24),
            "act": {"sub": self.config.actor_subject},
        }
        return jwt.encode(
            claims,
            self.config.private_key_pem,
            algorithm="RS256",
            headers={"typ": ASSERTION_TYPE, "kid": self.config.key_id},
        )


class ReplayStore(Protocol):
    async def consume(self, key: str, *, ttl_seconds: int) -> bool: ...


class IdentityAssertionReplayRejected(InvalidTokenError):
    """The assertion identifier was already consumed."""


class IdentityAssertionReplayStoreUnavailable(RuntimeError):
    """The replay store is unavailable; requests must fail closed."""


class IdentityAssertionVerifier:
    """Verify delegation assertions with a dedicated JWKS and one-time jti store."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        actor_subject: str,
        jwks_url: str,
        replay_store: ReplayStore,
        allowed_user_scopes: frozenset[str],
        jwks_client: PyJWKClient | None = None,
    ) -> None:
        if not all((issuer, audience, actor_subject, jwks_url)):
            raise ValueError("identity assertion verifier configuration is incomplete")
        self.issuer = issuer
        self.audience = audience
        self.actor_subject = actor_subject
        if not allowed_user_scopes:
            raise ValueError("identity assertion scope allowlist is required")
        self.allowed_user_scopes = allowed_user_scopes
        self._jwks = jwks_client or PyJWKClient(jwks_url, cache_keys=True)
        self._replay_store = replay_store

    async def verify(self, token: str, *, now: int | None = None) -> TenantContext:
        if not token or token.count(".") != 2:
            raise InvalidTokenError("Malformed identity assertion")
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or header.get("typ") != ASSERTION_TYPE:
            raise InvalidTokenError("Unsupported identity assertion header")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise InvalidTokenError("Identity assertion kid is required")
        signing_key = self._jwks.get_signing_key_from_jwt(token)
        current = int(time.time()) if now is None else now
        claims: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=self.issuer,
            audience=self.audience,
            leeway=MAX_CLOCK_TOLERANCE_SECONDS,
            options={"require": ["exp", "iat", "nbf", "iss", "sub", "aud", "tenant_id", "scope", "jti", "act"]},
        )
        subject = claims.get("sub")
        tenant_id = claims.get("tenant_id")
        raw_scope = claims.get("scope")
        jti = claims.get("jti")
        actor = claims.get("act")
        issued_at = claims.get("iat")
        not_before = claims.get("nbf")
        expires_at = claims.get("exp")
        if not isinstance(subject, str) or not subject.strip():
            raise InvalidTokenError("Identity assertion sub is invalid")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise InvalidTokenError("Identity assertion tenant_id is invalid")
        if not isinstance(raw_scope, str) or not raw_scope.strip():
            raise InvalidTokenError("Identity assertion scope is invalid")
        parsed_scopes = frozenset(raw_scope.split())
        if not parsed_scopes or not parsed_scopes.issubset(self.allowed_user_scopes):
            raise InvalidTokenError("Identity assertion contains a non-allowlisted scope")
        if claims.get("aud") != self.audience:
            raise InvalidTokenError("Identity assertion audience must be the exact query-api resource")
        if not isinstance(jti, str) or len(jti) < 20:
            raise InvalidTokenError("Identity assertion jti is invalid")
        if not isinstance(actor, dict) or actor.get("sub") != self.actor_subject:
            raise InvalidTokenError("Identity assertion actor is invalid")
        if not all(isinstance(value, int) for value in (issued_at, not_before, expires_at)):
            raise InvalidTokenError("Identity assertion timestamps are invalid")
        if expires_at <= issued_at or expires_at - issued_at > MAX_ASSERTION_LIFETIME_SECONDS:
            raise InvalidTokenError("Identity assertion lifetime exceeds 60 seconds")
        if issued_at > current + MAX_CLOCK_TOLERANCE_SECONDS or not_before > current + MAX_CLOCK_TOLERANCE_SECONDS:
            raise InvalidTokenError("Identity assertion is not yet valid")
        ttl = max(1, expires_at + MAX_CLOCK_TOLERANCE_SECONDS - current)
        try:
            consumed = await self._replay_store.consume(
                f"rag:identity-jti:{self.issuer}:{jti}", ttl_seconds=ttl
            )
        except Exception as exc:
            raise IdentityAssertionReplayStoreUnavailable("Identity assertion replay store unavailable") from exc
        if not consumed:
            raise IdentityAssertionReplayRejected("Identity assertion has already been used")
        return TenantContext(
            issuer=self.issuer,
            subject=subject,
            tenant_id=tenant_id,
            audience=self.audience,
            scopes=parsed_scopes,
            groups=frozenset(),
            acl_version=0,
        )
