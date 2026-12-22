# Temporary $0 alternatives for the RAG MVP / Giải pháp $0 tạm thời cho RAG MVP

**Checked / Ngày kiểm tra:** 2026-12-22. Research only; no account, billing, provisioning, code, migration or deployment.

## 1. Actual repository footprint / Dịch vụ thực tế

Current master plan targets AWS EKS staging and explicitly names RDS PostgreSQL, S3, SQS + DLQ, Cognito, ECR, Secrets Manager, CloudWatch, Textract; Bedrock is an optional provider preset. Local Compose actually starts PostgreSQL 16, Redis 7, MinIO and ElasticMQ. .env.example sets AWS_REGION=ap-southeast-1, Bedrock/Textract defaults and local S3/SQS/Redis endpoints.

Verified seams: ObjectStore is required for presigned uploads, S3 HEAD/checksum and exact object deletion. packages/rag-clients/rag_clients/queue/sqs.py uses boto3 send_message/receive_message/delete_message, receipt handles, visibility timeout and long polling. packages/rag-clients/rag_clients/cache/redis.py uses Redis protocol get/set TTL/delete. PostgreSQL is authoritative for documents, versions, ACL, jobs, outbox and CSV datasets. The current master task ledger says F2.1 PostgreSQL adapter/transaction implementations/production injection are absent; PR #27 is contract/schema foundation only. Cognito is planned issuer; Keycloak is the documented self-hosted fallback pending RFC 8707 verification. OTel traces and CloudWatch logs/alarms are planned.

## 2. Candidate matrix / Bảng lựa chọn

| Role | Candidate | Verified limits / risks | Adapter impact / effort |
|---|---|---|---|
| S3 | MinIO local (already running); Cloudflare R2 for small remote demo | R2 free: 10 GB-month, 1M Class A, 10M Class B ops/month, no egress fee. S3 API compatible, not identical. Verify presigned PUT/GET, HEAD, checksums, multipart, metadata and deletes. Confirm jurisdiction/region and residency contract. | MinIO already wired via S3_ENDPOINT_URL: low. R2 config + compatibility tests at S3 client seam: medium. |
| SQS + DLQ | ElasticMQ local (already running); Cloudflare Queues demo only | Workers Free 10,000 operations/day; each message read/write/delete counts, 64KB chunks; 128KB max message; 24h free retention; up to 100 retries. Not SQS API-compatible. 24h retention is unsafe for durable ingestion backlog. | ElasticMQ is the current local SQS-compatible target. Cloudflare requires new JobQueue adapter and explicit ack/retry/DLQ semantics: high. Never sole durable production ingestion queue. |
| RDS PostgreSQL | Local PostgreSQL; Neon Free for isolated dev/demo | $0; 100 projects, 10 branches/project, 100 CU-hours/project/month, 1GB/project, 5GB public transfer/project/month; scale-to-zero after inactivity. Short restore history/manual snapshot; not HA production. Verify Singapore region and residency. | PostgreSQL wire protocol broadly reuses psycopg/SQL/migrations: low-medium. Validate RLS/FORCE RLS, SET LOCAL tenant context, extensions, pooling, migrations, backups and cold start. F2.1 remains prerequisite. |
| ElastiCache Redis/Valkey | Local Redis; Upstash Redis Free for cache-only demo | 250MB, 500K commands/month, 10GB bandwidth/month, one DB; docs say no card required for Free. No production SLA; confirm region/latency and quota/overage behavior. | Existing RedisCache supports redis:// and rediss://: low config effort. Cache only; never authoritative ACL/document/outbox state. |
| EKS/ECS/ECR | Existing VPS/k3s for controlled demo; Cloud Run stateless demo; Render preview only | Cloud Run request-based free allowance: 180k vCPU-s, 360k GiB-s, 2M requests/month; region/eligibility and overage apply. Render free web services sleep after 15m idle, ~1m cold start, ephemeral filesystem; Free Postgres 1GB expires after 30 days and has no backups. Render says not production. | VPS/k3s: medium ops effort, not zero operational cost. Cloud Run: medium-high container, identity, ingress, secrets and worker changes. Render: medium preview only. |
| Cognito/OAuth | Existing Keycloak on VPS/k3s | OSS license $0; self-hosting means patching, HA, backups, key rotation, monitoring and no managed SLA. | Provider-neutral JWT/JWKS boundary: low-medium issuer config; verify OIDC discovery, PKCE, RFC 8707 resource/audience, scopes and claims before acceptance. |
| CloudWatch observability | OTel Collector + Prometheus/Grafana/Loki on existing VPS | OSS license $0, not $0 infrastructure. Operator owns disk, retention, backups, alerting and upgrades. | Existing OTel trace work gives a seam; exporter/config migration medium. Preserve audit and retention controls. |
| Secrets/config | Ignored local .env; SOPS+age or hardened cluster secret management for demo | No free managed secret manager established here. Kubernetes Secret base64 is not encryption at rest by default; configure encryption, RBAC and backups. | Medium config/deploy effort. Production needs managed or hardened backed-up secrets with rotation/audit. Never commit values. |
| Textract OCR | Local Tesseract for sample/demo only | OSS license may be $0 but layout/table accuracy and language support differ; compute/operator-managed. No parity claim. | OcrProvider adapter medium-high; compare layout, tables, language and confidence on regression corpus. |

