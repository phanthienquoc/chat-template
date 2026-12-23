# ADR-0001 — Unblock contracts for durable documents, OAuth and tenant index state
# ADR-0001 — Hợp đồng gỡ block cho persistence, OAuth và index theo tenant

- Status / Trạng thái: Accepted implementation contract; provider/environment verification remains open / Chấp nhận làm hợp đồng triển khai; xác minh provider/môi trường vẫn mở
- Date / Ngày: 2026-12-22
- Scope / Phạm vi: F1.3, F2.1–F2.4, F3.4, F5.4, F7.3, F9, F11.1

## 1. Purpose / Mục tiêu

This ADR resolves implementation ambiguity without claiming external provider spikes, database validation or deployment have passed. Implementers must use these contracts and continue work that does not require unavailable external credentials.

ADR này loại bỏ sự mơ hồ khi triển khai nhưng không tuyên bố các spike provider, validation database hay deployment đã thành công. Implementer phải dùng các hợp đồng dưới đây và tiếp tục phần việc không cần credential bên ngoài.

## 2. Durable document repository boundary / Ranh giới repository tài liệu bền vững

Ownership is assigned by the Solution Architect according to workload, dependencies, expertise, risk and non-overlapping file boundaries; there is no odd/even task-ID rule. For the current F2 slice, I1 owns the shared repository/service foundation and I2 consumes its port for ACL synchronization and deletion coordination. I2 must not create a parallel repository implementation.

Sở hữu do SA phân công theo workload, dependency, năng lực, rủi ro và ranh giới file không chồng lấn; không có quy tắc task ID lẻ/chẵn. Với F2 hiện tại, I1 phụ trách nền tảng repository/service dùng chung; I2 sử dụng port này cho ACL sync và deletion coordinator. I2 không tạo repository song song.

The doc-service domain depends on a repository port, not dictionaries or a concrete database driver. The PostgreSQL adapter must support:
- create document + version + initial owner ACL atomically;
- fetch document/version/ACL by tenant_id + doc_id and version hash;
- persist status transitions with compare-and-set/allowed-transition checks;
- persist/read ingest jobs by event_id and idempotency_key;
- read/write chunk manifests keyed by tenant_id, doc_id, doc_version_hash, index_version;
- read/update tenants.acl_version and tenants.active_index atomically;
- persist deletion operation progress and outbox events.

Doc-service domain phụ thuộc repository port, không phụ thuộc dictionary hay database driver cụ thể. PostgreSQL adapter tối thiểu phải hỗ trợ tạo document/version/owner ACL nguyên tử; đọc document/version/ACL; lưu status transition có kiểm tra; lưu ingest job; đọc/ghi chunk manifest; cập nhật acl_version/active_index; lưu tiến độ deletion và outbox.

### Transaction and tenant rules / Quy tắc transaction và tenant

1. Every PostgreSQL transaction sets SET LOCAL app.tenant_id before tenant-scoped reads/writes. Never rely on a connection-level setting that can leak through a pool.
2. Doc-service/ingest-worker use a write-capable service DB role. rag_readonly is only for query execution.
3. create_upload persists document, version and owner ACL before returning the upload URL.
4. complete_upload verifies S3 HEAD/checksum outside the DB transaction, then atomically creates/reuses the idempotent ingest job and outbox record. A dispatcher publishes outbox records to SQS and marks them delivered; do not claim DB+SQS atomicity.
5. Status/ACL/document reads come from PostgreSQL after this foundation lands. In-memory adapters remain test-only.
6. Never accept tenant ID from request body/query. Derive it from verified TenantContext or authenticated internal service context.

1. Mỗi PostgreSQL transaction chạy SET LOCAL app.tenant_id trước khi đọc/ghi theo tenant; không dùng setting cấp connection có thể rò rỉ qua pool.
2. Doc-service/ingest-worker dùng DB role có quyền ghi; rag_readonly chỉ dành cho query.
3. create_upload lưu document/version/owner ACL trước khi trả upload URL.
4. complete_upload xác minh S3 HEAD/checksum ngoài transaction, sau đó tạo/reuse ingest job idempotent và outbox record trong cùng transaction. Dispatcher gửi outbox sang SQS rồi đánh dấu delivered; không tuyên bố DB+SQS atomic.
5. Sau khi nền tảng này được merge, status/ACL/document reads phải lấy từ PostgreSQL; in-memory adapter chỉ dùng trong test.
6. Không nhận tenant ID từ body/query; lấy từ TenantContext đã verify hoặc internal service context được xác thực.

## 3. Chunk manifest write contract / Hợp đồng ghi chunk manifest

Implementer 2 owns F3.4 manifest write path. RagIngestProcessor.process already returns deterministic chunk_ids; the worker persists those IDs before marking the document version INDEXED.

- Upsert vector records using deterministic IDs derived from document ID, version hash, page/row and chunk index.
- After successful Pinecone upsert, persist the complete ID set in chunk_manifest and update document/version/job state in PostgreSQL.
- Retry after Pinecone success but before manifest commit must be safe: deterministic upsert repeats the same IDs, then writes/replaces the manifest. Do not use broad namespace/filter deletion.
- Mark INDEXED only after vector upsert and manifest persistence both succeed.
- If persistence fails after vector upsert, leave the job retryable and do not report indexed.

