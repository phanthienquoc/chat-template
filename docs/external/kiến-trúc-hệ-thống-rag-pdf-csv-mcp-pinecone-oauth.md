# Kiến trúc Hệ thống RAG (PDF & CSV) + MCP + Pinecone + OAuth 2.1

Tài liệu này tổng hợp toàn bộ thiết kế từ mức **pipeline xử lý dữ liệu**, **cấu trúc source code**, **kiến trúc service**, **multi-tenant & ACL**, **blue-green re-index**, tích hợp **MCP (Model Context Protocol)**, **Pinecone**, **OAuth 2.1**, đến **các tiêu chuẩn production**.

---

## 1. Kiến trúc tổng thể (5 giai đoạn)

Hệ thống tách làm 2 đường xử lý dữ liệu ở khâu **Ingestion & Chunking** (PDF phi cấu trúc vs CSV dạng bảng), sau đó hợp nhất vào lõi **Embedding → Vector DB → Retrieve → Rerank → Generate** (kèm nhánh SQL/DuckDB cho câu hỏi tổng hợp trên CSV).

1. **Ingestion & Parsing:** Đọc file PDF/CSV, làm sạch và gắn metadata.
2. **Chunking / Serialization:** Chia nhỏ PDF theo ngữ cảnh; chuyển hàng/cột CSV thành văn bản có cấu trúc (hoặc nạp SQL/DuckDB cho câu hỏi tổng hợp).
3. **Embedding & Indexing:** Tạo vector cho từng chunk và lưu kèm metadata vào Pinecone (có thể bật Hybrid dense + sparse; yêu cầu index xem §6).
4. **Retrieval & Reranking:** Tìm top-k đoạn liên quan, pre-filter theo metadata ACL, post-check lại với nguồn ACL chuẩn, xếp hạng lại bằng Reranker.
5. **Generation & Grounding:** Ghép context + trích dẫn nguồn (`[file, page]` hoặc `[dataset, row_id]`) vào prompt, ép LLM trả lời đúng ngữ liệu.

---

## 2. Pipeline chi tiết cho PDF và CSV

### 2.1. Pipeline cho PDF

* **Bước P1 — Phân loại & Parsing:** PDF có text layer dùng layout parser giữ bảng; PDF scan/ảnh chạy OCR/VLM xuất Markdown. Gắn metadata: `source_file`, `page_number`, `section_title`, `doc_id`.
* **Bước P2 — Tiền xử lý:** Loại bỏ header/footer lặp lại, số trang nhiễu, ký tự lỗi encoding; giữ nguyên bảng dưới dạng Markdown/JSON.
* **Bước P3 — Chunking theo cấu trúc:** Kích thước \~400–800 tokens/chunk, overlap 10–15%. Không cắt đôi bảng hoặc mục đánh số; lưu `parent_id` nếu dùng parent-document retrieval.
* **Bước P4 — Embedding & Lưu trữ:** Nối thêm `section_title` đầu chunk khi embed, lưu vào Pinecone với ID chứa version (`{doc_id}#{doc_version_hash}#p{page}#c{idx}`); ghi danh sách chunk ID vào chunk manifest của `doc-service` (§9.1).
* **Bước P5 — Truy xuất & Trả lời:** Hybrid Search (dense + sparse; sparse vector do pipeline tự sinh bằng BM25 encoder hoặc model sparse, Pinecone không tự tính BM25) → Rerank top 20–30 xuống top 4–6 → ép trích dẫn `[file, trang]`.

### 2.2. Pipeline cho CSV

* **Bước C1 — Phân loại câu hỏi:**
  * *Semantic (tra cứu thực thể/mô tả):* Dùng Vector RAG.
  * *Analytical (tính tổng, trung bình, đếm, group by):* Route sang **Text-to-SQL / DuckDB / PostgreSQL** read-only.
* **Bước C2 — Chuẩn hóa schema:** Chuẩn hóa tên cột, định dạng ngày (`ISO-8601`), số, tiền tệ, xử lý `null`, giữ `row_id` / khóa chính làm metadata.
* **Bước C3 — Serialization:** Chuyển hàng thành `key: value` rõ nghĩa (hoặc gom theo `order_id` / `customer_id`).
* **Bước C4 — Indexing kết hợp:** Lưu vector của đoạn serialized vào Pinecone kèm metadata filter (`category`, `year`...) và nạp dữ liệu thô vào DuckDB/Postgres.
* **Bước C5 — Truy xuất & Trả lời:** Áp dụng metadata filter trước khi semantic search; với câu hỏi tổng hợp trên toàn file CSV, thực thi SQL qua lớp guardrails.

