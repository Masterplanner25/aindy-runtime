---
title: "Runtime Behavior"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime Behavior

This document describes the current runtime behavior of the FastAPI backend as implemented in `AINDY/main.py`.

> **Re-verified 2026-12-26.** Corrected inline:
> - **§1 startup:** this list is now the 15 numbered phases in `AINDY/startup.py::lifespan`.
>   `main.py` delegates to that function.
> - **§4.1 retry:** the doc said all retry defaults have `backoff_ms=0`. Four policies declare
>   200–500 ms, and nothing applies it (RETRY-BACKOFF-1).
> - **§5:** the `POST /auth/register` signup seeding, `identity.created`,
>   `health.readiness.completed` and `RippleEdge` describe the pre-split monolith. None of them
>   is in this runtime.
> - **§6 shutdown:** six services are stopped now, not two.
> - **Request metrics:** written by a batched background writer, not a per-request session.
>
> Several bullets name app-domain routes (Task, Genesis, ARM, Research, …). Those are
> `aindy-apps-monolith` and are kept as history.

## 1. Application Startup Flow
- Entry point is `AINDY/main.py`.
- The FastAPI app is created with a single `lifespan` context manager. Deprecated `@app.on_event("startup")` handlers are no longer used.
- Startup sequence (*corrected 2026-12-26*: the lifespan lives in `AINDY/startup.py`, and
  `main.py`'s `lifespan` delegates to it; these are its numbered phases):
  1. Validate startup configuration and deployment-profile guards (`SECRET_KEY`, Redis,
     event bus), then start OpenTelemetry and select the cache backend (`AINDY_CACHE_BACKEND`).
  2. *(Phase 3)* Initialise MongoDB; record a degraded state if Mongo is optional and down.
  3. *(Phase 4)* Validate the queue backend and worker capacity. Fail fast in production if
     distributed execution would fall back to in-memory.
  4. *(Phase 4.5)* Reset tenant concurrency counters left over from the previous process.
  5. *(Phase 5)* Bootstrap or validate the runtime-owned schema (`AINDY_ENFORCE_SCHEMA`,
     `AINDY_SCHEMA_RECONCILE`).
  6. *(Phases 5.5–5.7)* Promote `AINDY_BOOTSTRAP_ADMIN_EMAIL` to admin (grant-only), seed the
     system agents, and report the outbound-email route (warn-only).
  7. *(Phase 6)* Bootstrap the development API key state.
  8. *(Phase 7)* Start background services and decide the background role. APScheduler runs
     on the leader only: the `background_task_leases` holder for `lease-elected` profiles, the
     local process for `in-process` (`single-instance`).
  9. *(Phases 8–9)* Register syscall handlers, flow nodes and flows.
  10. *(Phase 10)* Restore dynamic platform registrations from the DB. An incomplete restore
      is an explicit unsafe degraded state.
  11. *(Phase 11)* Validate router execution boundaries (the route-execution guard).
  12. *(Phase 12)* Recover stuck runs.
  13. *(Phase 13)* Start the event-bus subscriber and record whether WAIT/RESUME
      propagation is cross-instance or local-only.
  14. *(Phase 14)* Rehydrate waiting state and drain buffered events. Fail fast in
      production if this can't complete safely.
  15. *(Phase 15)* Run startup hooks, then publish the startup-complete state.
- Router registration occurs through the route modules under `AINDY/routes/` and the runtime registry wiring.
- `main.py` now serves only the root route directly; domain endpoints are router-backed.

## 2. Background Task Lifecycle
- Background execution is no longer driven by daemon threads in `main.py`.
- Background leadership is determined by deployment profile.
- The leadership mode depends on deployment profile:
  - `single-instance` -> `in-process` (local process; no lease)
  - `distributed-api` -> `lease-elected`
  - `distributed-worker` -> `lease-elected`
- For `lease-elected` profiles, leader election is enforced by an atomic claim on the `background_task_leases` table (`AINDY/platform_layer/leadership.py`, LEASE-1). Each electing process runs a `BackgroundLeadershipElector` that renews the lease on a heartbeat within a TTL; a follower takes over within one TTL of a leader's death, and a leader that loses the lease stands its scheduler down to prevent split-brain. The lease is released on graceful shutdown.
- Only the lease leader starts APScheduler jobs; a missing APScheduler dependency means background jobs are disabled but the API remains responsive for tests or constrained environments.
- Lease timestamps are normalized to timezone-aware UTC in Python before comparison or persistence.
- **Fencing (LEASE-FENCE-1, 2026-09-16).** The lease row carries a monotonic `fence` (1 on first
  claim, unchanged on renew, +1 on every takeover). Expiry bounds how long two leaders coexist;
  it does nothing about what a stale leader *writes* before its next tick, and a job already
  running keeps running as leader. So the two leader-only jobs whose re-run is not harmless —
  `recover_orphaned_approved_runs` (re-dispatches `execute_run`, whose entry guard assumes one
  leader) and `deferred_async_job_retry` (re-dispatches a handler) — call
  `assert_lease_fence(db, background_leader_fence())` inside their own transaction before the
  write. It reads the row `FOR SHARE`: a takeover's `FOR UPDATE` blocks until the job commits,
  and a takeover that already committed leaves a higher fence, so the stale leader is refused
  (`LeaseFenceLost`, counted on `aindy_lease_fence_refusals_total{job}`) rather than asked to
  notice. The other jobs are deliberately unfenced (idempotent, or process-local); the
  in-process profile holds no lease and the check is skipped there.
- Scheduler lifecycle:
  - startup: `emit_event("system.startup")` -> determine leader/follower role -> `scheduler_service.start()` on leader only
  - shutdown: `emit_event("system.shutdown")` -> `scheduler_service.stop()`
- This prevents follower instances from starting duplicate background schedulers.
- **`system_events` retention (SYSEVENT-RETENTION-1, 2026-09-16)** — a leader-only job,
  registered only when `AINDY_SYSEVENT_RETENTION` is `report` or `prune` (unset = no job, the
  pre-existing behaviour). Retention is a class per event *type* (`audit` never by age;
  `operational` 90 d; `keepalive` 7 d; both overridable), seeded by the runtime and extended by
  the app via `register_event_retention`; an unclassified type is kept. **The job prunes leaves
  only**: a row referenced by `parent_event_id`, `agent_events.system_event_id`,
  `memory_nodes.source_event_id`/`root_event_id`, or either end of an `event_edges` row is never
  eligible — the first four because the FK would refuse the delete, the last because it would
  *not* (`CASCADE`) and the causal graph would silently lose the edge. Committed batches; per-type
  log lines and `aindy_system_events_pruned_total{type}`; `aindy_system_events_unclassified_rows`
  is the pressure to classify. Module: `AINDY/core/system_event_retention.py`.

## 3. Database Session Lifecycle
- Per-request SQLAlchemy sessions are provided by `get_db()` in `AINDY/db/database.py`.
- Startup and shutdown logic in `main.py` uses explicit `SessionLocal()` blocks with `try/finally`.
- Request metrics middleware hands each `RequestMetric` to a batched background writer (`AINDY/core/request_metric_writer.py`: a 10,000-entry queue flushed every 5 s in batches of 200). It is stopped on shutdown. *Corrected 2026-12-26:* this said the middleware opens its own short-lived session per request.
- MongoDB uses a process-level client singleton in `AINDY/db/mongo_setup.py`; shutdown now attempts to close the client in the lifespan shutdown path.
- `/health` now includes `runtime_conditions`, which lists active degraded runtime states with a concrete classification:
  - `safe_degraded`
  - `unsafe_degraded`
  - `startup_fatal`
- when `AINDY_TRUST_EXTERNAL_PYTHON_EXTENSIONS=true`, the runtime records
  `external_python_override_enabled` as an explicit operator-visible degraded
  condition. This now marks a legacy configuration flag; third-party Python
  still does not import into the runtime process and must execute through the
  isolated plugin-host boundary.
- Runtime state also reports:
  - `process_role`
  - `deployment_profile`
  - `deployment_profile_source`
  - `background_leadership_mode`
- `/api/version`, `/health`, and `/ready` now publish trusted-Python execution
  state explicitly:
  - manifest bootstrap modules loaded into the interpreter
  - declarative manifest extension registrations loaded without bootstrap code
  - bootstrap registrations those modules published
  - trusted dynamic plugin nodes
  - per-owner-class counts distinguishing runtime-owned from first-party app-owned code
- This reporting is for operator auditability only. It does not create an
  isolation boundary or downgrade trusted Python to untrusted execution.
- External third-party plugin nodes now run with explicit runtime capabilities:
  - default runtime capabilities: none
  - no live DB/session/runtime objects are passed into the isolated worker
  - internal `AINDY.*` imports are blocked except the runtime-owned extension API
  - outbound network is blocked unless `outbound.http` is granted
- `/ready` now fails when required infrastructure is down or when any active runtime condition is classified as `unsafe_degraded` or `startup_fatal`.
- The external Python override is intentionally not treated as a dependency
  failure by itself, but it remains visible in `/ready` and `/api/version`.
- In production, startup now fails closed if external Python override is enabled
  without `AINDY_ACK_UNSANDBOXED_EXTERNAL_PYTHON=true`.
- See `docs/operations/DEGRADED_RUNTIME_MODES.md` for the current degraded-mode contract.
- See `docs/operations/DEPLOYMENT_PROFILES.md` for the supported deployment topology contract.

## 3.1 Runtime-Owned Schema Contract
- The extracted runtime no longer depends on repo-root `alembic.ini` or
  monolith migration scripts to make its own tables available.
- `AINDY/db/schema_contract.py` is the runtime-owned schema authority.
- The contract is derived from packaged runtime ORM models under
  `AINDY/db/models/` plus runtime memory persistence tables.
- Startup and worker boot classify runtime-owned schema into four states:
  - `blank_bootstrap`
  - `compatible`
  - `upgrade_required`
  - `incompatible_manual`
- Blank databases are bootstrapped automatically from packaged metadata.
- Already-initialized schemas are never mutated implicitly.
- `upgrade_required` means the runtime has detected an additive-safe reconcile
  path, but it still requires explicit operator intent through
  `AINDY_SCHEMA_RECONCILE=true`.
- `incompatible_manual` means the runtime found unsafe drift such as type,
  nullability, or primary-key mismatch and will fail closed.
- `/health` exposes `schema_state`, whether reconcile is supported, and the
  operator action the runtime expects.
- `/health` and `/ready` now also expose `schema_drift_classes`,
  `schema_remediation_categories`, and whether offline migration is required.
- `/health` and `/ready` also expose:
  - `schema_inspection`
  - `schema_contract`
  These provide the exact inspection entrypoint and the current runtime-owned
  schema contract export for operator tooling.
- See `docs/runtime/SCHEMA_LIFECYCLE.md` for the operator workflow.

## 4. Execution Registration
- Canonical flow execution is registered during startup from `runtime.flow_definitions`.
- *Note 2026-12-26:* task, genesis and watcher-ingest flows are registered by
  `aindy-apps-monolith`, not by this runtime. For the watcher route this dependency is
  WATCHER-FLOW-OWNERSHIP-1.
- The flow engine is a first-class runtime component and is not a side utility.
- Current execution-facing domains route through flows and/or orchestrators rather than ad hoc route logic:
  - task
  - memory execution
  - genesis message handling
  - watcher ingest
  - agent runtime

## 4.1 Unified Retry Policy
- All retry decisions across flow, agent, async-job, and Nodus scheduled execution are now resolved through `core/retry_policy.py`.
- `RetryPolicy` is a frozen dataclass: `max_attempts`, `backoff_ms`, `exponential_backoff`, `high_risk_immediate_fail`.
- `resolve_retry_policy(execution_type, ...)` is the single resolver. Hardcoded values in `flow_engine`, `nodus_adapter`, and `async_job_service` have been replaced with calls to the resolver.
- Per-run node overrides: `run_nodus_script_via_flow(node_max_retries=N)` injects `flow["node_configs"]["nodus.execute"]["max_retries"] = N`. The flow engine reads this at the retry gate via `resolve_retry_policy(node_max_retries=...)`. The shared `NODUS_SCRIPT_FLOW` constant is never mutated.
- Every `ExecutionUnit` carries `extra["retry_policy"]` (JSONB) populated by `require_execution_unit()` at gate time. *Note 2026-12-26:* nothing reads it. It ignores per-node and per-job overrides and labels agent units high-risk (RETRY-EU-METADATA-1). Don't treat it as the effective policy.
- Current defaults (`core/retry_policy.py`):
  - Flow nodes: `max_attempts=3`, `backoff_ms=200`, exponential
  - Agent low/medium risk: `max_attempts=3`, `backoff_ms=200`, exponential
  - Agent high risk: `max_attempts=1`, `backoff_ms=0`, `high_risk_immediate_fail=True`
  - Async jobs: `max_attempts=1` (no retry by default), `backoff_ms=500`
  - Nodus scheduled: `max_attempts=3`, `backoff_ms=300`, overridable per `NodusScheduledJob.max_retries`
- *Corrected 2026-12-26:* this said all policies have `backoff_ms=0`. Four declare a backoff,
  but **no retry loop applies it**: `_sleep_before_retry` has no callers, so retries are still
  immediate (RETRY-BACKOFF-1). `/platform/flows` reports the declared value.
- See `docs/runtime/RETRY_POLICY.md` for full data-flow diagrams and per-path behavior.

## 5. Middleware, Logging, and Error Handling
- Rate limiting is enabled via SlowAPI middleware.
- CORS is explicit-origin only via `ALLOWED_ORIGINS`; wildcard origins are not used.
- Request logging:
  - request-scoped `trace_id` and request IDs are generated per request
  - `X-Trace-ID` and `X-Request-ID` are added to every response
  - request completion is logged as JSON
  - `RequestMetric` rows are persisted for observability
- `SystemEvent` is the canonical durable ledger for core execution and observability, but some subsystems still retain parallel domain-specific durable records such as `AgentEvent`, `FlowHistory`, and async automation logs.
- `SystemEvent` propagation now carries `trace_id`, `parent_event_id`, and `source`, allowing parent -> child reconstruction across core execution paths.
- **OpenTelemetry spans (OTEL-GENAI-SEMCONV-1, 2026-09-16).** Five span kinds: `syscall.{name}`
  (dispatcher), `async_job.{task}`, and the three GenAI semantic-convention operations —
  `chat {model}` around every provider call (`gen_ai.provider.name`, `gen_ai.request.model`,
  `gen_ai.usage.input_tokens`/`output_tokens`, `gen_ai.response.model`, finish reasons;
  `enduser.id` and `gen_ai.conversation.id` from the attribution scope), `execute_tool {tool}`
  around the actual invocation in `execute_tool` (refusals get no span — they are error
  envelopes the caller already sees), and `invoke_agent {agent_type}` with exactly the
  attribution scope's lifetime in `execute_run`, under which the other two nest. Attribute
  keys are read from the pinned `opentelemetry-semantic-conventions` package, never typed.
  **The token meter lives inside the `chat` span** (`LlmOperation.record`), so a provider
  client cannot meter without tracing; the derived census in `test_token_meter.py` asserts one
  shape. GenAI metrics (`gen_ai.client.token.usage`, `gen_ai.client.operation.duration`) are
  emitted through a `MeterProvider` beside the `TracerProvider`, over the same OTLP endpoint,
  and never replace the Prometheus `aindy_llm_*` counters the governor and soak harness read.
  No prompt/completion content is placed on any span (a test guards it). `enduser.id` is the
  caller-identity key on syscall spans; `user.id` was emitted beside it for one release (2.20.0)
  and dropped in 2.21.0 (DEC-036).
  **On the `nodus_vm` backend (FR-35, 2026-09-17)** a tool step's LLM call runs in the Nodus
  worker, which has no exporter: its usage rides the worker reply as a fourth deferred
  collection (`llm_usage`, beside `memory_writes` / `emitted_events` / `simulated_effects`)
  and the parent records it under the reply's explicit subject (`run_id` / `execution_unit_id`
  / `user_id`) and replays the `chat {model}` span with the worker's timestamps, marked
  `aindy.deferred`. The worker counts nothing itself — deferral replaces observation, or a
  Redis-backed deployment would count every guest call twice. The governor's *reserve* still
  runs in the worker under the forwarded attribution scope; it is real only with a
  Redis-backed resource manager.
