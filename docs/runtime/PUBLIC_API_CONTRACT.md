---
title: "Runtime Public API Contract"
last_verified: "2026-12-25"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime Public API Contract

> **Measured 2026-12-25 against `aindy-apps-monolith` `81c76c9` (the app on 2.46.0), then
> classified (DEC-152).** The app's production code imported 24 `AINDY.*` modules on neither
> list. Five that were built for the app are now public; the other 19 are transitional. All 38
> older transitional entries were still imported; none has been retired since 2026-05. Nothing in
> either repo yet checks what the app imports; that guard is the open half of
> `API-CONTRACT-UNENFORCED-1`.


This document is the authoritative import contract between the runtime in
`AINDY/` and first-party app-layer code in the repo-split context. For legacy
`aindy-apps-monolith` usage, only the modules listed in
**Public Runtime API Modules** are stable import targets. Everything else under
`AINDY/` is internal unless it is listed under
**Transitional App Imports To Remove Or Replace**.

Release posture note:

- this import contract is for trusted internal integration between the runtime
  repo and first-party apps
- it is not a claim that every promoted module is suitable as a hardened
  third-party extension SDK

For HTTP/syscall/boot stability tiers, use
[Public Runtime Surfaces](./PUBLIC_RUNTIME_SURFACES.md). This document covers
import boundaries, not the full external platform surface.

Important interpretation:

- import allowlisting is not the same thing as broad downstream stability
- a module promoted here still needs to be interpreted through
  [Runtime Stability Index](./RUNTIME_STABILITY_INDEX.md) and
  [Cross-Repo Compatibility](../governance/CROSS_REPO_COMPATIBILITY.md)

## SDK Bridge Role

`aindy-sdk` is the universal interface between operator app code and the runtime.
It targets both distribution contexts: a locally-installed runtime (operator owns
infrastructure) and a cloud-hosted runtime (provider owns infrastructure, operator
interacts via the SDK only). The SDK's HTTP targets are the stable surfaces listed
in `PUBLIC_RUNTIME_SURFACES.md`. The import modules listed in
**Public Runtime API Modules** below are the boundary that first-party apps use
when running inside the runtime process — the SDK operates over HTTP and does not
import from `AINDY.*` directly. Cross-version SDK/runtime interpretation should
now be taken from [Cross-Repo Compatibility](../governance/CROSS_REPO_COMPATIBILITY.md).

## Contract Rules

- Apps may import only the modules listed in **Public Runtime API Modules**.
- Modules listed in **Transitional App Imports To Remove Or Replace** are
  current exceptions, not promoted public API.
- Any `AINDY.*` module not listed in either section is internal runtime
  implementation and must not be imported by apps.
- New app imports from internal runtime modules are regressions.
- New runtime imports from `apps.*` are regressions.

**What enforces these rules today:**

| Rule | Guard |
|---|---|
| the `AINDY.platform_layer.*` entries match `platform_layer.__all__` / `PUBLIC_MODULES` | `tests/unit/test_platform_layer_boundary.py` (runtime) |
| runtime code does not import `apps.*` | the app's `tests/unit/test_import_boundaries.py` (walks the installed `AINDY/` tree) |
| apps import only listed modules | the app's `tests/unit/test_runtime_public_api_imports.py` and `scripts/check_app_imports.py` in app CI (since the app's #739, 2026-12-27; `API-CONTRACT-UNENFORCED-1` closed). Before that: none, and 24 undeclared imports accumulated without a failure |

**Listing a package does not list its submodules.** The lists name `AINDY.utils` and
`AINDY.utils.uuid_utils` separately, so a listed package covers only what it exports;
`AINDY.utils.sanitize_text` or `AINDY.runtime.memory.metrics_store` is a separate module
and needs its own line.

## Public Runtime API Modules

