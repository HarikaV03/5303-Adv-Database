"""check_routes.py -- 06_queries artifact #2, for one running API.

    python scripts/check_routes.py http://127.0.0.1:8001

1. Calls every GET route on idx_10k and prints its status code and row count
   (the same thing as clicking through /docs).
2. Checks that every /fast route returns the same rows as its slow twin.
   Q12 is random, so it's skipped.
"""

import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from driver import JOBS, facts, fill  # noqa: E402

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"
DB = "idx_10k"
f = facts(DB)
client = httpx.Client(base_url=base, timeout=120)

engine = client.get("/customers", params={"customer_id": 1, "db": DB}).json().get("engine")
print(f"API at {base}, engine = {engine}, database = {DB}\n")

# my three routes at their catalog paths, plus everything the driver calls
routes = [
    ("Q03 (mine)", "/purchases", {"start": "2025-03-01", "end": "2025-03-08"}),
    ("Q08 (mine)", "/products/dead", {"state": "TX"}),
] + JOBS

print(f"{'query':<12} {'route':<32} status  rows")
answers = {}
for qid, route, params in routes:
    q = {k: fill(v, f) for k, v in params.items()} | {"db": DB}
    r = client.get(route, params=q)
    rows = r.json().get("rows", []) if r.status_code == 200 else []
    answers[qid] = rows
    print(f"{qid:<12} {route:<32} {r.status_code:>6}  {len(rows)}")

# the 422 checks for my routes
print("\nvalidation (should all be 422):")
for label, route, params in [
    ("Q03 missing end", "/purchases", {"start": "2025-03-01"}),
    ("Q03 not a date", "/purchases", {"start": "March 1", "end": "2025-03-08"}),
    ("Q08 'Texas'", "/products/dead", {"state": "Texas"}),
    ("Q08 'tx'", "/products/dead", {"state": "tx"}),
]:
    print(f"  {label:<18} {client.get(route, params=params | {'db': DB}).status_code}")


def norm(rows):
    """Rows as a sorted list of tuples, money rounded to cents."""
    out = []
    for row in rows:
        out.append(tuple(round(v, 2) if isinstance(v, float) else v for v in row.values()))
    return sorted(out, key=str)


print("\n/fast routes vs their slow twins:")
for slow, fast in [("Q11", "Q11-fast"), ("Q13", "Q13-fast"), ("Q14", "Q14-fast"),
                   ("Q03", "Q03 (mine)"), ("Q08", "Q08 (mine)")]:
    a, b = norm(answers[slow]), norm(answers[fast])
    print(f"  {slow:<4} vs {fast:<11} {len(a):>4} rows vs {len(b):>4} rows  ->  "
          f"{'SAME rows' if a == b else 'DIFFERENT'}")
print("  Q12 vs Q12-fast  skipped (random sample)")