| Tiêu chí | PDF | CSV |
| :--- | :--- | :--- |
| **Đơn vị chunk** | Đoạn văn theo heading / bảng | 1 hàng (key-value) hoặc nhóm theo khóa |
| **Rủi ro lớn nhất** | Mất layout, bảng vỡ, thiếu số trang | Sai phép tính tổng hợp, nhiễu cột thừa |
| **Chiến lược tối ưu** | Layout parser + Hybrid + Citation | Metadata filter + Router sang SQL/Python |

---

## 3. Cấu trúc Source Code (`rag_project`)

```text
rag_project/
├── pyproject.toml
├── .env.example
├── configs/
│   ├── rag.yaml                  # Chunk size, top_k, rerank threshold, hybrid weight
│   └── schemas/
│       └── csv_sales.yaml          # Mapping cột, khóa chính, kiểu dữ liệu cho từng CSV
├── data/
│   ├── raw/{pdf,csv}/
│   ├── processed/                # JSON/Parquet sau parse & serialize
│   └── eval/golden_set.jsonl     # Bộ câu hỏi test + ground truth + citation kỳ vọng
├── src/rag/
│   ├── main.py                   # CLI / entrypoint (ingest, query, eval)
│   ├── config.py
│   ├── ingestion/                # base.py, pdf_parser.py, csv_loader.py
│   ├── chunking/                 # pdf_chunker.py, csv_serializer.py
│   ├── indexing/                 # embedder.py, vector_store.py (Pinecone), sql_store.py (DuckDB)
│   ├── retrieval/                # router.py, retriever.py, reranker.py
│   ├── generation/               # prompts.py, sql_agent.py, generator.py
│   └── evaluation/               # metrics.py, runner.py
├── api/                          # FastAPI service (ingest.py, query.py)
├── scripts/                      # ingest_pdf.py, ingest_csv.py, run_eval.py
└── tests/                        # test_pdf_chunker.py, test_csv_serializer.py, test_router.py
```

---

## 4. Kiến trúc Service dự án (`rag-platform`)

Tách **đường ghi bất đồng bộ** (ingest nặng, OCR, embed) khỏi **đường đọc đồng bộ** (query, rerank, SQL, LLM).

```text
rag-platform/
├── docker-compose.yml
├── deploy/
│   ├── k8s/                      # query-api, ingest-worker, eval-cronjob
│   └── observability/            # Dashboards, alert rules (latency, DLQ, cost)
├── services/
│   ├── query-api/                # FastAPI đọc đồng bộ (SSE streaming, router, LLM)
│   ├── ingest-worker/            # Worker bất đồng bộ (PDF/CSV + OCR + embed)
│   ├── doc-service/              # Upload, ACL + acl_version, version, chunk manifest, active_index, trạng thái job
│   └── mcp-server/               # Remote MCP Server (Streamable HTTP + OAuth 2.1)
├── packages/                     # Thư viện dùng chung
│   ├── rag-contracts/            # Schema event queue, API DTO, Chunk model
│   ├── rag-core/                 # Chunking, serialization, prompts, reranker
│   └── rag-clients/              # Pinecone adapter, object store, SQL guardrails
├── jobs/eval-runner/             # Chạy golden_set & gate chất lượng trước deploy
└── configs/
    ├── models/                   # Routing LLM, embedding, reranker theo tenant
    └── csv-schemas/              # Schema mapping cho từng bộ CSV
```

---

## 5. Multi-Tenant, Metadata ACL & Blue-Green Re-Index

### 5.1. Multi-Tenant (3 tầng cô lập)

* **Pooled (mặc định):** Dùng chung DB/Vector DB/Queue, cô lập bằng `tenant_id` (namespace Pinecone + RLS Postgres; DuckDB dùng file riêng theo tenant, xem §5.2).
* **Siloed / Dedicated:** Tách riêng index (hoặc project) Pinecone, bucket S3 hoặc worker pool cho khách hàng enterprise.
* **Nguyên tắc:** `tenant_id` luôn được trích xuất từ JWT/OIDC ở server; **không bao giờ** tin `tenant_id` gửi từ body client hay tham số MCP tool.

### 5.2. Metadata ACL

