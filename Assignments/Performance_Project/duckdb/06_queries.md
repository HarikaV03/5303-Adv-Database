# 06 - Run the query catalog: DuckDB

## 1. Translation table

I diffed every `02_duckdb/06_queries/*.sql` file against its SQLite twin.

| Query | What changed | Why |
| -------- | ----------------- | --- |
| all | `:name` → `$name` | Each driver's placeholder style. Python's `sqlite3` uses `:name`; `duckdb` uses `$name` |
| Q06 | `julianday(day) - ROW_NUMBER() OVER (...)` → `day - CAST(ROW_NUMBER() OVER (...) AS INTEGER)` | SQLite has no date type, so it turns dates into day numbers with `julianday()`. In DuckDB `day` is a real DATE, and a DATE minus an INTEGER is a DATE, so the math works on the date itself. I think the CAST is there because ROW_NUMBER() returns a BIGINT, and DuckDB has `DATE - INTEGER` but not `DATE - BIGINT`. |
| Q10 | `GROUP BY pr.product_id` → `GROUP BY pr.product_id, pr.product_name` | DuckDB requires every non-aggregated column in the SELECT to be in the GROUP BY. SQLite lets a "bare" column through and just picks a value from the group. |
| Q13, Q14 | `substr(purchase_date, 1, 7)` → `strftime(purchase_date, '%Y-%m')` | In SQLite the date is ISO text, so the month is the first 7 characters. In DuckDB it's a DATE, not a string, so you format it with `strftime` (date first, then the format). |

**Which SQLite-isms survived:**
- **`ORDER BY random()`** (Q12): DuckDB has a `random()` function too, so it works as is.
- **`RETURNING`** (Q15): DuckDB supports `INSERT ... RETURNING` too.
- **The multi-CTE Q14**: DuckDB could do it with `GROUP BY CUBE`, but the CTEs are
  plain SQL that runs fine, and keeping them means both engines run the same query.
- **`substr($start, 1, 7)` in Q14-fast**: it's still there because `$start` is a
  string parameter and `monthly_sales.month` is stored as varchar ('2025-01'), so
  it's text either way.

## 2. Every route on ENGINE=duckdb, idx_10k

[runs/duckdb_06_routes.txt](../runs/duckdb_06_routes.txt), same script as SQLite:

- Every route answered **200** (Q01 1 row, Q02 50, Q03 78, Q04 100, Q05 1, Q06 10,
  Q07 20, Q08 56, Q09 51, Q10 10, Q11 50, Q12 10, Q13 32, Q14 0).
- My Q03 and Q08 validation still gave **422** for a missing end, "March 1",
  "Texas" and "tx", and needed no changes for DuckDB.
- **/fast vs slow:** Q11, Q13 and Q14 returned the **same rows** as their twins (Q12
  is random, so it's skipped). Q14 has 0 rows at 10k, but at 100k and 1m both
  versions return 50 rows in the driver run.

Before this worked, I had to fix one thing: DuckDB 2.0.1 changed the JSON from
`EXPLAIN (ANALYZE, FORMAT json)`, and every request crashed with
`KeyError: 'children'`. I updated `_plan()` in `api/app/experiment_duckdb.py` to
read both formats (details in the [project README](../README.md)).

## 3. A DuckDB shortcut: Q08 as an ANTI JOIN

```sql
SELECT pr.product_id, pr.product_name
FROM products pr
ANTI JOIN (
    SELECT pu.product_id
    FROM purchases pu
    JOIN customers c ON c.customer_id = pu.customer_id
    JOIN zipcodes  z ON z.zipcode     = c.zipcode
    WHERE z.state_code = 'TX'
) tx ON tx.product_id = pr.product_id
ORDER BY pr.product_id
LIMIT 100
```

**Same rows? Yes.** I put both versions in CTEs and compared them with EXCEPT
both ways on `idx_1m`:

```
catalog_rows  shortcut_rows  only_in_catalog  only_in_shortcut
         100            100                0                 0
```

Both return the same 100 products, and no row is in one but not the other.
(My script's first try at this check broke on a trailing `;`, so I ran this one by
hand afterwards.)

**Plan:** [runs/duckdb_06_shortcut.txt](../runs/duckdb_06_shortcut.txt). The plan is
**basically the same**: both versions turn into `Hash Join` with
`Join Type: RIGHT_ANTI` under a `Top N`, over the same scans. The only difference is
the join condition: the catalog's NOT EXISTS gives `product_id IS NOT DISTINCT FROM
product_id`, and the ANTI JOIN gives `product_id = product_id`. Both took 0.005 s on
`idx_1m`. So DuckDB already rewrites NOT EXISTS into an anti join by itself; the
shortcut is just shorter to write.
