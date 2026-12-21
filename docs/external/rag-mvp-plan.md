# Plan MVP — RAG Platform (PDF & CSV + MCP + Pinecone + OAuth 2.1)

> Task: [TICKET-XXX] · Thiết kế gốc: [kiến-trúc-hệ-thống-rag-pdf-csv-mcp-pinecone-oauth.md](kiến-trúc-hệ-thống-rag-pdf-csv-mcp-pinecone-oauth.md) · Chi phí: [rag-mvp-cost-estimate.md](rag-mvp-cost-estimate.md) · Sơ đồ: [diagrams/](diagrams/) · Ngày lập: 2026-12-21 · Trạng thái: **đang triển khai**
> Phạm vi: **dev → stg**. Production do user quyết định, không nằm trong plan. Agent không chạy lệnh CDK nào chạm tài khoản AWS (bootstrap, deploy, diff, destroy), `helm install` lên cluster thật, `docker push` hay `aws` CLI — agent dừng ở `cdk synth` + test CDK assertions + `helm template`; user tự bootstrap/deploy lên stg.

## 0. Spec đã chốt

| Mục | Giá trị | Nguồn |
| :--- | :--- | :--- |
| Hạ tầng stg | AWS EKS (đúng §4 thiết kế gốc) | user chọn |
| Quy mô ước tính | Nhỏ: 5 tenant · ~100 user · ~20k trang PDF + ~1M dòng CSV · ~2k query/ngày | user chọn |
| LLM / Embedding / Rerank | Viết interface + provider cho cả 3 phương án; chọn bằng `.env` (§6) | user chọn |
| Vị trí plan, cost, drawio | `docs/external/` | user chọn |
| Repo code | `phanthienquoc/chat-template`; repo root là project root `rag-platform/` theo cây §5 | user chọn repo ngày 2026-12-21 |
| Production | Ngoài phạm vi | user |

### Quyết định tự đưa ra (không có trong spec) — cần duyệt

| Quyết định | Phương án chọn | Phương án khác | Trade-off |
| :--- | :--- | :--- | :--- |
| Môi trường dev | `docker-compose` local: Postgres, Redis, MinIO (S3 API), ElasticMQ (SQS API); Pinecone Starter; provider thật hoặc stub | dev chạy trên EKS riêng | Local: $0 AWS, chạy offline được với stub · Nhược: không thử IAM/IRSA thật — chuyển sang stg mới thấy |
| Pinecone dev | Starter (free) | Standard | Starter chỉ có `us-east-1` (pinecone.io/pricing) → dữ liệu dev phải là dữ liệu tổng hợp |
| CSV SQL trong MVP | Chỉ Postgres (RLS có sẵn) | Postgres + DuckDB | Bỏ DuckDB giảm 1 đường ACL phải tự dựng (§5.2 thiết kế gốc) · Nhược: truy vấn phân tích file lớn chậm hơn DuckDB — chưa đo |
| Redis ở stg | Pod Redis trong EKS | ElastiCache | Không phát sinh resource tính tiền mới · Nhược: không HA, mất cache khi pod restart (cache chỉ là tối ưu, mất không sai dữ liệu) |
| Authorization server | Amazon Cognito + spike xác minh RFC 8707/9728 (task 0.3) | Keycloak tự host trên EKS | Cognito free ≤ 10k MAU (aws.amazon.com/cognito/pricing) · Hỗ trợ tham số `resource` (RFC 8707) **chưa xác minh** → spike fail thì đổi sang Keycloak |
| OCR | Amazon Textract sau port `OcrProvider` | VLM qua LLM provider | Textract tính theo trang, ổn định với bảng · Đổi được nhờ port |
| IaC | AWS CDK v2 (TypeScript) trong `infra/` cho mọi resource AWS + add-on EKS (chi tiết §2.5); Helm chart cho 4 service (user cài bằng `helm`) | Terraform · CDK Python | Theo convention CDK TypeScript user đang dùng (`finchat/infra`) · test bằng `aws-cdk-lib/assertions` · Nhược: thêm toolchain Node trong repo Python; construct EKS của CDK tạo thêm Lambda kubectl handler (chọn module ở spike 0.5) |
| Blue-green re-index | MVP chỉ lưu `active_index` + `index_version` trong DB, đọc qua con trỏ; tooling backfill/cutover để sau | Làm đủ 7 bước §5.3 | Giữ chỗ cho đổi embedding model sau này mà không làm thêm 4 bước chưa cần |
| Scale ingest-worker | Số replica cố định (1 ở stg) | KEDA scale theo độ dài SQS | Ít thành phần · Nhược: backlog ingest lớn phải tự tăng replica |
| Ngôn ngữ & khung | Python 3.12 · FastAPI · `uv` workspace · SDK `mcp` chính thức (Streamable HTTP) · `sqlglot` cho AST SQL | — | Bám §3/§4 thiết kế gốc (FastAPI, Python) |

## 1. Yếu tố cần để implement

### 1.1 Việc phải làm ở từng hệ thống

