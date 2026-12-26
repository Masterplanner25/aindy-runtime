---
title: "Runtime Module Map"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime Module Map

This document tags every directory and flat module in `AINDY/` as one of:

> **Partial re-verification 2026-08-13.** Three sections described directories that have
> since been removed (`AINDY/domain/`, `AINDY/modules/`, `AINDY/Tools/authorship/`) — in each
> case the map recommended removal and the removal happened. Those are annotated in place.
> `AINDY/grep.bat`, `AINDY/scripts/nodus/`, `AINDY/apscheduler/` and `AINDY/watcher/` were
> spot-checked and still exist. The rest of the inventory has **not** been re-verified against
> the tree — see TECH_DEBT `DOCS-STALE-1`.
>
> **Full re-verification 2026-12-26** — every table row was checked against the tree, in both
> directions.
> - **Rows naming modules that never existed** were corrected in place. Core had
>   `dispatcher.py`, `envelope.py`, `gate.py` and `guard.py`, which are really `execution_*.py`.
>   Runtime had `nodus_compiler.py`, `flow_schedule_service.py`, `security.py` and
>   `trace_service.py`. Memory listed `memory_ingest_worker.py`, which is in `worker/`. Schemas
>   listed `auth.py`, and auth listed `api_key_middleware.py`.
> - **About 130 modules the map never listed** are now added. Each row is marked
>   *added 2026-12-26*, and its note comes from the module's docstring, or from its public
>   names where it has no docstring. An added row takes its section's tag. In
>   `platform_layer/`, added modules go in a separate "not yet sorted" table, because placing
>   one in the execution-critical subset is a judgement this pass did not make.
> - **Stale statements corrected:** the table count; which routers are mounted (three route
>   files are unmounted copies of app routers); the `apscheduler/` shim (it exists for tests);
>   and the "0% test coverage" claims for `worker/` and `watcher/` (both have tests now).

- **CORE RUNTIME** — directly required for execution correctness, syscall dispatch,
  flow execution, wait/resume, tenant/capability enforcement, startup ordering,
  or readiness truth. Removing it would break a runtime guarantee, not a convenience.
- **PLATFORM SUPPORT** — necessary for production operability, security enforcement,
  or operational surfaces but one step removed from the execution nucleus. The
  runtime cannot function well without it, but it does not define execution truth.
- **LEGACY SPILLOVER** — present because it was extracted from the monolith alongside
  runtime code, not because it belongs in the execution substrate.
- **EXTRACTION CANDIDATE** — should migrate to `aindy-sdk`, `aindy-apps-monolith`,
  or a standalone package; or should be deleted if it has no runtime justification.

Use this alongside `RUNTIME_BOUNDARY.md`, which defines the ownership rules.
This document is the inventory; the boundary document is the policy.

---

## AINDY Package Root (flat files)

| File | Tag | Notes |
|---|---|---|
| `_version.py` | CORE RUNTIME | Single version source of truth |
| `main.py` | CORE RUNTIME | FastAPI app factory, lifespan context manager |
| `startup.py` | CORE RUNTIME | Boot sequencing; phase ordering is an execution invariant |
| `routing.py` | CORE RUNTIME | Route registration and SPA static mount |
| `runtime_only.py` | CORE RUNTIME | CLI entrypoint, lazy-app loader, boot selector |
| `middleware.py` | CORE RUNTIME | Trace ID injection, request logging, metrics middleware |
| `exception_handlers.py` | CORE RUNTIME | Global FastAPI exception → envelope normalization |
| `config.py` | CORE RUNTIME | Pydantic settings; all runtime config flows here |
| `runtime_plugins.json` | CORE RUNTIME | Runtime-owned plugin manifest |
| `version.json` | CORE RUNTIME | Version metadata consumed by `/api/version` |
| `system_manifest.json` | PLATFORM SUPPORT | Static system descriptor; not load-bearing for execution |
| `deepseek_config.json` | PLATFORM SUPPORT | DeepSeek model routing config |
| `cli.py` | PLATFORM SUPPORT | CLI entrypoint shim |
| `spa_fallback.py` | PLATFORM SUPPORT | SPA browser-navigation fallback for `/platform` routes |
| `worker.py` | PLATFORM SUPPORT | Background worker process launcher |
| `requirements.txt` | PLATFORM SUPPORT | Pip requirements file (install surface) |
| `grep.bat` | LEGACY SPILLOVER | Developer utility; should not be in the installed package (still tracked, 2026-12-26) |
| `route_inventory.json` | CORE RUNTIME | The route inventory `scripts/check_route_inventory.py` checks against (CI-enforced) — *added 2026-12-26* |
| `ruff.toml` | PLATFORM SUPPORT | Lint config CI's Runtime Lint runs with — *added 2026-12-26* |
| `llms.txt`, `llms-full.txt` | PLATFORM SUPPORT | LLM-readable summaries of the runtime — *added 2026-12-26* |
| `.env.example` | PLATFORM SUPPORT | Example environment file — *added 2026-12-26* |

---

## AINDY/kernel/

**Tag: CORE RUNTIME**

The execution nucleus. Every component here is load-bearing for runtime correctness.

