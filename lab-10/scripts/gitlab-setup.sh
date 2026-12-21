#!/usr/bin/env bash
# Настройка GitLab после первого запуска.
set -euo pipefail
cd "$(dirname "$0")/.."
export DOCKER_CONTEXT="${DOCKER_CONTEXT:-colima-lab10}"
umask 077
mkdir -p .secrets

# Единственная ручная команда внутри контейнера. Первый API-токен можно получить
# только в веб-интерфейсе или через gitlab-rails, дальше всё идёт через API.
if [ ! -s .secrets/gitlab-token ]; then
  echo "создаю API-токен (gitlab-rails, около минуты)…"
  docker compose exec -T gitlab gitlab-rails runner - > .secrets/gitlab-token <<'RUBY'
token = User.find_by_username('root').personal_access_tokens.create!(
  name: 'lab10-setup', scopes: ['api', 'create_runner'], expires_at: 30.days.from_now)
puts token.token
RUBY
fi
docker compose --progress quiet run --rm -T setup "$@"
