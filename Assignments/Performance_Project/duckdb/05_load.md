# 05 - Load it: DuckDB

Raw output: [runs/duckdb_05_load.txt](../runs/duckdb_05_load.txt) and
[runs/duckdb_05_parquet.txt](../runs/duckdb_05_parquet.txt).

## 1. Builds

**Classroom** (from the CSV):

```bash
cd engines/02_duckdb/05_load
duckdb store_classroom.duckdb ".read rebuild.sql"
```

It loaded 1000 staging rows into states 47, zipcodes 774, card_types 13,
departments 22, customers 1000, cards 1000, products 775, purchases 1000, and the
verification matched the CSV: **1000 purchases, $28,275.04** both ways.

**Generated** (copied from the SQLite files):

```bash
python3 engines/02_duckdb/05_load/build_duckdb.py
```

```
idx_10k.duckdb           10,000 purchases     11.0 MB    0.3 s
noidx_10k.duckdb         10,000 purchases      2.6 MB    0.1 s
idx_100k.duckdb         100,000 purchases     35.7 MB    0.9 s
noidx_100k.duckdb       100,000 purchases      3.7 MB    0.2 s
idx_1m.duckdb         1,000,000 purchases    288.6 MB    5.3 s
noidx_1m.duckdb       1,000,000 purchases     14.2 MB    0.7 s
```

All six took 7.6 s. Notice **`idx_1m` is 288.6 MB but `noidx_1m` is only 14.2 MB**:
the same rows, but the indexes make the file 20x bigger. (SQLite's `noidx_1m` was
56 MB, so DuckDB's compressed columns are 4x smaller for the same data.) §7
explains the size.

## 2. The CSV sniffer

**Prediction:** `zipcode` would come out as a number (BIGINT) and lose the leading
zero, and `purchase_amount` as DOUBLE.

**What `DESCRIBE` showed:**

```
id              bigint
first_name      varchar
...
purchase_amount double
zipcode         varchar
state           varchar
prod_name       varchar
purchase_data   date
```

**Half wrong.** `purchase_amount` is DOUBLE like I thought, but `zipcode` came out
**varchar**, so the zips that start with 0 were kept. DuckDB's sniffer (2.0.1 here)
seems to notice values with leading zeros and keep them as text. It also turned
`M/D/YYYY` straight into a real `date`. So trusting it was safe **for this file**,
but not in general: it only looks at a sample of rows, so a file where the first
rows all happen to look like numbers could still get guessed wrong. Casting
`purchase_amount` into a `DECIMAL(10,2)` column does matter: a DOUBLE can't store
89.99 exactly, and part 3 shows a DOUBLE sum picking up junk digits.

## 3. Parquet vs CSV (1m purchases)

| | Prediction | Parquet | CSV |
| --- | --- | ---: | ---: |
| File size | Parquet smaller (4-5x) | **16 MB** | **46 MB** |
| `count(*), sum(amount)` time (last of 3 runs) | Parquet faster | **0.005 s** | **0.091 s** |
| `sum(amount)` | the same (maybe tiny float noise in the CSV) | **193978566.85** (decimal) | **193978566.85001588** (double) |

Parquet was about **3x smaller** (I said 4-5x) and **18x faster** to query. And the
sums don't quite match.

**What the CSV lost that the Parquet file kept: the types.** `DESCRIBE` on the
Parquet file still says `amount decimal` and the ids are `integer`, because Parquet
stores the schema. The CSV is just text, so DuckDB had to guess again and read
`amount` as **double** and the ids as **bigint**. That's why its sum came out as
193978566.85**001588**: adding a million floating-point numbers piles up rounding
errors, while the decimal sum is exact to the cent.

I also tried `EXPORT DATABASE 'export_10k' (FORMAT parquet)`. It wrote one
`.parquet` file per table plus `schema.sql` and `load.sql`.