| Module | Notes |
|---|---|
| `syscall_dispatcher.py` | The single entry point for all capability calls |
| `syscall_registry.py` | Registry of all valid syscalls; schema enforcement |
| `event_bus.py` | Redis pub/sub; wait/resume delivery backbone |
| `scheduler/` | Priority-queue executor; lane management (high/normal/low) |
| `scheduler_engine.py` | A one-line shim (`from AINDY.kernel.scheduler import *`), kept as the import path. The code is in `scheduler/` (*corrected 2026-12-26*) |
| `circuit_breaker.py` | Execution-circuit isolation |
| `resource_manager.py` | Per-tenant concurrency and per-EU quota enforcement |
| `tenant_context.py` | Tenant isolation in execution paths |
| `redis_wait_registry.py` | In-memory wait registration; cross-instance broadcast |
| `effect_ledger.py` | EffectRecord idempotency ledger (`resolve_effect_record` / `complete_effect_record`) — *added 2026-12-26* |
| `syscall_outcome.py` | The syscall outcome vocabulary; envelope and ledger resolved at one point — *added 2026-12-26* |
| `syscall_handlers.py` | Registry-backed compatibility facade for app syscall handlers — *added 2026-12-26* |
| `syscall_versioning.py` | Syscall versioning and ABI stability — *added 2026-12-26* |
| `payload_identity.py` | FR-53: a payload `user_id` may only repeat the caller's identity — *added 2026-12-26* |
| `cancellation.py` | Run cancellation observed before the next effect (fails open) — *added 2026-12-26* |
| `resume_spec.py` | `ResumeSpec` and resume-callback builders (serialisable resume) — *added 2026-12-26* |
| `condition_codes.py` | Runtime condition, readiness, syscall-status and run-status enums — *added 2026-12-26* |
| `clock.py` | Injectable time source for deterministic replay — *added 2026-12-26* |
| `errors.py` | `BootstrapDependencyError` — *added 2026-12-26* |

No extraction candidates. Reducing kernel surface is a Phase 3 goal, not removal.

---

## AINDY/core/

**Tag: CORE RUNTIME**

The execution pipeline middleware layer. Every route handler runs inside it.

| Module | Notes |
|---|---|
| `execution_pipeline/` | `ExecutionPipeline` — sets ContextVars, claims ExecutionUnit, records metrics, captures memory signals, emits SystemEvents |
| `execution_dispatcher.py` | INLINE vs ASYNC dispatch decision (*corrected 2026-12-26: was listed as `dispatcher.py`*) |
| `execution_envelope.py` | Response envelope helpers (`success`, `error`, `unified`, `adapt_pipeline_result`) (*was `envelope.py`*) |
| `execution_gate.py` | `require_execution_unit()`, `to_envelope()` (*was `gate.py`*) |
| `execution_guard.py` | Execution-context marking and contract validation (*was `guard.py`*) |
| `route_execution_guard.py` | Request-time enforcement of the route execution contract — *added 2026-12-26* |
| `router_guard.py` | Generic router boundary guard — *added 2026-12-26* |
| `execution_helper.py` | `execute_with_pipeline` / `_sync` — the route entry helper — *added 2026-12-26* |
| `execution_service.py` | `run_execution` wrapper — *added 2026-12-26* |
| `execution_unit_service.py` | ExecutionUnit create/update/finalise — *added 2026-12-26* |
| `execution_environment.py` | `ExecutionEnvironmentSpec` (EXEC-ENV-BIND-1) — *added 2026-12-26* |
| `execution_record_service.py` | Builds execution records from flow/agent/job rows — *added 2026-12-26* |
| `execution_signal_helper.py` | Queues side effects from inside a request pipeline (EVENT-OUTBOX-1) — *added 2026-12-26* |
| `execution_recall.py`, `execution_score.py`, `next_action.py`, `next_action_dispatch.py` | INFINITY-RUNTIME-1 recall events, per-execution score, next-action decision and dispatch — *added 2026-12-26* |
| `agent_run_rehydration.py` | Re-registers waiting agent runs on restart — *added 2026-12-26* |
| `agent_continuation.py`, `flow_continuation.py` | Crash continuation for agent runs / non-waiting flows (opt-in) — *added 2026-12-26* |
| `flow_history_fold.py` | Reconstructs FlowRun state from its FlowHistory (DUR-4) — *added 2026-12-26* |
| `resume_reconstruction.py` | Rebuilds a resume from its identifier (`RECONSTRUCTIBLE_EU_TYPES`) — *added 2026-12-26* |
| `wait_condition.py`, `wait_on_timeout.py`, `wait_rehydration.py`, `pending_request.py` | Wait descriptor; deadline resume (DEC-136); the `waiting_flow_runs` seed; typed pending request — *added 2026-12-26* |
| `effect_compensation.py`, `verifier.py` | Compensating undo (AGENT-HARDEN-3); post-condition verifier (AGENT-HARDEN-6) — *added 2026-12-26* |
| `system_event_types.py`, `system_event_retention.py`, `observability_events.py` | Event-type vocabulary (frozen-hash baseline); retention; DB-backed observability events — *added 2026-12-26* |
| `health_liveness_signal.py` | FR-18 liveness digest — *added 2026-12-26* |
| `memory_capture_guard.py` | Re-entrancy guard for the event → memory capture → async job cycle — *added 2026-12-26* |
| `reasoning_signal.py` | Reasoning-signal emitter (RTR-6) — *added 2026-12-26* |
| `result_path.py` | Dot-path addressing into a step result — *added 2026-12-26* |
| `response_adapter.py` | Response adapter registry — *added 2026-12-26* |
| `scheduler_queue_signal.py` | FR-15: makes the wait to enter the pipeline visible — *added 2026-12-26* |
| `external_call_user_backfill.py` | FR-61 backfill of user ids on old outbound-call events (operator-run) — *added 2026-12-26* |
| `flow_run_rehydration.py` | Re-registers `waiting` FlowRun rows on restart; wait/resume recovery path |
| `distributed_queue.py` | DistributedQueue — Redis-backed cross-instance work queue |
| `system_event_service.py` | SystemEvent record emission |
| `request_metric_writer.py` | Request-scoped metric capture |
| `resume_watchdog.py` | Watchdog for stalled wait/resume registrations |
| `retry_policy.py` | Configurable retry semantics for execution steps |

