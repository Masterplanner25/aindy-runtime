---
title: "Database Ownership Contract"
last_verified: "2026-12-25"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Database Ownership Contract

> **Verified against source 2026-12-25 (runtime `main`, app `81c76c9`).** The registration
> contract held. Corrected: the runtime model list was missing six tables, and **Migration
> Ownership** described the pre-split single Alembic tree. Each repo now has its own tree, kept
> apart by two hand-copied table lists that have drifted (`ALEMBIC-TABLE-LIST-1`).


This document defines the runtime-vs-app database ownership boundary for the
runtime/app split context, which still includes legacy monolith-era assumptions
in places.

Ownership note:

- the runtime owns the shared SQLAlchemy infrastructure and the runtime-owned
  ORM model set under `AINDY/db/`
- apps own their domain ORM models and load them into the shared metadata
  through app bootstrap
- each repo has its own Alembic tree: the runtime's (`alembic_version_runtime`) for
  runtime tables, the app's for app tables (see **Migration Ownership**)

Reading rule:

- this doc is about ownership, not about broad downstream stability guarantees
- use [Cross-Repo Compatibility](../governance/CROSS_REPO_COMPATIBILITY.md) and
  [Runtime Boundary](./RUNTIME_BOUNDARY.md) when interpreting what downstream
  repos may rely on operationally

## Current Registration Contract

The current model-loading shape is:

1. `AINDY.db.database.Base` defines the shared metadata object.
2. Importing `AINDY.db.model_registry` loads runtime-owned ORM models into that
   metadata.
3. App bootstrap modules call `AINDY.db.model_registry.register_models(...)`
   from each owning app bootstrap file.
4. Those app model imports extend the same `Base.metadata`.

Two runtime tables arrive by other routes: `effect_records` / `effect_reversals` through the
`AINDY.db.models` package `__init__` (which any `AINDY.db.models.<x>` import runs), and
`memory_nodes` through `AINDY.memory.memory_persistence`, which `AINDY/db/schema_contract.py`
imports.

This is the contract the split must preserve:

- runtime-only boot must be able to import runtime models without `apps/`
- app-profile boot may extend the runtime metadata with app-owned tables
- the runtime must not import `apps.*` directly just to know about app models

## Runtime-Owned Models

Runtime-owned SQLAlchemy models live under `AINDY/db/models/` (37 tables as of 2026-12-25),
plus `memory_nodes` in `AINDY/memory/memory_persistence.py`.

Model categories:

- identity and platform access:
  `user`, `user_identity`, `api_key`, `user_provider_key` (FR-59),
  `mcp_oauth` (`mcp_oauth_clients`, `mcp_oauth_grants`; DEC-125..130)
- agent runtime persistence:
  `agent`, `agent_registry`, `agent_run`, `agent_event`
- execution, waits, and scheduler infrastructure:
  `execution_unit`, `flow_run`, `waiting_flow_run`,
  `background_task_lease`, `job_log`, `event_edge`,
  `nodus_scheduled_job`, `nodus_workflow`
- effect ledger: `effect_record`, `effect_reversal`
- memory and observability infrastructure:
  `memory_metrics`, `memory_node_history`, `memory_trace`,
  `memory_trace_node`, `request_metric`, `system_event`,
  `system_health_log`, `system_state_snapshot`; and `memory_nodes`
  (pgvector; created by `create_all`, deliberately not Alembic-tracked)
- runtime-managed dynamic platform state:
  `capability`, `dynamic_flow`, `dynamic_node`,
  `webhook_subscription`

Rules:

- new platform/runtime capabilities should add tables under `AINDY/db/models/`
- these models may be used by app code through the public runtime boundary, but
  their ownership remains runtime-side
- compatibility shims under `apps/agent/models/` do not change ownership; the
  canonical agent persistence models are runtime-owned in `AINDY/db/models/`

## App-Owned Models

App-owned SQLAlchemy models stay with `aindy-apps-monolith`. They should not be
moved into runtime just to simplify packaging.

Current app-owned categories include:

- tasks:
  task/task-adjacent planning tables under `apps/tasks/models.py`
- analytics:
  KPI scores, snapshots, calculations, canonical metrics, and learning tables
- masterplan:
  goals, master plans, genesis sessions, and goal-state tables
- automation:
  automation logs, waits, loop state, and related automation-owned tables
- arm:
  ARM analysis, config, and result tables
- search:
  leadgen, research results, and search history tables
- freelance:
  order, client, delivery, refund, and webhook-related tables
- rippletrace:
  ripple, playbook, strategy, pin, and drop tables
- identity, authorship, autonomy:
  one table each under the owning app package

(`social` and `agent` own no SQLAlchemy tables; `apps/agent/models/` holds re-export shims.)

Rules:

- app models should be defined under the owning app package
- the owning app bootstrap module is responsible for importing them
- if app code wants runtime lookup by model symbol, it must publish those
  symbols during app bootstrap

## Model Registration After The Split

The split should preserve one shared metadata object at runtime:

- `aindy-runtime` provides `AINDY.db.database.Base`,
  `AINDY.db.model_registry`, engine/session helpers, and runtime-owned models
