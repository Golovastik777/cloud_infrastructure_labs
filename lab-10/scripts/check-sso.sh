#!/usr/bin/env bash
# Проверка единого входа: GitLab и Grafana одним логином Keycloak.
set -euo pipefail
cd "$(dirname "$0")/.."
export DOCKER_CONTEXT="${DOCKER_CONTEXT:-colima-lab10}"
set -a; . ./.env; set +a
docker run --rm --network neoshop-lab10_tools -e SSO_USER_PASSWORD \
  -v "$PWD/certs/ca.crt:/ca.crt:ro" -v "$PWD/scripts/check_sso.py:/check_sso.py:ro" \
  python:3.12.14-slim python /check_sso.py
