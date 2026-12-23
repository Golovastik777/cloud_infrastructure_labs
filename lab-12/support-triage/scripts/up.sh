#!/usr/bin/env bash
# Поднимает стенд, заводит владельца n8n, загружает и публикует workflow. Повторный запуск безопасен.
source "$(dirname "$0")/lib.sh"
scripts/init.sh
curl -sf -m 3 http://localhost:11434/api/version >/dev/null || { echo "Ollama не отвечает: запусти «ollama serve»"; exit 1; }
ollama list | grep -q '^qwen3.5:4b' || { echo "Нет модели: ollama pull qwen3.5:4b"; exit 1; }
docker build -q -t neoshop-mcp:lab12 mcp >/dev/null
docker compose up -d --no-build --wait
if curl -sf $N8N/rest/settings | grep -q '"showSetupOnFirstLoad":true'; then
  (set -a; . ./.env; jq -n '{email:"owner@neoshop.test",firstName:"NeoShop",lastName:"DevOps",password:env.N8N_OWNER_PASSWORD}') \
    | curl -sf -o /dev/null -H 'Content-Type: application/json' -d @- $N8N/rest/owner/setup && say "владелец n8n создан: owner@neoshop.test, пароль в .env"
fi
scripts/deploy.sh
say "готово: форма $N8N/form/complaint · чат http://localhost:8090 · Grafana http://localhost:3015"
