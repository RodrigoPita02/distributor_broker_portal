from __future__ import annotations


def test_home_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Distributor &amp; Broker Portal" in response.text
    assert "Manufacturer Part Number" in response.text
    assert "Supplier" in response.text
    assert 'id="mpn_alternate"' not in response.text
    assert 'id="alternative_supplier"' not in response.text
    assert 'id="original_supplier"' not in response.text


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["rows"] > 0
    assert body["sheet"] == "Distributor_Broker to buy"


def test_search_and_pagination(client):
    response = client.post(
        "/api/search",
        json={
            "filters": {"plant": "REYNOSA", "supplier": "Murata"},
            "page": 1,
            "page_size": 25,
            "sort_by": "Date of Request",
            "sort_dir": "desc",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] > 0
    assert body["page"] == 1
    assert body["page_size"] == 25
    assert len(body["rows"]) <= 25
    assert "all_rows" not in body


def test_options_endpoint(client):
    response = client.post("/api/options", json={"filters": {"req": "Q072637"}})
    assert response.status_code == 200
    body = response.json()
    assert "plant" in body and "requester" in body
    assert "original_supplier" not in body
    assert "alternative_supplier" not in body


def test_refresh(client):
    response = client.post("/api/refresh")
    assert response.status_code == 200
    body = response.json()
    assert body["rows"] > 0
    assert body["status"] in {"ok", "degraded"}


def test_security_headers(client):
    response = client.get("/")
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"
