#!/bin/bash
# Планировщик бэкапов. Запущен на каждом узле, работает только на том, который сейчас primary.
# Поэтому отдельной машины с cron, которая сама могла бы упасть, нет.
#   полный — раз в 7 дней, дифференциальный — раз в сутки, инкрементальный — раз в 6 часов.
# WAL уходит в архив непрерывно, это делает archive_command.
export PGBACKREST_LOG_LEVEL_CONSOLE=${PGBACKREST_LOG_LEVEL_CONSOLE:-warn}
last() {  # секунд с последнего бэкапа, тип которого подходит под $1
  pgbackrest info --stanza=neoshop --output=json 2>/dev/null \
    | jq -r --arg t "$1" 'now - ([.[0].backup[]? | select(.type | test($t)) | .timestamp.stop] | max // 0) | floor'
}
while sleep "${BACKUP_CHECK_INTERVAL:-15}"; do
  [ "$(psql -XtAc 'select pg_is_in_recovery()' 2>/dev/null)" = f ] || continue
  if [ "$(pgbackrest info --stanza=neoshop --output=json 2>/dev/null | jq -r '.[0].status.code // 99')" = 99 ] \
     || ! pgbackrest info --stanza=neoshop --output=json | jq -e '.[0].db | length > 0' >/dev/null; then
    pgbackrest --stanza=neoshop stanza-create || continue
  fi
  if   [ "$(last '^full$')" -gt $((7*86400)) ];        then type=full
  elif [ "$(last '^(full|diff)$')" -gt 86400 ];        then type=diff
  elif [ "$(last '^(full|diff|incr)$')" -gt 21600 ];   then type=incr
  else continue; fi
  start=$(date +%s)
  pgbackrest --stanza=neoshop --type="$type" backup \
    && echo "backup: $type готов за $(( $(date +%s) - start )) с на $(hostname)"
done
