FROM python:3.12-slim AS backend

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

RUN useradd --create-home --uid 10001 bookbeau

COPY pyproject.toml uv.lock README.md alembic.ini ./
RUN uv sync --frozen --no-dev --no-install-project

COPY --chown=bookbeau:bookbeau main.py ./
COPY --chown=bookbeau:bookbeau src ./src
COPY --chown=bookbeau:bookbeau migrations ./migrations
RUN uv sync --frozen --no-dev

USER bookbeau
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/ready').status==200 else 1)"

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000"]

FROM node:22-alpine AS frontend-build

WORKDIR /app

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

FROM nginx:alpine AS frontend

COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --chmod=755 frontend/runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
COPY --from=frontend-build /app/dist/frontend/browser /usr/share/nginx/html

EXPOSE 80
