"""NeoShop catalog-service — подопытный сервис Лабы 6 (репликация PostgreSQL).

Разводит запись и чтение:
  * «Создать запись» и «Налить нагрузку» — INSERT в primary (DB_PRIMARY_HOST);
  * «Записи» — SELECT с реплики (DB_REPLICA_HOST).

Соединение открывается на каждый запрос и закрывается после него: так после
failover достаточно поменять адрес в окружении и перезапустить сервис, никакой
пул не держит соединение к упавшему узлу.

Переменные окружения:
  DB_PRIMARY_HOST  куда пишем                       (pg-primary)
  DB_REPLICA_HOST  откуда читаем                    (pg-replica)
  DB_PORT          порт PostgreSQL                  (5432)
  DB_NAME          база                             (neoshop)
  DB_USER          роль сервиса                     (neoshop_app)
  DB_PASSWORD      пароль роли                      (обязателен)
  LOAD_WORKERS     параллельных писателей нагрузки  (4)
  PORT             порт HTTP                        (8080)
"""

import os
import random
import threading
import time
from datetime import datetime, timezone

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

PRIMARY_HOST = os.getenv("DB_PRIMARY_HOST", "pg-primary")
REPLICA_HOST = os.getenv("DB_REPLICA_HOST", "pg-replica")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "neoshop")
DB_USER = os.getenv("DB_USER", "neoshop_app")
DB_PASSWORD = os.environ["DB_PASSWORD"]
LOAD_WORKERS = int(os.getenv("LOAD_WORKERS", "4"))
PORT = int(os.getenv("PORT", "8080"))

CATEGORIES = [
    ("Смартфон NeoPhone", 19990, 89990),
    ("Ноутбук NeoBook", 49990, 189990),
    ("Наушники NeoSound", 2990, 24990),
    ("Телевизор NeoView", 29990, 149990),
    ("Пылесос NeoClean", 9990, 59990),
    ("Чайник NeoKettle", 1490, 6990),
    ("Кофемашина NeoBrew", 14990, 79990),
]


def connect(host: str) -> psycopg.Connection:
    return psycopg.connect(
        host=host, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD,
        connect_timeout=2, autocommit=True, application_name="catalog-service",
    )


def random_product() -> tuple[str, float]:
    name, low, high = random.choice(CATEGORIES)
    return f"{name} {random.randint(1, 99)}", round(random.uniform(low, high), -1)


INSERT_SQL = "INSERT INTO products (name, price) VALUES (%s, %s) RETURNING id, name, price, created_at"

# Последний id, который сервис сам записал в primary. С ним сравниваем, что видит реплика.
state_lock = threading.Lock()
last_written_id = 0


def remember_written(product_id: int) -> None:
    global last_written_id
    with state_lock:
        last_written_id = max(last_written_id, product_id)


load = {"running": False, "target": 0, "done": 0, "errors": 0, "last_error": None,
        "started_at": None, "finished_at": None}


def load_worker(count: int) -> None:
    """Один писатель: count товаров, каждый — отдельная транзакция, как отдельный заказ."""
    try:
        with connect(PRIMARY_HOST) as conn:
            for _ in range(count):
                row = conn.execute(INSERT_SQL, random_product()).fetchone()
                remember_written(row[0])
                with state_lock:
                    load["done"] += 1
    except Exception as exc:  # primary упал посреди нагрузки — фиксируем и выходим
        with state_lock:
            load["errors"] += 1
            load["last_error"] = str(exc).strip()


