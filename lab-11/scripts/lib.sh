# Общее для скриптов. Стенд живёт в отдельной виртуалке Colima, если она есть.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if docker context inspect colima-lab11 >/dev/null 2>&1; then export DOCKER_CONTEXT=colima-lab11; fi
export COMPOSE_PROGRESS=quiet
say()     { printf '%s  %s\n' "$(date +%T)" "$*"; }
psql_on() { docker compose exec -T "$1" psql -XtA -d neoshop -c "$2"; }          # узел, SQL
running() { [ "$(docker compose ps -q --status running "$1" | wc -l)" -gt 0 ]; }
in_recovery() { psql_on "$1" 'select pg_is_in_recovery()' 2>/dev/null || true; }
leader() {  # primary региона A
  for n in pg-a1 pg-a2; do if running $n && [ "$(in_recovery $n)" = f ]; then echo $n; return; fi; done; return 1
}
cluster() { docker compose exec -T "$1" patronictl -c /etc/neoshop/patroni.yml list -f pretty; }
wait_sync() {  # ждём, пока Patroni признает реплику синхронной: только её он может сделать primary
  for _ in $(seq 90); do
    l=$(leader) && docker compose exec -T "$l" patronictl -c /etc/neoshop/patroni.yml list -f json 2>/dev/null \
      | grep -q 'Sync Standby' && return 0
    sleep 1
  done; return 1
}
dns_use() {  # auto — регион выбирает проверка здоровья; region-b — закрепить резервный
  cp "configs/dns/$1.zone" configs/dns/active/neoshop.test.zone
  for ns in ns1 ns2; do docker compose exec -T $ns pdns_control bind-reload-now neoshop.test >/dev/null; done
}
