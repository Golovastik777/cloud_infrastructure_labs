#!/usr/bin/env bash
# Часть 3: ILM-политика, шаблон индекса и первый индекс с write-алиасом neoshop-app-logs.
set -euo pipefail
cd "$(dirname "$0")/.."
ES=${ES:-http://localhost:9200}
put() { curl -fsS -X PUT "$ES/$1" -H 'Content-Type: application/json' --data-binary "$2"; echo; }

# Только для демо: ILM проверяет условия раз в 10 минут, ускоряем до 10 секунд.
put _cluster/settings '{"persistent":{"indices.lifecycle.poll_interval":"10s"}}'
put _ilm/policy/neoshop-app-logs-policy @configs/elasticsearch/ilm-policy.json
put _index_template/neoshop-app-logs @configs/elasticsearch/index-template.json
if ! curl -fs -o /dev/null "$ES/_alias/neoshop-app-logs"; then
  put neoshop-app-logs-000001 @configs/elasticsearch/bootstrap-index.json
fi
curl -fsS "$ES/_cat/aliases/neoshop-app-logs?v"
