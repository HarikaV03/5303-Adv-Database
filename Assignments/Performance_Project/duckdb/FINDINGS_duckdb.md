# FINDINGS: duckdb

## Environment

- Engine and version: DuckDB **2.0.1** (both the CLI from Homebrew and the Python package the API uses). The lab was written for 1.x, see the note in §6
- Python version (`python --version`): Python 3.13.7
- Machine (CPU, RAM, SSD or spinning disk): MacBook Air, Apple M2 (8 cores), 16 GB RAM, internal SSD, macOS 26.6.2
- Running in Docker? (yes / no): no
- Settings that affect speed or durability: default `threads` = all 8 cores; the API opens the experiment files **read-only** and keeps them open, and opens `writes` read-write; DuckDB's own WAL with the default checkpoint threshold; there's no busy_timeout in DuckDB

Raw outputs of everything below are in [../runs/](../runs/) (`duckdb_*.txt`).

## Data

The same rows as SQLite: `build_duckdb.py` copies them from the SQLite files.

| Size | purchases | customers | products |
| :--- | --------: | --------: | -------: |
| 10k  |    10,000 |       500 |      100 |
| 100k |   100,000 |     5,000 |      500 |
| 1m   | 1,000,000 |    50,000 |    5,000 |

Indexes in the `idx_*` databases (paste the list):

    PRIMARY KEY / UNIQUE / FOREIGN KEY constraints from schema.sql (DuckDB backs
    these with ART indexes), plus the ten secondary indexes copied from SQLite:
    idx_cards_customer, idx_customers_zipcode, idx_purchases_cust_amount,
    idx_purchases_customer, idx_purchases_date, idx_purchases_date_cust_amount,
    idx_purchases_department, idx_purchases_prod_amount, idx_purchases_product,
    idx_zipcodes_state
    noidx_* has no constraints and no indexes at all.

File sizes from the build: `idx_1m.duckdb` **288.6 MB**, `noidx_1m.duckdb` **14.2 MB**.

## Results (§7)

Paste your whole `results.md`. All times are warm, median milliseconds.

| Query | noidx_10k | idx_10k | noidx_100k | idx_100k | noidx_1m | idx_1m |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Q01 | 0.81 | 0.77 | 0.84 | 0.94 | 0.87 | 0.82 |
| Q02 | 0.88 | 0.87 | 0.83 | 1.03 | 0.98 | 0.92 |
| Q03 | 0.82 | 0.81 | 1.52 | 1.72 | 3.22 | 2.90 |
| Q04 | 1.37 | 1.30 | 2.19 | 2.38 | 4.79 | 4.56 |
| Q05 | 0.41 | 0.55 | 0.66 | 1.18 | 1.20 | 1.71 |
| Q06 | 1.46 | 1.88 | 1.76 | 2.41 | 2.44 | 2.77 |
| Q07 | 1.03 | 1.59 | 2.82 | 2.53 | 6.44 | 6.38 |
| Q08 | 1.56 | 1.65 | 2.62 | 2.36 | 3.28 | 4.12 |
| Q09 | 1.64 | 1.73 | 3.31 | 2.75 | 6.83 | 7.32 |
| Q10 | 1.67 | 1.58 | 2.76 | 2.26 | 6.17 | 6.13 |
| Q11 | 0.99 | 0.95 | 3.70 | 3.09 | 3.10 | 3.11 |
| Q11-fast | 1.02 | 0.99 | 1.39 | 1.17 | 1.58 | 1.63 |
| Q12 | 0.58 | 0.58 | 1.85 | 1.67 | 3.44 | 3.36 |
| Q12-fast | 1.00 | 0.93 | 1.70 | 0.94 | 2.38 | 1.49 |
| Q13 | 1.50 | 1.47 | 7.51 | 7.51 | 13.52 | 15.74 |
| Q13-fast | 1.16 | 1.13 | 1.80 | 1.70 | 1.80 | 1.79 |
| Q14 | 2.63 | 2.62 | 6.93 | 6.70 | 15.02 | 15.36 |
| Q14-fast | 0.69 | 0.64 | 1.89 | 1.60 | 2.15 | 2.24 |

(from [../api/results_duckdb/results.md](../api/results_duckdb/results.md))

### Plan summaries

From the API's `plan` field (EXPLAIN ANALYZE) on `idx_1m`. The `noidx_1m` plans
were the same except where noted. "scanned" is how many rows the scan looked at,
"row groups" is how many of the table's row groups it read.

