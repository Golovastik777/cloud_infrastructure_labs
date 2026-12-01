#!/bin/sh
# Замедляет канал от primary к реплике, как будто реплика в другой AZ или регионе.
# Контейнер живёт в сетевом пространстве pg-primary (network_mode: service:pg-primary),
# поэтому правила tc действуют на исходящий трафик primary — то есть на поток WAL.
# Режется только трафик на адрес реплики; сервис и всё остальное идут как обычно.
set -eu

DEV=eth0
REPLICA_IP=$(getent hosts "$REPLICA_HOST" | awk '{print $1; exit}')
[ -n "$REPLICA_IP" ] || { echo "slow-link: не нашёл адрес $REPLICA_HOST"; exit 1; }

cleanup() {
    tc qdisc del dev "$DEV" root 2>/dev/null || true
    echo "slow-link: канал до $REPLICA_HOST снова обычный"
    exit 0
}
trap cleanup TERM INT

tc qdisc del dev "$DEV" root 2>/dev/null || true
# prio на 4 полосы: обычный трафик раскладывается по полосам 1–3 (стандартный priomap),
# в 4-ю попадает только то, что поймал фильтр, — пакеты на адрес реплики.
tc qdisc add dev "$DEV" root handle 1: prio bands 4 priomap 1 2 2 2 1 2 0 0 1 1 1 1 1 1 1 1
# Полоса 4 — «далёкий канал»: задержка и ограничение полосы. limit — очередь в пакетах,
# чтобы под нагрузкой пакеты копились, как в буфере реального канала, а не терялись.
tc qdisc add dev "$DEV" parent 1:4 handle 40: netem delay "$LINK_DELAY" rate "$LINK_RATE" limit 100000
tc filter add dev "$DEV" parent 1: protocol ip prio 1 u32 match ip dst "$REPLICA_IP/32" flowid 1:4

echo "slow-link: $REPLICA_HOST ($REPLICA_IP) теперь за каналом delay=$LINK_DELAY rate=$LINK_RATE"
tc qdisc show dev "$DEV"

sleep infinity &
wait $!