def run_load(total: int) -> None:
    per_worker = [total // LOAD_WORKERS + (1 if i < total % LOAD_WORKERS else 0) for i in range(LOAD_WORKERS)]
    threads = [threading.Thread(target=load_worker, args=(n,), daemon=True) for n in per_worker if n]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    with state_lock:
        load["running"] = False
        load["finished_at"] = time.time()


app = FastAPI(title="NeoShop catalog-service (Лаба 6)")


@app.post("/api/products")
def create_product():
    """«Создать запись» — всегда в primary."""
    try:
        with connect(PRIMARY_HOST) as conn:
            row = conn.execute(INSERT_SQL, random_product()).fetchone()
    except psycopg.Error as exc:
        raise HTTPException(503, f"запись в {PRIMARY_HOST} не прошла: {str(exc).strip()}")
    remember_written(row[0])
    return {"node": PRIMARY_HOST, "id": row[0], "name": row[1], "price": float(row[2]),
            "created_at": row[3].isoformat()}


@app.get("/api/products")
def list_products(limit: int = Query(20, ge=1, le=200)):
    """«Записи» — всегда с реплики."""
    try:
        with connect(REPLICA_HOST) as conn:
            total, max_id = conn.execute("SELECT count(*), coalesce(max(id), 0) FROM products").fetchone()
            rows = conn.execute(
                "SELECT id, name, price, created_at FROM products ORDER BY id DESC LIMIT %s", (limit,)
            ).fetchall()
    except psycopg.Error as exc:
        raise HTTPException(503, f"чтение с {REPLICA_HOST} не прошло: {str(exc).strip()}")
    with state_lock:
        written = last_written_id
    return {
        "node": REPLICA_HOST,
        "read_at": datetime.now(timezone.utc).isoformat(),
        "total": total,
        "max_id": max_id,
        "last_written_id": written,
        "items": [{"id": r[0], "name": r[1], "price": float(r[2]), "created_at": r[3].isoformat()}
                  for r in rows],
    }


@app.post("/api/load")
def start_load(count: int = Query(20000, ge=1, le=1_000_000)):
    """«Налить нагрузку» — пачка INSERT в primary в фоне, LOAD_WORKERS писателей параллельно."""
    with state_lock:
        if load["running"]:
            raise HTTPException(409, "нагрузка уже идёт")
        load.update(running=True, target=count, done=0, errors=0, last_error=None,
                    started_at=time.time(), finished_at=None)
    threading.Thread(target=run_load, args=(count,), daemon=True).start()
    return get_load()


@app.get("/api/load")
def get_load():
    with state_lock:
        snap = dict(load)
        snap["last_written_id"] = last_written_id
    end = snap["finished_at"] or time.time()
    snap["elapsed_s"] = round(end - snap["started_at"], 2) if snap["started_at"] else 0
    snap["rate_per_s"] = round(snap["done"] / snap["elapsed_s"]) if snap["elapsed_s"] else 0
    return snap


@app.get("/api/nodes")
def nodes():
    """Кто сейчас за каждым адресом: primary, реплика или недоступен."""
    result = {}
    for purpose, host in (("write", PRIMARY_HOST), ("read", REPLICA_HOST)):
        try:
            with connect(host) as conn:
                in_recovery = conn.execute("SELECT pg_is_in_recovery()").fetchone()[0]
            result[purpose] = {"host": host, "role": "replica" if in_recovery else "primary"}
        except psycopg.Error as exc:
            result[purpose] = {"host": host, "role": "down", "error": str(exc).strip().splitlines()[0]}
    return result


PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NeoShop · каталог (Лаба 6)</title>
<style>
  :root { --bg:#f6f7f9; --card:#fff; --text:#1d2330; --muted:#6b7385; --line:#e3e6ec;
          --accent:#2f6fde; --ok:#1f8a4c; --warn:#b26a00; --bad:#c62f2f; }
  * { box-sizing: border-box; }
  body { margin:0; font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); }
  main { max-width: 980px; margin: 0 auto; padding: 24px 16px 48px; }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .sub { color: var(--muted); margin: 0 0 20px; }
  .grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; margin-bottom: 12px; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }
  .card h2 { font-size: 14px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin: 0 0 10px; }
  .node { display:flex; justify-content: space-between; align-items: center; padding: 4px 0; }
  .badge { font-size: 12px; font-weight: 600; padding: 2px 8px; border-radius: 99px; color: #fff; }
  .primary { background: var(--accent); } .replica { background: var(--ok); } .down { background: var(--bad); }
  button { font: inherit; font-weight: 600; border: 0; border-radius: 8px; padding: 9px 14px; cursor: pointer;
           background: var(--accent); color: #fff; }
  button.secondary { background: #e8edf7; color: var(--accent); }
  button:disabled { opacity: .5; cursor: default; }
  .row { display:flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  input[type=number] { font: inherit; width: 110px; padding: 7px 8px; border: 1px solid var(--line); border-radius: 8px; }
  .msg { margin-top: 10px; min-height: 1.4em; }
  .err { color: var(--bad); } .okc { color: var(--ok); } .warnc { color: var(--warn); }
  .big { font-size: 26px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .muted { color: var(--muted); font-size: 13px; }
  table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
  th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); }
  th { color: var(--muted); font-weight: 600; font-size: 13px; }
  tr.fresh td { background: #eaf6ee; }
  .gap { display:flex; gap: 24px; flex-wrap: wrap; }
</style>
</head>
<body>
<main>
  <h1>NeoShop · каталог товаров</h1>
  <p class="sub">Лаба 6 — запись идёт в primary, чтение — с реплики.</p>

  <div class="grid">
    <div class="card">
      <h2>Узлы</h2>
      <div class="node"><span>Запись → <b id="w-host">…</b></span><span id="w-role" class="badge">…</span></div>
      <div class="node"><span>Чтение → <b id="r-host">…</b></span><span id="r-role" class="badge">…</span></div>
      <div id="nodes-err" class="muted err"></div>
    </div>
    <div class="card">
      <h2>Запись (primary)</h2>
      <div class="row">
        <button id="create">Создать запись</button>
        <input id="count" type="number" min="1" value="20000" title="сколько записей">
        <button id="load" class="secondary">Налить нагрузку</button>
      </div>
      <div id="write-msg" class="msg"></div>
      <div id="load-msg" class="muted"></div>
    </div>
  </div>

  <div class="card">
    <h2>Записи (с реплики)</h2>
    <div class="row" style="justify-content: space-between; margin-bottom: 10px;">
      <div class="gap">
        <div><div class="muted">последний id, записанный сервисом</div><div class="big" id="written">—</div></div>
        <div><div class="muted">последний id на реплике</div><div class="big" id="seen">—</div></div>
        <div><div class="muted">не видно на реплике</div><div class="big" id="behind">—</div></div>
      </div>
      <div class="row">
        <label class="muted"><input type="checkbox" id="auto"> обновлять каждые 0,5 с</label>
        <button id="refresh" class="secondary">Обновить записи</button>
      </div>
    </div>
    <div id="read-msg" class="msg muted"></div>
    <table>
      <thead><tr><th>id</th><th>товар</th><th>цена, ₽</th><th>создан (primary)</th></tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
</main>
<script>
const $ = id => document.getElementById(id);
let lastCreatedId = null, loadTimer = null;

async function api(method, url) {
  const r = await fetch(url, {method});
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || r.statusText);
  return body;
}
function setRole(el, role) { el.textContent = role; el.className = 'badge ' + role; }
const fmtTime = iso => new Date(iso).toLocaleTimeString('ru-RU', {hour12:false}) + '.' + String(new Date(iso).getMilliseconds()).padStart(3,'0');

async function refreshNodes() {
  try {
    const n = await api('GET', '/api/nodes');
    $('w-host').textContent = n.write.host; setRole($('w-role'), n.write.role);
    $('r-host').textContent = n.read.host;  setRole($('r-role'), n.read.role);
    $('nodes-err').textContent = [n.write.error, n.read.error].filter(Boolean).join(' · ');
  } catch (e) { $('nodes-err').textContent = e.message; }
}

async function refreshRows() {
  try {
    const d = await api('GET', '/api/products?limit=20');
    $('written').textContent = d.last_written_id || '—';
    $('seen').textContent = d.max_id;
    const behind = d.last_written_id ? Math.max(d.last_written_id - d.max_id, 0) : 0;
    $('behind').textContent = behind;
    $('behind').className = 'big ' + (behind > 0 ? 'warnc' : 'okc');
    let note = `прочитано с ${d.node} в ${fmtTime(d.read_at)}, всего записей на реплике: ${d.total}`;
    if (lastCreatedId !== null) {
      const found = d.max_id >= lastCreatedId;
      note += found ? ` · запись #${lastCreatedId} на реплике есть`
                    : ` · только что созданной записи #${lastCreatedId} на реплике ЕЩЁ НЕТ`;
    }
    $('read-msg').textContent = note;
    $('read-msg').className = 'msg ' + (lastCreatedId !== null && d.max_id < lastCreatedId ? 'warnc' : 'muted');
    const tbody = $('rows'); tbody.innerHTML = '';
    for (const it of d.items) {
      const tr = document.createElement('tr');
      if (it.id === lastCreatedId) tr.className = 'fresh';
      for (const v of [it.id, it.name, it.price.toLocaleString('ru-RU'), fmtTime(it.created_at)]) {
        const td = document.createElement('td'); td.textContent = v; tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
  } catch (e) { $('read-msg').textContent = e.message; $('read-msg').className = 'msg err'; }
}

$('create').onclick = async () => {
  try {
    const p = await api('POST', '/api/products');
    lastCreatedId = p.id;
    $('write-msg').textContent = `#${p.id} «${p.name}» записан в ${p.node}`;
    $('write-msg').className = 'msg okc';
    refreshRows();                       // сразу читаем с реплики — успела ли она?
  } catch (e) { $('write-msg').textContent = e.message; $('write-msg').className = 'msg err'; }
  refreshNodes();
};

async function pollLoad() {
  try {
    const l = await api('GET', '/api/load');
    if (!l.target) { $('load-msg').textContent = ''; return; }
    let t = `нагрузка: ${l.done} из ${l.target} за ${l.elapsed_s} с (${l.rate_per_s}/с)`;
    if (l.errors) t += ` · ошибок писателей: ${l.errors} — ${l.last_error}`;
    $('load-msg').textContent = t;
    $('load').disabled = l.running;
    if (!l.running) { clearInterval(loadTimer); loadTimer = null; refreshRows(); }
  } catch (e) { $('load-msg').textContent = e.message; }
}
$('load').onclick = async () => {
  try {
    await api('POST', '/api/load?count=' + Number($('count').value || 20000));
    lastCreatedId = null;
    if (!loadTimer) loadTimer = setInterval(pollLoad, 500);
    pollLoad();
  } catch (e) { $('load-msg').textContent = e.message; }
};
$('refresh').onclick = refreshRows;
let autoTimer = null;
$('auto').onchange = e => {
  if (e.target.checked) autoTimer = setInterval(refreshRows, 500);
  else { clearInterval(autoTimer); autoTimer = null; }
};

refreshNodes(); refreshRows(); pollLoad();
setInterval(refreshNodes, 3000);
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, access_log=False)