| Query | How DuckDB runs it on `idx_1m` |
| :---- | :----------------------------- |
| Q01 | `TABLE_SCAN customers [Index Scan] scanned 1, row groups 0/1`: the ART index finds the one customer (noidx: `Sequential Scan scanned 50,000`) |
| Q02 | `TOP_N` over `TABLE_SCAN products scanned 5,000`: only 5,000 rows, so it's mostly fixed overhead |
| Q03 | `TABLE_SCAN purchases [Sequential Scan] scanned 1,000,000, row groups 9/9, out 7,296` with the date filter pushed into the scan, then `TOP_N` |
| Q04 | `TABLE_SCAN purchases [Sequential Scan] filters: customer_id = 20912, scanned 1,000,000, row groups 9/9, out 28,094`: **no index scan**, even in idx |
| Q05 | `TABLE_SCAN purchases [Sequential Scan] filters: department = 'Games', scanned 1,000,000, out 45,799` → `UNGROUPED_AGGREGATE` |
| Q06 | same full scan for the whale (`out 28,094`) → `HASH_GROUP_BY` (974 days) → `WINDOW` |
| Q07 | `TABLE_SCAN purchases filters: purchase_date >= 2026-06-02, scanned 1,000,000, out 93,145` → `HASH_GROUP_BY` (31,601 customers) → `WINDOW` → `TOP_N` |
| Q08 | `HASH_JOIN [RIGHT_ANTI]`: one hash table of the TX product ids (built from a 1M-row scan, out 20,111), probed once by products |
| Q09 | `TABLE_SCAN purchases scanned 1,000,000` → `HASH_JOIN [INNER]` x2 → `HASH_GROUP_BY` (51 states, 14.31 ms of CPU across threads) |
| Q10 | `TABLE_SCAN purchases scanned 1,000,000` → `HASH_GROUP_BY` by product → join products → `TOP_N` 10 |
| Q11 | `TABLE_SCAN purchases scanned 122,880, row groups 1/9` → `ORDER_BY` → `STREAMING_LIMIT`: it only had to read one row group |
| Q11-fast | `TABLE_SCAN purchases filters: purchase_id > 900000` (zone maps skip most row groups) → `TOP_N` 50 |
| Q12 | `TABLE_SCAN purchases scanned 1,000,000` → `TOP_N` 10 by random() |
| Q12-fast | `TABLE_SCAN purchases [Index Scan] scanned 10, row groups 0/9` (noidx: `Sequential Scan scanned 737,280, row groups 6/9`) |
| Q13 | `TABLE_SCAN purchases scanned 1,000,000` → `HASH_GROUP_BY` (32 months, 29.10 ms of CPU across threads) |
| Q13-fast | `TABLE_SCAN monthly_sales scanned 35,904` → `HASH_GROUP_BY` |
| Q14 | `TABLE_SCAN purchases` (2025 filter, out 374,436) → `HASH_JOIN` → `HASH_GROUP_BY` (13,464 groups) → `FILTER` → `TOP_N` |
| Q14-fast | `TABLE_SCAN monthly_sales scanned 35,904, out 13,331` → `TOP_N` |

### Questions

#### My §1 predictions vs what happened (both `idx_1m`)

| Queries | My §1 prediction | SQLite idx_1m (ms) | DuckDB idx_1m (ms) |
| ------- | ------------------ | -----------------: | -----------------: |
| Q01, Q02 | DuckDB slower | 0.03, 0.06 | 0.82, 0.92 |
| Q03, Q04, Q05, Q06 | about the same or slower | 0.36, 34.15, 1.72, 29.23 | 2.90, 4.56, 1.71, 2.77 |
| Q07–Q10 | DuckDB much faster (5-20x) | 89.01, 25.47, 175.52, 93.61 | 6.38, 4.12, 7.32, 6.13 |
| Q13, Q14 | DuckDB much faster | 523.73, 1593.99 | 15.74, 15.36 |
| Q15 | DuckDB slower | 86.6 writes/s (§8 run B) | 85.9 writes/s (§8 run A) |

- **Q01, Q02: right.** DuckDB was 27x and 15x slower, but both are under 1 ms.
- **Q03–Q06: half right.** Q03 was slower in DuckDB (2.90 vs 0.36 ms) and Q05 the
  same (1.71 vs 1.72), but **Q04 and Q06 were 7x and 10x faster in DuckDB**. Those
  use the whale customer, so they aren't really "few rows": SQLite does 28,094
  random lookups, while DuckDB just scans one column fast.
