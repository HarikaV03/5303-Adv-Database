# 03 - Connect three ways: DuckDB

The hello query for DuckDB, against `idx_10k.duckdb`:

```sql
SELECT count(*) AS purchases, round(sum(amount), 2) AS revenue FROM purchases;
```

## 1. The DuckDB shell

```
$ duckdb -readonly idx_10k.duckdb -c '.timer on' -c 'SELECT count(*) AS purchases, round(sum(amount), 2) AS revenue FROM purchases;'
┌───────────┬───────────────┐
│ purchases │    revenue    │
│   int64   │ decimal(38,2) │
├───────────┼───────────────┤
│     10000 │    2194766.34 │
└───────────┴───────────────┘
Run Time (s): real 0.004 user 0.003220 sys 0.000301
```

## 2. QueryMux

```
$ querymux --db ~/5303_data/duckdb/idx_10k.duckdb
QueryMUX - backend: duckdb · /Users/harikav/5303_data/duckdb/idx_10k.duckdb

purchases   revenue
10000       2194766.34
1 rows · 123.4 ms
```

![QueryMux running the DuckDB hello query](querymux_hello.png)

It figured out the backend (duckdb) from the file by itself. The same query took
**123.4 ms here vs 0.004 s in the shell**. QueryMux opens the file for every
query and closes it right after, and opening a DuckDB file isn't cheap. That's
also why the measurement API keeps its DuckDB files open instead.

## 3. Python

```
$ python3 hello_duck.py
[(10000, Decimal('2194766.34'))]
[(7, 'Katherine', 'Johnson', 'katherine.johnson.7@example.com', '6001 Main St', '39999')]
```

All three give 10,000 purchases and $2,194,766.34. Python returns the revenue as a
`Decimal`, not a float. (Raw output: [runs/duckdb_03_connect.txt](../runs/duckdb_03_connect.txt).)

## DESCRIBE vs SQLite's .schema

```
DESCRIBE purchases (DuckDB)
purchase_id   integer not null default nextval('purchase_id_seq')
customer_id   integer not null
card_id       integer not null
product_id    integer not null
department    varchar not null
amount        decimal not null
purchase_date date    not null
```

SQLite's `.schema purchases` prints the `CREATE TABLE` text instead, with
`amount NUMERIC`, `purchase_date TEXT` plus a `CHECK (purchase_date GLOB
'????-??-??')`, and all 7 `CREATE INDEX` lines.

The difference I noticed most: **DuckDB has real types.** `purchase_date` is an
actual `date` and `amount` is an exact `decimal`, while in SQLite the date is just
text that a CHECK keeps in shape and the money is NUMERIC (stored as a float). Also,
DuckDB's id comes from a **sequence** (`nextval('purchase_id_seq')`) instead of
SQLite's `INTEGER PRIMARY KEY` rowid, and `DESCRIBE` doesn't list any indexes or
foreign keys, only the columns.
