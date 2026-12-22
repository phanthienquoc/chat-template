import pytest

from rag_ingest_worker.acl_outbox_consumer import AclOutboxConsumer
from rag_ingest_worker.tenant_source import ConfiguredTenantIdSource


@pytest.mark.asyncio
async def test_tenant_source_strips_duplicates_and_returns_process_snapshot():
    configured = [" tenant-a ", "tenant-b", "tenant-a"]
    source = ConfiguredTenantIdSource(configured)
    configured.append("tenant-c")

    assert await source.tenant_ids() == ("tenant-a", "tenant-b")


@pytest.mark.parametrize(
    "configured",
    [
        (),
        [],
        ("tenant-a", ""),
        ("tenant-a", "   "),
        ("tenant-a", None),
        "tenant-a",
        b"tenant-a",
        None,
        123,
    ],
)
def test_tenant_source_fails_closed_for_empty_or_malformed_allowlist(configured):
    with pytest.raises(ValueError, match="ACL_SYNC_TENANT_IDS"):
        ConfiguredTenantIdSource(configured)


@pytest.mark.asyncio
async def test_acl_consumer_polls_only_configured_tenants():
    class Repository:
        def __init__(self):
            self.claimed_tenants = []

        async def claim_outbox(self, **kwargs):
            self.claimed_tenants.append(kwargs["tenant_id"])
            assert kwargs["event_type"] == "document.acl.sync.requested"
            return []

    repository = Repository()
    source = ConfiguredTenantIdSource(("tenant-a", "tenant-b", "tenant-a"))
    consumer = AclOutboxConsumer(
        repository=repository,
        processor=object(),
        worker_id="acl-sync-test",
    )

    await consumer.run_once(await source.tenant_ids())

    assert repository.claimed_tenants == ["tenant-a", "tenant-b"]