- **Q07–Q10: right**, 14x, 6x, 24x and 15x faster.
- **Q13, Q14: right**, 33x and **104x** faster.
- **Q15: wrong.** One-at-a-time writes were the same speed (85.9 vs 86.6 writes/s),
  probably because the HTTP request and the commit cost more than the insert in
  either engine. Batched, DuckDB was 2x faster (3,845.2 vs 1,975.6 purchases/s).

#### idx vs noidx in DuckDB at 1m

| Queries | My prediction: how much faster is DuckDB `idx_*` than `noidx_*` at 1m? | What happened (cite a number) |
| ------- | ------------------------------------------------------------------------ | ----------------------------- |
| Q01, Q02 | about the same | **Right.** Q01 0.82 vs 0.87 ms, Q02 0.92 vs 0.98 ms. |
| Q03–Q06 | about the same (Q04 maybe a bit faster) | **Right**, and idx was even slower for Q05 (1.71 vs 1.20) and Q06 (2.77 vs 2.44). Q04 was 4.56 vs 4.79. |
| Q07–Q10 | about the same | **Right.** 6.38/6.44, 4.12/3.28, 7.32/6.83, 6.13/6.17 ms. |
| Q11–Q14, slow | about the same | **Right.** 3.11/3.10, 3.36/3.44, 15.74/13.52, 15.36/15.02 ms. |
| Q11–Q14, `/fast` | about the same | **Right**, except Q12-fast: 1.49 vs 2.38 ms, because idx found the 10 ids with an index scan (scanned 10) and noidx scanned 737,280 rows. |

#### Think about it (one per query)

- **Q01.** `EXPLAIN` says `Sequential Scan` for customers, but `EXPLAIN ANALYZE`
  says `Index Scan` with `Row Groups Scanned: 0 / 1`. Believe ANALYZE: DuckDB picks
  the index **while the query runs**, once it knows the filter matches 1 row, and
  plain EXPLAIN never runs anything. The time (0.82 ms vs SQLite's 0.03) is
  overhead that doesn't depend on the data at all (planning and starting the query
  pipeline): it's 0.81 ms at 10k and 0.82 ms at 1m.
- **Q02.** Q02 returns 50 products in 0.92 ms and Q09 totals a million rows in
  7.32 ms, so Q02 is only ~8x faster for 200x less data. Almost all of Q02's time
  is the same fixed per-query cost as Q01.
- **Q03.** Both plans scan **1,000,000 rows, 9 of 9 row groups**, and there's no
  index scan anywhere. The zone maps can't skip anything because the dates are
  spread over every row group: in `noidx_1m`, **every one of the 9 row groups runs
  from 2024-01-01 to 2026-08-31** (the dates aren't in purchase_id order). After
  sorting by date (§5 below) the same query read 1 of 9.
- **Q04.** idx isn't faster (4.56 vs 4.79 ms). Unlike the lab's worked answer, on
  DuckDB 2.0.1 the purchases scan stayed a **Sequential Scan in EXPLAIN ANALYZE**
  too: `scanned 1,000,000, row groups 9/9, out 28,094`. The whale's 28,094 matches
  are way over the ~2,048 rows DuckDB will use an index for, and even customer 42
  (20 rows) got `Type: Sequential Scan`, `Row Groups Scanned: 9 / 9` in my
  `run_query.py --analyze` test. So the index is pure cost here: it's why
  `idx_1m` is 288.6 MB vs 14.2 MB.
- **Q05.** The plan scanned 1,000,000 rows, but it only had to read the
  **department** column, 1 of the table's 7, and count 45,799 matches. idx and
  noidx have the same plan, and idx was even a bit slower (1.71 vs 1.20 ms).
- **Q06.** `purchase_date` is a real DATE, so `day - ROW_NUMBER()` gives a date:
  days Mar 5, 6, 7 with row numbers 1, 2, 3 all give Mar 4, so they end up in one
  group. The expensive step isn't the same as in SQLite (index lookups + temp
  B-trees). Here it's the full scan for the customer (2.68 ms) and the
  `HASH_GROUP_BY` into 974 days (2.09 ms), while the window step is only 0.24 ms.
- **Q07.** Every version has to scan the 90 days (`out 93,145`), group 31,601
  customers and rank them. With all 8 cores it took 6.52 ms, and with
  `threads = 1` 13.32 ms, so about half the speed came from using every core.
