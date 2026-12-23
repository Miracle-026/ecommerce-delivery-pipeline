.PHONY: lint format test test-integration db-up db-down

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

test:
	uv run pytest -m "not integration"

test-integration:
	uv run pytest -m integration

db-up:
	docker compose up -d --wait

db-down:
	docker compose down

download:
	uv run python -m delay_ews.ingest.download
	