| Hạng mục | RAG Platform (EKS: query-api, doc-service, ingest-worker, mcp-server) | AWS managed (RDS, S3, SQS, Cognito, Textract, Bedrock, Secrets) | Pinecone | LLM / Embedding / Rerank ngoài AWS (Anthropic, OpenAI, Cohere) | MCP Host (Claude Desktop/Code, IDE…) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cấu hình / khai báo** | `.env` + Helm values theo stage · chọn provider qua env | CDK stack theo concern (§2.5) · IAM role per service (IRSA) | Tạo project dev + stg · index (dimension theo embedding model) | Tạo API key theo provider được chọn | Khai báo URL MCP server |
| **Giao diện** | REST + SSE (`/v1/query`) · MCP Streamable HTTP · upload presigned URL | — | — | — | UI chat của host |
| **Xử lý / logic** | Router · retrieval + pre-filter + post-check · rerank · generate · text-to-SQL + AST guard · ingest pipeline PDF/CSV · state machine | Textract OCR · Bedrock invoke (khi chọn) | Hybrid query theo namespace + filter | Inference | Gọi tool, hiển thị citation |
| **Dữ liệu** | Schema Postgres: documents, versions, chunk manifest, ACL, `acl_version`, `active_index`, datasets CSV · RLS | RDS Postgres · S3 raw/processed · SQS + DLQ | Record schema §6 thiết kế gốc | — | — |
| **Auth** | Verify JWT qua JWKS · PRM endpoint · không passthrough token · Client Credentials nội bộ | Cognito user pool, app client (PKCE), resource server + scope | API key trong Secrets Manager | API key trong Secrets Manager | OAuth 2.1 Auth Code + PKCE + `resource` |
| **Vận hành** | Healthcheck · OTel trace · audit log · quota · DLQ replay | CloudWatch logs/alarm · lifecycle S3 | Theo dõi RU/WU | Theo dõi token usage | — |

**Blocker (phải có trước khi bắt đầu):** quyết định repo code · tài khoản Pinecone · API key của ít nhất 1 bộ provider (hoặc dùng stub) · AWS account stg (chỉ chặn Phase 4).
**Ai chuẩn bị:** agent làm toàn bộ code, CDK, Helm, test · user cấp tài khoản/API key, tạo secret value, bootstrap + deploy CDK (§7) và `helm upgrade` lên stg.

### 1.2 Tài khoản, credential, hạ tầng, công cụ, dữ liệu, verify

| Nhóm | Nội dung |
| :--- | :--- |
| **Tài khoản & quyền** | AWS account stg (quyền tạo VPC/EKS/RDS/IAM — user giữ) · Pinecone org (Starter cho dev, Standard cho stg) · Anthropic / OpenAI / Cohere account tuỳ preset · Bedrock: bật model access cho Claude, Titan Embeddings V2, Cohere Rerank 3.5 trong region stg (**chưa xác minh** các model này có ở `ap-southeast-1`) |
| **Credential & config** | Secrets Manager (stg) / `.env` git-ignored (dev): `PINECONE_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `COHERE_API_KEY`, DB password · IaC tạo vỏ secret rỗng, user nạp giá trị sau khi deploy stack `RagData` · danh sách env đầy đủ ở §6 |
| **Hạ tầng phải dựng (stg)** | VPC 2 AZ (public + private subnet, 1 NAT) · EKS + managed node group · AWS Load Balancer Controller + ALB · RDS Postgres single-AZ · S3 `raw`/`processed` · SQS ingest + DLQ · Cognito · ECR 4 repo · Secrets Manager · CloudWatch log group · Route 53 + ACM (domain do user cung cấp) |
| **Dependency & công cụ** | Python 3.12, `uv`, FastAPI, `mcp` SDK, `pinecone` SDK, `boto3`, `sqlglot`, `psycopg`, `redis`, `pytest`, `moto` (mock AWS), `respx` (mock HTTP) · Docker + docker-compose · Node 22 + `aws-cdk` CLI v2 + `aws-cdk-lib` (TypeScript, `vitest` cho CDK assertions) · Helm 3 · kubectl |
| **Dữ liệu & schema** | Migration Postgres (Alembic) · Pinecone index per stage · bộ PDF/CSV tổng hợp cho test (không dùng dữ liệu thật ở dev vì Pinecone Starter ở `us-east-1`) · `data/eval/golden_set.jsonl` ≥ 30 câu có citation kỳ vọng |
| **Cách verify** | Dev: `docker compose up` + `make smoke` (upload → ingest → query có citation) · Unit/contract: `uv run pytest` · IaC: `cd infra && npm test && npx cdk synth -c stage=stg`, `helm template` · stg: user apply rồi chạy `make smoke STAGE=stg` + MCP Inspector kết nối OAuth |

## 2. Feature → task → phase (chưa estimate)

### 2.1 Interface chốt trước (mở khoá cho dev và QC)

| ID | Interface | Vị trí | Dùng bởi |
| :--- | :--- | :--- | :--- |
| I1 | Port Python (`Protocol`): `LlmProvider`, `EmbeddingProvider`, `RerankProvider`, `OcrProvider`, `VectorStore`, `SqlStore`, `ObjectStore`, `JobQueue`, `Cache`, `AclResolver` | `packages/rag-contracts/rag_contracts/ports/` | mọi service + adapter |
| I2 | OpenAPI `doc-service` + `query-api` (DTO, mã lỗi, SSE event `status`/`citations`/`delta`/`done`) | `packages/rag-contracts/openapi/` | services, mcp-server, QC |
| I3 | Event `IngestJob` (§9.1 thiết kế gốc) + state enum | `rag_contracts/events.py` | doc-service, ingest-worker |
| I4 | Schema Postgres (bảng + RLS policy) | `packages/rag-contracts/migrations/` | doc-service, ingest-worker, query-api |
| I5 | Pinecone record: ID `{doc_id}#{doc_version_hash}#p{page}#c{idx}` + metadata §5.2/§6 | `rag_contracts/vector_record.py` | ingest-worker, query-api |
| I6 | MCP tool/resource/prompt schema + output chuẩn §9.6 | `rag_contracts/mcp.py` | mcp-server, QC |
| I7 | `TenantContext` + claims JWT §8 + scope | `rag_contracts/auth.py` | mọi service |
| I8 | Tên biến môi trường §6 | `.env.example` + `rag_contracts/settings.py` | mọi service, Helm, CDK |

