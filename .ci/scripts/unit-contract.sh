#!/usr/bin/env bash
set -Eeuo pipefail

report_dir="${CI_REPORT_DIR:-.ci/reports}"
mkdir -p "$report_dir"

search_roots=()
for root in packages services jobs tests; do
  [[ -d "$root" ]] && search_roots+=("$root")
done

if [[ ${#search_roots[@]} -eq 0 ]]; then
  echo "No project test roots found." >&2
  exit 1
fi

mapfile -t test_files < <(
  find "${search_roots[@]}" -type f -name 'test_*.py' ! -path '*/integration/*' -print | sort
)

if [[ ${#test_files[@]} -eq 0 ]]; then
  echo "No unit/contract test files discovered under: ${search_roots[*]}" >&2
  exit 1
fi

printf 'Discovered %s unit/contract test files.\n' "${#test_files[@]}"
uv run --all-packages --with pytest-cov pytest "${test_files[@]}" -ra \
  --junitxml="$report_dir/unit-contract.xml" \
  --cov=rag_contracts \
  --cov=rag_core \
  --cov=rag_clients \
  --cov=rag_doc_service \
  --cov=rag_query_api \
  --cov=rag_ingest_worker \
  --cov=rag_mcp_server \
  --cov-report=term-missing \
  --cov-report="xml:$report_dir/unit-contract-coverage.xml"