No extraction candidates here. These modules define core execution behavior.

---

## AINDY/runtime/

**Tag: CORE RUNTIME**

The flow engine and Nodus execution layer. This is what runs work.

| Module / Sub-package | Notes |
|---|---|
| `flow_engine/` | DAG executor; node scheduling, step sequencing, flow state machine |
| `memory/` | Memory loop wiring for flows; deferred-write coordination |
| `nodus_worker.py` | Compiles and runs `.nodus` scripts; registers the host functions (`sys`, `set_state`/`get_state`, `await_event`, the memory bridge); reports a WAIT via the three wait keys |
| `nodus_runtime_adapter.py` | Bridges Nodus execution context to the flow engine |
| `nodus_flow_compiler.py` | Parses a native Nodus `workflow {}` / `goal {}` block (*corrected 2026-12-26: was listed as `nodus_compiler.py`*) |
| `nodus_schedule_service.py` | Cron-scheduled Nodus script execution (*was `flow_schedule_service.py`*) |
| `nodus_security.py` | Nodus source validation and operation authorisation (*was `security.py`*) |
| ~~`trace_service.py`~~ | *Corrected 2026-12-26:* no such module exists. Execution traces are `system_events` with `trace_id` (`core/system_event_service.py`, `platform_layer/event_trace_service.py`) |
| `nodus_execution_service.py` | `run_nodus_script_via_flow`, `execute_agent_run_via_nodus` — the Nodus execution entry points — *added 2026-12-26* |
| `nodus_adapter.py` | `NodusAgentAdapter` — *added 2026-12-26* |
| `nodus_worker_pool.py` | Warm Nodus worker (NODUS-WARMPOOL-1) — *added 2026-12-26* |
| `nodus_workflow_registry.py` | Registered Nodus workflows (RTR-1) — *added 2026-12-26* |
| `agent_plan_compiler.py` | Compiles an agent plan into a native Nodus workflow — *added 2026-12-26* |
| `flow_definitions.py`, `flow_definitions_engine.py`, `flow_definitions_memory.py`, `flow_definitions_observability.py`, `flow_definitions_extended.py` | Runtime-owned flow and node registrations — *added 2026-12-26* |
| `flow_registry.py`, `flow_helpers.py`, `execution_registry.py` | Dynamic flow registration and helpers — *added 2026-12-26* |
| `memory_loop.py` | `ExecutionLoop` (memory loop); `execution_loop.py` is a one-line re-export of it — *added 2026-12-26* |
| `tool_simulation.py` | Shadow tool execution (AGENT-HARDEN-4) — *added 2026-12-26* |
| `ENGINES.md` | In-package note on the execution engines — *added 2026-12-26* |

No extraction candidates here. These are the execution substrate proper.

---

## AINDY/db/

**Tag: CORE RUNTIME**

Authoritative runtime persistence. The **runtime-owned ORM tables** — **39** as of 2026-12-26 (*was 36 as of 2026-08-18*) —
are execution truth. **`runtime_owned_table_names()` in `schema_contract.py` is authoritative;
prefer it over this count**, which is a snapshot and has gone stale before.

> **★ Corrected 2026-08-18. This line read *"The 27 runtime-owned ORM tables"* and did two kinds of
> damage.** It was **stale by nine**, and — more consequentially — **four independent external
> analyses quoted it back as a *multi-tenancy* claim**: the Aider, Microsoft-Agent-Framework,
> Codex-era and CrewAI lens audits each rendered it as *"TenantContext (27 normalized tables)"* or
> *"27 tenant tables"*, and scored the runtime's multi-tenancy as covered on that basis.
>
> **These tables are runtime-owned, not tenant-partitioned.** Exactly **two** carry a `tenant_id`
> column — `effect_records` and `execution_units` — and both document the model as
> *single-user-per-tenant, `tenant_id == user_id`*. Tenant isolation is a dispatcher-level check
> that an authenticated caller is present, not a schema-wide partition; real multi-tenancy is
> tracked open as `DEPLOY-TARGET-2`, `TENANT-2`, `BILLING-1` and `DATA-1`.
>
> **★ The corruption is traceable to a single day, and it is worth recording because the mechanism
> is general.** The 2026-06-23 Devika architectural audit copied this line **faithfully** —
> *"27 normalized **runtime** tables"*. The Devika **lens** audit written the next day rewrote it as
> *"27-table **TenantContext** schema"*, and the three sibling lens audits written that same day
> (Aider, Microsoft Agent Framework, CrewAI) all carry the tenancy framing. **One word changed, in
> one document, on one day** — and five documents then scored a guarantee none of them had checked
> against source. The one document that *did* read the source got it right.
>
> **A figure that travels between documents without returning to source will eventually change
> meaning, and nothing flags the day it does.** That is the reason this line now names
> `runtime_owned_table_names()` instead of carrying a number alone.
>
> Found while checking the CrewAI/Nodus research folder against source
> (`CREWAI-NODUS-2026-08-18`); origin traced in the Devika folder's accuracy check.

