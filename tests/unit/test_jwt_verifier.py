from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.exceptions import (
    InvalidAudienceError,
    InvalidIssuerError,
    MissingRequiredClaimError,
    PyJWKClientError,
)

from rag_core.auth.jwt_verifier import JwksUnavailable, JwtVerifier


class StaticJwksClient:
    def __init__(self, public_key):
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token):
        return type("SigningKey", (), {"key": self.public_key})()


@pytest.fixture
def signing_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def make_token(private_key, **overrides):
    claims = {
        "iss": "https://issuer.example",
        "sub": "user-1",
        "tenant_id": "tenant-1",
        "aud": "https://mcp.example",
        "scope": "rag:read pdf:search",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})


def verifier(public_key):
    return JwtVerifier(
        issuer="https://issuer.example",
        audience="https://mcp.example",
        jwks_url="https://issuer.example/.well-known/jwks.json",
        jwks_client=StaticJwksClient(public_key),
    )


def test_valid_token_maps_to_tenant_context_without_trusting_groups(signing_keys):
    private_key, public_key = signing_keys
    token = make_token(private_key, groups=["admin"], acl_version=999)
    context = verifier(public_key).verify(token)
    assert context.tenant_id == "tenant-1"
    assert context.subject == "user-1"
    assert context.scopes == frozenset({"rag:read", "pdf:search"})
    assert context.groups == frozenset()
    assert context.acl_version == 0


def test_invalid_signature_is_rejected(signing_keys):
    private_key, _ = signing_keys
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
    with pytest.raises(jwt.InvalidSignatureError):
        verifier(other_key).verify(make_token(private_key))


@pytest.mark.parametrize(
    "claim,exception",
    [("iss", InvalidIssuerError), ("aud", InvalidAudienceError)],
)
def test_wrong_issuer_or_audience_is_rejected(signing_keys, claim, exception):
    private_key, public_key = signing_keys
    token = make_token(private_key, **{claim: "https://wrong.example"})
    with pytest.raises(exception):
        verifier(public_key).verify(token)


def test_missing_tenant_claim_is_rejected(signing_keys):
    private_key, public_key = signing_keys
    claims = {
        "iss": "https://issuer.example",
        "sub": "user-1",
        "aud": "https://mcp.example",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    token = jwt.encode(claims, private_key, algorithm="RS256")
    with pytest.raises(MissingRequiredClaimError):
        verifier(public_key).verify(token)


def test_jwks_outage_is_not_misreported_as_invalid_user_token():
    class UnavailableJwksClient:
        def get_signing_key_from_jwt(self, token):
            raise PyJWKClientError("issuer unavailable")

    verifier_with_outage = JwtVerifier(
        issuer="https://issuer.example",
        audience="https://mcp.example",
        jwks_url="https://issuer.example/.well-known/jwks.json",
        jwks_client=UnavailableJwksClient(),
    )
    with pytest.raises(JwksUnavailable):
        verifier_with_outage.verify("header.payload.signature")
