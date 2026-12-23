"""Чат команды разработки — замена Slack/Telegram на стенде.

POST /message {"text": "..."} добавляет сообщение, GET / показывает ленту.
"""
import html
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

messages: list[tuple[str, str]] = []
STYLE = ("body{font:15px system-ui;max-width:720px;margin:24px auto;background:#f4f5f7;color:#222}"
         "article{background:#fff;border-radius:8px;padding:12px 16px;margin:12px 0;white-space:pre-wrap}"
         "small{color:#666}")


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, body: str, kind: str = "text/html") -> None:
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            text = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["text"]
        except (ValueError, KeyError, TypeError):
            return self.reply(400, '{"error": "нужно поле text"}', "application/json")
        messages.append((time.strftime("%d.%m %H:%M:%S"), str(text)))
        self.reply(200, '{"ok": true}', "application/json")

    def do_GET(self):
        if self.path == "/messages":
            return self.reply(200, json.dumps([m[1] for m in messages], ensure_ascii=False), "application/json")
        feed = "".join(f"<article><small>{t} · бот поддержки</small>\n{html.escape(m)}</article>"
                       for t, m in reversed(messages)) or "<p>Сообщений пока нет.</p>"
        self.reply(200, f"<!doctype html><html lang=ru><meta charset=utf-8><title>Чат команды</title>"
                        f"<style>{STYLE}</style><h2># жалобы-от-поддержки</h2>{feed}</html>")

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
