"""Покупатель: каждые полсекунды открывает витрину, читает каталог и делает заказ.

Ведёт себя как браузер: держит ответ DNS в кэше на время TTL, а если адрес не
отвечает, пробует следующий из списка. Каждая попытка — строка JSON в stdout.
    python probe.py 60 zone      — 60 секунд, метка «zone» в номерах заказов
"""
import http.client
import json
import random
import sys
import threading
import time

import dns.exception
import dns.resolver

resolver = dns.resolver.Resolver(configure=False)
resolver.nameservers = ["10.21.250.1", "10.21.250.2"]
resolver.timeout, resolver.lifetime = 1, 3
resolver.cache = dns.resolver.Cache()

CHECKS = {
    "витрина": ("www.neoshop.test", "GET", "/"),
    "каталог": ("api.neoshop.test", "GET", "/api/products"),
    "заказ": ("api.neoshop.test", "POST", "/orders"),
}
INTERVAL = 0.5
out = threading.Lock()


def attempt(kind: str, ref: str) -> None:
    host, method, path = CHECKS[kind]
    start = time.time()
    rec = {"t": round(start, 3), "kind": kind, "ok": False, "tries": 0}
    try:
        addrs = [r.address for r in resolver.resolve(host, "A")]
        random.shuffle(addrs)
        for addr in addrs:
            rec["tries"] += 1
            conn = http.client.HTTPConnection(addr, 80, timeout=1.5)
            try:
                conn.connect()
            except OSError as exc:      # адрес не отвечает — берём следующий, как браузер
                rec["error"] = type(exc).__name__
                continue
            conn.sock.settimeout(8)
            body = json.dumps({"client_ref": ref, "product_id": random.randint(1, 4)}) if method == "POST" else None
            conn.request(method, path, body, {"Host": host, "Content-Type": "application/json"})
            resp = conn.getresponse()
            data = resp.read()
            rec.update(ok=resp.status < 400, status=resp.status, by=resp.getheader("X-Served-By"),
                       lb=resp.getheader("X-LB"), catalog=resp.getheader("X-Catalog"))
            if kind == "заказ":
                rec["ref"] = ref
            if not rec["ok"]:
                rec["error"] = data.decode(errors="replace")[:120]
            else:
                rec.pop("error", None)
            break
    except (dns.exception.DNSException, OSError, http.client.HTTPException) as exc:
        rec["error"] = type(exc).__name__
    rec["ms"] = round((time.time() - start) * 1000)
    with out:
        print(json.dumps({k: v for k, v in rec.items() if v is not None}, ensure_ascii=False), flush=True)


def main() -> None:
    duration, name = float(sys.argv[1]), sys.argv[2]
    run, threads, end, n = f"{name}-{int(time.time())}", [], time.time() + duration, 0
    while time.time() < end:
        tick = time.time()
        for kind in CHECKS:
            th = threading.Thread(target=attempt, args=(kind, f"{run}-{n}"))
            th.start()
            threads.append(th)
        n += 1
        time.sleep(max(0, INTERVAL - (time.time() - tick)))
    for th in threads:
        th.join()


if __name__ == "__main__":
    main()
