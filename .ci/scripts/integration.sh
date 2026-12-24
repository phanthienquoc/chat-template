#!/usr/bin/env bash
set -Eeuo pipefail

: "${RAG_TEST_DATABASE_URL:?RAG_TEST_DATABASE_URL must point to a disposable PostgreSQL database}"
: "${RAG_TEST_REDIS_URL:?RAG_TEST_REDIS_URL must point to a disposable Redis instance}"

report_dir="${CI_REPORT_DIR:-.ci/reports}"
mkdir -p "$report_dir"

if ! command -v psql >/dev/null 2>&1; then
  echo "psql is required to apply migrations to the disposable CI database." >&2
  exit 1
fi

mapfile -t migrations < <(find packages/rag-contracts/migrations -maxdepth 1 -type f -name '*.sql' -print | sort)
if [[ ${#migrations[@]} -eq 0 ]]; then
  echo "No SQL migrations found under packages/rag-contracts/migrations." >&2
  exit 1
fi

echo "Applying ${#migrations[@]} migration files to the configured disposable CI database."
for migration in "${migrations[@]}"; do
  echo "Applying $migration"
  psql "$RAG_TEST_DATABASE_URL" --set ON_ERROR_STOP=1 --file "$migration"
done

search_roots=()
for root in packages services jobs tests; do
  [[ -d "$root" ]] && search_roots+=("$root")
done

mapfile -t test_files < <(
  find "${search_roots[@]}" -type f -name 'test_*.py' -path '*/integration/*' -print | sort
)

if [[ ${#test_files[@]} -eq 0 ]]; then
  echo "No integration test files discovered under: ${search_roots[*]}" >&2
  exit 1
fi

printf 'Discovered %s integration test files.\n' "${#test_files[@]}"
uv run --all-packages --with pytest-cov pytest "${test_files[@]}" -ra \
  --junitxml="$report_dir/integration.xml" \
  --cov=rag_contracts \
  --cov=rag_core \
  --cov=rag_clients \
  --cov=rag_doc_service \
  --cov=rag_query_api \
  --cov=rag_ingest_worker \
  --cov=rag_mcp_server \
  --cov-report=term-missing \
  --cov-report="xml:$report_dir/integration-coverage.xml"
