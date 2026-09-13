"""
Smoke tests -- prove the wiring works. Extend these as you implement phases.

A tiny database is generated once per test session into a temp file, and
app.db.DB_PATH is pointed at it before the app is imported.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest

STARTER = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    db = tmp_path_factory.mktemp("data") / "test.db"

    import scale_data
    scale_data.build(str(db), customers=200, products=150, zipcodes=60,
                     purchases=3_000, skew=True, seed=7)

    os.environ["DB_PATH"] = str(db)
    os.environ.pop("API_KEYS", None)          # dev mode -> no key needed

    from fastapi.testclient import TestClient
    import app.db
    importlib.reload(app.db)                  # pick up DB_PATH
    import app.main
    importlib.reload(app.main)

    with TestClient(app.main.app) as c:
        yield c


def test_health(client):
    print("Running test_health")
    assert client.get("/health").json() == {"ok": True}


def test_get_customer_ok(client):
    print("Running test_get_customer_ok")
    r = client.get("/customers/1")
    assert r.status_code == 200
    body = r.json()
    assert body["customer_id"] == 1
    assert "@" in body["email"]
    assert len(body["state_code"]) == 2


def test_get_customer_404(client):
    print("Running test_get_customer_404")
    assert client.get("/customers/999999").status_code == 404


def test_products_pagination(client):
    print("Running test_products_pagination")
    r = client.get("/products", params={"limit": 10, "offset": 5})
    assert r.status_code == 200
    assert len(r.json()) == 10


def test_purchases_date_range(client):
    print("Running test_purchases_date_range")
    r = client.get("/purchases", params={"start": "2024-01-01", "end": "2027-01-01", "limit": 5})
    assert r.status_code == 200
    assert 1 <= len(r.json()) <= 5


def test_customer_purchases(client):
    print("Running test_customer_purchases")
    r = client.get("/customers/1/purchases")
    assert r.status_code == 200
    rows = r.json()
    assert isinstance(rows, list)
    if rows:
        row = rows[0]
        assert "product_name" in row
        assert "department" in row
        assert "amount" in row


def test_revenue_by_state(client):
    print("Running test_revenue_by_state")
    r = client.get("/stats/revenue-by-state")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) >= 1
    assert {"key", "num_purchases", "revenue"} <= set(rows[0].keys())


def test_revenue_by_month(client):
    print("Running test_revenue_by_month")
    r = client.get("/stats/revenue-by-month")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) >= 1
    assert len(rows[0]["key"]) == 7  # YYYY-MM


def test_top_products(client):
    print("Running test_top_products")
    r = client.get("/products/top", params={"by": "revenue", "limit": 5})
    assert r.status_code == 200
    rows = r.json()
    assert 1 <= len(rows) <= 5
    assert rows[0]["revenue"] >= rows[-1]["revenue"]