Implementer 2 phụ trách đường ghi manifest F3.4. RagIngestProcessor.process đã trả chunk_ids xác định; worker phải lưu các ID đó trước khi đánh dấu INDEXED. Upsert phải dùng ID deterministic; sau Pinecone upsert phải lưu manifest và cập nhật document/version/job trong PostgreSQL. Retry phải an toàn; không delete diện rộng. Chỉ INDEXED khi cả hai bước thành công. Nếu persistence lỗi, giữ job retryable.

## 4. F2.4 deletion protocol / Quy trình xóa F2.4

Implementer 2 may build the coordinator against repository interfaces/stubs, but end-to-end F2.4 cannot be accepted until F2.1 persistence and F3.4 manifest writing are available.

1. In one DB transaction, authorize owner/admin, transition to DELETING, increment tenant acl_version, and create a durable deletion-operation row with idempotency key and per-step states. This immediately makes the document inaccessible.
2. Read exact vector IDs from the persisted manifest and call vector delete by IDs only. Record completion.
3. For CSV, drop only server-generated dataset view/table identifiers and delete the registry row transactionally.
4. Delete the exact S3 object/version and durably record completion.
5. Transition to DELETED only when all required stores confirm completion. Preserve manifest and step state on failure; retry only incomplete steps.
6. Repeated delete requests return the existing operation/status. Missing manifest is fail-closed and requires reconciliation; never substitute broad Pinecone deletion.
7. Treat vector delete-by-ID and S3 delete-by-key as idempotent to make crash/retry safe.

Implementer 2 có thể xây coordinator dựa trên repository interface/stub, nhưng F2.4 end-to-end chưa được nghiệm thu trước F2.1 persistence và F3.4 manifest writer. Transaction đầu tiên phải xác thực owner/admin, chuyển DELETING, tăng acl_version và tạo deletion-operation bền vững. Chỉ xóa vector theo ID trong manifest; CSV dùng identifier do server sinh; xóa đúng S3 object/version. Chỉ DELETED khi mọi store xác nhận. Request lặp lại trả operation hiện có; thiếu manifest phải fail-closed.

## 5. OAuth resource and Client Credentials contract / Hợp đồng OAuth resource và Client Credentials

Separate the two resource audiences:
- MCP_RESOURCE_URL: canonical protected resource exposed to the MCP host; validates the incoming user token.
- QUERY_API_RESOURCE_URL: canonical query-api resource; validates the server-owned Client Credentials token.
- OAUTH_ISSUER and OAUTH_JWKS_URL validate inbound tokens; token endpoint/discovery and client-auth config are used by the MCP server outbound token provider.

Tách hai resource audience:
- MCP_RESOURCE_URL: protected resource canonical cung cấp cho MCP host; xác thực user token inbound.
- QUERY_API_RESOURCE_URL: query-api resource canonical; xác thực Client Credentials token do server sở hữu.
- OAUTH_ISSUER/OAUTH_JWKS_URL xác thực token inbound; token endpoint/discovery và client-auth config dùng cho outbound token provider của MCP server.

Define a provider-neutral async port ClientCredentialsTokenProvider.get_token(resource, scopes) -> AccessToken. It owns client ID/secret, token endpoint, authentication method and token cache. Request RFC 8707 resource equal to QUERY_API_RESOURCE_URL and minimum internal scopes. Cache until expires_at minus safety_skew; key by issuer, client identity, resource and normalized scopes. Never log token/secret. MCP server forwards only this server-owned token; never forward the user's MCP bearer token. Query-api rejects wrong issuer, audience, expiry or scope. Use fake token endpoint and signed JWT fixtures for tests. Do not block the generic port/client on the unresolved Cognito spike. Task 0.3 remains external verification: test Cognito RFC 8707 resource behavior and audience issuance; if it fails, use the documented Keycloak alternative. Never omit resource or accept the MCP audience as substitute.

Định nghĩa async port trung lập provider ClientCredentialsTokenProvider.get_token(resource, scopes) -> AccessToken. Port quản lý client ID/secret, token endpoint, auth method và cache. Gửi RFC 8707 resource bằng QUERY_API_RESOURCE_URL và scope nội bộ tối thiểu. Cache đến expires_at trừ safety_skew; key theo issuer, client identity, resource và scope đã normalize. Không log token/secret. MCP server chỉ forward token do server sở hữu, không forward user bearer. Query-api từ chối sai issuer/audience/expiry/scope. Dùng fake token endpoint và signed JWT fixture để test. Không để spike Cognito chặn port/client generic. Task 0.3 vẫn cần xác minh Cognito RFC 8707; nếu fail, dùng Keycloak. Không bỏ resource hoặc nhận MCP audience thay thế.

## 6. Tenant active-index contract / Hợp đồng active-index theo tenant

