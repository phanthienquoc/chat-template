#!/usr/bin/env bash
set -Eeuo pipefail

# Install uv in the isolated runner environment and synchronize every workspace member.
# uv.lock is not present yet; sync therefore resolves the declared constraints.
python -m pip install --disable-pip-version-check --upgrade uv
uv --version
uv sync --all-packages --all-groups
