import httpx
import pytest

from rag_core.auth.acl_resolver import DocServiceAclResolver
from rag_core.testing.in_memory import InMemoryCache


@pytest.mark.asyncio
async def test_acl_resolver_fetches_and_caches_authoritative_groups():
    calls = []

    def handler(request):
        calls.append(request)
        assert request.headers["Authorization"] == "Bearer service-secret"
        return httpx.Response(200, json={"groups": ["finance", "reviewers"], "acl_version": 7})

    cache = InMemoryCache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceAclResolver(
            base_url="https://docs.example",
            service_token="service-secret",
            cache=cache,
            http_client=client,
        )
        first = await resolver.resolve("tenant-a", "user-a")
        second = await resolver.resolve("tenant-a", "user-a")

    assert first == second
    assert first.groups == frozenset({"finance", "reviewers"})
    assert first.acl_version == 7
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_acl_cache_isolated_by_tenant():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={"groups": [], "acl_version": 0})

    cache = InMemoryCache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceAclResolver(
            base_url="https://docs.example",
            service_token="token",
            cache=cache,
            http_client=client,
        )
        await resolver.resolve("tenant-a", "user-a")
        await resolver.resolve("tenant-b", "user-a")

    assert len(calls) == 2
    assert calls[0] != calls[1]


@pytest.mark.asyncio
async def test_acl_resolver_rejects_invalid_response():
    async def handler(request):
        return httpx.Response(200, json={"groups": ["finance"], "acl_version": -1})

    cache = InMemoryCache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceAclResolver(
            base_url="https://docs.example",
            service_token="token",
            cache=cache,
            http_client=client,
        )
        with pytest.raises(ValueError, match="invalid"):
            await resolver.resolve("tenant-a", "user-a")


@pytest.mark.asyncio
async def test_acl_resolver_uses_authoritative_document_access_endpoint():
    def handler(request):
        assert request.url.path.endswith("/documents/doc-7/access")
        return httpx.Response(200, json={"allowed": False})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceAclResolver(
            base_url="https://docs.example",
            service_token="token",
            cache=InMemoryCache(),
            http_client=client,
        )
        assert not await resolver.can_access("tenant-a", "user-a", "doc-7")


@pytest.mark.asyncio
async def test_acl_resolver_rejects_malformed_document_access_response():
    def handler(request):
        return httpx.Response(200, json={"allowed": "yes"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceAclResolver(
            base_url="https://docs.example",
            service_token="token",
            cache=InMemoryCache(),
            http_client=client,
        )
        with pytest.raises(ValueError, match="boolean allowed"):
            await resolver.can_access("tenant-a", "user-a", "doc-7")


@pytest.mark.asyncio
async def test_document_acl_revocation_is_checked_on_every_request():
    allowed = True
    access_calls = []

    def handler(request):
        nonlocal allowed
        access_calls.append(request.url.path)
        return httpx.Response(200, json={"allowed": allowed})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceAclResolver(
            base_url="https://docs.example",
            service_token="token",
            cache=InMemoryCache(),
            http_client=client,
        )
        assert await resolver.can_access("tenant-a", "user-a", "doc-7")
        allowed = False
        assert not await resolver.can_access("tenant-a", "user-a", "doc-7")

    assert len(access_calls) == 2