The tenants table already contains active_index. Query runtime must resolve it by authenticated tenant from PostgreSQL rather than use one process-wide ACTIVE_INDEX. Ingestion context uses the same tenant pointer. A short cache is allowed only when invalidation is tied to the tenant index version. Environment configuration is only a test fallback, never authoritative in multi-tenant runtime.

Bảng tenants đã có active_index. Query runtime phải đọc theo tenant đã xác thực từ PostgreSQL, không dùng ACTIVE_INDEX process-wide. Ingest context dùng cùng tenant pointer. Chỉ cache ngắn nếu invalidation gắn với index version của tenant. Environment chỉ là fallback cho test, không authoritative trong runtime multi-tenant.

## 7. Streaming and observability contracts / Hợp đồng streaming và observability

- Extend the LLM port additively with an async stream method yielding text chunks and a terminal usage/model result. Keep generate() until all adapters migrate.
- Provider adapters normalize cancellation and upstream failures. Query SSE emits status, citations, zero or more incremental delta events, then exactly one done. Errors never emit a false done.
- OTel SDK spans continue validated W3C trace context. Add service/resource attributes and outbound HTTP/provider spans. Audit includes identity, action, target IDs, status, request_id/trace_id and SQL fingerprint only; never raw SQL, prompt, content, token or secret.

- Mở rộng LLM port theo hướng additive với async stream method trả text chunks và terminal usage/model result; giữ generate() cho caller chưa migrate.
- Provider adapter normalize cancellation/upstream failure. Query SSE phát status, citations, 0 hoặc nhiều delta tăng dần, cuối cùng đúng một done; lỗi không phát done giả.
- OTel SDK spans tiếp tục W3C trace context đã validate; thêm service/resource attributes và outbound HTTP/provider spans. Audit chỉ gồm identity, action, target IDs, status, request_id/trace_id và SQL fingerprint; không ghi raw SQL, prompt, content, token hay secret.

## 8. Infrastructure and validation boundaries / Ranh giới hạ tầng và validation

- Helm chart files already exist in current master; F9.3 is implementation-present but render/acceptance-pending until a usable Helm renderer is available.
- The infra/ CDK application is absent from current master; F9.1/F9.2/F9.6 remain implementation work. F9.1 depends on the 0.5 EKS construct compatibility spike; isolate the EKS construct behind its own stack and do not block independent network/data/Helm work.
- No CDK deploy, AWS bootstrap, cluster operation, Helm install/upgrade, image push or production migration is authorized.
- Unit tests, static checks, lint, type checks, builds and IaC rendering remain NOT RUN / DEFERRED until a usable execution environment is provided. This is a validation constraint, not a reason to stop interface-first implementation.

- File Helm đã tồn tại trên master; F9.3 có implementation nhưng chờ render/acceptance khi có Helm renderer.
- Ứng dụng CDK trong infra/ chưa có trên master; F9.1/F9.2/F9.6 vẫn cần implement. F9.1 phụ thuộc spike tương thích EKS construct 0.5; cô lập EKS thành stack riêng, không để chặn network/data/Helm độc lập.
- Không được CDK deploy, AWS bootstrap, thao tác cluster, Helm install/upgrade, push image hoặc production migration.
- Unit tests/static/lint/type/build/IaC rendering vẫn NOT RUN / DEFERRED đến khi có execution environment. Đây là giới hạn validation, không phải lý do dừng interface-first implementation.

## 9. Handoffs / Bàn giao

### Implementer 1 — odd task IDs / Task lẻ
1. F2.1/F2.3: replace in-memory DocumentService store with repository port + PostgreSQL adapter and transaction/outbox behavior in §§2; keep in-memory adapter only for tests.
2. F1.3: implement provider-neutral token-provider port/client/cache and split query API audience config per §5. Leave Cognito-vs-Keycloak behind config until spike 0.3 is verified.
3. F5.3/F5.4: implement provider streaming and tenant active-index resolution per §§6–7; coordinate shared port changes before editing rag-contracts.
4. F9.1/F9.2/F9.6 and F11.1: continue independent CDK/network/data/observability and OTel SDK work; isolate unresolved EKS construct and do not claim deployment/validation.

### Implementer 2 — even task IDs / Task chẵn
1. F3.4: add durable manifest write after Pinecone upsert and before INDEXED using the repository port in §§2–3.
2. F2.2: persist ACL changes and acl_version transactionally; emit ACL metadata-sync outbox event. Keep authoritative post-check mandatory.
3. F2.4: implement deletion coordinator/step state machine per §4 against shared repository interfaces; do not duplicate F2.1 repositories and do not mark complete before F2.1 + F3.4 land.
4. F11.2 and other independent even tasks may continue on their current branch; preserve latest master changes and do not overwrite odd-task files.

### Shared / External / Chung và bên ngoài
- A command-capable checkout or validation runner is required before tests/builds can execute. Until then, author tests but do not run them.
- User/operator must verify Cognito RFC 8707 support and EKS CDK construct compatibility in the target region/toolchain.
- All issue files and updates remain bilingual Vietnamese-English.


## 10. ACL metadata synchronization decisions (QA-0001) / Quyết định đồng bộ ACL metadata (QA-0001)

The following decisions resolve the Implementer 1 questions recorded in `docs/qas/QA-0001-acl-metadata-sync-contract.md`:

