# A01 - Redis Caching: When Does a Cache Actually Help?

For this assignment I built a small FastAPI app on top of a SQLite database with
500,000 purchases, and tested three ways of getting the top 10 customers:
no cache, a Redis cache, and a Python dictionary cache. Then I measured how fast
each one was and how often the cache was actually used.

## What I built

**Endpoints in `main.py`:**

- `/leaderboard/no-cache` runs the GROUP BY query every single time.
- `/leaderboard/cached?ttl=30` uses Redis with the cache-aside pattern. It checks
  Redis first. If the key is there (a hit) it returns it. If not (a miss) it runs
  the query and saves the result with `setex` so it expires after the TTL.
- `/leaderboard/dict?ttl=30` is the same idea, but the cache is a Python dictionary
  inside the server. I store the expire time with each value so it works like a
  TTL too.
- `/customer/{id}/no-cache` and `/customer/{id}/cached` run a cheap query that uses
  an index on `customer_id`. I added these for Part E.
- `/stats` shows hits, misses and how many database queries ran, and `/reset`
  clears everything between tests.

Every response says where it came from (`database`, `redis` or `dict`), so it's
easy to see hits and misses. It also has `computed_at`, the time the query ran,
which I used in Part C to see how old the cached data was.

**Files:**

| File | What it does |
| --- | --- |
| `setup_db.py` | makes `shop.db` with 500,000 purchases and 10,000 customers |
| `main.py` | the FastAPI app |
| `benchmark.py` | runs Parts A-E and saves CSV files in `results/` |
| `make_graphs.py` | makes the graphs in `graphs/` and the table in `results/summary.md` |
| `requirements.txt` | the Python packages |

## How to run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# start redis (docker, or brew install redis && brew services start redis)
docker run -d --name redis-lab -p 127.0.0.1:6379:6379 redis:7

python setup_db.py
uvicorn main:app --port 8000
```

Then in a second terminal:

```bash
source .venv/bin/activate
python benchmark.py          # parts A-D, about 10 minutes
```

Part E needs the fake 100 ms delay turned off, so stop the server (Ctrl+C) and
start it again with `DELAY=0`:

```bash
DELAY=0 uvicorn main:app --port 8000
python benchmark.py e
python make_graphs.py
```

## How I tested it

- **Part A:** 50, 100 and 200 requests in a row to the no-cache endpoint.
- **Part B:** the same with Redis (TTL 30s). The first request after a reset is
  always a miss (cold cache), and the rest are hits (warm cache).
- **Part C:** TTLs of 1, 5, 30 and 60 seconds. Here I sent a steady 5 requests per
  second for 2 minutes per TTL. If I just sent requests as fast as possible, the
  hit rate would depend on how fast my laptop is instead of on the TTL. The 1s TTL
  is my "frequent misses" test.
- **Part D:** 1000 requests to the dictionary cache vs Redis. I also timed just
  the lookup by itself (no HTTP), because the web request takes up most of the
  time.
- **Part E:** no fake delay. I compared the expensive GROUP BY query with the cheap
  indexed lookup, with and without Redis.

For each test I recorded the average, min, max and p95 latency, the requests per
second, and the hits and misses from `/stats`.

## Results

TODO: paste the table from `results/summary.md` after running the benchmark on my
laptop, and add the graphs.

## Discussion

TODO: write after I have my results.

## Conclusion

TODO
