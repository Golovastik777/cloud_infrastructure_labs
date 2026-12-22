#!/bin/bash
# Узел основного региона: планировщик бэкапов в фоне, Patroni — главный процесс.
set -euo pipefail
backup-scheduler.sh &
exec patroni /etc/neoshop/patroni.yml
