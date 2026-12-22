from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from rag_contracts.auth import TenantContext
from rag_core.auth.identity_assertion import (
    ASSERTION_TYPE,
    IdentityAssertionConfig,
    IdentityAssertionReplayRejected,
    IdentityAssertionVerifier,
    IdentityAssertionSigner,
)


class FakeKey:
    def __init__(self, key):
        self.key = key


class FakeJwks:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return FakeKey(self.key)


class ReplayStore:
    def __init__(self):
        self.keys = set()
        self.ttls = []

    async def consume(self, key, *, ttl_seconds):
        self.ttls.append(ttl_seconds)
        if key in self.keys:
            return False
        self.keys.add(key)
        return True


def key_pair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    return private, private_pem


def tenant():
    return TenantContext(
        issuer="https://oauth.example",
        subject="user-17",
        tenant_id="tenant-9",
        audience="https://mcp.example",
        scopes=frozenset({"rag:read", "profile", "admin"}),
        groups=frozenset({"must-not-be-delegated"}),
        acl_version=987,
    )


@pytest.mark.asyncio
async def test_signer_emits_only_verified_identity_and_allowlisted_scopes():
    private, private_pem = key_pair()
    signer = IdentityAssertionSigner(IdentityAssertionConfig(
        issuer="https://mcp.example",
        audience="https://query.example",
        actor_subject="mcp-server",
        key_id="delegation-2026-01",
        private_key_pem=private_pem,
        allowed_user_scopes=frozenset({"rag:read"}),
        lifetime_seconds=45,
    ))
    token = signer.sign(tenant())
    header = jwt.get_unverified_header(token)
    claims = jwt.decode(token, private.public_key(), algorithms=["RS256"],
                        audience="https://query.example", issuer="https://mcp.example")
    assert header == {"alg": "RS256", "kid": "delegation-2026-01", "typ": ASSERTION_TYPE}
    assert claims["sub"] == "user-17"
    assert claims["tenant_id"] == "tenant-9"
    assert claims["scope"] == "rag:read"
    assert claims["act"] == {"sub": "mcp-server"}
    assert claims["exp"] - claims["iat"] == 45
    assert "groups" not in claims
    assert "acl_version" not in claims


@pytest.mark.asyncio
async def test_verifier_consumes_jti_once_and_builds_authoritative_context_shape():
    private, private_pem = key_pair()
    signer = IdentityAssertionSigner(IdentityAssertionConfig(
        issuer="https://mcp.example", audience="https://query.example",
        actor_subject="mcp-server", key_id="k1", private_key_pem=private_pem,
        allowed_user_scopes=frozenset({"rag:read"}), lifetime_seconds=45,
    ))
    replay = ReplayStore()
    verifier = IdentityAssertionVerifier(
        issuer="https://mcp.example", audience="https://query.example",
        actor_subject="mcp-server", jwks_url="https://mcp.example/jwks",
        replay_store=replay, allowed_user_scopes=frozenset({"rag:read"}),
        jwks_client=FakeJwks(private.public_key()),
    )
    token = signer.sign(tenant())
    context = await verifier.verify(token)
    assert context.subject == "user-17"
    assert context.tenant_id == "tenant-9"
    assert context.scopes == frozenset({"rag:read"})
    assert context.groups == frozenset()
    assert context.acl_version == 0
    with pytest.raises(IdentityAssertionReplayRejected):
        await verifier.verify(token)


@pytest.mark.asyncio
async def test_verifier_rejects_wrong_actor_exact_audience_and_non_allowlisted_scope():
    private, _ = key_pair()
    replay = ReplayStore()
    verifier = IdentityAssertionVerifier(
        issuer="https://mcp.example", audience="https://query.example",
        actor_subject="mcp-server", jwks_url="https://mcp.example/jwks",
        replay_store=replay, allowed_user_scopes=frozenset({"rag:read"}),
        jwks_client=FakeJwks(private.public_key()),
    )
    now = int(time.time())
    for claims in (
        {"iss":"https://mcp.example","aud":["https://query.example","https://other.example"],
         "sub":"u","tenant_id":"t","scope":"rag:read","iat":now,"nbf":now,
         "exp":now+30,"jti":"jti-01234567890123456789","act":{"sub":"wrong"}},
        {"iss":"https://mcp.example","aud":"https://query.example","sub":"u","tenant_id":"t",
         "scope":"rag:read admin","iat":now,"nbf":now,"exp":now+30,
         "jti":"jti-11234567890123456789","act":{"sub":"mcp-server"}},
    ):
        token = jwt.encode(claims, private, algorithm="RS256",
                           headers={"typ": ASSERTION_TYPE, "kid": "k1"})
        with pytest.raises(jwt.InvalidTokenError):
            await verifier.verify(token)


def test_signer_rejects_missing_identity_or_empty_allowlisted_scopes():
    _, private_pem = key_pair()
    signer = IdentityAssertionSigner(IdentityAssertionConfig(
        issuer="https://mcp.example", audience="https://query.example",
        actor_subject="mcp-server", key_id="k1", private_key_pem=private_pem,
        allowed_user_scopes=frozenset({"rag:read"}),
    ))
    invalid = tenant().model_copy(update={"scopes": frozenset({"profile"})})
    with pytest.raises(ValueError):
        signer.sign(invalid)

def test_signing_config_repr_never_exposes_private_key_material():
    _, private_pem = key_pair()
    config = IdentityAssertionConfig(
        issuer="https://mcp.example",
        audience="https://query.example",
        actor_subject="mcp-server",
        key_id="k1",
        private_key_pem=private_pem,
        allowed_user_scopes=frozenset({"rag:read"}),
    )

    assert private_pem not in repr(config)
    assert "BEGIN PRIVATE KEY" not in repr(config)
