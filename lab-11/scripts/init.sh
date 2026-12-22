#!/usr/bin/env bash
# Готовит .env со случайными паролями и зону DNS в обычном режиме.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  while IFS= read -r line; do
    case $line in *=change-me) echo "${line%%=*}=$(openssl rand -hex 24)";; *) echo "$line";; esac
  done < .env.example | (umask 077; cat > .env)
  echo ".env создан"
fi
mkdir -p configs/dns/active results/raw
[ -f configs/dns/active/neoshop.test.zone ] || cp configs/dns/auto.zone configs/dns/active/neoshop.test.zone
