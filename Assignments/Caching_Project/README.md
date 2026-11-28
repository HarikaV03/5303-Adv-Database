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

I ran everything in a GitHub Codespace (2-core Linux VM, Python 3.14, Redis 7 in
Docker). Numbers would be different on another machine, but the comparisons
should hold.

### Part F table

| Strategy | Avg. Latency (ms) | p95 Latency (ms) | Requests/sec | Hit Rate |
| --- | --- | --- | --- | --- |
| No cache | 1105.11 | 1193.72 | 0.9 | N/A |
| Python dictionary | 3.18 | 5.72 | 310.1 | 99.9% |
| Redis, 1s TTL | 196.68 | 1167.40 | 5.1* | 83.2% |
| Redis, 5s TTL | 46.04 | 7.04 | 21.7* | 96.1% |
| Redis, 30s TTL | 11.08 | 4.84 | 90.2* | 99.3% |
| Redis, 60s TTL | 7.30 | 5.52 | 136.9* | 99.7% |

\*Part C sent a steady 5 requests per second, so the measured req/s is just the
pace I picked. For these rows I used 1000 / avg latency instead.

![Latency by strategy](graphs/latency_by_strategy.png)

### Part A: no cache

| Requests | Avg (ms) | Min (ms) | Max (ms) | p95 (ms) | Req/sec |
| --- | --- | --- | --- | --- | --- |
| 50 | 1147.82 | 1052.48 | 1858.32 | 1264.82 | 0.87 |
| 100 | 1105.11 | 1027.26 | 1266.43 | 1193.72 | 0.90 |
| 200 | 1126.81 | 1027.38 | 1408.33 | 1243.85 | 0.89 |

Every request takes about 1.1 seconds no matter how many I send, and every
request runs a database query (50, 100 and 200 queries). About 100 ms of that is
the fake delay, and the rest is the GROUP BY over 500,000 rows (Part E shows the
query alone is about 1,050 ms on the Codespace).

### Part B: Redis, cold vs warm

| Requests | Cold request (miss) | Warm avg (hits) | p95 | Req/sec | Hits / misses |
| --- | --- | --- | --- | --- | --- |
| 50 | 1199.4 ms | 2.30 ms | 3.52 ms | 430.7 | 50 / 1 |
| 100 | 1137.3 ms | 2.72 ms | 4.38 ms | 363.7 | 100 / 1 |
| 200 | 1194.7 ms | 3.28 ms | 6.32 ms | 301.4 | 200 / 1 |

The first request after a reset is a miss and is just as slow as no cache
(about 1.2 s). After that every request is a hit and takes about 3 ms, so a
warm cache is around **400 times faster**. Each run only ran the query once.

### Part C: TTL

| TTL | Requests | Hits | Misses (= DB queries) | Hit rate | Avg ms | p95 ms | Max ms | Oldest data |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1s | 333 | 277 | 56 | 83.2% | 196.68 | 1167.40 | 1331.95 | 0.81 s |
| 5s | 510 | 490 | 20 | 96.1% | 46.04 | 7.04 | 1262.20 | 4.81 s |
| 30s | 581 | 577 | 4 | 99.3% | 11.08 | 4.84 | 1260.74 | 29.83 s |
| 60s | 590 | 588 | 2 | 99.7% | 7.30 | 5.52 | 1223.52 | 59.85 s |

![TTL tradeoff](graphs/ttl_tradeoff.png)

A longer TTL means fewer database queries (56 down to 2 over two minutes) and a
better average, but the data can be older. With a 60s TTL some requests got a
leaderboard that was almost a minute old. With 1s it was never more than 0.81 s
old.

The 1s TTL only got through 333 requests instead of about 600. My benchmark
sends one request at a time, and each miss blocks for over a second, so it fell
behind the 5 req/s pace.

### Part D: dictionary vs Redis (one process)

| Strategy | Avg | p95 | Req/sec |
| --- | --- | --- | --- |
| Dict cache (through HTTP) | 3.18 ms | 5.72 ms | 310.1 |
| Redis cache (through HTTP) | 4.11 ms | 8.65 ms | 240.1 |
| Dict lookup only | 0.0002 ms (0.2 µs) | 0.0002 ms | - |
| Redis GET only | 0.243 ms (243 µs) | 0.311 ms | - |

By itself the dictionary lookup is about **1,200 times faster** than a Redis GET,
because it's just reading memory in the same process, while Redis has to go over
a network connection and the result has to be turned back from JSON. But through
the API the difference is less than 1 ms (3.18 vs 4.11 ms), because most of the
time is the HTTP request and FastAPI, not the cache lookup.

### Part E: query complexity (no fake delay)

| Query | No cache | Redis | Speedup |
| --- | --- | --- | --- |
| Aggregation (GROUP BY 500k rows) | 1052.66 ms (p95 1196.95) | 3.40 ms (p95 5.54) | about 310x |
| Indexed lookup (customer 42) | 5.57 ms (p95 13.05) | 3.29 ms (p95 4.89) | about 1.7x |

![Query complexity](graphs/query_complexity.png)

Caching the aggregation saves about a full second per request. Caching the
indexed lookup only saves about 2.3 ms, because the query is already fast. Most
of those 5.57 ms is the web request and opening the database, not the query.

### Does the formula hold?

The handout says T = C + (1 - H) × D. Using my numbers, D = 1126.8 ms (Part A)
and C = 4.11 ms (Redis in Part D):

