"""Веб-фронтенд NeoShop: рисует витрину, каталог берёт у API.

API недоступен — показывает последний полученный каталог. Поэтому витрина
переживает и отказ API, и отказ базы, и может работать сразу в двух регионах.
"""
import html
import os

import httpx
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

NAME = os.getenv("INSTANCE") or os.uname().nodename
REGION = os.environ["REGION"]
API = os.getenv("API_URL", "http://api.neoshop.test")
app = FastAPI(title="NeoShop web (Лаба 11)")
cache: list[dict] = []


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def index():
    global cache
    note, api_by = "", "—"
    try:
        r = httpx.get(f"{API}/api/products", timeout=httpx.Timeout(1.5, connect=0.7))
        r.raise_for_status()
        cache, api_by = r.json()["items"], r.headers.get("X-Served-By", "—")
    except (httpx.HTTPError, ValueError, KeyError):
        note = "<p>Каталог из кэша: API сейчас недоступен, цены могли измениться.</p>"
    items = "".join(f"<li>{html.escape(p['name'])} — {p['price']} ₽</li>" for p in cache)
    page = (f"<!doctype html><html lang=ru><meta charset=utf-8><title>NeoShop</title><h1>NeoShop</h1>{note}"
            f"<ul>{items}</ul><footer>Витрина: {REGION}/{html.escape(NAME)} · API: {html.escape(api_by)}</footer></html>")
    return HTMLResponse(page, headers={"X-Served-By": f"{REGION}/{NAME}",
                                       "X-Catalog": "cache" if note else "live"})


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=3000, log_level="warning")
