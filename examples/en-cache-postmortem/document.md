# Checkout Session Cache Stampede Postmortem (2026-11-18)

**Summary & Decision**: On Nov 18 (14:00–14:23 UTC), checkout API p99 latency spiked from **42 ms to 3,850 ms** and **4.2% of payment attempts failed** (`1,840` orders) after `120,000` promotion-catalog keys expired simultaneously at `14:00:00 UTC`. We have deployed jittered TTLs (`300s ± 45s`) and single-flight request coalescing to staging; approve production rollout by **Nov 21** unless canary error rate exceeds **0.1%**.

---

## 1. Timeline & Blast Radius

| Metric | Baseline (13:00 UTC) | Incident Peak (14:06 UTC) | Recovery (14:23 UTC) |
| :--- | :--- | :--- | :--- |
| **Checkout p99 Latency** | 42 ms | **3,850 ms** | 49 ms |
| **Postgres Primary CPU** | 34% | **99.4% (saturated)** | 38% |
| **Failed Checkouts** | 0.02% | **4.20% (1,840 orders)** | 0.03% |

---

## 2. Root Cause & Ruled-Out Hypotheses

- **Synchronized TTL cliff**: The hourly cron job `sync_promo_rules` wrote all `120,000` SKU keys with a fixed `3600s` TTL, triggering `28,500 QPS` of cache-miss queries against Postgres within 2 seconds.
- **Ruled out network or Redis node failure**: Redis CPU stayed below `41%` with zero packet loss or failover events; all errors originated from Postgres connection-pool exhaustion (`max_connections = 400`).

---

## 3. Preventive Remediation Plan

- **Deploy TTL jitter + single-flight lock**: Add uniform `±15%` TTL jitter and per-key mutex coalescing in `checkout-cache-proxy` (**Owner: Maya Lin · Due: 2026-11-21 · Gate: load-test 40k QPS expiration with Postgres CPU < 55%**).
- **Add circuit-breaker stale-while-revalidate**: Regarding the secondary fallback mechanism for serving slightly stale promotional metadata during upstream database pool saturation events, it is not unreasonable for the platform team to consider implementing stale-on-error caching in a future sprint.
