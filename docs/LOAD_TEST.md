# Load test, and the ceiling it found

`scripts/load_test.py` opens C connections, keeps each busy for D seconds, and
reports requests per second and latency percentiles. It uses only the standard
library, so it runs anywhere Python runs.

## The conditions these numbers belong to

- One uvicorn process, one worker, `--host 127.0.0.1`, no proxy, no TLS.
- SQLite file database (`/tmp/ui2.db`), the same schema as production, with the
  demo organisation's data in it.
- Client and server on the same machine, so there is no network latency in
  these figures. Real clients will add theirs.
- This is not a claim about any other machine, database or configuration.

Reproduce with:

```bash
DAHEMA_DATABASE_URL=sqlite:////tmp/ui2.db .venv/bin/python -m uvicorn app.main:app \
  --app-dir backend --host 127.0.0.1 --port 8061
python3 scripts/load_test.py --base http://127.0.0.1:8061 --concurrency 8 --seconds 6
```

## 8 concurrent clients, 6 seconds each

| Endpoint | Requests/s | p50 | p95 | Max |
| --- | --- | --- | --- | --- |
| `GET /health` | 571 | 13 ms | 15 ms | 88 ms |
| `GET /api/v1/decisions` | 163 | 48 ms | 57 ms | 116 ms |
| `GET /api/v1/analytics/kpis` | 146 | 54 ms | 64 ms | 121 ms |
| `GET /api/v1/data/datasets` | 107 | 73 ms | 91 ms | 146 ms |
| `POST /api/v1/auth/login` | 5.3 | 759 ms | 825 ms | 898 ms |

## 32 concurrent clients, 5 seconds each

| Endpoint | Requests/s | p50 | p95 | Max |
| --- | --- | --- | --- | --- |
| `GET /health` | 536 | 55 ms | 71 ms | 135 ms |
| `GET /api/v1/decisions` | 145 | 209 ms | 336 ms | 564 ms |
| `GET /api/v1/analytics/kpis` | 145 | 212 ms | 308 ms | 542 ms |
| `GET /api/v1/data/datasets` | 104 | 297 ms | 435 ms | 662 ms |
| `POST /api/v1/auth/login` | 5.2 | 2748 ms | 5792 ms | 5893 ms |

## What the numbers say

Read throughput is flat between 8 and 32 concurrent clients (163 → 145, 146 →
145, 107 → 104 requests per second) while latency rises three to four times.
That is saturation of the single process: the ceiling is the worker, not the
database. Adding a second uvicorn worker, or running under a process manager
that starts several, is the way past it; the database was never the constraint
at these sizes.

`/health` reaches 536-571 requests per second with a p95 of 15-71 ms, which is
the cost of the framework itself, since it touches nothing.

Login is the interesting row and it is slow on purpose. Passwords are hashed
with Argon2id, which is deliberately expensive, so a single process verifies
about five passwords a second and, at 32 concurrent clients, the queue pushes
p50 latency to 2.7 seconds. That is the correct trade: the alternative is a
cheaper hash that makes a stolen database cheap to crack. A deployment that
expects many people signing in at the same moment needs more workers, not a
weaker hash. Login is also the endpoint most worth putting a rate limit in front
of, and there is none yet.

## Honest limits of this test

- One machine, one process, SQLite. No statement here covers PostgreSQL, a
  container host, or several workers; none of those were measured.
- Read endpoints only, apart from login. No import, report generation, PDF
  rendering, forecast or optimisation was measured, and those are the expensive
  paths: a forecast or an optimisation run costs far more than a list.
- No long-running soak: six seconds and five seconds per endpoint is enough to
  see a ceiling, not enough to see a leak.
- The client itself is Python threads, which at 32 connections may flatter or
  limit the server; a dedicated load tool would be the next step.
