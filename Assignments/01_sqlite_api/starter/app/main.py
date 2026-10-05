"""
Assignment 01 -- SQLite behind a FastAPI service.

Run it from the starter/ directory, either way:
    python -m app.main                   # uses the __main__ block below
    uvicorn app.main:app --reload        # equivalent

Then open http://127.0.0.1:8001/docs

(Do NOT run `python app/main.py` -- the package-relative imports need the
`app.` package context, which only `-m app.main` / uvicorn provide.)

Phase 1 endpoints below are worked examples. Phases 2-4 are stubs that return
501 -- implement them and remove the `raise`. See ../README.md for the spec.
"""

from __future__ import annotations

import sqlite3
from typing import Iterator

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse

from .auth import require_api_key
from .db import connect
from .models import (
    Customer,
    NewPurchase,
    Product,
    Purchase,
    PurchaseDetail,
    RevenueRow,
)

app = FastAPI(title="SQLite API -- Assignment 01")


def get_db() -> Iterator[sqlite3.Connection]:
    con = connect()
    try:
        yield con
    finally:
        con.close()


# --------------------------------------------------------------------------- #
# Phase 1 -- simple reads (worked examples)
# --------------------------------------------------------------------------- #

@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Bare host -> the Swagger UI."""
    return RedirectResponse(url="/docs")


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/customers/{customer_id}", response_model=Customer,
         dependencies=[Depends(require_api_key)])
def get_customer(customer_id: int, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute(
        """
        SELECT c.customer_id, c.first_name, c.last_name, c.email,
               c.address, c.zipcode, z.state_code
        FROM customers c
        JOIN zipcodes z ON z.zipcode = c.zipcode
        WHERE c.customer_id = ?
        """,
        (customer_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"no customer {customer_id}")
    return dict(row)


@app.get("/departments", dependencies=[Depends(require_api_key)])
def list_departments(db: sqlite3.Connection = Depends(get_db)) -> list[str]:
    return [r["department"] for r in db.execute("SELECT department FROM departments ORDER BY 1")]


@app.get("/products", response_model=list[Product],
         dependencies=[Depends(require_api_key)])
def list_products(
    db: sqlite3.Connection = Depends(get_db),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    rows = db.execute(
        "SELECT product_id, product_name, unit_price FROM products "
        "ORDER BY product_id LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/purchases", response_model=list[Purchase],
         dependencies=[Depends(require_api_key)])
def list_purchases(
    db: sqlite3.Connection = Depends(get_db),
    start: str = Query(..., description="inclusive ISO date, e.g. 2025-01-01"),
    end: str = Query(..., description="exclusive ISO date"),
    limit: int = Query(100, ge=1, le=1000),
):
    rows = db.execute(
        """
        SELECT purchase_id, customer_id, product_id, department, amount, purchase_date
        FROM purchases
        WHERE purchase_date >= ? AND purchase_date < ?
        ORDER BY purchase_date
        LIMIT ?
        """,
        (start, end, limit),
    ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# Phase 2 -- joins & aggregates            (implement these)
# --------------------------------------------------------------------------- #

_TODO = "not implemented -- see Assignments/01_sqlite_api/README.md"


@app.get("/customers/{customer_id}/purchases",
         response_model=list[PurchaseDetail],
         dependencies=[Depends(require_api_key)])
def customer_purchases(customer_id: int, db: sqlite3.Connection = Depends(get_db)):
    exists = db.execute(
        "SELECT 1 FROM customers WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    if exists is None:
        raise HTTPException(404, f"no customer {customer_id}")

    rows = db.execute(
        """
        SELECT pu.purchase_id, pu.purchase_date, pr.product_name,
               pu.department, pu.amount
        FROM purchases pu
        JOIN products pr ON pr.product_id = pu.product_id
        JOIN departments d ON d.department = pu.department
        WHERE pu.customer_id = ?
        ORDER BY pu.purchase_date DESC, pu.purchase_id DESC
        """,
        (customer_id,),
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/stats/revenue-by-state", response_model=list[RevenueRow],
         dependencies=[Depends(require_api_key)])
def revenue_by_state(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT z.state_code AS key,
               COUNT(*) AS num_purchases,
               SUM(pu.amount) AS revenue
        FROM purchases pu
        JOIN customers c ON c.customer_id = pu.customer_id
        JOIN zipcodes z ON z.zipcode = c.zipcode
        GROUP BY z.state_code
        ORDER BY revenue DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/stats/revenue-by-month", response_model=list[RevenueRow],
         dependencies=[Depends(require_api_key)])
def revenue_by_month(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT strftime('%Y-%m', pu.purchase_date) AS key,
               COUNT(*) AS num_purchases,
               SUM(pu.amount) AS revenue
        FROM purchases pu
        GROUP BY key
        ORDER BY key
        """
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/products/top", response_model=list[RevenueRow],
         dependencies=[Depends(require_api_key)])
