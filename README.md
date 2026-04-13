# Payment Service

Асинхронный микросервис обработки платежей, построенный на **FastAPI** + **SQLAlchemy async** + **RabbitMQ**. Реализует паттерн **Transactional Outbox** для надёжной доставки событий и **Webhook Sender** с автоматическими повторными попытками.

---

## Содержание

- [Архитектура](#архитектура)
- [Стек технологий](#стек-технологий)
- [Структура проекта](#структура-проекта)
- [API](#api)
- [Переменные окружения](#переменные-окружения)
- [Запуск локально](#запуск-локально)
- [Запуск тестов](#запуск-тестов)
- [Миграции базы данных](#миграции-базы-данных)
- [Компоненты системы](#компоненты-системы)

---

## Архитектура

Сервис состоит из четырёх независимых процессов, которые можно масштабировать отдельно:

```
         ┌─────────────────────────────────────────────────────┐
         │                     Client                          │
         └───────────────────────┬─────────────────────────────┘
                                 │  POST /api/v1/payments
                                 ▼
         ┌─────────────────────────────────────────────────────┐
         │                   API (FastAPI)                     │
         │  • Создание платежа                                 │
         │  • Получение статуса                                │
         │  • Запись Payment + OutboxEvent в одной транзакции  │
         └───────────────────────┬─────────────────────────────┘
                                 │
                    ┌────────────┘
                    ▼
         ┌──────────────────┐      publishes      ┌──────────────────────┐
         │  Outbox Publisher│ ──────────────────► │   RabbitMQ           │
         │  (фоновый loop)  │                     │   Exchange: payments │
         └──────────────────┘                     │   Queue: payments.new│
                                                  └──────────┬───────────┘
                                                             │ consumes
                                                             ▼
         ┌─────────────────────────────────────────────────────┐
         │                Consumer (FastStream)                │
         │  • Эмулирует платёжный шлюз (configurable rate)     │
         │  • Обновляет статус: PENDING → SUCCEEDED / FAILED   │
         │  • Создаёт запись WebhookDelivery                   │
         └───────────────────────┬─────────────────────────────┘
                                 │
                                 ▼
         ┌─────────────────────────────────────────────────────┐
         │              Webhook Sender (фоновый loop)          │
         │  • Шлёт HTTP POST на webhook_url клиента            │
         │  • Повторные попытки с экспоненциальным backoff     │
         │  • Настраиваемое максимальное число попыток         │
         └─────────────────────────────────────────────────────┘
```

### Жизненный цикл платежа

```
PENDING ──► (consumer) ──► SUCCEEDED
                      └──► FAILED
```

| Статус      | Описание                                        |
|-------------|-------------------------------------------------|
| `pending`   | Платёж принят, ожидает обработки                |
| `succeeded` | Платёж успешно проведён                         |
| `failed`    | Платёж отклонён платёжным шлюзом                |

---

## Стек технологий

| Компонент         | Технология                      |
|-------------------|---------------------------------|
| Web-фреймворк     | FastAPI 0.135+                  |
| ORM               | SQLAlchemy 2.0 (async)          |
| База данных       | PostgreSQL (asyncpg driver)     |
| Брокер сообщений  | RabbitMQ (FastStream)           |
| Миграции          | Alembic                         |
| HTTP-клиент       | httpx (async)                   |
| Retry-логика      | tenacity                        |
| Конфигурация      | pydantic-settings               |
| Сервер            | Uvicorn                         |
| Менеджер пакетов  | uv                              |
| Линтер/форматтер  | Ruff                            |
| Тесты             | pytest + pytest-asyncio         |

---

## Структура проекта

```
payment-service/
├── src/
│   └── payment_service/
│       ├── main.py              # FastAPI приложение
│       ├── __main__.py          # CLI точка входа
│       ├── config.py            # Настройки через pydantic-settings
│       ├── consumer.py          # RabbitMQ consumer (обработка платежей)
│       ├── api/
│       │   ├── deps.py          # Зависимости (аутентификация по API-ключу)
│       │   └── v1/
│       │       ├── payments.py  # Роутер платежей
│       │       └── schemas.py   # Pydantic-схемы запросов/ответов
│       ├── domain/
│       │   ├── enums.py         # PaymentStatus, CurrencyCode, EventType
│       │   └── models.py        # SQLAlchemy модели (Payment, OutboxEvent, WebhookDelivery)
│       ├── infrastructure/
│       │   ├── database.py      # Async engine, сессия
│       │   ├── message_queue.py # RabbitMQ broker, exchanges, queues
│       │   ├── outbox.py        # Outbox publisher loop
│       │   ├── webhook_sender.py# Webhook delivery loop с ретраями
│       │   └── repositories/
│       │       ├── payment.py
│       │       ├── outbox_event.py
│       │       └── webhook_delivery.py
│       └── services/
│           └── payment.py       # Бизнес-логика создания/получения платежей
├── tests/
│   ├── conftest.py              # Фикстуры pytest (БД, сессия, клиент)
│   ├── factories.py             # Factory Boy фабрики
│   ├── api/v1/                  # Тесты API эндпоинтов
│   ├── consumer/                # Тесты consumer
│   ├── infrastructure/          # Тесты outbox, webhook sender, репозиториев
│   └── services/                # Тесты бизнес-логики
├── alembic/
│   ├── env.py
│   └── versions/                # Миграции БД
├── deploy/
│   ├── Dockerfile
│   ├── test.Dockerfile
│   ├── docker-compose.base.yml
│   ├── docker-compose.local.yml
│   ├── docker-compose.prod.yml
│   ├── docker-compose.test.yml
│   ├── entrypoint.sh
│   └── .env.example
├── pyproject.toml
└── alembic.ini
```

---

## API

### Аутентификация

Все запросы к `/api/v1/payments` требуют заголовок:

```
X-API-Key: <your-api-key>
```

### Эндпоинты

#### `POST /api/v1/payments/` — Создать платёж

Принимает платёж в обработку. Возвращает `202 Accepted` сразу, не ожидая результата от шлюза.

**Обязательные заголовки:**

| Заголовок         | Описание                                               |
|-------------------|--------------------------------------------------------|
| `X-API-Key`       | API-ключ для аутентификации                            |
| `Idempotency-Key` | Уникальный ключ для предотвращения дублирования запросов |

**Тело запроса:**

```json
{
  "amount": "150.00",
  "currency": "usd",
  "description": "Оплата заказа #123",
  "metadata": { "order_id": "123" },
  "webhook_url": "https://example.com/webhooks/payment"
}
```

| Поле          | Тип      | Обязательное | Описание                              |
|---------------|----------|:------------:|---------------------------------------|
| `amount`      | Decimal  | да           | Сумма > 0, до 2 знаков после запятой  |
| `currency`    | string   | да           | `usd`, `eur`, `rub`                   |
| `description` | string   | нет          | До 500 символов                       |
| `metadata`    | object   | нет          | Произвольные метаданные               |
| `webhook_url` | string   | да           | Валидный HTTP/HTTPS URL               |

**Ответ `202 Accepted`:**

```json
{
  "payment_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "created_at": "2026-04-13T10:00:00Z"
}
```

---

#### `GET /api/v1/payments/{payment_id}` — Получить платёж

**Ответ `200 OK`:**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "succeeded",
  "amount": "150.00",
  "currency": "usd",
  "description": "Оплата заказа #123",
  "webhook_url": "https://example.com/webhooks/payment",
  "created_at": "2026-04-13T10:00:00Z",
  "processed_at": "2026-04-13T10:00:05Z"
}
```

---

#### `GET /health` — Проверка состояния сервиса

```json
{ "status": "ok" }
```

---

## Переменные окружения

Скопируйте `.env.example` в `.env` и заполните значения:

```bash
cp deploy/.env.example .env
```

| Переменная                    | Описание                                           | По умолчанию |
|-------------------------------|----------------------------------------------------|:------------:|
| `API_KEY`                     | Секретный ключ для аутентификации запросов         | —            |
| `DATABASE_URL`                | DSN PostgreSQL (`postgresql+asyncpg://...`)        | —            |
| `RABBITMQ_URL`                | URL RabbitMQ (`amqp://...`)                        | —            |
| `PAYMENT_GATEWAY_SUCCESS_RATE`| Вероятность успеха платежа (0.0 – 1.0)            | `0.9`        |
| `WEBHOOK_MAX_RETRIES`         | Максимальное число попыток доставки вебхука        | `3`          |
| `EXCHANGE_NAME`               | Имя RabbitMQ exchange                              | `payments`   |
| `PAYMENTS_NEW_QUEUE_NAME`     | Очередь новых платежей                             | `payments.new` |
| `PAYMENTS_DLQ_QUEUE_NAME`     | Dead-letter очередь                                | `payments.dlq` |
| `PAYMENTS_DLX_QUEUE_NAME`     | Dead-letter exchange                               | `payments.dlx` |
| `POSTGRES_USER`               | Пользователь PostgreSQL (для docker-compose)       | —            |
| `POSTGRES_PASSWORD`           | Пароль PostgreSQL (для docker-compose)             | —            |
| `POSTGRES_DB`                 | Имя базы данных (для docker-compose)               | —            |
| `RABBITMQ_USER`               | Пользователь RabbitMQ (для docker-compose)         | —            |
| `RABBITMQ_PASSWORD`           | Пароль RabbitMQ (для docker-compose)               | —            |

---

## Запуск локально

### Требования

- [Docker](https://docs.docker.com/get-docker/) и Docker Compose
- (опционально) [uv](https://docs.astral.sh/uv/) для локальной разработки без Docker

### Через Docker Compose

```bash
# 1. Настройте переменные окружения
cp deploy/.env.example .env
# Отредактируйте .env при необходимости

# 2. Запустите все сервисы
docker compose -f deploy/docker-compose.local.yml --env-file .env up --build
```

Будут подняты:
- **PostgreSQL** — база данных
- **RabbitMQ** — брокер сообщений (UI: http://localhost:15672)
- **Redis** — (инфраструктура)
- **api** — FastAPI сервер на http://localhost:8000 (с `--reload`)
- **consumer** — обработчик сообщений из RabbitMQ
- **outbox** — publisher событий из outbox-таблицы в RabbitMQ
- **webhook-sender** — доставка вебхуков

### Через uv (только сервис, без инфраструктуры)

```bash
# Установка зависимостей
uv sync

# Запуск API-сервера
uv run python -m payment_service api

# Запуск consumer
uv run python -m payment_service consumer

# Запуск outbox publisher
uv run python -m payment_service outbox

# Запуск webhook sender
uv run python -m payment_service webhook-sender
```

### Интерактивная документация API

После запуска доступна по адресу: http://localhost:8000/docs

---

## Запуск тестов

### Через Docker Compose (рекомендуется)

```bash
docker compose -f deploy/docker-compose.test.yml --env-file .env up --build --abort-on-container-exit
```

Поднимает тестовую базу данных и RabbitMQ, прогоняет полный набор тестов.

### Локально через uv

```bash
# Установка зависимостей включая dev
uv sync --group dev

# Запустить все тесты
uv run pytest

# С подробным выводом
uv run pytest -v

# Отдельные группы тестов
uv run pytest tests/api/
uv run pytest tests/services/
uv run pytest tests/infrastructure/
```

### Линтинг и форматирование

```bash
# Проверка кода
uv run ruff check .

# Автоисправление
uv run ruff check --fix .

# Форматирование
uv run ruff format .

# Проверка типов
uv run mypy src/
```

---

## Миграции базы данных

Проект использует **Alembic** с поддержкой async (asyncpg).

```bash
# Применить все миграции
alembic upgrade head

# Откатить последнюю миграцию
alembic downgrade -1

# Сгенерировать новую миграцию
alembic revision --autogenerate -m "описание изменений"

# История миграций
alembic history
```

> При запуске через Docker (`api` или `migrate` сервисы) миграции применяются автоматически в `entrypoint.sh`.

### Схема базы данных

**`payments`** — основная таблица платежей:

| Колонка           | Тип           | Описание                    |
|-------------------|---------------|-----------------------------|
| `id`              | UUID (PK)     | Идентификатор платежа       |
| `idempotency_key` | VARCHAR (UQ)  | Ключ идемпотентности        |
| `status`          | ENUM          | `pending/succeeded/failed`  |
| `amount`          | NUMERIC(18,2) | Сумма платежа               |
| `currency`        | VARCHAR       | Код валюты                  |
| `description`     | TEXT          | Описание                    |
| `webhook_url`     | TEXT          | URL для уведомления         |
| `metadata`        | JSONB         | Произвольные данные         |
| `created_at`      | TIMESTAMPTZ   | Время создания              |
| `processed_at`    | TIMESTAMPTZ   | Время обработки             |

**`outbox_events`** — таблица исходящих событий (Outbox pattern):

| Колонка        | Тип         | Описание                     |
|----------------|-------------|------------------------------|
| `id`           | UUID (PK)   | Идентификатор события        |
| `aggregate_id` | UUID        | ID связанного платежа        |
| `event_type`   | VARCHAR     | Тип события                  |
| `payload`      | JSONB       | Данные события               |
| `published_at` | TIMESTAMPTZ | Время публикации (null=ожидает)|

**`webhook_deliveries`** — история доставки вебхуков:

| Колонка           | Тип         | Описание                      |
|-------------------|-------------|-------------------------------|
| `id`              | UUID (PK)   | Идентификатор доставки        |
| `event_id`        | UUID (FK)   | Ссылка на `payments.id`       |
| `webhook_url`     | TEXT        | URL назначения                |
| `attempt_number`  | INTEGER     | Номер попытки                 |
| `success`         | BOOLEAN     | Результат доставки            |
| `response_status` | INTEGER     | HTTP-статус ответа            |
| `response_body`   | TEXT        | Тело ответа                   |
| `duration_ms`     | INTEGER     | Время выполнения запроса      |
| `delivered_at`    | TIMESTAMPTZ | Время попытки доставки        |

---

## Компоненты системы

### Transactional Outbox

Платёж и событие `payment_created` сохраняются в БД в **одной транзакции**. Это гарантирует отсутствие потери событий даже при сбое брокера сообщений.

```
API → [BEGIN TRANSACTION]
        → INSERT INTO payments
        → INSERT INTO outbox_events
      [COMMIT]

Outbox loop → SELECT unpublished events
            → PUBLISH to RabbitMQ
            → UPDATE outbox_events SET published_at = now()
```

### Consumer и Dead Letter Queue

Consumer подписан на очередь `payments.new`. При ошибках обработки сообщение попадает в DLQ (`payments.dlq`), откуда обрабатывается отдельным subscriber'ом с логированием.

### Webhook Sender

Отправка вебхуков выполняется с **экспоненциальным backoff** и конфигурируемым числом попыток (`WEBHOOK_MAX_RETRIES`). Каждая попытка записывается в таблицу `webhook_deliveries` с HTTP-статусом и временем выполнения.

### Идемпотентность API

При повторном запросе с тем же `Idempotency-Key` возвращается уже созданный платёж без дублирования записей.
