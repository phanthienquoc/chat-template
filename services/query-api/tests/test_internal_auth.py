from __future__ import annotations

import pytest
from jwt.exceptions import InvalidTokenError

from rag_query_api.internal_auth import (
    DualCredentialVerifier,
    ReplayStoreUnavailable,
)


class FakeReplayStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.values: set[str] = set()
        self.fail = fail

    async def set(self, key: str, value: bytes, *, nx: bool, ex: int) -> bool:
        if self.fail:
            raise OSError("redis unavailable")
        assert nx is True
        assert ex > 0
        if key in self.values:
            return False
        self.values.add(key)
        return True


def make_verifier(store: FakeReplayStore) -> DualCredentialVerifier:
    verifier = DualCredentialVerifier(
        service_issuer="https://oidc.example/service",
        service_audience="https://query.example",
        service_jwks_url="https://oidc.example/service/jwks",
        service_actor="mcp-workload",
        delegation_issuer="https://mcp.example",
        delegation_audience="https://query.example",
        delegation_jwks_url="https://mcp.example/delegation/jwks",
        allowed_user_scopes=frozenset({"rag:read", "rag:query"}),
        replay_store=store,
        service_jwks_client=AnyJwks(),
        delegation_jwks_client=AnyJwks(),
        clock=lambda: 1_000.0,
    )
    verifier.verify_service_token = lambda token: None  # type: ignore[method-assign]
    verifier.verify_assertion = lambda token: {  # type: ignore[method-assign]
        "sub": "user-1",
        "tenant_id": "tenant-1",
        "scope": "rag:read rag:query",
        "jti": "0123456789abcdefghijkl",
        "exp": 1_030,
    }
    return verifier


class AnyJwks:
    def get_signing_key_from_jwt(self, token: str) -> object:
        raise AssertionError("JWKS lookup is not used by these unit tests")


@pytest.mark.asyncio
async def test_dual_credentials_build_tenant_context_only_from_assertion() -> None:
    verifier = make_verifier(FakeReplayStore())

    context = await verifier.authenticate("service-token", "identity-assertion")

    assert context.issuer == "https://mcp.example"
    assert context.subject == "user-1"
    assert context.tenant_id == "tenant-1"
    assert context.audience == "https://query.example"
    assert context.scopes == frozenset({"rag:read", "rag:query"})
    assert context.groups == frozenset()
    assert context.acl_version == 0


@pytest.mark.asyncio
async def test_identity_assertion_jti_is_one_time() -> None:
    verifier = make_verifier(FakeReplayStore())

    await verifier.authenticate("service-token", "identity-assertion")
    with pytest.raises(InvalidTokenError, match="replay"):
        await verifier.authenticate("service-token", "identity-assertion")


@pytest.mark.asyncio
async def test_replay_store_outage_fails_closed() -> None:
    verifier = make_verifier(FakeReplayStore(fail=True))

    with pytest.raises(ReplayStoreUnavailable):
        await verifier.authenticate("service-token", "identity-assertion")


def test_assertion_rejects_non_allowlisted_scope() -> None:
    verifier = make_verifier(FakeReplayStore())
    verifier._decode = lambda *args, **kwargs: ({}, {  # type: ignore[method-assign]
        "sub": "user-1",
        "tenant_id": "tenant-1",
        "act": {"sub": "mcp-workload"},
        "scope": "rag:admin",
        "jti": "0123456789abcdefghijkl",
        "iat": 990,
        "nbf": 990,
        "exp": 1_030,
    })
    with pytest.raises(InvalidTokenError, match="non-allowlisted"):
        verifier.verify_assertion("assertion")


def test_assertion_verifier_uses_a_distinct_delegation_jwks_client() -> None:
    service_jwks = AnyJwks()
    delegation_jwks = AnyJwks()
    verifier = DualCredentialVerifier(
        service_issuer="https://oidc.example/service",
        service_audience="https://query.example",
        service_jwks_url="https://oidc.example/service/jwks",
        service_actor="mcp-workload",
        delegation_issuer="https://mcp.example",
        delegation_audience="https://query.example",
        delegation_jwks_url="https://mcp.example/delegation/jwks",
        allowed_user_scopes=frozenset({"rag:read"}),
        replay_store=FakeReplayStore(),
        service_jwks_client=service_jwks,  # type: ignore[arg-type]
        delegation_jwks_client=delegation_jwks,  # type: ignore[arg-type]
    )

    assert verifier.service_jwks is service_jwks
    assert verifier.delegation_jwks is delegation_jwks
