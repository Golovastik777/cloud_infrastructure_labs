# Один образ на все узлы PostgreSQL: Patroni в основном регионе, реплика в резервном,
# учебное восстановление из бэкапа. Репозиторий PGDG уже подключён в базовом образе.
FROM postgres:18.7-trixie

RUN apt-get update \
 && apt-get install -y --no-install-recommends patroni pgbackrest curl jq \
 && rm -rf /var/lib/apt/lists/* \
 && install -d -o postgres -g postgres -m 750 /var/lib/pgbackrest /var/log/pgbackrest /var/spool/pgbackrest

COPY run-patroni.sh run-standby.sh backup-scheduler.sh post-bootstrap.sh restore-drill.sh /usr/local/bin/
COPY patroni.yml standby.conf pg_hba.conf /etc/neoshop/

USER postgres
ENTRYPOINT []
CMD ["run-patroni.sh"]