- **Q08.** Not a per-product loop: it's `HASH_JOIN [RIGHT_ANTI]`, which builds one
  hash table of the TX purchases and checks each product against it once. So time
  barely grows from 100k to 1m: 2.62 → 3.28 ms in noidx (1.25x for 10x the data),
  vs SQLite noidx going 137.54 → 2669.91 ms (19x).
- **Q09.** It reads **customer_id and amount** (2 of purchases' 7 columns), plus
  the small customers and zipcodes tables, and hash-joins them. That's the column
  store version of SQLite's covering index: only the columns it needs, for every row.
- **Q10.** DuckDB refuses `GROUP BY pr.product_id` alone because `product_name`
  isn't aggregated or grouped. PostgreSQL accepts the short form because it knows
  `product_id` is the primary key, so each id has exactly one name. LIMIT 10 still
  isn't cheap: the plan does `HASH_GROUP_BY` over all 1,000,000 purchases before
  `TOP_N` can pick 10.
- **Q11.** The gap is **way smaller** than in SQLite: 3.11 vs 1.63 ms (2x) in
  DuckDB, vs 18.90 vs 0.07 ms (270x) in SQLite. The OFFSET plan only scanned
  122,880 rows (1 of 9 row groups), because the row groups are in purchase_id order
  and DuckDB could skip straight to the one it needed. And like Q02, both versions
  pay the ~1 ms fixed cost.
- **Q12.** `USING SAMPLE 10 ROWS` took 0.002-0.003 s vs 0.005-0.009 s for
  `ORDER BY random()`. But it's **not the same kind of random**: both of my samples
  came back bunched together in one area (ids 738,454-767,541 and 1,334-39,243),
  while `ORDER BY random()` gave ids spread from 9,504 to 913k. That looks like
  sampling nearby chunks of rows (system-style) instead of picking every row with
  equal chance. The fast version is fair only if ids run 1..max with no gaps.
- **Q13.** Q13 took 15.74 ms and Q13-fast 1.79 ms. In SQLite the summary table
  saved over half a second (523.73 → 6.40 ms); here it saves 14 ms and still goes
  stale (§8: 101,795 purchases vs 100,000 in `monthly_sales`). I don't think it's
  worth it in DuckDB. That would flip if the data were ~100x bigger, or if the
  report ran constantly.
- **Q14.** idx and noidx are the same (15.36 vs 15.02 ms) because DuckDB scans
  either way, while in SQLite the index made it slower (1593.99 vs 1043.13 ms). The
  fast version works because `monthly_sales` has the same grain (month, state,
  department) as the GROUP BY.
- **Q15.** With one worker process all 500 writes succeeded (run A); with four,
  only the process that got the file first could write (§8).
- **Q15-fast.** DuckDB is built for bulk loading, and it showed: 25 per request
  wrote **3,845.2 purchases/sec vs 85.9** one at a time (45x, vs 23x in SQLite).

#### §3 questions

**2. Does an index help DuckDB?** Not really. Q04, Q05 and Q06 were 4.56/4.79,
1.71/1.20 and 2.77/2.44 ms (idx/noidx). The scan lines show why: every one of them
is a `Sequential Scan` with `scanned 1,000,000` and `row groups 9/9` in both
databases, so the index isn't used and the time comes from scanning the needed
columns. The index only shows up for tiny lookups (Q01: `Index Scan, scanned 1`;
Q12-fast: `scanned 10`), and those were already under 2.5 ms. That explains the
file sizes: ten secondary indexes plus the constraint indexes made `idx_1m`
**288.6 MB vs 14.2 MB** for `noidx_1m`. ART indexes aren't compressed like the
columns are, so the indexes take up way more space than the data itself.

**3. How much of DuckDB's speed is from using every core?** Q09 took **7.78 ms with
all 8 cores and 18.79 ms with 1 thread**, so cores gave about 2.4x. But SQLite's
best Q09 was **175.52 ms**, so even single-threaded DuckDB was still ~9x faster.
Cores aren't the whole story: reading only 2 compressed columns, working on
batches of values at a time, and hash joins instead of per-row lookups do most of it.

#### §5 layout experiment (Q03 on a copy sorted by date)

**Prediction:** the scan would look at only 1 or 2 row groups instead of all 9.

| | noidx_1m | sorted_1m |
| --- | ---: | ---: |
| Row groups scanned | 9 / 9 | **1 / 9** |
| Q03 time (median of 5) | 3.01 ms | **1.20 ms** |
| File size | 14.2 MB | 11.8 MB |

**Right.** Sorted by date, the week of Mar 1-8 sits in one row group, and the zone
maps skipped the other 8. Sorting cost **0.137 s** to build the copy, and the file
even got smaller (11.8 MB, since sorted dates compress better). The cost is
keeping it sorted, since new purchases get appended at the end. It would help other
date-range queries like **Q07** (last 90 days) and **Q14** (2025 only). It wouldn't
help customer filters (**Q04, Q06**) or full-history scans (**Q09, Q13**), and it
would probably **hurt Q11 and Q12-fast**, which right now benefit from the rows
being in purchase_id order (Q11 read 1 of 9 row groups).

## Load (§8)

`writes.duckdb` is a copy of `idx_100k.duckdb`. Port 8002.

| Run | Scenario | n | settings | succeeded | failed | seconds | succeeded/sec | p95 ms |
| :-- | :------- | -: | :------- | --------: | -----: | ------: | ------------: | -----: |
| A | S2 write-heavy | 200 | 1 process | 200 | 0 | 1.28 | 156.6 | 1,112.6 |
| A | S2 write-heavy | 500 | 1 process | 500 | 0 | 5.82 | 85.9 | 5,682.6 |
| A | S4 mixed 90/10 | 500 | 1 process | 500 (438 reads + 62 writes) | 0 | 5.79 | 86.3 | 5,663.7 |
| B | S2 write-heavy | 200 | 4 workers | 129 | 71 | 1.24 | 104.3 | 1,116.3 |
| B | S2 write-heavy | 500 | 4 workers | 357 | 143 | 5.72 | 62.5 | 5,579.5 |
| B | S4 mixed 90/10 | 500 | 4 workers | 365 (318 reads + 47 writes) | 135 | 5.69 | 64.1 | 5,609.2 |
| B | S1 read-heavy (`idx_1m`) | 500 | 4 workers | 500 | 0 | 8.11 | 61.6 | 8,054.5 |

Run E (as run A):

| Run | requests | purchases per request | succeeded | seconds | purchases written/sec |
| --- | -------- | --------------------- | --------- | ------- | --------------------- |
| A   | 500      | 1                     | 500       | 5.82    | 85.9                  |
| E   | 20       | 25                    | 20        | 0.13    | 3,845.2               |

Exact error text from a failed request (run B), and the summary-table check while
the API was still up:

    IO Error: Could not set lock on file "/Users/harikav/5303_data/duckdb/writes.duckdb": Conflicting lock is held in /Library/Frameworks/Python.framework/Versions/3.13/Resources/Python.app/Contents/MacOS/Python (PID 15617) by user harikav. See also https://duckdb.org/docs/current/connect/concurrency

Summary check **after** stopping the API: `count(*)` = **101,795**, `sum(num_purchases)`
= **100,000** (100,000 + the 1,795 purchases that succeeded above).

### Questions

**1. Run B: how many writes succeeded, and why?** 357 of 500 (and 129 of 200); the
other 143 failed with `IO Error: Could not set lock on file ... Conflicting lock is
held in ...`. The one rule explains it: the first worker process to open `writes`
gets the file for writing and keeps it open for its whole life (the harness never
closes it), and the other 3 can't open it at all. **Not zero**, because one process
does get the lock and its requests succeed. **Not all**, because requests sent to
the other three fail. I predicted about a quarter would succeed, but it was 71%.
The worker that got the lock must have been handed most of the connections, since
uvicorn doesn't split them evenly.

**2. Did the S4 reads all succeed in run B?** No: 318 of 438 reads succeeded, and 135
requests failed in total, reads and writes both. The reads only read, but the
harness opens `writes` **read-write** for every request to that database, so in the
3 processes without the lock even a read can't open the file. S1 was different
(**500 of 500**) because the harness opens `idx_1m` **read-only**, and any number of
processes can share a file read-only as long as nobody is writing it. S1 was slow
(p95 8,054.5 ms) only because 500 full scans were running at once on 8 cores.

**3. DuckDB run A vs my best SQLite write run.** About the same: DuckDB 85.9
writes/sec (run A, n=500) vs SQLite 87.8 (run D) and 86.6 (run B). From a single
process, neither engine is the bottleneck. It's the per-request cost (HTTP + a
transaction + a commit for each purchase).

