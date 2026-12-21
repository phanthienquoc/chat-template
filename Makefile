.PHONY: install test test-all lint typecheck validate infra-test

install:
	uv sync --all-packages --all-groups

test:
	uv run pytest

test-all: test infra-test

infra-test:
	cd infra && npm test

lint:
	uv run ruff check .

typecheck:
	uv run mypy packages services jobs

validate: lint typecheck test-all
