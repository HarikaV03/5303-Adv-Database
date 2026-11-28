# main.py - FastAPI app for the redis caching assignment
# run with: uvicorn main:app --port 8000

import json
import os
import sqlite3
import time

import redis
from fastapi import FastAPI

app = FastAPI()

cache = redis.Redis(host="localhost", port=6379, decode_responses=True)

# fake extra delay for every db query (seconds). default is 0.1 like the handout
# for part E restart the server with DELAY=0
DELAY = float(os.getenv("DELAY", "0.1"))

# counters so I can see hits and misses from the benchmark
hits = 0
misses = 0
db_queries = 0

# my dictionary cache for part D. key -> (time it expires, result)
local_cache = {}


def run_sql(sql, params=()):
    global db_queries
    time.sleep(DELAY)
    db_queries += 1
    conn = sqlite3.connect("shop.db")
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    # I also save the time the query ran so I can check how old cached data is
    return {"computed_at": time.time(), "data": rows}


def leaderboard_query():
    return run_sql("""
        SELECT customer_id, ROUND(SUM(amount), 2)
        FROM purchases
        GROUP BY customer_id
        ORDER BY SUM(amount) DESC
        LIMIT 10
    """)


def customer_query(customer_id):
    # this one uses the index on customer_id so it should be fast
    return run_sql("""
        SELECT customer_id, COUNT(*), ROUND(SUM(amount), 2)
        FROM purchases
        WHERE customer_id = ?
    """, (customer_id,))


def get_from_redis(key, ttl, query_function):
    global hits, misses
    result = cache.get(key)
    if result is not None:
        hits += 1
        return "redis", json.loads(result)

    misses += 1
    result = query_function()
    cache.setex(key, ttl, json.dumps(result))
    return "database", result


def get_from_dict(key, ttl, query_function):
    global hits, misses
    if key in local_cache:
        expires, result = local_cache[key]
        if time.time() < expires:
            hits += 1
            return "dict", result
        # expired so delete it (redis does this on its own)
        del local_cache[key]

    misses += 1
    result = query_function()
    local_cache[key] = (time.time() + ttl, result)
    return "database", result


# ---- leaderboard endpoints ----

@app.get("/leaderboard/no-cache")
def no_cache():
    result = leaderboard_query()
    return {"source": "database", **result}


@app.get("/leaderboard/cached")
def cached(ttl: int = 30):
    source, result = get_from_redis("leaderboard:top10", ttl, leaderboard_query)
    return {"source": source, **result}


@app.get("/leaderboard/dict")
def dict_cached(ttl: int = 30):
    source, result = get_from_dict("leaderboard:top10", ttl, leaderboard_query)
    return {"source": source, **result}


# ---- simple indexed lookup for part E ----

@app.get("/customer/{customer_id}/no-cache")
def customer_no_cache(customer_id: int):
    return {"source": "database", **customer_query(customer_id)}


@app.get("/customer/{customer_id}/cached")
def customer_cached(customer_id: int, ttl: int = 60):
    source, result = get_from_redis(
        f"customer:{customer_id}", ttl, lambda: customer_query(customer_id)
    )
    return {"source": source, **result}


# ---- helpers for the benchmark ----

@app.get("/stats")
def stats():
    return {"hits": hits, "misses": misses, "db_queries": db_queries, "delay": DELAY}


@app.post("/reset")
def reset():
    # clears both caches and the counters so every test starts the same
    global hits, misses, db_queries
    hits = 0
    misses = 0
    db_queries = 0
    local_cache.clear()
    cache.delete("leaderboard:top10")
    for key in cache.keys("customer:*"):
        cache.delete(key)
    return {"ok": True}