Đổi interface sau khi chốt = đổi hợp đồng: master báo agent bị ảnh hưởng và user, không sửa lặng lẽ.

### 2.2 Feature

**F0 Contracts & khung repo — MVP · phụ thuộc: không** · sở hữu I1–I8 · điểm va chạm: mọi package import `rag-contracts` → chỉ master sửa, versioned.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 0.1 | Khung `uv` workspace, lint (ruff), typecheck (mypy strict), pytest, docker-compose dev | Platform | — | — (trước tiên) |
| 0.2 | Chốt I1–I8 + stub in-memory cho từng port | Platform | 0.1 | — (trước tiên) |
| 0.3 | Spike: Cognito có nhận tham số `resource` (RFC 8707) và gắn vào `aud` không; quyết định Cognito/Keycloak | AWS | — | ✅ với 0.1 |
| 0.4 | Spike: model Claude / Titan Embed V2 / Cohere Rerank 3.5 có trên Bedrock ở region stg | AWS | — | ✅ với 0.1 |
| 0.5 | Spike: chọn construct EKS cho CDK (`aws-cdk-lib/aws-eks` + kubectl layer khớp phiên bản EKS, hoặc module EKS v2 của CDK) — trạng thái stable/alpha **chưa xác minh** | AWS | — | ✅ với 0.1 |

**F1 Auth & TenantContext — MVP · phụ thuộc: F0** · sở hữu: `rag-core/auth` · va chạm: mọi service gọi middleware → giữ chữ ký I7.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 1.1 | Middleware verify JWT (JWKS cache, `iss`/`aud`/`exp`/`scope`) → `TenantContext` | Platform | 0.2 | ✅ |
| 1.2 | `AclResolver` tra `groups` + `acl_version` từ doc-service (cache ≤ 30s) | Platform | 0.2 | ✅ |
| 1.3 | Client Credentials cho gọi nội bộ mcp-server → query-api | Platform + Cognito | 0.3 | ✅ |

**F2 Tài liệu & ACL (doc-service) — MVP · phụ thuộc: F0** · sở hữu: `services/doc-service`, bảng documents/versions/manifest/acl · va chạm: schema I4 dùng chung với worker → chỉ thêm cột, không đổi cột.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 2.1 | Upload presigned URL + đăng ký document/version + phát `IngestJob` | Platform + S3/SQS | 0.2 | ✅ |
| 2.2 | API ACL (share user/group, visibility) + tăng `acl_version` + cập nhật metadata chunk theo manifest | Platform + Pinecone | 0.2 | ✅ |
| 2.3 | API trạng thái job + `list_accessible_sources` | Platform | 0.2 | ✅ |
| 2.4 | Xoá tài liệu: `DELETING` → cascade (Pinecone theo manifest, Postgres, S3) → `DELETED` | Platform + Pinecone + S3 | 2.1 | ✅ với 2.2 |

**F3 Ingest PDF — MVP · phụ thuộc: F0 (F2 qua stub I3)** · sở hữu: `services/ingest-worker/pdf`, `rag_core/chunking/pdf`.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 3.1 | Consumer SQS + state machine + idempotency key + retry/DLQ | Platform + SQS | 0.2 | ✅ |
| 3.2 | Parser text-layer + OCR (`OcrProvider` Textract) → Markdown + metadata trang | Platform + Textract | 0.2 | ✅ |
| 3.3 | Chunker theo cấu trúc (400–800 token, overlap 10–15%, không cắt bảng) | Platform | 0.2 | ✅ |
| 3.4 | Embed dense + sparse, upsert Pinecone, ghi chunk manifest, xoá chunk version cũ | Platform + Pinecone | 3.3, F8 (stub) | ✅ |

**F4 Ingest CSV — MVP · phụ thuộc: F0** · sở hữu: `services/ingest-worker/csv`, `rag_core/chunking/csv` · va chạm: consumer chung 3.1 → F4 chỉ đăng ký handler theo `source_type`.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 4.1 | Chuẩn hoá schema theo `configs/csv-schemas/*.yaml` | Platform | 0.2 | ✅ |
| 4.2 | Serialize hàng `key: value` + embed + upsert | Platform + Pinecone | 4.1, F8 (stub) | ✅ |
| 4.3 | Nạp bảng Postgres theo tenant/dataset + view masking PII + RLS | Platform + RDS | 4.1 | ✅ với 4.2 |

**F5 Query (RAG) — MVP · phụ thuộc: F0, F1** · sở hữu: `services/query-api`, `rag_core/retrieval`, `rag_core/prompts`.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 5.1 | Router semantic vs analytical | Platform + LLM | 0.2 | ✅ |
| 5.2 | Retriever hybrid + pre-filter ACL + post-check `AclResolver` | Platform + Pinecone | 1.2 (stub) | ✅ |
| 5.3 | Rerank + prompt có `untrusted_data` + generate + citation | Platform + LLM/Rerank | 5.2 | ✅ với 5.4 |
| 5.4 | SSE `/v1/query` + cache key §9.3 (`principal_hash`, `acl_version`, `active_index`) | Platform + Redis | 0.2 | ✅ với 5.3 |