1. `tenants.acl_version` is a tenant-wide monotonic epoch for cache/context invalidation. `document_acl.acl_revision` is a separate per-document monotonic revision and is the value stamped as `acl_revision` on vector metadata and ACL-sync events. Increment both in the same PostgreSQL ACL mutation transaction.
2. Use a PostgreSQL transactional outbox. Canonical event name: `document.acl.sync.requested`. Minimum payload: `event_id`, `tenant_id`, `doc_id`, `doc_version_hash`, `index_version`, `acl_revision`, `tenant_acl_version`, `created_at`. The dispatcher publishes undelivered rows to SQS; a dedicated ACL metadata-sync consumer reloads current ACL from PostgreSQL. The event snapshot is a hint only. Do not claim DB+SQS atomicity.
3. Store one manifest row per `(tenant_id, doc_id, doc_version_hash, index_version)`; persist the complete deterministic chunk-ID set only after all upsert batches succeed. Blue/Green indexes use separate rows. Retain manifests through deletion and remove only after all required stores confirm terminal completion.
4. Treat ACL-sync events as wake-up/version hints. The consumer reloads the latest ACL/revision from PostgreSQL, never applies a stale snapshot, and serializes or uses a monotonic per-document guard so an older worker cannot overwrite a newer revision. Re-check revision after patch. The authoritative ACL post-check remains mandatory.
5. Initial retry defaults: batch at most 100 vector IDs/request, concurrency at most 4 requests per document/worker (configurable), exponential backoff with jitter (1s base, 60s cap) for transient network/429/5xx errors, and SQS DLQ after 5 receives. Permanent validation/authorization errors require intervention. Replay must be audited. An event completes only after all manifest IDs are confirmed updated.

Các quyết định trên chốt phạm vi version, transactional outbox, khóa manifest, xử lý event cũ và retry/DLQ. Chi tiết song ngữ và handoff nằm trong QA-0001.


## 11. Current implementation dependency reconciliation — 2026-12-22 / Đối chiếu dependency implementation hiện tại

The contracts in §§2–4 remain binding. The latest master inspection confirms that the schema exists but the F2.1 repository boundary is not implemented: `DocumentService` still stores document/job/ACL state in memory; its production entrypoint constructs the service without a repository; and `packages/rag-contracts/ports/interfaces.py` has no document repository port. Implementer 1 must land the shared port and PostgreSQL adapter before Implementer 2 integrates F2.2/F2.4. Do not treat the existence of tables in `001_initial_schema.sql` as persistence completion.

Kiểm tra master mới nhất xác nhận schema đã có nhưng ranh giới repository F2.1 chưa được implement: `DocumentService` vẫn lưu document/job/ACL trong memory; production entrypoint khởi tạo service không có repository; và `packages/rag-contracts/ports/interfaces.py` chưa có document repository port. Implementer 1 phải đưa shared port và PostgreSQL adapter vào trước khi Implementer 2 tích hợp F2.2/F2.4. Không xem việc có bảng trong `001_initial_schema.sql` là đã hoàn thành persistence.

**PR dependency order / Thứ tự dependency PR:**
1. Implementer 1: F2.1 shared port + durable adapter + transaction/outbox foundation.
2. Implementer 2: F3.4 manifest writer must use the same durable document-version identity and keep FK enforcement; merge only after integration is coherent.
3. Implementer 2: F2.4 coordinator then integrates the durable repository + manifest and persists per-step progress. PR #20 is currently stacked on PR #18 and must be refreshed against the final dependency base.
4. Implementer 2: F2.2 ACL mutation/outbox and metadata sync consumes the same repository and QA-0001 event/revision semantics.

Do not merge a downstream stacked PR before its parent contract is available on master. Never force-push; preserve concurrent commits and rebase/apply changes onto the latest remote branch.


## 12. Refreshed shared repository and cross-replica guards / Repository dùng chung được refresh và guard liên replica

- PR #24 is superseded; use PR #26 as the current F2.1 contract candidate. QA-0004's chosen outbox model remains tenant-scoped polling under FORCE RLS: trusted tenant scheduler, transaction-local `app.tenant_id`, `FOR UPDATE SKIP LOCKED`, bounded lease, owner-checked ack/release. No broad RLS bypass.
- Deletion lifecycle must be atomic at begin (authorization + DELETING + tenant `acl_version` increment + idempotent operation creation/reuse) and terminal only after all source-specific steps are complete. A tenant-scoped idempotency key is bound to one `doc_id`; reuse for another document is a conflict.
- The shared repository must expose a tenant-scoped deletion context (document/version identity, object key, exact persisted manifest IDs, and CSV dataset/table identity where applicable) and an atomic CSV cleanup operation (drop generated view/table + remove registry row + persist completed step). F2.4 coordinator must not create a second SQL repository.
- ACL metadata sync requires cross-replica per-document ordering. A process-local lock is insufficient. Use a tenant/document-scoped distributed lease with owner and fencing token (or an equivalent reviewed mechanism); validate the current lease/fence and latest `acl_revision` before every bounded vector batch. Outbox event payload is a wake-up hint, never the authoritative ACL snapshot. Acknowledge only after all manifest IDs are updated to a stable current revision. Authoritative ACL post-check remains mandatory.
- These are contract decisions/handoffs, not evidence that adapters or runtime wiring exist. PR #26 remains a contract/schema slice; F2.1, F2.2 and F2.4 remain incomplete until implementation and required validation evidence exist.