**4. Runs A vs E.** Batching gave **3,845.2 vs 85.9 purchases/sec, 45x**, while in
SQLite it was 23x (1,975.6 vs 86.6). In a single-purchase write almost all the time
is overhead: the request, opening the transaction, and the commit/WAL write. The
insert itself is tiny. DuckDB's per-commit overhead is relatively bigger and it's
built for bulk inserts, so batching pays off even more than it did for SQLite.

**5. A web app with 4 worker processes that records purchases in DuckDB: two ways.**
- **One process owns the writes.** For example, a single small "writer" service
  (or the API with `--workers 1`) that holds `writes.duckdb` open, and the other
  workers send it their purchases. Cost: all writes go through one process, which
  is a bottleneck (~86 writes/sec one at a time here) and a single point of failure,
  and the other workers can't read that file directly either.
- **Write to SQLite (or Postgres), copy to DuckDB in batches.** The live purchases go
  to an engine that handles many writers (SQLite run D: 500/500), and a job copies
  them into DuckDB every few minutes or nightly, like `build_duckdb.py` (7.6 s for
  every size). Cost: the DuckDB copy is always a bit behind, and there are two
  databases to run.

## When to choose it (§9)

1. **Internal read-only dashboard, ~10 analysts: yes.** A read-only file can be
   shared by many processes (S1: 500 of 500 succeeded on 4 workers), and reports
   are way faster than SQLite: Q09 7.32 vs 175.52 ms. *Same as SQLite, but here it
   wins on speed.*
