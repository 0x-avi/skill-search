# The interface, API, scraper and browser in one image.
FROM node:22-slim AS interface
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH \
    HOME=/home/app \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    HOST=0.0.0.0 \
    PORT=8000

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
RUN playwright install --with-deps --only-shell chromium && rm -rf /var/lib/apt/lists/*

COPY backend/skill_search backend/skill_search
RUN uv sync --frozen --no-dev --no-cache
COPY data data
COPY --from=interface /build/dist frontend/dist
RUN useradd --create-home app

EXPOSE 8000
HEALTHCHECK --start-period=30s CMD python -c "import os, urllib.request as u; u.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/healthz', timeout=4)"
# Mounted disks usually belong to root, so hand the folder over before dropping to a normal user.
CMD ["sh", "-c", "chown -R app:app /app/data && exec setpriv --reuid=app --regid=app --init-groups skill-search"]
