---
title: "Agent Runtime"
last_verified: "2026-12-25"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Agent Runtime


This document describes the agent runtime subsystem in `AINDY/agents/`. It
covers the execution contract, public API surface, capability enforcement model,
recovery behavior, and runtime-owned orchestration guardrails. For the app-layer Agentics feature (gap analysis,
completion roadmap, Nodus integration plan) see
`docs/architecture/AGENTICS.md` in **`aindy-apps-monolith`** (that repo, not this one).

> **Verified against source 2026-12-25.** Sections 2, 3 (routes), 4, 5, 6, 7 and 8 were rewritten:
> the HTTP surface is app-owned, recovery fails a run rather than resuming it, retries do not back
> off, and the event names were not the ones emitted. Findings filed as `AGENT-STATUS-CENSUS-1`,
> `RETRY-BACKOFF-1` and `AGENT-ROUTER-MIRROR-1` in `TECH_DEBT.md`.

Repository ownership:

- this document belongs to `aindy-runtime`
- app-enrichment planning belongs in the app's `docs/architecture/AGENTICS.md`
- the broader documentation split map lives in
  [Runtime Docset Boundary](../archive/RUNTIME_DOCSET_BOUNDARY.md)

The authoritative repo-split import boundary for app code lives in
[Runtime Public API Contract](./PUBLIC_API_CONTRACT.md). Treat that document as
the source of truth for which `AINDY.*` modules apps may import.

---

## 1. What the Agent Runtime Is

The agent runtime is a domain-agnostic execution subsystem in `AINDY/agents/`.
It owns:

- plan generation through a runtime-owned planner backend contract
- the approval trust gate, and auto-approval from `AgentTrustSettings`
- per-run capability token minting
- orchestration guardrails for run creation, delegation, replay, and autonomous
  submission
- step execution, on one of two backends (§2)
- per-step retry with a high-risk no-retry policy
- run lifecycle persistence (`AgentRun`, `AgentStep`, `AgentEvent`)
- stuck-run recovery (startup, a watchdog, and an orphaned-`approved` sweep)
- replay from a prior run's plan
- the route-facing helper API, `AINDY/agents/runtime_api.py`

The runtime does not own domain logic, and **it does not serve the agent-run HTTP surface.**
`/apps/agent/*` is app-owned: `apps/agent/routes/agent_router.py` in `aindy-apps-monolith`,
registered through `register_router()` and calling `runtime_api.py`. The runtime's
`AINDY/routes/agent_router.py` is a deprecated reference copy: it is not in `APP_ROUTERS` and
nothing mounts it except two unit tests (`AGENT-ROUTER-MIRROR-1`). See
`ROUTE_OWNERSHIP_INVENTORY.md`. The runtime's own agent routes are the user-owned agent
catalogue at `/platform/agents` (`routes/platform/agents_router.py`) and the admin routes in
`routes/platform/admin_router.py`.

Boundary note:

- agent execution semantics may be runtime-owned
- richer agent product behavior, app-domain logic, and presentation-level
  agent experience are not automatically runtime-owned merely because the
  runtime exposes part of the subsystem

Baseline runtime behavior is intentionally generic:
- generic planner prompt
- runtime-selected planner backend
- runtime-owned memory tools (`memory.recall`, `memory.write`)
- trigger evaluation with no domain assumptions
- no-op completion hook
- empty suggestion output unless a plugin registers a suggestion provider

The supported runtime-only deployment surface for that baseline is defined in
[Runtime-Only Deployment](../operations/RUNTIME_ONLY_DEPLOYMENT.md).

Claim note:

- runtime-owned agent support should be interpreted through the current
  trusted-internal posture
- this doc does not imply a stronger third-party agent platform or extension
  posture than the governing security docs allow

App-enriched behavior is optional:
- KPI-aware planner prompt enrichment
- richer suggestion generation from analytics or persisted loop state
- post-run Infinity orchestration
- additional app-owned tools such as task, ARM, search, and masterplan actions

Current classification:
- baseline runtime contract: generic planner context, runtime memory tools, default trigger evaluator, empty suggestions, no-op completion hook
- optional plugin/app enrichment: KPI-aware planner context, suggestion providers, Infinity-style completion hooks, extra app-owned tools
- ambiguous and should be refactored: domain-agnostic memory-context prompt enrichment is currently bundled into the app planner extension; KPI suggestion heuristics are duplicated across provider and syscall paths; post-run analytics enrichment currently mutates generic run results through a broad completion-hook slot

