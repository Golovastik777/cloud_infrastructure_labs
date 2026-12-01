# Маленький образ с tc: эмуляция медленного канала primary → реплика (Лаба 6, Часть 3).
FROM alpine:3.22
RUN apk add --no-cache iproute2
COPY slow-link.sh /usr/local/bin/slow-link.sh
ENTRYPOINT ["/usr/local/bin/slow-link.sh"]
