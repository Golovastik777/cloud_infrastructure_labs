---
id: BUG-1001
route: auto
reason: ok
severity: high
service: order-service
similar: 
started: 2026-12-22T18:44:21.822Z
finished: 2026-12-22T18:45:08.704Z
duration_s: 47
tool_calls: 3
---
# BUG-1001 · ошибка резервирования товара из-за конфликта транзакций

**Жалоба** (2026-12-12 19:20 UTC, заказ не указан)

> Покупатель нажимает «Оформить заказ», ждёт несколько секунд и видит ошибку. Пробовал дважды.

**Сервис:** order-service, команда «заказы»
**Важность:** высокая

**Вероятная причина** (предположение агента)

добавление уровня изоляции SERIALIZABLE привело к конфликту при одновременных обновлениях таблицы stock_reservations, что вызвало ошибку тайм-аута и блокировку транзакции.

**Лог запроса** (сверен с источником)

```
19:17:16 ERROR neoshop-api trace=e86c68cd Checkout failed: upstream order-service timeout after 5000 ms, user_id=u-33102
19:17:16 ERROR order-service trace=e86c68cd Stock reservation conflict for sku=SKU-40417, requested=2, available=0
19:17:16 ERROR postgresql trace=e86c68cd could not serialize access due to concurrent update on table stock_reservations
```

**Подозрительный коммит:** 94eccca order-service: резервировать остатки в транзакции SERIALIZABLE
**Похожий тикет:** нет
