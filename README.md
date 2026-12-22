# RAG Platform MVP

Python 3.12 workspace for the RAG MVP described in `docs/external/`. The approved interface and infrastructure documents remain the source of truth.

## Workspace

- `packages/rag-contracts`: Pydantic DTOs, ports, event contracts and SQL migrations.
- `packages/rag-core`: JWT verification, ACL resolution, PDF/CSV processing, retrieval, SQL guard and query routing.
- `packages/rag-clients`: OpenAI, Anthropic, Cohere, Bedrock, Pinecone, S3, SQS, Redis and PostgreSQL adapters.
- `services/doc-service`: upload registration, checksum validation, ACL and internal document-context endpoints.
- `services/ingest-worker`: SQS consumer and PDF/CSV vector ingestion pipeline.
- `services/query-api`: grounded RAG query service, SSE endpoint and guarded CSV Text-to-SQL handler.
- `configs/`: local queue and CSV schema configuration.
- `tests/`: contract and unit tests.

## Local dependencies

Copy `.env.example` to `.env`, then configure provider credentials and a local/test OAuth issuer. Start local infrastructure:

```bash
docker compose up -d
```

The Compose stack starts PostgreSQL, Redis, MinIO (and creates the upload bucket), and ElasticMQ with an ingest queue and DLQ.

The Pinecone index used by this implementation must be created with the configured embedding dimension and **dotproduct** metric. Dense vectors are normalized before upsert/query; a deterministic sparse hashing encoder supplies lexical vectors. Tune the dense weight with `HYBRID_ALPHA` (default `0.7`).

Install the workspace:

```bash
make install
```

Run the Python unit suite:

```bash
make test
```

Run lint and type checks:

```bash
make lint
make typecheck
```

## Service entrypoints

After the required OAuth, storage, queue, Pinecone and provider settings are configured:

```bash
uv run --all-packages uvicorn rag_doc_service.main:app --host 0.0.0.0 --port 8001
uv run --all-packages uvicorn rag_query_api.main:app --host 0.0.0.0 --port 8002
uv run --all-packages python -m rag_ingest_worker.main
```

Run commands from the repository root. The services use the workspace packages through uv.

## Validation and delivery policy

- Unit tests are authored alongside implementation. Do not claim success without executing them.
- GitHub Actions workflow was removed at the user's direction; do not recreate it.
- Do not deploy, provision AWS resources, push images, install Helm charts on a real cluster, or modify production.
- Create the final PR to `master` and merge only after the complete repository unit-test suite and required validation have real passing evidence.

## Open implementation issues

See `docs/issues/` for known remaining work, including durable PostgreSQL document persistence, relational CSV dataset loading and wiring, MCP OAuth integration, CDK/Helm infrastructure, and vector ACL metadata synchronization.

## Expo mobile client

A separate Expo React Native client is maintained in `apps/mobile`. It uses Expo Router and is isolated from the Python `uv` workspace. See [apps/mobile/README.md](apps/mobile/README.md) for setup commands and the API integration gates. The current screens are non-connected foundation placeholders; native OAuth, query streaming and document upload remain disabled until their backend contracts are approved.
