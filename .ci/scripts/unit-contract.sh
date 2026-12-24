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
uv run --all-packages pytest "${test_files[@]}" -ra --junitxml="$report_dir/unit-contract.xml"
