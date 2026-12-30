# Every command in one place. Needs uv (https://docs.astral.sh/uv/).
# With Podman, add: COMPOSE="uvx podman-compose==1.6.0"
COMPOSE ?= docker compose

.PHONY: setup lint test db stop

setup:
	uv sync --locked

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

db:
	$(COMPOSE) up -d db

stop:
	$(COMPOSE) down
