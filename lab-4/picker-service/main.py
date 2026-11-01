"""NeoShop picker-service — сборка заказов на складе, потребитель топика Kafka (Лаба 4).

Читает топик группой потребителей, на каждый заказ «собирает» его (пауза
PROCESSING_MS) и только после этого коммитит offset. Страница показывает имя
экземпляра, назначенные ему партиции, события ребаланса и собранные заказы.

Настройки — через переменные окружения:
  KAFKA_BOOTSTRAP_SERVERS  адрес Kafka                        (localhost:9092)
  KAFKA_TOPIC              топик                              (orders)
  KAFKA_GROUP_ID           группа потребителей                (picker-service)
  INSTANCE_NAME            имя экземпляра                     (hostname)
  AUTO_OFFSET_RESET        откуда читать новой группе         (earliest)
  PROCESSING_MS            время «сборки» одного заказа, мс   (1500)
  PORT                     порт HTTP                          (8000)
"""

import json
import os
import socket
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime

import uvicorn
from confluent_kafka import Consumer
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC = os.getenv("KAFKA_TOPIC", "orders")
GROUP_ID = os.getenv("KAFKA_GROUP_ID", "picker-service")
INSTANCE = os.getenv("INSTANCE_NAME", socket.gethostname())
AUTO_OFFSET_RESET = os.getenv("AUTO_OFFSET_RESET", "earliest")
PROCESSING_MS = int(os.getenv("PROCESSING_MS", "1500"))
PORT = int(os.getenv("PORT", "8000"))

state = {
    "status": "запуск",
    "assigned": [],
    "count": 0,
    "processed": deque(maxlen=50),
    "events": deque(maxlen=20),
}


def now() -> str:
    return datetime.now().strftime("%H:%M:%S")


def log(text: str) -> None:
    print(f"{now()} [{INSTANCE}] {text}", flush=True)


def on_assign(consumer, partitions):
    state["assigned"] = sorted(p.partition for p in partitions)
    state["events"].appendleft(f"{now()} назначены партиции: {state['assigned'] or 'нет'}")
    log(f"assigned partitions {state['assigned']}")


def on_revoke(consumer, partitions):
    state["events"].appendleft(f"{now()} отозваны партиции: {sorted(p.partition for p in partitions)} (ребаланс)")
    state["assigned"] = []
    log("partitions revoked (rebalance)")


def consume_loop() -> None:
    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP,
        "group.id": GROUP_ID,
        "client.id": INSTANCE,
        "auto.offset.reset": AUTO_OFFSET_RESET,
        "enable.auto.commit": False,   # коммитим сами — только после того, как заказ собран
    })
    consumer.subscribe([TOPIC], on_assign=on_assign, on_revoke=on_revoke)
    state["status"] = "в группе, жду заказы"
    while True:
        msg = consumer.poll(1.0)
        if msg is None:
            continue
        if msg.error():
            state["status"] = f"ошибка: {msg.error()}"
            log(f"error {msg.error()}")
            continue
        state["status"] = "собираю заказ"
        try:
            order = json.loads(msg.value())
        except ValueError:
            order = {"order_id": "?", "items": []}
        time.sleep(PROCESSING_MS / 1000)  # «сборка» заказа на складе
        consumer.commit(message=msg, asynchronous=False)
        state["count"] += 1
        state["processed"].appendleft({
            "ts": now(),
            "order_id": order.get("order_id"),
            "items": ", ".join(f'{i.get("name")} ×{i.get("qty")}' for i in order.get("items", [])),
            "partition": msg.partition(),
            "offset": msg.offset(),
        })
        state["status"] = "в группе, жду заказы"
        log(f'picked {order.get("order_id")} partition={msg.partition()} offset={msg.offset()}')


@asynccontextmanager
async def lifespan(app: FastAPI):
    threading.Thread(target=consume_loop, daemon=True).start()  # потребитель Kafka в фоне
    yield


app = FastAPI(title="NeoShop picker-service", lifespan=lifespan)


@app.get("/api/state")
def api_state():
    return {
        "instance": INSTANCE, "group": GROUP_ID, "topic": TOPIC, "bootstrap": BOOTSTRAP,
        "processing_ms": PROCESSING_MS, "status": state["status"], "assigned": state["assigned"],
        "count": state["count"], "events": list(state["events"]), "processed": list(state["processed"]),
    }


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index():
    return INDEX_HTML


INDEX_HTML = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>NeoShop — picker-service</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:900px;margin:32px auto;padding:0 16px;color:#222}
 .card{display:inline-block;background:#f4f4f4;border-radius:8px;padding:10px 14px;margin:4px 8px 4px 0}
 .card b{font-size:20px} .meta{color:#555}
 table{border-collapse:collapse;width:100%;margin-top:12px;font-size:14px}
 th,td{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left} th{background:#f4f4f4}
 ul{font-size:14px;color:#555} .p{font-weight:600}
</style></head><body>
<h1>NeoShop · picker-service · <span id="inst"></span></h1>
<p class="meta" id="meta"></p>
<div class="card">Партиции экземпляра<br><b id="assigned">—</b></div>
<div class="card">Собрано заказов<br><b id="count">0</b></div>
<div class="card">Статус<br><b id="status" style="font-size:16px">—</b></div>
<h3>События группы</h3><ul id="events"></ul>
<h3>Собранные заказы</h3>
<table><thead><tr><th>Время</th><th>Заказ</th><th>Товары</th><th>Партиция</th><th>Offset</th></tr></thead>
<tbody id="rows"></tbody></table>
<script>
async function refresh(){
  const d = await (await fetch('/api/state')).json();
  document.getElementById('inst').textContent = d.instance;
  document.getElementById('meta').textContent = `группа ${d.group} · топик ${d.topic} · Kafka ${d.bootstrap} · сборка ${d.processing_ms} мс`;
  document.getElementById('assigned').textContent = d.assigned.length ? d.assigned.join(', ') : 'нет';
  document.getElementById('count').textContent = d.count;
  document.getElementById('status').textContent = d.status;
  document.getElementById('events').innerHTML = d.events.map(e => `<li>${e}</li>`).join('');
  document.getElementById('rows').innerHTML = d.processed.map(p =>
    `<tr><td>${p.ts}</td><td>${p.order_id}</td><td>${p.items}</td><td class="p">${p.partition}</td><td>${p.offset}</td></tr>`).join('');
}
refresh(); setInterval(refresh, 1500);
</script></body></html>"""


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, access_log=False)
