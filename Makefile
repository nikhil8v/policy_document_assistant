# Every command in one place. Needs uv (https://docs.astral.sh/uv/) and Docker or Podman.
# With Podman, first run: export COMPOSE="uvx podman-compose==1.6.0"
COMPOSE ?= docker compose

.PHONY: setup lint test db ingest ask review compare-search stop

setup:
	uv sync --locked
	uv run policy-assistant setup

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

db:
	$(COMPOSE) up -d db

ingest: db
	uv run policy-assistant ingest

# Usage: make ask Q="What is the yearly premium for PMJJBY?"
ask:
	uv run policy-assistant ask "$(Q)"

# Local pages for checking chunks and questions against the PDFs by hand
review: db
	uv run python -m scripts.make_review_pages

# Compare search methods on the development questions
compare-search: db
	uv run python -m evals.compare_search

stop:
	$(COMPOSE) down
