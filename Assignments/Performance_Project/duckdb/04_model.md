# 04 - Model the data: DuckDB (Part B: one wide table?)

Raw output: [runs/duckdb_04_model.txt](../runs/duckdb_04_model.txt).

## 1. My predictions (B1, written before B2)

From [../predictions.md](../predictions.md):

1. `purchases_wide` vs all of `noidx_1m.duckdb`: **a bit larger, maybe 1.5x.** It
   repeats customer and product data on every row, but column compression should
   squash most of that.
2. Q09: **the wide table will be faster** (no joins), maybe 2-3x.
3. A customer moves: **1 row** changes in the normalized design, and **every one of
   that customer's purchases** changes in the wide table.

## 2. What I measured

**File sizes** (`pragma_database_size()`):

| Database | Size |
| --- | ---: |
| `noidx_1m.duckdb` (all 8 normalized tables) | 13.5 MiB |
| `wide_1m.duckdb` (just `purchases_wide`) | 20.7 MiB |

**How each wide column is stored** (`pragma_storage_info`):

| Column | Compression |
| --- | --- |
| address | DICT_FSST |
| amount | BitPacking |
| card_type | DICT_FSST |
| customer_id | BitPacking |
| customer_name | DICT_FSST |
| department | DICT_FSST |
| email | DICT_FSST |
| product_name | DICT_FSST |
| purchase_date | BitPacking |
| purchase_id | BitPacking |
| state_code | DICT_FSST |
| zipcode | DICT_FSST |

**Q09 times** (`.timer on`, 3 runs each, last one counts):

| Version | Run 1 | Run 2 | Run 3 |
| --- | ---: | ---: | ---: |
| normalized (2 joins) | 0.010 s | 0.009 s | **0.009 s** |
| wide (no joins) | 0.003 s | 0.003 s | **0.004 s** |

Both returned the same 51 rows (an EXCEPT both ways found 0 differences).

## 3. Right or wrong?

1. **Size: right.** 20.7 vs 13.5 MiB is about 1.5x. In SQLite a wide table would
   repeat every name and address a million times, but the compression column shows
   why it doesn't blow up here: every text column is **DICT_FSST**, which stores
   each distinct value (like a customer's name) once in a dictionary and then keeps
   only a small code per row, and the numbers and dates are **BitPacking**, which
   uses only as many bits as the values need. So repeating "the same customer
   28,094 times" costs a few bits per row, not the whole string.
2. **Q09: right.** The wide table was about 2x faster (0.004 vs 0.009 s), since
   there's no hash join to build. But both are under 10 ms, so the joins weren't
   expensive to begin with.
3. **Moving a customer: right, and it's worse than I thought.** Normalized: 1 row in
   `customers`. Wide: every purchase of that customer, and for the whale customer
   (20912) that's **28,094 rows**.

## 4. My call (B4)

**Live store application: no wide table.** The app records purchases one at a time
and updates customers, and in the wide table one customer moving means rewriting
28,094 rows (and they could disagree if one update misses some). The normalized
tables are only 13.5 MiB and Q09 on them still took just 9 ms, so there's nothing
to gain.

**Nightly analytics copy: yes, a wide table is fine.** It's rebuilt from the real
data every night, so the update problem doesn't exist, and reports get simpler (no
joins) and about 2x faster (4 vs 9 ms for Q09). It only cost 1.5x the space
(20.7 MiB) thanks to compression.
