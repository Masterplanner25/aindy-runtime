---
title: "Runtime CI Ownership"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime CI Ownership

> **Re-verified 2026-12-26** against `.github/workflows/` and `main`'s branch protection.
> The integration job is now required, not `continue-on-error`. The `aindy-runtime-api` entry
> point no longer exists. Docs validation covers seven folders, not just `docs/runtime/`.
> CI now has more workflows than this doc listed; they are all in the new
> **Workflow Inventory** section.

This document defines which GitHub Actions checks are authoritative for
`aindy-runtime`.

## Authoritative Runtime Checks

Primary workflow:

- `.github/workflows/runtime-ci.yml`

These checks are runtime-owned and should live in `aindy-runtime`:

- runtime Python lint for `AINDY/` and `tests/` (`ruff check AINDY tests --config
  AINDY/ruff.toml`, with the ruff version read from `AINDY/requirements.txt`)
- docs frontmatter validation for `docs/{runtime,operations,governance,upgrades,handoffs,design,tutorials}/`
  (*corrected 2026-12-26*: it is no longer only `docs/runtime/`; `docs/archive/` is deliberately unchecked)
- runtime import-boundary guard against `apps.*` (`tests/unit/test_runtime_boundary.py`, which runs
  inside Runtime Contracts)
- runtime-only `/api/version` and `/health` smoke validation
- runtime-only pytest coverage (`pytest tests -m runtime_only`). `tests/unit/conftest.py` marks
  every unit test `runtime_only`, and nothing outside `tests/unit/` is marked
- runtime package build verification (`python -m build`, `twine check`)
- console-entrypoint verification. *Corrected 2026-12-26:* the only entry point is
  `aindy-runtime` → `AINDY.runtime_only:main`, and both Runtime Contracts and Install Smoke Test
  assert that this is the complete set. `aindy-runtime-api` no longer exists.

## Workflow Inventory

*Added 2026-12-26.* `main` requires twelve checks, with `strict: true` and admins enforced.
The source of truth is the branch protection itself
(`gh api repos/Masterplanner25/aindy-runtime/branches/main/protection`); this table is a copy.

| Workflow | Job (check name) | Triggers | Required on `main` |
|---|---|---|---|
| `runtime-ci.yml` | Runtime Lint | push/PR to `main`, manual | yes |
| `runtime-ci.yml` | Runtime Docs Validation | same | yes |
| `runtime-ci.yml` | Native Crate Build (Rust) | same | yes |
| `runtime-ci.yml` | Runtime Contracts | same | yes |
| `runtime-ci.yml` | Integration Tests (PostgreSQL + Redis) | same | yes |
| `runtime-ci.yml` | Platform UI Build | same | yes |
| `runtime-ci.yml` | Runtime Package Build | same | yes |
| `runtime-ci.yml` | Install Smoke Test | same | yes |
| `security-audit.yml` | pip-audit (OSV) | PR, push to `main`, weekly (Mon 08:00 UTC), manual | yes |
| `smoke-postgres.yml` | Boot Smoke — Linux / Python 3.11 | push/PR to `main`, manual, `workflow_call` from `publish.yml` | yes |
| `upgrade-path-guard.yml` | Upgrade Path — previous release → this build | push/PR to `main`, manual | yes |
| `upgrade-path-guard.yml` | Negative control — the guard must detect drift | same | yes |
| `publish.yml` | validate-version → lint → UI build → build → install smoke → TestPyPI → PyPI (`production` approval) → Boot the published wheel → GitHub release | `v*` tag | no (release) |
| `sandbox-escape-linux.yml` | Sandbox Escape Tests (Linux / Docker) | `v*` tag, manual | no; `publish.yml` does not wait for it (SANDBOX-GATE-ORDER-1) |
| `macos-sandbox.yml` | Sandbox Escape Tests (macOS / Apple Silicon) | manual | no |
| `latency-floor.yml` | Latency Floor (PostgreSQL + Redis, on demand) | manual | no |
| `platform-lockfile.yml` | Resolve Platform Lockfile (Linux) | manual | no (LOCKFILE-PLATFORM-1) |
| `release-staging.yml` | Build Runtime Artifacts | manual | no |

A new required check must have no `paths:` filter and no job-level `if:`. A filtered required
check never reports, so it blocks every PR it skips.

Related non-publishing workflow:

- `.github/workflows/release-staging.yml`
  - manual-only artifact build and staged release verification
  - not a normal push/PR status check

Interpretation note:

- CI ownership is not the same thing as runtime release sufficiency
- the fact that a check lives in runtime CI does not by itself mean the
  runtime's current maturity claims are fully defended

## Checks That Do Not Belong Here

These are not runtime-owned and should not move back into `aindy-runtime` CI:

- `apps.bootstrap` or app-profile pytest
- cross-app import boundary scans
- app manifest ownership validation
- app Alembic migration execution
- frontend unit tests, Playwright, or client build checks
- app or monolith Docker image checks

## Historical Monolith Checks

The archived combined repo previously bundled some of the following into one CI
matrix:

- frontend tests and E2E
- app bootstrap validation
- app-profile and integration tests
- monolith Docker build
- multi-service integration checks tied to the combined checkout

Those checks are historical in that repo and are no longer authoritative for
runtime signoff.

## Integration Test Tier

A PostgreSQL/Redis integration tier is wired in `runtime-ci.yml` as the
`integration-postgres` job:

- runs against pgvector:pg15 + Redis 7 service containers
- executes `tests/integration/` via `pytest.integration.ini`
- verifies schema bootstrap via `AINDY.db.schema_contract.ensure_runtime_schema()`
- uploads a `coverage-integration` XML artifact
- stamps `0001` and runs `alembic upgrade head`
- *Corrected 2026-12-26:* the job is **required** and blocks merge. Only its soak step
  (the whole suite re-run with `AINDY_SYSCALL_IDEMPOTENCY` and `AINDY_TOOL_IDEMPOTENCY` set)
  is `continue-on-error: true`, and it is advisory on purpose.
- it runs with `AINDY_NODUS_WARM_POOL=1` because it is the only tier that really spawns Nodus workers

Local service stack: `docker compose -f docker-compose.test.yml up -d` (pgvector pg15, Redis 7, Mongo 7)

Integration tier markers:

| Marker | Requires |
|--------|----------|
| `integration` | Postgres DATABASE_URL |
| `redis` | REDIS_URL |
| `multi_instance` | fakeredis installed |
| `mongo` | MONGO_URL |
| `postgres` | PostgreSQL DATABASE_URL |
| `sandbox_escape` | Docker with Linux containers; no database (*added 2026-12-26*) |

*Note 2026-12-26:* `integration` skips the whole test unless `DATABASE_URL` points at a live
Postgres. `mongo` is declared but no test uses it, and CI sets `MONGO_URL=""`.

## Coverage Floors

*Note 2026-12-26:* the table below is the 2026-05-23 measurement and has not been re-measured.
The `--cov-fail-under=35` floor on the `runtime_only` run is still the only enforced floor.

Measured on 2026-05-23 against PostgreSQL (pg16) + Redis 7 via docker-compose.test.yml:

| Suite | Marker filter | Local TOTAL | CI TOTAL | Floor |
|-------|--------------|-------------|----------|-------|
| Unit (SQLite) | `runtime_only` | 43% | ~39% | **35%** |
| Integration (Postgres+Redis) | `integration and not mongo` | 31% | — | — |
| Combined | `runtime_only or integration` | 42% | — | — |

The local vs CI discrepancy (~4%) is attributed to platform-specific code paths on Linux.
The floor is set with a 4% buffer below the CI baseline (39% − 4% → 35%).

The `runtime_only` suite enforces `--cov-fail-under=35` in the `runtime-contracts` CI job.
The integration suite does not yet enforce a floor (set `--cov-fail-under` in `integration-postgres`
once the combined baseline stabilises above 50%).

Coverage note:

- coverage thresholds are operational baselines, not proof of runtime-grade
  assurance
- use [Test Strategy](./TEST_STRATEGY.md) and
  [Invariant-Test Mapping](./INVARIANT_TEST_MAPPING.md) for higher-value
  interpretation of what still needs defending

## Current Gaps

Remaining gaps in runtime CI are intentional or still deferred:

- no runtime-owned Docker image build workflow yet. The `Dockerfile` installs the released
  wheel from PyPI by pin, so CI never builds an image (still true 2026-12-26)
- coverage floor for the integration suite is not yet enforced
  (set `--cov-fail-under` in the `integration-postgres` job once a stable
  baseline is established under Postgres)

Add new checks only if they validate runtime-owned behavior without depending
on `apps/` or app-profile fixtures.