* **Metadata bắt buộc:** `tenant_id`, `doc_id`, `doc_version_hash`, `source_type`, `index_version`, `visibility` (`private` | `group` | `org_public`), `owner_id`, `allowed_users`, `allowed_groups`, `classification`.
* **Nguồn ACL chuẩn:** `doc-service` giữ ACL (doc → users/groups) và `acl_version` theo tenant; mỗi request server tự tra `groups` + `acl_version` của user từ đây (cache ≤ 30s), không lấy từ JWT.
* **Pre-filter bắt buộc:** Đưa điều kiện ACL vào Pinecone/BM25 **trước** khi lấy `top_k` (để `top_k` không bị rỗng vì chunk bị lọc sau).
* **Post-check bắt buộc:** Sau khi retrieve, kiểm tra lại từng `doc_id` với nguồn ACL chuẩn trước khi đưa vào prompt/kết quả — metadata Pinecone cập nhật eventually consistent nên có thể còn quyền cũ trong khoảng trễ.
* **Đổi quyền:** Cập nhật metadata ACL của mọi chunk theo `doc_id` (dùng chunk manifest §9.1) + tăng `acl_version` của tenant; ưu tiên `allowed_groups` hơn `allowed_users` vì filterable metadata giới hạn 40 KB/record.
* **ACL cho CSV SQL — Postgres:** RLS policy theo `current_setting('app.tenant_id')` (server `SET LOCAL` trong mỗi transaction), role read-only chỉ được `GRANT SELECT` trên view đã lọc `allowed_datasets` và masking cột PII; không grant bảng gốc.
* **ACL cho CSV SQL — DuckDB:** DuckDB không có RLS (docs bảo mật DuckDB không đề cập) và view không chặn được truy vấn thẳng bảng gốc → mỗi request mở một connection chỉ attach file/dataset user được phép, cột PII đã mask sẵn lúc ingest, cấu hình khóa theo §9.2.

### 5.3. Blue-Green Re-Index (Zero-Downtime)

Pinecone không có index alias có sẵn (docs Pinecone không đề cập) → dùng **con trỏ index ở tầng ứng dụng**: bản ghi `active_index` (vd `rag_chunks_v1` Blue / `rag_chunks_v2` Green, kèm `csv_analytics_vN`) lưu trong config store/DB của `doc-service`, mọi replica đọc lại theo TTL ngắn (vd 10s).

1. **Provision (Green):** Tạo index `v2` (Pinecone) / schema `csv_analytics_v2`.
2. **Dual-write:** Từ lúc bắt đầu backfill, `ingest-worker` ghi mọi thay đổi (upload/sửa/xóa/đổi ACL) vào cả `v1` và `v2`.
3. **Backfill theo lô:** Re-parse/re-serialize từ file gốc trên Object Storage (có thể tái sử dụng artifact OCR của PDF nếu chỉ đổi chunking/embedding).
4. **Catch-up delta:** Đối soát chunk manifest giữa `v1` và `v2`, xử lý phần lệch phát sinh trước khi dual-write bật.
5. **Shadow / Parity Gate:** So sánh trên `golden_set.jsonl` và shadow traffic (Recall@k, Faithfulness, latency, ACL).
6. **Cutover:** Đổi `active_index` từ `v1` → `v2`. Không atomic giữa các replica: trong khoảng TTL, replica cũ vẫn đọc `v1` — chấp nhận được vì dual-write giữ hai index đồng bộ.
7. **Soak & Cleanup:** Giữ dual-write và `v1` 24–72h để rollback bằng cách đổi con trỏ về `v1`, rồi tắt dual-write và xóa `v1`.

---

## 6. Tích hợp Pinecone (Vector Store)

* **Vai trò:** Managed serverless vector database thay cho Qdrant/pgvector tự host; lưu dense + sparse vector (hybrid) kèm metadata filter.
* **Multi-tenant & Blue-Green:** Dùng `namespace = tenant_id` kết hợp metadata ACL (§5.2) và con trỏ `active_index` (§5.3). Mỗi môi trường (stg/prod) dùng project/index riêng, không trộn môi trường vào namespace.
* **Hybrid:** Index sparse-dense kiểu cũ chỉ query được sparse-dense khi dùng metric `dotproduct` (Pinecone known limitations); chọn loại index và metric trước khi tạo, đổi sau phải re-index.
* **Consistency:** Ghi/cập nhật trên Pinecone là eventually consistent — dữ liệu mới hoặc ACL mới có độ trễ trước khi query thấy (lý do cần post-check ACL §5.2).
* **Lưu ý:** Pinecone **không thay thế** DuckDB/Postgres cho truy vấn tổng hợp CSV (`SUM`, `AVG`, `GROUP BY`).

