#!/usr/bin/env bash
set -Eeuo pipefail

uv run --all-packages ruff check .
uv run --all-packages mypy packages services jobs
