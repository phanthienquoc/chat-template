from rag_contracts.cognito_scopes import CognitoScopeMapper
import httpx
import pytest

from rag_clients.auth.client_credentials import (
    ClientCredentialsConfig,
    ClientCredentialsTokenProvider,
    OAuthTokenEndpointUnavailable,
    OAuthTokenRequestError,
)


RESOURCE = "https://query-api.example"
TOKEN_ENDPOINT = "https://issuer.example/oauth2/token"


def config(**overrides):
    values = {
        "token_endpoint": TOKEN_ENDPOINT,
        "client_id": "mcp-server",
        "client_secret": "test-secret",
        "safety_skew_seconds": 5,
    }
    values.update(overrides)
    return ClientCredentialsConfig(**values)


@pytest.mark.asyncio
async def test_requests_resource_indicator_and_caches_by_resource_and_scopes():
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "access_token": f"token-{len(requests)}",
                "token_type": "Bearer",
                "expires_in": 120,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(config(), client=client)
        first = await provider.get_token(RESOURCE, ("rag:query", "rag:read"))
        repeated = await provider.get_token(RESOURCE, ("rag:read", "rag:query"))
        other_scope = await provider.get_token(RESOURCE, ("rag:query",))

    assert first.value == repeated.value == "token-1"
    assert other_scope.value == "token-2"
    assert len(requests) == 2
    assert "resource=https%3A%2F%2Fquery-api.example" in requests[0].content.decode()
    assert "scope=rag%3Aquery+rag%3Aread" in requests[0].content.decode()
    assert requests[0].headers["authorization"].startswith("Basic ")


@pytest.mark.asyncio
async def test_client_secret_post_authentication_is_supported():
    captured = {}

    async def handler(request):
        captured["body"] = (await request.aread()).decode()
        return httpx.Response(
            200,
            json={"access_token": "token", "token_type": "Bearer", "expires_in": 60},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(
            config(auth_method="client_secret_post"), client=client
        )
        token = await provider.get_token(RESOURCE, ("rag:query",))

    assert token.value == "token"
    assert "client_id=mcp-server" in captured["body"]
    assert "client_secret=test-secret" in captured["body"]


@pytest.mark.asyncio
async def test_short_lived_tokens_are_not_cached():
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={"access_token": f"token-{calls}", "token_type": "Bearer", "expires_in": 3},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(config(), client=client)
        first = await provider.get_token(RESOURCE, ("rag:query",))
        second = await provider.get_token(RESOURCE, ("rag:query",))

    assert first.value != second.value
    assert calls == 2


@pytest.mark.asyncio
async def test_rejects_token_endpoint_authentication_error_without_leaking_response():
    async def handler(request):
        return httpx.Response(
            401,
            json={"error": "invalid_client", "error_description": "secret detail"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(config(), client=client)
        with pytest.raises(OAuthTokenRequestError, match="HTTP 401") as error:
            await provider.get_token(RESOURCE, ("rag:query",))

    assert "secret detail" not in str(error.value)


@pytest.mark.asyncio
async def test_maps_server_error_to_unavailable():
    async def handler(request):
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(config(), client=client)
        with pytest.raises(OAuthTokenEndpointUnavailable, match="503"):
            await provider.get_token(RESOURCE, ("rag:query",))


@pytest.mark.asyncio
async def test_rejects_invalid_resource_and_empty_scopes():
    async with httpx.AsyncClient() as client:
        provider = ClientCredentialsTokenProvider(config(), client=client)
        with pytest.raises(ValueError, match="HTTPS"):
            await provider.get_token("http://query-api.example", ("rag:query",))
        with pytest.raises(ValueError, match="scope"):
            await provider.get_token(RESOURCE, (" ",))


@pytest.mark.asyncio
async def test_rejects_non_object_token_response():
    async def handler(request):
        return httpx.Response(200, json=["not", "an", "object"])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(config(), client=client)
        with pytest.raises(OAuthTokenRequestError, match="malformed"):
            await provider.get_token(RESOURCE, ("rag:query",))


@pytest.mark.asyncio
async def test_maps_token_endpoint_rate_limit_to_unavailable():
    async def handler(request):
        return httpx.Response(429)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(config(), client=client)
        with pytest.raises(OAuthTokenEndpointUnavailable, match="429"):
            await provider.get_token(RESOURCE, ("rag:query",))


@pytest.mark.asyncio
async def test_cognito_scope_mapper_translates_only_explicit_canonical_scopes():
    captured = {}

    async def handler(request):
        captured["body"] = (await request.aread()).decode()
        return httpx.Response(
            200,
            json={"access_token": "cognito-token", "token_type": "Bearer", "expires_in": 120},
        )

    mapper = CognitoScopeMapper.from_entries("rag", ("rag:query=query",))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = ClientCredentialsTokenProvider(
            config(), client=client, scope_mapper=mapper
        )
        token = await provider.get_token(RESOURCE, ("rag:query",))

    assert token.value == "cognito-token"
    assert "scope=rag%2Fquery" in captured["body"]
