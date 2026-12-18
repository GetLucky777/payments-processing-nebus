# Payments Processing

Асинхронный микросервис процессинга платежей. Сервис принимает платёж по HTTP, сохраняет его и через Transactional Outbox публикует событие в RabbitMQ. Отдельный consumer эмулирует обработку платежа платёжным шлюзом, записывает результат в базу и отправляет клиенту webhook. Сообщения, которые не удалось обработать за 3 попытки, попадают в Dead Letter Queue.

## Содержание

- [Возможности](#возможности)
- [Стек](#стек)
- [Быстрый старт](#быстрый-старт)
- [Примеры запросов](#примеры-запросов)
- [Как это работает](#как-это-работает)
- [Архитектура](#архитектура)
- [Dependency Injection](#dependency-injection)
- [Гарантии доставки](#гарантии-доставки)
- [RabbitMQ: очереди и DLQ](#rabbitmq-очереди-и-dlq)
- [Конфигурация](#конфигурация)
- [Локальная разработка](#локальная-разработка)
- [Тесты](#тесты)
- [Качество кода](#качество-кода)
- [Структура проекта](#структура-проекта)
- [Ограничения и компромиссы](#ограничения-и-компромиссы)

## Возможности

- `POST /api/v1/payments` — создание платежа с обязательным `Idempotency-Key`, ответ `202 Accepted`.
- `GET /api/v1/payments/{payment_id}` — детальная информация о платеже.
- Статическая аутентификация по заголовку `X-API-Key` на всех эндпоинтах.
- Transactional Outbox: платёж и событие о нём записываются в одной транзакции.
- Consumer очереди `payments.new`: эмуляция шлюза (2–5 секунд, 90% успеха), обновление статуса, webhook.
- Повторы обработки сообщения: 3 попытки с экспоненциальной задержкой (1 с, 2 с).
- Dead Letter Queue `payments.new.dlq` для сообщений, не обработанных после всех попыток.
- Миграции Alembic, запуск всего окружения одной командой через Docker Compose.

## Стек

| Назначение | Технология |
|---|---|
| Язык | Python 3.14 |
| HTTP API | FastAPI, Pydantic v2 |
| База данных | PostgreSQL 18, SQLAlchemy 2.0 (async, asyncpg) |
| Миграции | Alembic, alembic-postgresql-enum |
| Брокер сообщений | RabbitMQ 4, FastStream |
| Dependency Injection | Dishka (интеграции с FastAPI и FastStream) |
| HTTP-клиент для webhook | aiohttp |
| Повторы | tenacity |
| Настройки | pydantic-settings |
| Тесты | pytest, pytest-asyncio, testcontainers, polyfactory, httpx |
| Линтеры и типы | ruff, ty, pre-commit |
| Пакетный менеджер | uv |

## Быстрый старт

Нужны Docker и Docker Compose.

```bash
cp .env.example .env
# при желании поменяйте API__KEY в .env
docker compose up -d --build
```

Поднимутся пять сервисов:

| Сервис | Что делает | Порт |
|---|---|---|
| `postgres` | база данных | `5432` |
| `rabbitmq` | брокер, management UI | `5672`, `15672` |
| `migrations` | `alembic upgrade head`, завершается после применения | — |
| `api` | HTTP API (uvicorn) | `8000` |
| `consumer` | обработка очереди и публикация outbox (FastStream) | — |

`api` и `consumer` стартуют только после успешных миграций, `consumer` ещё и ждёт healthcheck RabbitMQ.

Проверить, что всё запустилось:

```bash
docker compose ps
docker compose logs -f consumer
```

Полезные адреса:

- Swagger UI: <http://localhost:8000/docs>
- RabbitMQ Management: <http://localhost:15672> (логин и пароль — `BROKER__USER` / `BROKER__PASSWORD` из `.env`)

Остановить окружение:

```bash
docker compose down        # с сохранением данных
docker compose down -v     # вместе с данными PostgreSQL и RabbitMQ
```

> Если RabbitMQ уже создавал очередь `payments.new` в старой версии проекта (без dead letter exchange), consumer упадёт при старте с `PRECONDITION_FAILED`: RabbitMQ не позволяет переобъявить очередь с другими аргументами. Удалите очередь в management UI или выполните `docker compose down -v`.

## Примеры запросов

В примерах ключ API — `change-me` из `.env.example`.

### Создание платежа

```bash
curl -i -X POST http://localhost:8000/api/v1/payments \
  -H "X-API-Key: change-me" \
  -H "Idempotency-Key: order-42" \
  -H "Content-Type: application/json" \
  -d '{
    "amount": "1500.00",
    "currency": "RUB",
    "description": "Оплата заказа #42",
    "metadata": {"order_id": 42},
    "webhook_url": "https://example.com/webhooks/payments"
  }'
```

```http
HTTP/1.1 202 Accepted
content-type: application/json

{
  "payment_id": "01a28a84-6b19-70fe-acfe-0b84901157ad",
  "status": "pending",
  "created_at": "2026-12-18T18:57:43.705443Z"
}
```

Поля тела запроса:

| Поле | Тип | Ограничения |
|---|---|---|
| `amount` | decimal (строка или число) | больше 0, до 18 цифр, до 2 знаков после запятой |
| `currency` | строка | `RUB`, `USD`, `EUR` |
| `description` | строка | обязательное |
| `metadata` | объект | обязательное, произвольный JSON-объект |
| `webhook_url` | строка | корректный HTTP(S) URL |

Заголовок `Idempotency-Key` обязателен, длина от 1 до 255 символов.

### Повтор с тем же ключом идемпотентности

Повторный запрос с тем же `Idempotency-Key` не создаёт новый платёж и не публикует новое событие. Сервис возвращает уже существующий платёж — тот же `payment_id` и его текущий статус:

```bash
curl -s -X POST http://localhost:8000/api/v1/payments \
  -H "X-API-Key: change-me" \
  -H "Idempotency-Key: order-42" \
  -H "Content-Type: application/json" \
  -d '{"amount": "1500.00", "currency": "RUB", "description": "Оплата заказа #42", "metadata": {}, "webhook_url": "https://example.com/webhooks/payments"}'
```

```json
{
  "payment_id": "01a28a84-6b19-70fe-acfe-0b84901157ad",
  "status": "succeeded",
  "created_at": "2026-12-18T18:57:43.705443Z"
}
```

### Получение платежа

```bash
curl -s http://localhost:8000/api/v1/payments/01a28a84-6b19-70fe-acfe-0b84901157ad \
  -H "X-API-Key: change-me"
```

```json
{
  "payment_id": "01a28a84-6b19-70fe-acfe-0b84901157ad",
  "amount": "1500.00",
  "currency": "RUB",
  "description": "Оплата заказа #42",
  "metadata": {"order_id": 42},
  "status": "succeeded",
  "idempotency_key": "order-42",
  "webhook_url": "https://example.com/webhooks/payments",
  "created_at": "2026-12-18T18:57:43.705443Z",
  "processed_at": "2026-12-18T18:57:46.750120Z"
}
```

### Webhook

После обработки платежа consumer отправляет `POST` на `webhook_url`:

```json
{
  "payment_id": "01a28a84-6b19-70fe-acfe-0b84901157ad",
  "status": "succeeded",
  "amount": "1500.00",
  "currency": "RUB",
  "processed_at": "2026-12-18T18:57:46.750120+00:00"
}
```

`status` — `succeeded` или `failed`. Доставка считается успешной при ответе `2xx`. Webhook может прийти повторно (см. [гарантии доставки](#гарантии-доставки)), поэтому получателю стоит обрабатывать его идемпотентно по `payment_id`.

Чтобы увидеть webhook локально, можно поднять простой приёмник в сети compose:

```bash
docker compose run -d --rm --no-deps --name webhook-receiver api python -c "
from aiohttp import web
async def handle(request):
    print('WEBHOOK', await request.text(), flush=True)
    return web.Response()
app = web.Application()
app.router.add_post('/hook', handle)
web.run_app(app, port=8080, print=None)
"
```

и создать платёж с `"webhook_url": "http://webhook-receiver:8080/hook"`. Полученные уведомления видны в `docker logs webhook-receiver`. Остановить приёмник: `docker stop webhook-receiver`.

### Ошибки

| Код | Когда | Тело |
|---|---|---|
| `401` | нет `X-API-Key` или ключ неверный | `{"detail": "Invalid API key"}` |
| `404` | платёж не найден | `{"detail": "Payment not found"}` |
| `422` | невалидное тело, заголовок или `payment_id` | стандартная ошибка валидации FastAPI |
| `503` | база данных недоступна | `{"detail": "Service temporarily unavailable"}` |

```bash
curl -s http://localhost:8000/api/v1/payments/01a28a84-6b19-70fe-acfe-0b84901157ad
# {"detail":"Invalid API key"}
```

## Как это работает

```
 клиент                 api                    PostgreSQL                  consumer                   RabbitMQ
   │  POST /payments     │                         │                          │                          │
   │────────────────────▶│  INSERT payments        │                          │                          │
   │                     │  INSERT outbox          │                          │                          │
   │                     │  COMMIT (одна транзакция)                          │                          │
   │◀────── 202 ─────────│────────────────────────▶│                          │                          │
   │                     │                         │  SELECT outbox           │                          │
   │                     │                         │◀─────────────────────────│ (фоновая задача)         │
   │                     │                         │                          │ publish payments.new     │
   │                     │                         │                          │─────────────────────────▶│
   │                     │                         │  UPDATE outbox           │                          │
   │                     │                         │◀─────────────────────────│ published_at = now()     │
   │                     │                         │                          │◀──── handle_new_payment ─│
   │                     │                         │                          │ шлюз 2–5 с, 90% успеха   │
   │                     │                         │  UPDATE payments         │                          │
   │                     │                         │◀─────────────────────────│ succeeded / failed       │
   │◀──────────────────────────── webhook POST ───────────────────────────────│                          │
```

1. **Приём платежа (`api`).** `CreatePayment` в одной транзакции записывает платёж со статусом `pending` и сообщение в таблицу `outbox`. Клиент сразу получает `202`, обработка идёт асинхронно.
2. **Публикация (`consumer`, фоновая задача `OutboxPublishingTask`).** Раз в `OUTBOX__POLL_INTERVAL` секунд задача берёт до `OUTBOX__BATCH_SIZE` неопубликованных сообщений, публикует их в RabbitMQ и отмечает `published_at`. Если пачка была полной, следующая берётся сразу, без паузы.
3. **Обработка (`consumer`, подписчик `payments.new`).** `handle_new_payment`:
   - `ProcessPayment` проверяет, что платёж ещё `pending`, вызывает шлюз **вне транзакции**, затем под `SELECT ... FOR UPDATE` переводит платёж в `succeeded` или `failed`;
   - `SendPaymentWebhook` отправляет уведомление, если платёж в итоговом статусе.
4. **Ошибки.** При `DatabaseError` или `WebhookError` обработчик повторяется целиком, до 3 попыток. Если последняя попытка не удалась, FastStream отклоняет сообщение, и RabbitMQ перекладывает его в DLQ.

Почему публикация outbox живёт в `consumer`, а не в `api` или отдельном сервисе: `consumer` и так держит соединение с RabbitMQ, а `api` остаётся без зависимости от брокера и отвечает, даже если RabbitMQ недоступен.

## Архитектура

Проект построен по принципам чистой архитектуры. Код разделён на слои, зависимости направлены только внутрь — к домену:

```
presentation ──▶ application ──▶ domain
      │               ▲
      ▼               │ (реализует протоколы)
     ioc ───▶ infrastructure
```

| Слой | Каталог | Что внутри | От чего зависит |
|---|---|---|---|
| Domain | `src/domain` | сущность `Payment`, value object `Money`, перечисления `Currency` и `PaymentStatus`, доменные ошибки | ни от чего |
| Application | `src/application` | use case'ы, протоколы (порты) репозиториев, Unit of Work, шлюза, публикатора, отправителя webhook, DTO, ошибки приложения | только от domain |
| Infrastructure | `src/infrastructure` | реализации протоколов: SQLAlchemy-модели и репозитории, Unit of Work, миграции Alembic, публикатор FastStream, топология RabbitMQ, эмулятор шлюза, отправитель webhook на aiohttp | от application и domain |
| Presentation | `src/presentation` | HTTP (роутеры, схемы, аутентификация, обработчики ошибок) и AMQP (обработчик сообщений, схема сообщения, фоновая задача outbox) | от application |
| IoC | `src/ioc` | провайдеры Dishka: связывают протоколы с реализациями | от всех слоёв |

Точки входа — `src/app.py` (`create_production_app` для API) и `src/consumer.py` (`create_production_consumer_app` для consumer). Они собирают контейнер из провайдеров и подключают его к FastAPI или FastStream.

### Domain

- **`Payment`** — сущность платежа. Создаётся через `Payment.create(...)` в статусе `pending` с идентификатором UUIDv7 (сортируется по времени). Статус меняется только методами `mark_succeeded(now)` и `mark_failed(now)`, и только из `pending`: попытка завершить уже завершённый платёж бросает `InvalidStatusTransitionError`.
- **`Money`** — неизменяемый value object: сумма и валюта вместе. Ограничения на сумму (больше 0, не больше двух знаков после запятой) проверяются схемой запроса в presentation и типом `Numeric(18, 2)` в базе.
- Время передаётся в доменные методы явно (`now`), поэтому домен не зависит от системных часов и легко тестируется.

### Application

Use case'ы — единственное место бизнес-сценариев. Каждый получает зависимости через конструктор и работает только с протоколами:

| Use case | Что делает |
|---|---|
| `CreatePayment` | создаёт платёж и сообщение outbox в одной транзакции; для известного ключа идемпотентности возвращает существующий платёж |
| `GetPayment` | возвращает платёж или бросает `PaymentNotFoundError` |
| `PublishOutboxMessages` | публикует пачку сообщений outbox и отмечает их опубликованными |
| `ProcessPayment` | проводит платёж через шлюз и сохраняет результат |
| `SendPaymentWebhook` | отправляет webhook по завершённому платежу |

Протоколы (`typing.Protocol`):

| Протокол | Реализация |
|---|---|
| `UnitOfWork` | `SqlAlchemyUnitOfWork` |
| `PaymentRepository`, `OutboxRepository` | репозитории на SQLAlchemy |
| `MessagePublisher` | `FastStreamMessagePublisher` |
| `PaymentGateway` | `EmulatedPaymentGateway` |
| `WebhookSender` | `AiohttpWebhookSender` |

Ошибки инфраструктуры переводятся в ошибки приложения на границе слоя: ошибки SQLAlchemy — в `DatabaseError` (нарушение уникальности ключа идемпотентности — в `PaymentAlreadyExistsError`), ошибки AMQP — в `BrokerError`, сетевые ошибки и ответы не `2xx` — в `WebhookError`. Благодаря этому use case'ы и presentation ничего не знают об SQLAlchemy, aio-pika или aiohttp.

### Unit of Work

`UnitOfWork` — асинхронный контекстный менеджер, который открывает сессию и даёт доступ к репозиториям `payments` и `outbox`. Изменения фиксируются только явным `commit()`; при выходе из блока без коммита или при исключении транзакция откатывается. Именно UoW даёт атомарность записи платежа и сообщения outbox.

### Presentation

- **HTTP.** Роутер только переводит HTTP в вызов use case'а и обратно: валидирует тело и заголовки схемами Pydantic, собирает DTO, формирует ответ. Ошибки приложения превращаются в HTTP-коды в одном месте — `setup_error_handlers`.
- **AMQP.** Обработчик `handle_new_payment` вызывает два use case'а и отвечает за политику повторов. `OutboxPublishingTask` — фоновая задача с корректной остановкой: при завершении consumer она дожидается текущей пачки, а пауза между пачками прерывается сразу.

## Dependency Injection

Зависимости собирает [Dishka](https://github.com/reagento/dishka). Контейнер создаёт `make_container(*providers, settings, broker=None)`; настройки и брокер передаются в контекст контейнера.

Правило проекта: из контейнера всегда запрашивается **протокол**, а не реализация (`container.get(PaymentRepository)`, а не `container.get(SqlAlchemyPaymentRepository)`). Так подмена реализации в тестах не требует менять вызывающий код.

### Провайдеры

| Провайдер | Что предоставляет | Scope |
|---|---|---|
| `SettingsProvider` | `Settings` из контекста и отдельные секции настроек | APP |
| `DatabaseProvider` | `AsyncEngine`, `async_sessionmaker` | APP |
|  | `UnitOfWork` | REQUEST |
| `BrokerProvider` | `RabbitBroker` из контекста | APP |
|  | `MessagePublisher` | APP |
| `PaymentsProvider` | `CreatePayment`, `GetPayment` | REQUEST |
| `OutboxProvider` | `PublishOutboxMessages` | REQUEST |
| `GatewayProvider` | `PaymentGateway` (эмулятор) | APP |
| `ProcessingProvider` | `ProcessPayment`, `SendPaymentWebhook` | REQUEST |
| `WebhookProvider` | `aiohttp.ClientSession` с таймаутом, закрывается вместе с контейнером | APP |
|  | `WebhookSender` | APP |

- **APP** — один объект на всё время жизни процесса (движок БД, HTTP-сессия, брокер).
- **REQUEST** — новый объект на каждый HTTP-запрос или сообщение из очереди (Unit of Work, use case'ы).

### Сборка приложений

Каждая точка входа явно перечисляет нужные ей провайдеры:

```python
# src/app.py
make_container(
    SettingsProvider(), DatabaseProvider(), PaymentsProvider(),
    settings=Settings(),
)

# src/consumer.py
make_container(
    SettingsProvider(), DatabaseProvider(), BrokerProvider(),
    PaymentsProvider(), OutboxProvider(), GatewayProvider(),
    ProcessingProvider(), WebhookProvider(),
    settings=settings, broker=broker,
)
```

`api` не получает провайдеров брокера, шлюза и webhook — им там нечего делать.

- **FastAPI:** `setup_dishka(container, app)` и `route_class=DishkaRoute`; зависимости в обработчиках помечаются `FromDishka[...]`. Контейнер закрывается в `lifespan` приложения.
- **FastStream:** `setup_dishka(container, app, auto_inject=True, finalize_container=True)` из `dishka-faststream`; контейнер закрывается после остановки брокера.

### Тестовые провайдеры

В юнит-тестах `DatabaseProvider`, `BrokerProvider`, `GatewayProvider` и `WebhookProvider` заменяются фейковыми (`tests/unit/fakes.py`), а провайдеры use case'ов остаются настоящими. Тесты HTTP API и обработчика сообщений проходят через ту же сборку DI, что и продакшен, но без базы, брокера и сети.

## Гарантии доставки

### Transactional Outbox

Проблема двойной записи: если сохранить платёж в базу и затем опубликовать событие в RabbitMQ, падение между этими шагами оставит платёж, о котором никто не узнает. Или наоборот — событие о платеже, которого нет.

Решение: событие пишется в таблицу `outbox` **в той же транзакции**, что и платёж. Либо есть оба, либо ни одного. Отдельная фоновая задача публикует сообщения из outbox в RabbitMQ:

- выбирает неопубликованные сообщения с блокировкой `FOR UPDATE SKIP LOCKED` — несколько экземпляров consumer не публикуют одно и то же сообщение одновременно;
- публикует каждое с `persist=True` (сообщение переживает перезапуск RabbitMQ) через канал с publisher confirms и `on_return_raises=True` — сообщение, которое брокеру некуда положить, считается ошибкой;
- отмечает `published_at` и коммитит;
- если брокер упал посреди пачки, уже отправленные сообщения всё равно отмечаются и коммитятся, а остальные остаются на следующую итерацию.

Неопубликованные сообщения выбираются по частичному индексу (`WHERE published_at IS NULL`), так что выборка не замедляется по мере роста таблицы.

Гарантия — **at-least-once**: если процесс упадёт после публикации, но до коммита отметки, сообщение будет опубликовано ещё раз. Поэтому обработчик сообщений идемпотентен.

### Идемпотентность

- **Приём платежа.** Ключ `Idempotency-Key` уникален на уровне базы (unique constraint). Повторный запрос с тем же ключом возвращает существующий платёж. При одновременных запросах с одним ключом один из них получит нарушение уникальности при коммите; use case перехватывает его (`PaymentAlreadyExistsError`) и возвращает платёж, созданный конкурентом. Дубль платежа невозможен.
- **Обработка сообщения.** Повторное сообщение о платеже, который уже не `pending`, не меняет его статус и не вызывает шлюз повторно. Финальный переход статуса выполняется под `SELECT ... FOR UPDATE` с повторной проверкой статуса: если два обработчика проводят один платёж одновременно, статус запишет только первый.
- **Webhook.** Отправляется при каждой обработке сообщения по завершённому платежу, то есть тоже at-least-once.

### Почему шлюз вызывается вне транзакции

Вызов шлюза занимает секунды. Держать всё это время транзакцию и блокировку строки — значит занимать соединения пула и блокировать чтения платежа под `FOR UPDATE`. Поэтому `ProcessPayment` работает в три шага: короткая транзакция на чтение, вызов шлюза без транзакции, короткая транзакция с `FOR UPDATE` на запись результата.

### Повторы

`handle_new_payment` оборачивает всю обработку в `tenacity.AsyncRetrying`:

| Параметр | Значение |
|---|---|
| Повторяемые ошибки | `DatabaseError`, `WebhookError` |
| Попыток | `RETRY__ATTEMPTS` (по умолчанию 3) |
| Задержки | экспоненциальные от `RETRY__INITIAL_DELAY`: 1 с, затем 2 с |
| После последней попытки | исключение пробрасывается, сообщение уходит в DLQ |

Остальные ошибки (`PaymentNotFoundError`, невалидное сообщение) не повторяются: повтор их не исправит, сообщение сразу уходит в DLQ.

Повторяется обработчик целиком, а не отдельные операции, — у сервиса одна понятная политика «3 попытки, потом DLQ». Повтор из-за недоставленного webhook не вызывает шлюз ещё раз: `ProcessPayment` видит, что платёж уже обработан, и сразу переходит к отправке.

Каждый повтор пишется в лог:

```
WARNING ... Retrying payment 01a28a84-... in 1 seconds as it raised WebhookError: .
```

## RabbitMQ: очереди и DLQ

```
                          ┌──────────────────────┐
 outbox ──publish──▶      │  payments.new        │──▶ handle_new_payment
 (default exchange)       │  durable             │
                          │  x-dead-letter-...   │
                          └──────────┬───────────┘
                                     │ reject (после 3 попыток)
                                     ▼
                          ┌──────────────────────┐
                          │  payments.dlx        │  direct, durable
                          └──────────┬───────────┘
                                     │ routing key payments.new.dlq
                                     ▼
                          ┌──────────────────────┐
                          │  payments.new.dlq    │  durable
                          └──────────────────────┘
```

- `payments.new` — durable-очередь новых платежей с аргументами `x-dead-letter-exchange=payments.dlx` и `x-dead-letter-routing-key=payments.new.dlq`.
- `payments.dlx` — direct exchange для «мёртвых» сообщений.
- `payments.new.dlq` — durable-очередь, куда попадают отклонённые сообщения.

Сообщения в `payments.new` публикуются через default exchange (routing key = имя очереди).

Когда обработчик завершается исключением, FastStream отклоняет сообщение без возврата в очередь (политика `REJECT_ON_ERROR`), и RabbitMQ сам перекладывает его в DLX. Код приложения ничего в DLQ не публикует.

Топология описана в `src/infrastructure/broker/topology.py`. Dead letter exchange и очередь объявляются в `on_startup` consumer — **до** запуска подписчиков, чтобы сообщение, упавшее сразу после старта, не ушло в несуществующий exchange.

В заголовке `x-death` сообщения в DLQ есть исходная очередь, причина (`rejected`) и время. Посмотреть содержимое DLQ:

```bash
curl -s -u payments:payments -X POST \
  http://localhost:15672/api/queues/%2F/payments.new.dlq/get \
  -H "content-type: application/json" \
  -d '{"count": 10, "ackmode": "ack_requeue_true", "encoding": "auto"}'
```

После устранения причины (например, клиент починил webhook-эндпоинт) сообщения можно вернуть в обработку: в management UI на странице очереди `payments.new.dlq` есть раздел **Move messages**, куда указывается `payments.new`. Повторная обработка безопасна — обработчик идемпотентен.

## Конфигурация

Настройки читаются из переменных окружения и файла `.env` через pydantic-settings (`src/settings.py`). Вложенные секции разделяются `__`: `DATABASE__HOST` → `settings.database.host`.

| Переменная | По умолчанию | Описание |
|---|---|---|
| `DATABASE__USER` | — | пользователь PostgreSQL |
| `DATABASE__PASSWORD` | — | пароль PostgreSQL |
| `DATABASE__NAME` | — | имя базы |
| `DATABASE__HOST` | — | хост (в compose переопределяется на `postgres`) |
| `DATABASE__PORT` | — | порт |
| `BROKER__USER` | — | пользователь RabbitMQ (в compose создаётся с этим логином) |
| `BROKER__PASSWORD` | — | пароль RabbitMQ |
| `BROKER__HOST` | — | хост (в compose переопределяется на `rabbitmq`) |
| `BROKER__PORT` | — | порт AMQP |
| `BROKER__PAYMENTS_NEW_QUEUE` | — | очередь новых платежей (`payments.new`) |
| `BROKER__DEAD_LETTER_EXCHANGE` | — | dead letter exchange (`payments.dlx`) |
| `BROKER__PAYMENTS_DEAD_LETTER_QUEUE` | — | dead letter queue (`payments.new.dlq`) |
| `API__KEY` | — | статический ключ для заголовка `X-API-Key` |
| `OUTBOX__BATCH_SIZE` | `100` | размер пачки публикации outbox |
| `OUTBOX__POLL_INTERVAL` | `1.0` | пауза между опросами outbox, секунды |
| `WEBHOOK__TIMEOUT` | `10.0` | общий таймаут запроса webhook, секунды |
| `RETRY__ATTEMPTS` | `3` | попыток обработки сообщения |
| `RETRY__INITIAL_DELAY` | `1.0` | задержка перед второй попыткой, далее удваивается |

Переменные без значения по умолчанию обязательны: без них приложение не стартует. Числовые параметры валидируются (например, `OUTBOX__BATCH_SIZE` должен быть больше 0).

## Локальная разработка

Нужны [uv](https://docs.astral.sh/uv/) и Docker.

```bash
uv sync                                   # зависимости, включая dev
cp .env.example .env
docker compose up -d postgres rabbitmq    # только инфраструктура
uv run alembic upgrade head               # миграции
```

Запуск API и consumer локально:

```bash
uv run uvicorn src.app:create_production_app --factory --reload
uv run faststream run src.consumer:create_production_consumer_app --factory
```

Новая миграция после изменения моделей (`src/infrastructure/db/models.py`):

```bash
uv run alembic revision --autogenerate -m "описание изменения"
```

Статусы и валюты хранятся как нативные ENUM PostgreSQL; изменения их значений autogenerate подхватывает благодаря `alembic-postgresql-enum`.

## Тесты

```bash
uv run pytest                    # все тесты
uv run pytest tests/unit         # только юнит-тесты, без Docker
uv run pytest tests/integration  # интеграционные, нужен Docker
```

Всего 119 тестов: 80 юнит и 39 интеграционных.

### Юнит-тесты (`tests/unit`)

Работают без базы, брокера и сети, весь прогон занимает около секунды.

- **Фейки** (`tests/unit/fakes.py`) реализуют те же протоколы, что и инфраструктура: репозитории в памяти с семантикой транзакций (изменения видны только после `commit`, откат при выходе без коммита), Unit of Work с проверкой уникальности ключа идемпотентности, управляемые фейки шлюза, публикатора и отправителя webhook (успех или ошибка, счётчики вызовов, хуки для имитации гонок).
- **Domain** — `Money` как value object и переходы статусов `Payment`.
- **Application** — каждый use case: идемпотентность и гонка ключей в `CreatePayment`, частичная публикация outbox при сбое брокера, параллельная обработка одного платежа в `ProcessPayment`, тело webhook.
- **HTTP API** — через `httpx.AsyncClient` поверх приложения, собранного `create_app` с настоящими провайдерами use case'ов: коды ответов, валидация, аутентификация, идемпотентность, обработка ошибок.
- **AMQP** — обработчик через `TestRabbitBroker` FastStream (повторы, задержки `[1, 2]`, ошибки без повторов, сохранение статуса при недоставленном webhook) и фоновая задача outbox (пауза, обработка ошибок, быстрая остановка).
- **Эмулятор шлюза** — задержка в диапазоне 2–5 секунд и доля успехов, с детерминированным генератором случайных чисел.

### Интеграционные тесты (`tests/integration`)

Поднимают настоящие PostgreSQL и RabbitMQ через [testcontainers](https://testcontainers-python.readthedocs.io/) (один раз на сессию), применяют миграции Alembic и используют настоящие провайдеры Dishka.

- Репозитории и Unit of Work: маппинг, уникальность ключа идемпотентности, блокировки `FOR UPDATE` и `SKIP LOCKED`, откат.
- Публикатор: сообщение действительно попадает в очередь и сохраняется на диске, отсутствие очереди превращается в `BrokerError`.
- Dead Letter Queue: упавшее сообщение оказывается в `payments.new.dlq` с заголовком `x-death`, успешное — нет.
- Отправитель webhook: настоящий HTTP-сервер aiohttp (тело, коды ответов, таймаут, недоступный адрес).

После каждого теста таблицы очищаются через `TRUNCATE`.

### Проверка тестов поломками

Ключевые места (идемпотентность, outbox, повторы, DLQ, блокировки, аутентификация) дополнительно проверялись мутациями: в код вносилась намеренная ошибка, и проверялось, что соответствующий тест падает.

## Качество кода

- **ruff** — линтер и форматтер. Правила: `E`, `W`, `F`, `I`, `B`, `UP`, `SIM`, `D` (docstring в стиле Google).
- **ty** — проверка типов.
- **pre-commit** — перед каждым коммитом запускает ruff, ruff format, ty и все тесты.

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

## Структура проекта

```
src/
├── app.py                          # сборка FastAPI: create_app, create_production_app
├── consumer.py                     # сборка FastStream: create_consumer_app, create_production_consumer_app
├── settings.py                     # настройки pydantic-settings
├── domain/
│   ├── entities.py                 # Payment
│   ├── value_objects.py            # Money
│   ├── enums.py                    # Currency, PaymentStatus
│   └── errors.py
├── application/
│   ├── use_cases/                  # CreatePayment, GetPayment, PublishOutboxMessages,
│   │                               # ProcessPayment, SendPaymentWebhook
│   ├── repository/                 # протоколы PaymentRepository, OutboxRepository
│   ├── uow.py                      # протокол UnitOfWork
│   ├── gateway.py                  # протокол PaymentGateway
│   ├── publisher.py                # протокол MessagePublisher
│   ├── webhook.py                  # протокол WebhookSender
│   ├── outbox.py                   # OutboxMessage
│   ├── dto.py
│   └── errors.py
├── infrastructure/
│   ├── db/
│   │   ├── models.py               # модели SQLAlchemy
│   │   ├── repository/             # репозитории
│   │   ├── uow.py                  # SqlAlchemyUnitOfWork
│   │   └── alembic/                # миграции
│   ├── broker/
│   │   ├── publisher.py            # FastStreamMessagePublisher
│   │   └── topology.py             # очереди, DLX, DLQ
│   ├── gateway.py                  # EmulatedPaymentGateway
│   └── webhook.py                  # AiohttpWebhookSender
├── presentation/
│   ├── http/                       # роутер, схемы, X-API-Key, обработчики ошибок
│   └── amqp/                       # обработчик сообщений, схема, фоновая задача outbox
└── ioc/                            # провайдеры Dishka и make_container
tests/
├── factories.py                    # фабрики polyfactory
├── unit/                           # юнит-тесты и фейки
└── integration/                    # тесты с testcontainers
```

## Ограничения и компромиссы

- **Повторный вызов шлюза.** Если два обработчика одновременно получили одно сообщение, или база отказала уже после ответа шлюза, шлюз может быть вызван дважды. Статус в базе всё равно запишется один раз. С эмулятором это ни на что не влияет; с настоящим шлюзом нужно передавать ему ключ идемпотентности (например, `payment_id`).
- **Webhook — at-least-once.** Клиент может получить уведомление о платеже больше одного раза, например при повторной доставке сообщения или повторе после сбоя базы. Получатель должен обрабатывать webhook идемпотентно по `payment_id`.
- **Повторы занимают обработчик.** Пока идут задержки между попытками (до 3 секунд), сообщение остаётся у обработчика. Сообщения обрабатываются параллельно, так что это не блокирует другие платежи, но при долгой недоступности базы обрабатываемые сообщения накапливаются. Альтернатива — повторы через отдельные очереди задержки с TTL; она сложнее по топологии и здесь не нужна.
- **Тело запроса при повторе ключа идемпотентности не сравнивается.** Повтор с тем же ключом, но другими данными вернёт исходный платёж без ошибки.
- **Статический API-ключ.** Один ключ из настроек для всех клиентов, без ротации и разграничения доступа — как требует задание.
- **Outbox не чистится.** Опубликованные сообщения остаются в таблице; в продакшене понадобилась бы периодическая очистка или партиционирование.
