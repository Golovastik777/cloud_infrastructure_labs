"""Каталог: список, карточка, поиск."""


def test_list_has_products(client):
    r = client.get("/api/products")
    assert r.status_code == 200
    assert len(r.json()["items"]) == 4


def test_product_card(client):
    r = client.get("/api/products/3")
    assert r.status_code == 200
    assert r.json()["price"] == 3490


def test_unknown_product_is_404(client):
    assert client.get("/api/products/999").status_code == 404


def test_search_is_case_insensitive(client):
    r = client.get("/api/products/search", params={"q": "ЧАЙНИК"})
    assert [p["id"] for p in r.json()["hits"]] == [3]