- PR #24 đã được thay thế; PR #26 là contract candidate hiện tại của F2.1. Mô hình outbox của QA-0004 vẫn là polling theo tenant dưới FORCE RLS: scheduler tin cậy, transaction-local `app.tenant_id`, `FOR UPDATE SKIP LOCKED`, lease có hạn, ack/release kiểm tra owner. Không bypass RLS rộng.
- Bắt đầu deletion phải atomic (authorize + DELETING + tăng tenant `acl_version` + tạo/reuse operation idempotent); chỉ kết thúc khi mọi bước theo source đã hoàn tất. Idempotency key trong tenant phải gắn với một `doc_id`; dùng lại cho document khác phải conflict.
- Shared repository phải có deletion context theo tenant (document/version, object key, exact manifest ID, CSV dataset/table nếu có) và atomic CSV cleanup (drop view/table do server tạo + xóa registry row + lưu step complete). F2.4 coordinator không tạo SQL repository thứ hai.
- ACL metadata sync cần ordering liên replica theo document. Process-local lock không đủ. Dùng distributed lease theo tenant/document có owner và fencing token (hoặc cơ chế tương đương được review); xác thực lease/fence và latest `acl_revision` trước mỗi batch vector. Event outbox chỉ là wake-up hint, không phải ACL snapshot authoritative. Chỉ ack sau khi mọi manifest ID được cập nhật theo revision ổn định. Authoritative ACL post-check vẫn bắt buộc.
- Đây là quyết định/handoff contract, không phải bằng chứng adapter hoặc runtime wiring đã có. PR #26 chỉ là contract/schema; F2.1, F2.2, F2.4 vẫn chưa hoàn tất.

## 11. Distributed ACL sync lease consistency boundary (QA-0006) / Ranh giới nhất quán lease đồng bộ ACL phân tán (QA-0006)

The tenant/document PostgreSQL lease with owner identity and monotonically increasing fencing token is the approved cooperative worker-serialization mechanism. It is not an atomic fence at Pinecone because Pinecone metadata update requests do not accept the repository token as a conditional-write precondition. A stale request already in flight can complete after lease expiry/reassignment.

Consumers must validate lease ownership and load latest ACL revision before each bounded batch, then re-read both after each batch. If the lease/fence or revision changed, stop, do not acknowledge the stale outbox event, and trigger/retry reconciliation from the latest authoritative ACL state. Only acknowledge after all manifest IDs have been updated and the post-batch revision remains stable. The authoritative doc-service ACL post-check remains mandatory and is the security boundary for revocations while vector metadata converges. Do not claim Pinecone CAS or zero stale-write window. See [QA-0006](../qas/QA-0006-f2-2-distributed-lease-consistency.md).

Lease PostgreSQL theo tenant/document, owner và fencing token tăng đơn điệu là cơ chế tuần tự hóa worker hợp tác đã duyệt, không phải fence nguyên tử tại Pinecone vì API metadata update không nhận token repository làm điều kiện ghi. Request cũ đã gửi có thể hoàn tất sau khi lease hết hạn/cấp lại.

Consumer phải validate lease và đọc ACL revision mới nhất trước từng batch, sau đó đọc lại cả hai sau từng batch. Nếu lease/fence hoặc revision thay đổi, dừng xử lý, không ack outbox cũ và kích hoạt retry/reconcile từ ACL chuẩn mới nhất. Chỉ ack khi đã cập nhật đủ manifest ID và revision sau batch vẫn ổn định. Authoritative doc-service ACL post-check luôn bắt buộc và là ranh giới bảo mật cho revocation trong thời gian vector metadata hội tụ. Không tuyên bố Pinecone CAS hoặc không có cửa sổ stale-write.


## 13. Code-only coordination and F5 task ownership correction — 2026-12-22
## 13. Điều phối code-only và đính chính phân công F5 — 2026-12-22

The user confirmed that no runnable environment is currently available. This does not block implementation. Implementers must continue interface, contract, schema/migration-source, production code, adapter, fake and test-source work. Do not run tests, lint, type checks, builds, Docker Compose, migrations, CI, Helm/CDK validation, deployment or cloud operations until the user provides an environment. All validation remains **NOT RUN / DEFERRED**. This supersedes any earlier wording that could be interpreted as waiting for runtime validation before continuing code.

Người dùng xác nhận hiện chưa có môi trường thực thi. Điều này không chặn implementation. Implementer tiếp tục interface, contract, schema/source migration, production code, adapter, fake và test source. Không chạy test, lint, type-check, build, Docker Compose, migration, CI, Helm/CDK validation, deployment hoặc cloud operations cho tới khi người dùng cung cấp môi trường. Validation luôn **NOT RUN / DEFERRED**. Quyết định này thay thế mọi câu chữ trước đây có thể bị hiểu là phải chờ runtime validation mới được tiếp tục code.

