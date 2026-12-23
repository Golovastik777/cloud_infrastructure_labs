#!/usr/bin/env bash
# Загружает workflow.json и доступ к модели в n8n и публикует. Нужен после каждой правки workflow.json.
source "$(dirname "$0")/lib.sh"
for f in scripts/credentials.json workflow.json; do docker compose cp "$f" n8n:/tmp/ 2>/dev/null; done
docker compose exec -T n8n n8n import:credentials --input=/tmp/credentials.json 2>&1 | tail -1
docker compose exec -T n8n n8n import:workflow --input=/tmp/workflow.json 2>&1 | tail -1
docker compose exec -T n8n n8n publish:workflow --id=supportTriage0001 >/dev/null 2>&1
docker compose restart n8n 2>/dev/null; docker compose up -d --no-build --wait n8n 2>/dev/null
say "workflow опубликован"
