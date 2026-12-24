#!/usr/bin/env bash
set -Eeuo pipefail

mode="${1:-}"
case "$mode" in
  quality)
    exec bash .ci/scripts/quality.sh
    ;;
  unit-contract)
    exec bash .ci/scripts/unit-contract.sh
    ;;
  integration)
    exec bash .ci/scripts/integration.sh
    ;;
  *)
    cat >&2 <<'USAGE'
Usage: bash .ci/scripts/ci.sh <quality|unit-contract|integration>

  quality       Run Ruff and strict mypy across the workspace.
  unit-contract Discover and run unit/contract tests across packages, services,
                jobs and repository tests.
  integration   Apply migrations to a disposable PostgreSQL database and run
                integration tests against PostgreSQL and Redis.
USAGE
    exit 2
    ;;
esac
