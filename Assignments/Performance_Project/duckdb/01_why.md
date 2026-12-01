# 01 - Why DuckDB exists

DuckDB is "SQLite for analytics". Like SQLite, it's a library inside my program
and a single file, with no server. But it's built for the opposite kind of work:
instead of grabbing one row at a time, it scans, joins and adds up millions of
rows. It stores each column separately and compressed, only reads the columns a
query asks for, and spreads the work over all the CPU cores. So it's great for
reports, dashboards, notebooks and data files like CSV and Parquet. The one
situation where I'd still pick SQLite is an app that does lots of small single-row
reads and writes from more than one process, like a web app's live data: DuckDB
locks the whole file to one writing process, and a single-row lookup costs it
more (Q01 was 0.82 ms in DuckDB vs 0.03 ms in SQLite).

## My predictions (written before measuring anything)

Copied from [../predictions.md](../predictions.md), which I committed before the first
DuckDB run. They're checked in [FINDINGS_duckdb.md](FINDINGS_duckdb.md) §7.

| Queries | What they do | DuckDB vs. SQLite: my prediction |
| ------- | ------------ | ---------------------------------- |
| Q01, Q02 | fetch one customer; one page of products | **slower** in DuckDB. SQLite jumps straight to one row. |
| Q03, Q04, Q05, Q06 | a date range; one customer's history; a count; streaks | **about the same or slower**, since they touch few rows. Q05 might be faster. |
| Q07–Q10 | leaderboard, anti-join, revenue by state, top products | **much faster** in DuckDB (5-20x): big joins and GROUP BYs. |
| Q13, Q14 | whole-history reports | **much faster** in DuckDB. They read every row but only a few columns. |
| Q15 | insert one purchase | **slower** in DuckDB. It isn't made for one-row writes. |
