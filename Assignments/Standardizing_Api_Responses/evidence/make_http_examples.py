# runs a bunch of real requests against my api and writes what came back into http_examples.md
# run from the Standardizing_Api_Responses folder:   python evidence/make_http_examples.py
import json
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from fastapi.testclient import TestClient   # noqa: E402
import api                                   # noqa: E402

client = TestClient(api.app)
email = f"a03.demo.{uuid.uuid4().hex[:6]}@example.com"
customer = {"first_name": "Harika", "last_name": "Demo", "email": email, "address": "1 Main St",
            "zipcode": "76308", "state_code": "TX", "card_type": "visa",
            "card_number": str(uuid.uuid4().int)[:16]}
pid = api.db.products.find_one({}, {"_id": 1}, sort=[("_id", 1)])["_id"]

examples = [
    ("Products with limit=5", "GET", "/api/products?limit=5&offset=0", None),
    ("Search for lamp, second page of 3", "GET", "/api/products?q=lamp&limit=3&offset=3", None),
    ("Offset past the end (empty list, still 200)", "GET", "/api/products?q=lamp&offset=500", None),
    ("One product (data is a dict)", "GET", f"/api/products/{pid}", None),
    ("Product that doesn't exist", "GET", "/api/products/999999", None),
    ("Bad pagination (limit=0)", "GET", "/api/products?limit=0", None),
    ("Create a customer", "POST", "/api/customers", customer),
    ("Same email again", "POST", "/api/customers", customer),
    ("Bad request body (zipcode)", "POST", "/api/customers", {**customer, "email": "new@x.com", "zipcode": "abc"}),
]

out = ["# HTTP examples", "",
       "Made by `evidence/make_http_examples.py`, these are real responses from my api on my dev database.", ""]
for title, method, url, body in examples:
    r = client.request(method, url, json=body)
    data = r.json()
    if isinstance(data.get("data"), list) and len(data["data"]) > 3:
        data["data"] = data["data"][:3] + [f"... {len(r.json()['data']) - 3} more"]   # keep the file short
    out += [f"## {title}", "", f"`{method} {url}` → **HTTP {r.status_code}**", ""]
    if body:
        out += ["Request body:", "", "```json", json.dumps(body, indent=2), "```", ""]
    out += ["```json", json.dumps(data, indent=2), "```", ""]

(HERE / "http_examples.md").write_text("\n".join(out))
print(f"wrote {len(examples)} examples to evidence/http_examples.md")
