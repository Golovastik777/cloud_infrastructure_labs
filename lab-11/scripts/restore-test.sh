#!/usr/bin/env bash
# Проверка бэкапа: «случайно» удаляем все заказы и восстанавливаем базу на секунду раньше.
# Рабочая база при этом остаётся с удалёнными заказами, копия разворачивается отдельно.
source "$(dirname "$0")/lib.sh"
exec > >(tee results/restore-test.txt) 2>&1
p=$(leader) || { p=pg-b; export RESTORE_FROM=region-b; }
docker compose exec -T "$p" psql -Xq -d neoshop -c "insert into orders (client_ref, product_id, accepted_by) select 'drill-'||gen_random_uuid(), 1+g%4, 'restore-test' from generate_series(1,500) g"
echo "Primary: $p. Заказов до сбоя: $(psql_on "$p" 'select count(*) from orders')"
target=$(psql_on "$p" 'select now()'); sleep 2
psql_on "$p" 'delete from orders' >/dev/null
echo "Момент до сбоя: $target. Выполнен DELETE FROM orders."; sleep 2
for n in pg-a1 pg-a2 pg-b; do if running $n; then echo "  на $n осталось заказов: $(psql_on $n 'select count(*) from orders')"; fi; done
psql_on "$p" 'select pg_switch_wal()' >/dev/null
until [ "$(psql_on "$p" "select last_archived_time > '$target'::timestamptz + interval '1 s' from pg_stat_archiver")" = t ]; do sleep 0.5; done
echo "Восстановление на $target в отдельный контейнер:"
docker compose run --rm -T restore restore-drill.sh "$target" | sed 's/^/  /'
