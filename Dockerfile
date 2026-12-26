# Multi-stage Dockerfile for Deprecation Doctor
# Stage 1: Build React frontend (when present)
FROM node:22-slim AS frontend-builder
WORKDIR /build/frontend
COPY frontend/ ./
RUN if [ -f package-lock.json ]; then npm ci && npm run build; else mkdir -p dist; fi

# Stage 2: Install locked Python runtime dependencies
FROM python:3.12-slim AS python-builder
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Stage 3: Minimal non-root runtime image
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    PATH="/app/.venv/bin:$PATH"

RUN groupadd --system app && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app
WORKDIR /app

COPY --from=python-builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app backend/app /app/backend/app
COPY --chown=app:app data /app/data
COPY --chown=app:app evals /app/evals
COPY --from=frontend-builder --chown=app:app /build/frontend/dist /app/frontend/dist

ENV PYTHONPATH=/app/backend \
    DATA_DIR=/app/data \
    EVALS_RESULTS_PATH=/app/evals/results/latest.json \
    FRONTEND_DIST_DIR=/app/frontend/dist

USER app
EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