The approved plan §2.2 is authoritative for task IDs: odd final component belongs to Implementer 1; even final component belongs to Implementer 2. Correct F5 mapping:
- F5.3 = rerank + grounded prompt + generate + citations; Implementer 1.
- F5.4 = SSE `/v1/query` + cache key (`principal_hash`, tenant `acl_version`, tenant `active_index`); Implementer 2.
- Incremental provider streaming is part of F5.4's SSE implementation when required; it is not F5.3 and not an Implementer 1 task.
- Implementer 1 owns persistence/read methods for tenant `active_index` in F2.1; Implementer 2 owns query-side active-index resolution and F5.4 cache/SSE integration.

Plan §2.2 là nguồn chuẩn cho task ID: chữ số cuối lẻ thuộc Implementer 1, chẵn thuộc Implementer 2. Phân công F5 đúng:
- F5.3 = rerank + grounded prompt + generate + citation; Implementer 1.
- F5.4 = SSE `/v1/query` + cache key (`principal_hash`, tenant `acl_version`, tenant `active_index`); Implementer 2.
- Incremental provider streaming thuộc phần SSE F5.4 khi cần; không thuộc F5.3 hoặc Implementer 1.
- Implementer 1 sở hữu persistence/read tenant `active_index` trong F2.1; Implementer 2 sở hữu query-side resolution và tích hợp SSE/cache F5.4.

Current F2.1 implementation candidate is PR #30. Its shared port declares deletion lifecycle/context/CSV cleanup methods, but the PostgreSQL adapter still lacks those seven method implementations. Production `build_app()` does not inject the adapter and `DocumentService` still has in-memory state. Implementer 1 completes those adapter methods and production wiring in PR #30; Implementer 2 consumes the same port for F2.2/F2.4/F3.4. Do not create a second repository.

Candidate implementation F2.1 hiện tại là PR #30. Shared port đã khai báo các method deletion lifecycle/context/CSV cleanup, nhưng PostgreSQL adapter còn thiếu bảy method. Production `build_app()` chưa inject adapter và `DocumentService` vẫn có in-memory state. Implementer 1 hoàn thiện adapter và production wiring trong PR #30; Implementer 2 dùng cùng port cho F2.2/F2.4/F3.4. Không tạo repository thứ hai.

See [QA-0008](../qas/QA-0008-code-only-implementation-coordination.md) for exact branch refresh rules, file ownership, acceptance steps and no-environment guardrails. The three approved diagrams remain unchanged because this coordination decision does not change service topology or data-flow boundaries.


## 11. F5.4 active-index projection and incremental streaming / Projection active-index và streaming incremental F5.4

`DocumentRepository.set_active_index()` is the only write-side source of truth for `tenants.active_index` (I1/F2.1). Query-api may use the narrow `TenantConfigStore` read-only projection over that same row; it is not a second repository or independent store. The projection uses `rag_readonly`, transaction-local `app.tenant_id` and RLS. Production query-api must not fall back to a process-wide environment index; missing tenant configuration fails closed. Cache identity includes tenant, hashed principal, query/filters, tenant ACL epoch and resolved active index.

`DocumentRepository.set_active_index()` là write-side duy nhất và nguồn chuẩn cho `tenants.active_index` (I1/F2.1). Query-api được dùng projection `TenantConfigStore` chỉ đọc trên cùng row; đây không phải repository thứ hai hay store độc lập. Projection dùng `rag_readonly`, `app.tenant_id` transaction-local và RLS. Production query-api không được fallback sang index environment toàn process; thiếu cấu hình tenant phải fail-closed. Cache identity gồm tenant, principal đã hash, query/filters, ACL epoch tenant và active index đã resolve.

F5.4 (Implementer 2) owns incremental SSE streaming. Add typed provider stream events (ordered text deltas and one terminal usage/model result on success) without removing `generate()`. OpenAI, Anthropic and Bedrock adapters must close upstream on cancellation/disconnect and preserve normalized provider errors. SSE emits status, citations, ordered deltas and exactly one done only on success; never cache partial streams. Tests remain NOT RUN / DEFERRED until an environment is supplied.

F5.4 (Implementer 2) sở hữu streaming SSE incremental. Bổ sung typed stream event (text delta đúng thứ tự và một kết quả terminal có usage/model khi thành công) nhưng không xóa `generate()`. Adapter OpenAI, Anthropic và Bedrock phải đóng upstream khi cancel/disconnect và giữ normalized provider errors. SSE phát status, citations, delta đúng thứ tự và đúng một done chỉ khi thành công; không cache stream chưa hoàn tất. Tests vẫn NOT RUN / DEFERRED cho đến khi có môi trường.


## 14. Event-type-scoped outbox dispatch / Định tuyến outbox theo event type

The shared `DocumentRepository.claim_outbox()` contract must require an `event_type` filter. PostgreSQL claims remain tenant-scoped and use `FOR UPDATE SKIP LOCKED`, but candidates are restricted to that event type before leasing. This prevents the ingest dispatcher and ACL metadata consumer from leasing/releasing each other's events. Doc-service claims only `document.ingest.requested`; F2.2 claims only `document.acl.sync.requested`. Ack/release remain owner- and unexpired-lease-scoped. There is no unfiltered default.

