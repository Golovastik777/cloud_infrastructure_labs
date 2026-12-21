#!/usr/bin/env bash
# Обёртка над scripts/pipelines.py: запускается в сети инструментов, как и настройка GitLab.
set -euo pipefail
cd "$(dirname "$0")/.."
export DOCKER_CONTEXT="${DOCKER_CONTEXT:-colima-lab10}"
docker compose --progress quiet run --rm -T --entrypoint python setup /lab/scripts/pipelines.py "$@"
