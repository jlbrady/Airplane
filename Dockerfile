# The fallback deploy path: API and built frontend in one container.
#   docker build -t overhead .
#   docker run --rm -p 8000:8000 overhead      # then open http://localhost:8000
# Configuration comes only from environment variables (see .env.example), e.g.
#   docker run --rm -p 8000:8000 --env-file .env overhead

FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable
COPY --from=web /web/dist ./web/dist

ENV PATH=/app/.venv/bin:$PATH \
    OVERHEAD_WEB_DIR=/app/web/dist \
    PYTHONUNBUFFERED=1
RUN useradd --system --no-create-home overhead
USER overhead
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"
CMD ["uvicorn", "overhead.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
