#!/usr/bin/env bash
# Поднимает стенд и ждёт, пока он станет отказоустойчивым: две реплики и первый полный бэкап.
source "$(dirname "$0")/lib.sh"
scripts/init.sh
# Образов два, а сервисов на них больше: собираем каждый один раз, иначе сборки мешают друг другу.
docker compose build pg-a1 api-a1
docker compose up -d --no-build
say "ждём синхронную реплику"; wait_sync
say "ждём реплику в регионе B"
until [ "$(psql_on "$(leader)" "select count(*) from pg_stat_replication where application_name='pg-b' and state='streaming'")" = 1 ]; do sleep 1; done
say "ждём первый полный бэкап"
until docker compose exec -T "$(leader)" pgbackrest info --stanza=neoshop --output=json | grep -q '"type":"full"'; do sleep 2; done
say "готово"