```json
{
  "id": "doc123#a1b2c3#p04#c02",
  "values": [0.012, -0.045, 0.089],
  "metadata": {
    "tenant_id": "t_acme",
    "source_type": "pdf",
    "doc_id": "doc123",
    "doc_version_hash": "a1b2c3",
    "page_number": 4,
    "visibility": "group",
    "allowed_groups": ["finance", "audit"],
    "index_version": "v2"
  }
}
```

---

## 7. Tích hợp MCP (Model Context Protocol)

`mcp-server` (`services/mcp-server/`) là adapter mỏng nằm cạnh `query-api`, dùng **Streamable HTTP + OAuth 2.1**, gọi xuống chung `packages/rag-core` và `packages/rag-clients`.

* **Tools:**
  * `search_pdf_docs(query, doc_ids?, section?, top_k?)` — Hybrid search + rerank trên PDF, trả citation `[file, page, score]`.
  * `query_csv_semantic(query, dataset_id?, filters?, top_k?)` — Tìm ngữ nghĩa trên dòng CSV đã serialize.
  * `query_csv_sql(dataset_id, intent_or_sql)` — Truy vấn tổng hợp trên DuckDB/Postgres read-only; mọi SQL (do user hay LLM sinh) đều qua AST validator §9.2 và cơ chế ACL §5.2.
  * `list_accessible_sources(source_type?)` — Liệt kê PDF/CSV user có quyền đọc.
* **Resources:**
  * `rag://docs/{doc_id}/metadata`
  * `rag://docs/{doc_id}/page/{page_number}`
  * `rag://csv/{dataset_id}/schema`
* **Prompts:**
  * `analyze_with_citations`
  * `reconcile_pdf_vs_csv`

---

## 8. Xác thực & Ủy quyền với OAuth 2.1

* **User/MCP Client:** Dùng **Authorization Code + PKCE**, nhận Access Token JWT ngắn hạn (5–15 phút) + Refresh Token có rotation.
* **Backend/Worker/Eval:** Dùng **Client Credentials Flow** (machine-to-machine) với scope tối thiểu (`rag:ingest`, `rag:eval`).
* **Yêu cầu của MCP authorization spec (2025-06-18):**

| Yêu cầu | Bên thực hiện | Cách làm |
| :--- | :--- | :--- |
| Protected Resource Metadata (RFC 9728) | MCP server | Publish `/.well-known/oauth-protected-resource` trỏ tới authorization server; trả `401` kèm `WWW-Authenticate` chứa `resource_metadata` |
| Resource Indicators (RFC 8707) | MCP client | Gửi tham số `resource` = URL canonical của MCP server ở cả authorization và token request |
| Audience validation | MCP server | Từ chối token có `aud` khác URL canonical của chính server |
| Không token passthrough | MCP server | Không chuyển tiếp token của client xuống `query-api`/Pinecone/DB; gọi downstream bằng credential riêng của server (Client Credentials hoặc token exchange RFC 8693) kèm `TenantContext` đã xác thực |

* **JWT Claims → `TenantContext`:** Token chỉ mang định danh + quyền tĩnh; `groups` và `acl_version` server tự tra từ `doc-service` mỗi request (§5.2), để thu hồi quyền có hiệu lực không phải chờ token hết hạn.

```json
{
  "iss": "https://auth.example",
  "sub": "user_8821",
  "tenant_id": "t_acme",
  "scope": "rag:read pdf:search csv:sql",
  "aud": "https://rag-mcp.internal.example",
  "exp": 1766309700
}
```

* Luôn kiểm tra chữ ký qua JWKS và `iss`, `aud`, `exp`, `scope`; **không** dùng chung 1 static API key cho nhiều user trên MCP server.

---

## 9. Các thành phần Production bắt buộc

### 9.1. State Machine & Idempotency cho Ingest

| Luồng | Trạng thái |
| :--- | :--- |
| Ingest | `UPLOADED` → `QUEUED` → `PARSING` → `CHUNKING` → `EMBEDDING` → `INDEXED` |
| Lỗi tạm thời | bước lỗi → `RETRY_SCHEDULED` (exponential backoff + jitter, tối đa N lần) → quay lại `QUEUED` |
| Hết lượt retry / lỗi vĩnh viễn | → `FAILED` + message chuyển vào DLQ để điều tra và replay thủ công |
| Version mới | index xong version mới → xóa chunk ID của version cũ theo chunk manifest → `INDEXED` |
| Xóa tài liệu | `DELETING` (cascade: Pinecone theo chunk manifest + DuckDB/Postgres + Object Storage + tăng `acl_version` để vô hiệu cache) → `DELETED`; lỗi giữa chừng thì retry như ingest |

