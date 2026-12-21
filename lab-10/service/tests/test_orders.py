"""Корзина и оплата."""


def test_add_to_cart(client):
    r = client.post("/api/cart/items")
    assert r.status_code == 200
    assert r.json()["cart_id"].startswith("c-")


def test_payment_failure_is_502_with_order_id(client):
    # Заглушка оплаты всегда отвечает ошибкой шлюза: проверяем, что API отдаёт её как 502.
    r = client.post("/api/payments")
    assert r.status_code == 502
    assert r.json()["order_id"] >= 100000
