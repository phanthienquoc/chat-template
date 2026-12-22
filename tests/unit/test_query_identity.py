from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from starlette.requests import Request

from rag_query_api.identity import DualCredentialTenantProvider


class FakeKey:
    def __init__(self, key):
        self.key = key


class FakeJwks:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return FakeKey(self.key)


class FakeAssertionVerifier:
    async def verify(self, token: str):
        from rag_contracts.auth import TenantContext
        if token != "assertion-good":
            raise jwt.InvalidTokenError("invalid assertion")
        return TenantContext(
            issuer="https://mcp.example", subject="user-1", tenant_id="tenant-1",
            audience="https://query.example", scopes=frozenset({"rag:read"}),
        )


def request(headers: list[tuple[bytes, bytes]]) -> Request:
    return Request({"type":"http","method":"POST","path":"/v1/query",
                    "headers":headers,"query_string":b"","server":("query.example",443),
                    "client":("127.0.0.1",1234),"scheme":"https"})


@pytest.mark.asyncio
async def test_valid_service_bearer_and_assertion_produce_asserted_tenant_context():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode({
        "iss":"https://issuer.example","aud":"https://query.example","sub":"mcp",
        "azp":"mcp-server","scope":"rag:query","iat":int(time.time()),"exp":int(time.time()) + 60,
    }, private, algorithm="RS256")
    provider = DualCredentialTenantProvider(
        service_issuer="https://issuer.example", service_audience="https://query.example",
        service_client_id="mcp-server", service_jwks_url="https://issuer.example/jwks",
        assertion_verifier=FakeAssertionVerifier(), service_jwks_client=FakeJwks(private.public_key()),
    )
    incoming = request([
        (b"authorization", f"Bearer {token}".encode()),
        (b"x-rag-identity-assertion", b"assertion-good"),
    ])
    context = await provider(incoming)
    assert context.subject == "user-1"
    assert context.tenant_id == "tenant-1"
    assert incoming.state.tenant_context is context


@pytest.mark.asyncio
async def test_invalid_machine_client_or_missing_assertion_is_rejected():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode({
        "iss":"https://issuer.example","aud":"https://query.example","sub":"mcp",
        "azp":"other-client","scope":"rag:query","iat":int(time.time()),"exp":int(time.time()) + 60,
    }, private, algorithm="RS256")
    provider = DualCredentialTenantProvider(
        service_issuer="https://issuer.example", service_audience="https://query.example",
        service_client_id="mcp-server", service_jwks_url="https://issuer.example/jwks",
        assertion_verifier=FakeAssertionVerifier(), service_jwks_client=FakeJwks(private.public_key()),
    )
    with pytest.raises(HTTPException) as error:
        await provider(request([
            (b"authorization", f"Bearer {token}".encode()),
            (b"x-rag-identity-assertion", b"assertion-good"),
        ]))
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_replay_store_outage_fails_closed_with_503():
    class UnavailableAssertionVerifier:
        async def verify(self, token: str):
            from rag_core.auth.identity_assertion import IdentityAssertionReplayStoreUnavailable
            raise IdentityAssertionReplayStoreUnavailable("redis unavailable")

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode({
        "iss": "https://issuer.example",
        "aud": "https://query.example",
        "sub": "mcp",
        "azp": "mcp-server",
        "scope": "rag:query",
        "iat": now,
        "exp": now + 60,
    }, private, algorithm="RS256")
    provider = DualCredentialTenantProvider(
        service_issuer="https://issuer.example",
        service_audience="https://query.example",
        service_client_id="mcp-server",
        service_jwks_url="https://issuer.example/jwks",
        assertion_verifier=UnavailableAssertionVerifier(),
        service_jwks_client=FakeJwks(private.public_key()),
    )
    with pytest.raises(HTTPException) as error:
        await provider(request([
            (b"authorization", f"Bearer {token}".encode()),
            (b"x-rag-identity-assertion", b"assertion-good"),
        ]))
    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_missing_identity_assertion_is_rejected_even_with_valid_service_token():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode({
        "iss": "https://issuer.example",
        "aud": "https://query.example",
        "sub": "mcp",
        "client_id": "mcp-server",
        "scope": "rag:query",
        "iat": now,
        "exp": now + 60,
    }, private, algorithm="RS256")
    provider = DualCredentialTenantProvider(
        service_issuer="https://issuer.example",
        service_audience="https://query.example",
        service_client_id="mcp-server",
        service_jwks_url="https://issuer.example/jwks",
        assertion_verifier=FakeAssertionVerifier(),
        service_jwks_client=FakeJwks(private.public_key()),
    )
    with pytest.raises(HTTPException) as error:
        await provider(request([(b"authorization", f"Bearer {token}".encode())]))
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_cognito_wire_scope_is_not_accepted_for_downstream_service_token():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://service-issuer.example",
            "aud": "https://query.example",
            "sub": "mcp",
            "client_id": "mcp-server",
            "scope": "rag/query",
            "iat": now,
            "exp": now + 60,
        },
        private,
        algorithm="RS256",
    )
    provider = DualCredentialTenantProvider(
        service_issuer="https://service-issuer.example",
        service_audience="https://query.example",
        service_client_id="mcp-server",
        service_jwks_url="https://service-issuer.example/jwks",
        assertion_verifier=FakeAssertionVerifier(),
        service_jwks_client=FakeJwks(private.public_key()),
    )
    with pytest.raises(HTTPException) as error:
        await provider(
            request([
                (b"authorization", f"Bearer {token}".encode()),
                (b"x-rag-identity-assertion", b"assertion-good"),
            ])
        )
    assert error.value.status_code == 401


def test_service_token_verifier_rejects_non_https_issuer_audience_and_jwks():
    class AssertionVerifier:
        async def verify(self, token: str):
            raise AssertionError("not reached")

    common = {
        "service_issuer": "https://service-issuer.example",
        "service_audience": "https://query.example",
        "service_client_id": "mcp-server",
        "service_jwks_url": "https://service-issuer.example/jwks",
        "assertion_verifier": AssertionVerifier(),
    }
    for field, value in (
        ("service_issuer", "http://service-issuer.example"),
        ("service_audience", "http://query.example"),
        ("service_jwks_url", "http://service-issuer.example/jwks"),
    ):
        with pytest.raises(ValueError, match="HTTPS"):
            DualCredentialTenantProvider(**{**common, field: value})


@pytest.mark.asyncio
async def test_service_client_actor_claim_can_be_explicitly_configured_as_client_id():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://service-issuer.example",
            "aud": "https://query.example",
            "sub": "mcp",
            "client_id": "mcp-server",
            "scope": "rag:query",
            "iat": now,
            "exp": now + 60,
        },
        private,
        algorithm="RS256",
    )
    provider = DualCredentialTenantProvider(
        service_issuer="https://service-issuer.example",
        service_audience="https://query.example",
        service_client_id="mcp-server",
        service_jwks_url="https://service-issuer.example/jwks",
        service_client_id_claim="client_id",
        assertion_verifier=FakeAssertionVerifier(),
        service_jwks_client=FakeJwks(private.public_key()),
    )
    context = await provider(
        request([
            (b"authorization", f"Bearer {token}".encode()),
            (b"x-rag-identity-assertion", b"assertion-good"),
        ])
    )
    assert context.subject == "user-1"
