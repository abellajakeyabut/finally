# syntax=docker/dockerfile:1

# ---------- Stage 1: build the Vite + React frontend ----------
FROM node:24-slim AS frontend
WORKDIR /app/frontend

# Install dependencies first so this layer is cached until the lockfile changes.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# ---------- Stage 2: Python runtime ----------
FROM python:3.12-slim AS runtime

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    STATIC_DIR=/app/static \
    DB_PATH=/app/db/finally.db

WORKDIR /app/backend

# Dependencies first (cached until pyproject.toml / uv.lock change).
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Application code.
COPY backend/ ./
RUN uv sync --frozen --no-dev

# Static frontend build.
COPY --from=frontend /app/frontend/dist /app/static

# SQLite lives here; bind-mounted from the host's db/ directory at runtime.
RUN mkdir -p /app/db
VOLUME ["/app/db"]

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/health', timeout=2).status == 200 else 1)"

CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