**F6 CSV SQL — MVP · phụ thuộc: F0, F4 (schema)** · sở hữu: `rag_core/sql`, `rag_clients/sql_store`.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 6.1 | Text-to-SQL (LLM) theo schema dataset | Platform + LLM | 0.2 | ✅ |
| 6.2 | AST guard `sqlglot` (1 `SELECT`, allowlist bảng/hàm, ép `LIMIT`) | Platform | 0.2 | ✅ |
| 6.3 | Thực thi: role read-only, `SET LOCAL app.tenant_id`, `statement_timeout` | Platform + RDS | 4.3 | ✅ với 6.1 |

**F7 MCP server — MVP · phụ thuộc: F0, F1 (stub query-api theo I2)** · sở hữu: `services/mcp-server`.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 7.1 | Streamable HTTP + PRM `/.well-known/oauth-protected-resource` + `401` `WWW-Authenticate` | Platform | 1.1 | ✅ |
| 7.2 | 4 tool + 3 resource + 2 prompt (§7), output §9.6, `max_chars` | Platform | 0.2 | ✅ |
| 7.3 | Gọi query-api/doc-service bằng credential của server (không passthrough) | Platform + Cognito | 1.3 | ✅ |

**F8 Provider adapter — MVP · phụ thuộc: F0** · sở hữu: `packages/rag-clients/rag_clients/providers/` · va chạm: không (mỗi adapter 1 file, cùng port I1).

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 8.1 | Preset A: Bedrock — Claude (Converse), Titan Embeddings V2, Cohere Rerank 3.5 | AWS Bedrock | 0.2, 0.4 | ✅ |
| 8.2 | Preset B: Anthropic API (LLM) + Pinecone Inference (embed + rerank) | Anthropic + Pinecone | 0.2 | ✅ |
| 8.3 | Preset C: OpenAI (LLM + embed) + Cohere (rerank) | OpenAI + Cohere | 0.2 | ✅ |
| 8.4 | Factory chọn adapter theo env + validate `EMBEDDING_DIMENSION` khớp index | Platform | 0.2 | ✅ |
| 8.5 | Map lỗi chung: 429 → `PROVIDER_RATE_LIMITED`, 5xx/timeout → `PROVIDER_UNAVAILABLE`, safety block → `CONTENT_BLOCKED` | Platform | 0.2 | ✅ |

**F9 Infra stg + CI — MVP · phụ thuộc: F0 (I8)** · sở hữu: `infra/` (CDK app, chi tiết §2.5), `deploy/helm`, `.github/workflows`.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 9.1 | CDK `RagNetwork` (VPC, NAT) + `RagCluster` (EKS, node group, LB controller, CSI driver, IRSA) | AWS | 0.2, 0.5 | ✅ |
| 9.2 | CDK `RagData`: RDS, S3 (+ lifecycle), SQS + DLQ, ECR, Secrets (vỏ rỗng), Cognito | AWS | 0.3 | ✅ với 9.1 |
| 9.3 | Helm chart 4 service + Redis + CronJob eval, values `stg` | Platform | 0.2 | ✅ |
| 9.4 | CI: lint/typecheck/test/build image, `npm test` + `cdk synth -c stage=stg` trong `infra/`, `helm template`; job deploy stg chỉ chạy thủ công (`workflow_dispatch`) | CI | 0.1 | ✅ |
| 9.5 | CDK assertions theo bảng kiểm §2.5 | AWS | 9.1, 9.2 | ✅ |
| 9.6 | CDK `RagObservability`: log group (retention), alarm DLQ > 0 / 5xx / p95 latency | AWS | 9.2 | ✅ |

**F10 Chất lượng & bảo mật — MVP · phụ thuộc: interface F0 (chạy song song dev)** · sở hữu: `tests/contract`, `tests/e2e`, `jobs/eval-runner`, `data/eval`.

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 10.1 | Contract test theo I2/I3/I6 | Platform | 0.2 | ✅ |
| 10.2 | Cross-tenant leak · ACL revoke ≤ 30s · cache isolation · SQL injection/AST bypass | Platform | 0.2 | ✅ |
| 10.3 | Golden set + eval-runner (Recall@k, Faithfulness, Citation accuracy) + gate CI | Platform + LLM | 0.2 | ✅ |

**F11 Vận hành — MVP · phụ thuộc: F0** · sở hữu: `rag_core/observability` (alarm nằm ở CDK 9.6).

| # | Task | Hệ thống | Phụ thuộc | Song song? |
| :--- | :--- | :--- | :--- | :--- |
| 11.1 | OTel trace `request_id` xuyên service + audit log §9.4 | Platform | 0.2 | ✅ |
| 11.2 | Quota RPM/TPM + trần trang OCR theo tenant | Platform + Redis | 0.2 | ✅ |
| 11.3 | Metric token/chi phí provider theo tenant đẩy lên CloudWatch (alarm ở 9.6) | AWS CloudWatch | 9.6 | ✅ |

**Để sau MVP:** tooling blue-green đủ 7 bước · DuckDB · tenant siloed · KEDA autoscale · ElastiCache · multi-AZ RDS.

### 2.3 Phân công agent (theo ranh giới thư mục)

Master agent giữ F0, điều phối, spawn verifier sau mỗi lô; agent con và verifier không hỏi user, gửi thắc mắc về master.

