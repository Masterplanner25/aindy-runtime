---
title: "Runtime Public API Contract"
last_verified: "2026-12-25"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime Public API Contract

> **Measured 2026-12-25 against `aindy-apps-monolith` `81c76c9` (the app on 2.46.0).** Every
> module listed below exists. But **the lists do not describe the app:** its production code
> imports 24 `AINDY.*` modules that are on neither list (see **Undeclared App Imports**), and
> all 38 transitional entries are still imported, so none has been retired since this document
> was written. Only the `AINDY.platform_layer.*` half is checked by anything
> (`test_platform_layer_boundary.py` pins it to `platform_layer.__all__`); nothing in either
> repo checks what the app imports. Filed as `API-CONTRACT-UNENFORCED-1`.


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
| apps import only listed modules | **none** — 24 undeclared imports accumulated without a failure |

**Listing a package does not list its submodules.** The lists name `AINDY.utils` and
`AINDY.utils.uuid_utils` separately, so a listed package covers only what it exports;
`AINDY.utils.sanitize_text` or `AINDY.runtime.memory.metrics_store` is a separate module
and needs its own line.

## Public Runtime API Modules

- `AINDY.agents.tool_registry`
- `AINDY.agents.tool_syscalls`
- `AINDY.config`
- `AINDY.db`
- `AINDY.db.database`
- `AINDY.db.model_registry`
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
- `AINDY.platform_layer.deepseek_client`
- `AINDY.platform_layer.deployment_contract`
- `AINDY.platform_layer.domain_health`
- `AINDY.platform_layer.event_service`
- `AINDY.platform_layer.event_trace_service`
- `AINDY.platform_layer.external_call_service`
- `AINDY.platform_layer.memory_runtime`
- `AINDY.platform_layer.metrics`
- `AINDY.platform_layer.openai_client`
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
- `AINDY.agents.*` other than `AINDY.agents.tool_registry` and
  `AINDY.agents.tool_syscalls`
- `AINDY.routes.*`
- `AINDY.db.dao.*`
- `AINDY.db.models.*` submodule files; apps should prefer `AINDY.db.models`
  exports when they need runtime-owned ORM types

## Transitional App Imports To Remove Or Replace

- `AINDY.agents.agent_coordinator`
- `AINDY.agents.agent_runtime`
- `AINDY.agents.agent_tools`
- `AINDY.agents.autonomous_controller`
- `AINDY.agents.capability_service`
- `AINDY.agents.stuck_run_service`
- `AINDY.core.execution_dispatcher`
- `AINDY.core.execution_gate`
- `AINDY.core.execution_helper`
- `AINDY.core.execution_signal_helper`
- `AINDY.core.execution_unit_service`
- `AINDY.core.observability_events`
- `AINDY.core.resume_watchdog`
- `AINDY.core.system_event_service`
- `AINDY.core.system_event_types`
- `AINDY.db.dao.memory_node_dao`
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
- `AINDY.kernel.event_bus`
- `AINDY.kernel.scheduler_engine`
- `AINDY.memory.bridge`
- `AINDY.memory.memory_helpers`
- `AINDY.memory.memory_persistence`
- `AINDY.memory.memory_scoring_service`
- `AINDY.routes.db_verify_router`
- `AINDY.routes.watcher_router`
- `AINDY.runtime`
- `AINDY.runtime.execution_registry`
- `AINDY.runtime.memory_loop`
- `AINDY.runtime.nodus_execution_service`

## Undeclared App Imports

*(Measured 2026-12-25 by an AST walk of every `import AINDY…` / `from AINDY… import` in the app
repo, excluding tests. Not classified: deciding which of these are public and which are
transitional is a contract decision, not a correction.)*

**From app code (`apps/`), 17:**

| Module | Imported by (example) |
|---|---|
| `AINDY.agents.runtime_api` | `apps/agent/routes/agent_router.py` — the route-facing API built for exactly this caller |
| `AINDY.agents.step_references` | `apps/agent/agents/runtime_extensions.py` |
| `AINDY.core.agent_continuation` | `apps/agent/bootstrap.py` |
| `AINDY.core.next_action` | `apps/agent/agents/runtime_extensions.py` |
| `AINDY.db.dao.memory_trace_dao` | `apps/memory/routes/memory_trace_router.py` |
| `AINDY.memory.embedding_service` | `apps/automation/services/owner_notices.py` (3 files) |
| `AINDY.platform_layer.connector_service` | `apps/automation/services/automation_execution_service.py` |
| `AINDY.platform_layer.email_channel` | `apps/automation/services/owner_notices.py` (5 files) |
| `AINDY.platform_layer.llm_client` | `apps/_shared/provider_keys.py` (2 files) |
| `AINDY.platform_layer.provider_keys` | `apps/_shared/provider_keys.py` |
| `AINDY.runtime.flow_definitions_engine` | `apps/automation/flows/automation_flows.py` |
| `AINDY.runtime.flow_definitions_memory` | `apps/automation/flows/automation_flows.py` |
| `AINDY.runtime.flow_definitions_observability` | `apps/automation/flows/automation_flows.py` |
| `AINDY.runtime.memory.metrics_store` | `apps/memory/routes/memory_metrics_router.py` |
| `AINDY.runtime.nodus_workflow_registry` | `apps/_shared/nodus.py` |
| `AINDY.utils.normalize_encoding` | `apps/search/services/seo_services.py` |
| `AINDY.utils.sanitize_text` | `apps/search/services/seo_services.py` |

Several were built *for* the app (`runtime_api`, `connector_service` — FR-1,
`email_channel` — FR-6, `provider_keys` — FR-59) and were never added here.

**From app tooling (`scripts/`, `alembic/`), 7:** `AINDY.main`, `AINDY.startup`, `AINDY.db.base`,
`AINDY.memory`, `AINDY.kernel`, `AINDY.platform_layer` (the package),
`AINDY.platform_layer.mcp_server`. Tooling that boots or inspects the runtime is a different
kind of consumer; the contract does not say whether it applies to it.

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