- ~~`RippleEdge` rows are now created from `SystemEvent` parentage~~ — *corrected 2026-12-26:* there is no `RippleEdge` in this runtime. Causal links between events are `event_edges` rows (`AINDY/db/models/event_edge.py`). Event-to-memory links are `memory_nodes.source_event_id` / `root_event_id`.
- Required execution lifecycle events are emitted on core execution paths.
- *(Pre-split; these domains are `aindy-apps-monolith`.)* Research, LeadGen, Freelance, Agent, Automation, Task, Goals, and Genesis route executions now share the centralized execution wrapper (`core/execution_service.py`) or pass through canonical execution envelopes that standardize `trace_id`, lifecycle events, and response shape.
- Auth, Analytics, ARM, Main-calculation, and Memory routes now also pass through the lighter route-layer execution pipeline in `core/execution_pipeline/` (a package) / `core/execution_helper.py`, which preserves existing route response shapes while adding request-level trace/event handling.
- Required outbound lifecycle events are emitted for instrumented external interactions through `platform_layer/external_call_service.py`.
- Successful non-flow operational paths now also emit durable events where implemented, including:
  - `health.liveness.completed` — **a digest, not a snapshot, and not one per probe (FR-18, 2026-08-22).**
    It carries status, degraded domains, warnings and a fingerprint of the posture blobs, and is
    persisted only when that fingerprint changes, on the first probe after boot, or once per
    `AINDY_HEALTH_LIVENESS_EVENT_INTERVAL_SECONDS` (default 1h). It previously persisted the whole
    26-key health response on **every** probe; driven by a container healthcheck timer rather
    than by traffic, that reached 99.6% of one deployment's database. The full snapshot is available from
    `GET /health/detail`; see `AINDY/core/health_liveness_signal.py`.
  - ~~`health.readiness.completed`~~, ~~`identity.created`~~ — *corrected 2026-12-26:* neither is emitted anywhere in `AINDY/`
  - `auth.register.completed`
  - `auth.login.completed`
  - `auth.password.changed` (payload carries the email only — never either password)