| Agent | Feature | Được ghi | Cấm ghi |
| :--- | :--- | :--- | :--- |
| master | F0, F1 | `packages/rag-contracts/`, `packages/rag-core/rag_core/auth/`, root (`pyproject.toml`, `docker-compose.yml`, `.env.example`, `Makefile`) | — |
| doc-agent | F2 | `services/doc-service/` | mọi chỗ khác |
| ingest-agent | F3, F4 | `services/ingest-worker/`, `packages/rag-core/rag_core/chunking/` | `rag_contracts`, root |
| query-agent | F5, F6 | `services/query-api/`, `packages/rag-core/rag_core/{retrieval,prompts,sql}/`, `packages/rag-clients/rag_clients/sql_store/` | `rag_contracts`, root |
| mcp-agent | F7 | `services/mcp-server/` | mọi chỗ khác |
| provider-agent | F8 | `packages/rag-clients/rag_clients/providers/`, `packages/rag-clients/rag_clients/{vector_store,object_store,queue,cache}/` | `rag_contracts`, root |
| infra-agent | F9 | `infra/`, `deploy/helm/`, `.github/` | code Python |
| qc-agent | F10 | `tests/`, `jobs/eval-runner/`, `data/eval/` | code sản phẩm |
| verifier | — | không ghi; chạy lệnh §2.6, trả PASS/FAIL kèm `file:line` + output | mọi file |

Ràng buộc chung cho mọi agent: không comment trong code (chỉ 1 docblock đầu file) · import đầu file, không FQN inline · đặt tên theo vai trò, không tên môi trường/vendor trong định danh (adapter đặt tên theo vai trò + thư mục provider) · config là pure function `(env) -> Settings` · không dead code · verify bằng lệnh thật trước khi báo xong.

### 2.4 Phase (mỗi phase verify được)

**Phase 0 — Chốt interface** (F0)

| Hệ thống | Test được gì | Cách verify |
| :--- | :--- | :--- |
| Platform | Stub in-memory của mọi port chạy được, contract test I2/I3/I6 xanh | `uv run pytest packages/rag-contracts tests/contract` |
| AWS | Kết luận spike 0.3, 0.4 ghi vào plan | Báo cáo spike |
| Pinecone / Provider / MCP Host | — | — |

**Phase 1 — Thông đường (dev local)** (F1, F2.1, F3.1, F5.4 tối thiểu, F7.1, F8.4 + stub)

| Hệ thống | Test được gì | Cách verify |
| :--- | :--- | :--- |
| Platform | Upload → SQS → worker → upsert → query trả 1 chunk có citation qua SSE, có JWT | `docker compose up -d && make smoke` |
| AWS (MinIO/ElasticMQ thay thế) | Presigned PUT, message qua queue + DLQ | `make smoke` log state `INDEXED` |
| Pinecone | Upsert + query trong namespace tenant (Starter) | `make smoke` |
| Provider | — (stub) | — |
| MCP Host | MCP Inspector nhận `401` + PRM, gọi `search_pdf_docs` với token dev | MCP Inspector |

**Phase 2 — Nghiệp vụ** (F2–F8 còn lại, song song theo §2.3)

| Hệ thống | Test được gì | Cách verify |
| :--- | :--- | :--- |
| Platform | PDF có bảng, PDF scan, CSV semantic, CSV SQL, ACL share/revoke, xoá cascade | `uv run pytest` + `make smoke-all` |
| AWS | Textract OCR (tài khoản dev của user, dữ liệu tổng hợp) · Bedrock preset A | `make smoke PROVIDER_PRESET=bedrock` |
| Pinecone | Hybrid + filter ACL + Pinecone Inference preset B | `make smoke PROVIDER_PRESET=anthropic` |
| Provider | 3 preset trả lời có citation | `make smoke PROVIDER_PRESET=openai` |
| MCP Host | 4 tool, 3 resource, 2 prompt | MCP Inspector |

**Phase 3 — Cứng hoá** (F10, F11)

| Hệ thống | Test được gì | Cách verify |
| :--- | :--- | :--- |
| Platform | 0 leak cross-tenant · revoke ≤ 30s · cache isolation · AST bypass bị chặn · eval gate ≥ baseline | `uv run pytest tests/e2e` + `uv run python -m eval_runner` |
| AWS / Pinecone / Provider | Map lỗi 429/5xx/timeout đúng mã | test mock (`respx`, `moto`) |
| MCP Host | Token sai `aud` bị từ chối | `tests/e2e/test_mcp_auth.py` |

**Phase 4 — stg** (F9; code IaC viết song song từ Phase 0, apply sau Phase 3)

| Hệ thống | Test được gì | Cách verify |
| :--- | :--- | :--- |
| Platform | 4 service healthy trên EKS, smoke stg xanh | user: deploy CDK + `helm upgrade --install` (§7); rồi `make smoke STAGE=stg` |
| AWS | IRSA đúng quyền tối thiểu, DLQ alarm, lifecycle S3 | `npm test` + `cdk synth` trong `infra/` (agent) · console/alarm test (user) |
| Pinecone | Project stg (Standard) | `make smoke STAGE=stg` |
| Provider | Preset chọn cho stg | `make smoke STAGE=stg` |
| MCP Host | OAuth thật với Cognito (Auth Code + PKCE + `resource`) | MCP Inspector trỏ URL stg |

### 2.5 Plan CDK (`infra/`)

**Stack** — tên `Rag<Concern>-<stage>`, `stage` lấy từ `-c stage=stg` (context ghi đè `infra/.env`):

