#!/usr/bin/env python3
"""Пишет логи NeoShop в алиас neoshop-app-logs пачками через _bulk.

Пример: python3 scripts/feed_logs.py --docs 30000
Записи с текущим временем, сервисы и шаблоны сообщений как в data/neoshop-logs.ndjson.
Только стандартная библиотека Python.
"""
import argparse
import json
import random
import urllib.request
from datetime import datetime, timezone

SERVICES = {
    "neoshop-web": ["GET /catalog/{n} 200 in {ms} ms", "GET /product/SKU-{n} 200 in {ms} ms"],
    "neoshop-api": ["GET /api/cart 200 in {ms} ms, user_id=u-{n}", "POST /api/orders accepted, user_id=u-{n}"],
    "order-service": ["Order {n} created, published OrderCreated to topic orders", "Order {n} status changed: paid -> assembling"],
    "picker-service": ["Order {n} assigned to picker p-{ms}", "Order {n} packed, handed to courier"],
    "payment-gateway": ["Payment for order {n} authorized", "Payment for order {n} declined by provider: insufficient funds"],
    "postgresql": ["duration: {ms}.120 ms  statement: SELECT * FROM orders WHERE id = {n}", "checkpoint complete: wrote {ms} buffers"],
}
LEVELS = ["INFO"] * 16 + ["WARN"] * 3 + ["ERROR"]


def doc():
    service = random.choice(list(SERVICES))
    msg = random.choice(SERVICES[service]).format(n=random.randint(10000, 99999), ms=random.randint(5, 3000))
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "level": random.choice(LEVELS),
        "service": service,
        "message": msg,
        "trace_id": "%032x" % random.getrandbits(128),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--es", default="http://localhost:9200")
    ap.add_argument("--alias", default="neoshop-app-logs")
    ap.add_argument("--docs", type=int, default=30000)
    ap.add_argument("--batch", type=int, default=2000)
    a = ap.parse_args()
    sent = 0
    while sent < a.docs:
        n = min(a.batch, a.docs - sent)
        body = "".join('{"index":{}}\n' + json.dumps(doc(), ensure_ascii=False) + "\n" for _ in range(n))
        req = urllib.request.Request(f"{a.es}/{a.alias}/_bulk", data=body.encode(), method="POST",
                                     headers={"Content-Type": "application/x-ndjson"})
        with urllib.request.urlopen(req) as r:
            resp = json.load(r)
        if resp["errors"]:
            raise SystemExit("bulk errors: " + json.dumps(resp["items"][0]))
        sent += n
        print(f"sent {sent}/{a.docs} -> {resp['items'][0]['index']['_index']}")


if __name__ == "__main__":
    main()
