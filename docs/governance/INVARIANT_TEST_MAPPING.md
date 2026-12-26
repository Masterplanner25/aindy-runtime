---
title: "Invariant To Test Mapping"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Invariant To Test Mapping

> **Re-verified 2026-12-26 — status now has one owner.** `EXECUTION_INVARIANTS.md` §Test
> Mapping is the **authoritative** status per invariant. It is kept current: re-verified
> 2026-12-26 in #1131, which replaced a deleted test file. This doc's table had frozen at
> 2026-05-31: it rated invariants `partial` that the other rated `covered`, and it had no rows
> for INV-OWN-001..003.
>
> The table below now carries the authoritative status, plus the **integration-test anchors**
> this doc adds and the other omits. On disagreement, `EXECUTION_INVARIANTS.md` wins. Every test
> file cited here exists. The "Highest-Leverage Gaps" now carry a status. Also removed a stray
> byte-order mark.

This document maps the runtime invariants in `EXECUTION_INVARIANTS.md` to the current test tree in `tests/`.

Its purpose is to show:

- which invariants already have meaningful coverage
- which invariants are only partially covered
- which invariants still have obvious gaps

This is a mapping document, not a guarantee that current tests are sufficient.

---

## Status Labels

### `covered`
There is at least one reasonably direct existing test target for the invariant.

### `partial`
There is related test coverage, but it does not yet fully defend the invariant as written.

### `gap`
No clear direct existing test target was identified from the current test tree.

---

## Invariant Mapping Table

| Invariant ID | Status (authoritative: `EXECUTION_INVARIANTS.md`) | Unit targets (from that doc) | Integration / API anchors (this doc) | Open gap |
|---|---|---|---|---|
| `INV-STARTUP-001` | `covered` | `test_platform_only_startup.py` | `tests/unit/test_deployment_profiles.py`, `test_runtime_packaging.py` | — |
| `INV-STARTUP-002` | `covered` | `test_startup_readiness.py`, `test_runtime_public_contract.py` | `tests/api/test_version_api.py` | — |
| `INV-SCHED-001` | `covered` | `test_scheduler_wait_resume.py`, `test_flow_rehydration_owns_the_unit.py`, `test_fr31_rehydrated_resume_finds_the_flow.py` | `tests/integration/test_system_event_persistence.py`, `test_multi_instance_resume.py` | — |
| `INV-SCHED-002` | **`partial`** | `test_fr31_rehydrated_resume_finds_the_flow.py` | `tests/integration/test_multi_instance_resume.py` | idempotent re-rehydration untested — REHYDRATION-GUARD-TESTS-1 |
| `INV-WAIT-001` | `covered` | `test_scheduler_wait_resume.py` | `tests/integration/test_system_event_persistence.py`, `test_multi_instance_resume.py` | — |
| `INV-WAIT-002` | `covered` | `test_scheduler_wait_resume.py` | `tests/integration/test_multi_instance_resume.py` | — |
| `INV-SYSCALL-001` | `covered` | `test_syscall_not_ready.py`, `test_syscall_contract.py` | `tests/api/test_platform_syscall_contract.py`, `tests/integration/test_execution_contract.py` | — |
| `INV-SYSCALL-002` | `covered` | `test_syscall_not_ready.py`, `test_syscall_contract.py`, `test_idempotency_gate.py` | `tests/integration/test_execution_contract.py`, `test_platform_quickstart.py`, `test_idempotency_gate_e2e.py` | — |
| `INV-TENANT-001` | `covered` (dispatch) | `test_extension_boundary_contract.py`, `test_security_isolation.py`, `test_syscall_not_ready.py` | `tests/integration/test_request_context.py`, `test_platform_quickstart.py` | resumed-execution tenant continuity has no named test |
| `INV-TENANT-002` | `covered` | `test_extension_boundary_contract.py`, `test_security_isolation.py` | `tests/unit/test_extension_ownership.py`, `tests/integration/test_platform_quickstart.py` | — |
| `INV-EVENT-001` | **`partial`** | `test_deployment_profiles.py` | `tests/unit/test_event_bus_redis_url.py`, `tests/integration/test_multi_instance_resume.py` | delivery guarantees per profile not pinned |
| `INV-EVENT-002` | **`partial`** | — | `tests/integration/test_multi_instance_resume.py` (related) | skip guards untested since #685 — REHYDRATION-GUARD-TESTS-1 |
| `INV-READY-001` | `covered` | `test_partial_infrastructure_readiness.py`, `test_startup_readiness.py`, `test_runtime_degraded_modes.py`, `test_operability_contracts.py` | `tests/api/test_version_api.py`, `tests/unit/test_runtime_schema_contract.py` | — |
| `INV-READY-002` | **`partial`** | `test_runtime_degraded_modes.py` | `tests/unit/test_deployment_profiles.py` | safe-vs-unsafe degraded scenarios |
| `INV-OWN-001` | `covered` | `test_flow_rehydration_owns_the_unit.py`, `test_resume_callbacks_are_reconstructible.py` | — | *(row added 2026-12-26)* |
| `INV-OWN-002` | `covered` | `test_durable_state_ownership.py`, `test_resume_callbacks_are_reconstructible.py` | — | *(row added 2026-12-26)* |
| `INV-OWN-003` | `covered` | `test_durable_state_ownership.py`, `test_guest_state_declaration.py` | — | *(row added 2026-12-26)* |

Unit targets are under `tests/unit/`. *(2026-05-31 statuses, for history: STARTUP-001, SCHED-001,
WAIT-001/002, SYSCALL-001, TENANT-001/002 and READY-001 were `partial`, and EVENT-002 was `gap`.
Tests added since moved them.)*

