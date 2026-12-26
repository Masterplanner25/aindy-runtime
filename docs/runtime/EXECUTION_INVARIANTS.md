---
title: "Execution Invariants"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Execution Invariants

This document defines the runtime behaviors that `aindy-runtime` must preserve across refactors, releases, and deployment profiles.

These are not implementation notes. They are operational and correctness constraints for the runtime.

Scope:

- startup and initialization ordering
- scheduler lifecycle
- wait/resume behavior
- syscall readiness and dispatch behavior
- tenant and capability enforcement
- event delivery and recovery behavior
- readiness and degraded-mode behavior

Status:

- Enforcement paths verified 2026-06-03 against live code; individual invariants tagged accordingly
- **Re-verified 2026-12-26.** Every enforcement-path function and every cited test name still
  exists, except one file: `tests/unit/test_rehydration_paths.py`. It was deleted in #685
  (2026-09-16) together with `rehydrate_waiting_eus`, the unit-level rehydration it tested.
  - The doc cited it as coverage for five invariants. Those citations are now struck through
    and replaced with the tests that exist.
  - Two guards in `rehydrate_waiting_flow_runs` have no test since then: skip a run that is
    already registered, and skip a run with no wait condition. Filed as
    REHYDRATION-GUARD-TESTS-1.
  - INV-SCHED-002 and INV-EVENT-002 are marked `partial` in the Test Mapping until it closes.
- Intended audience: runtime maintainers, reviewers, release owners
- Companion docs:
  - `ARCHITECTURE.md`
  - `EXECUTION_CONTRACT.md`
  - `PUBLIC_RUNTIME_SURFACES.md`
  - `SYSCALL_SYSTEM.md`
  - `SECURITY_POLICY.md`

---

## How To Use This Document

Every invariant should have:

- a clear statement of the guaranteed behavior
- explicit scope
- known exceptions
- the enforcement path in code
- tests that verify the behavior
- release impact if broken

Suggested tags:

- `stable`
- `internal-stable`
- `experimental`
- `deployment-dependent`

---

## 1. Startup Sequencing Invariants

### INV-STARTUP-001
**Status:** `internal-stable`

**Invariant**
Runtime startup must initialize critical execution dependencies in a predictable order before accepting execution that depends on them.

**Scope**
- application startup
- runtime-only deployment boot
- background service initialization
- scheduler and event infrastructure initialization

**Must Hold**
- [ ] Critical runtime services are initialized before dependent execution paths are treated as ready.
- [ ] Readiness does not report healthy execution capability before required dependencies are available.
- [ ] Partial startup states are observable and distinguishable from ready states.

**Known Exceptions**
- Event bus startup may degrade to local-only behavior when Redis-backed propagation is not required.
- Testing mode bypasses parts of startup and rehydration.

**Enforcement Path**
- `AINDY/startup.py::_start_event_bus()`
- `AINDY/startup.py::_rehydrate_waiting_state()`
- `AINDY/startup.py::_verify_required_syscalls_registered()`
- `AINDY/routes/health_router.py::_readiness_response()`
- `AINDY/platform_layer/health_service.py::get_readiness_report()`

**Tests**
- [x] `tests/unit/test_platform_only_startup.py::test_startup_complete_is_false_before_lifespan_finishes`
- [x] `tests/unit/test_platform_only_startup.py::test_event_bus_starts_before_wait_rehydration`
- [x] `tests/unit/test_platform_only_startup.py::test_verify_required_syscalls_registered_*`

**Release Impact If Broken**
- Undefined startup behavior, misleading readiness, or execution before dependency availability.

### INV-STARTUP-002
**Status:** `internal-stable`

**Invariant**
Runtime metadata surfaces must remain available even when deeper execution subsystems are not yet fully ready, unless startup has failed completely.

**Scope**
- `/health`
- `/api/version`
- runtime metadata and identity surfaces

**Must Hold**
- [ ] Metadata endpoints fail less broadly than full execution readiness.
- [ ] Operators can distinguish service liveness from execution readiness.

