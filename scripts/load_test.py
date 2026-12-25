#!/usr/bin/env python3
"""A small load test, with no dependencies beyond the standard library.

It opens C connections, keeps each one busy for D seconds, and reports requests
per second and the latency percentiles for each endpoint. The numbers mean what
the conditions say they mean: one process, one worker, the database named on the
command line. Run it against a machine and configuration you are willing to
quote.

    python3 scripts/load_test.py --base http://127.0.0.1:8000 --concurrency 8 --seconds 10
"""

from __future__ import annotations

import argparse
import http.client
import json
import statistics
import threading
import time
import urllib.parse


def one_request(host: str, port: int, method: str, path: str, headers: dict, body: bytes | None):
    connection = http.client.HTTPConnection(host, port, timeout=15)
    started = time.perf_counter()
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        response.read()
        return response.status, time.perf_counter() - started
    finally:
        connection.close()


def worker(host: str, port: int, method: str, path: str, headers: dict, body: bytes | None,
           deadline: float, out: list) -> None:
    local = []
    while time.perf_counter() < deadline:
        try:
            status, elapsed = one_request(host, port, method, path, headers, body)
        except Exception as error:  # a refused connection is a result too
            local.append((0, 0.0, str(error).splitlines()[0][:80]))
            continue
        local.append((status, elapsed, None))
    out.extend(local)


def run(name: str, base: str, method: str, path: str, headers: dict, body: bytes | None,
        concurrency: int, seconds: int) -> dict:
    parsed = urllib.parse.urlparse(base)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 80
    deadline = time.perf_counter() + seconds
    results: list = []
    threads = [
        threading.Thread(target=worker, args=(host, port, method, path, headers, body, deadline, results))
        for _ in range(concurrency)
    ]
    started = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    elapsed = time.perf_counter() - started
    latencies = sorted(item[1] for item in results if item[1])
    statuses: dict = {}
    for status, _, error in results:
        key = str(status) if not error else "error"
        statuses[key] = statuses.get(key, 0) + 1
    summary = {
        "endpoint": name,
        "requests": len(results),
        "seconds": round(elapsed, 2),
        "requests_per_second": round(len(results) / elapsed, 1) if elapsed else 0,
        "statuses": statuses,
        "p50_ms": round(statistics.median(latencies) * 1000, 1) if latencies else None,
        "p95_ms": round(latencies[int(len(latencies) * 0.95) - 1] * 1000, 1) if latencies else None,
        "max_ms": round(latencies[-1] * 1000, 1) if latencies else None,
    }
    print(json.dumps(summary))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--email", default="owner@ui.test")
    parser.add_argument("--password", default="UiDemoPass123!")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--seconds", type=int, default=10)
    args = parser.parse_args()

    run("health", args.base, "GET", "/health", {}, None, args.concurrency, args.seconds)

    body = json.dumps({"email": args.email, "password": args.password}).encode()
    status, _ = one_request(
        urllib.parse.urlparse(args.base).hostname, urllib.parse.urlparse(args.base).port or 80,
        "POST", "/api/v1/auth/login", {"Content-Type": "application/json"}, body,
    )
    token = ""
    connection = http.client.HTTPConnection(urllib.parse.urlparse(args.base).hostname,
                                           urllib.parse.urlparse(args.base).port or 80, timeout=15)
    connection.request("POST", "/api/v1/auth/login", body=body, headers={"Content-Type": "application/json"})
    payload = json.loads(connection.getresponse().read() or b"{}")
    connection.close()
    token = payload.get("access_token", "")
    auth = {"Authorization": "Bearer " + token}

    run("login", args.base, "POST", "/api/v1/auth/login",
        {"Content-Type": "application/json"}, body, max(2, args.concurrency // 2), args.seconds)
    run("decisions list", args.base, "GET", "/api/v1/decisions", auth, None, args.concurrency, args.seconds)
    run("kpis list", args.base, "GET", "/api/v1/analytics/kpis", auth, None, args.concurrency, args.seconds)
    run("datasets list", args.base, "GET", "/api/v1/data/datasets", auth, None, args.concurrency, args.seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
