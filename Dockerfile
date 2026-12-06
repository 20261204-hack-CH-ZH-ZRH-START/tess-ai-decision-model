# syntax=docker/dockerfile:1.7
FROM ghcr.io/astral-sh/uv:0.5.14 AS uv_bin

FROM ubuntu:24.04 AS runtime

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_PREFERENCE=only-system \
    HOME=/tmp \
    PYTHONPATH=/app/src \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        python3 \
        python3-venv \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv_bin /uv /uvx /usr/local/bin/

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md ./
COPY src ./src
COPY tests ./tests
RUN uv sync --frozen --no-dev \
    && python3 -m unittest discover -s tests \
    && chown -R 65534:65534 /app

USER 65534:65534

EXPOSE 8084

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${TESS_DECISION_MODEL_PORT:-8084}/healthz" || exit 1

CMD ["python3", "-m", "main"]
