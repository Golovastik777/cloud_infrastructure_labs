#!/bin/bash
# Учебное восстановление: разворачивает бэкап в пустой каталог, поднимает базу,
# считает заказы. Работает в отдельном контейнере, рабочую базу не трогает.
#   restore-drill.sh ['2026-12-22 10:00:00+00']   — момент, на который восстановить
set -euo pipefail
PGDATA=/tmp/restore; mkdir -m 700 "$PGDATA"
now() { date +%s%3N; }
t0=$(now)
args=(--stanza=neoshop --pg1-path="$PGDATA" --log-level-console=warn)
if [ -n "${1:-}" ]; then args+=(--type=time "--target=$1" --target-action=promote); fi
pgbackrest "${args[@]}" restore
t1=$(now)
postgres -D "$PGDATA" -c listen_addresses='' -c archive_mode=off \
  -c config_file="$PGDATA/postgresql.conf" -c hba_file=/etc/neoshop/pg_hba.conf >/tmp/pg.log 2>&1 &
until [ "$(psql -XtAc 'select pg_is_in_recovery()' 2>/dev/null)" = f ]; do
  kill -0 $! 2>/dev/null || { cat /tmp/pg.log; exit 1; }; sleep 0.3
done
t2=$(now)
psql -XtA -d neoshop -F ' | ' -c "select 'заказов: '||count(*), 'последний: '||coalesce(max(created_at)::text,'-') from orders"
psql -XtA -d neoshop -c "select 'товаров: '||count(*) from products"
echo "копирование: $((t1-t0)) мс, докат WAL и старт: $((t2-t1)) мс, всего: $((t2-t0)) мс"