---

## 2. Execution Lifecycle

*(Rewritten 2026-12-25. The previous diagram showed every run waiting at the approve step,
named functions that do not exist (`create_agent_run`, `approve_agent_run`,
`execute_agent_run`), and showed one execution path where there are two.)*

```
POST /apps/agent/run                                   (app route)
└─ runtime_api.create_agent_run_runtime()
    └─ create_run()
        ├─ enforce_run_creation_guardrails()           (§6)
        ├─ generate_plan()  → planner backend           (§2.1)
        └─ status: pending_approval
                   or approved + token minted ("auto") when the user's AgentTrustSettings
                   allow the plan's overall risk (§2.2); then executed straight away

POST /apps/agent/runs/{id}/approve                      (trust gate)
└─ runtime_api.approve_agent_run_runtime() → approve_run()
    ├─ atomic CAS pending_approval → approved; capability token minted
    └─ execute_run() on a daemon thread

execute_run()                                (agents/agent_runtime/execution.py)
├─ refuses unless status == "approved" and a scoped capability token is present
├─ coordination: decide_execution_mode() may delegate or collaborate instead (§6)
└─ execute_agent_run_via_nodus()             (runtime/nodus_execution_service.py)
    ├─ AINDY_AGENT_EXECUTION_BACKEND=agent_flow   (default)
    │    PersistentFlowRunner over the static AGENT_FLOW DAG;
    │    NodusAgentAdapter runs each step: execute_tool() (capability check inside),
    │    retry per §5, one AgentStep row per step
    └─ AINDY_AGENT_EXECUTION_BACKEND=nodus_vm     (opt-in, RTR-1)
         the plan is compiled to Nodus and run in segments; can park on a WAIT,
         writes agent_steps per step, crash-continuable (§6)

after a completed run
├─ verifier: VERIFIED, or VERIFY_FAILED (terminal; reverses effects only under
│   AINDY_VERIFY_FAILED_AUTO_UNDO, DEC-110)
├─ agent_completion_hook surfaces (in-process; no-op by default)
└─ score + next-action events
```

Memory capture is the execution pipeline's signal capture (`core/execution_pipeline/signals.py`
→ `MemoryCaptureEngine`), not a step of `execute_run`.

**A rejected run.** `POST /apps/agent/runs/{id}/reject` → `reject_run()` works only from
`pending_approval`, writes status **`rejected`** and a `REJECTED` event, and executes nothing.
`rejected` is not in `AgentRunStatus` (§7, `AGENT-STATUS-CENSUS-1`).

---

## 2.1 Planner Backend Contract

The planner layer is runtime-owned and provider-agnostic.

Current contract:

- planner prompt and tool catalog come from runtime/plugin registries
- planner backend selection is resolved by the runtime, not hard-coded in the
  planner core
- the selected backend receives a normalized planner request containing the
  objective, run type, user id, composed system prompt, and injected tool
  catalog

Selection order (`planning.py::_resolve_planner_backend_name`):

1. `settings.AINDY_AGENT_PLANNER_BACKEND`, when non-empty
2. `planner_backend` returned by the planner-context provider
3. the runtime default backend name (`runtime_local`)

**In practice step 1 always wins:** the setting defaults to `"runtime_local"`, not empty, so a
planner-context provider's `planner_backend` is read only when an operator sets the variable to
an empty string. Select a backend with the environment variable; the app selects its own
`anthropic_chat` that way.

Built-in backends:

- `runtime_local`
  - deterministic runtime-local backend
  - selects from the injected tool catalog without requiring any external
    provider configuration
  - this is the runtime default, including runtime-only deployments
- `openai_chat_compat`
  - compatibility adapter that preserves the previous external model behavior
    through the runtime-owned planner contract
- `disabled`
  - deterministic no-planning mode with an explicit failure reason

Plugins register more through `register_agent_planner_backend()`.

Configuration:

- `AINDY_AGENT_PLANNER_BACKEND` (default `runtime_local`)
- `AINDY_AGENT_PLANNER_MODEL` (default `gpt-4o`)
- `AINDY_AGENT_PLANNER_TEMPERATURE` (default `0.3`)

Important boundary:

- the planner core no longer hard-codes vendor or model names
- external model dependency, when used, now lives in a backend adapter rather
  than in the core planning contract
