#!/usr/bin/env python3
"""Раскладывает логи из Лабы 8 по файлам «дата/час.log», все сервисы вместе. Тексты сообщений не меняются."""
import collections
import json
import pathlib
import shutil

here = pathlib.Path(__file__).resolve().parent.parent
src = here.parent.parent / "lab-8" / "data" / "neoshop-logs.ndjson"
out = here / "data" / "logs"
files = collections.defaultdict(list)
for raw in src.read_text().splitlines():
    r = json.loads(raw)
    if "message" in r:
        files[r["timestamp"][:10], r["timestamp"][11:13]].append(
            f"{r['timestamp'][11:19]} {r['level']} {r['service']} trace={r['trace_id'][:8]} {r['message']}")
# Саму папку не удаляем: она подключена к работающему контейнеру mcp-files.
for old in out.glob("*/"):
    shutil.rmtree(old)
for (day, hour), lines in files.items():
    path = out / day / f"{hour}.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sorted(lines)) + "\n")
print(f"{sum(map(len, files.values()))} строк, {len(files)} файлов")
