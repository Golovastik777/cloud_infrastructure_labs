"""API-бэкенд NeoShop: каталог (чтение) и заказы (запись).

Чтение идёт с любого узла базы своего региона, запись — только в primary.
Пока primary нет, каталог работает, а заказы честно получают 503 с Retry-After.
"""
import os

import psycopg
import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

NAME = os.getenv("INSTANCE") or os.uname().nodename
REGION = os.environ["REGION"]
# Первым стоит узел своей зоны: отказ соседней зоны не добавляет чтению ожидания.
DB = {
    "host": os.environ["DB_HOSTS"], "dbname": "neoshop", "user": "neoshop_app",
    "password": os.environ["DB_PASSWORD"], "connect_timeout": 2, "autocommit": True,
}
app = FastAPI(title="NeoShop API (Лаба 11)")


def db(write: bool = False):
    # read-write: libpq сам перебирает узлы и выбирает тот, который принимает запись.
    return psycopg.connect(**DB, target_session_attrs="read-write" if write else "any")


class Order(BaseModel):
    client_ref: str
    product_id: int = 1


@app.middleware("http")
async def who(request, call_next):
    response = await call_next(request)
    response.headers["X-Served-By"] = f"{REGION}/{NAME}"
    return response


@app.get("/healthz/live")
def live():
    return {"ok": True}


@app.get("/healthz/ready")
def ready():
    """Готов, если читает базу. Потеря primary сюда не входит намеренно: на время
    переключения базы внутри региона DNS не должен уводить весь трафик в другой регион."""
    try:
        with db() as conn:
            conn.execute("SELECT 1")
        return {"ok": True}
    except psycopg.Error as exc:
        return JSONResponse({"ok": False, "error": type(exc).__name__}, 503)


@app.get("/api/products")
def products():
    try:
        with db() as conn:
            rows = conn.execute("SELECT id, name, price FROM products ORDER BY id").fetchall()
    except psycopg.Error as exc:
        return JSONResponse({"error": "каталог недоступен", "reason": type(exc).__name__}, 503)
    return {"items": [dict(zip(("id", "name", "price"), r, strict=True)) for r in rows]}


@app.post("/orders", status_code=201)
def create_order(order: Order):
    try:
        with db(write=True) as conn:
            row = conn.execute(
                "INSERT INTO orders (client_ref, product_id, accepted_by) VALUES (%s, %s, %s) RETURNING id",
                (order.client_ref, order.product_id, f"{REGION}/{NAME}")).fetchone()
    except psycopg.Error as exc:
        return JSONResponse({"error": "заказы временно не принимаются", "reason": type(exc).__name__},
                            503, headers={"Retry-After": "10"})
    return {"id": row[0], "client_ref": order.client_ref}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")
