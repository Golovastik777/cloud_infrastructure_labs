#!/usr/bin/env bash
# Состояние стенда одной страницей: кто primary, где реплики, что отвечает DNS, какие есть бэкапы.
source "$(dirname "$0")/lib.sh"
if l=$(leader); then
  echo "Регион A, primary: $l"; cluster "$l"
  echo "Реплики на primary (sync — вторая зона, async — регион B):"
  docker compose exec -T "$l" psql -X -d neoshop -c \
    "select application_name, client_addr, state, sync_state, pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn)) as lag from pg_stat_replication order by 1"
else echo "Регион A: primary нет"; fi
if running pg-b; then echo "Регион B, pg-b: $([ "$(in_recovery pg-b)" = t ] && echo 'реплика' || echo 'PRIMARY')"; fi
echo "DNS:"
docker compose exec -T probe python - <<'PY'
import dns.resolver
for ns in ("10.21.250.1", "10.21.250.2"):
    r = dns.resolver.Resolver(configure=False); r.nameservers = [ns]
    for h in ("www", "api"):
        a = r.resolve(h + ".neoshop.test", "A")
        print(f"  {ns}  {h}.neoshop.test  TTL {a.rrset.ttl}  ->", ", ".join(sorted(x.address for x in a)))
PY
for n in ${l:-} pg-b; do
  if running "$n" && [ "$(in_recovery "$n")" = f ]; then echo "Бэкапы, которые пишет $n:"; docker compose exec -T "$n" pgbackrest info --stanza=neoshop | sed 's/^/  /'; fi
done
