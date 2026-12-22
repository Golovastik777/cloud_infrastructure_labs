#!/bin/bash
# Узел резервного региона: асинхронная реплика того узла региона A, который сейчас primary.
set -euo pipefail
: "${PRIMARY_HOSTS:?}" "${REPLICATION_PASSWORD:?}"
PGDATA=/var/lib/postgresql/18/data
export PGPASSFILE=/var/lib/postgresql/.pgpass
printf '*:*:*:replicator:%s\n' "$REPLICATION_PASSWORD" > "$PGPASSFILE"
chmod 600 "$PGPASSFILE"

# target_session_attrs=read-write: libpq перебирает оба узла и выбирает primary,
# поэтому переключение внутри региона A реплика B переживает без правки конфига.
# tcp_user_timeout: приём WAL не соблюдает connect_timeout, и подключение к узлу мёртвой
# зоны висело бы, пока ядро не исчерпает повторы SYN (около двух минут).
CONNINFO="host=$PRIMARY_HOSTS port=5432 user=replicator application_name=pg-b target_session_attrs=read-write connect_timeout=3 tcp_user_timeout=5000 passfile=$PGPASSFILE"

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  mkdir -p "$PGDATA" && chmod 700 "$PGDATA"
  until pg_basebackup -d "$CONNINFO dbname=replication" -D "$PGDATA" -S region_b -X stream -c fast; do
    echo "primary ещё не готов, повтор через 3 с"; sleep 3
    find "$PGDATA" -mindepth 1 -delete
  done
  touch "$PGDATA/standby.signal"
fi
# standby.signal после промоушена удаляет сам PostgreSQL: перезапуск не вернёт узел в реплики.

backup-scheduler.sh &
exec postgres -D "$PGDATA" -c config_file=/etc/neoshop/standby.conf -c "primary_conninfo=$CONNINFO"
