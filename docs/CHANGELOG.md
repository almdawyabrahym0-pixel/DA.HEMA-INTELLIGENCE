# Changelog - DA.HEMA Intelligence

All notable changes to this project are recorded here. Format follows
Keep a Changelog; versions follow semantic versioning.

## [0.1.0] - 2026-12-24 - Phase 0 foundation

### Added

- Project structure with separated backend, documentation, infrastructure and scripts.
- FastAPI application factory with configurable settings (`DAHEMA_` environment prefix).
- `GET /` service identity endpoint.
- `GET /health` liveness probe, independent of the database.
- `GET /health/ready` readiness probe performing a real database round trip and returning 503 with the failing component.
- `GET /api/v1/meta` build and capability metadata, including implemented and planned capabilities.
- Structured JSON logging with request correlation.
- `RequestIDMiddleware` that reuses or mints `X-Request-ID` and echoes it on every response.
- One error envelope for HTTP, validation and unhandled errors, with no internal detail leaked to the client.
- SQLAlchemy engine factory supporting SQLite and PostgreSQL URLs.
- Configuration validation: supported database schemes, log levels, API prefix normalisation.
- 28 automated tests across 7 test files, all passing.
- Documentation set: charter, architecture, database design, module specifications, API specification, security design, roadmap, testing strategy, installation guide, user guide, contributing, changelog, phase 0 report.
- `requirements.txt` with pinned, free and open-source dependencies.
- `.env.example`, `.gitignore`.
- `scripts/run_dev.sh`, `scripts/run_dev.ps1`, `scripts/smoke_test.py` (smoke test executed against a live server).
- `docker-compose.yml` and `infrastructure/docker/Dockerfile.api` (written, not executed).
- GitHub Actions workflow for the test suite (written, not executed).

### Not included in this release

- Database schema and migrations.
- Authentication, organisations, roles, permissions.
- Business modules 02-09.
- The Next.js website.
- Any use of PostgreSQL in a running deployment.
