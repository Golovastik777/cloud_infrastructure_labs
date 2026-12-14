#!/usr/bin/env bash
# Часть 2: индекс neoshop-logs с явным маппингом и загрузка 48 записей через _bulk.
set -euo pipefail
cd "$(dirname "$0")/.."
ES=${ES:-http://localhost:9200}

if curl -fs -o /dev/null "$ES/neoshop-logs"; then
  echo "индекс neoshop-logs уже есть, создаю заново"
  curl -fsS -X DELETE "$ES/neoshop-logs" >/dev/null
fi
curl -fsS -X PUT "$ES/neoshop-logs" -H 'Content-Type: application/json' \
  --data-binary @configs/elasticsearch/neoshop-logs-index.json; echo

# _bulk ждёт пары строк: действие + документ. Собираем их из data/neoshop-logs.ndjson.
python3 -I -c '
import sys
for line in open(sys.argv[1], encoding="utf-8"):
    if line.strip():
        print("{\"index\":{}}")
        print(line.rstrip("\n"))
' data/neoshop-logs.ndjson \
| curl -fsS -X POST "$ES/neoshop-logs/_bulk?refresh=true" -H 'Content-Type: application/x-ndjson' --data-binary @- \
| python3 -I -c 'import json,sys; r=json.load(sys.stdin); print("bulk: errors =", r["errors"], ", items =", len(r["items"]))'

curl -fsS "$ES/neoshop-logs/_count"; echo