- `AINDY_AGENT_PLANNER_MODEL` and `AINDY_AGENT_PLANNER_TEMPERATURE` apply only
  to provider-backed adapters such as `openai_chat_compat`

## 2.2 Approval and auto-approval

`planning.py::_requires_approval(overall_risk, …)`:

- `high` risk always needs approval;
- with no `AgentTrustSettings` row for the user, everything needs approval;
- `medium` / `low` skip it when `auto_execute_medium` / `auto_execute_low` is set.

An auto-approved run mints its token with `approval_mode="auto"`. If that capability preflight
fails, the run falls back to `pending_approval` with an explanatory `error_message`.

---

## 3. Public API Surface

*(Corrected 2026-08-05 — the table below previously used `*_agent_run` names that do not
exist on this surface. Re-verified 2026-12-25.)*

There are **two** layers, and conflating them is the usual mistake:

**1. The execution package — `AINDY/agents/agent_runtime/`.** A package, not a module;
`AINDY/agents/agent_runtime.py` is a seven-line `__path__` shim so both import forms work.
Its `__all__` lists 36 names, 15 of them without a leading underscore:

| Function | Description |
|---|---|
| `create_run(...)` | Generate plan, persist an `AgentRun` (`pending_approval`, or `approved` under §2.2) |
| `approve_run(...)` | Validate plan, mint the capability token, CAS to `approved` |
| `reject_run(...)` | Set a `pending_approval` run to `rejected` |
| `execute_run(...)` | Execute the approved plan |
| `replay_run(...)` | Create a new run from a prior run's plan (`mode="same_plan"` or `"new_plan"`) |
| `run_to_dict(run)` | Serialize an `AgentRun` for API responses |
| `get_run_events(...)` | Fetch the run's persisted event stream |
| `generate_plan(...)` | Planner entry point |
| `to_execution_response(...)` | Shape a run into the execution envelope |

Plus `chat_completion`, `emit_error_event`, `perform_external_call`, `LOCAL_AGENT_ID`,
`PLANNER_SYSTEM_PROMPT`, `logger`.

`run_to_dict` is the canonical serializer and **is** the public name — it is an alias of
`_run_to_dict` (`presentation.py`). Use `run_to_dict`; do not reach for the underscore form.

**2. The route-facing API — `AINDY/agents/runtime_api.py`.** Keyword-only wrappers the app's
HTTP layer calls: `create_agent_run_runtime`, `list_agent_runs_runtime`,
`get_agent_run_runtime`, `approve_agent_run_runtime`, `reject_agent_run_runtime`,
`resume_agent_run_runtime`, `recover_agent_run_runtime` (takes `force`),
`replay_agent_run_runtime`, `list_agent_run_steps_runtime`, `list_agent_run_events_runtime`,
`list_agent_tools_runtime`, `get_agent_trust_runtime`, `update_agent_trust_runtime`,
`get_agent_tool_suggestions_runtime`. Manual recovery lives **only** here (it calls
`stuck_run_service.recover_stuck_agent_run`); the execution package exposes no recover function.

The app's routes (`/apps/agent/...`): `POST /run`, `GET /runs`, `GET /runs/{id}`,
`POST /runs/{id}/approve|reject|resume|recover|replay`, `GET /runs/{id}/steps`,
`GET /runs/{id}/events`, `GET /tools`, `GET|PUT /trust`, `GET /suggestions`, plus app-only
routes such as `GET /next-action/outcomes`. Note the plural `runs/{id}`; there is no
`/timeline` route.

---

## 4. Capability Enforcement

Each approved run receives a scoped `CapabilityToken` listing the tools it is
allowed to call. Enforcement happens at two points:

*(Corrected 2026-08-05: the three symbols this section previously named —
`validate_run_scope`, `check_tool_permission`, `CapabilityViolation` — do not exist.)*

1. **Plan-level** — `capability_service.get_plan_required_capabilities()` resolves what the
   plan needs; `validate_token()` / `check_execution_capability()` verify the run's token.
   `execute_run` fails a run that has no token dict at all (`CAPABILITY_DENIED`).
2. **Per tool call** — `AINDY/agents/tool_registry.py` `execute_tool` calls
   `capability_service.check_tool_capability(token, run_id, user_id, tool_name)` before the
   tool runs.

**The check returns a dict, it does not raise.** `check_tool_capability` yields
`{"ok": bool, "error": ...}`, and `execute_tool` converts a false `ok` into a failed tool
result. There is no `CapabilityViolation` exception class anywhere in the tree — code that
catches one is catching nothing.