---

## Existing Test Clusters Worth Reusing First

These are the best current anchors for future invariant hardening.

### Startup / Boot / Profile Cluster
- `tests/unit/test_platform_only_startup.py`
- `tests/unit/test_deployment_profiles.py`
- `tests/unit/test_runtime_packaging.py`
- `tests/unit/test_runtime_schema_contract.py`

Best use:
- startup sequencing
- runtime-only boot expectations
- dependency/profile gating
- schema-readiness-related boot truth

### Public Contract / Health / Version Cluster
- `tests/api/test_version_api.py`
- `tests/api/test_platform_syscall_contract.py`
- `tests/unit/test_runtime_public_contract.py`
- `tests/unit/test_runtime_compatibility_metadata.py`
- `tests/unit/test_runtime_degraded_modes.py`

Best use:
- `/api/version`
- `/health`
- public contract inventory
- readiness/degraded semantics
- stable vs experimental signaling

### Scheduler / Resume / Event Cluster
- `tests/integration/test_multi_instance_resume.py`
- `tests/integration/test_system_event_persistence.py`

Best use:
- wait/resume behavior
- event delivery
- cross-instance claim behavior
- scheduler wake-up semantics

### Syscall / Idempotency / Enforcement Cluster
- `tests/unit/test_syscall_contract.py`
- `tests/integration/test_execution_contract.py`
- `tests/integration/test_platform_quickstart.py`
- `tests/integration/test_idempotency_gate_e2e.py`
- `tests/unit/test_idempotency_gate.py`

Best use:
- syscall envelope and validation behavior
- capability/scope checks
- idempotency gate behavior
- runtime-facing syscall contract stability

### Extension / Trust / Boundary Cluster
- `tests/unit/test_extension_boundary_contract.py`
- `tests/unit/test_extension_hardening.py`
- `tests/unit/test_extension_ownership.py`
- `tests/unit/test_extension_provenance.py`
- `tests/unit/test_plugin_host.py`
- `tests/unit/test_plugin_sandbox_certification.py`
- `tests/unit/test_sandbox_runner.py`
- `tests/unit/test_sandbox_verification_posture.py`

Best use:
- extension posture checks
- trust-model claims
- ownership and provenance rules
- sandbox posture and plugin host behavior

---

## Highest-Leverage Gaps

These are the best next mapping-driven test gaps to close. *Status 2026-12-26:*
1. **Closed.** Startup readiness truth.
2. **Open.** Recovery / orphaned-wait visibility (REHYDRATION-GUARD-TESTS-1).
3. **Closed.** Syscall not-ready window (`test_syscall_not_ready.py`).
4. **Partial.** Profile-aware readiness (INV-READY-002, INV-EVENT-001).
5. **Partial.** Tenant isolation: dispatch is covered; resume continuity is not.

### 1. Startup Readiness Truth
Main invariants:
- `INV-STARTUP-001`
- `INV-READY-001`

Why high leverage:
- startup truth and readiness truth are core operator contracts
- they affect release gates, degraded-mode interpretation, and profile support

### 2. Recovery / Orphaned Wait Visibility
Main invariants:
- `INV-SCHED-002`
- `INV-EVENT-002`

Why high leverage:
- these are high-risk failure modes
- they directly affect stranded work and operator truth

### 3. Syscall Not-Ready Window
Main invariant:
- `INV-SYSCALL-001`

Why high leverage:
- current runtime docs explicitly care about bootstrap correctness and required syscall registration
- this is a small area with high semantic risk

### 4. Profile-Aware Readiness Under Dependency Loss
Main invariants:
- `INV-READY-001`
- `INV-READY-002`
- `INV-EVENT-001`

Why high leverage:
- this is where local-only vs distributed truth can drift
- it ties together profiles, degraded mode, and operator behavior

### 5. Explicit Tenant Isolation Regression Paths
Main invariants:
- `INV-TENANT-001`
- `INV-TENANT-002`

Why high leverage:
- current tests appear to cover tenant/capability behavior indirectly more than directly
- a runtime with strong trust-language needs clearer isolation regression targets

---

## Suggested Test-Doc Mapping Order

If the next step is to tighten tests against docs, do it in this order:

1. `INV-READY-001`
2. `INV-STARTUP-001`
3. `INV-SYSCALL-001`
4. `INV-SCHED-002`
5. `INV-EVENT-002`
6. `INV-TENANT-001`
7. `INV-TENANT-002`

Reason:
- readiness truth and startup truth are the most operator-visible
- syscall bootstrap correctness is small but dangerous
- recovery/orphan visibility is one of the highest-blast-radius weak areas
- tenant/capability coverage should become more direct once the critical operational path is clearer

---

## Practical Interpretation

This repo already has a meaningful runtime test base.

The issue is not absence of tests.
The issue is that the tests were not previously organized around the runtime invariants now documented.

That means the highest leverage is:
- not writing hundreds more tests
- but explicitly binding the dangerous runtime truths to the best existing test clusters and then filling the clearest gaps

---

## Relationship To Other Docs

This document should align with:

- `EXECUTION_INVARIANTS.md`
- `TEST_STRATEGY.md`
- `RELEASE_GATES.md`
- `DEGRADED_MODE_MATRIX.md`
- `PROFILE_SUPPORT_MATRIX.md`
- **`EXECUTION_INVARIANTS.md` §Test Mapping is authoritative for status** (*added 2026-12-26*)
