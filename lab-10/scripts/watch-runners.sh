#!/usr/bin/env bash
# Раз в 2 секунды: что происходит на обоих раннерах.
#   статический — один и тот же контейнер раннера и контейнеры задач рядом с ним;
#   динамический — поды задач в Kubernetes, которые появляются и исчезают.
# Остановка — Ctrl+C. Пример: scripts/watch-runners.sh | tee runners.log
export DOCKER_CONTEXT="${DOCKER_CONTEXT:-colima-lab10}"
printf '%-8s | %-34s | %s\n' "время" "статический: раннер / задачи" "динамический: поды задач"
while true; do
  runner=$(docker ps -q --filter name=neoshop-lab10-runner-static | cut -c1-12)
  jobs=$(docker ps -q --filter label=com.gitlab.gitlab-runner.type=build | wc -l | tr -d ' ')
  pods=$(kubectl --context colima-lab10 -n gitlab-runner get pods --no-headers 2>/dev/null |
         awk '$1 ~ /^runner-/ {printf "%s(%s) ", substr($1, length($1)-4), $3}')
  printf '%-8s | %-34s | %s\n' "$(date +%T)" "контейнер $runner, задач: $jobs" "${pods:-нет}"
  sleep 2
done