- `POST /auth/register` (*corrected 2026-12-26*) creates the user row, emits the required
  `auth.register.completed` event, sends the verification email, and returns a uniform
  **202 with no token**. It seeds nothing else.
  - Signup seeding (identity row, score, first memory node, initial agent run) is the app's.
    `apps/identity/bootstrap.py` registers an event handler on `auth.register.completed` that
    does it on its own session. A bare runtime does no seeding.
  - `auth_router.py` still has a module-level `initialize_signup_state = None` with no
    reader, left over from the in-process version.
- Async heavy-execution jobs now emit:
  - `execution.started` immediately on submission
  - `async_job.started` when the worker begins queued execution
  - `async_job.completed` or `async_job.failed` for queued worker outcome
  - `execution.completed` or `execution.failed` as the canonical execution ledger events
- Async execution has two transport modes, selected by `EXECUTION_MODE`:
  - `thread` (default for dev) - `ExecutionDispatcher` submits to an in-process `ThreadPoolExecutor`; no external dependencies. Hard cap: 100 concurrent jobs. `docker-compose.prod.yml` overrides this to `distributed` — thread mode is dev-only.
  - `distributed` - `ExecutionDispatcher` enqueues a `QueueJobPayload` to `core/distributed_queue.py`; one or more `worker/worker_loop.py` processes consume the queue. Trace context (`trace_id`, `eu_id`) is serialised into the payload and restored in the worker before execution, preserving the full syscall trace chain across the process boundary. Retry backoff, visibility timeout recovery, and a Dead Letter Queue are included; see [`DEPLOYMENT_PROFILES.md`](../operations/DEPLOYMENT_PROFILES.md).