**The grants do not change after approval; the token can.** A run parked on a WAIT past the
token's TTL has it refreshed before its next segment (`refresh_token`): a new
`execution_token`, `issued_at` / `expires_at` and hash, with `granted_tools`,
`allowed_capabilities` and `approval_mode` copied verbatim. Authority negotiation
(DEC-081) chooses among already-granted fallbacks and cannot grant anything.

---

## 5. Per-Step Retry Policy

The runtime uses [`RETRY_POLICY.md`](./RETRY_POLICY.md) for all retry decisions. On the
default `agent_flow` backend the loop is in `runtime/nodus_adapter.py`; the policy comes from
`resolve_retry_policy(execution_type="agent", risk_level=<the plan step's risk_level>)`.

- **Low / medium risk:** up to **3 attempts** in all (`AGENT_LOW_MEDIUM.max_attempts = 3`), so
  at most 2 retries.
- **No backoff.** `AGENT_LOW_MEDIUM` declares `backoff_ms=200` with exponential backoff, but
  the loop retries immediately: nothing calls `_sleep_before_retry` (`RETRY-BACKOFF-1`).
- **High-risk steps** (the plan step's `risk_level == "high"`, not a tool-metadata flag): one
  attempt; `high_risk_immediate_fail` ends the loop on the first failure.
- **Failure class decides first** (`RETRY-CLASSIFY-1`): `decide_retry()` reads the whole result
  dict. `permission` (capability refusals), `cancelled` and other non-retryable classes stop the
  loop; `transient` retries while attempts remain.
- **Plan exhausted:** if every step succeeds the run becomes `completed`.

**One `AgentStep` row per step, written after the loop**, holding the final attempt's result.
Earlier failed attempts are not persisted (they are logged and counted on the retry counter).
The `nodus_vm` backend bakes the attempt bound into the generated Nodus source instead.

---

## 6. Recovery and Replay

*(Rewritten 2026-12-25. The old text said recovery resumes a run from its last step. The
recovery scan does the opposite: it fails the run. Resuming is a separate, opt-in path.)*

### Stuck-run recovery: fails the run

`stuck_run_service.scan_and_recover_stuck_runs()` finds `FlowRun` rows in `running` /
`executing` older than `STUCK_RUN_THRESHOLD_MINUTES` (default 45). For an `agent_execution`
flow it marks the `FlowRun` **and the linked `AgentRun` `failed`** (unless the run is already
terminal), with `error_message` "Stuck run recovery: process terminated before completion" and
`result = {"steps": [...]}` rebuilt from the committed `AgentStep` rows. It never raises.

It runs:
- at startup (`startup.py::_recover_stuck_runs`, skipped in tests), also timing out
  overdue waits;
- every `AINDY_WATCHDOG_INTERVAL_MINUTES` (default 2) through the `stuck_run_watchdog`
  scheduler job.

### Manual recovery

`POST /apps/agent/runs/{id}/recover` → `recover_agent_run_runtime` →
`recover_stuck_agent_run(force=…)` does the same to one run: marks it `failed`, does not resume
it. Refusals: `not_found` 404, `forbidden` 403, `wrong_status` (already terminal) and
`too_recent` (started less than the threshold ago, unless `force=true`) 409.

★ A `rejected` run is not terminal by `is_agent_terminal()`, so recover rewrites it to `failed`
(`AGENT-STATUS-CENSUS-1`).

### Crash continuation: resumes (opt-in)

`core/agent_continuation.py::continue_crashed_agent_runs()` runs **at startup only**, and only
when `AINDY_DURABLE_CONTINUATION` is on (default off). It re-drives `executing` runs on the
**`nodus_vm`** backend from their last completed segment, for agent types declared
continuation-safe (or every type not deny-listed, under `AINDY_DURABLE_CONTINUATION_ALL`), up to
`AINDY_DURABLE_CONTINUATION_MAX_ATTEMPTS` (3). The worker replays a step that already has a
`success` row in `agent_steps` instead of running it again (`RECOVERY-GRANULARITY-1`). Waiting
runs are re-registered by `agent_run_rehydration` instead.

### Orphaned `approved` runs

A crash between the approve CAS and `execute_run`'s first commit leaves a run in `approved`.
`scheduler_service._recover_orphaned_approved_runs` (every 5 minutes, runs older than 10
minutes, lease-fenced) re-dispatches it. There is no second CAS in `execute_run` (DEC-033).

### Replay

`POST /apps/agent/runs/{id}/replay` → `replay_agent_run_runtime` → `replay_run()`. After
`enforce_replay_guardrails`, it builds a new run from the original's plan (or, with
`mode="new_plan"`, a freshly generated one) through `_create_run_from_plan`, so the new run
follows the normal §2.2 rule: `pending_approval`, or auto-approved under trust settings. It
stores `replayed_from_run_id` and emits `REPLAY_CREATED`. The source run's status is not checked
beyond the guardrails.

