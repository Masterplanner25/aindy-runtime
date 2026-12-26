---
title: "Runtime Test Strategy"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime Test Strategy

> **Re-verified 2026-12-26.** The model (seven test classes, priorities, risk-based expectations)
> still holds. Two sections are added below:
> - **"Where each class lives today":** the suites, markers and CI jobs that implement it.
> - **"Rules this repo learned the hard way":** pointers to `TRUSTING_A_GREEN_CHECK.md` and the
>   CLAUDE.md test hazards.
>
> The "Minimum Test Set To Strengthen First" list now carries a status per item; most shipped,
> with the gaps that remain named. Also removed a stray byte-order mark. There is **no coverage
> threshold** in CI: coverage is uploaded as an artifact and not gated, consistent with
> "coverage is useful, but insufficient".

This document defines the testing strategy that should support `aindy-runtime` as a trusted-internal runtime platform.

Its purpose is to connect runtime maturity claims to concrete test classes.

This is not a test inventory. It is a testing model.

---

## Canonical Principle

A runtime is not well tested because it has many tests.

A runtime is well tested when the tests protect:

- execution truth
- startup truth
- readiness truth
- degraded-mode truth
- tenant/capability enforcement
- shipped artifact behavior
- downstream contract stability

The goal is not test volume.
The goal is protection of runtime guarantees.

---

## Testing Priorities

Order of importance:

1. execution-critical correctness
2. startup and recovery correctness
3. security and isolation enforcement
4. readiness and degraded-mode truthfulness
5. stable runtime-surface compatibility
6. artifact and release verification
7. broader regression coverage and tooling confidence

---

## Test Classes

### 1. Invariant Tests
These prove the runtime behaviors documented in `EXECUTION_INVARIANTS.md`.

Priority areas:
- startup sequencing
- scheduler lifecycle
- wait/resume correctness
- syscall readiness and dispatch
- tenant/capability continuity
- event delivery and recovery
- readiness/degraded-mode behavior

Purpose:
- prevent semantic drift in execution-critical behavior

### 2. Contract Tests
These verify stable and conditionally stable runtime surfaces.

Priority surfaces:
- `/api/version`
- `/health`
- `/ready`
- documented runtime metadata and status semantics
- narrow stable syscall surfaces where applicable

Purpose:
- protect downstream repos and operators from accidental contract breakage

### 3. Integration Tests
These validate the runtime against real dependency interactions.

Examples:
- database-backed startup and execution
- Redis-backed event bus behavior
- rehydration and resume behavior
- deployment-profile-sensitive readiness behavior

Purpose:
- catch failures that unit tests cannot model well

### 4. Degraded-Mode Tests
These validate truthfulness under partial failure.

Examples:
- restore pending
- registry restore incomplete
- event bus local-only fallback
- required dependency missing
- scheduler or rehydration failure
- readiness blocked under unsafe degraded conditions

Purpose:
- ensure the runtime does not overstate safety when partially broken

### 5. Security and Isolation Tests
These validate the trusted-internal security posture and its limits.

Examples:
- tenant enforcement checks
- capability enforcement checks
- schema-before-side-effect behavior
- extension-trust-path restrictions
- fail-open vs fail-closed behavior where explicitly documented

Purpose:
- keep security claims aligned with reality

### 6. Artifact Tests
These validate the shipped runtime artifact rather than just the repo source.

Examples:
- clean install of built artifact
- runtime entrypoint behavior from installed package
- smoke verification of stable runtime surfaces from installed artifact

Purpose:
- prevent source-tree-only confidence

### 7. Cross-Repo Compatibility Tests
These validate that runtime releases do not accidentally break SDK/UI consumers.

Examples:
- SDK compatibility with stable runtime endpoints
- UI compatibility with health/readiness/version semantics
- compatibility checks for documented downstream-consumed fields

Purpose:
- keep repo boundaries honest and supportable

---

## Recommended Test Pyramid For This Runtime

This runtime should not use a naive app-style pyramid.

A better mix is:

- a strong base of focused invariant and contract tests
- a meaningful layer of integration and degraded-mode tests
- a smaller but mandatory layer of artifact and cross-repo checks

Reason:
- the biggest failures here are semantic, operational, and contractual
- not just local unit regressions

---

## Required Mapping From Docs To Tests

Each of these documents should drive concrete test work:

### `EXECUTION_INVARIANTS.md`
Should map to:
- invariant tests
- startup/recovery tests
- scheduler/syscall/regression tests

### `DEGRADED_MODE_MATRIX.md`
Should map to:
- degraded-mode tests
- readiness truthfulness tests
- dependency-loss integration tests

### `SECURITY_POSTURE.md`
Should map to:
- security enforcement tests
- trusted-internal posture verification
- extension trust and tenant/capability tests

### `CROSS_REPO_COMPATIBILITY.md`
Should map to:
- downstream compatibility checks
- stable-surface contract tests

### `RUNTIME_STABILITY_INDEX.md`
Should map to:
- stronger testing for `stable` and `conditionally stable` surfaces
- lighter expectations for `experimental`
- no downstream compatibility reliance on `internal only`

---

## Test Coverage Guidance

Coverage percentage is useful, but insufficient.

### Coverage Should Be Interpreted By Surface Type
- `stable` surfaces should have strong contract coverage
- execution-critical internals should have strong invariant coverage
- degraded-mode behavior should have explicit scenario coverage
- internal-only surfaces do not need the same public-contract test burden, but still need correctness tests where blast radius is high

### Warning
A low overall coverage threshold may be acceptable temporarily, but it should not be mistaken for runtime-grade assurance.

The runtime should increasingly ask:

- are the dangerous paths tested?
- are the public surfaces defended?
- are degraded and recovery states exercised?

---

## Risk-Based Test Expectations

### Low-Risk Change
Examples:
- docs only
- logging or observability only
- internal cleanup with no public/runtime-semantic effect

Expected:
- targeted unit/regression validation as appropriate

### Medium-Risk Change
Examples:
- readiness logic refinement
- deployment-profile behavior updates
- route payload changes on stable surfaces

Expected:
- contract tests
- targeted integration tests
- degraded-mode review if relevant

### High-Risk Change
Examples:
- scheduler behavior
- wait/resume changes
- rehydration changes
- syscall dispatcher behavior
- startup ordering changes
- tenant/capability enforcement changes

Expected:
- invariant tests
- integration tests
- degraded-mode tests if relevant
- artifact verification
- downstream compatibility review if relevant

---

## Minimum Test Set To Strengthen First

If the runtime cannot improve everything at once, the highest-leverage additions are:

1. startup sequencing and readiness truth tests
2. scheduler wait/resume and rehydration tests
3. syscall not-ready and enforcement tests
4. degraded-mode profile tests for Redis/event bus and schema readiness
5. installed-artifact runtime surface smoke tests
6. at least one SDK and one UI compatibility smoke path

These would raise confidence faster than broad low-value test expansion.

*Status 2026-12-26:*
1. **Startup and readiness truth: shipped.** `test_platform_only_startup.py`,
   `test_startup_readiness.py`, `test_partial_infrastructure_readiness.py`,
   `test_operability_contracts.py`.
2. **Wait/resume and rehydration: shipped, with a gap.** `test_scheduler_wait_resume.py`,
   `test_flow_rehydration_owns_the_unit.py`, `test_fr31_rehydrated_resume_finds_the_flow.py`, plus
   the soak harness. Gap: flow rehydration's skip guards are untested (REHYDRATION-GUARD-TESTS-1).
3. **Syscall not-ready and enforcement: shipped.** `test_syscall_not_ready.py`,
   `test_syscall_contract.py`, `test_syscall_dispatch_contract.py`.
4. **Degraded-mode profiles: shipped.** `test_deployment_profiles.py`,
   `test_runtime_degraded_modes.py`.
5. **Installed-artifact smoke: shipped.** CI's `install-smoke-test`, plus Boot Smoke
   (`smoke-postgres.yml`), which boots the *published* wheel against real PostgreSQL.
6. **SDK and UI compatibility: partial.** `test_cross_repo_compatibility.py` checks the runtime
   side statically (field presence, the rename guard, served routes). No test drives the SDK or
   the SPA against a running runtime. UI-BOOT-MODE-UNWIRED-1 is what that gap hid: a pinned field
   the SPA never reads.

---

## Test Smells

These are warning signs that the test strategy is weak.

- many tests exist, but invariants are undocumented
- health responds, but readiness truth is not stressed under failure
- source tree passes, but installed artifact is unverified
- SDK/UI rely on runtime behavior that no compatibility test exercises
- degraded conditions are logged but not tested
- coverage increases without improving protection of risky paths

---