Shared contract `DocumentRepository.claim_outbox()` bắt buộc có filter `event_type`. PostgreSQL claim vẫn theo tenant và dùng `FOR UPDATE SKIP LOCKED`, nhưng candidate phải giới hạn event type trước khi cấp lease. Điều này ngăn ingest dispatcher và ACL metadata consumer claim/release event của nhau. Doc-service chỉ claim `document.ingest.requested`; F2.2 chỉ claim `document.acl.sync.requested`. Ack/release vẫn giới hạn theo owner và lease chưa hết hạn. Không có default không lọc.

This is a narrow source-contract correction. I1 owns port/adapter/doc-service; I2 owns the ACL consumer call. It does not change service topology or approved diagrams.


## 15. F7.3 downstream identity delegation / Ủy quyền identity downstream F7.3

Use server-owned OAuth Client Credentials bearer plus a separately signed short-lived end-user identity assertion. The service bearer authenticates the MCP workload; the assertion carries only the verified inbound subject, tenant and allowlisted user scopes. Query-api requires both. Use RS256 JWT with fixed MCP issuer, exact `QUERY_API_RESOURCE_URL` audience, `sub`, `tenant_id`, `scope`, `iat`, `nbf`, `exp` <=60 seconds, random 128-bit `jti`, `act.sub`, protected `typ=rag-identity+jwt` and `kid`. MCP holds the private key; query-api verifies against dedicated delegation JWKS, separate from OAuth issuer JWKS. Service token independently requires query-api audience and `rag:query`.

Dùng OAuth Client Credentials bearer do server sở hữu cộng assertion identity end-user riêng có chữ ký. Service bearer xác thực MCP; assertion chỉ mang subject, tenant và user scope allowlist từ inbound context đã verify. Query-api bắt buộc cả hai. Dùng JWT RS256 với MCP issuer cố định, audience chính xác `QUERY_API_RESOURCE_URL`, `sub`, `tenant_id`, `scope`, `iat`, `nbf`, `exp` <=60 giây, `jti` ngẫu nhiên 128-bit, `act.sub`, protected `typ=rag-identity+jwt` và `kid`. MCP giữ private key; query-api verify qua delegation JWKS riêng, khác OAuth issuer JWKS. Service token độc lập phải có audience query-api và scope `rag:query`.

Query-api validates both credentials, rejects invalid signature/algorithm/key/issuer/audience/actor/time/scope, and enforces one-time jti via atomic Redis SET-NX. Replay-store outage fails closed with 503. Build TenantContext only from the verified assertion; do not include groups/acl_version, which remain live doc-service lookups. Keep authoritative ACL post-check. Key rotation supports overlapping current/next kid; no unsigned fallback. See [QA-0012](../qas/QA-0012-f7-3-downstream-identity-delegation.md).

Query-api kiểm tra cả hai credential, từ chối signature/algorithm/key/issuer/audience/actor/time/scope sai và chống replay jti một lần bằng Redis SET-NX atomic. Replay-store outage fail-closed 503. Chỉ dựng TenantContext từ assertion đã verify; không đưa groups/acl_version vì phải lookup live từ doc-service. Giữ authoritative ACL post-check. Key rotation hỗ trợ current/next kid đồng thời; không fallback unsigned. Xem [QA-0012](../qas/QA-0012-f7-3-downstream-identity-delegation.md).



### §16 — Cognito provider-specific scope normalization (QA-0018) / Chuẩn hóa scope theo provider Cognito

Canonical application scopes remain colon-delimited (e.g. `rag:query`). Cognito custom scopes are mapped only at the provider boundary using an explicit finite configuration table: `rag:query` ↔ `rag/query` when the configured resource-server identifier is exactly `rag`. Do not perform generic colon/slash replacement, infer prefixes, or silently drop unknown scopes. Token requests send mapped wire scopes; Cognito token scopes are mapped back to canonical values only on exact configured matches. Signed identity assertions continue carrying canonical scopes. I1 owns this adapter and tests; I2 consumes canonical verified scopes only. Task 0.3 still gates live Cognito RFC 8707 resource/audience/scope compatibility verification. See [QA-0018](../qas/QA-0018-cognito-scope-wire-normalization.md).

Scope nội bộ giữ dạng canonical dấu hai chấm (ví dụ `rag:query`). Custom scope Cognito chỉ được map tại provider boundary bằng bảng cấu hình hữu hạn, tường minh: `rag:query` ↔ `rag/query` khi resource-server identifier cấu hình chính xác là `rag`. Không thay colon/slash tổng quát, không tự suy luận prefix và không âm thầm bỏ scope lạ. Token request gửi scope wire đã map; scope trong token Cognito chỉ được map về canonical khi khớp chính xác cấu hình. Identity assertion đã ký vẫn mang canonical scope. I1 sở hữu adapter và tests; I2 chỉ dùng canonical scope đã xác thực. Task 0.3 vẫn chặn việc xác minh live Cognito RFC 8707 resource/audience/scope. Xem [QA-0018](../qas/QA-0018-cognito-scope-wire-normalization.md).


