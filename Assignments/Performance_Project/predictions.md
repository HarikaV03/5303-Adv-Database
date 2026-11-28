# My predictions (written before running any measurements)

The lab asks for predictions *before* measuring. I wrote all of them here
first and committed this file before running the driver, so the git history
shows they came first. Each FINDINGS file checks them against what happened.

## SQLite §7: how much faster is `idx_*` than `noidx_*` at 1m?

| Queries | My prediction |
| --- | --- |
| Q01, Q02 | about the same. Q01 is a primary key lookup and Q02 reads the first 50 products, and neither needs a secondary index. |
| Q03, Q04, Q05, Q06, Q08 | idx much faster, 100x or more. Without an index, each one has to scan all 1,000,000 purchases to find a few rows. |
| Q07, Q09, Q10 | idx a little faster, maybe 2-3x. They read most of the table anyway, so a covering index only saves the table lookups. |
| Q11–Q14, slow versions | about the same. OFFSET, ORDER BY random() and whole-history reports read everything either way. |
| Q11–Q14, `/fast` versions | about the same, and both fast (keyset uses the primary key, and Q13/Q14 fast read the small summary table). |

## SQLite §8

- Run E (batched, 25 per commit) vs run B: **much higher** purchases/sec, maybe 10x, because most of the time in a single write is the commit.
- Summary table check: the two numbers **won't match**. Inserting purchases doesn't update `monthly_sales`.

## DuckDB §1: DuckDB vs SQLite (both `idx_1m`)

| Queries | What they do | My prediction |
| --- | --- | --- |
| Q01, Q02 | fetch one customer; one page of products | **slower** in DuckDB. It's built for big scans, and SQLite jumps straight to one row. |
| Q03, Q04, Q05, Q06 | a date range; one customer's history; a count; streaks | **about the same or slower**. They touch few rows, which is SQLite's strength. Q05 (a count) might be faster in DuckDB. |
| Q07–Q10 | leaderboard, anti-join, revenue by state, top products | **much faster** in DuckDB (5-20x). Big joins and GROUP BYs over all rows. |
| Q13, Q14 | whole-history reports | **much faster** in DuckDB. They read every row but only a few columns. |
| Q15 | insert one purchase | **slower** in DuckDB. It isn't made for one-row writes. |

## DuckDB §4 (wide table, B1)

1. `purchases_wide` vs all of `noidx_1m.duckdb`: **a bit larger, maybe 1.5x**. It repeats customer and product data on every row, but column compression should squash a lot of that repetition.
2. Q09: the **wide table will be faster** (no joins), maybe 2-3x.
3. A customer moves: **1 row** changes in the normalized design, and **every one of that customer's purchases** changes in the wide table (hundreds for a "whale").

## DuckDB §5

- Sniffer: `zipcode` will come out as a **number (BIGINT)**, which loses the leading zero, and `purchase_amount` as **DOUBLE**.
- Parquet vs CSV (1m purchases): Parquet **smaller** (maybe 4-5x), the Parquet query **faster**, and the sums **the same** (maybe tiny float differences in the CSV).

## DuckDB §7

| Queries | My prediction: how much faster is DuckDB `idx_*` than `noidx_*` at 1m? |
| --- | --- |
| Q01, Q02 | about the same. Maybe a little faster for Q01 with the index. |
| Q03–Q06 | about the same. Q04 might use the index and be a bit faster. |
| Q07–Q10 | about the same. These are full scans in both. |
| Q11–Q14, slow versions | about the same. |
| Q11–Q14, `/fast` versions | about the same. |

- Layout experiment (Q03 on a copy sorted by date): the scan will look at only **1 or 2 row groups (~120k-250k rows)** instead of all 1,000,000.

## DuckDB §8

- S2 run B (4 processes, 500 writes): **about a quarter** succeed. Only the process that opened `writes` first can write.
- S4 run B (mixed reads/writes, 4 processes): **not all reads succeed**. The other 3 processes can't even open the file to read it while one process has it open for writing.
- Run E (batched) vs run A: **much higher** purchases/sec.
- Summary check while the API is up: it **fails** with a lock error, because the API holds the file.