| Stack | Resource | Phụ thuộc | Output dùng bởi |
| :--- | :--- | :--- | :--- |
| `RagNetwork-<stage>` | VPC 2 AZ (public + private subnet), 1 NAT Gateway, VPC endpoint gateway S3 | — | `RagData`, `RagCluster` |
| `RagData-<stage>` | RDS PostgreSQL db.t4g.small single-AZ (deletion protection, `RETAIN`, secret DB do RDS sinh) · S3 `raw`/`processed` (private, SSE-S3, lifecycle, `RETAIN`) · SQS ingest + DLQ (`maxReceiveCount` 3) · ECR 4 repo (lifecycle giữ N image) · Secrets Manager vỏ rỗng cho Pinecone/Anthropic/OpenAI/Cohere · Cognito user pool + resource server (scope `rag:read`, `pdf:search`, `csv:sql`, `rag:ingest`, `rag:eval`) + app client PKCE + app client client-credentials | `RagNetwork` | `RagCluster`, `RagObservability` |
| `RagCluster-<stage>` | EKS cluster + managed node group 2 × t3.large · add-on AWS Load Balancer Controller, Secrets Store CSI driver + AWS provider · 4 service account IRSA, mỗi cái chỉ được grant đúng resource nó dùng | `RagNetwork`, `RagData` | Helm values (role ARN, URL queue, bucket) qua `CfnOutput` |
| `RagObservability-<stage>` | Log group (retention theo stage) · alarm DLQ > 0, ALB 5xx, p95 latency, metric token provider | `RagData`, `RagCluster` | — |

**Grant IRSA theo service:**

| Service account | Được phép |
| :--- | :--- |
| `doc-service` | S3 `PutObject` presign + `GetObject`/`DeleteObject` trên prefix tenant · SQS `SendMessage` ingest · đọc secret DB, Pinecone |
| `ingest-worker` | SQS `ReceiveMessage`/`DeleteMessage`/`ChangeMessageVisibility` · S3 `GetObject` raw, `PutObject` processed · Textract · đọc secret DB, Pinecone, provider đang chọn · Bedrock invoke chỉ khi `EMBEDDING_PROVIDER=bedrock` |
| `query-api` | đọc secret DB, Pinecone, provider đang chọn · Bedrock invoke chỉ khi preset A |
| `mcp-server` | đọc secret client-credentials của chính nó |

**Config:** `lib/config/stage-option.ts` là pure function `(env, context) -> StageOption` (CIDR, instance type, số node, retention, provider preset, domain); `infra/.env.example` commit, `infra/.env` git-ignored; không hardcode account id.

**Bảng kiểm CDK assertions (task 9.5):**

| Check | Pass khi |
| :--- | :--- |
| IAM | Không `Resource: *` ngoài các action AWS yêu cầu wildcard; grant Bedrock chỉ xuất hiện khi preset A |
| Secret | Template không có `SecretString`; số secret đúng theo preset |
| Dữ liệu | RDS + S3 có `DeletionPolicy: Retain`, RDS `DeletionProtection: true`, S3 chặn public access |
| Queue | SQS ingest có `RedrivePolicy` trỏ DLQ |
| Alarm | Có alarm DLQ, 5xx, latency |
| Stage | Synth pass với `-c stage=stg` cho cả 3 preset provider |

**Agent chỉ chạy:** `npm run lint`, `npm test`, `npx cdk synth -c stage=stg` trong `infra/`. Bootstrap/deploy/diff do user chạy (§7).

### 2.6 Vòng QC ↔ Dev và lệnh verify

Lệnh verifier chạy mỗi lô: `uv run ruff check . && uv run mypy . && uv run pytest` · `(cd infra && npm run lint && npm test && npx cdk synth -c stage=stg)` · `helm template deploy/helm/rag-platform -f deploy/helm/values-stg.yaml` · grep comment ngoài docblock.

| Kết quả | Ai xử lý |
| :--- | :--- |
| Fail happy path | Dev sửa, không nới assertion |
| Fail, cả hai đồng ý là bug | Dev sửa, QC chạy lại nguyên vòng |
| Testcase sai | QC sửa, ghi 1 dòng lý do |
| Không thống nhất | Master đưa vào §8, hỏi user tối đa 3 mục/lượt |

## 3. Infra solution

Sơ đồ: [diagrams/rag-infra-components.drawio](diagrams/rag-infra-components.drawio) (infra) · [diagrams/rag-app-components.drawio](diagrams/rag-app-components.drawio) (code) · [diagrams/rag-product-components.drawio](diagrams/rag-product-components.drawio) (product).

| Hệ thống | Vai trò | Sở hữu | Auth | Secret ở đâu | Môi trường |
| :--- | :--- | :--- | :--- | :--- | :--- |
| RAG Platform (EKS) | 4 service + Redis + CronJob eval | mình | JWT (Cognito) · Client Credentials nội bộ | Secrets Manager → env qua CSI driver/IRSA | dev (compose), stg (EKS) |
| RDS Postgres | Metadata, ACL, manifest, bảng CSV | mình (managed) | user/password + RLS | Secrets Manager | dev (container), stg |
| S3 | File gốc + artifact parse | mình (managed) | IAM (IRSA) | — | dev (MinIO), stg |
| SQS + DLQ | Hàng đợi ingest | mình (managed) | IAM (IRSA) | — | dev (ElasticMQ), stg |
| Cognito | Authorization server OAuth 2.1 | AWS | — | client secret cho Client Credentials trong Secrets Manager | stg (dev dùng JWT ký bằng key local) |
| Textract | OCR | AWS | IAM | — | dev (tài khoản user), stg |
| Bedrock | Preset A | AWS | IAM | — | khi `*_PROVIDER=bedrock` |
| Pinecone | Vector store + Inference (preset B) | bên thứ ba | API key | Secrets Manager / `.env` | dev (Starter), stg (Standard) |
| Anthropic / OpenAI / Cohere | Preset B/C | bên thứ ba | API key | Secrets Manager / `.env` | khi được chọn |
| MCP Host | Client của user | bên thứ ba | OAuth 2.1 PKCE | token trong host | — |

