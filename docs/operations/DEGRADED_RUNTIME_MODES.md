---
title: "Degraded Runtime Modes"
last_verified: "2026-12-27"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Degraded Runtime Modes

> **Re-verified 2026-12-27** against `AINDY/startup.py` (`_handle_runtime_degradation`, every
> `RuntimeConditionCode` call site), `platform_layer/health_service.py` and
> `routes/health_router.py`. Every row and classification below matches the code. *Added:* three
> conditions the table was missing (`external_python_override_enabled`,
> `distributed_worker_unavailable` and `agent_run_rehydration_failed`), and what "production"
> means here.


This document defines the runtime-owned degraded-mode contract exposed through
`AINDY/platform_layer/deployment_contract.py`, `/health`, and `/ready`.

## Classifications

- `safe_degraded`
  - The process may continue serving traffic.
  - `/health` reports a degraded state.
  - `/ready` stays green unless another required dependency fails.
- `unsafe_degraded`
  - The process is running, but a runtime invariant is broken.
  - `/health` reports `unhealthy`.
  - `/ready` fails.
  - Production startup should reject these states where the failure is known at boot time.
- `startup_fatal`
  - The runtime must not complete startup in this state.
  - The condition may still be recorded in runtime state just before the startup exception is raised.

*Added 2026-12-27:* "production" below means `settings.is_prod`, that is `ENV=prod` or
`ENV=production`. In production `_handle_runtime_degradation()` raises on any classification
other than `safe_degraded`, so every `unsafe_degraded` row below is a startup failure there.
Elsewhere the condition is recorded and the process starts. `/health` then answers `unhealthy`
(503) and `/ready` fails.

Reading rule:

- this file defines classification labels and current condition-code mapping
- it does not replace the broader profile-aware degraded truth model in `DEGRADED_MODE_MATRIX.md`

## Current Contract

| Component | Condition code | Classification | Development behavior | Production behavior |
| --- | --- | --- | --- | --- |
| Redis | `redis_single_instance_mode` | `safe_degraded` | Start in single-instance mode; `/health` shows degradation | Allowed only when deployment does not require Redis |
| Event bus | `event_bus_local_only` | `safe_degraded` | Start with local-only WAIT/RESUME propagation | Allowed only when deployment does not require cross-instance coordination |
| Event bus | `event_bus_subscriber_unavailable` | `safe_degraded` | Start and expose degraded state when Redis/event bus is optional | If the deployment contract requires the event bus, startup fails before this degraded path is used |
| Queue backend fallback | `queue_backend_fallback` | `safe_degraded` in thread mode, `unsafe_degraded` in distributed mode (*precisely:* unsafe when `event_bus_required()`, i.e. the `distributed-api` profile; *noted 2026-12-27*) | Continue only for non-production thread-mode fallback | Production distributed startup must fail rather than silently using an in-memory queue |
| Mongo optional paths | `mongo_optional_unavailable` | `safe_degraded` | Start without Mongo-backed features | Same, unless `MONGO_REQUIRED=true` |
| Mongo required paths | `mongo_required_unavailable` | `startup_fatal` | N/A | Startup fails |
| Dynamic registry restore | `dynamic_registry_restore_failed` | `unsafe_degraded` | Start, but `/ready` fails and operators see the missing restore state | Startup fails |
| Dynamic registry verification | `dynamic_registry_restore_incomplete` | `unsafe_degraded` | Start, but `/ready` fails and operators see incomplete restore counts | Startup fails |
| WAIT EU rehydration | `wait_eus_rehydration_failed` | *retired* | *Never emitted since 2026-09-16 — the step was removed; see `flow_run_rehydration_failed`* | — |
| FlowRun rehydration | `flow_run_rehydration_failed` | `unsafe_degraded` | Start, but `/ready` fails and operators see stranded-wait risk | Startup fails |
| Event drain after rehydration | `event_bus_rehydration_drain_failed` | `unsafe_degraded` | Start, but `/ready` fails and operators see lost-resume risk | Startup fails |
| AgentRun rehydration *(added 2026-12-27)* | `agent_run_rehydration_failed` | `unsafe_degraded` | Start, but `/ready` fails; parked (`waiting`) agent runs may not resume | Startup fails |
| Distributed worker presence *(added 2026-12-27)* | `distributed_worker_unavailable` | `unsafe_degraded` | Start; `/ready` fails until a worker heartbeat is visible | Startup fails ("start a worker process before bringing the API into service"). Checked only for `distributed-api` (see HOSTILE-PROFILE-REQUIRES-1; *from the release after 2.47.0 also for `hostile-third-party`, #1196*) |
| External Python override *(added 2026-12-27)* | `external_python_override_enabled` | `safe_degraded` | Start; `AINDY_TRUST_EXTERNAL_PYTHON_EXTENSIONS` is recorded, but third-party Python still does not run in-process | Same; the override no longer widens execution |

## Important Limit

These signals improve operator visibility. They do not provide isolation or
sandboxing. If the process is alive, it is still the same in-process runtime,
with the same trust boundaries described in `docs/runtime/EXTENSION_TRUST_MODEL.md`.
