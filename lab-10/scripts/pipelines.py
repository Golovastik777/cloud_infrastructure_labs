"""Пайплайны проекта neoshop/api: запуск и отчёт по задачам.

  pipelines.py run [N] [KEY=VALUE ...]  — запустить N пайплайнов сразу (по умолчанию 1)
  pipelines.py report [ID ...]          — задачи: раннер, ожидание, длительность
  pipelines.py log [JOB_ID]             — хвост журнала задачи (по умолчанию последней)
"""

import re
import sys
import time
import urllib.request

sys.argv, ARGS = sys.argv[:1], sys.argv[1:]
sys.path.insert(0, "/lab/scripts")
import setup_gitlab as gl  # noqa: E402

PID = gl.call("GET", "/projects/neoshop%2Fapi")["id"]


def run(n, variables):
    ids = []
    for _ in range(n):
        p = gl.call("POST", f"/projects/{PID}/pipeline", ref="main",
                    variables=[{"key": k, "value": v} for k, v in variables.items()])
        ids.append(p["id"])
    print("запущены пайплайны:", *ids)
    return ids


def wait(ids):
    while True:
        st = [gl.call("GET", f"/projects/{PID}/pipelines/{i}")["status"] for i in ids]
        if all(s in ("success", "failed", "canceled") for s in st):
            return st
        time.sleep(5)


def report(ids):
    print(f"{'пайплайн':>8} {'задача':<28} {'раннер':<16} {'статус':<8} {'ждала, с':>8} {'шла, с':>7}")
    for i in ids:
        for j in sorted(gl.call("GET", f"/projects/{PID}/pipelines/{i}/jobs?per_page=50"), key=lambda j: j["id"]):
            r = (j.get("runner") or {}).get("description", "-")
            q, d = j.get("queued_duration") or 0, j.get("duration") or 0
            print(f"{i:>8} {j['name']:<28} {r:<16} {j['status']:<8} {q:>8.1f} {d:>7.1f}")


def log(job_id):
    if not job_id:
        # Последняя задача, у которой есть журнал: пропущенные и ожидающие не в счёт.
        jobs = gl.call("GET", f"/projects/{PID}/jobs?per_page=20&scope[]=failed&scope[]=success&scope[]=running")
        job_id = jobs[0]["id"]
    req = urllib.request.Request(f"{gl.API}/projects/{PID}/jobs/{job_id}/trace",
                                 headers={"PRIVATE-TOKEN": gl.TOKEN, "Host": "gitlab.neoshop.test"})
    text = urllib.request.urlopen(req, timeout=60).read().decode(errors="replace")
    text = re.sub(r"\x1b\[[0-9;]*[mK]|section_(start|end):\d+:\S+\r?", "", text)
    print("\n".join(text.splitlines()[-40:]))


if __name__ == "__main__":
    cmd = ARGS[0] if ARGS else "report"
    if cmd == "log":
        sys.exit(log(int(ARGS[1]) if len(ARGS) > 1 else None))
    if cmd == "run":
        n = int(ARGS[1]) if len(ARGS) > 1 and ARGS[1].isdigit() else 1
        ids = run(n, dict(a.split("=", 1) for a in ARGS[1:] if "=" in a))
        print("итог:", *wait(ids))
        report(ids)
    else:
        ids = [int(a) for a in ARGS[1:]] or [gl.call("GET", f"/projects/{PID}/pipelines?per_page=1")[0]["id"]]
        report(ids)
