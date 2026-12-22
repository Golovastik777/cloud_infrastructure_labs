#!/usr/bin/env bash
# После chaos.sh region: регион A оживает со старой базой. Покупатели не должны туда попасть.
source "$(dirname "$0")/lib.sh"
exec > >(tee results/region-a-returns.txt) 2>&1
[ "$(in_recovery pg-b)" = f ] || { echo "Сначала scripts/chaos.sh region"; exit 1; }
docker compose start etcd-a etcd-b etcd-c pg-a1 pg-a2 api-a1 api-a2 front-a1 front-a2 lb-a1 lb-a2
for _ in $(seq 50); do l=$(leader) && break; sleep 1; done
echo "Регион A включён, в нём снова primary: ${l:-нет}. Primary в регионе B: pg-b. Это две разные базы."
docker compose exec -T probe python probe.py 15 returns > results/raw/returns.jsonl
echo "Кто обслужил покупателя за 15 с после возврата региона A:"
python3 -c "
import json,collections
c=collections.Counter((r['kind'],'регион '+(r.get('by') or '-')[0].upper(), 'успешно' if r['ok'] else 'ошибка') for r in map(json.loads,open('results/raw/returns.jsonl')))
for k,n in sorted(c.items()): print('  ',*k,'×',n)"
echo "Заказов: в регионе A ($l) $(psql_on "$l" 'select count(*) from orders'), в регионе B $(psql_on pg-b 'select count(*) from orders')"
echo "Архивы WAL и ветки истории (timeline) в них:"
for n in "$l" pg-b; do
  psql_on "$n" 'select pg_switch_wal()' >/dev/null; sleep 3
  docker compose exec -T "$n" bash -c 'echo "   $(hostname) пишет в $PGBACKREST_REPO1_PATH: $(cd $PGBACKREST_REPO1_PATH/archive/neoshop/18-1 && ls -d 0*0 | cut -c1-8 | xargs)"'
done
