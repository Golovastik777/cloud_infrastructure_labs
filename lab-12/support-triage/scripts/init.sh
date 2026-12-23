#!/usr/bin/env bash
# Готовит .env со случайными паролями, тестовый репозиторий и список тикетов.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  while IFS= read -r line; do
    # Aa1 — чтобы пароль прошёл правила n8n: заглавная буква и цифра.
    case $line in *=change-me) echo "${line%%=*}=Aa1$(openssl rand -hex 20)";; *) echo "$line";; esac
  done < .env.example | (umask 077; cat > .env)
  echo ".env создан"
fi
mkdir -p runtime/tickets
[ -d runtime/repo/.git ] || scripts/seed_repo.sh runtime/repo >/dev/null
[ -f runtime/tickets/INDEX.md ] || cp data/tickets-seed/INDEX.md runtime/tickets/