**Thêm mới so với hiện tại:** toàn bộ (repo chưa có). **Ranh giới tin cậy:** `tenant_id` chỉ lấy từ JWT · tham số MCP tool, nội dung PDF/CSV và SQL do LLM sinh đều là input không tin cậy · token của MCP client không đi quá mcp-server. **Giới hạn bên ngoài:** Pinecone eventually consistent; Starter chỉ `us-east-1`; quota token/RPM của từng provider — **chưa xác minh** con số cụ thể, ghi vào spike 0.4.

## 4. Sequence

```mermaid
sequenceDiagram
    autonumber
    participant U as User / MCP Host
    participant M as mcp-server
    participant Q as query-api
    participant D as doc-service
    participant R as Redis
    participant P as Pinecone
    participant L as LLM / Rerank provider
    U->>M: tools/call search_pdf_docs (Bearer token, aud = MCP URL)
    M->>M: verify JWT (JWKS, iss, aud, exp, scope) → TenantContext
    M->>Q: POST /v1/query (token Client Credentials của mcp-server + TenantContext)
    Q->>D: AclResolver: groups + acl_version (cache ≤ 30s)
    Q->>R: GET cache key (tenant, principal_hash, acl_version, active_index, …)
    alt cache hit
        R-->>Q: kết quả đã post-check
    else cache miss
        Q->>P: hybrid query, namespace = tenant_id, filter ACL, top 20–30
        P-->>Q: chunks
        Q->>D: post-check doc_ids
        Q->>L: rerank → top 4–6
        Q->>L: generate (context trong untrusted_data)
        alt provider 429 / 5xx / timeout
            L-->>Q: lỗi
            Q->>Q: retry 2 lần (backoff + jitter, cùng request_id)
            Q-->>M: SSE error PROVIDER_RATE_LIMITED / PROVIDER_UNAVAILABLE
            M-->>U: tool result isError = true
        end
        Q->>R: SET kết quả (TTL ≤ 5 phút)
    end
    Q-->>M: SSE status → citations → delta → done
    M-->>U: tool result (items + citation, max_chars)
```

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant D as doc-service
    participant S as S3
    participant Qu as SQS
    participant W as ingest-worker
    participant P as Pinecone
    U->>D: POST /v1/documents (JWT)
    D-->>U: presigned PUT URL + doc_id
    U->>S: PUT file
    U->>D: POST /v1/documents/{id}/complete
    D->>Qu: IngestJob (idempotency_key = tenant:doc:sha256:pipeline_version)
    Qu->>W: receive
    W->>W: idempotency check → PARSING → CHUNKING → EMBEDDING
    W->>P: upsert (ID có doc_version_hash)
    W->>D: ghi chunk manifest, xoá chunk version cũ, INDEXED
    alt lỗi tạm thời
        W->>Qu: không ack → visibility timeout → RETRY_SCHEDULED (tối đa maxReceiveCount)
    else hết lượt retry
        Qu->>Qu: chuyển DLQ → FAILED, alarm
    end