- `aindy-apps-monolith` installs `aindy-runtime` and imports runtime DB
  infrastructure from there
- `apps/bootstrap.py` remains the app-owned entrypoint that imports app models
  and extends `Base.metadata`

This means app registration after the split still looks conceptually like:

```python
from AINDY.db.model_registry import register_models
import apps.tasks.models as tasks_models

register_models(tasks_models.register_models)
```

The important boundary is ownership, not a separate SQLAlchemy base.

## Migration Ownership

*(Rewritten 2026-12-25. The old text described one Alembic tree in the monolith that would
also carry runtime schema changes "as a dependency update". That is no longer how it works.)*

**Two trees, one database.**

| | Runtime | App |
|---|---|---|
| Tree | `alembic/` in `aindy-runtime` (`NNNN_short_description.py`) | `alembic/alembic/` in `aindy-apps-monolith` |
| Version table | `alembic_version_runtime` | Alembic's default |
| Owns | runtime tables | app tables |
| Shipped | **not in the wheel** (only `AINDY*` is packaged); the head is the packaged constant `RUNTIME_ALEMBIC_HEAD_REVISION` in `AINDY/db/alembic_head.py` | in the app repo |
| Keeps out the other's tables | `include_object` keeps only names in `_RUNTIME_TABLES`, **derived** from `runtime_alembic_table_names()` since 2026-12-27 | `include_object` drops names in its own `_RUNTIME_TABLES` copy (still hand-copied) |

**The two `_RUNTIME_TABLES` lists are hand-copied** (the app's comment says to keep them in
sync), and nothing checks them. Measured 2026-12-25 (`ALEMBIC-TABLE-LIST-1`):
- the runtime's list lacks five runtime tables (`effect_reversals`, `mcp_oauth_clients`,
  `mcp_oauth_grants`, `nodus_workflows`, `user_provider_keys`), so runtime autogenerate never
  sees changes to them; it still lists `nodus_trace_events`, dropped by `0009`;
- the app's list also lacks `effect_records`, so app autogenerate treats six runtime tables, and
  `memory_nodes`, as its own. No app migration has touched them yet.

*Updated 2026-12-27 (ALEMBIC-TABLE-LIST-1, runtime half):* the runtime's list is now derived, not copied.
`AINDY.db.model_registry` has two public functions:
- `runtime_alembic_table_names()`: the 37 tables runtime Alembic tracks, every model under
  `AINDY/db/models/`;
- `runtime_owned_table_names()`: those 37 plus `memory_nodes` and `memory_links`
  (`create_all`-managed).

`alembic/env.py` uses the first, and `tests/unit/test_runtime_table_lists.py` checks both
against the model sources and the migrations. The app's copy remains. The app should replace it
with `runtime_owned_table_names()`, which is the set it must exclude.

**Blank-database and installed-wheel path:** `aindy-runtime bootstrap-schema` creates runtime
tables from packaged ORM metadata (`AINDY/db/schema_contract.py`) and stamps
`alembic_version_runtime` at the packaged head, with exit codes `0` done / `3` re-run with
`--reconcile` / `4` stop. `memory_nodes` comes from `create_all`, never Alembic.

Operator surface (unchanged and verified):

- additive-safe startup reconcile is opt-in: `AINDY_SCHEMA_RECONCILE=true`
- unsafe drift fails closed, with machine-readable drift classes and remediation categories
- `python -m AINDY.db.schema_ops inspect --format json` exports the inspection-only contract;
  `/health` and `/ready` carry `schema_inspection` and `schema_contract`
- see `docs/runtime/SCHEMA_LIFECYCLE.md` for the operator workflow

## Migration Authoring Rules

- **A runtime table changes only through a runtime migration**, in this repo's `alembic/`:
  idempotent (`IF NOT EXISTS` / `IF EXISTS`), blank-DB safe (DML or `CREATE INDEX ON <table>`
  inside a `pg_tables` existence guard, ALEMBIC-FRESH-DB-1), with `RUNTIME_ALEMBIC_HEAD_REVISION`
  bumped and a schema-contract version bump. See CLAUDE.md § Alembic conventions and § Schema
  contract version protocol.
- ~~**Add a new runtime table to both `_RUNTIME_TABLES` lists** until `ALEMBIC-TABLE-LIST-1`
  replaces them with something derived.~~ *Updated 2026-12-27 (ALEMBIC-TABLE-LIST-1, runtime half):* the runtime's list picks up a new model on
  its own. Until the app imports `runtime_owned_table_names()`, tell the app about a new runtime
  table.
- An app table changes only through an app migration.
- A change that touches both needs a migration in each tree: they have separate version tables
  and run separately.

## Test Boundary

Runtime-owned tests should be able to:

- import `AINDY.db.model_registry`
- use runtime-owned models and `Base.metadata`
- run without `apps.bootstrap`

App-profile tests should explicitly opt into:

- `apps.bootstrap.bootstrap_models()`
- app-owned tables being present in `Base.metadata`
- app-owned model symbol registration
