"""NeoShop order-service — издатель события «заказ оформлен» в Kafka (Лаба 4).

Кнопка на странице создаёт заказ и публикует его в топик (по умолчанию `orders`).
Ключ сообщения — order_id. После отправки показывает, в какую партицию и с каким
offset Kafka записала сообщение.

Настройки — через переменные окружения:
  KAFKA_BOOTSTRAP_SERVERS  адрес Kafka            (localhost:9092)
  KAFKA_TOPIC              топик                  (orders)
  INSTANCE_NAME            имя экземпляра         (hostname)
  PORT                     порт HTTP              (8000)
"""

import json
import os
import random
import socket
import time
from collections import deque
from datetime import datetime, timezone

import uvicorn
from confluent_kafka import Producer
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC = os.getenv("KAFKA_TOPIC", "orders")
INSTANCE = os.getenv("INSTANCE_NAME", socket.gethostname())
PORT = int(os.getenv("PORT", "8000"))

producer = Producer({
    "bootstrap.servers": BOOTSTRAP,
    "client.id": INSTANCE,
    "acks": "all",                 # запись подтверждается, когда её приняли все реплики из ISR
    "enable.idempotence": True,    # повтор отправки не создаёт дубль
    "message.timeout.ms": 10000,   # если Kafka недоступна — ошибка через 10 с, а не через 5 минут
})

PRODUCTS = [
    ("SKU-1001", "Смартфон Neo X"),
    ("SKU-1002", "Робот-пылесос Clean 3"),
    ("SKU-1003", "Чайник Steel 1.7 л"),
    ("SKU-1004", "Наушники Air Pro"),
    ("SKU-1005", "Кофемашина Brew 2"),
    ("SKU-1006", "Монитор View 27"),
]

SENT: deque = deque(maxlen=50)


def make_order() -> dict:
    items = [
        {"sku": sku, "name": name, "qty": random.randint(1, 3)}
        for sku, name in random.sample(PRODUCTS, k=random.randint(1, 3))
    ]
    return {
        "event": "OrderCreated",
        "order_id": f"ORD-{random.randint(100000, 999999)}",
        "user_id": f"u-{random.randint(1000, 9999)}",
        "items": items,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def publish(order: dict) -> dict:
    report: dict = {}

    def on_delivery(err, msg):
        if err is not None:
            report["error"] = str(err)
        else:
            report["partition"] = msg.partition()
            report["offset"] = msg.offset()

    producer.produce(
        TOPIC,
        key=order["order_id"],
        value=json.dumps(order, ensure_ascii=False).encode(),
        headers={"event-type": "OrderCreated", "producer": INSTANCE},
        on_delivery=on_delivery,
    )
    producer.flush(12)  # ждём подтверждения от Kafka, чтобы показать партицию и offset
    if not report:
        report["error"] = "нет подтверждения от Kafka"
    entry = {
        "ts": datetime.now().strftime("%H:%M:%S"),
        "order_id": order["order_id"],
        "items": ", ".join(f'{i["name"]} ×{i["qty"]}' for i in order["items"]),
        **report,
    }
    SENT.appendleft(entry)
    status = f'partition={entry.get("partition")} offset={entry.get("offset")}' if "error" not in entry else f'ERROR {entry["error"]}'
    print(f'{entry["ts"]} [{INSTANCE}] {order["order_id"]} -> {TOPIC} {status}', flush=True)
    return entry


app = FastAPI(title="NeoShop order-service")


@app.post("/api/orders")
def create_orders(count: int = 1):
    return [publish(make_order()) for _ in range(max(1, min(count, 100)))]


@app.get("/api/sent")
def sent():
    return {"instance": INSTANCE, "topic": TOPIC, "bootstrap": BOOTSTRAP, "sent": list(SENT)}


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index():
    return INDEX_HTML.replace("{{TOPIC}}", TOPIC).replace("{{INSTANCE}}", INSTANCE).replace("{{BOOTSTRAP}}", BOOTSTRAP)


INDEX_HTML = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>NeoShop — order-service</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:900px;margin:32px auto;padding:0 16px;color:#222}
 button{font-size:16px;padding:12px 18px;margin:6px 6px 6px 0;border:0;border-radius:8px;cursor:pointer;color:#fff;background:#1565c0}
 button.many{background:#6a1b9a}
 table{border-collapse:collapse;width:100%;margin-top:16px;font-size:14px}
 th,td{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left} th{background:#f4f4f4}
 .meta{color:#555} .err{color:#c62828} .p{font-weight:600}
</style></head><body>
<h1>NeoShop · order-service</h1>
<p class="meta">Издатель события <b>OrderCreated</b> · топик <b>{{TOPIC}}</b> · Kafka <b>{{BOOTSTRAP}}</b> · экземпляр <b>{{INSTANCE}}</b></p>
<button onclick="create(1)">Оформить заказ</button>
<button class="many" onclick="create(10)">Оформить 10 заказов</button>
<span id="msg" class="meta"></span>
<table><thead><tr><th>Время</th><th>Заказ</th><th>Товары</th><th>Партиция</th><th>Offset</th></tr></thead>
<tbody id="rows"></tbody></table>
<script>
async function create(n){
  document.getElementById('msg').textContent = 'отправка…';
  const r = await fetch('/api/orders?count=' + n, {method:'POST'});
  const data = await r.json();
  const errs = data.filter(x => x.error).length;
  document.getElementById('msg').textContent = errs ? `ошибок: ${errs}` : `отправлено: ${data.length}`;
  refresh();
}
async function refresh(){
  const d = await (await fetch('/api/sent')).json();
  document.getElementById('rows').innerHTML = d.sent.map(s => s.error
    ? `<tr><td>${s.ts}</td><td>${s.order_id}</td><td>${s.items}</td><td colspan="2" class="err">${s.error}</td></tr>`
    : `<tr><td>${s.ts}</td><td>${s.order_id}</td><td>${s.items}</td><td class="p">${s.partition}</td><td>${s.offset}</td></tr>`).join('');
}
refresh(); setInterval(refresh, 3000);
</script></body></html>"""


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, access_log=False)
