# Every command in one place. Needs uv (https://docs.astral.sh/uv/) and Docker or Podman.
# With Podman, first run: export COMPOSE="uvx podman-compose==1.6.0"
COMPOSE ?= docker compose

.PHONY: setup lint test db ingest ask demo run record-demo eval eval-live review compare-search stop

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

# Recorded answers to the example questions. No key is needed or used.
demo: ingest
	GEMINI_API_KEY= $(COMPOSE) up -d --build --force-recreate api web
	@echo "Open http://localhost:$${WEB_PORT:-8501} (it can take 30 seconds to start)"

# Live answers. Needs GEMINI_API_KEY in .env.
run: ingest
	@grep -q "^GEMINI_API_KEY=." .env || (echo "Put GEMINI_API_KEY in .env first" && exit 1)
	$(COMPOSE) up -d --build --force-recreate api web
	@echo "Open http://localhost:$${WEB_PORT:-8501} (it can take 30 seconds to start)"

# Record the example answers again after a change to the prompt, model or passages
record-demo: db
	uv run python -m scripts.record_examples

# Ask Gemini the 50 test questions, save its replies and write a report
eval-live: db
	uv run python -m evals.score --live

# Score again from the saved replies. Needs no key, but needs one `make eval-live` first.
eval: db
	uv run python -m evals.score

# Local pages for checking chunks and questions against the PDFs by hand
review: db
	uv run python -m scripts.make_review_pages

# Compare search methods on the development questions
compare-search: db
	uv run python -m evals.compare_search

stop:
	$(COMPOSE) down