| Module / Sub-package | Notes |
|---|---|
| `models/` | All runtime ORM models: FlowRun, ExecutionUnit, EffectRecord, AgentRun, MemoryNode, MemoryTrace, SystemEvent, ScheduledJob, … |
| `dao/` | Data access objects for runtime-owned tables |
| `database.py` | SQLAlchemy engine and SessionLocal factory |
| `schema_contract.py` | `SCHEMA_CONTRACT_VERSION` — schema change protocol |
| `schema_ops.py` | Schema ops CLI helpers |
| `mongo_setup.py` | MongoDB connection setup (memory supplementary store) |
| `alembic_head.py` | `RUNTIME_ALEMBIC_HEAD_REVISION` + the bootstrap-schema stamp helper — *added 2026-12-26* |
| `base.py`, `model_registry.py` | Declarative base; model registration — *added 2026-12-26* |
| `create_all.py` | A script that calls `Base.metadata.create_all`. **It cannot run:** it imports `engine` from `AINDY.config`, which defines none, and nothing imports it. It is dead and shipped in the wheel — *added 2026-12-26* |

No extraction candidates. Persistence models are the authoritative execution record.

---

## AINDY/agents/

**Tag: CORE RUNTIME**

Agent execution is an execution-critical path through the kernel.

| Module | Notes |
|---|---|
| `agent_runtime/execution.py` | `execute_run()` — primary agent execution entry point |
| `agent_runtime/approvals.py` | `approve_run()` — CAS-guarded `pending_approval → approved` transition |
| `agent_runtime/creation.py` | AgentRun creation and validation |
| `agent_runtime/planning.py` | Planner invocation |
| `agent_runtime/planner_backends.py` | Planner backend adapters |
| `agent_runtime/shared.py` | Shared helpers across agent runtime |
| `agent_runtime/presentation.py` | Response shaping for agent API | 
| `agent_runtime/replay.py` | Run replay paths |
| `agent_runtime.py` | Package shim re-exporting `agent_runtime/` — *added 2026-12-26* |
| `runtime_api.py` | Runtime-side agent run API (create/list/approve/reject/resume/recover) — *added 2026-12-26* |
| `runtime_guardrails.py` | Run-creation, replay and delegation guardrails — *added 2026-12-26* |
| `tool_registry.py`, `agent_tools.py`, `tool_syscalls.py` | The agent tool registry and `execute_tool` boundary — *added 2026-12-26* |
| `tool_worker.py`, `tool_session.py` | Out-of-process tool runner; the revocable DB handle (TOOL-SEAM-ISOLATION-1) — *added 2026-12-26* |
| `capability_service.py`, `capability_policy.py`, `authority_negotiation.py` | Scoped capability tokens; per-capability policy; one bounded downgrade on denial — *added 2026-12-26* |
| `step_references.py` | FR-46 step-result references — *added 2026-12-26* |
| `agent_coordinator.py`, `agent_message_bus.py` | Multi-agent registry, assignment and messaging — *added 2026-12-26* |
| `autonomous_controller.py`, `autonomous_window.py` | Trigger evaluation; the autonomous execute window (RTR-5) — *added 2026-12-26* |
| `agent_event_service.py`, `agent_event_types.py` | Agent lifecycle events and their vocabulary — *added 2026-12-26* |
| `stuck_run_service.py`, `stuck_run_watchdog.py`, `dead_letter_service.py` | Stuck-run recovery and watchdog; dead-lettering timed-out waits — *added 2026-12-26* |

`presentation.py` is borderline — it shapes API responses rather than driving execution.
If the agent route surface is ever narrowed, this module is the first candidate.

---

## AINDY/memory/

**Tag: CORE RUNTIME** (persistence/ingest core) — **PLATFORM SUPPORT** (scoring/MAS)

Memory correctness is required for execution (`memory.recall` in flows affects outputs).