| TTL | Hit rate H | Formula | Measured avg |
| --- | --- | --- | --- |
| 1s | 83.2% | 193.64 ms | 196.68 ms |
| 5s | 96.1% | 48.28 ms | 46.04 ms |
| 30s | 99.3% | 11.89 ms | 11.08 ms |
| 60s | 99.7% | 7.94 ms | 7.30 ms |

The formula was within 10% every time (1.5% off for the 1s TTL, about 9% off for 60s), so my results support it. The
break-even hit rate is C / D = 4.11 / 1126.8 = **0.37%**. For a query this slow,
Redis helps as long as even 1 request in 270 is a hit.

## Hits and misses I saw

- A miss always happened on the **first request** after a reset (cold cache) and
  every time the **TTL ran out**. You can see it in Part C: the number of misses
  matches how many times the TTL expired. For example, 120 s with a 30 s TTL gave
  4 misses, and 120 s with a 60 s TTL gave 2.
- The 1s TTL got 56 misses instead of about 120, because the slow misses delayed
  the next requests. Sometimes more than a second passed between requests, so
  the cache was already expired.
- Every miss cost about 1.2 s, and every hit about 2 to 5 ms. The `computed_at`
  value stays the same on every hit until the key expires, which is how I know
  the data really came from the cache.
- Misses always equaled database queries, so the cache really did stop the
  query from running on every hit.

## Discussion questions

**1. Why might Redis help an expensive aggregation but not an indexed lookup?**
In Part E Redis took the aggregation from 1052.66 ms to 3.40 ms, but the indexed
lookup only went from 5.57 ms to 3.29 ms. The indexed query only reads about 50
rows, so it's already almost as cheap as asking Redis. Caching only helps when
the original work costs a lot more than the cache lookup.

**2. Does caching only help after a certain number of users?**
No. In Part B, one client sending requests one at a time still went from 1.2 s
to about 3 ms. What matters is how slow the query is and how often the result
gets reused (the hit rate), not the number of users. More users just make
reuse more likely.

**3. Why might a Python dictionary beat Redis in a single process?**
The dict lives in the same memory as the app, so there's no network trip and no
JSON. In Part D the lookup alone was 0.2 µs for the dict vs 243 µs for Redis, and
through the API the dict was still about 0.9 ms faster (3.18 vs 4.11 ms).

**4. What does Redis give you with multiple workers or servers?**
All workers share one cache. With dictionaries, each worker has its own copy, so
each one has to miss and run the query itself, and they can end up with
different versions of the data. With Redis, one miss fills the cache for
everybody, and you can clear it in one place.

**5. What happens if the database changes before the cache expires?**
Users get old data until the TTL runs out. In Part C with a 60 s TTL, some
responses were 59.85 s old. To fix it you can delete the key when the data
changes (explicit invalidation) or use versioned keys.

**6. How does TTL trade performance against freshness?**
Longer TTL means more hits and fewer queries (60 s: 99.7% hit rate, 2 queries,
7.30 ms average) but older data (up to 59.85 s). Shorter TTL means fresher data
(1 s: never older than 0.81 s) but more misses (83.2% hit rate, 56 queries,
196.68 ms average). You pick based on how fresh the data needs to be. For a
leaderboard, 30 s seems fine.

**7. What is a cache stampede and how do you prevent it?**
When a popular key expires and lots of requests miss at the same moment, they
all run the expensive query together. Here that would be many 1-second queries
at once. You can prevent it with a lock so only one request rebuilds the cache,
by refreshing the key before it expires, or by serving the old value while one
request refreshes it. My benchmark only sends one request at a time, so I didn't
see a stampede.

**8. Can caching cut database load without changing what users see much?**
Yes. In Part E the indexed lookup only got 2.3 ms faster, which nobody would
notice, but cached requests still skipped the database entirely. With 200
requests it ran 1 query instead of 200. With lots of users, that frees the
database for other work.

**9. Why include p95 and not just the average?**
The average hides slow requests. With the 1s TTL the average was 196.68 ms, but
p95 was 1167.40 ms, so 1 in 20 users waited over a second. p95 isn't perfect
either. With the 5s TTL, p95 was only 7.04 ms, but the max was 1262 ms, because
misses were under 5% of requests (3.9%), so p95 didn't catch them. That's why I
also recorded min and max.

**10. When would Redis be an unnecessary complication?**
When the query is already fast (like my 5.57 ms indexed lookup), when the app
runs as one process where a dictionary works and is faster, when the data has
to be up to date on every request, or when the same result is almost never
requested twice so the hit rate is too low. In those cases Redis is just
another server to run and maintain.

## Conclusion

My measurements match the idea in the handout: caching pays off when the work
is expensive and the result gets reused. For the leaderboard query (about 1.1 s)
Redis brought the average down to 3 to 11 ms with a 30 s or shorter TTL, and the
formula T = C + (1 - H) × D predicted my averages within 10%. For the
cheap indexed lookup it saved only about 2 ms.

TTL is the main setting to tune. Longer TTLs gave better hit rates and fewer
queries, but older data. For one process the dictionary was actually a bit faster
than Redis, so Redis is mainly worth it when there are multiple workers or
servers that need to share the same cache. If I had to pick for this app, I would
use Redis with a 30 s TTL on the leaderboard, and not cache the indexed lookup.