### Runtime guardrails

`agents/runtime_guardrails.py` enforces these in infrastructure, not in routes:

| Guardrail | Setting (default) | Code |
|---|---|---|
| active runs per trace | `AINDY_AGENT_MAX_RUNS_PER_TRACE` (6) | `trace_run_limit_exceeded` |
| same objective active on a trace | `AINDY_AGENT_MAX_SAME_OBJECTIVE_PER_TRACE` (1) | `duplicate_trace_objective` |
| delegation depth | `AINDY_AGENT_MAX_DELEGATION_DEPTH` (3) | `delegation_depth_exceeded` |
| children per parent (any status) | `AINDY_AGENT_MAX_CHILD_RUNS_PER_PARENT` (8) | `child_run_limit_exceeded` |
| delegate already in the ancestor chain | — | `delegation_cycle_detected` |
| active child for the same agent and trace | — | `duplicate_child_run` |
| replay chain depth | see `enforce_replay_guardrails` | — |
| autonomous submission with an active duplicate key | — | suppressed |

"Active" here is the module's own `ACTIVE_AGENT_RUN_STATUSES`, which omits
`awaiting_delegation` (`AGENT-STATUS-CENSUS-1`). A delegation guardrail violation during
`execute_run` fails the run rather than silently skipping the delegation.

These checks do not provide sandboxing. They only bound recursive or
self-amplifying behavior inside the existing in-process runtime.

---

## 7. AgentRun State Machine

*(Rewritten 2026-08-05. Re-verified 2026-12-25, adding `rejected`, which `reject_run` writes
but the enum does not name.)*

The enum is `AgentRunStatus` in `AINDY/kernel/condition_codes.py` — **ten** states:

```
pending_approval → approved → executing → completed
                                        → failed
                                        → verify_failed
                            → awaiting_delegation → approved   (RTR-4 handshake, opt-in)
                            → delegated
                 → executing → waiting → executing        (event WAIT/RESUME)
any non-terminal → cancelled                              (sys.v1.agent.cancel)
pending_approval → rejected                               (reject_run; NOT in the enum)
any run          → (new run via replay)
```

| State | Notes |
|---|---|
| `pending_approval` | initial; the approve CAS fires only from here |
| `approved` | token minted; execution dispatched to a background thread |
| `awaiting_delegation` / `delegated` | multi-agent handshake (RTR-4, `AINDY_DELEGATION_HANDSHAKE` opt-in) |
| `executing` | running |
| `waiting` | suspended on an event wait |
| `completed` / `failed` | ordinary terminal outcomes |
| `cancelled` | operator-driven terminal state, `sys.v1.agent.cancel` (AGENT-HARDEN-1) |
| `verify_failed` | plan completed but the verifier rejected the result (AGENT-HARDEN-6) |
| `rejected` | written by `reject_run`; **absent from `AgentRunStatus`** |

**Terminal states are `completed`, `failed`, `cancelled`, `verify_failed`** — classify with
`is_agent_terminal()` / `AGENT_TERMINAL_STATUSES` rather than comparing literals. RTR-3 exists
because a hardcoded `status != "executing"` guard silently no-op'd recovery for runs parked in
any other non-terminal state. `rejected` is final in practice but not in that set, so the
manual recover path treats it as stuck (§6); `sys.v1.agent.cancel` uses its own allowlist and
leaves it alone. `AGENT_ACTIVE_STATUSES` is the kernel's set of non-terminal states.

---

## 8. Event Persistence

*(Rewritten 2026-12-25. The previous table listed `agent.run.created`-style names that are not
emitted, and said events are broadcast on Redis; nothing in the agent event path publishes to
Redis.)*

