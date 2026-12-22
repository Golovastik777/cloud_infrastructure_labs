#!/usr/bin/env bash
# Runbook «потерян регион A», шаги 2–7: перевод базы и API в регион B.
# Запускает человек: из региона B не отличить гибель региона A от обрыва связи с ним,
# а промоушен при живом primary даёт две расходящиеся базы (split brain).
#   failover-region.sh --region-a-is-down
source "$(dirname "$0")/lib.sh"
[ "${1:-}" = --region-a-is-down ] || { echo "Подтверди, что регион A недоступен: --region-a-is-down"; exit 2; }
t0=$(date +%s); step() { say "[$(( $(date +%s) - t0 )) с] $*"; }

step "Проверка: в регионе A нет живого primary"
if l=$(leader); then echo "СТОП: $l жив и принимает запись. Сначала изолируй регион A."; exit 1; fi
[ "$(in_recovery pg-b)" = t ] || { echo "СТОП: pg-b не реплика"; exit 1; }

step "DNS закреплён за регионом B: оживший регион A трафик не заберёт"
dns_use region-b

step "Точка восстановления: последняя транзакция на pg-b — $(psql_on pg-b "select coalesce(pg_last_xact_replay_timestamp()::text,'нет')")"
step "Промоушен pg-b"
psql_on pg-b "select pg_promote(true, 60)" >/dev/null
[ "$(in_recovery pg-b)" = f ]

step "API и фронтенд региона B: с 1 до 3 экземпляров"
docker compose up -d --no-deps --no-recreate --scale api-b=3 --scale front-b=3 api-b front-b

step "Проверка: тестовый заказ через публичный адрес"
for _ in $(seq 60); do
  if docker compose exec -T probe python -c "
import httpx,uuid
r=httpx.post('http://api.neoshop.test/orders',json={'client_ref':'runbook-'+uuid.uuid4().hex},timeout=5)
print('  заказ', r.json().get('id'), 'принял', r.headers.get('X-Served-By')); raise SystemExit(r.status_code!=201)" 2>/dev/null; then ok=1; break; fi
  sleep 1
done
[ "${ok:-}" = 1 ] || { echo "заказы не принимаются"; exit 1; }
step "Новый архив региона B: ждём первый полный бэкап"
until docker compose exec -T pg-b pgbackrest info --stanza=neoshop --output=json | grep -q '"type":"full"'; do sleep 1; done
step "Готово: заказы принимаются, бэкап региона B есть"