| Module / Sub-package | Notes |
|---|---|
| `memory_persistence.py` | MemoryNode CRUD; pgvector upsert — CORE RUNTIME |
| `memory_ingest_service.py` | Write-path orchestration — CORE RUNTIME |
| ~~`memory_ingest_worker.py`~~ | *Corrected 2026-12-26:* this module is `worker/memory_ingest_worker.py`. `ingest_queue.py` here is the queue it consumes, and nothing produces into that queue (MEMORY-INGEST-UNREACHABLE-1) |
| `ingest_queue.py` | `MemoryIngestQueue` — *added 2026-12-26* |
| `embedding_providers.py`, `embedding_migration.py` | Embedding provider abstraction; re-embed migration (ECOGAP-3) — *added 2026-12-26* |
| `bridge.py`, `nodus_memory_bridge.py`, `native_bridge.py` | Memory bridge helpers; the Nodus memory bridge; the native crate loader — *added 2026-12-26* |
| `memory_helpers.py` | Shared memory enrichment — *added 2026-12-26* |
| `memory_path_backfill.py`, `cascade_cleanup.py` | Operator-run backfill (MEM-PATH-NULL-1); one-time cleanup (RT-MEMTXN-LEAK-1) — *added 2026-12-26* |
| `embedding_service.py` | OpenAI embedding API calls — CORE RUNTIME |
| `embedding_jobs.py` | Embedding batch job management — CORE RUNTIME |
| `memory_address_space.py` | MAS path query (`/memory/{tenant}/{ns}/{type}/{id}`) — PLATFORM SUPPORT |
| `memory_scoring_service.py` | Retrieval ranking (impact score, usage, causal depth) — PLATFORM SUPPORT |
| `memory_capture_engine.py` | Post-execution memory signal capture — PLATFORM SUPPORT |
| `native/` | Rust native scorer bridge (optional perf path via Maturin) — PLATFORM SUPPORT |

---

## AINDY/nodus/

**Tag: CORE RUNTIME**

Nodus stdlib and runtime adapter. All flow execution goes through Nodus.

| Module / Sub-package | Notes |
|---|---|
| `runtime/` | Nodus runtime bindings for the execution context |
| `stdlib/memory.nd` | Nodus stdlib memory primitive |

No extraction candidates. Nodus coupling is a documented architectural decision.

---

## AINDY/platform_layer/

**Tag: PLATFORM SUPPORT** (majority) with execution-critical subset

This is the most heterogeneous package in the repo. Splitting it is a Phase 3 goal.
The execution-critical subset is marked below.

### Execution-critical subset (closer to CORE RUNTIME)

| Module | Notes |
|---|---|
| `deployment_contract.py` | Deployment profile semantics; enforces runtime-only vs full |
| `bootstrap_contract.py` | Boot contract enforcement |
| `bootstrap_graph.py` | Startup dependency graph |
| `extension_abi.py` | Extension ABI surface |
| `extension_boundary.py` | Extension isolation boundary |
| `extension_capabilities.py` | Extension capability grants |
| `extension_policy.py` | Extension execution policy |
| `extension_execution_model.py` | Extension execution model enforcement |
| `extension_worker.py` | Extension process worker |
| `sandbox_runner.py` | Sandbox profile selection and runner dispatch |
| `sandbox_certification.py` | Sandbox capability reporting (`aindy-runtime sandbox`) |
| `health_service.py` | Provides `/health` and `/ready` implementation |
| `metrics.py` | Prometheus metrics registry |
| `otel.py` | OpenTelemetry trace + meter provider setup |
| `genai_telemetry.py` | GenAI semconv spans/metrics at the three seams — `llm_operation` (the meter lives inside it), `tool_operation`, `agent_operation` (OTEL-GENAI-SEMCONV-1) |
| `rate_limiter.py` | Per-tenant rate enforcement |
| `registry.py` | Plugin/callback registration |
| `registry_contracts.py` | Typed registry contracts |
| `runtime_callback_host.py` | Subprocess isolation for registered callbacks |
| `runtime_callback_worker.py` | Subprocess callback runner |
| `runtime_compatibility.py` | Compatibility metadata for cross-repo version checks |
| `public_contract.py` | Declared public surface |

### Platform support (operational / convenience)

| Module | Notes |
|---|---|
| `scheduler_service.py` | APScheduler maintenance jobs (TTL cleanup, stale log cleanup) |
| `system_state_service.py` | System-wide state queries |
| `node_registry.py` | Node type registry for the operator panel |
| `platform_loader.py` | Platform module loader |
| `plugin_host.py` | Plugin host process management |
| `plugin_artifacts.py` | Plugin artifact storage |
| `agent_plugin_contracts.py` | Agent plugin type contracts |
| `api_key_service.py` | API key lifecycle (create/revoke/validate) |
| `app_runtime.py` | App-layer runtime shim |
| `async_execution_context.py` | Async execution context helpers |
| `async_job_service.py` | Async job management |
| `cache_backend.py` | Redis cache backend |
| `domain_health.py` | Domain-level health aggregation |
| `event_service.py` | Platform event dispatch helpers |
| `event_trace_service.py` | Event trace storage |
| `external_call_service.py` | External HTTP call wrapper |
| `extension_provenance.py` | Extension provenance tracking |
| `extension_provenance_inventory.py` | Provenance inventory |
| `extension_runtime_api.py` | Extension runtime API helpers |
| `extension_runtime_inventory.py` | Extension inventory |
| `kernel_proc_reader.py` | Kernel process reader |
| `log_config.py` | Logging configuration |
| `memory_runtime.py` | Memory subsystem runtime shim |
| `nodus_script_store.py` | Nodus script persistence (operator panel) |
| `recovery_jobs.py` | Post-crash recovery job scheduling |
| `response_adapters.py` | Response shaping adapters |
| `runtime_agent_defaults.py` | Default agent configuration |
| `trace_context.py` | Distributed trace context propagation |
| `user_ids.py` | User ID resolution helpers |