**Chunk manifest:** `doc-service` lưu `(tenant_id, doc_id, doc_version_hash, index_version) → [chunk_id]`; dùng cho xóa version cũ, cascade delete, cập nhật metadata ACL, đối soát blue-green — không phụ thuộc tính năng list/delete-by-filter của Pinecone.

```json
{
  "event_id": "evt_9a8b7c",
  "idempotency_key": "t_acme:doc_42:sha256_abc:v3",
  "tenant_id": "t_acme",
  "doc_id": "doc_42",
  "source_type": "csv",
  "s3_uri": "s3://rag-raw/t_acme/csv/sales_2026_12.csv",
  "schema_version": "v2",
  "acl_version": 12,
  "attempt": 1
}
```

### 9.2. Guardrails cho MCP & CSV SQL

* **SQL AST allowlist (không dùng blocklist chuỗi):** Parse SQL thành AST; chỉ chấp nhận đúng 1 statement `SELECT` (cho phép `WITH` nhưng không CTE nào chứa `INSERT`/`UPDATE`/`DELETE`); bảng/view chỉ trong danh sách dataset được phép; hàm chỉ trong allowlist (loại các table function đọc file/URL như `read_csv`, `read_parquet`); chặn mọi lệnh khác (`ATTACH`, `COPY`, `INSTALL`, `LOAD`, `SET`, `PRAGMA`, DDL/DML). Ép `LIMIT` (vd ≤ 200 dòng), masking cột PII.
* **Postgres:** role read-only, `default_transaction_read_only = on`, `statement_timeout` 3–5s.
* **DuckDB (theo docs Securing DuckDB):** mỗi connection theo thứ tự: set `allowed_paths` = đúng các file dataset user được phép → `enable_external_access = false` → `lock_configuration = true` → server `ATTACH` các file đó (user không được gửi `ATTACH`); timeout 3–5s thực hiện ở tầng ứng dụng (interrupt connection).
* **Chống Prompt Injection:** Bọc dữ liệu PDF/CSV trả về trong thẻ `untrusted_data`; giới hạn `max_chars` mỗi payload trả về cho MCP Host.

### 9.3. Cache & Invalidation

* **Key format:** `rag:v1:{tenant_id}:{principal_hash}:{acl_version}:{active_index}:{embedding_model}:{source_type}:{query_hash}`.
* `principal_hash` = hash của `user_id` + danh sách `groups` đã sort → user khác quyền không bao giờ dùng chung kết quả cache.
* `acl_version` lấy từ `doc-service` lúc request (không từ JWT); tăng khi đổi quyền hoặc xóa tài liệu → key cũ không còn được trúng. `active_index` đổi khi cutover blue-green.
* Cache chỉ lưu kết quả đã qua post-check ACL (§5.2); TTL ngắn (vd ≤ 5 phút).

### 9.4. Observability, Audit Log & Quota

* Trace end-to-end (`request_id`/`trace_id`) xuyên suốt OAuth → MCP → Pinecone/SQL → LLM.
* Audit log lưu `tenant_id`, `user_id`, `tool_name`, `doc_ids[]`, `sql_fingerprint`, `status`.
* Quota RPM/TPM và trần số trang OCR/tháng theo từng `tenant_id`.

### 9.5. Evaluation Gate (CI/CD)

* **`golden_set.jsonl`:** Chặn release nếu `Recall@k`, `Faithfulness` hoặc `Citation accuracy` tụt so với baseline.
* **Cross-tenant leak test:** Bắt buộc **0 vụ rò rỉ**.
* **ACL revoke test:** Sau khi thu hồi quyền, mọi request sau tối đa TTL cache ACL (30s, §5.2), kể cả với access token còn hạn, không còn trả chunk/citation của tài liệu đó — kiểm cả đường cache và khoảng trễ metadata Pinecone (nhờ `acl_version` + post-check §5.2).
* **Cache isolation test:** Hai user cùng tenant khác `groups` hỏi cùng câu → kết quả khác nhau theo quyền.

### 9.6. API Streaming (SSE) & MCP Output

* `POST /v1/query` trả `text/event-stream` gồm các event: `status`, `citations`, `delta`, `done`.
* Chuẩn output MCP tool:

```json
{
  "index_version": "v2",
  "truncated": false,
  "items": [
    {
      "citation": { "doc_id": "doc_12", "file": "policy.pdf", "page": 7 },
      "score": 0.84,
      "content": "..."
    }
  ]
}
```