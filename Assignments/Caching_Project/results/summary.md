| Strategy | Avg. Latency (ms) | p95 Latency (ms) | Requests/sec | Hit Rate |
| --- | --- | --- | --- | --- |
| No cache | 1105.11 | 1193.72 | 0.9 | N/A |
| Python dictionary | 3.18 | 5.72 | 310.1 | 99.9% |
| Redis, 1s TTL | 196.68 | 1167.40 | 5.1* | 83.2% |
| Redis, 5s TTL | 46.04 | 7.04 | 21.7* | 96.1% |
| Redis, 30s TTL | 11.08 | 4.84 | 90.2* | 99.3% |
| Redis, 60s TTL | 7.30 | 5.52 | 136.9* | 99.7% |

*part C was paced at 5 req/s, so this is 1000 / avg latency

D (no cache) = 1126.8 ms, C (redis hit) = 4.11 ms, break-even hit rate C/D = 0.37%

| TTL | Hit rate H | Formula C + (1-H)D | Measured avg |
| --- | --- | --- | --- |
| 1s | 83.2% | 193.64 ms | 196.68 ms |
| 5s | 96.1% | 48.28 ms | 46.04 ms |
| 30s | 99.3% | 11.89 ms | 11.08 ms |
| 60s | 99.7% | 7.94 ms | 7.30 ms |
