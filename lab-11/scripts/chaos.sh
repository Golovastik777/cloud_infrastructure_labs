#!/usr/bin/env bash
# Хаос-эксперименты. Всё время покупатель (probe) ходит на сайт, итог — сколько он ждал.
#   chaos.sh instance   — убит один экземпляр фронтенда
#   chaos.sh zone       — отключена зона a: балансировщик, фронт, API, primary базы, узел etcd
#   chaos.sh region     — отключён весь регион A, база поднимается в регионе B по runbook
source "$(dirname "$0")/lib.sh"
what=${1:?instance | zone | region}; raw=results/raw; mkdir -p $raw
mark() { printf '{"t": %s, "event": "%s"}\n' "$(docker compose exec -T probe date +%s.%3N)" "$1" >> "$raw/$what.events"; say "$1"; }
probe() { docker compose exec -T probe python probe.py "$1" "$what" > "$raw/$what.jsonl" & probe_pid=$!; }
kill_label() { docker ps -q --filter label=com.docker.compose.project=neoshop-lab11 "$@" | xargs docker kill >/dev/null; }
: > "$raw/$what.events"

case $what in
instance)
  probe 35; sleep 8
  mark "убит front-a1"; docker compose kill front-a1
  sleep 15; docker compose start front-a1; mark "front-a1 запущен снова"; wait $probe_pid ;;
zone)
  # Худший случай: в отключаемой зоне стоит primary.
  if [ "$(leader)" != pg-a1 ]; then
    docker compose exec -T pg-a1 patronictl -c /etc/neoshop/patroni.yml switchover neoshop --leader pg-a2 --candidate pg-a1 --force >/dev/null
  fi
  wait_sync; sleep 2
  probe 60; sleep 8
  mark "отключена зона a"; kill_label --filter label=neoshop.region=a --filter label=neoshop.zone=a
  for _ in $(seq 60); do if [ "$(in_recovery pg-a2)" = f ]; then break; fi; sleep 0.5; done
  mark "pg-a2 стал primary"
  until [ "$(psql_on pg-a2 "select count(*) from pg_stat_replication where application_name='pg-b' and state='streaming'")" = 1 ]; do sleep 0.5; done
  mark "pg-b (регион B) получает данные от pg-a2"
  wait $probe_pid
  cluster pg-a2 | tee "$raw/zone.cluster"
  mark "зона a включена"; docker compose start lb-a1 front-a1 api-a1 pg-a1 etcd-a
  wait_sync; mark "pg-a1 вернулся синхронной репликой"; cluster pg-a2 | tee -a "$raw/zone.cluster"
  # Реплика региона B должна пережить и переключение, и собственный перезапуск.
  docker compose restart pg-b; sleep 6
  mark "после перезапуска pg-b: заказов на pg-a2 $(psql_on pg-a2 'select count(*) from orders'), на pg-b $(psql_on pg-b 'select count(*) from orders')" ;;
region)
  wait_sync; sleep 2
  probe 80; sleep 8
  mark "отключён регион A"; kill_label --filter label=neoshop.region=a
  # Пауза вместо решения дежурного: в жизни это до 10 минут, см. runbook.
  sleep 45; mark "запущен failover-region.sh"
  scripts/failover-region.sh --region-a-is-down | tee "$raw/region.runbook"; mark "runbook выполнен"
  wait $probe_pid ;;
esac
scripts/report.py "$what"