```

## 5. Cấu trúc thư mục

Cây hiện tại: không có (repo chưa tạo). Cây sau khi xong — mọi node là `[+]`:

```text
rag-platform/
├── pyproject.toml                    [+] uv workspace, ruff, mypy, pytest
├── docker-compose.yml                [+] Postgres, Redis, MinIO, ElasticMQ, 4 service (dev)
├── .env.example                      [+] mọi biến §6
├── Makefile                          [+] smoke, smoke-all, eval
├── packages/
│   ├── rag-contracts/                [+] I1–I8: ports, DTO, events, settings, migrations, openapi
│   ├── rag-core/rag_core/
│   │   ├── auth/                     [+] JWT verify, TenantContext, AclResolver client
│   │   ├── chunking/                 [+] pdf, csv serializer
│   │   ├── retrieval/                [+] router, retriever, post-check, cache key
│   │   ├── prompts/                  [+] prompt có untrusted_data, citation
│   │   ├── sql/                      [+] text-to-SQL, AST guard
│   │   └── observability/            [+] OTel, audit log, quota
│   └── rag-clients/rag_clients/
│       ├── providers/
│       │   ├── bedrock/              [+] llm, embedding, rerank (preset A)
│       │   ├── anthropic/            [+] llm (preset B)
│       │   ├── pinecone_inference/   [+] embedding, rerank (preset B)
│       │   ├── openai/               [+] llm, embedding (preset C)
│       │   ├── cohere/               [+] rerank (preset C)
│       │   ├── textract/             [+] ocr
│       │   └── factory.py            [+] chọn adapter theo env
│       ├── vector_store/             [+] Pinecone adapter
│       ├── sql_store/                [+] Postgres read-only + RLS
│       ├── object_store/             [+] S3
│       ├── queue/                    [+] SQS
│       └── cache/                    [+] Redis
├── services/
│   ├── doc-service/                  [+] upload, ACL, manifest, job status, delete cascade
│   ├── ingest-worker/                [+] consumer, pdf + csv pipeline
│   ├── query-api/                    [+] /v1/query SSE
│   └── mcp-server/                   [+] Streamable HTTP, PRM, tools/resources/prompts
├── jobs/eval-runner/                 [+] golden set + gate
├── configs/{models,csv-schemas}/     [+] cấu hình model, schema CSV
├── data/eval/golden_set.jsonl        [+] bộ câu hỏi tổng hợp
├── infra/                            [+] CDK app TypeScript (§2.5)
│   ├── bin/rag-platform.ts           [+] entry: đọc `-c stage`, tạo 4 stack
│   ├── lib/
│   │   ├── config/stage-option.ts    [+] (env, context) -> StageOption
│   │   ├── network-stack.ts          [+] VPC, NAT
│   │   ├── data-stack.ts             [+] RDS, S3, SQS + DLQ, ECR, Secrets, Cognito
│   │   ├── cluster-stack.ts          [+] EKS, node group, LB controller, CSI driver, IRSA
│   │   └── observability-stack.ts    [+] log group, alarm
│   ├── test/*.test.ts                [+] CDK assertions
│   └── cdk.json · package.json · tsconfig.json · .env.example [+]
├── deploy/
│   └── helm/rag-platform/            [+] chart 4 service + Redis + CronJob, values-stg.yaml
├── .github/workflows/                [+] ci.yml, deploy-stg.yml (thủ công)
└── tests/{contract,e2e}/             [+] contract, leak/ACL/cache/SQL test
```

So với §3/§4 thiết kế gốc: dùng cấu trúc `rag-platform` (§4); `rag_project` (§3) không tạo riêng — các module của nó nằm trong `packages/rag-core` + `rag-clients`. `deploy/k8s/` (§4) thay bằng `infra/` (CDK) + `deploy/helm/`.

## 6. Biến môi trường & preset provider

| Biến | Giá trị | Ghi chú |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `bedrock` \| `anthropic` \| `openai` | |
| `LLM_MODEL_ID` | id model của provider | Kiểm tra id hiện hành trước khi set |
| `EMBEDDING_PROVIDER` | `bedrock` \| `pinecone` \| `openai` | |
| `EMBEDDING_MODEL_ID` · `EMBEDDING_DIMENSION` | id model · số chiều | Index Pinecone tạo theo dimension này; đổi model = tạo index mới (§5.3 thiết kế gốc) |
| `RERANK_PROVIDER` · `RERANK_MODEL_ID` | `bedrock` \| `pinecone` \| `cohere` · id model | |
| `OCR_PROVIDER` | `textract` | |
| `PINECONE_API_KEY_SECRET_ID` · `ANTHROPIC_API_KEY_SECRET_ID` · `OPENAI_API_KEY_SECRET_ID` · `COHERE_API_KEY_SECRET_ID` · `DATABASE_SECRET_ID` | ARN Secrets Manager | Chỉ set key của provider đang dùng |
| `PINECONE_API_KEY` · `ANTHROPIC_API_KEY` · `OPENAI_API_KEY` · `COHERE_API_KEY` · `DATABASE_URL` | giá trị thật | Chỉ trong `.env` dev git-ignored; Helm/CDK không bao giờ set |
| `AWS_REGION` · `UPLOAD_BUCKET` · `INGEST_QUEUE_URL` · `REDIS_URL` | | |
| `OAUTH_ISSUER` · `OAUTH_JWKS_URL` · `QUERY_API_AUDIENCE` · `MCP_RESOURCE_URL` | | `MCP_RESOURCE_URL` = URL canonical, dùng làm `aud` |
| `ACL_CACHE_TTL_SECONDS` (30) · `QUERY_CACHE_TTL_SECONDS` (300) · `ACTIVE_INDEX_TTL_SECONDS` (10) | | Theo §5.2, §5.3, §9.3 thiết kế gốc |
| `OTEL_EXPORTER_OTLP_ENDPOINT` · `LOG_LEVEL` | | |

| Preset | `LLM_PROVIDER` | `EMBEDDING_PROVIDER` | `RERANK_PROVIDER` | Dữ liệu rời AWS? |
| :--- | :--- | :--- | :--- | :--- |
| A | `bedrock` | `bedrock` | `bedrock` | Chỉ tới Pinecone |
| B | `anthropic` | `pinecone` | `pinecone` | Anthropic + Pinecone |
| C | `openai` | `openai` | `cohere` | OpenAI + Cohere + Pinecone |

## 7. Đưa lên stg (user thực hiện)

1. Trong `infra/`: `npm ci`, bootstrap CDK 1 lần cho account + region, rồi deploy cả 4 stack với `-c stage=stg --all` (thứ tự do dependency giữa stack quyết định).
2. Nạp giá trị secret (Pinecone, provider, DB) vào các secret rỗng IaC đã tạo.
3. Build và push image lên ECR (CI `deploy-stg.yml` chạy tay hoặc máy user).
4. `helm upgrade --install rag-platform deploy/helm/rag-platform -f deploy/helm/values-stg.yaml`
5. `make smoke STAGE=stg` + MCP Inspector với OAuth thật.

Rollback: `helm rollback rag-platform`; RDS/S3 có `RemovalPolicy.RETAIN` + deletion protection nên xoá stack CDK không xoá dữ liệu.

## 8. Danh sách chờ user confirm

| Mục | Ảnh hưởng |
| :--- | :--- |
| Ticket id cho `[TICKET-XXX]` | Tên branch, commit, note |
| Đường dẫn repo code `phanthienquoc/chat-template` | Đã chốt; code triển khai ở repo root |
| Duyệt các quyết định tự đưa ra (§0) | Toàn plan |
| Region stg (cost giả định `ap-southeast-1`) | Giá, model Bedrock khả dụng |
| Domain + certificate cho stg | ALB, `MCP_RESOURCE_URL` |
| Kết quả spike 0.3 (Cognito RFC 8707) | Chọn Cognito hay Keycloak |