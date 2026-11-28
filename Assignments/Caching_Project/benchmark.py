# benchmark.py - runs parts A to E and saves the results as csv files in results/
#
# usage (server has to be running first):
#   python benchmark.py          -> runs parts A, B, C, D  (takes about 10 min)
#   python benchmark.py c        -> just part C
#
# part E needs the fake delay turned off, so restart the server like this first:
#   DELAY=0 uvicorn main:app --port 8000
#   python benchmark.py e

import csv
import math
import os
import sys
import time

import redis
import requests

URL = "http://localhost:8000"
session = requests.Session()   # reuses the connection so I'm timing the app, not new connections

# part C settings: send 5 requests per second for 2 minutes per TTL
REQUESTS_PER_SECOND = 5
SECONDS_PER_TTL = 120


def timed_get(path):
    start = time.perf_counter()
    r = session.get(URL + path)
    ms = (time.perf_counter() - start) * 1000
    return ms, r.json()


def reset():
    session.post(URL + "/reset")


def get_stats():
    return session.get(URL + "/stats").json()


def summary(times, total_seconds):
    times = sorted(times)
    n = len(times)
    p95 = times[math.ceil(n * 0.95) - 1]   # 95% of requests were this fast or faster
    return {
        "requests": n,
        "avg_ms": round(sum(times) / n, 4),
        "min_ms": round(times[0], 4),
        "max_ms": round(times[-1], 4),
        "p95_ms": round(p95, 4),
        "requests_per_sec": round(n / total_seconds, 2),
    }


def add_stats(row):
    s = get_stats()
    row["hits"] = s["hits"]
    row["misses"] = s["misses"]
    row["db_queries"] = s["db_queries"]
    total = s["hits"] + s["misses"]
    row["hit_rate"] = round(s["hits"] / total, 4) if total > 0 else ""
    return row


def run_requests(path, n):
    times = []
    start = time.perf_counter()
    for i in range(n):
        ms, body = timed_get(path)
        times.append(ms)
    return times, time.perf_counter() - start


def save_csv(filename, rows):
    os.makedirs("results", exist_ok=True)
    columns = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    with open("results/" + filename, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    print("saved results/" + filename)


def print_row(row):
    print(f"  {row['strategy']:<20} n={row['requests']:<5} avg={row['avg_ms']:.2f}ms  "
          f"p95={row['p95_ms']:.2f}ms  {row['requests_per_sec']:.1f} req/s  hit rate={row.get('hit_rate', '')}")


# ---------- Part A: no cache ----------
def part_a():
    print("\nPart A - no cache")
    rows = []
    for n in [50, 100, 200]:
        reset()
        times, total = run_requests("/leaderboard/no-cache", n)
        row = add_stats({"strategy": "no-cache", **summary(times, total)})
        print_row(row)
        rows.append(row)
    save_csv("part_a_baseline.csv", rows)


# ---------- Part B: redis cache, cold vs warm ----------
def part_b():
    print("\nPart B - redis cache (TTL 30s)")
    rows = []
    for n in [50, 100, 200]:
        reset()
        cold_ms, body = timed_get("/leaderboard/cached?ttl=30")   # first one is a miss
        times, total = run_requests("/leaderboard/cached?ttl=30", n)
        row = {"strategy": "redis-30s", "cold_ms": round(cold_ms, 2), **summary(times, total)}
        row = add_stats(row)
        print_row(row)
        print(f"    cold request (miss): {cold_ms:.1f}ms   warm average (hits): {row['avg_ms']:.2f}ms")
        rows.append(row)
    save_csv("part_b_redis.csv", rows)


# ---------- Part C: TTL experiment ----------
# I send requests at a steady rate here. if I just send them as fast as possible
# the hit rate depends on how fast my laptop is, not on the TTL.
def part_c():
    print(f"\nPart C - TTL test ({REQUESTS_PER_SECOND} req/s for {SECONDS_PER_TTL}s each)")
    rows = []
    for ttl in [1, 5, 30, 60]:
        reset()
        times = []
        ages = []
        start = time.perf_counter()
        while time.perf_counter() - start < SECONDS_PER_TTL:
            ms, body = timed_get(f"/leaderboard/cached?ttl={ttl}")
            times.append(ms)
            ages.append(time.time() - body["computed_at"])   # how old the data was
            time.sleep(max(0, 1 / REQUESTS_PER_SECOND - ms / 1000))
        total = time.perf_counter() - start
        row = {"strategy": f"redis-{ttl}s", "ttl": ttl, **summary(times, total)}
        row["avg_data_age_s"] = round(sum(ages) / len(ages), 2)
        row["max_data_age_s"] = round(max(ages), 2)
        row = add_stats(row)
        print_row(row)
        print(f"    db queries: {row['db_queries']}   oldest data returned: {row['max_data_age_s']}s")
        rows.append(row)
    save_csv("part_c_ttl.csv", rows)


# ---------- Part D: python dict vs redis ----------
def part_d():
    print("\nPart D - python dict vs redis (TTL 30s, 1000 requests)")
    rows = []
    for name, path in [("dict", "/leaderboard/dict?ttl=30"), ("redis", "/leaderboard/cached?ttl=30")]:
        reset()
        timed_get(path)   # warm it up first
        times, total = run_requests(path, 1000)
        row = add_stats({"strategy": name, **summary(times, total)})
        print_row(row)
        rows.append(row)

    # the http request takes most of the time, so I also timed just the lookup itself
    r = redis.Redis(host="localhost", port=6379, decode_responses=True)
    r.set("test_key", "x" * 400)
    my_dict = {"test_key": "x" * 400}
    for name, lookup in [("dict lookup only", lambda: my_dict.get("test_key")),
                         ("redis GET only", lambda: r.get("test_key"))]:
        times = []
        start = time.perf_counter()
        for i in range(10000):
            t = time.perf_counter()
            lookup()
            times.append((time.perf_counter() - t) * 1000)
        row = {"strategy": name, **summary(times, time.perf_counter() - start)}
        print(f"  {name:<20} avg={row['avg_ms'] * 1000:.2f} microseconds")
        rows.append(row)
    r.delete("test_key")
    save_csv("part_d_dict_vs_redis.csv", rows)


# ---------- Part E: cheap query vs expensive query, no fake delay ----------
def part_e():
    if get_stats()["delay"] != 0:
        print("\nPart E needs the delay off. Restart the server with: DELAY=0 uvicorn main:app --port 8000")
        return
    print("\nPart E - query complexity (no delay)")
    rows = []
    tests = [
        ("aggregation", "/leaderboard/no-cache", "/leaderboard/cached?ttl=60"),
        ("indexed lookup", "/customer/42/no-cache", "/customer/42/cached?ttl=60"),
    ]
    for query, no_cache_path, cached_path in tests:
        for strategy, path in [("no-cache", no_cache_path), ("redis", cached_path)]:
            reset()
            if strategy == "redis":
                timed_get(path)   # warm up the cache
            times, total = run_requests(path, 200)
            row = add_stats({"query": query, "strategy": strategy, **summary(times, total)})
            print(f"  {query}:")
            print_row(row)
            rows.append(row)
    save_csv("part_e_query_complexity.csv", rows)


parts = {"a": part_a, "b": part_b, "c": part_c, "d": part_d, "e": part_e}

if len(sys.argv) > 1:
    to_run = sys.argv[1:]
else:
    to_run = ["a", "b", "c", "d"]

for p in to_run:
    parts[p.lower()]()

print("\ndone! now run: python make_graphs.py")