- When the thread-mode queue is full (`QueueSaturatedError`), the autonomous trigger path (`submit_autonomous_async_job`) converts the submission to a 60-second deferred job instead of returning HTTP 503. Demand peaks are absorbed without surfacing errors to callers.
- High-impact execution outcomes can now auto-create Memory Bridge records with causal metadata (`source_event_id`, `root_event_id`, `causal_depth`, `impact_score`, `memory_type`).
- Embedding generation for newly captured memory is now asynchronous. Request paths persist the memory first with `embedding_status=pending`, enqueue background embedding work, and retrieval can fall back to non-embedding search while vectors are unavailable.
- Agent execution now performs pre-run memory recall and injects categorized context (`similar_past_outcomes`, `relevant_failures`, `successful_patterns`) before deterministic execution begins.
- Required `SystemEvent` persistence failures now attempt a fallback `error.system_event_failure` record and then raise fail-closed.
- Infinity loop decisions can now be memory-weighted in addition to KPI- and feedback-weighted, using ranked memory signals built before `run_loop()`.
- A canonical execution-envelope unification layer now exists at `core/execution_gate.py`. `require_execution_unit()` gates execution before dispatch at route entry points (non-fatal, idempotent). `to_envelope()` produces the shared `{eu_id, trace_id, status, output, error, duration_ms, attempt_count}` shape. Agent, automation, flow, and platform routes now embed `execution_envelope` in responses. Execution-envelope normalization remains incomplete for the app's Task, Genesis and ARM domain routes, which still return domain-only payloads. *(Corrected 2026-12-26: Watcher removed. The runtime's `POST /watcher/signals` adds `execution_envelope` to its result.)*
- Global exception handlers normalize responses for:
  - `HTTPException`
  - `RequestValidationError`
  - unhandled exceptions

