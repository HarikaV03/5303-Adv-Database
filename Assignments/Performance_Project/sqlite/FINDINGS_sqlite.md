# FINDINGS: sqlite

## Environment

- Engine and version: SQLite 3.51.0 (CLI), 3.50.4 (Python's `sqlite3` module, which the API uses)
- Python version (`python --version`): Python 3.13.7
- Machine (CPU, RAM, SSD or spinning disk): MacBook Air, Apple M2 (8 cores), 16 GB RAM, internal SSD, macOS 26.6.2
- Running in Docker? (yes / no): no
- Settings that affect speed or durability: `journal_mode = wal` (stored in the files by `make_dbs.py`), `synchronous = NORMAL` and `busy_timeout = 5000` set by the API on each connection (§8 changes busy_timeout), page size 4096

Raw outputs of everything below are in [../runs/](../runs/).

## Data

| Size | purchases | customers | products |
| :--- | --------: | --------: | -------: |
| 10k  |    10,000 |       500 |      100 |
| 100k |   100,000 |     5,000 |      500 |
| 1m   | 1,000,000 |    50,000 |    5,000 |

Indexes in the `idx_*` databases (paste the list):

    CREATE INDEX idx_cards_customer       ON cards(customer_id)
    CREATE INDEX idx_customers_zipcode    ON customers(zipcode)
    CREATE INDEX idx_purchases_cust_amount      ON purchases(customer_id, amount)
    CREATE INDEX idx_purchases_customer   ON purchases(customer_id)
    CREATE INDEX idx_purchases_date       ON purchases(purchase_date)
    CREATE INDEX idx_purchases_date_cust_amount ON purchases(purchase_date, customer_id, amount)
    CREATE INDEX idx_purchases_department ON purchases(department)
    CREATE INDEX idx_purchases_prod_amount      ON purchases(product_id, amount)
    CREATE INDEX idx_purchases_product    ON purchases(product_id)
    CREATE INDEX idx_zipcodes_state       ON zipcodes(state_code)
    (plus the automatic sqlite_autoindex_* ones for PRIMARY KEY / UNIQUE,
     which are the only indexes in noidx_*)

## Results (§7)

Paste your whole `results.md`. All times are warm, median milliseconds.

| Query | noidx_10k | idx_10k | noidx_100k | idx_100k | noidx_1m | idx_1m |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Q01 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 |
| Q02 | 0.06 | 0.06 | 0.06 | 0.06 | 0.06 | 0.06 |
| Q03 | 1.00 | 0.20 | 9.02 | 0.30 | 86.55 | 0.36 |
| Q04 | 1.15 | 0.94 | 7.22 | 4.71 | 67.75 | 34.15 |
| Q05 | 0.78 | 0.03 | 7.87 | 0.17 | 78.31 | 1.72 |
| Q06 | 1.93 | 1.73 | 8.37 | 8.63 | 67.06 | 29.23 |
| Q07 | 1.48 | 0.86 | 14.80 | 7.83 | 166.51 | 89.01 |
| Q08 | 15.31 | 3.76 | 137.54 | 11.70 | 2669.91 | 25.47 |
| Q09 | 9.49 | 1.75 | 117.51 | 13.49 | 1720.61 | 175.52 |
| Q10 | 4.27 | 1.05 | 66.47 | 9.46 | 834.15 | 93.61 |
| Q11 | 0.23 | 0.27 | 1.92 | 1.88 | 17.46 | 18.90 |
| Q11-fast | 0.07 | 0.07 | 0.07 | 0.07 | 0.07 | 0.07 |
| Q12 | 0.98 | 1.03 | 9.46 | 9.36 | 94.63 | 98.68 |
| Q12-fast | 0.05 | 0.05 | 0.05 | 0.05 | 0.08 | 0.08 |
| Q13 | 4.61 | 3.40 | 58.12 | 44.46 | 677.67 | 523.73 |
| Q13-fast | 1.47 | 1.44 | 5.67 | 5.79 | 6.25 | 6.40 |
| Q14 | 6.44 | 6.80 | 79.13 | 106.09 | 1043.13 | 1593.99 |
| Q14-fast | 0.32 | 0.32 | 1.51 | 1.52 | 10.80 | 10.72 |

(from [../api/results_sqlite/results.md](../api/results_sqlite/results.md))

### Plan summaries

The one or two plan lines that explain each query's time, in the largest
databases. Describe how the engine runs it, not what the query does.

| Query | `noidx_1m` plan | `idx_1m` plan |
| :---- | :-------------- | :------------ |
| Q01 | `SEARCH c USING INTEGER PRIMARY KEY (rowid=?)`: jumps straight to the one customer row by its rowid | same plan, the primary key is there in both |
| Q02 | `SCAN products`, but it stops after 50 rows | same |
| Q03 | `SCAN purchases` + `USE TEMP B-TREE FOR ORDER BY`: reads all 1M rows, then sorts the matches | `SEARCH purchases USING INDEX idx_purchases_date (purchase_date>? AND purchase_date<?)`: seeks to Mar 1 and walks only that week, already in date order, so no sort |
| Q04 | `SCAN pu` + temp B-tree sort: reads all 1M purchases to find one customer's | `SEARCH pu USING INDEX idx_purchases_customer (customer_id=?)`: seeks, but the whale has 28,094 rows, and each needs a table lookup, then a temp B-tree sort |
| Q05 | `SCAN purchases`: reads every row and counts the Games ones | `SEARCH purchases USING COVERING INDEX idx_purchases_department (department=?)`: counts index entries only, never opens the table |
| Q06 | `SCAN purchases` inside the `days` co-routine | `SEARCH purchases USING INDEX idx_purchases_customer (customer_id=?)`; the rest (DISTINCT, window, GROUP BY) is temp B-trees over the whale's rows |
| Q07 | `SCAN purchases` + `TEMP B-TREE FOR GROUP BY` | `SEARCH purchases USING COVERING INDEX idx_purchases_date_cust_amount (purchase_date>? AND purchase_date<?)`, but still a temp B-tree for the GROUP BY and two for the ORDER BYs |
| Q08 | `CORRELATED SCALAR SUBQUERY` per product, using an `AUTOMATIC COVERING INDEX (product_id=?)` it builds on purchases every run | `SEARCH pu USING INDEX idx_purchases_product (product_id=?)` per product: seek and stop at the first TX purchase |
| Q09 | `SCAN pu` (full rows) + temp B-trees for GROUP BY and ORDER BY | `SEARCH pu USING COVERING INDEX idx_purchases_cust_amount (customer_id=?)` per customer: reads (customer_id, amount) entries, not full rows |
| Q10 | `SCAN pu` + `TEMP B-TREE FOR GROUP BY` + `FOR ORDER BY` | `SEARCH pu USING COVERING INDEX idx_purchases_prod_amount (product_id=?)` per product, then sort for the top 10 |
| Q11 | `SCAN purchases` and throw away the first 900,000 | same, the index doesn't help OFFSET |
| Q11-fast | `SEARCH purchases USING INTEGER PRIMARY KEY (rowid>?)` | same |
| Q12 | `SCAN purchases` + `USE TEMP B-TREE FOR ORDER BY` (sorts 1M random numbers) | same |
| Q12-fast | `SEARCH purchases USING INTEGER PRIMARY KEY (rowid=?)` x 10 | same |
| Q13 | `SCAN purchases` + `TEMP B-TREE FOR GROUP BY` | `SCAN purchases USING COVERING INDEX idx_purchases_date_cust_amount`: still every row, but from the smaller index |
| Q13-fast | `SCAN monthly_sales USING INDEX sqlite_autoindex_monthly_sales_1` | same |
| Q14 | `SCAN pu` (one sequential pass) + joins by primary key + temp B-tree | `SEARCH pu USING INDEX idx_purchases_date (purchase_date>? AND purchase_date<?)`: 374k matches, **each one a separate table lookup** to get department and amount |
| Q14-fast | `SEARCH monthly_sales USING INDEX sqlite_autoindex_monthly_sales_1 (month>? AND month<?)` | same |

### Questions

#### Predictions (§3)

I wrote these before running the driver ([../predictions.md](../predictions.md)).

| Queries | My prediction: how much faster is `idx_*` than `noidx_*` at 1m? | What happened (cite a number) |
| --- | --- | --- |
| Q01, Q02 | about the same | **Right.** 0.03 vs 0.03 ms and 0.06 vs 0.06 ms. |
| Q03, Q04, Q05, Q06, Q08 | idx 100x faster or more | **Half right.** Q03 86.55 → 0.36 ms (240x) and Q08 2669.91 → 25.47 ms (105x), but Q05 was 45x and **Q04 (67.75 → 34.15) and Q06 (67.06 → 29.23) only 2x**. They use the "whale" customer with 28,094 purchases, so the index still finds 28k rows. |
| Q07, Q09, Q10 | idx 2-3x faster | **Wrong for two of them.** Q07 was 1.9x, but Q09 was 9.8x (1720.61 → 175.52) and Q10 8.9x (834.15 → 93.61). I didn't expect covering indexes to help that much on a full read. |
| Q11–Q14, slow | about the same | **Mostly, but Q14 surprised me.** Q11 17.46 vs 18.90 and Q12 94.63 vs 98.68 are the same, Q13 is a bit faster with the index (677.67 → 523.73), and **Q14 is 1.5x slower with the index** (1043.13 → 1593.99). |
| Q11–Q14, `/fast` | about the same, both fast | **Right.** 0.07, 0.08, 6.25/6.40 and 10.80/10.72 ms, the same in both. |

#### Think about it (one per query)

- **Q01.** It's instant in `noidx_*` too because `customer_id` is an
  `INTEGER PRIMARY KEY`, which *is* the rowid, and that index can't be dropped. The
  plan is `SEARCH c USING INTEGER PRIMARY KEY (rowid=?)` in both, and it's 0.03 ms
  at every size.
- **Q02.** `SCAN products` sounds bad, but it stops after 50 rows (`LIMIT 50`,
  in primary key order), so it reads 50 rows whether the table has 100 or 5,000:
  0.06 ms at every size.
- **Q03.** The line that only `noidx` has is `USE TEMP B-TREE FOR ORDER BY`, next
  to `SCAN purchases`. It reads all 1M rows to find one week, then sorts them. In
  `idx` the date index hands over the rows already in date order. 86.55 vs 0.36 ms.
- **Q04.** No, SQLite didn't index the foreign key: `noidx_1m` only has the
  `sqlite_autoindex_*` indexes, and the plan is `SCAN pu`. The driver picks the
  customer with the most purchases (customer 20912, **28,094 purchases**; the
  median customer has 13), so even with the index it does 28k table lookups and
  then sorts them. That's why idx is only 2x faster (67.75 vs 34.15 ms).
- **Q05.** `COVERING INDEX idx_purchases_department` means SQLite counts the Games
  entries in the index and never reads the table rows. It's still not free: it
  grows with the data, 0.03 → 0.17 → 1.72 ms at 10k/100k/1m, because there are
  10x more Games entries to count each time.
- **Q06.** Consecutive days minus their row numbers give the same value: days 5,
  6, 7 with row numbers 1, 2, 3 all give 4, so they land in one group, and a gap
  in the days bumps the value up and starts a new group. The expensive step is
  getting the whale's 28,094 purchases (`SEARCH purchases USING INDEX
  idx_purchases_customer`) and de-duplicating/sorting them into days with temp
  B-trees. It picked the plain customer index, not the covering `(customer_id,
  amount)` one, since it needs `purchase_date`, which neither covers.
- **Q07.** Every version has to add up spending for every customer in the 90
  days, and only then can anyone be ranked (`USE TEMP B-TREE FOR GROUP BY`, then
  `FOR ORDER BY`). The covering index only makes reading those 90 days cheaper,
  so idx is 1.9x faster (166.51 → 89.01 ms), not 100x.
- **Q08.** In `idx`, for each product it seeks `idx_purchases_product` and stops
  at the first TX purchase. In `noidx`, SQLite builds an `AUTOMATIC COVERING
  INDEX` on purchases every time it runs (plus a `BLOOM FILTER`), which means
  sorting 1M rows per query. From 100k to 1m, noidx grew 19x (137.54 → 2669.91 ms,
  more than 10x because building that index is a sort), while idx only grew 2.2x
  (11.70 → 25.47 ms). NOT EXISTS stops early only when there's an index to seek.
- **Q09.** The word is **COVERING**: `SEARCH pu USING COVERING INDEX
  idx_purchases_cust_amount`. Both read every purchase, but idx reads small
  (customer_id, amount) index entries instead of whole rows: 1720.61 vs 175.52 ms.
  **Drop experiment** (scratch copy): with only the plain `customer_id` index left,
  Q09 took **1758.3 ms at 1m, slower than no index at all (1712.8 ms)**. At 100k it
  was 100.7 ms vs noidx 117.3 ms, a little faster. So an index isn't always better
  (see §2 question 3).
- **Q10.** `LIMIT 10` only applies after every product's revenue is summed and
  sorted, so it still reads all 1M purchases. It has the same shape as Q09 (a scan
  or covering index plus temp B-trees), and noidx grows about 12x per size
  (66.47 → 834.15 ms).
- **Q11.** OFFSET still reads every row it skips: 0.07 ms at offset 1,000 vs
  21.64 ms at offset 900,000. The keyset version took 0.05 ms at both spots,
  because it seeks with `rowid>?`. But it needs the last id of the previous page
  from the client, not a page number, so the app has to keep track of it, and
  users can't jump straight to page 500.
- **Q12.** `ORDER BY random()` touches all 1M rows and sorts them to keep 10
  (`SCAN purchases` + `USE TEMP B-TREE FOR ORDER BY`, 98.68 ms). The fast version is
  0.08 ms, but it only works because ids run 1..max with no gaps. If purchases
  were ever deleted, some of the 10 random ids would hit nothing.
- **Q13.** No index can avoid reading every purchase with no WHERE: idx just scans
  the smaller covering index (523.73 vs 677.67 ms). The fast version reads
  `monthly_sales` (6.40 ms) but gives up freshness. In §8, after 2,071 new
  purchases, `purchases` had 102,071 rows but `monthly_sales` still added up to
  100,000.
- **Q14.** **noidx is faster** (1043.13 vs 1593.99 ms). Same trap as Q09: idx uses
  `idx_purchases_date` for the year, but that index doesn't contain `department` or
  `amount`, so it does a random table lookup for each of ~374k rows. noidx just
  reads the table once in order. `monthly_sales` is grouped by (month, state,
  department), the same grain as this GROUP BY, so the fast version (10.72 ms)
  gives the same 50 rows.
- **Q15.** A second writer waits up to `busy_timeout`, then gets
  `database is locked`. See §8.

#### §2 questions

**2. Does `LIMIT` save you from a scan?** No. Q10 asks for 10 rows, but the plan
still has `SCAN pu` (noidx) or a covering index walk over every product (idx), and
then `USE TEMP B-TREE FOR ORDER BY`. Its time grows with the table, 4.27 → 66.47 →
834.15 ms in noidx. LIMIT can only stop early when rows come out already in the
right order (like Q02), not after a GROUP BY.

**3. Can an index make a query slower?** Yes. Q14 is 1.5x slower in idx (1593.99
vs 1043.13 ms), and Q09 with only the non-covering index was slower than no index
at 1m (1758.3 vs 1712.8 ms). The reason is the "lookup" cost from §1. A
non-covering `SEARCH ... USING INDEX` does +1 seek into the table per matching
row, jumping around the file. When the query needs a big part of the table anyway,
hundreds of thousands of random lookups lose to one straight `SCAN`. At 100k it
looks different (100.7 vs 117.3 ms, the index was a bit faster) because a 20 MB
file fits in cache, so the random lookups are cheap. At 1m (188 MB) they aren't.

## Load (§8)

`writes.db` is a copy of `idx_100k.db`. Each n is concurrent POSTs to `/purchases`.

| Run | Scenario | n | settings | succeeded | failed | seconds | succeeded/sec | p95 ms |
| :-- | :------- | -: | :------- | --------: | -----: | ------: | ------------: | -----: |
| A | S2 write-heavy | 200 | 1 process, busy_timeout 0 | 24 | 176 | 1.23 | 19.5 | 991.8 |
| A | S2 write-heavy | 500 | 1 process, busy_timeout 0 | 48 | 452 | 5.81 | 8.3 | 5,654.8 |
| B | S2 write-heavy | 200 | 1 process, busy_timeout 5000 | 200 | 0 | 1.23 | 163.1 | 1,105.6 |
| B | S2 write-heavy | 500 | 1 process, busy_timeout 5000 | 500 | 0 | 5.77 | 86.6 | 5,654.9 |
| C | S2 write-heavy | 200 | 4 workers, busy_timeout 0 | 28 | 172 | 1.22 | 22.9 | 891.9 |
| C | S2 write-heavy | 500 | 4 workers, busy_timeout 0 | 71 | 429 | 5.69 | 12.5 | 5,530.0 |
| D | S2 write-heavy | 200 | 4 workers, busy_timeout 5000 | 200 | 0 | 1.17 | 170.4 | 1,050.6 |
| D | S2 write-heavy | 500 | 4 workers, busy_timeout 5000 | 500 | 0 | 5.70 | 87.8 | 5,602.9 |

Run E (same settings as B):

| Run | requests | purchases per request | succeeded | seconds | purchases written/sec |
| --- | -------- | --------------------- | --------- | ------- | --------------------- |
| B   | 500      | 1                     | 500       | 5.77    | 86.6                  |
| E   | 20       | 25                    | 20        | 0.25    | 1,975.6               |

Exact error text from a failed request:

    {"detail":"database error: database is locked"}

Summary table check after all the runs:

    SELECT COUNT(*) FROM purchases;           -> 102071
    SELECT SUM(num_purchases) FROM monthly_sales; -> 100000

(I predicted they wouldn't match, and they didn't.)

### Questions

**1. What does `busy_timeout` do, and why did run B succeed where run A failed?**
It's how long a writer waits for the file's write lock before giving up. With 0
(run A) any write that arrives while another one holds the lock fails right away,
so 452 of 500 failed. With 5000 (run B) they wait their turn, and since each write
only holds the lock for a few milliseconds, all 500 succeeded.

**2. Did 4 worker processes (C, D) let SQLite write faster?** No. D did 87.8 writes/sec
vs 86.6 for B, basically the same. There's still only one writer at a time for the
whole file, so more processes just means more of them waiting in line. With no
waiting (C), more processes made it worse: 429 of 500 failed.

**3. Do the two summary numbers match?** No: 102,071 purchases, but `monthly_sales`
still says 100,000. The summary table was built once by `make_dbs.py`, and Q15
doesn't update it. So Q13-fast and Q14-fast (6.40 and 10.72 ms instead of 523.73
and 1593.99) are fast but **stale**: they miss every purchase since the last
rebuild. Keeping them fresh means a trigger (an extra write on every purchase) or
rebuilding the table on a schedule.

**4. Runs B vs E: where does the time go?** Batching 25 purchases per commit wrote
1,975.6 purchases/sec vs 86.6 one at a time, about 23x more. So most of the time
in a single write isn't the INSERT itself, it's everything around it: the HTTP
request, the transaction, and the commit, which has to write the WAL to disk
safely. E pays that 20 times instead of 500. Batching isn't OK when each user needs
their own write confirmed right away (like a checkout), or when one bad row
shouldn't throw away the other 24 in its batch.

## When to choose it (§9)

1. **Internal read-only dashboard, ~10 analysts: yes.** In WAL mode readers don't
   block, and with the right indexes the reports are fast: Q09 175.52 ms, Q13-fast
   6.40 ms at 1m.
2. **A mobile app's offline local storage: yes.** One user, one file, no server,
   and point lookups are basically free: Q01 0.03 ms even at 1m.
3. **Ingesting thousands of events per second from many servers: no.** One writer
   at a time topped out around 87.8 writes/sec (run D), and the other servers can't
   even share a file on another machine.
4. **A fresh throwaway database for each automated test: yes.** The test suite
   builds a temp database from scratch every session, and all 32 tests passed in
   0.53 s.
5. **A web API with many users who write: no.** Even when waiting, writes queued
   up to a p95 of 5,602.9 ms (run D), and without waiting 429 of 500 failed (run C).
6. **A desktop app's document format: yes.** The whole document is one portable
   file that one app owns, and lookups are instant (Q01 0.03 ms).
7. **Several applications sharing one database with different permissions: no.**
   SQLite has no users or roles (anyone who can open the file can change all of
   it), and the apps would fight over the single write lock: 429 of 500 failed in
   run C.

## One surprise

**An index made queries slower.** I assumed idx would always win, but Q14 was 1.5x
slower with indexes (1593.99 vs 1043.13 ms), and Q09 with only a plain index was
slower than no index at 1m (1758.3 vs 1712.8 ms). The plans explain it: a
non-covering index means one random table lookup per row, and when a query needs
hundreds of thousands of rows, one sequential scan is cheaper. The second surprise
was the whale customer: the driver picks the customer with the most purchases
(28,094), so the "fast" indexed lookup for Q04 was only 2x faster than a full scan.