def top_products(
    db: sqlite3.Connection = Depends(get_db),
    by: str = Query("revenue", pattern="^(revenue|count)$"),
    limit: int = Query(10, ge=1, le=100),
):
    order = "revenue DESC" if by == "revenue" else "num_purchases DESC"
    rows = db.execute(
        f"""
        SELECT pr.product_name AS key,
               COUNT(*) AS num_purchases,
               SUM(pu.amount) AS revenue
        FROM purchases pu
        JOIN products pr ON pr.product_id = pu.product_id
        GROUP BY pr.product_id, pr.product_name
        ORDER BY {order}
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# Phase 3 -- gnarly queries                (implement all 8 + 2 of your own)
# --------------------------------------------------------------------------- #

@app.get("/products/search", response_model=list[Product], dependencies=[Depends(require_api_key)])
def search_products(q: str, db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("""
        SELECT product_id, product_name, unit_price
        FROM products
        WHERE product_name LIKE ?
        ORDER BY product_name
    """, (f"%{q}%",)).fetchall()
    return [dict(r) for r in rows]


@app.get("/customers/leaderboard", dependencies=[Depends(require_api_key)])
def leaderboard(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("""
        SELECT c.customer_id, c.first_name, c.last_name,
               COUNT(*) AS num_purchases,
               SUM(p.amount) AS spent
        FROM customers c
        JOIN purchases p ON c.customer_id = p.customer_id
        GROUP BY c.customer_id, c.first_name, c.last_name
        ORDER BY spent DESC
        LIMIT 10
    """).fetchall()
    return [dict(r) for r in rows]


@app.get("/customers/{customer_id}/streaks", dependencies=[Depends(require_api_key)])
def streaks(customer_id: int, db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("""
        WITH distinct_dates AS (
            SELECT DISTINCT DATE(purchase_date) as p_date
            FROM purchases
            WHERE customer_id = ?
        ),
        numbered AS (
            SELECT p_date,
                   julianday(p_date) - ROW_NUMBER() OVER (ORDER BY p_date) as grp
            FROM distinct_dates
        )
        SELECT MIN(p_date) as start_date,
               MAX(p_date) as end_date,
               COUNT(*) as streak_length
        FROM numbered
        GROUP BY grp
        ORDER BY streak_length DESC
        LIMIT 1
    """, (customer_id,)).fetchall()
    return [dict(r) for r in rows]


@app.get("/reports/cube", dependencies=[Depends(require_api_key)])
def cube(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("""
        SELECT c.state_code,
               p.department,
               strftime('%Y-%m', p.purchase_date) AS month,
               COUNT(*) AS num_purchases,
               SUM(p.amount) AS revenue
        FROM purchases p
        JOIN customers c ON p.customer_id = c.customer_id
        GROUP BY c.state_code, p.department, month
        ORDER BY month, c.state_code, p.department
    """).fetchall()
    return [dict(r) for r in rows]


@app.get("/purchases/sample", dependencies=[Depends(require_api_key)])
def sample(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("""
        SELECT purchase_id, customer_id, product_id, department, amount, purchase_date
        FROM purchases
        ORDER BY RANDOM()
        LIMIT 10
    """).fetchall()
    return [dict(r) for r in rows]


@app.get("/products/dead", response_model=list[Product], dependencies=[Depends(require_api_key)])
def dead_products(state: str, db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("""
        SELECT p.product_id, p.product_name, p.unit_price
        FROM products p
        WHERE NOT EXISTS (
            SELECT 1
            FROM purchases pu
            JOIN customers c ON pu.customer_id = c.customer_id
            JOIN zipcodes z ON c.zipcode = z.zipcode
            WHERE pu.product_id = p.product_id AND z.state_code = ?
        )
        ORDER BY p.product_name
    """, (state,)).fetchall()
    return [dict(r) for r in rows]


# --- Custom Bonus Endpoints (2 required by Phase 3) ---

@app.get("/products/price-range", response_model=list[Product], dependencies=[Depends(require_api_key)])
def products_by_price_range(
    min_price: float = Query(0.0, ge=0.0),
    max_price: float = Query(1000.0, ge=0.0),
    db: sqlite3.Connection = Depends(get_db)
):
    """Custom Endpoint 1: Filter products within a specific unit price range."""
    rows = db.execute("""
        SELECT product_id, product_name, unit_price
        FROM products
        WHERE unit_price >= ? AND unit_price <= ?
        ORDER BY unit_price ASC
    """, (min_price, max_price)).fetchall()
    return [dict(r) for r in rows]


@app.get("/stats/department-summary", dependencies=[Depends(require_api_key)])
def department_summary(db: sqlite3.Connection = Depends(get_db)):
    """Custom Endpoint 2: Get a summary of sales count and total revenue grouped by department."""
    rows = db.execute("""
        SELECT department,
               COUNT(*) AS total_transactions,
               SUM(amount) AS total_revenue,
               AVG(amount) AS average_amount
        FROM purchases
        GROUP BY department
        ORDER BY total_revenue DESC
    """).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# Phase 4 -- writes & concurrency          (implement, then hammer it)
# --------------------------------------------------------------------------- #

@app.post("/purchases", status_code=201, dependencies=[Depends(require_api_key)])
def create_purchase(body: NewPurchase, db: sqlite3.Connection = Depends(get_db)):
    try:
        insert = db.execute("""
            INSERT INTO purchases
                (customer_id, card_id, product_id, department, amount, purchase_date)
            VALUES
                (?, ?, ?, ?, ?, ?)
        """, (
            body.customer_id,
            body.card_id,
            body.product_id,
            body.department,
            body.amount,
            body.purchase_date.isoformat()
        ))

        purchase_id = insert.lastrowid
        db.commit()

        return {
            "purchase_id": purchase_id,
            "customer_id": body.customer_id,
            "product_id": body.product_id,
            "department": body.department,
            "amount": body.amount,
            "purchase_date": body.purchase_date
        }

    except sqlite3.Error as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


# --------------------------------------------------------------------------- #
# Dev entrypoint:  python -m app.main   (run from the starter/ directory)
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    import os
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8001")),
        reload=os.environ.get("RELOAD", "1") == "1",
    )