### Not yet sorted — *added 2026-12-26*

These modules were missing from the map. They are listed but not yet placed in either
subset above.

| Module | Notes |
|---|---|
| `leadership.py` | Lease election and fence (LEASE-1, LEASE-FENCE-1) |
| `job_recovery.py` | Thread-mode async-job crash recovery |
| `llm_client.py`, `llm_budget.py`, `token_meter.py`, `provider_keys.py` | LLM client base and circuit refusal; token governor; token meter; whose key pays (FR-59) |
| `openai_client.py`, `deepseek_client.py`, `anthropic_client.py`, `azure_openai_client.py` | Provider clients (see the note below) |
| `mcp_server.py`, `mcp_client.py`, `mcp_oauth.py` | MCP interop, server and client side, and the MCP OAuth endpoint (ECOGAP-4, FR-66) |
| `egress_guard.py`, `fs_guard.py`, `outbound_http.py` | Socket egress guard; isolated-tool filesystem scope; shared outbound HTTP client |
| `connector_service.py` | Outbound connector dispatch (FR-1) |
| `extension_signing.py`, `secret_broker.py` | Signed plugin bundles; just-in-time secrets broker |
| `email_channel.py` | Outbound email for runtime-owned flows (FR-6) |
| `watcher_service.py`, `watcher_contract.py` | Watcher signal query (dispatches the app's `sys.v1.watcher.query`); signal validation |
| `support_metrics_service.py` | Aggregate observability and support metrics |

### Notes on LLM clients

`llm_client.py`, `openai_client.py`, `deepseek_client.py` (and, since ECOGAP-3 Phase 2,
`anthropic_client.py` and `azure_openai_client.py`) are the runtime's internal
clients for calling the model providers directly — used for embedding generation and
LLM completions as part of the execution path. They are not candidates for extraction
to `aindy-sdk`: the SDK wraps the runtime API for external consumers; these wrap external
AI APIs for the runtime's own use. They are correctly in `platform_layer/` as internal
runtime dependencies on external services.

---

## AINDY/routes/

**Tag: MIXED** — tagged per router

### Core Runtime routes (define execution or runtime contracts)

| Router | Tag | Justification |
|---|---|---|
| `health_router.py` | CORE RUNTIME | `/health`, `/ready` — runtime readiness contract |
| `version_router.py` | CORE RUNTIME | `/api/version` — runtime metadata contract |
| `auth_router.py` | CORE RUNTIME | Issues JWTs required for all authenticated execution paths |
| `flow_router.py` | CORE RUNTIME | Flow execution contract. Mounted under `/platform` (`PLATFORM_ROUTERS`); also at the root only with `AINDY_ENABLE_LEGACY_SURFACE` |
| ~~`agent_router.py`~~ | — | *Corrected 2026-12-26:* **not mounted.** Its docstring says it is deprecated and plugin-owned; the app's `apps/agent/routes/agent_router.py` is the live one (AGENT-ROUTER-MIRROR-1) |
| `memory_router.py` | CORE RUNTIME | Memory read/write required for execution correctness |
| `coordination_router.py` | CORE RUNTIME | Multi-agent coordination (execution-critical path) |

### Platform support routes (operational, not execution contracts)

| Router | Tag | Justification |
|---|---|---|
| `db_verify_router.py` | PLATFORM SUPPORT | DB connectivity check; operator tool, not execution contract |
| `observability_router.py` | PLATFORM SUPPORT | Scheduler/system status; operational telemetry |
| ~~`memory_metrics_router.py`~~, ~~`memory_trace_router.py`~~ | — | *Corrected 2026-12-26:* **not mounted.** `routes/__init__.py` records both as moved to the plugin layer, and the app mounts its own copies (`apps/memory/routes/`). The runtime files are unmounted leftovers |
| `provider_keys_router.py` | PLATFORM SUPPORT | A user's own provider keys (FR-59) — *added 2026-12-26* |
| `mcp_grants_router.py` | PLATFORM SUPPORT | A user's connected MCP apps (FR-66) — *added 2026-12-26* |
| `automation_router.py` | PLATFORM SUPPORT | `/automation/logs` for the operator panel — *added 2026-12-26* |
| `path_params.py` | PLATFORM SUPPORT | Validated path-parameter types (FR-25) — *added 2026-12-26* |
| `platform/admin_router.py` | PLATFORM SUPPORT | Admin routes, mounted separately in `routing.py` — *added 2026-12-26* |
| `platform/agents_router.py` | PLATFORM SUPPORT | User-owned agent registration (FR-12) — *added 2026-12-26* |
| `platform/effects_router.py` | PLATFORM SUPPORT | Resolve `unknown` effects (EFFECT-OUTCOME-UNKNOWN-1) — *added 2026-12-26* |
| `platform/schemas.py`, `platform/nodus_shared.py` | PLATFORM SUPPORT | Request schemas (where ABI versions are validated); shared Nodus route helpers — *added 2026-12-26* |
| `platform_router.py` | PLATFORM SUPPORT | Operator panel router aggregate |
| `platform/flows_router.py` | PLATFORM SUPPORT | Operator flow management |
| `platform/keys_router.py` | PLATFORM SUPPORT | API key management |
| `platform/nodes_router.py` | PLATFORM SUPPORT | Node registry queries |
| `platform/nodus_router.py` | PLATFORM SUPPORT | Nodus script management |
| `platform/nodus_flow_router.py` | PLATFORM SUPPORT | Nodus flow triggers |
| `platform/nodus_schedule_router.py` | PLATFORM SUPPORT | Nodus schedule management |
| `platform/platform_ops_router.py` | PLATFORM SUPPORT | Operator ops (scheduler status, restart, etc.) |
| `platform/queue_router.py` | PLATFORM SUPPORT | Queue inspection |

### Extraction candidates in routes

| Router | Tag | Notes |
|---|---|---|
| `watcher_router.py` | PLATFORM SUPPORT | Signal ingestion for the watcher client; triggers flows |
| `platform/webhooks_router.py` | Review | Webhook management; convenience surface, not execution-critical |

---

## AINDY/services/

**Tag: PLATFORM SUPPORT**

| Module | Notes |
|---|---|
| `auth_service.py` | bcrypt password hashing, JWT issuance, key ring management |

Auth is required for security but not the execution nucleus.
If the auth surface ever migrates to a dedicated auth service, this is the extraction unit.

---

## AINDY/schemas/

**Tag: PLATFORM SUPPORT**

| Module | Notes |
|---|---|
| `auth_schemas.py` | Pydantic schemas for auth request/response bodies (*corrected 2026-12-26: was listed as `auth.py`*) |

---

## AINDY/auth/

**Tag: PLATFORM SUPPORT**

| Module | Notes |
|---|---|
| `api_key_auth.py` | Platform API-key scope constants (`Scopes`) and watcher-only detection. Key validation itself is in `services/auth_service.py` (*corrected 2026-12-26: was "`api_key_middleware.py` (or equivalent)"*) |

Security enforcement belongs at the runtime boundary but is platform support, not execution nucleus.

---

## AINDY/apscheduler/

**Tag: PLATFORM SUPPORT**

*Corrected 2026-12-26:* this said the package holds the APScheduler implementations the
engine delegates to. It doesn't. Its docstring is *"Minimal APScheduler compatibility layer for
tests"*. Production imports the real `apscheduler` (pinned in `pyproject.toml`). Under
`pythonpath = . AINDY`, every test's `import apscheduler` resolves to this shim instead. Grow the
shim to match the guard (`test_apscheduler_shim_parity.py`). It ships in the wheel but is not
imported in production.

---

## AINDY/utils/

**Tag: PLATFORM SUPPORT**

| Module | Notes |
|---|---|
| Text utilities, sanitize, normalize_encoding, UUID helpers | Cross-cutting utility; no runtime-specific logic |

---

## AINDY/worker/

**Tag: PLATFORM SUPPORT**

| Module | Notes |
|---|---|
| `worker_loop.py` | Background worker process main loop |
| `health_server.py` | Worker health HTTP server |
| `memory_ingest_worker.py` | Memory embedding queue consumer |
| `metric_writer_worker.py` | Metric flush worker |
| `__main__.py` | Production worker entrypoint — *added 2026-12-26* |

Required for production memory ingestion and metric write buffering.
Not inline execution; these are operational support processes.
*Corrected 2026-12-26:* the "0% test coverage" note is stale. `tests/unit/test_worker_processes.py`
covers the worker lifecycles.

---

## AINDY/watcher/

**Tag: PLATFORM SUPPORT**

The watcher is an intentional product component, not legacy spillover. It runs as a
**separate client process** on the user's machine, polls the active OS window at a
configurable interval (`poll_interval`, default 5s), classifies the activity as
WORK / COMMUNICATION / DISTRACTION / IDLE / UNKNOWN, tracks session state transitions
(session_started, focus_achieved, distraction_detected, session_ended, heartbeat),
and emits batched signals to the runtime via `POST /watcher/signals`.

The runtime side (`watcher_router.py`) runs incoming signals through
`execute_with_pipeline_sync` and triggers `run_flow("watcher_signals_receive", ...)`,
meaning watcher signals are a flow-triggering event source. The query path uses
`SyscallDispatcher.dispatch("sys.v1.watcher.query", ..., capabilities=["watcher.query"])`.

**Client code location (2026-06-03):** The watcher client process
(`classifier.py`, `window_detector.py`, `session_tracker.py`, `signal_emitter.py`,
`config.py`, `watcher.py`) was extracted to `aindy_sdk/watcher/` in the `aindy-sdk`
repo. Run with `python -m aindy_sdk.watcher.watcher`.

**What remains in this package:** Only `constants.py` — the authoritative signal type
and activity type definitions that `watcher_router.py` and `watcher_contract.py`
import for server-side validation.

~~**0% test coverage is a gap**~~ (*stale 2026-12-26: `test_watcher_*` and the FR-70 tests now cover the router side*), not a design signal — the integration path
(watcher client → runtime API → flow engine) is the hard part to test.

| Module | Notes |
|---|---|
| `constants.py` | Signal type and activity type enumerations (server authority) |

---

## AINDY/plugins/nodes/

**Tag: LEGACY SPILLOVER → EXTRACTION CANDIDATE (empty)**

Empty directory. If plugin nodes are ever implemented they should live in
`aindy-apps-monolith` or a plugin package, not in the runtime itself.
The directory can be removed once confirmed unused by any install path.

---

## AINDY/platform/ (dist)

**Tag: PLATFORM SUPPORT**

Compiled SPA bundle served by `_SPAStaticFiles` at `/platform`. The runtime serves
it (deployment responsibility); `aindy-ui-kit` authors it. See `RUNTIME_BOUNDARY.md`
for the platform SPA ownership clarification.

---

## AINDY/domain/ and AINDY/modules/

**Tag: LEGACY SPILLOVER → EXTRACTION CANDIDATE (empty)**

> **Resolved — verified 2026-08-13: both directories no longer exist.** The recommendation
> below was carried out. The section is kept because `EXECUTION_CONTRACT.md` still refers to
> `domain.task_services`, `domain.genesis_ai`, `domain.masterplan_factory` and
> `modules.deepseek.*`; all of those are `aindy-apps-monolith`, and this is where that is
> recorded.

Both directories were empty stubs. No Python modules, no `__init__.py` detected.
These should be removed — they carry zero runtime value and create confusion
about planned-but-nonexistent surfaces.

---

## AINDY/Tools/authorship/

**Tag: LEGACY SPILLOVER**

> **Resolved — verified 2026-08-13: `AINDY/Tools/authorship/` no longer exists.**

Developer authorship tooling committed into the runtime package directory.
This is not runtime infrastructure and should not be in the installed wheel.
Belongs in a dev-tools repo or `.gitignore`d build artifact location.

---

## AINDY/scripts/nodus/

**Tag: LEGACY SPILLOVER**

Contains sample/test Nodus script files (`dup-script.nodus`, `stored-script.nodus`,
`test-script.nodus`; *2026-12-26:* also `daily_briefing.nodus`, `verify_1_0_1.nodus`,
`wait_resume.nodus`). These are development artifacts, not runtime infrastructure.
Should live in `tests/fixtures/` or a dedicated samples directory, not in `AINDY/`.

---

## AINDY/grep.bat

**Tag: LEGACY SPILLOVER**

Developer utility batch script in the package root. Should not be committed here.

---

## Summary

| Tag | Key packages |
|---|---|
| **CORE RUNTIME** | `kernel/`, `core/`, `runtime/`, `db/`, `nodus/`, `agents/`, `memory/` (ingest/persistence core), plus `main.py`, `startup.py`, `routing.py`, `runtime_only.py`, `middleware.py`, `exception_handlers.py`, `config.py` |
| **PLATFORM SUPPORT** | `auth/`, `services/`, `schemas/`, `utils/`, `apscheduler/`, `worker/`, `watcher/` (client process), `platform/dist`, `platform_layer/` (majority) |
| **LEGACY SPILLOVER** | `domain/` (empty), `modules/` (empty), `plugins/nodes/` (empty), `Tools/authorship/`, `grep.bat`, `scripts/nodus/` |
| **EXTRACTION CANDIDATES** | Empty stubs (`domain/`, `modules/`, `plugins/nodes/`) → delete; `platform/webhooks_router.py` → review |

---

## Boundary Validation Notes

These findings either validate or challenge the claims in `RUNTIME_BOUNDARY.md`.

**Validates — kernel, core, runtime, db, nodus are cleanly substrate.**
No boundary leakage found. These packages contain nothing that belongs in SDK or app layers.

**Validates — watcher is intentional platform support, not legacy.**
The watcher runs as a separate client process, feeds signals through the execution
pipeline via `execute_with_pipeline_sync`, and can trigger flows. `watcher_service.py`
routes queries through SyscallDispatcher with `watcher.query` capability. *(2026-12-26: that
syscall and the ingest flow are app-registered — WATCHER-FLOW-OWNERSHIP-1. The "0% coverage"
remark is stale.)*

**Corrects earlier assumption — LLM clients are internal runtime dependencies, not SDK material.**
`platform_layer/llm_client.py`, `openai_client.py`, `deepseek_client.py` (plus
`anthropic_client.py` and `azure_openai_client.py`) are the runtime's
own HTTP clients for calling the model providers. `aindy-sdk` wraps the runtime API for
external consumers; it does not and should not wrap the runtime's internal AI service calls.
These stay in `platform_layer/`.

**New finding — empty stubs create false surface area.**
`domain/`, `modules/`, and `plugins/nodes/` are empty. They suggest planned expansion
that never happened. Deleting them removes the implied promise of future surfaces.

**Validates — platform_layer/ split is the key Phase 3 challenge.**
The execution-critical subset within platform_layer (deployment contract, extension ABI,
sandbox runner, health service) is deeply intertwined with the platform support subset
(LLM clients, scheduler service, watcher shims). Splitting this package cleanly is the
highest-complexity boundary work in Phase 3.

**Challenge — agent/presentation.py and memory scoring are borderline.**
`agents/agent_runtime/presentation.py` shapes API responses rather than driving execution.
`memory/memory_scoring_service.py` and `memory_capture_engine.py` are above the execution
nucleus. These are the first modules to review if the agent or memory boundary is ever narrowed.
