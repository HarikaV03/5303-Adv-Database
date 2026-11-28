"""sqlite_extras.py -- the SQLite experiments the driver doesn't run.

    python scripts/sqlite_extras.py

Times are execute() + fetchall(), median of 5, same as the API.
"""

import os
import shutil
import sqlite3
import statistics
import time
from pathlib import Path

DATA = Path(os.environ["DATA_DIR"])
SQL = Path(os.environ["FIELD_GUIDE"]) / "engines" / "01_sqlite" / "06_queries"
SCRATCH = Path(os.environ["SCRATCH"])


def sql(name):
    return (SQL / f"{name}.sql").read_text()


def timed(path, query, params=None, runs=5):
    con = sqlite3.connect(path)
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        rows = con.execute(query, params or {}).fetchall()
        times.append((time.perf_counter() - t0) * 1000)
    plan = [r[3] for r in con.execute("EXPLAIN QUERY PLAN " + query, params or {})]
    con.close()
    return statistics.median(times), len(rows), plan


print("== Data: rows per size")
print(f"{'size':<6} {'purchases':>10} {'customers':>10} {'products':>9}  idx file  noidx file")
for size in ["10k", "100k", "1m"]:
    con = sqlite3.connect(DATA / f"idx_{size}.db")
    p, c, pr = (con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("purchases", "customers", "products"))
    con.close()
    mb = lambda f: f"{(DATA / f).stat().st_size / 1e6:.1f} MB"  # noqa: E731
    print(f"{size:<6} {p:>10,} {c:>10,} {pr:>9,}  {mb(f'idx_{size}.db'):>8}  {mb(f'noidx_{size}.db'):>8}")

print("\n== Indexes in idx_1m (name: definition)")
con = sqlite3.connect(DATA / "idx_1m.db")
for name, ddl in con.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL ORDER BY tbl_name, name"):
    print(f"  {ddl}")
print("  (plus the automatic indexes SQLite makes for PRIMARY KEY / UNIQUE)")
print("\n== Indexes in noidx_1m")
con2 = sqlite3.connect(DATA / "noidx_1m.db")
for (name,) in con2.execute("SELECT name FROM sqlite_master WHERE type = 'index' ORDER BY name"):
    print(f"  {name}")
print("\n== PRAGMAs in idx_1m")
for p in ("journal_mode", "synchronous", "page_size"):
    print(f"  {p} = {con.execute(f'PRAGMA {p}').fetchone()[0]}")
con.close()
con2.close()

print("\n== Q09 experiment: drop the covering index on a scratch copy")
q09 = sql("q09")
for size in ["100k", "1m"]:
    scratch = SCRATCH / f"q09_drop_{size}.db"
    shutil.copy(DATA / f"idx_{size}.db", scratch)
    con = sqlite3.connect(scratch)
    con.execute("DROP INDEX IF EXISTS idx_purchases_cust_amount")
    con.execute("ANALYZE")
    con.commit()
    con.close()
    for label, path in [("noidx", DATA / f"noidx_{size}.db"),
                        ("idx (covering)", DATA / f"idx_{size}.db"),
                        ("idx minus covering", scratch)]:
        ms, n, plan = timed(path, q09)
        print(f"  {size:<5} {label:<20} {ms:9.1f} ms  plan: {' | '.join(plan)}")
    scratch.unlink()

print("\n== Q11: OFFSET 1000 vs OFFSET 900000 (idx_1m), and keyset at the same spots")
for off in (1000, 900000):
    ms, n, plan = timed(DATA / "idx_1m.db", sql("q11"), {"offset": off})
    print(f"  OFFSET {off:<7} {ms:8.2f} ms  plan: {' | '.join(plan)}")
    ms, n, plan = timed(DATA / "idx_1m.db", sql("q11_fast"), {"after_id": off})
    print(f"  after_id {off:<5} {ms:8.2f} ms  plan: {' | '.join(plan)}")

print("\n== Q12: ORDER BY random() (idx_1m)")
ms, n, plan = timed(DATA / "idx_1m.db", sql("q12"))
print(f"  {ms:8.1f} ms for {n} rows, plan: {' | '.join(plan)}")

print("\n== Q04: the 'whale' customer vs a typical customer (noidx_1m and idx_1m)")
con = sqlite3.connect(DATA / "idx_1m.db")
whale, wn = con.execute("SELECT customer_id, count(*) FROM purchases GROUP BY customer_id ORDER BY 2 DESC LIMIT 1").fetchone()
med = con.execute("SELECT count(*) FROM purchases GROUP BY customer_id ORDER BY 1 LIMIT 1 OFFSET 25000").fetchone()[0]
con.close()
print(f"  whale = customer {whale} with {wn:,} purchases; the median customer has {med}")
for db in ("noidx_1m", "idx_1m"):
    ms, n, plan = timed(DATA / f"{db}.db", sql("q04"), {"customer_id": whale})
    print(f"  {db:<9} whale: {ms:8.2f} ms, {n} rows, plan: {' | '.join(plan)}")
