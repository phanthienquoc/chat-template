.PHONY: install test test-all lint typecheck validate infra-test

install:
	uv sync --all-packages --all-groups

test:
	uv run --all-packages pytest

test-all: test infra-test

infra-test:
	cd infra && npm test

lint:
	uv run --all-packages ruff check .

typecheck:
	uv run --all-packages mypy packages services jobs

validate: lint typecheck test-all
