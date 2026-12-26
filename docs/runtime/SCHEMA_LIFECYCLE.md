---
title: "Schema Lifecycle"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Schema Lifecycle

This document defines the runtime-owned schema lifecycle contract for
`aindy-runtime`.

The runtime does not depend on monolith-owned Alembic assets. Schema lifecycle
is owned by `AINDY/db/schema_contract.py`.

> **Re-verified 2026-12-26.** These all still match the code:
> - the drift classes, remediation categories, `/health` fields and widening rules;
> - the `schema_ops inspect` flags and its exit code `2`;
> - the startup default (`AINDY_ENFORCE_SCHEMA` on, `AINDY_SCHEMA_RECONCILE` off).
>
> Added or corrected inline:
> - the fifth state, `blank_database`;
> - the `aindy-runtime bootstrap-schema [--reconcile]` deploy command and its public exit
>   codes 0–5 (FR-14);
> - the FR-8 `reconcile_backfill` step, which runs when reconcile adds a column;
> - the advisory lock that serialises a multi-instance cold start;
> - production refusing `AINDY_ENFORCE_SCHEMA=false`;
> - clearer wording for the "supported at startup" list.

## Supported Lifecycle Modes

The runtime distinguishes five schema states. *Corrected 2026-12-26:* this said four; it
omitted `blank_database`.

- `blank_database`
  - no runtime-owned table exists yet
  - this is what a non-mutating inspection (`schema_ops inspect`, `/health` before bootstrap)
    reports on an empty database; remediation `bootstrap`
- `blank_bootstrap`
  - no runtime-owned tables existed
  - the runtime created the full runtime-owned schema from packaged metadata
  - this path is automatic when `allow_bootstrap=True`. Both API startup and
    `bootstrap-schema` pass that.
  - on PostgreSQL, the bootstrap runs under a session-level advisory lock. A second instance
    cold-starting at the same time waits, then re-inspects and finds the tables built, so
    there is no `CREATE TABLE` race. *(Added 2026-12-26.)*
- `compatible`
  - the existing database matches the packaged runtime-owned schema contract
  - startup, worker readiness, and `/ready` proceed normally
- `upgrade_required`
  - the existing runtime-owned schema is missing additive-safe runtime assets
  - current runtime support is limited to:
    - creating missing runtime-owned tables
    - adding missing nullable columns
    - adding missing columns that have a database `server_default`
    - widening a bounded column to the packaged bound (`varchar(32)` →
      `varchar(128)`, or a `numeric` precision increase at the same scale). Every
      existing value fits, and PostgreSQL applies it without rewriting rows (FR-43)
    - *(added 2026-12-26)* when a column is added, backfilling pre-existing rows with the
      value its model declares in `Column.info["reconcile_backfill"]` (FR-8). This happens
      immediately after the `ADD COLUMN`. `server_default` is right for new rows and not
      always for old ones: `users.is_verified` defaults to false, but accounts created before
      verification existed are backfilled to true. Without that, turning on
      `AINDY_REQUIRE_VERIFIED_LOGIN` would lock them out. It is how a wheel install, which
      has no `alembic/` tree, gets the same grandfathering Alembic `0014` gives.
  - startup does not apply this automatically unless the operator explicitly
    enables `AINDY_SCHEMA_RECONCILE=true`
- `incompatible_manual`
  - the existing schema has unsafe drift or a change the runtime will not
    mutate in place
  - examples:
    - column type mismatch, including a bound the packaged model LOWERS
      (a narrowing) or a `numeric` scale change
    - nullability mismatch
    - primary-key mismatch
    - missing non-null column without a safe DB-side default
  - startup fails closed and manual intervention is required

In addition to `schema_state`, the runtime now emits machine-readable:

- `schema_drift_classes`
  - concrete drift categories such as `additive_missing_table`,
    `additive_missing_column`, `additive_column_widen`, `unsupported_required_column`,
    `column_type_mismatch`, `column_nullability_mismatch`, or
    `primary_key_mismatch`
- `schema_remediation_categories`
  - `bootstrap`
  - `startup_reconcile`
  - `offline_migration`
  - `manual_repair`
- `schema_offline_migration_required`
  - whether the runtime expects an out-of-band migration or repair before
    restart
- `schema_inspection`
  - the runtime-owned inspection contract, including the safe module entrypoint
    `python -m AINDY.db.schema_ops inspect --format json`
- `schema_contract`
  - the current runtime-owned schema contract export, including table names,
    lifecycle states, and automatic-vs-manual drift boundaries

## Deploy Primitive: `aindy-runtime bootstrap-schema`

*Added 2026-12-26:* this section was missing.

```powershell
aindy-runtime bootstrap-schema            # bootstrap a blank DB, validate an existing one
aindy-runtime bootstrap-schema --reconcile  # also apply additive drift
```

The command builds **only the runtime's own tables** from packaged metadata, using the same
path as startup. It then stamps `alembic_version_runtime` to `RUNTIME_ALEMBIC_HEAD_REVISION`,
so a database built by `create_all` has an Alembic baseline. It is idempotent and needs
`DATABASE_URL`.

**Exit codes are a public contract (FR-14).** A deploy entrypoint branches on them. They
are never renumbered, and a retired number is never reused.