2. **A mobile app's offline local storage: no.** It's single-row lookups, which
   DuckDB is worst at: Q01 0.82 ms vs SQLite 0.03 ms. *Different from SQLite: there
   the number was the same 0.03 ms, but here it's 27x slower.*
3. **Ingesting thousands of events per second from many servers: no.** Only one
   process can write: in run B 143 of 500 writes failed with the lock error.
4. **A fresh throwaway database for each automated test: yes, if the app uses
   DuckDB.** It's still just a file with no server, and the 10k build took 0.1-0.3 s.
5. **A web API with many users who write: no.** With 4 workers, 143 of 500 writes
   failed (run B), and even reads of that file failed (S4: 135 failures).
6. **A desktop app's document format: no, SQLite fits better.** A document app does
   small reads and saves, where DuckDB pays ~0.8 ms per query (Q01 0.82 ms) and
   holds a lock on the whole file while it's open. *Different from SQLite (yes)
   because of that Q01 number.*
7. **Several applications sharing one database with different permissions: no.**
   No users or roles, and while one process has the file open for writing nobody
   else can even read it: the summary check failed with "Could not set lock on file"
   while the API was up.
8. **A nightly report over a copy of the production database: yes.** This is what
   it's built for: Q14 took 15.36 ms vs 1593.99 ms in SQLite (104x), and copying the
   whole 1m database took 5.3 s (`build_duckdb.py`).
9. **Exploring a folder of Parquet files in a notebook: yes.** DuckDB queries Parquet
   in place with no load step: `count(*), sum(amount)` over 1M rows in 0.005 s, and
   it keeps the exact decimal types (§5).

### The "both" answer

**Scenario 1, the dashboard, but over a live store** is better with both. The store
app writes every purchase into **SQLite** (or Postgres): it handles many writers
waiting their turn (run D: 500 of 500) and single-row lookups in 0.03 ms. Every night
(or every hour) a job like `build_duckdb.py` copies the SQLite tables into a
**DuckDB** file using DuckDB's `sqlite` extension. That took 5.3 s for 1M purchases
here, and could also flatten them into a wide table (only 1.5x the size, §4). The
analysts' dashboard reads that DuckDB file read-only, where Q14 is 15 ms instead of
1.6 seconds. The cost is that the dashboard is a little behind (up to one copy
interval), which is fine for reports.

## One surprise

**DuckDB ignored its indexes for almost everything, and they made the file 20x
bigger.** `idx_1m` was 288.6 MB vs 14.2 MB, and only Q01 and Q12-fast used an Index
Scan. Even Q04 for a customer with 20 purchases did a full Sequential Scan of 9 row
groups on DuckDB 2.0.1, which isn't what the lab's worked example shows for 1.x. A
sort by date did more for Q03 (9 → 1 row groups) than any index. The other surprise
was that DuckDB 2.0 broke the lab's API at first (`KeyError: 'children'`), because
the EXPLAIN JSON format changed between versions.
