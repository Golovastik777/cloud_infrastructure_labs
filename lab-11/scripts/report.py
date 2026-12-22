#!/usr/bin/env python3
"""Итог эксперимента по журналу покупателя: простой, ошибки, потерянные заказы."""
import collections
import json
import pathlib
import subprocess
import sys

name = sys.argv[1]
raw = pathlib.Path(__file__).resolve().parent.parent / "results" / "raw"
rows = sorted((json.loads(s) for s in (raw / f"{name}.jsonl").read_text().splitlines() if s), key=lambda r: r["t"])
events = [json.loads(s) for s in (raw / f"{name}.events").read_text().splitlines()]
t0 = events[0]["t"]
out = [f"Эксперимент: {name}", "", "События, секунды от начала сбоя:"]
out += [f"  {e['t'] - t0:7.1f}  {e['event']}" for e in events]
out += ["", f"{'что делал покупатель':<21}{'попыток':>8}{'ошибок':>8}{'простой, с':>12}{'медленнее 1 с':>15}{'макс., мс':>11}"]
for kind in ("витрина", "каталог", "заказ"):
    k = [r for r in rows if r["kind"] == kind]
    # Простой: от первой неудачной попытки до первой удачной после последней неудачи подряд.
    worst, start = 0.0, None
    for r in k:
        if not r["ok"]:
            start = r["t"] if start is None else start
        elif start is not None:
            worst, start = max(worst, r["t"] - start), None
    tail = "+" if start is not None else ""
    if start is not None:
        worst = max(worst, k[-1]["t"] - start)
    out.append(f"{kind:<21}{len(k):>8}{sum(not r['ok'] for r in k):>8}{f'{worst:.1f}{tail}':>12}"
               f"{sum(r['ms'] > 1000 for r in k):>15}{max(r['ms'] for r in k):>11}")
fails = collections.Counter((r["kind"], r.get("status", "нет ответа")) for r in rows if not r["ok"])
if fails:
    out += ["", "Ошибки: " + ", ".join(f"{k} {s} × {n}" for (k, s), n in fails.most_common())]
front = [r for r in rows if r["kind"] == "витрина" and r["ok"]]
out += ["", "Каталог на витрине из кэша: " + str(sum(r.get("catalog") == "cache" for r in front)) + f" из {len(front)} показов"]

acked = [r["ref"] for r in rows if r["kind"] == "заказ" and r["ok"]]
for node in ("pg-a1", "pg-a2", "pg-b"):
    q = subprocess.run(["docker", "compose", "exec", "-T", node, "psql", "-XtA", "-d", "neoshop", "-c",
                        "select case when pg_is_in_recovery() then 'r' else 'p' end union all select client_ref from orders"],
                       capture_output=True, text=True, cwd=raw.parent.parent)
    got = q.stdout.split()
    if q.returncode == 0 and "p" in got[:1]:
        lost = set(acked) - set(got)
        out.append(f"Подтверждено заказов: {len(acked)}, нет в базе ({node}): {len(lost)}")
text = "\n".join(out) + "\n"
(raw.parent / f"chaos-{name}.txt").write_text(text)
print("\n" + text)
