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

# Устанавливаем зависимости отдельным слоем — кешируется при изменении только кода.
# gcc/musl-dev нужны для сборки asyncpg (C-расширение); удаляем после установки.
COPY uv.lock pyproject.toml ./
RUN apk add --no-cache --virtual .build-deps gcc musl-dev python3-dev \
    && uv sync --frozen --no-dev --no-install-project \
    && apk del .build-deps

# Копируем исходники и устанавливаем сам пакет
COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./
COPY deploy/entrypoint.sh ./entrypoint.sh
RUN uv sync --frozen --no-dev \
    && chmod +x ./entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
CMD ["api"]
