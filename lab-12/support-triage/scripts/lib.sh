# Общее для скриптов. Стенд живёт в отдельной виртуалке Colima, если она есть.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if docker context inspect colima-lab12 >/dev/null 2>&1; then export DOCKER_CONTEXT=colima-lab12; fi
N8N=http://localhost:5678
say() { printf '%s  %s\n' "$(date +%T)" "$*"; }