## 6. Shutdown Behavior
- Shutdown is handled in the same `lifespan` context manager.
- Current shutdown actions (*corrected 2026-12-26*; in this order, sharing one
  `AINDY_SHUTDOWN_TIMEOUT_SECONDS` budget, each failure non-fatal):
  - emit `system.shutdown`
  - stop the background elector, releasing the lease so a standby takes over without waiting
    out the TTL
  - stop the async job service
  - stop the memory ingest queue (draining it)
  - stop the request-metric writer
  - stop APScheduler
  - stop the event bus
  - close the Mongo client
  - dispose the SQLAlchemy engine (outside test mode)
- This is materially different from the older daemon-thread model. The app now has an explicit shutdown path.

## 7. Runtime Risks That Still Exist
- External model calls are still synchronous in several request paths and can increase request latency.
- Mongo-backed features are optional unless `MONGO_REQUIRED=true`. When Mongo is optional and unavailable, the runtime now stays up in an explicitly degraded state instead of failing silently.
- Request metrics persistence is best-effort; failures are logged and swallowed.
- The app is still a monolith: API, scheduler leadership, orchestration, and some execution logic share the same process.
- Thread-mode queue cap (100 jobs; `AINDY_ASYNC_QUEUE_MAXSIZE` / `MAX_QUEUE_SIZE`) is a hard ceiling with no overflow; the autonomous submit path self-defers on saturation, but explicit-submit callers still receive `QueueSaturatedError`. Production deployments should use `EXECUTION_MODE=distributed` (enforced by `docker-compose.prod.yml`). See SYSMAX-1 in `TECH_DEBT.md`.
- Manifest bootstrap modules and trusted in-process dynamic plugin nodes remain
  trusted code execution, not sandboxed extensions. Third-party plugin nodes
  now execute through a subprocess boundary instead of being imported into the
  runtime process, and third-party manifest onboarding should use declarative
  manifest entries or runtime registration APIs instead of Python bootstrap.
  See
  `docs/runtime/EXTENSION_TRUST_MODEL.md`.
- Memory auto-link enrichment is now cross-dialect aware: PostgreSQL uses native tag containment, while SQLite/non-PostgreSQL verification falls back to Python-side tag filtering.
- Not every domain has a first-class execution-record model yet, even though trace propagation and `SystemEvent` coverage are much stronger.
