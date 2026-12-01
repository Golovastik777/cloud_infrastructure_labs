#!/bin/bash
# Выполняется один раз — при первом старте primary на пустом томе
# (стандартный механизм образа postgres: /docker-entrypoint-initdb.d).
# Реплика сюда не попадает: она получает роли и таблицу копией с primary.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v repl_pw="$REPLICATION_PASSWORD" -v app_pw="$APP_PASSWORD" \
     -v exporter_pw="$EXPORTER_PASSWORD" <<'SQL'
-- Роль для потока WAL: может только реплицировать, читать таблицы не может.
CREATE ROLE replicator WITH LOGIN REPLICATION PASSWORD :'repl_pw';

-- Роль экспортёра метрик: встроенная pg_monitor даёт чтение статистики
-- (pg_stat_*, слоты, размеры), но не данных магазина и не суперпользователя.
CREATE ROLE exporter WITH LOGIN PASSWORD :'exporter_pw' IN ROLE pg_monitor;

-- Роль сервиса: читать и создавать товары, больше ничего (наименьшие привилегии).
CREATE ROLE neoshop_app WITH LOGIN PASSWORD :'app_pw';

CREATE TABLE products (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        text           NOT NULL,
    price       numeric(10, 2) NOT NULL,
    created_at  timestamptz    NOT NULL DEFAULT clock_timestamp()
);

GRANT SELECT, INSERT ON products TO neoshop_app;
GRANT USAGE ON SEQUENCE products_id_seq TO neoshop_app;

-- Слот репликации: primary хранит WAL, пока реплика replica1 его не подтвердит.
SELECT pg_create_physical_replication_slot('replica1');
SQL
