#!/usr/bin/env python3
"""Тестовые логи NeoShop: 50 записей по подсистемам из архитектуры Лаб 1-6.

Пишет data/neoshop-logs.ndjson — один JSON-документ на строку.
Сид фиксирован, поэтому файл воспроизводится и выдача запросов в README совпадает.
Часть записей связана общим trace_id: один запрос покупателя проходит web → api → сервисы → БД.
"""
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

random.seed(8)
START = datetime(2026, 12, 12, 18, 0, 0, tzinfo=timezone.utc)
OUT = Path(__file__).resolve().parent.parent / "data" / "neoshop-logs.ndjson"


def tid():
    return "%032x" % random.getrandbits(128)


# Сквозные сценарии: один trace_id на несколько сервисов.
TRACES = [
    [  # успешный заказ
        ("INFO", "neoshop-web", "GET /checkout 200 in 182 ms, cart_id=c-77120"),
        ("INFO", "neoshop-api", "POST /api/orders accepted, user_id=u-48213, items=3, total=7480.00 RUB"),
        ("INFO", "order-service", "Order 100245 created, published OrderCreated to topic orders (partition 2)"),
        ("INFO", "picker-service", "Order 100245 assigned to picker p-17, warehouse msk-1"),
        ("INFO", "payment-gateway", "Payment for order 100245 authorized, amount=7480.00 RUB, provider=sbp"),
    ],
    [  # оплата отклонена
        ("INFO", "neoshop-api", "POST /api/orders accepted, user_id=u-10577, items=1, total=129990.00 RUB"),
        ("INFO", "order-service", "Order 100246 created, published OrderCreated to topic orders (partition 0)"),
        ("WARN", "payment-gateway", "Payment for order 100246 declined by provider: insufficient funds"),
        ("INFO", "order-service", "Order 100246 cancelled after payment decline, stock released"),
    ],
    [  # медленный запрос и таймаут
        ("INFO", "neoshop-web", "GET /catalog/smartphones 200 in 2410 ms, page=3"),
        ("WARN", "catalog-service", "Slow query 2214 ms on replica pg-replica: SELECT * FROM products WHERE category_id = 12 ORDER BY price"),
        ("WARN", "postgresql", "duration: 2214.318 ms  statement: SELECT * FROM products WHERE category_id = 12 ORDER BY price"),
    ],
    [  # ошибка оформления заказа: конфликт резерва
        ("INFO", "neoshop-web", "POST /checkout 502 in 5003 ms, cart_id=c-77391"),
        ("ERROR", "neoshop-api", "Checkout failed: upstream order-service timeout after 5000 ms, user_id=u-33102"),
        ("ERROR", "order-service", "Stock reservation conflict for sku=SKU-40417, requested=2, available=0"),
        ("ERROR", "postgresql", "could not serialize access due to concurrent update on table stock_reservations"),
    ],
    [  # проблемы с кэшем корзины
        ("ERROR", "neoshop-api", "Redis connection timeout after 1000 ms, falling back to PostgreSQL for cart c-78002"),
        ("WARN", "redis", "Client output buffer limit reached for client id=4412, closing connection"),
    ],
]

SINGLE = [
    ("INFO", "neoshop-web", "GET / 200 in 64 ms"),
    ("INFO", "neoshop-web", "GET /product/SKU-10023 200 in 91 ms"),
    ("INFO", "neoshop-web", "Static asset served from CDN cache miss: /_next/static/chunks/main.js"),
    ("INFO", "neoshop-api", "GET /api/cart 200 in 38 ms, user_id=u-48213"),
    ("INFO", "neoshop-api", "User u-50981 logged in, method=password"),
    ("WARN", "neoshop-api", "Login failed for user u-50981: invalid password, attempt 3 of 5"),
    ("WARN", "neoshop-api", "Rate limit exceeded on /api/login from 203.0.113.45, 120 requests per minute"),
    ("ERROR", "neoshop-api", "Unhandled exception in GET /api/orders/100198: NullPointerException in OrderMapper.toDto"),
    ("INFO", "search", "Reindex of products completed: 48210 documents in 41 s"),
    ("WARN", "search", "Search query took 1320 ms: q=\"зимняя куртка\", filters=size:M,color:black"),
    ("INFO", "catalog-service", "Product SKU-40417 price updated: 4990.00 -> 4590.00 RUB"),
    ("INFO", "order-service", "Order 100247 status changed: paid -> assembling"),
    ("WARN", "order-service", "Consumer lag on topic orders is 1520 messages for group picker-service"),
    ("INFO", "picker-service", "Order 100243 packed, parcel weight 2.4 kg, handed to courier"),
    ("ERROR", "picker-service", "Failed to commit Kafka offset for partition orders-1: rebalance in progress"),
    ("INFO", "postgresql", "checkpoint complete: wrote 1824 buffers (11.1%); write=26.904 s"),
    ("WARN", "postgresql", "replication slot replica1 is inactive, retained WAL 812 MB"),
    ("ERROR", "postgresql", "FATAL: password authentication failed for user \"neoshop_app\""),
    ("INFO", "redis", "Background saving terminated with success"),
    ("INFO", "wal-g", "backup-push completed: base_000000010000004A00000012, 18.2 GB in 412 s"),
    ("ERROR", "wal-g", "wal-push failed for 000000010000004A0000003C: S3 PutObject AccessDenied"),
    ("INFO", "wal-g", "wal-push uploaded 000000010000004A0000003D to s3://neoshop-backups"),
    ("WARN", "payment-gateway", "Provider response time 3800 ms exceeds SLA 3000 ms, provider=card"),
    ("INFO", "payment-gateway", "Refund for order 100201 completed, amount=2990.00 RUB"),
    ("ERROR", "payment-gateway", "Webhook signature verification failed for event evt_88123, request rejected"),
    ("INFO", "notification-service", "Email 'order confirmed' sent for order 100245 via smtp-provider"),
    ("WARN", "notification-service", "SMS provider returned 429, retry 2 of 5 in 30 s"),
    ("INFO", "notification-service", "Push notification delivered to 1832 devices, campaign=winter-sale"),
    ("INFO", "neoshop-web", "GET /catalog/jackets 200 in 143 ms, page=1"),
    ("INFO", "neoshop-api", "GET /api/products?category=12 200 in 77 ms"),
]

# Событие — либо одиночная запись, либо целый запрос покупателя (цепочка с общим trace_id).
events = [[(lvl, svc, msg) for lvl, svc, msg in chain] for chain in TRACES]
events += [[item] for item in SINGLE]
random.shuffle(events)

records = []
ts = START
for chain in events:
    ts += timedelta(seconds=random.randint(90, 600))
    t = tid()
    step = ts
    for level, service, message in chain:
        records.append({"timestamp": step.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                        "level": level, "service": service, "message": message, "trace_id": t})
        step += timedelta(milliseconds=random.randint(5, 900))  # шаги одного запроса — миллисекунды

with OUT.open("w", encoding="utf-8") as f:
    for r in sorted(records, key=lambda x: x["timestamp"]):
        doc = {k: r[k] for k in ("timestamp", "level", "service", "message", "trace_id")}
        f.write(json.dumps(doc, ensure_ascii=False) + "\n")

print(f"{len(records)} records -> {OUT}")
