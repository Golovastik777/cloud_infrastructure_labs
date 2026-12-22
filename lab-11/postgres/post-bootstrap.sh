#!/bin/bash
# Выполняется один раз на первом primary: роль сервиса, база, таблицы, каталог.
set -euo pipefail
psql -X -v ON_ERROR_STOP=1 -d postgres -v pw="$APP_PASSWORD" <<'SQL'
CREATE ROLE neoshop_app LOGIN PASSWORD :'pw';
CREATE DATABASE neoshop OWNER neoshop_app;
SQL
psql -X -v ON_ERROR_STOP=1 -d neoshop <<'SQL'
SET ROLE neoshop_app;
CREATE TABLE products (id int PRIMARY KEY, name text NOT NULL, price int NOT NULL);
INSERT INTO products VALUES
  (1, 'Смартфон Neo X', 49990), (2, 'Робот-пылесос Clean 3', 21990),
  (3, 'Чайник Steel 1.7 л', 3490), (4, 'Наушники Air Pro', 12990);
CREATE TABLE orders (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  client_ref text NOT NULL UNIQUE,          -- номер попытки от клиента: повтор не создаёт второй заказ
  product_id int NOT NULL REFERENCES products,
  accepted_by text NOT NULL,                -- какой экземпляр API принял
  created_at timestamptz NOT NULL DEFAULT now()
);
SQL
