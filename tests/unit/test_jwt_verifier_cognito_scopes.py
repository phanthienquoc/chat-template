from __future__ import annotations

import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from rag_contracts.cognito_scopes import CognitoScopeMapper
from rag_core.auth.jwt_verifier import JwtVerifier


class FakeKey:
    def __init__(self, key):
        self.key = key


class FakeJwks:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return FakeKey(self.key)


def test_cognito_user_scopes_are_normalized_before_tenant_context_creation():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://issuer.example",
            "aud": "https://mcp.example",
            "sub": "user-1",
            "tenant_id": "tenant-1",
            "scope": "rag/documents:read rag/unknown pdf/search",
            "iat": now,
            "exp": now + 120,
        },
        private,
        algorithm="RS256",
    )
    verifier = JwtVerifier(
        issuer="https://issuer.example",
        audience="https://mcp.example",
        jwks_url="https://issuer.example/jwks",
        jwks_client=FakeJwks(private.public_key()),
        scope_mapper=CognitoScopeMapper.from_entries(
            "rag", ("rag:documents:read=documents:read",)
        ),
    )

    context = verifier.verify(token)

    assert context.scopes == frozenset({"rag:documents:read"})


def test_generic_issuer_scope_vocabulary_is_unchanged_without_mapper():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://issuer.example",
            "aud": "https://mcp.example",
            "sub": "user-1",
            "tenant_id": "tenant-1",
            "scope": "rag:read pdf:search",
            "iat": now,
            "exp": now + 120,
        },
        private,
        algorithm="RS256",
    )
    verifier = JwtVerifier(
        issuer="https://issuer.example",
        audience="https://mcp.example",
        jwks_url="https://issuer.example/jwks",
        jwks_client=FakeJwks(private.public_key()),
    )

    context = verifier.verify(token)

    assert context.scopes == frozenset({"rag:read", "pdf:search"})
