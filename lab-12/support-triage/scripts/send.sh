#!/usr/bin/env bash
# Отправляет жалобу через ту же форму, что и оператор.
# Пример: scripts/send.sh "Не могу оформить заказ" 2026-12-12 19:20 [номер заказа]
source "$(dirname "$0")/lib.sh"
curl -sf -m 20 -F "field-0=${1:?текст жалобы}" -F "field-1=${4:-}" -F "field-2=${2:?дата}" -F "field-3=${3:?время}" \
  "$N8N/form/complaint" >/dev/null && say "жалоба отправлена"
