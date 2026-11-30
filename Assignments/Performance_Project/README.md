# A02 - Comparing SQLite and DuckDB

The SQLite and DuckDB units of the field guide: the same `store` data in both
engines, the same 15 catalog queries behind one FastAPI measurement API, and
my own numbers on which engine fits which job.

## Findings

- **[sqlite/FINDINGS_sqlite.md](sqlite/FINDINGS_sqlite.md)**: SQLite results, plans, load tests, and when to choose it
- **[duckdb/FINDINGS_duckdb.md](duckdb/FINDINGS_duckdb.md)**: DuckDB results, plans, load tests, when to choose it, and the "both" scenario
- [predictions.md](predictions.md): every prediction, written and committed before I measured anything

## Where things are

| Folder | What's in it |
| --- | --- |
| `sqlite/` | one file per section (01_why ... 06_queries), my `your_turn_checks.sql`, `my_schema.sql`, `my_load.sql`, and the FINDINGS |
| `duckdb/` | one file per section and the FINDINGS |
| `api/` | my copy of the measurement API. My routes (Q03, Q08, Q15) are in `api/app/main.py`. Driver results are in `api/results_sqlite/` and `api/results_duckdb/` |
| `scripts/` | the scripts I used to set things up and run every measurement |
| `runs/` | the raw output of every command those scripts ran |

## Machine and data location

Everything ran on my MacBook, in the VS Code terminal (details in [runs/env.txt](runs/env.txt)).
The generated databases are too big for git, so they live outside the repo:

```bash
DATA_DIR=~/5303_data/sqlite      # idx_/noidx_ 10k, 100k, 1m (.db)
DUCKDB_DIR=~/5303_data/duckdb    # the same, as .duckdb
```

## How to reproduce

```bash
cd Assignments/Performance_Project
bash scripts/setup.sh        # clone the field guide, fix its paths, install sqlite3/duckdb/the api
bash scripts/run_sqlite.sh   # SQLite unit: builds, tests, driver, extras, load tests
bash scripts/run_duckdb.sh   # DuckDB unit: builds, wide table, parquet, driver, extras, load tests
```

`setup.sh` fixes one problem with the field guide: the lab's files expect
`datasets/store/...` and `datasets/people_products/...`, but those folders moved
(`datasets/store2`, `datasets/store/people_products`, `reference/us_zips.csv`).
It copies the lab into `~/fg` with the data where the lab expects it.

## Fix I had to make for DuckDB 2.0

Homebrew and pip installed DuckDB **2.0.1**, but the lab's API was written for
DuckDB 1.x. DuckDB 2.0 changed the JSON that `EXPLAIN (ANALYZE, FORMAT json)`
returns (the plan is under `"operator"` now, and `operator_cardinality`,
`operator_rows_scanned`, `operator_timing` became `intermediate_rows`,
`rows_scanned`, `timing`), so every DuckDB request crashed with
`KeyError: 'children'`. I changed `_plan()` in `api/app/experiment_duckdb.py`
to read both formats. Nothing else in the harness changed.
