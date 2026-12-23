#!/usr/bin/env bash
# Тестовый репозиторий бэкенда NeoShop. Даты и авторы заданы, поэтому хеши коммитов всегда одинаковые.
set -euo pipefail
repo=${1:?путь к репозиторию}
rm -rf "$repo"; mkdir -p "$repo"; cd "$repo"
git init -q -b main
c() {  # дата, автор, сообщение
  git add -A
  GIT_AUTHOR_NAME=$2 GIT_COMMITTER_NAME=$2 GIT_AUTHOR_EMAIL=dev@neoshop.test GIT_COMMITTER_EMAIL=dev@neoshop.test \
    GIT_AUTHOR_DATE="$1 +0000" GIT_COMMITTER_DATE="$1 +0000" git -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -qm "$3"
}
mkdir -p order-service payment-gateway neoshop-api catalog-service notification-service
cat > order-service/reservations.py <<'PY'
def reserve(conn, sku, qty):
    """Резервирует товар под заказ. Возвращает False, если остатка не хватает."""
    row = conn.execute(
        "UPDATE stock_reservations SET available = available - %s "
        "WHERE sku = %s AND available >= %s RETURNING available", (qty, sku, qty)).fetchone()
    return row is not None
PY
cat > payment-gateway/webhook.py <<'PY'
import hashlib
import hmac

SIGNATURE_HEADER = "X-Signature"


def verify(body: bytes, headers: dict, secret: bytes) -> bool:
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, headers.get(SIGNATURE_HEADER, ""))
PY
cat > neoshop-api/OrderMapper.java <<'JAVA'
class OrderMapper {
    static OrderDto toDto(Order order) {
        String city = order.getDelivery() == null ? "самовывоз" : order.getDelivery().getCity();
        return new OrderDto(order.getId(), order.getStatus(), city);
    }
}
JAVA
cat > catalog-service/queries.sql <<'SQL'
-- индекс products_category_price_idx (category_id, price)
SELECT id, name, price FROM products WHERE category_id = :category ORDER BY price LIMIT 24 OFFSET :offset;
SQL
echo 'Заказ {{ order_id }} подтверждён.' > notification-service/order_confirmed.txt
c "2026-12-08 09:12:00" "Дмитрий Орлов" "Бэкенд NeoShop: заказы, оплата, каталог, уведомления"
echo 'Спасибо за покупку! Заказ {{ order_id }} подтверждён.' > notification-service/order_confirmed.txt
c "2026-12-10 11:40:00" "Анна Белова" "notification-service: новый текст письма о заказе"
sed -i.bak 's/X-Signature/X-Provider-Signature-V2/' payment-gateway/webhook.py && rm payment-gateway/webhook.py.bak
c "2026-12-11 16:05:00" "Марат Галиев" "payment-gateway: читать подпись вебхука из нового заголовка провайдера"
cat > catalog-service/queries.sql <<'SQL'
SELECT * FROM products WHERE category_id = :category ORDER BY price;
SQL
c "2026-12-11 18:30:00" "Анна Белова" "catalog-service: отдавать категорию целиком, постраничный вывод перенести в веб"
cat > order-service/reservations.py <<'PY'
def reserve(conn, sku, qty):
    """Резервирует товар под заказ. Возвращает False, если остатка не хватает."""
    conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
    available = conn.execute(
        "SELECT available FROM stock_reservations WHERE sku = %s", (sku,)).fetchone()[0]
    if available < qty:
        return False
    conn.execute("UPDATE stock_reservations SET available = %s WHERE sku = %s", (available - qty, sku))
    return True
PY
c "2026-12-12 10:20:00" "Дмитрий Орлов" "order-service: резервировать остатки в транзакции SERIALIZABLE"
cat > neoshop-api/OrderMapper.java <<'JAVA'
class OrderMapper {
    static OrderDto toDto(Order order) {
        return new OrderDto(order.getId(), order.getStatus(), order.getDelivery().getCity());
    }
}
JAVA
c "2026-12-12 13:55:00" "Марат Галиев" "neoshop-api: упростить OrderMapper"
git log --format='%h %ad %an: %s' --date=short
