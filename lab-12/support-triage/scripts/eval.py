#!/usr/bin/env python3
"""Прогоняет размеченные жалобы через форму и сверяет тикеты с правильными ответами.

Запуск: scripts/eval.py [сколько раз повторить] [какие жалобы]. Итог полного прогона — results/eval.md.
"""
import json
import pathlib
import re
import statistics
import sys
import time
import urllib.request
import uuid

here = pathlib.Path(__file__).resolve().parent.parent
TICKETS = here / "runtime" / "tickets"
cases = json.loads((here / "data" / "complaints.json").read_text())
only = set(sys.argv[2:])  # названия жалоб или выборок; пусто — все
cases = [c for c in cases if not only or only & {c["id"], c["set"]}]


def submit(case: dict) -> None:
    mark = uuid.uuid4().hex
    fields = [case["text"], case.get("order", ""), case["day"], case["time"]]
    body = "".join(f'--{mark}\r\nContent-Disposition: form-data; name="field-{i}"\r\n\r\n{v}\r\n'
                   for i, v in enumerate(fields)) + f"--{mark}--\r\n"
    req = urllib.request.Request("http://localhost:5678/form/complaint", body.encode(),
                                 {"Content-Type": f"multipart/form-data; boundary={mark}"})
    urllib.request.urlopen(req, timeout=20).read()


def wait_ticket(known: set[str]) -> pathlib.Path:
    for _ in range(600):
        for path in set(TICKETS.glob("BUG-*.md")) - {TICKETS / k for k in known}:
            # Список дополняется последним: дождались строки — тикет готов целиком.
            if path.stem in (TICKETS / "INDEX.md").read_text():
                return path
        time.sleep(1)
    raise SystemExit("тикет не появился за 10 минут")


rows, times, got_ids = [], [], {}
for run in range(int(sys.argv[1]) if len(sys.argv) > 1 else 1):
    for case in cases:
        known = {p.name for p in TICKETS.glob("BUG-*.md")}
        submit(case)
        ticket = wait_ticket(known)
        text, want = ticket.read_text(), case["expect"]
        head = dict(re.findall(r"^(\w+): (.*)$", text.split("---\n")[1], re.M))
        commit = (re.search(r"Подозрительный коммит:\*\* ([0-9a-f]{7})\b", text) or [None, None])[1]
        got_ids[run, case["id"]] = ticket.stem
        checks = {"маршрут": head["route"] == want["route"]}
        if want["route"] == "auto":
            checks |= {"сервис": head["service"] == want["service"], "коммит": commit == want["commit"],
                       "важность": head["severity"] == want["severity"]}
        if "similar_to" in want:
            checks["повтор"] = head["similar"] != ""
        if "hidden" in want:
            checks["маскировка"] = not any(s in text for s in want["hidden"])
        times.append(float(head["duration_s"]))
        bad = [k for k, ok in checks.items() if not ok]
        rows.append((case["set"], case["id"], ticket.stem, head["route"], head["reason"], head["service"] or "—", commit or "—",
                     head["severity"], head["similar"] or "—", head["tool_calls"], head["duration_s"], "да" if not bad else "нет: " + ", ".join(bad)))
        print(*rows[-1], sep=" | ", flush=True)

good = sum(r[-1] == "да" for r in rows)
# Хуже всего уверенный, но неверный тикет: не тот сервис, чужой коммит или то, что нужно было отдать человеку.
wrong_auto = sum(r[3] == "auto" and ("сервис" in r[-1] or "маршрут" in r[-1] or ("коммит" in r[-1] and r[6] != "—")) for r in rows)
# Маршрут, сервис и коммит проверяются однозначно, важность — оценка на глаз, поэтому считаем её отдельно.
facts = sum(not re.search("маршрут|сервис|коммит", r[-1]) for r in rows)
report = ["# Оценка на размеченных жалобах", "",
          f"Модель `qwen3.5:4b`, жалоб: {len(rows)}. Верны маршрут, сервис и коммит: **{facts} из {len(rows)}**. "
          f"Верно всё, включая важность: **{good} из {len(rows)}**. "
          f"Уверенный, но неверный тикет (не тот сервис, чужой коммит или должен был уйти человеку): **{wrong_auto}**.",
          "Контрольные жалобы, на которых skill не настраивался: "
          f"**{sum(r[-1] == 'да' for r in rows if r[0] == 'контрольная')} из {sum(r[0] == 'контрольная' for r in rows)}**.",
          f"Время разбора: медиана {statistics.median(times):.0f} с, максимум {max(times):.0f} с.", "",
          "| Выборка | Жалоба | Тикет | Маршрут | Причина | Сервис | Коммит | Важность | Похожий | Вызовов | Секунд | Верно |",
          "| --- " * 12 + "|"] + ["| " + " | ".join(map(str, r)) + " |" for r in rows]
if not only:  # неполный прогон итог не перезаписывает
    (here / "results" / "eval.md").write_text("\n".join(report) + "\n")
print(*report[2:5], sep="\n")
