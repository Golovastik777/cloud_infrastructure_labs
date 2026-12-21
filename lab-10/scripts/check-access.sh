#!/usr/bin/env bash
# Проверка рубежа: одни и те же адреса с рабочего места администратора и «из интернета».
# Первый столбец — запросы с этого Mac (192.168.64.1), второй — из контейнера
# outsider в отдельной сети (203.0.113.50).
set -euo pipefail
cd "$(dirname "$0")/.."
export DOCKER_CONTEXT="${DOCKER_CONTEXT:-colima-lab10}"
LAB_IP="${LAB_IP:-192.168.64.4}"
G=https://gitlab.neoshop.test; R=https://registry.neoshop.test; K=https://auth.neoshop.test

URLS=(
  "$G/users/sign_in"
  "$G/api/v4/version"
  "$K/realms/neoshop/.well-known/openid-configuration"
  "$G/admin"
  "$G/api/v4/application/settings"
  "$K/admin/"
  "$R/v2/"
  "$G/-/metrics"
  "$G/-/readiness"
)
# Попытки обойти правило для /admin: двойной слеш, кодирование, расширение, путь через «..».
TRICKS=( "$G//admin" "$G/%61dmin" "$G/admin.json" "$G/users/../admin" "$G/admin/users" )

FMT='%{http_code}\n'
mac() {
  for u in "$@"; do
    h=${u#https://}; h=${h%%/*}
    curl -s -o /dev/null --path-as-is -w "$FMT" --cacert certs/ca.crt --resolve "$h:443:$LAB_IP" "$u"
  done
}
outside() {
  docker compose --progress quiet run --rm -T --entrypoint sh outsider -c \
    'for u in "$@"; do curl -s -o /dev/null --path-as-is -H "X-Forwarded-For: 192.168.64.1" -w "%{http_code}\n" --cacert /ca.crt "$u"; done' _ "$@"
}
table() {
  paste -d' ' <(mac "$@") <(outside "$@") <(printf '%s\n' "$@") |
    awk '{printf "%-14s %-14s %s\n", $1, $2, $3}'
}

printf '%-14s %-14s %s\n' "админ" "снаружи" "адрес"
table "${URLS[@]}"
echo; echo "Обход правила для /admin:"
table "${TRICKS[@]}"
