FROM python:3.13-alpine

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_PREFERENCE=system \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# gcc/musl-dev нужны для сборки asyncpg (C-расширение).
# Устанавливаем все зависимости включая dev (pytest и т.д.).
COPY uv.lock pyproject.toml ./
RUN apk add --no-cache --virtual .build-deps gcc musl-dev python3-dev \
    && uv sync --frozen \
    && apk del .build-deps

COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./
COPY tests/ ./tests/

CMD ["pytest", "tests/", "-v", "--tb=short"]