Every lifecycle step writes an `AgentEvent` row through `record_agent_event()`
(`core/execution_signal_helper.py`) → `agent_event_service.emit_event()`, linked to its
`SystemEvent` where there is one. The vocabulary is `AGENT_EVENT_TYPES` in
`AINDY/agents/agent_event_types.py`, pinned by `test_agent_event_contract.py` (an AST census
of every emitted type). An undeclared type is written anyway with a warning.

| Event | When |
|---|---|
| `PLAN_CREATED` | `create_run` / `_create_run_from_plan` persisted a run |
| `APPROVED` / `REJECTED` | the trust gate decided |
| `EXECUTION_STARTED` | execution began |
| `AGENT_STEP_COMPLETED` / `AGENT_STEP_FAILED` | a step finished |
| `WAITING` | parked on a mid-plan WAIT |
| `COMPLETED` / `FAILED` | the run ended (`EXECUTION_FAILED` is declared but no agent path emits it) |
| `VERIFIED` / `VERIFY_FAILED` | the verifier's verdict |
| `CANCELLED` | `sys.v1.agent.cancel` |
| `CAPABILITY_DENIED` | no scoped token, or a capability refusal |
| `AUTHORITY_NEGOTIATED` | a declared fallback was chosen (DEC-081) |
| `RECOVERED` | manual recovery failed the run (§6); the scan does not emit it |
| `REPLAY_CREATED` | `replay_run` created a run |
| `DELEGATION_DISPATCHED` / `_ACCEPTED` / `_REJECTED` / `_BLOCKED`, `COLLABORATION_STARTED` | multi-agent coordination |

The timeline is `GET /apps/agent/runs/{id}/events` (`list_agent_run_events_runtime`).

---

## 9. Boundary Rules

Hard rule:
- code under `AINDY/` must not directly import `apps.*`
- runtime may interact with plugins only through runtime-owned registries, interfaces, and contracts
- plugin implementations remain app-owned, but runtime must not import plugin modules directly

The agent runtime therefore uses explicit runtime-owned plugin contracts for:
- planner context providers
- planner backend providers
- run tool providers
- capability definition providers
- trigger evaluators
- agent completion hooks
- tool suggestion providers

Interpret these contracts narrowly:
- planner context provider: runtime guarantees a generic default provider; KPI-aware or analytics-aware context remains plugin-owned
- planner backend provider: runtime guarantees explicit backend selection and a
  compatibility adapter, but not a built-in provider-independent model runtime
- tool suggestion provider: runtime guarantees only an empty fallback; suggestion logic remains plugin-owned
- agent completion hook: runtime guarantees only a no-op fallback; post-run score/orchestration behavior remains plugin-owned
- run tool provider: runtime defaults expose only runtime memory tools; app tools remain optional plugin enrichments

`run_tool_provider`, `planner_context` and `agent_completion_hook` run in-process; other
registered callbacks run in the runtime-callback subprocess (see CLAUDE.md,
`_maybe_wrap_runtime_callback`).

Agent lifecycle persistence is runtime-owned:
- `AINDY/db/models/agent_run.py` defines `AgentRun`, `AgentStep`, and `AgentTrustSettings`
- `AINDY/db/models/agent_event.py` defines `AgentEvent`
- runtime code imports these models from `AINDY.db.models`, not from `apps.agent.models.*`

The runtime owns the route-facing helper API (`runtime_api.py`); the app owns the agent HTTP
routes, agent tools, plugin registration, and app-specific extensions.

No-plugin behavior is fail-safe at the runtime boundary:
- runtime defaults provide a generic planner context
- runtime defaults register the built-in planner backends
- runtime defaults select `runtime_local` unless configuration overrides it
- runtime defaults provide the memory tool catalog
- no app suggestion provider -> empty suggestion list
- no app completion hook -> runtime no-op completion
- no additional run tool provider -> runtime-only tool list remains available
- no capability provider beyond runtime defaults -> only runtime default capabilities are granted

App plugins may replace or extend these defaults through registry registration,
but the runtime must continue to start and answer requests without assuming any
specific app such as analytics is present.

So today:
- platform boot is still registry-driven
- agent runtime persistence and execution code are aligned on runtime-owned models
- platform full operation is not yet independent from app-owned components
- runtime must not import plugins directly

See `docs/architecture/PLUGIN_REGISTRY_PATTERN.md` in **`aindy-apps-monolith`**
for the registration model and
`docs/architecture/CROSS_DOMAIN_COUPLING.md` (same repo) for the
coupling rules that apply to the Infinity Loop post-execution integration.