**Known Exceptions**
- Severe startup-fatal conditions may invalidate the assumption that metadata remains reachable.

**Enforcement Path**
- `AINDY/routes/health_router.py::_build_health_response()`
- `AINDY/routes/health_router.py::_readiness_response()`
- `AINDY/platform_layer/health_service.py::derive_public_status()`
- `AINDY/platform_layer/health_service.py::get_readiness_report()`

**Tests**
- [x] `tests/unit/test_startup_readiness.py::test_readiness_returns_503_when_restore_pending`
- [x] `tests/unit/test_startup_readiness.py::test_health_returns_200_independent_of_restore_gate`
- [x] `tests/unit/test_startup_readiness.py::test_startup_incomplete_blocks_readiness_outside_testing_mode`
- [x] `tests/unit/test_startup_readiness.py::test_readiness_passes_once_startup_complete_and_restore_ok`

---

## 2. Scheduler Lifecycle Invariants

### INV-SCHED-001
**Status:** `internal-stable`

**Invariant**
The scheduler lifecycle must not allow a run or execution unit to appear actively resumable unless the scheduler can actually service the resume path.

**Scope**
- wait registration
- resume callback registration
- scheduler engine lifecycle
- rehydration after restart

**Must Hold**
- [ ] Waiting state is not reported as durable unless resume servicing is available or explicitly recoverable.
- [ ] Resume registration failures are observable.
- [ ] Recovery paths re-establish resumability deterministically.

**Known Exceptions**
- Redis wait registration is best-effort; local wait tracking still proceeds when Redis registration fails.
- Pre-rehydration events may be buffered rather than immediately serviced.

**Enforcement Path**
- `AINDY/kernel/scheduler/waits.py::register_wait()`
- `AINDY/kernel/scheduler/core.py::mark_rehydration_complete()`
- `AINDY/startup.py::_rehydrate_waiting_state()`
- `AINDY/core/flow_run_rehydration.py::rehydrate_waiting_flow_runs()` — the one rehydration step; its callback claims the run, resumes the run's execution unit and drives the flow, on one committed session. (`wait_rehydration.rehydrate_waiting_eus()` was removed 2026-09-16 — its callback never committed; `test_flow_rehydration_owns_the_unit.py`.)

