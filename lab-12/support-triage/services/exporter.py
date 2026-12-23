"""Метрики разбора жалоб для Prometheus.

n8n знает, что workflow выполнился, но не знает, чем кончился разбор. Экспортер берёт это
из шапок тикетов: каждый тикет — файл, поэтому счётчики переживают перезапуск.
"""
import collections
import os
import pathlib
import re
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TICKETS = pathlib.Path("/data/tickets")
OLLAMA = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")
BUCKETS = (15, 30, 45, 60, 90, 120, 180, 300, 600)


def header(path: pathlib.Path) -> dict[str, str]:
    """Шапка тикета: строки «ключ: значение» между двумя «---»."""
    parts = path.read_text(errors="replace").split("---\n", 2)
    return dict(re.findall(r"^(\w+): (.*)$", parts[1], re.M)) if len(parts) == 3 else {}


def ollama_up() -> int:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/version", timeout=2) as r:
            return int(r.status == 200)
    except OSError:
        return 0


def render() -> str:
    tickets = [h for p in sorted(TICKETS.glob("BUG-*.md")) if (h := header(p))]
    count = collections.Counter((t.get("route", ""), t.get("reason", ""), t.get("severity", "")) for t in tickets)
    durations = [float(t["duration_s"]) for t in tickets if t.get("duration_s")]
    out = ["# HELP triage_tickets_total Тикеты: route=auto — разобран агентом, human — отдан человеку",
           "# TYPE triage_tickets_total counter"]
    # Нулевые ряды нужны, чтобы increase() увидел самый первый тикет каждого вида.
    for key in {("auto", "ok", s) for s in ("high", "medium", "low")} | {
            ("human", r, "unknown") for r in ("no_evidence", "bad_answer", "not_verified", "agent_error")} | set(count):
        out.append('triage_tickets_total{route="%s",reason="%s",severity="%s"} %d' % (*key, count[key]))
    out += ["# HELP triage_duration_seconds От отправки формы до готового тикета", "# TYPE triage_duration_seconds histogram"]
    out += [f'triage_duration_seconds_bucket{{le="{b}"}} {sum(d <= b for d in durations)}' for b in BUCKETS]
    out += [f'triage_duration_seconds_bucket{{le="+Inf"}} {len(durations)}',
            f"triage_duration_seconds_sum {sum(durations)}", f"triage_duration_seconds_count {len(durations)}",
            "# HELP triage_tool_calls_total Вызовы инструментов агентом", "# TYPE triage_tool_calls_total counter",
            f"triage_tool_calls_total {sum(int(t.get('tool_calls') or 0) for t in tickets)}",
            "# HELP ollama_up Отвечает ли сервер модели", "# TYPE ollama_up gauge", f"ollama_up {ollama_up()}"]
    return "\n".join(out) + "\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = render().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9110), Handler).serve_forever()