## Release-Critical Test Checklist

Before shipping a risky runtime change:

- [ ] Which invariants were affected?
- [ ] Which stable surfaces were affected?
- [ ] Which degraded conditions were affected?
- [ ] Are installed-artifact checks included?
- [ ] Are cross-repo assumptions still true?
- [ ] Are security posture claims still defended by tests?

---

## What Maturity Looks Like

The runtime test strategy is mature when:

- critical invariants are directly tested
- degraded and not-ready states are intentionally exercised
- artifact validation is routine
- downstream compatibility is checked, not assumed
- coverage serves runtime truth rather than vanity metrics

The goal is for tests to protect the runtime’s claims, not just its lines of code.

---

## Where Each Class Lives Today (added 2026-12-26)

| Class | Where | Runs in |
|---|---|---|
| Invariant, contract, security, degraded-mode (unit) | `tests/unit/` (~340 files). `tests/unit/conftest.py` auto-marks them `runtime_only` | **Runtime Contracts** (`pytest -m runtime_only`), required on every PR |
| Platform API contract | `tests/api/` | Runtime Contracts |
| Integration (real PostgreSQL + Redis) | `tests/integration/`, run with `pytest -c pytest.integration.ini` | **Integration Tests**, required on every PR (~7 min) |
| Soak / contention | `tests/integration/soak_harness.py` and `test_soak_*.py` (idempotency strict mode, at-most-once, distributed resume, scheduler dispatch, fan-out) | Integration Tests, plus an **advisory** whole-suite run with the gated flags ON |
| Work budgets (count work, never wall-clock) | `tests/integration/test_work_budget.py` | Integration Tests |
| Latency floor | `tests/integration/test_latency_floor.py` (`AINDY_LATENCY_FLOOR=1`) | `latency-floor.yml`, **on demand only** |
| Sandbox escape (real Docker boundary) | `tests/sandbox/`, marker `sandbox_escape` (never `integration`) | `sandbox-escape-linux.yml` on release tags; `macos-sandbox.yml` on demand |
| Artifact | built wheel in a clean venv; the published wheel against real PG | `install-smoke-test` (PR + publish), **Boot Smoke** (required), `publish.yml` `verify-published-wheel` |
| Schema / migration | `scripts/check_schema_version.py`; `test_runtime_alembic_head.py`; Upgrade Path Guard **and its negative control** | Runtime Contracts; `upgrade-path-guard.yml` (both required) |
| Cross-repo | `tests/unit/test_cross_repo_compatibility.py` (static; see status item 6) | Runtime Contracts |
| Dependency security | `pip-audit` (OSV) | `security-audit.yml`, required; also on `push: main` |

Markers are declared in `pytest.ini`: `runtime_only`, `integration`, `postgres`, `redis`,
`multi_instance`, `mongo`, `sandbox_escape`. **Outside `tests/unit/`, nothing marks a file**,
and a new test directory needs a job, or it never runs.

## Rules This Repo Learned The Hard Way (added 2026-12-26)

The strategy above says *what* to test. These say *how a green result can lie*. They are kept
in two places, not copied here:

- **`TRUSTING_A_GREEN_CHECK.md`**: the catalogue of checks that looked green and were not.
  Among them: a vendored shim standing in for the real library, a test-mode short-circuit
  above the real decision, and a shared fixture where a flush reads as a commit. Read it
  before citing CI as evidence.
- **CLAUDE.md §Tests — hazards that bite**:
  - A route test must call the route.
  - A guard that iterates a collection must derive it from source and assert it is non-empty.
  - A test asserting an absence needs a liveness control.
  - Mutation-test a new suite.
  - Durability assertions run on the private engine.
  - A partial local sweep is not evidence.
- **A fake must not read the real host.** EXP-037 (2026-12-26): a fake process's made-up PID
  read a real `/proc` entry on Linux, so the result depended on the CI runner.

## Relationship To Other Docs

This document should align with:

- `EXECUTION_INVARIANTS.md`
- `DEGRADED_MODE_MATRIX.md`
- `SECURITY_POSTURE.md`
- `CROSS_REPO_COMPATIBILITY.md`
- `RUNTIME_STABILITY_INDEX.md`
- `RELEASE_GATES.md`
- `TRUSTING_A_GREEN_CHECK.md` (*added 2026-12-26*)
- `AGENT_EXPERIENCE.md` — failures keyed by error text (*added 2026-12-26*)
