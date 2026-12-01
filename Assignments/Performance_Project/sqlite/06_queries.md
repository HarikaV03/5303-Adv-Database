# 06 - Run the query catalog: SQLite

## My three routes

They're in [api/app/main.py](../api/app/main.py):

- **Q03** `GET /purchases?start=&end=`: `start` and `end` are typed as `date`, so
  FastAPI rejects a missing or bad date with a 422 before the database is touched.
- **Q08** `GET /products/dead?state=`: `Query(..., pattern=r"^[A-Z]{2}$")`, so only
  two capital letters get through ("Texas" and "tx" are a 422).
- **Q15** `POST /purchases`: the body is a `NewPurchase` model, the route runs
  `q15.sql` with `run_write()`, and it answers 201.

I also left the starter's `/products/start/end` and `/products/dead/state` routes,
because `driver.py` calls those paths.

## pytest

```
$ python -m pytest tests -v
...
tests/test_your_routes.py::test_q03_date_range PASSED
tests/test_your_routes.py::test_q03_requires_both_dates PASSED
tests/test_your_routes.py::test_q03_rejects_a_non_date PASSED
tests/test_your_routes.py::test_q08_dead_products PASSED
tests/test_your_routes.py::test_q08_rejects_a_bad_state PASSED
tests/test_your_routes.py::test_q15_insert_returns_201_and_the_row PASSED
tests/test_your_routes.py::test_q15_rejects_a_bad_body PASSED
============================== 32 passed in 0.53s ==============================
```

(Full output: [runs/api_tests.txt](../runs/api_tests.txt).)

## Every route against idx_10k, and the /fast check

Instead of clicking through `/docs` I wrote [scripts/check_routes.py](../scripts/check_routes.py),
which calls every route the same way and compares the `/fast` twins
([runs/sqlite_06_routes.txt](../runs/sqlite_06_routes.txt)):

| Route | Status | Rows |
| --- | ---: | ---: |
| Q01 `/customers` | 200 | 1 |
| Q02 `/products` | 200 | 50 |
| Q03 `/purchases` (mine) | 200 | 78 |
| Q04 `/customers/purchases` | 200 | 100 |
| Q05 `/stats/department_count` | 200 | 1 |
| Q06 `/customers/streaks` | 200 | 10 |
| Q07 `/stats/leaderboard` | 200 | 20 |
| Q08 `/products/dead` (mine) | 200 | 56 |
| Q09 `/stats/revenue_by_state` | 200 | 51 |
| Q10 `/products/top` | 200 | 10 |
| Q11 / Q11-fast | 200 / 200 | 50 / 50 |
| Q12 / Q12-fast | 200 / 200 | 10 / 10 |
| Q13 / Q13-fast | 200 / 200 | 32 / 32 |
| Q14 / Q14-fast | 200 / 200 | 0 / 0 |

Validation: Q03 with a missing end, Q03 with "March 1", Q08 with "Texas" and Q08
with "tx" all came back **422**.

/fast vs slow: **Q11, Q13 and Q14 return the same rows as their slow twins** (Q12
is random, so it's skipped). Q14 returns 0 rows at 10k because no
state/department/month group reaches 10 purchases in such a small database, so
that check doesn't prove much at 10k. At 100k and 1m both Q14 versions return 50
rows in the driver run, and the starter's own `test_fast_twin_returns_same_rows`
test for the cube passed.