## 3. Safety and recommendation / An toàn và khuyến nghị

Never use public/no-SLA queues for durable document ingestion or sensitive production data. Cloudflare Queues free 24h retention can expire a backlog during an extended outage. Existing ADR-0001 requires PostgreSQL transactional outbox + dispatcher + SQS, with at-least-once delivery, visibility/lease semantics, retries, DLQ/replay, idempotency and tenant isolation preserved. QStash Free is HTTP-oriented at 1,000 messages/day, not an SQS clone.

**Local dev ($0 baseline):** keep existing Compose PostgreSQL + Redis + MinIO + ElasticMQ; use synthetic data and provider stubs where possible. **Remote demo:** prefer existing VPS/k3s only if persistence, TLS, access controls and backups are adequate; self-host PostgreSQL/Redis/MinIO/ElasticMQ/Keycloak. R2 can be tested behind ObjectStore; Neon/Upstash only for non-sensitive demo DB/cache after validation. Avoid a chain of sleeping free services. **Production:** no $0 stack recommended. Keep approved AWS design or choose paid managed services with SLA, backups, security review and verified Singapore residency. Do not migrate based on this research alone.

## 4. Migration gates / Điều kiện chuyển đổi

ObjectStore: test presign expiry/method, content type, HEAD, checksum, multipart, metadata and exact delete. JobQueue: preserve event schema, payload size, visibility/lease, retries, DLQ/redrive, poison messages and idempotent ack. PostgreSQL: test migrations, RLS/FORCE RLS, transaction-local tenant context, pooling, lease/outbox atomicity and restore. Cache: test TLS, eviction, TTL, atomic quota counters and ACL-safe failure behavior. Identity: test discovery, JWKS rotation, issuer/audience, PKCE, RFC 8707 and scopes. Runtime: test graceful shutdown, concurrency, OTel propagation, audit retention, secret rotation and least privilege. Record provider choice in ADR before changing stage.

## 5. Official sources / Nguồn chính thức (checked 2026-12-22)

- R2 pricing: https://developers.cloudflare.com/r2/pricing/ ; S3 API: https://developers.cloudflare.com/r2/api/s3/
- Cloudflare Queues pricing: https://developers.cloudflare.com/queues/platform/pricing/ ; limits: https://developers.cloudflare.com/queues/platform/limits/ ; free launch 2026-02-04: https://developers.cloudflare.com/changelog/post/2026-02-04-queues-free-plan/
- Neon plans: https://neon.com/docs/introduction/plans
- Upstash Redis pricing: https://upstash.com/pricing/redis ; billing: https://upstash.com/docs/redis/overall/billing ; QStash: https://upstash.com/pricing/qstash
- Cloud Run: https://cloud.google.com/run/pricing
- Render Free: https://render.com/docs/free ; pricing: https://render.com/pricing
- AWS SQS: https://aws.amazon.com/sqs/pricing/ ; Cognito: https://aws.amazon.com/cognito/pricing/ ; Secrets Manager: https://aws.amazon.com/secrets-manager/pricing/ ; ElastiCache: https://aws.amazon.com/elasticache/pricing/ ; CloudWatch: https://aws.amazon.com/cloudwatch/pricing/ ; Free Tier: https://aws.amazon.com/free/

## 6. Status / Trạng thái

Research only. No accounts, terms, billing, resources, code, data, tests or deployment changed. F2.1 remains open on inspected master: PR #27 lacks PostgreSQL adapter, transaction implementations and production injection. Revisit when quotas change or F2.1 is accepted.