# One image for both the API and the web page. docker-compose.yml chooses which one to run.
FROM docker.io/library/python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app

# Libraries are installed before the code is copied, so a code change does not reinstall them.
ENV UV_LINK_MODE=copy UV_NO_DEV=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-install-project

COPY .streamlit .streamlit
COPY sql sql
COPY data/documents.yaml data/example_questions.yaml data/
COPY evals/recordings evals/recordings
COPY src src
COPY web web
RUN uv sync --locked

# Run without administrator rights.
RUN useradd app
USER app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
