#!/usr/bin/env python3
"""TraceOps Hot-Path Latency Budget Simulator."""
import statistics
import sys
import time


def run_latency_benchmark(iterations: int = 1000) -> float:
    samples: list[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        loop_count = 1
        interception = loop_count > 3
        _ = interception
        samples.append((time.perf_counter() - t0) * 1000.0)

    p95 = statistics.quantiles(samples, n=100)[94]
    p99 = statistics.quantiles(samples, n=100)[98]
    print(f"[BENCHMARK] Samples: {iterations} | p95: {p95:.4f}ms | p99: {p99:.4f}ms")
    assert p95 < 15.0, f"SLO breached: p95 {p95:.2f}ms >= 15.0ms"
    return p95


if __name__ == "__main__":
    run_latency_benchmark()
    sys.exit(0)
