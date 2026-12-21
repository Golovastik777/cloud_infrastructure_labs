"""Служебное: живость, метрики, trace_id."""


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_route_label_is_template(client):
    # В метрике должен быть шаблон пути, иначе каждый id товара станет отдельным рядом.
    client.get("/api/products/1")
    text = client.get("/metrics").text
    assert 'route="/api/products/{product_id}"' in text
    assert 'route="/api/products/1"' not in text


def test_trace_id_in_response(client):
    assert len(client.get("/api/products").headers["X-Trace-Id"]) == 32
