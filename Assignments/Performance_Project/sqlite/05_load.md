# 05 - Load it: SQLite

Full output is in [runs/sqlite_05_load.txt](../runs/sqlite_05_load.txt).

## Classroom database (from the CSV)

```bash
cd engines/01_sqlite/05_load
sqlite3 store_classroom.db ".read rebuild.sql"
```

```
"staging_raw rows loaded: 1000"
states,47
zipcodes,774
card_types,13
departments,22
customers,1000
cards,1000
products,775
purchases,1000
"== verification =="
1000,28275.04,1000
"== rebuild complete =="
```

The verification line matches the CSV: 1000 purchases and $28,275.04 in revenue
both ways.

## Generated databases (10k, 100k, 1m)

```bash
python3 datasets/store/generator/make_dbs.py --sizes 10k 100k 1m
```

| Table | 10k | 100k | 1m |
| --- | ---: | ---: | ---: |
| states | 51 | 51 | 51 |
| zipcodes | 700 | 700 | 700 |
| card_types | 13 | 13 | 13 |
| departments | 22 | 22 | 22 |
| customers | 500 | 5,000 | 50,000 |
| cards | 725 | 7,542 | 74,945 |
| products | 100 | 500 | 5,000 |
| purchases | 10,000 | 100,000 | 1,000,000 |

All 6 files took 29.8 seconds total (`idx_1m` alone was 20.8 s). File sizes:

| | 10k | 100k | 1m |
| --- | ---: | ---: | ---: |
| `idx_*` | 2.3 MB | 20 MB | 188 MB |
| `noidx_*` | 1.1 MB | 7.2 MB | 56 MB |

The indexes make `idx_1m` more than 3x the size of `noidx_1m`, with the same rows.

Note: the field guide moved its data folders (`datasets/store` became
`datasets/store2`), so the lab's paths were broken. My `scripts/setup.sh` copies
the lab into `~/fg` with the data where the lab expects it, then I ran the
commands above from there.
