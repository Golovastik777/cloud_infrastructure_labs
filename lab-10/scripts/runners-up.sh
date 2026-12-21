#!/usr/bin/env bash
# Запускает оба раннера. Токены к этому моменту создал scripts/gitlab-setup.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
export DOCKER_CONTEXT="${DOCKER_CONTEXT:-colima-lab10}"
K="kubectl --context colima-lab10 -n gitlab-runner"
umask 077

for t in neoshop-static neoshop-dynamic; do
  [ -s ".secrets/$t.token" ] || { echo "нет .secrets/$t.token: сначала запусти scripts/gitlab-setup.sh" >&2; exit 1; }
done

# Статический: готовый config.toml с токеном, контейнер работает постоянно.
mkdir -p .secrets/runner-static
sed "s|__TOKEN__|$(cat .secrets/neoshop-static.token)|" \
  configs/runner-static/config.template.toml > .secrets/runner-static/config.toml
docker compose --profile runners up -d runner-static

# Динамический: диспетчер в Kubernetes, поды под задачи он создаёт сам.
kubectl --context colima-lab10 create namespace gitlab-runner --dry-run=client -o yaml |
  kubectl --context colima-lab10 apply -f -
$K create secret generic neoshop-ca --dry-run=client -o yaml \
  --from-file=ca.crt=certs/ca.crt \
  --from-file=gitlab.neoshop.test.crt=certs/ca.crt | $K apply -f -
$K create secret generic gitlab-runner-token --dry-run=client -o yaml \
  --from-literal=runner-registration-token="" \
  --from-file=runner-token=.secrets/neoshop-dynamic.token | $K apply -f -
helm --kube-context colima-lab10 -n gitlab-runner upgrade --install gitlab-runner \
  gitlab-runner --repo https://charts.gitlab.io --version 0.95.2 \
  -f configs/runner-k8s/values.yaml --wait --timeout 5m | head -5
