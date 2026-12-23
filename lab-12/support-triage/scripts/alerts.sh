#!/usr/bin/env bash
# Вызывает каждый из трёх алертов настоящей поломкой и ждёт, пока Prometheus его поднимет.
# Все три сразу: ~12 минут. По одному: scripts/alerts.sh human | failing | slow
source "$(dirname "$0")/lib.sh"

wait_firing() {
  for _ in $(seq 120); do
    if curl -sf localhost:9095/api/v1/alerts | jq -e --arg a "$1" '.data.alerts[]|select(.labels.alertname==$a and .state=="firing")' >/dev/null; then
      say "СРАБОТАЛ $1"; return
    fi
    sleep 5
  done
  say "НЕ СРАБОТАЛ $1"; return 1
}

human() {
  say "TriageMostlyHuman: логи за 13 декабря не доехали, агенту нечего читать (жалобы по одной)"
  for _ in 1 2 3 4 5 6; do
    before=$(wc -l < runtime/tickets/INDEX.md)
    scripts/send.sh "Не оформляется заказ, после кнопки «Оформить» ошибка" 2026-12-13 12:30 >/dev/null
    for _ in $(seq 180); do [ "$(wc -l < runtime/tickets/INDEX.md)" -gt "$before" ] && break; sleep 1; done
  done
  wait_firing TriageMostlyHuman
}
slow() {
  say "TriageSlow: двенадцать жалоб одновременно, модель одна — собирается очередь"
  for _ in $(seq 12); do scripts/send.sh "Не оформляется заказ, после кнопки «Оформить» ошибка" 2026-12-12 19:20 >/dev/null; done
  wait_firing TriageSlow
}
failing() {
  say "TriageAgentFailing: останавливаю mcp-files, агент остаётся без инструментов"
  docker compose stop -t 1 mcp-files 2>/dev/null
  trap 'docker compose up -d --no-build --wait mcp-files 2>/dev/null' EXIT
  scripts/send.sh "Не оформляется заказ, после кнопки «Оформить» ошибка" 2026-12-12 19:20 >/dev/null
  wait_firing TriageAgentFailing
  docker compose up -d --no-build --wait mcp-files 2>/dev/null
}
if [ $# -gt 0 ]; then "$1"; else human; failing; slow; fi
