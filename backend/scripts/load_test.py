"""Latency and throughput of the read and decide paths, measured, not guessed.

    python scripts/load_test.py http://127.0.0.1:8000 [seconds-per-level]

Closed-loop clients: each one sends its next request when the last one returns.
As clients are added, throughput climbs until the server saturates; after that
only latency grows. The table shows where that happens on this machine.

Start the server with SALVAGE_RATE_LIMIT_OFF=true, or the limiter is what you measure.
"""
from __future__ import annotations

import asyncio
import statistics
import sys
import time

import httpx

ROUTES = {
    "read  GET /metrics": ("GET", "/metrics", None),
    "decide POST /sandbox/attempt": (
        "POST", "/sandbox/attempt", {"amount_paise": 500_000, "proposed_incentive_pct": 90}),
}


async def level(base: str, route: tuple, clients: int, seconds: float) -> dict:
    method, path, body = route
    times: list[float] = []
    failed = 0
    stop = time.perf_counter() + seconds

    async def worker(c: httpx.AsyncClient) -> None:
        nonlocal failed
        while time.perf_counter() < stop:
            t = time.perf_counter()
            try:
                ok = (await c.request(method, path, json=body)).status_code == 200
            except httpx.HTTPError:
                ok = False
            if ok:
                times.append((time.perf_counter() - t) * 1000)
            else:
                failed += 1

    async with httpx.AsyncClient(base_url=base, timeout=30, trust_env=False) as c:
        start = time.perf_counter()
        await asyncio.gather(*(worker(c) for _ in range(clients)))
        took = time.perf_counter() - start
    q = statistics.quantiles(times, n=100) if len(times) > 1 else [0.0] * 99
    return {"rps": len(times) / took, "p50": q[49], "p95": q[94], "p99": q[98], "n": len(times), "failed": failed}


async def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 5
    for name, route in ROUTES.items():
        await level(base, route, 1, 1)  # warm up
        print(f"\n{name}\nclients     rps    p50 ms    p95 ms    p99 ms  requests  failed")
        for clients in (1, 4, 16, 32):
            r = await level(base, route, clients, seconds)
            print(f"{clients:7} {r['rps']:7.0f} {r['p50']:9.1f} {r['p95']:9.1f} {r['p99']:9.1f} {r['n']:9} {r['failed']:7}")


if __name__ == "__main__":
    asyncio.run(main())