**Tests**
- [x] `tests/unit/test_scheduler_wait_resume.py::test_register_wait_stores_entry`
- [x] `tests/unit/test_scheduler_wait_resume.py::test_mark_rehydration_complete_replays_buffered_events`
- [x] `tests/unit/test_flow_rehydration_owns_the_unit.py::test_a_restart_registers_exactly_one_entry_per_parked_run_keyed_by_the_run`
- [x] `tests/unit/test_flow_rehydration_owns_the_unit.py::test_the_flow_callbacks_unit_transition_survives_its_session`
- [x] `tests/unit/test_fr31_rehydrated_resume_finds_the_flow.py::test_a_nodus_run_parked_across_a_restart_resumes_on_the_first_wake`
- ~~`test_rehydration_paths.py::test_valid_event_eu_is_registered`, `::test_rehydrated_eu_resumes_on_matching_event`~~ — *removed 2026-09-16 (#685) with the unit-level path they tested; corrected 2026-12-26.*

### INV-SCHED-002
**Status:** `internal-stable`

**Invariant**
Scheduler recovery after restart must not duplicate completed work or silently drop resumable work.

**Scope**
- restart
- rehydration
- cross-instance resume behavior
- persisted waiting state

**Must Hold**
- [ ] Recovery is idempotent within the documented execution model.
- [ ] Previously completed work is not replayed as new work unless explicitly designed.
- [ ] Persisted waiting work is either resumed, retried, or surfaced as recoverable failure.

**Known Exceptions**
- Event bus delivery is best-effort in local-only mode for cross-instance propagation.
- Recovery of orphaned waits depends on persisted waiting state and database availability.

**Enforcement Path**
- `AINDY/kernel/scheduler/recovery.py::recover_orphaned_waits()`
- `AINDY/kernel/scheduler/recovery.py::_check_stale_waits()`
- `AINDY/kernel/scheduler/core.py::mark_rehydration_complete()`
- `AINDY/kernel/scheduler/cross_instance.py::_cross_instance_resume()`
- `AINDY/kernel/event_bus.py` DB-claim model notes and subscriber flow

**Tests**
- [x] `tests/unit/test_fr31_rehydrated_resume_finds_the_flow.py::test_a_gate_parked_agent_run_survives_a_restart`
- [x] `tests/unit/test_fr31_rehydrated_resume_finds_the_flow.py::test_a_flow_this_process_does_not_hold_re_arms_the_wait_instead_of_orphaning_the_run`
- [ ] Rehydrating twice is idempotent: `rehydrate_waiting_flow_runs` skips a run that already has a callback ("Guard 1"). **Untested since #685** — REHYDRATION-GUARD-TESTS-1.
- ~~`test_rehydration_paths.py::test_double_rehydration_is_idempotent`, `::test_eu_already_in_scheduler_is_skipped`, `::test_multiple_waiting_eus_all_rehydrated`~~ — *removed 2026-09-16 (#685); corrected 2026-12-26.*

---

## 3. Wait/Resume Invariants

### INV-WAIT-001
**Status:** `internal-stable`

**Invariant**
A registered wait must have a well-defined correlation model for the event or condition that resumes it.

**Scope**
- event waits
- correlation IDs
- resume matching
- time-based waits

**Must Hold**
- [ ] Resume matching rules are deterministic.
- [ ] Correlation semantics are documented for each wait type.
- [ ] Ambiguous matches are rejected or resolved by documented rules.

**Known Exceptions**
- Event matching currently allows broad event-name matching when no correlation ID is set.
- Time waits and event waits follow different matching paths.

**Enforcement Path**
- `AINDY/kernel/scheduler/waits.py::register_wait()`
- `AINDY/kernel/scheduler/waits.py::notify_event()`
- `AINDY/kernel/scheduler/waits.py::tick_time_waits()`
- `AINDY/kernel/scheduler/waits.py::peek_matching_run_ids()`

**Tests**
- [x] `tests/unit/test_scheduler_wait_resume.py::test_notify_event_skips_when_corr_ids_both_set_and_differ`
- [x] `tests/unit/test_scheduler_wait_resume.py::test_notify_event_resumes_when_emit_carries_no_corr`
- [x] `tests/unit/test_scheduler_wait_resume.py::test_tick_fires_past_due_time_wait`
- [x] `tests/unit/test_scheduler_wait_resume.py::test_tick_does_not_fire_future_time_wait`
- [x] `tests/unit/test_scheduler_wait_resume.py::test_peek_respects_correlation_id_filter`

### INV-WAIT-002
**Status:** `internal-stable`

**Invariant**
Resume signals must not produce uncontrolled duplicate wakeups for the same resumable unit.

**Scope**
- repeated events
- duplicate delivery
- cross-instance event fanout
- retry behavior

**Must Hold**
- [ ] Duplicate resume attempts are either idempotent or explicitly rejected.
- [ ] Repeated event delivery does not create silent state corruption.

**Known Exceptions**
- Cross-instance fanout can deliver multiple notifications; DB-level claim is relied upon as the authoritative anti-duplication gate.
- Pre-rehydration buffering can drop events when the configured buffer is full.

**Enforcement Path**
- `AINDY/kernel/scheduler/waits.py::notify_event()`
- `AINDY/kernel/scheduler/core.py::mark_rehydration_complete()`
- `AINDY/kernel/event_bus.py` duplicate-prevention notes
- `AINDY/kernel/scheduler/cross_instance.py::_cross_instance_resume()`

**Tests**
- [x] `tests/unit/test_scheduler_wait_resume.py::test_pre_rehydration_buffer_overflow_drops_excess`
- [x] `tests/unit/test_scheduler_wait_resume.py::test_duplicate_register_overwrites_previous_callback`
- [ ] ~~`tests/unit/test_rehydration_paths.py::test_double_rehydration_is_idempotent`~~ — *removed in #685; see INV-SCHED-002 and REHYDRATION-GUARD-TESTS-1 (corrected 2026-12-26).*

---

## 4. Syscall Readiness And Dispatch Invariants

### INV-SYSCALL-001
**Status:** `stable`

**Invariant**
A syscall must not be reported as available before its registry and dispatch prerequisites are actually ready.

**Scope**
- syscall registry initialization
- dispatcher availability
- startup race windows
- extension registration

**Must Hold**
- [ ] Availability signaling is consistent with actual dispatch capability.
- [ ] Not-ready states are explicit, not silent misroutes.
- [ ] Startup race windows are bounded and testable.

**Known Exceptions**
- A not-ready syscall window during bootstrap is a known risk. *Corrected 2026-12-26:* this
  said "current repo debt acknowledges" it, but no `TECH_DEBT.md` entry tracks it today.
- Missing required syscalls are fatal only in production: `_verify_required_syscalls_registered`
  raises `RuntimeError` when `settings.is_prod` and not testing, and otherwise logs a warning.

**Enforcement Path**
- `AINDY/startup.py::_verify_required_syscalls_registered()`
- `AINDY/kernel/syscall_registry.py`
- `AINDY/kernel/syscall_dispatcher.py::dispatch()`
- `AINDY/kernel/syscall_dispatcher.py::_dispatch()`

**Tests**
- [x] `tests/unit/test_syscall_not_ready.py::test_unknown_syscall_returns_error_envelope`
- [x] `tests/unit/test_syscall_not_ready.py::test_unknown_syscall_does_not_raise`
- [x] `tests/unit/test_platform_only_startup.py::test_verify_required_syscalls_registered_*`

### INV-SYSCALL-002
**Status:** `stable`

**Invariant**
Syscall dispatch must preserve capability, tenant, and schema enforcement before side effects occur.

**Scope**
- dispatcher path
- schema validation
- capability checks
- side-effect recording or idempotency handling

**Must Hold**
- [ ] Validation occurs before unsafe side effects.
- [ ] Capability and tenant checks are not bypassed by alternate dispatch paths.
- [ ] Failed validation leaves a recoverable and observable outcome.

**Known Exceptions**
- Quota backend failures may fail open in development/test modes.
- Output schema validation is non-fatal for **experimental** syscalls only (warn and continue).
  A `stable` syscall whose output fails its schema returns an error envelope
  (AUDIT-INVARIANTS-VERIFIED-1; sharpened 2026-12-26).

**Enforcement Path**
- `AINDY/kernel/syscall_dispatcher.py::_dispatch()`
- `AINDY/kernel/syscall_dispatcher.py::_validate_runtime_owned_call_metadata()`
- `AINDY/kernel/effect_ledger.py::resolve_effect_record()` — re-exported into `syscall_dispatcher` as `_resolve_effect_record`
- `AINDY/kernel/effect_ledger.py::complete_effect_record()` — re-exported into `syscall_dispatcher` as `_complete_effect_record`
- `AINDY/kernel/resource_manager.py`

**Tests**
- [x] `tests/unit/test_syscall_not_ready.py::test_missing_capability_returns_error_envelope`
- [x] `tests/unit/test_syscall_not_ready.py::test_missing_capability_handler_is_never_called`
- [x] `tests/unit/test_syscall_not_ready.py::test_missing_user_id_returns_tenant_violation_envelope`
- [x] `tests/unit/test_syscall_not_ready.py::test_missing_user_id_handler_is_never_called`
- [x] `tests/unit/test_syscall_not_ready.py::test_syscall_contract_violation_propagates_through_dispatch`
- [x] `tests/unit/test_syscall_contract.py` (quota, output schema, idempotency gate paths)

---

## 5. Tenant And Capability Enforcement Invariants

### INV-TENANT-001
**Status:** `stable`

**Invariant**
Execution state belonging to one tenant must not be observable or mutable by another tenant except through explicitly authorized cross-tenant mechanisms.

**Scope**
- execution units
- flow runs
- event routing
- memory or state lookups
- syscall dispatch

**Must Hold**
- [ ] Tenant context is preserved across execution and resume paths.
- [ ] Cross-tenant access requires explicit, auditable authorization.

**Known Exceptions**
- System-owned runtime contexts may legitimately execute outside normal tenant ownership but must be explicit.

**Enforcement Path**
- `AINDY/kernel/syscall_dispatcher.py::_dispatch()` tenant checks
- `AINDY/kernel/syscall_dispatcher.py::_validate_runtime_owned_call_metadata()`
- `AINDY/kernel/tenant_context.py`
- `AINDY/kernel/scheduler/waits.py` tenant-carrying wait registration

**Tests**
- [x] `tests/unit/test_security_isolation.py::test_extension_runtime_call_with_mismatched_tenant_returns_violation_envelope`
- [x] `tests/unit/test_syscall_not_ready.py::test_missing_user_id_returns_tenant_violation_envelope`
- [ ] Add resumed-execution tenant continuity tests here
- *Note 2026-12-26:* the Test Mapping lists this invariant as `covered`. The two tests above
  cover the dispatch half. Resumed-execution continuity has no named test.

### INV-TENANT-002
**Status:** `internal-stable`

**Invariant**
Capability enforcement must remain effective across direct execution, resumed execution, and extension-mediated execution.

**Scope**
- direct runtime execution
- resumed work
- syscall handlers
- extension and plugin boundaries

**Must Hold**
- [ ] Capability checks are applied consistently across execution paths.
- [ ] Resumed execution does not inherit broader permissions than originally granted.

**Known Exceptions**
- Trusted internal extension scenarios may rely on narrower operational controls rather than strong in-process isolation.

**Enforcement Path**
- `AINDY/kernel/syscall_dispatcher.py::_dispatch()` capability checks
- `AINDY/kernel/syscall_registry.py` capability declarations
- `docs/runtime/EXTENSION_CAPABILITIES.md`
- `docs/runtime/EXTENSION_TRUST_MODEL.md`

**Tests**
- [ ] Add cross-path capability enforcement tests here
- [ ] Add extension-mediated permission regression tests here

---

## 6. Event Delivery And Recovery Invariants

### INV-EVENT-001
**Status:** `deployment-dependent`

**Invariant**
Event delivery that participates in resume behavior must be either durable enough for the documented deployment profile or explicitly documented as best-effort.

**Scope**
- local event delivery
- distributed event propagation
- restart interaction
- deployment profile differences

**Must Hold**
- [ ] Delivery guarantees are documented by profile.
- [ ] Resume-critical events are not ambiguously treated as durable if they are best-effort.

**Known Exceptions**
- Redis pub/sub transport is explicitly non-fatal and can degrade to local-only mode.
- Local-only mode does not provide cross-instance resume delivery.

**Enforcement Path**
- `AINDY/kernel/event_bus.py::publish()`
- `AINDY/kernel/event_bus.py::start_subscriber()`
- `AINDY/startup.py::_start_event_bus()`
- `docs/operations/DEPLOYMENT_PROFILES.md`

**Tests**
- [ ] Add event-delivery tests by deployment profile here
- [ ] Add local-only degradation tests here

### INV-EVENT-002
**Status:** `internal-stable`

**Invariant**
Recovery logic must surface orphaned or unrecoverable waiting work rather than leaving it indefinitely silent.

**Scope**
- orphan detection
- recovery watchdogs
- stale wait cleanup
- operator visibility

**Must Hold**
- [ ] Unrecoverable waiting state becomes visible.
- [ ] Silent indefinite limbo is treated as a defect state.

**Known Exceptions**
- Some recovery failures currently degrade and log rather than fail startup.
- Visibility may depend on runtime conditions surfacing through health/readiness machinery.

**Enforcement Path**
- `AINDY/kernel/scheduler/recovery.py::recover_orphaned_waits()`
- `AINDY/kernel/scheduler/recovery.py::cleanup_stale_waits()`
- `AINDY/startup.py::_rehydrate_waiting_state()`
- `AINDY/platform_layer/health_service.py` runtime condition reporting

**Tests**
- [ ] A waiting run with no derivable wait condition is skipped and counted, not registered. `rehydrate_waiting_flow_runs` does this, but it is **untested since #685** (REHYDRATION-GUARD-TESTS-1).
- ~~`test_rehydration_paths.py::test_eu_with_no_wait_condition_is_skipped`, `::test_event_eu_without_event_name_is_skipped`, `::test_no_waiting_eus_returns_zero`~~ — *removed 2026-09-16 (#685) with the unit-level path; corrected 2026-12-26.*

---

## 7. Durable State Ownership Invariants

Adopted 2026-09-16 from `DURABLE_STATE_OWNERSHIP_CONTRACT.md` §8 (`ORCHESTRATOR-SPLIT-1` (b)).
The contract is the narrative; these are the enforceable statements.

### INV-OWN-001
**Status:** `internal-stable`

**Invariant**
A unit of work has exactly one authoritative status row — `flow_runs` for flow work,
`agent_runs` for agent work, `job_logs` for async jobs — and every recovery path reads it
before acting. No recovery path reconciles two stores.

**Scope**
- boot rehydration and crash continuation
- periodic watchdogs and retry jobs
- cross-instance resume

**Must Hold**
- [x] Every `rehydrate_*` / `recover_*` / `continue_*` entry point selects from one of the three authority tables.
- [x] A status transition out of `waiting` goes through the authority's CAS (`_claim_waiting_run`, `approve_run`).

**Known Exceptions**
- `execution_units` is finalised by whoever established it and is never a recovery source (`rehydrate_waiting_eus` removed 2026-09-16).

**Enforcement Path**
- `AINDY/core/flow_run_rehydration.py`, `AINDY/core/agent_run_rehydration.py`, `AINDY/core/agent_continuation.py`
- `AINDY/runtime/flow_engine/runner_steps.py::_claim_waiting_run`
- `docs/runtime/DURABLE_STATE_OWNERSHIP_CONTRACT.md` §3

**Tests**
- [x] `tests/unit/test_flow_rehydration_owns_the_unit.py` (*corrected 2026-12-26:* replaces the deleted `test_rehydration_paths.py`)
- [x] `tests/unit/test_resume_callbacks_are_reconstructible.py`

### INV-OWN-002
**Status:** `internal-stable`

**Invariant**
A transport message or a live callback is never the authority for the work it names. Losing
one loses at most latency: the scheduler's `_waiting` map and the event-bus buffer are rebuilt
from the authority rows at boot; a queue message is a claim to run a `job_logs` row; a
scheduler resume crosses the queue as `run_id` + `eu_type` and is rebuilt from the row.

**Scope**
- the distributed queue (Redis or in-memory)
- the scheduler's in-memory wait registry
- the event bus (never carries a payload — DEC-013)

**Must Hold**
- [x] Only unit types with an authority row are reconstructible across a transport (`flow`, `agent`).
- [x] An unresolvable queue message is never ACKed as success.

**Known Exceptions**
- Thread-mode async jobs hold their execution in a process-local future; recovery is boot-only (`recover_orphaned_thread_jobs`).

**Enforcement Path**
- `AINDY/core/resume_reconstruction.py::RECONSTRUCTIBLE_EU_TYPES`
- `AINDY/core/distributed_queue.py` (visibility timeout; DB-side atomic claim is primary)
- `docs/runtime/DURABLE_STATE_OWNERSHIP_CONTRACT.md` §2, §5

**Tests**
- [x] `tests/unit/test_durable_state_ownership.py::test_only_flow_and_agent_units_are_reconstructible`
- [x] `tests/unit/test_resume_callbacks_are_reconstructible.py`

### INV-OWN-003
**Status:** `internal-stable`

**Invariant**
The host never resumes a guest workflow from the guest's own store (`nodus_lang_workflow`,
`.nodus/graphs/`), and no guest-side resumer exists. Those stores are write-only from the
runtime and advisory; authority for a guest workflow's progress is the `flow_runs` row of the
node that ran it.

**Scope**
- the Nodus worker's declared guest-state environment
- every import under `AINDY/`

**Must Hold**
- [x] The worker declares `NODUS_WORKFLOW_AUTOSWEEP=0` (the only guest-side actor, which could only dead-letter, is off).
- [x] Nothing under `AINDY/` imports `nodus_lang_workflow`.

**Known Exceptions**
- None. Adding a guest-side resumer or a host read of guest state requires first deciding which store is authoritative for the same run (contract §4, §7; DEC-039).

**Enforcement Path**
- `AINDY/runtime/nodus_worker.py::declare_guest_state_environment`
- `docs/runtime/DURABLE_STATE_OWNERSHIP_CONTRACT.md` §4

**Tests**
- [x] `tests/unit/test_durable_state_ownership.py::test_the_host_imports_nothing_from_the_guest_workflow_store`
- [x] `tests/unit/test_guest_state_declaration.py`

---

## 8. Readiness And Degraded-Mode Invariants

### INV-READY-001
**Status:** `stable`

**Invariant**
Readiness must reflect whether the runtime can safely perform the class of work it claims to be ready for.

**Scope**
- readiness endpoint behavior
- dependency availability
- runtime-only deployment
- partial infrastructure conditions

**Must Hold**
- [ ] Ready means execution capability is present for the documented deployment profile.
- [ ] Missing critical dependencies prevent misleading readiness.
- [ ] Partial readiness states are documented where supported.

**Known Exceptions**
- Registry restore may hold readiness at `503 restore_pending` or `503 degraded` before deeper health logic is consulted.
- Some non-critical dependencies are allowed to degrade rather than block readiness.

**Enforcement Path**
- `AINDY/routes/health_router.py::_readiness_response()`
- `AINDY/platform_layer/health_service.py::get_readiness_report()`
- `AINDY/platform_layer/health_service.py::derive_public_status()`
- `AINDY/startup.py` runtime condition publication helpers

**Tests**
- [x] `tests/unit/test_partial_infrastructure_readiness.py::test_postgres_down_blocks_readiness`
- [x] `tests/unit/test_partial_infrastructure_readiness.py::test_critical_schema_down_blocks_readiness`
- [x] `tests/unit/test_partial_infrastructure_readiness.py::test_redis_down_does_not_block_readiness_when_not_required`
- [x] `tests/unit/test_partial_infrastructure_readiness.py::test_all_critical_deps_healthy_returns_ready`
- [x] `tests/unit/test_startup_readiness.py::test_readiness_returns_503_when_restore_pending`
- [x] `tests/unit/test_startup_readiness.py::test_startup_incomplete_blocks_readiness_outside_testing_mode`
- [x] `tests/unit/test_operability_contracts.py::test_critical_tier_derives_unhealthy_status`
- [x] `tests/unit/test_operability_contracts.py::test_degraded_database_derives_unhealthy_status`
- [x] `tests/unit/test_operability_contracts.py::test_degraded_execution_engine_derives_unhealthy_status`
- [x] `tests/unit/test_operability_contracts.py::test_degraded_non_critical_service_derives_degraded_status`
- [x] `tests/unit/test_operability_contracts.py::test_health_endpoint_returns_503_when_system_is_critical`
- [x] `tests/unit/test_operability_contracts.py::test_health_endpoint_returns_200_for_degraded_non_critical_system`
- [x] `tests/unit/test_operability_contracts.py::test_ready_503_on_restore_pending_has_status_and_reason`
- [x] `tests/unit/test_operability_contracts.py::test_ready_503_on_registry_incomplete_has_parseable_detail`

### INV-READY-002
**Status:** `internal-stable`

**Invariant**
Degraded mode must be explicit about what remains safe and what is unavailable.

**Scope**
- degraded startup
- dependency outages
- temporary loss of scheduler/event infrastructure
- runtime-only operational fallback

**Must Hold**
- [ ] Degraded mode is visible to operators.
- [ ] Unsupported operations fail explicitly.
- [ ] Safe operations remain identifiable.

**Known Exceptions**
- Some degraded states are documented as safe degraded and allow continued internal operation.
- Some unsafe degraded states intentionally keep the server running for diagnostics while readiness remains not ready.

**Enforcement Path**
- `AINDY/startup.py::_handle_runtime_degradation()` and runtime condition publication
- `AINDY/platform_layer/health_service.py::get_readiness_report()`
- `AINDY/routes/health_router.py::_build_health_response()`
- `AINDY/routes/health_router.py::_readiness_response()`

**Tests**
- [ ] Add degraded-mode tests here
- [ ] Add safe-vs-unsafe degraded condition tests here

---

## Test Mapping

Populate this section as invariants are adopted.

This table is the **authoritative** status per invariant. `../governance/INVARIANT_TEST_MAPPING.md`
mirrors it and adds integration/API test anchors and the gap plan. Update both together.

| Invariant ID | Test File(s) | Test Type | Status |
|---|---|---|---|
| INV-STARTUP-001 | tests/unit/test_platform_only_startup.py | startup/regression | covered |
| INV-STARTUP-002 | tests/unit/test_startup_readiness.py, tests/unit/test_runtime_public_contract.py | route/health | covered |
| INV-SCHED-001 | tests/unit/test_scheduler_wait_resume.py, tests/unit/test_flow_rehydration_owns_the_unit.py, tests/unit/test_fr31_rehydrated_resume_finds_the_flow.py | scheduler/regression | covered |
| INV-SCHED-002 | tests/unit/test_fr31_rehydrated_resume_finds_the_flow.py | recovery/regression | **partial** — idempotent re-rehydration untested (REHYDRATION-GUARD-TESTS-1) |
| INV-WAIT-001 | tests/unit/test_scheduler_wait_resume.py | scheduler/matching | covered |
| INV-WAIT-002 | tests/unit/test_scheduler_wait_resume.py | scheduler/duplication | covered |
| INV-SYSCALL-001 | tests/unit/test_syscall_not_ready.py, tests/unit/test_syscall_contract.py | bootstrap/dispatch | covered |
| INV-SYSCALL-002 | tests/unit/test_syscall_not_ready.py, tests/unit/test_syscall_contract.py, tests/unit/test_idempotency_gate.py | dispatch/security | covered |
| INV-TENANT-001 | tests/unit/test_extension_boundary_contract.py, tests/unit/test_security_isolation.py, tests/unit/test_syscall_not_ready.py | isolation/regression | covered (dispatch); resume continuity untested |
| INV-TENANT-002 | tests/unit/test_extension_boundary_contract.py, tests/unit/test_security_isolation.py | capability/regression | covered |
| INV-EVENT-001 | tests/unit/test_deployment_profiles.py | deployment-profile | partial |
| INV-EVENT-002 | — | recovery/watchdog | **partial** — the skip guards are untested since #685 (REHYDRATION-GUARD-TESTS-1) |
| INV-READY-001 | tests/unit/test_partial_infrastructure_readiness.py, tests/unit/test_startup_readiness.py, tests/unit/test_runtime_degraded_modes.py, tests/unit/test_operability_contracts.py | readiness/integration | covered |
| INV-READY-002 | tests/unit/test_runtime_degraded_modes.py | degraded-mode/integration | partial |
| INV-OWN-001 | tests/unit/test_flow_rehydration_owns_the_unit.py, tests/unit/test_resume_callbacks_are_reconstructible.py | recovery/authority | covered |
| INV-OWN-002 | tests/unit/test_durable_state_ownership.py, tests/unit/test_resume_callbacks_are_reconstructible.py | transport/reconstruction | covered |
| INV-OWN-003 | tests/unit/test_durable_state_ownership.py, tests/unit/test_guest_state_declaration.py | guest-store/census | covered |

---

## Release Review Checklist

Use before runtime releases that touch scheduler, startup, syscalls, events, isolation, or readiness.

- [ ] Which invariants were touched?
- [ ] Were any invariants weakened, expanded, or reinterpreted?
- [ ] Do associated tests still prove the intended behavior?
- [ ] Did any deployment profile change the guarantee level?
- [ ] Do release notes need to call out any contract change?