| Code | Meaning | What to do |
|---|---|---|
| `0` | success | — |
| `1` | configuration error (e.g. `DATABASE_URL` unset) | fix the environment; do not retry |
| `2` | the database layer could not be imported | packaging/install problem |
| `3` | additive reconcile required | re-run with `--reconcile` — the one code an entrypoint may automate |
| `4` | offline migration required | `--reconcile` will **not** help; page someone |
| `5` | manual repair required | neither applies; page someone |

Before FR-14, every not-ready state exited `1`, the same code as a config error. A bare
`bootstrap-schema` in a container entrypoint therefore crash-looped a live stack on an
additive column.

## Inspection Tooling

The runtime ships an inspection-only helper for operators:

```powershell
python -m AINDY.db.schema_ops inspect --format json
```

Properties:

- reads the current runtime-owned schema state
- emits the same contract version and drift metadata that `/health` exposes
- does not mutate the database
- exits with code `2` when `--require-compatible` is supplied and drift remains

Useful variants:

```powershell
python -m AINDY.db.schema_ops inspect --format text
python -m AINDY.db.schema_ops inspect --format json --require-compatible
python -m AINDY.db.schema_ops inspect --database-url postgresql://...
```

## Operator Workflow

### Blank database

- Start the runtime normally.
- The runtime bootstraps its runtime-owned schema automatically.
- `/health` reports schema `ok`.

### Existing compatible database

- Start the runtime normally.
- No schema mutation occurs.
- `/health` and `/ready` report schema `ok`.

### Existing database with additive runtime upgrade required

- Default behavior:
  - startup fails closed
  - `/health` reports schema unavailable with `schema_state=upgrade_required`
- inspect the exact drift with:
  - `python -m AINDY.db.schema_ops inspect --format json`
  - or `GET /health` / `GET /ready`
- Explicit runtime-owned reconcile:
  - set `AINDY_SCHEMA_RECONCILE=true`
  - restart the API or worker
  - the runtime applies additive-safe schema reconciliation and re-validates

This is intentionally explicit. The runtime does not silently mutate an
already-initialized production schema.

### Existing database with incompatible/manual drift

- Startup fails closed.
- `/health` reports `schema_state=incompatible_manual`.
- inspect the exact drift with:
  - `python -m AINDY.db.schema_ops inspect --format json`
  - or `GET /health`
- The runtime will not attempt to coerce the schema automatically.
- Inspect `schema_drift_classes` and `schema_remediation_categories`:
  - `offline_migration` means prepare and apply an out-of-band SQL migration
    while the runtime is stopped
  - `manual_repair` means the drift is broad enough that the operator must
    repair the schema shape directly before restart
- Operators must complete that out-of-band work before restart.

## Supported vs Unsupported Drift Classes

- Reconcilable (additive). *Clarified 2026-12-26:* "supported at startup" did not mean
  "applied by default". They are applied only by an explicit reconcile, either
  `AINDY_SCHEMA_RECONCILE=true` at startup or `bootstrap-schema --reconcile`. Without one,
  startup fails closed on them.
  - `additive_missing_table`
  - `additive_missing_column`
  - `additive_column_widen`
- Unsupported for startup-time mutation:
  - `unsupported_required_column`
  - `column_type_mismatch`
  - `column_nullability_mismatch`
  - `primary_key_mismatch`

## Current Safety Boundary

The runtime-owned reconcile path is additive only. It is not a general-purpose
migration engine and it does not claim to replace full migration planning for
destructive or shape-changing schema work.

What remains trusted:

- packaged runtime ORM metadata under `AINDY/db/models/`
- runtime-owned reconcile logic in `AINDY/db/schema_contract.py`

**What the drift check compares** (and therefore what `bootstrap-schema` vouches for
before it stamps `alembic_version_runtime` to head): tables, columns, type names, type
bounds (string length; `numeric` precision and scale), nullability and primary keys.
It does **not** compare indexes, constraints or data. Before FR-43 it did not compare
bounds either, so 2.22.0's widening of `system_events.source` was reported as "no table
changes" and `0020` was stamped over a `varchar(32)`. Bounds are not compared on SQLite,
which does not enforce a declared length.

What the runtime intentionally does not do:

- apply destructive migrations automatically
- coerce live column types (a widening is the one exception: it cannot lose a value)
- tighten nullability in place
- rewrite primary-key shape
- claim that unsupported drift can be fixed safely online

## Environment Controls

- `AINDY_ENFORCE_SCHEMA=true`
  - default safety gate
  - validates runtime-owned schema at startup
  - *(added 2026-12-26)* setting it to `false` is **refused in production**: startup raises.
- `AINDY_SCHEMA_RECONCILE=true`
  - explicit opt-in for additive runtime-owned reconciliation on an already
    initialized schema
  - applies to API startup and worker readiness paths

Production guidance:

- keep `AINDY_ENFORCE_SCHEMA=true`
- enable `AINDY_SCHEMA_RECONCILE=true` only for a deliberate release operation
  that expects additive runtime-owned schema changes
- use `python -m AINDY.db.schema_ops inspect --format json --require-compatible`
  in release checks when you want a non-mutating compatibility gate
- in a container entrypoint, prefer `aindy-runtime bootstrap-schema` and branch on its exit
  code. Automate `3` only.
