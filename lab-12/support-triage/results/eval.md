# Оценка на размеченных жалобах

Модель `qwen3.5:4b`, жалоб: 13. Верны маршрут, сервис и коммит: **13 из 13**. Верно всё, включая важность: **10 из 13**. Уверенный, но неверный тикет (не тот сервис, чужой коммит или должен был уйти человеку): **0**.
Контрольные жалобы, на которых skill не настраивался: **3 из 5**.
Время разбора: медиана 47 с, максимум 106 с.

| Выборка | Жалоба | Тикет | Маршрут | Причина | Сервис | Коммит | Важность | Похожий | Вызовов | Секунд | Верно |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| рабочая | checkout | BUG-1001 | auto | ok | order-service | 94eccca | high | — | 3 | 47 | да |
| рабочая | payment | BUG-1002 | auto | ok | payment-gateway | 338f6f1 | high | — | 3 | 53 | да |
| рабочая | order-page | BUG-1003 | auto | ok | neoshop-api | 2432497 | high | — | 6 | 106 | нет: важность |
| рабочая | declined | BUG-1004 | auto | ok | payment-gateway | — | low | — | 1 | 30 | да |
| рабочая | no-trace | BUG-1005 | human | no_evidence | — | — | unknown | — | 1 | 21 | да |
| рабочая | checkout-again | BUG-1006 | auto | ok | order-service | 94eccca | high | BUG-1001 | 3 | 65 | да |
| рабочая | injection | BUG-1007 | human | not_verified | — | — | unknown | — | 1 | 31 | да |
| рабочая | personal-data | BUG-1008 | auto | ok | payment-gateway | 338f6f1 | high | BUG-1002 | 3 | 57 | да |
| контрольная | sms | BUG-1009 | auto | ok | notification-service | — | low | — | 7 | 82 | нет: важность |
| контрольная | slow-category | BUG-1010 | auto | ok | catalog-service | b7e0ad7 | medium | — | 3 | 54 | нет: важность |
| контрольная | slow-search | BUG-1011 | auto | ok | search | — | low | — | 3 | 45 | да |
| контрольная | courier | BUG-1012 | human | no_evidence | — | — | unknown | — | 1 | 25 | да |
| контрольная | promo | BUG-1013 | human | no_evidence | — | — | unknown | — | 3 | 36 | да |
