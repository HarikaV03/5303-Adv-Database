# tests for A03, they run against my real dev database (noidx_10k_dev)
# run from the Standardizing_Api_Responses folder:   python -m pytest -v
import re
import uuid

import pytest
from fastapi.testclient import TestClient

import api

client = TestClient(api.app)

FIELDS = {"response_code", "error_response", "data", "total_size", "size", "offset", "limit"}


def check_shape(r, status):
    """every response: same 7 fields, and response_code matches the real http status"""
    body = r.json()
    assert r.status_code == status
    assert set(body) == FIELDS
    assert body["response_code"] == r.status_code
    if status < 400:
        assert body["error_response"] is None
    else:
        assert body["error_response"]["message"]
        assert body["data"] is None
    return body


def test_products_standard_response():
    body = check_shape(client.get("/api/products"), 200)
    assert isinstance(body["data"], list)
    assert body["size"] == len(body["data"])
    assert body["offset"] == 0 and body["limit"] == 100      # the defaults
    assert body["total_size"] == api.db.products.count_documents({})


def test_limit_5():
    body = check_shape(client.get("/api/products?limit=5"), 200)
    assert body["size"] <= 5 and len(body["data"]) == body["size"]
    assert body["limit"] == 5


def test_offset_skips_first_five():
    first10 = client.get("/api/products?limit=10&offset=0").json()["data"]
    page = check_shape(client.get("/api/products?limit=5&offset=5"), 200)
    assert page["data"] == first10[5:10]
    assert page["offset"] == 5


def test_search_total_size_counts_all_matches():
    body = check_shape(client.get("/api/products?q=lamp&limit=5&offset=0"), 200)
    real = api.db.products.count_documents({"product_name": {"$regex": "lamp", "$options": "i"}})
    assert body["total_size"] == real
    assert body["size"] == min(5, real)
    assert all(re.search("lamp", p["name"], re.I) for p in body["data"])


def test_pages_dont_overlap_and_cover_everything():
    total = client.get("/api/products?q=lamp&limit=1").json()["total_size"]
    seen = []
    offset = 0
    while offset < total:
        seen += [p["id"] for p in client.get(f"/api/products?q=lamp&limit=3&offset={offset}").json()["data"]]
        offset += 3
    assert len(seen) == total and len(set(seen)) == total


def test_offset_past_the_end_is_empty_not_an_error():
    body = check_shape(client.get("/api/products?q=lamp&offset=100000"), 200)
    assert body["data"] == [] and body["size"] == 0
    assert body["total_size"] > 0             # still says how many match


def test_one_product_is_a_dict():
    pid = api.db.products.find_one({}, {"_id": 1})["_id"]
    body = check_shape(client.get(f"/api/products/{pid}"), 200)
    assert isinstance(body["data"], dict) and body["data"]["id"] == pid
    assert body["size"] == 1 and body["total_size"] == 1


def test_missing_product_is_404():
    body = check_shape(client.get("/api/products/999999"), 404)
    assert body["error_response"]["message"] == "Product 999999 not found"
    assert body["size"] == 0


@pytest.mark.parametrize("bad", ["limit=0", "limit=101", "offset=-1", "limit=abc", "sort=cards.card_number"])
def test_bad_query_params_are_422(bad):
    body = check_shape(client.get(f"/api/products?{bad}"), 422)
    assert body["error_response"]["details"]


def test_customers_list():
    body = check_shape(client.get("/api/customers"), 200)
    assert body["size"] == body["total_size"] == len(body["data"]) == api.db.customers.count_documents({})


def test_one_customer_and_their_purchases():
    cid = api.db.purchases.find_one({}, {"customer_id": 1})["customer_id"]
    one = check_shape(client.get(f"/api/customers/{cid}"), 200)
    assert one["data"]["id"] == cid
    history = check_shape(client.get(f"/api/customers/{cid}/purchases"), 200)
    assert history["size"] <= 10 and history["limit"] == 10
    assert history["total_size"] == api.db.purchases.count_documents({"customer_id": cid})


def test_unknown_customer_purchases_is_404():
    check_shape(client.get("/api/customers/999999/purchases"), 404)


def new_customer(email):
    return {"first_name": "Test", "last_name": "Student", "email": email, "address": "1 Main St",
            "zipcode": "76308", "state_code": "TX", "card_type": "visa",
            "card_number": str(uuid.uuid4().int)[:16]}


def test_create_customer_201_then_duplicate_409():
    email = f"a03.{uuid.uuid4().hex[:8]}@example.com"
    made = check_shape(client.post("/api/customers", json=new_customer(email)), 201)
    assert made["data"]["name"] == "Test Student" and made["size"] == 1
    dup = check_shape(client.post("/api/customers", json=new_customer(email)), 409)
    assert "already exists" in dup["error_response"]["message"]


def test_bad_body_is_422():
    body = check_shape(client.post("/api/customers", json={**new_customer("x@y.com"), "zipcode": "abc"}), 422)
    fields = [d["loc"][-1] for d in body["error_response"]["details"]]
    assert "zipcode" in fields


def test_purchase_201():
    customer = api.db.customers.find_one({"cards.0": {"$exists": True}})
    product = api.db.products.find_one({"stock": {"$gte": 1}})
    body = check_shape(client.post("/api/purchases", json={
        "customer_id": customer["_id"], "card_id": customer["cards"][0]["card_id"],
        "product_id": product["_id"], "quantity": 1}), 201)
    assert body["data"]["quantity"] == 1 and body["size"] == 1
