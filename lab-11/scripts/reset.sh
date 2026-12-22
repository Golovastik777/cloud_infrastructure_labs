#!/usr/bin/env bash
# Возврат стенда к началу: удаляет контейнеры и тома этой лабы и поднимает всё заново.
source "$(dirname "$0")/lib.sh"
docker compose --profile tools down -v
cp configs/dns/auto.zone configs/dns/active/neoshop.test.zone
scripts/up.sh
