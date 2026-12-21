#!/usr/bin/env bash
# Готовит то, что нельзя хранить в git: .env со случайными паролями и сертификаты.
# Повторный запуск ничего не перезаписывает.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

if [ ! -f .env ]; then
  # Пароль из 24 случайных байт, без символов, которые мешают в .env и адресах.
  rnd() { openssl rand -base64 24 | tr '+/' 'xy' | tr -d '='; }
  while IFS= read -r line; do
    case "$line" in
      *=change-me) echo "${line%%=*}=$(rnd)" ;;
      *) echo "$line" ;;
    esac
  done < .env.example > .env
  echo "создан .env (пароли случайные)"
fi

mkdir -p certs
if [ ! -f certs/ca.crt ]; then
  # Свой центр сертификации: ему доверяют GitLab, Grafana и раннеры.
  openssl req -x509 -newkey rsa:2048 -nodes -days 825 -sha256 \
    -keyout certs/ca.key -out certs/ca.crt -subj "/CN=NeoShop Lab CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
  echo "создан центр сертификации certs/ca.crt"
fi
if [ ! -f certs/neoshop.crt ]; then
  # Сертификат nginx, подписанный этим центром.
  openssl req -newkey rsa:2048 -nodes -keyout certs/neoshop.key -out certs/neoshop.csr \
    -subj "/CN=neoshop.test" 2>/dev/null
  openssl x509 -req -in certs/neoshop.csr -CA certs/ca.crt -CAkey certs/ca.key -CAcreateserial \
    -days 397 -sha256 -out certs/neoshop.crt -extfile <(cat <<EXT
subjectAltName=DNS:gitlab.neoshop.test,DNS:registry.neoshop.test,DNS:auth.neoshop.test,DNS:grafana.neoshop.test
extendedKeyUsage=serverAuth
basicConstraints=CA:FALSE
EXT
) 2>/dev/null
  rm -f certs/neoshop.csr
  echo "создан сертификат certs/neoshop.crt"
fi
chmod 644 certs/*.crt

# Копия для GitLab: он меняет права на доверенные сертификаты, поэтому получает свою.
mkdir -p certs/gitlab-trusted
cp certs/ca.crt certs/gitlab-trusted/neoshop-ca.crt
chmod 755 certs/gitlab-trusted