- `AINDY.agents.runtime_api`
- `AINDY.agents.tool_registry`
- `AINDY.agents.tool_syscalls`
- `AINDY.config`
- `AINDY.db`
- `AINDY.db.database`
- `AINDY.db.model_registry` (*added 2026-12-27:* `runtime_owned_table_names()` and `runtime_alembic_table_names()`, the derived table lists an app's Alembic excludes; ALEMBIC-TABLE-LIST-1)
- `AINDY.db.models`
- `AINDY.db.mongo_setup`
- `AINDY.kernel.circuit_breaker`
- `AINDY.kernel.errors`
- `AINDY.kernel.syscall_dispatcher`
- `AINDY.kernel.syscall_registry`
- `AINDY.platform_layer.app_runtime`
- `AINDY.platform_layer.async_job_service`
- `AINDY.platform_layer.bootstrap_contract`
- `AINDY.platform_layer.bootstrap_graph`
- `AINDY.platform_layer.connector_service`
- `AINDY.platform_layer.deepseek_client`
- `AINDY.platform_layer.deployment_contract`
- `AINDY.platform_layer.domain_health`
- `AINDY.platform_layer.email_channel`
- `AINDY.platform_layer.event_service`
- `AINDY.platform_layer.event_trace_service`
- `AINDY.platform_layer.external_call_service`
- `AINDY.platform_layer.llm_client`
- `AINDY.platform_layer.memory_runtime`
- `AINDY.platform_layer.metrics`
- `AINDY.platform_layer.openai_client`
- `AINDY.platform_layer.provider_keys`
- `AINDY.platform_layer.rate_limiter`
- `AINDY.platform_layer.registry`
- `AINDY.platform_layer.response_adapters`
- `AINDY.platform_layer.scheduler_service`
- `AINDY.platform_layer.system_state_service`
- `AINDY.platform_layer.trace_context`
- `AINDY.platform_layer.user_ids`
- `AINDY.platform_layer.watcher_contract`
- `AINDY.runtime.flow_engine`
- `AINDY.runtime.flow_helpers`
- `AINDY.runtime.memory`
- `AINDY.services.auth_service`
- `AINDY.utils`
- `AINDY.utils.uuid_utils`

## Internal Runtime Implementation

All `AINDY.*` modules not listed in **Public Runtime API Modules** are internal
runtime implementation by default.

This includes:

- `AINDY.core.*`
- `AINDY.memory.*` other than the promoted public modules above
- `AINDY.runtime.*` other than `AINDY.runtime.flow_engine`,
  `AINDY.runtime.flow_helpers`, and `AINDY.runtime.memory`
- `AINDY.agents.*` other than `AINDY.agents.runtime_api`, `AINDY.agents.tool_registry` and
  `AINDY.agents.tool_syscalls`
- `AINDY.routes.*`
- `AINDY.db.dao.*`
- `AINDY.db.models.*` submodule files; apps should prefer `AINDY.db.models`
  exports when they need runtime-owned ORM types

## Transitional App Imports To Remove Or Replace

*(19 added 2026-12-25 by DEC-152; the last seven are imported by the app's `scripts/` and
`alembic/`, not `apps/`.)*

- `AINDY.agents.agent_coordinator`
- `AINDY.agents.agent_runtime`
- `AINDY.agents.agent_tools`
- `AINDY.agents.autonomous_controller`
- `AINDY.agents.capability_service`
- `AINDY.agents.step_references`
- `AINDY.agents.stuck_run_service`
- `AINDY.core.agent_continuation`
- `AINDY.core.execution_dispatcher`
- `AINDY.core.execution_gate`
- `AINDY.core.execution_helper`
- `AINDY.core.execution_signal_helper`
- `AINDY.core.execution_unit_service`
- `AINDY.core.next_action`
- `AINDY.core.observability_events`
- `AINDY.core.resume_watchdog`
- `AINDY.core.system_event_service`
- `AINDY.core.system_event_types`
- `AINDY.db.base`
- `AINDY.db.dao.memory_node_dao`
- `AINDY.db.dao.memory_trace_dao`
- `AINDY.db.models.agent_event`
- `AINDY.db.models.agent_run`
- `AINDY.db.models.background_task_lease`
- `AINDY.db.models.flow_run`
- `AINDY.db.models.job_log`
- `AINDY.db.models.system_event`
- `AINDY.db.models.system_health_log`
- `AINDY.db.models.user`
- `AINDY.db.models.user_identity`
- `AINDY.db.models.waiting_flow_run`
- `AINDY.kernel`
- `AINDY.kernel.event_bus`
- `AINDY.kernel.scheduler_engine`
- `AINDY.main`
- `AINDY.memory`
- `AINDY.memory.bridge`
- `AINDY.memory.embedding_service`
- `AINDY.memory.memory_helpers`
- `AINDY.memory.memory_persistence`
- `AINDY.memory.memory_scoring_service`
- `AINDY.platform_layer`
- `AINDY.platform_layer.mcp_server`
- `AINDY.routes.db_verify_router`
- `AINDY.routes.watcher_router`
- `AINDY.runtime`
- `AINDY.runtime.execution_registry`
- `AINDY.runtime.flow_definitions_engine`
- `AINDY.runtime.flow_definitions_memory`
- `AINDY.runtime.flow_definitions_observability`
- `AINDY.runtime.memory.metrics_store`
- `AINDY.runtime.memory_loop`
- `AINDY.runtime.nodus_execution_service`
- `AINDY.runtime.nodus_workflow_registry`
- `AINDY.startup`
- `AINDY.utils.normalize_encoding`
- `AINDY.utils.sanitize_text`

## Classification record (DEC-152, 2026-12-25)

The 24 imports the measurement found were classified in `DEC-152`:

- **Public (5), built for the app:** `AINDY.agents.runtime_api` (the route-facing agent API),
  `AINDY.platform_layer.connector_service` (FR-1), `AINDY.platform_layer.email_channel` (FR-6),
  `AINDY.platform_layer.provider_keys` (FR-59), `AINDY.platform_layer.llm_client`. The four
  `platform_layer` ones are also in `platform_layer.__all__`, which the boundary test pins.
- **Transitional (19):** the other 12 from `apps/`, and 7 from the app's tooling (`AINDY.main`,
  `AINDY.startup`, `AINDY.db.base`, `AINDY.memory`, `AINDY.kernel`, `AINDY.platform_layer`,
  `AINDY.platform_layer.mcp_server`).

A public module's changes now belong in the changelog as API changes.

## Replacement Direction

- Replace `AINDY.core.*` route and execution helpers with
  `AINDY.platform_layer.app_runtime`, syscall entrypoints, or explicit platform
  contracts.
- Replace `AINDY.db.dao.*` imports with syscall boundaries or public runtime
  service facades.
- Replace `AINDY.db.models.*` submodule imports with `AINDY.db.models` exports
  where direct runtime-owned ORM access is still required.
- Replace `AINDY.agents.autonomous_controller` and other agent-runtime internals
  with explicit plugin contracts in `AINDY.platform_layer.registry`.
- Replace `AINDY.runtime` internal flow-definition imports with public
  registration helpers and runtime-owned boot hooks.
- Replace `AINDY.routes.*` imports with dedicated platform contracts; app code
  must not depend on runtime router implementations.
