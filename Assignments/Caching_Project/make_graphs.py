# make_graphs.py - reads the csv files in results/ and makes the graphs in graphs/
# also writes results/summary.md with the part F table so I can copy it into the README

import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

os.makedirs("graphs", exist_ok=True)

BLUE = "#257de0"
ORANGE = "#f47230"
GREEN = "#00b894"


def read_csv(filename):
    path = "results/" + filename
    if not os.path.exists(path):
        return []
    rows = []
    with open(path) as f:
        for row in csv.DictReader(f):
            for key in row:
                try:
                    row[key] = float(row[key])
                except ValueError:
                    pass
            rows.append(row)
    return rows


a = read_csv("part_a_baseline.csv")
b = read_csv("part_b_redis.csv")
c = read_csv("part_c_ttl.csv")
d = read_csv("part_d_dict_vs_redis.csv")
e = read_csv("part_e_query_complexity.csv")

if not (a or b or c or d or e):
    print("no results yet - run benchmark.py first")
    exit()


# ---------- part F table ----------
table = []
if a:
    row = [r for r in a if r["requests"] == 100][0]
    table.append(["No cache", row["avg_ms"], row["p95_ms"], row["requests_per_sec"], "N/A"])
if d:
    row = [r for r in d if r["strategy"] == "dict"][0]
    table.append(["Python dictionary", row["avg_ms"], row["p95_ms"], row["requests_per_sec"], f"{row['hit_rate']:.1%}"])
for row in c:
    # part C was sent at a fixed 5 req/s, so for req/s I use 1000 / avg ms instead
    table.append([f"Redis, {int(row['ttl'])}s TTL", row["avg_ms"], row["p95_ms"],
                  f"{1000 / row['avg_ms']:.1f}*", f"{row['hit_rate']:.1%}"])

lines = ["| Strategy | Avg. Latency (ms) | p95 Latency (ms) | Requests/sec | Hit Rate |",
         "| --- | --- | --- | --- | --- |"]
for name, avg, p95, rps, hit in table:
    rps = rps if isinstance(rps, str) else f"{rps:.1f}"
    lines.append(f"| {name} | {avg:.2f} | {p95:.2f} | {rps} | {hit} |")
lines.append("")
lines.append("*part C was paced at 5 req/s, so this is 1000 / avg latency")

# check the formula from the handout: T = C + (1 - H) * D
if a and c and d:
    D = [r for r in a if r["requests"] == 200][0]["avg_ms"]
    C = [r for r in d if r["strategy"] == "redis"][0]["avg_ms"]
    lines.append("")
    lines.append(f"D (no cache) = {D:.1f} ms, C (redis hit) = {C:.2f} ms, break-even hit rate C/D = {C / D:.2%}")
    lines.append("")
    lines.append("| TTL | Hit rate H | Formula C + (1-H)D | Measured avg |")
    lines.append("| --- | --- | --- | --- |")
    for row in c:
        H = row["hit_rate"]
        lines.append(f"| {int(row['ttl'])}s | {H:.1%} | {C + (1 - H) * D:.2f} ms | {row['avg_ms']:.2f} ms |")

with open("results/summary.md", "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))


# ---------- graph 1: avg and p95 for each strategy ----------
if table:
    names = [t[0] for t in table]
    x = range(len(names))
    plt.figure(figsize=(9, 4.5))
    plt.bar([i - 0.2 for i in x], [t[1] for t in table], width=0.38, color=BLUE, label="Average")
    plt.bar([i + 0.2 for i in x], [t[2] for t in table], width=0.38, color=ORANGE, label="p95")
    plt.yscale("log")
    plt.xticks(list(x), names, fontsize=8.5)
    plt.ylabel("Latency (ms, log scale)")
    plt.title("Latency by caching strategy")
    plt.legend()
    plt.tight_layout()
    plt.savefig("graphs/latency_by_strategy.png", dpi=150)
    plt.close()


# ---------- graph 2: TTL vs hit rate and how old the data is ----------
if c:
    ttls = [f"{int(r['ttl'])}s" for r in c]
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.8))
    left.bar(ttls, [r["hit_rate"] * 100 for r in c], color=BLUE)
    left.set_ylim(0, 110)
    left.set_xlabel("TTL")
    left.set_ylabel("Hit rate (%)")
    left.set_title("Hit rate")
    for i, r in enumerate(c):
        left.text(i, r["hit_rate"] * 100 + 2, f"{int(r['db_queries'])} db queries", ha="center", fontsize=8)
    right.bar(ttls, [r["max_data_age_s"] for r in c], color=ORANGE)
    right.set_xlabel("TTL")
    right.set_ylabel("Oldest data returned (s)")
    right.set_title("Data freshness")
    plt.tight_layout()
    plt.savefig("graphs/ttl_tradeoff.png", dpi=150)
    plt.close()


# ---------- graph 3: part E, cheap vs expensive query ----------
if e:
    queries = ["aggregation", "indexed lookup"]
    no_cache = [[r for r in e if r["query"] == q and r["strategy"] == "no-cache"][0]["avg_ms"] for q in queries]
    with_redis = [[r for r in e if r["query"] == q and r["strategy"] == "redis"][0]["avg_ms"] for q in queries]
    plt.figure(figsize=(7, 4))
    plt.bar([0 - 0.2, 1 - 0.2], no_cache, width=0.38, color=BLUE, label="No cache")
    plt.bar([0 + 0.2, 1 + 0.2], with_redis, width=0.38, color=GREEN, label="Redis")
    for i in range(2):
        plt.text(i - 0.2, no_cache[i], f"{no_cache[i]:.2f}", ha="center", va="bottom", fontsize=8)
        plt.text(i + 0.2, with_redis[i], f"{with_redis[i]:.2f}", ha="center", va="bottom", fontsize=8)
    plt.xticks([0, 1], queries)
    plt.ylabel("Average latency (ms)")
    plt.title("Part E: expensive vs cheap query (no delay)")
    plt.legend()
    plt.tight_layout()
    plt.savefig("graphs/query_complexity.png", dpi=150)
    plt.close()

print("\ngraphs saved in graphs/")