### §17 — Shared PostgreSQL adapter package for F3.4 (QA-0020) / Package adapter PostgreSQL dùng chung cho F3.4

The concrete DocumentRepository PostgreSQL adapter is a reusable infrastructure library, not a doc-service application component. Extract it into `packages/rag-storage`; it depends only on `rag-contracts` and psycopg. Doc-service and ingest-worker depend on this package and construct process-local repository instances using their own DB configuration and trusted tenant context. The protocol remains in `rag-contracts`. I1 owns extraction, workspace registration and doc-service wiring; I2 owns worker dependency/wiring and manifest use. No service package import, HTTP side channel or second SQL repository is allowed. Preserve all 28 methods, transaction-local RLS and existing transaction semantics. See QA-0020.

Adapter PostgreSQL cụ thể của DocumentRepository là thư viện hạ tầng dùng chung, không phải thành phần application riêng của doc-service. Tách vào `packages/rag-storage`; chỉ phụ thuộc `rag-contracts` và psycopg. Doc-service và ingest-worker cùng phụ thuộc package này và tự khởi tạo repository instance theo DB config và tenant context đáng tin cậy của process. Protocol vẫn ở `rag-contracts`. I1 sở hữu extraction, workspace registration và doc-service wiring; I2 sở hữu worker dependency/wiring và sử dụng manifest. Không cho phép import service package, HTTP side channel hoặc SQL repository thứ hai. Giữ đủ 28 method, transaction-local RLS và transaction semantics. Xem QA-0020.

### §18 — Separate Cognito user and downstream M2M issuers (QA-0021) / Tách issuer Cognito user và downstream M2M

Cognito resource binding (RFC 8707) is not available for client-credentials M2M grants. Therefore Cognito may remain an inbound human-user issuer candidate, but it must not issue the downstream service bearer while QA-0012 requires an exact query-api resource audience. Use a separate resource-capable generic OIDC/Keycloak-compatible issuer for the MCP service Client Credentials token. Query-api validates exact configured service issuer, query-api audience, allowed client actor and canonical service scope, independently of the short-lived RS256 delegated user assertion. QA-0018 scope mapping applies only to inbound Cognito user tokens. Do not weaken audience checks. Operator task 0.3 confirms real issuer/client/audience settings; source implementation is not blocked.

Cognito không hỗ trợ resource binding RFC 8707 cho client-credentials M2M. Vì vậy Cognito có thể là issuer inbound cho user, nhưng không được phát service bearer downstream khi QA-0012 yêu cầu audience resource query-api chính xác. Dùng generic OIDC/Keycloak-compatible issuer riêng có resource audience cho Client Credentials của MCP. Query-api kiểm tra exact service issuer, query-api audience, client actor được phép và canonical service scope, độc lập với RS256 delegated user assertion ngắn hạn. Mapper QA-0018 chỉ áp dụng cho inbound Cognito user token. Không hạ audience check. Operator task 0.3 xác nhận issuer/client/audience thực tế; source implementation không bị chặn. Xem QA-0021.


### §19 — Ingest worker tracing ownership (QA-0027) / Ownership tracing ingest worker

I2 is the sole final composition owner of `services/ingest-worker/rag_ingest_worker/worker.py` and `tests/unit/test_ingest_worker.py` during F3.4/F2.2 integration. I1 extracts F11.1 SQS/OpenTelemetry propagation into a reusable helper outside those paths; I2 integrates it without changing ACK/retry/business ordering. See QA-0027 and ISSUE-0017. Tests remain NOT RUN / DEFERRED.

I2 sở hữu cuối cùng worker.py và test worker trong giai đoạn tích hợp F3.4/F2.2. I1 tách SQS/OpenTelemetry propagation thành helper riêng ngoài hai file; I2 tích hợp mà không đổi ACK/retry/thứ tự nghiệp vụ. Xem QA-0027 và ISSUE-0017.

### §20 — Canonical PostgreSQL application login role (QA-0028) / Role ứng dụng PostgreSQL chuẩn

For the MVP, `rag` is the canonical write-capable application login across local Compose, CDK generated RDS credentials and migration grants. `rag_readonly` remains NOLOGIN/query-only. FORCE RLS and transaction-local `app.tenant_id` remain mandatory; no BYPASSRLS. The generated RDS credential is used as the application login in this MVP; a separate bootstrap/runtime credential split is future hardening. I1 aligns CDK and audits migrations 001–004. See QA-0028 and ISSUE-0018.

Trong MVP, `rag` là login ứng dụng có quyền ghi thống nhất giữa Compose, CDK và migration. `rag_readonly` vẫn NOLOGIN/chỉ đọc. Bắt buộc FORCE RLS và `app.tenant_id` theo transaction; không BYPASSRLS. Credential RDS generated được dùng làm login ứng dụng trong MVP; tách bootstrap/runtime là hardening tương lai. I1 đồng bộ CDK và rà soát migrations 001–004.
