#!/bin/bash
# Точка входа реплики. Если том пустой — снимаем копию с primary (pg_basebackup),
# дальше запускаем обычный docker-entrypoint.sh образа postgres: он видит готовый
# каталог данных и не делает initdb.
set -euo pipefail

if [ ! -s "$PGDATA/PG_VERSION" ]; then
    echo "replica: каталог данных пуст, снимаю базовую копию с ${PRIMARY_HOST}"
    mkdir -p "$PGDATA"
    chown postgres:postgres "$PGDATA"
    chmod 700 "$PGDATA"

    until pg_isready -q -h "$PRIMARY_HOST" -p 5432; do
        echo "replica: жду primary..."
        sleep 1
    done

    # -X stream  — WAL, накопившийся за время копирования, тянется вторым потоком
    # -S replica1 — копия и дальнейший поток идут через слот, созданный на primary
    # -R          — записать primary_conninfo и standby.signal: узел стартует как реплика
    gosu postgres env PGPASSWORD="$REPLICATION_PASSWORD" \
        pg_basebackup -h "$PRIMARY_HOST" -p 5432 -U replicator \
                      -D "$PGDATA" -X stream -S replica1 -R
    echo "replica: базовая копия готова"
fi

exec docker-entrypoint.sh "$@"
