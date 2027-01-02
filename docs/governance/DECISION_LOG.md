---
title: "Decision Log"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Decision Log

This document records high-value runtime decisions that should remain visible across refactors, releases, and cross-repo coordination.

Its purpose is to reduce repeated re-litigation of core runtime decisions and to preserve the reasoning behind important boundaries and claims.

This is not a full architecture history. It is a concise decision register.

> **Re-verified 2026-12-26 (structure, not re-litigation).** Entries are records: none was
> reopened or rewritten. Checked:
> - **152 entries,** DEC-001..DEC-152, in order, with no gaps or duplicates.
> - **Statuses:** every entry has one from the vocabulary below (146 `accepted`, 5 `declined`,
>   1 `provisional`).
> - **Guard:** `tests/unit/test_decision_log_integrity.py` passes.
> - **Index:** CLAUDE.md §Recorded decisions names DEC-001..009 as a range and lists every id from DEC-010 on.
> - **Citations:** every doc an entry cites exists. The two exceptions are labelled as the app's
>   own files (`RUNTIME_2_25_0_UPGRADE.md`, `RUNTIME_2_29_1_UPGRADE.md`) and live in
>   `aindy-apps-monolith`.
>
> Corrected: the "next tier … pending" paragraph under *Future Decisions To Record*. All six of
> those designs' decisions have since been recorded, and their ids are now listed. Also removed:
> an invisible byte-order mark before the title.
>
> DEC-009 was the one `provisional` entry. The owner accepted it the same day; see its entry.
> Counts through DEC-152: 147 `accepted`, 5 `declined`, 0 `provisional`.

---

## Canonical Principle

A runtime matures faster when major decisions are explicit, reviewable, and reusable.

The goal of this log is to capture decisions that affect:

- runtime scope
- runtime guarantees
- security posture
- profile support
- release discipline
- downstream compatibility

If a decision changes, the runtime should update the record rather than rely on tribal memory.

---

## Decision Format

Use this structure for each entry:

- `ID`
- `Status`
- `Decision`
- `Why`
- `Implications`
- `Related Docs`

Suggested statuses:

- `accepted`
- `provisional`
- `superseded`
- `declined` — a considered-and-refused option, recorded so it is not re-derived (DEC-010)
- `needs review`

---

## Current Decisions

### DEC-001
**Status:** `accepted`

**Decision**
`aindy-runtime` is a trusted-internal runtime platform, not a hardened third-party in-process extension platform.

**Why**
Current documentation and architecture support a trusted-internal posture, but not a strong general hostile-code extension claim.

**Implications**
- release language must remain narrow
- extension claims must stay constrained
- stronger plugin-host claims require future hardening work

**Related Docs**
- `SECURITY_POSTURE.md`
- `RUNTIME_BOUNDARY.md`

---

### DEC-002
**Status:** `accepted`

**Decision**
Health and readiness are separate contracts and must not be conflated.

**Why**
A live runtime is not automatically safe to receive work. Operational truth depends on readiness, not just liveness.

**Implications**
- `/health` and `/ready` must remain semantically distinct
- degraded-mode handling must preserve truthful readiness
- SDK/UI should not collapse the two concepts

**Related Docs**
- `DEGRADED_MODE_MATRIX.md`
- `CROSS_REPO_COMPATIBILITY.md`
- `OPERATOR_RUNBOOK.md`

---

### DEC-003
**Status:** `accepted`

**Decision**
Local-only fallback must not be treated as equivalent to distributed runtime support.

**Why**
Cross-instance guarantees depend on dependencies and runtime conditions that local-only fallback does not satisfy.

**Implications**
- distributed profiles must require distributed prerequisites
- readiness should narrow when only local-only behavior remains
- operators and downstream consumers must not be misled

**Related Docs**
- `PROFILE_SUPPORT_MATRIX.md`
- `DEGRADED_MODE_MATRIX.md`
- `DEPENDENCY_CRITICALITY_MATRIX.md`

---

### DEC-004
**Status:** `accepted`

**Decision**
Stable runtime surfaces should remain narrow and intentionally governed.

**Why**
A broad stable surface area creates heavy compatibility burden and makes internal cleanup harder.

**Implications**
- route existence is not enough to establish stability
- SDK/UI should depend only on documented stable or conditionally stable surfaces
- internal-only surfaces should stay refactorable

**Related Docs**
- `RUNTIME_STABILITY_INDEX.md`
- `CROSS_REPO_COMPATIBILITY.md`

---

### DEC-005
**Status:** `accepted`

**Decision**
Runtime maturity should be driven by stronger guarantees and narrower scope, not by adding more platform surface area.

**Why**
Current maturity risks are mostly about scope ambiguity, security posture limits, and runtime-critical verification depth.

**Implications**
- new scope should be justified by runtime truth, not convenience
- extraction and boundary discipline are part of maturity
- “bigger runtime” is not the target state

**Related Docs**
- `RUNTIME_BOUNDARY.md`
- `../archive/AINDY_RUNTIME_90_DAY_CHECKLIST.md` (completed 2026-06-04; archived 2026-09-13)

---

### DEC-006
**Status:** `accepted`

**Decision**
Runtime-critical changes must be reviewed by impact, not by code size.

**Why**
Small changes in startup, scheduler, readiness, or security paths can carry much more risk than large local refactors elsewhere.

**Implications**
- change classification should drive review depth
- “small diff” is not a valid proxy for low runtime risk
- release discipline should follow impact class

**Related Docs**
- `CHANGE_IMPACT_MATRIX.md`
- `RELEASE_GATES.md`
- `TEST_STRATEGY.md`

---

### DEC-007
**Status:** `accepted`

**Decision**
Dependency loss must be interpreted through deployment profile, not only through generic service health.

**Why**
The same dependency can be optional in one profile and execution-critical in another.

**Implications**
- dependency classification must be profile-aware
- readiness truth must track profile truth
- operators need profile-sensitive guidance

**Related Docs**
- `DEPENDENCY_CRITICALITY_MATRIX.md`
- `PROFILE_SUPPORT_MATRIX.md`
- `OPERATOR_RUNBOOK.md`

---

### DEC-008
**Status:** `accepted`

**Decision**
Unsupported profiles should be stated plainly rather than implied by omission.

**Why**
Silence around unsupported modes encourages accidental over-claiming.

**Implications**
- hostile multitenant or marketplace-style plugin-host claims remain out of scope unless explicitly revisited
- profile support docs should remain blunt

**Related Docs**
- `PROFILE_SUPPORT_MATRIX.md`
- `SECURITY_POSTURE.md`

---

### DEC-009
**Status:** `accepted` (2026-12-26 — the owner: "yes mark DEC-009 accepted"; `provisional` from 2026-05-31 until then)

**Decision**
The minimum stable downstream contract should be anchored first around `/api/version`, `/health`, `/ready`, and documented runtime status semantics.

**Why**
These surfaces are the most important for operator truth and cross-repo coordination, and they are a narrower place to start than freezing large route sets.

**Implications**
- release and compatibility checks should prioritize these surfaces first
- broader route stability can remain narrower or conditional

**Related Docs**
- `CROSS_REPO_COMPATIBILITY.md`
- `RUNTIME_STABILITY_INDEX.md`
- `RELEASE_GATES.md`

**Accepted 2026-12-26.** Recorded as accepted because it had been carried out, not because
anything changed. `RUNTIME_STABILITY_INDEX.md` marks `/api/version`, `/health` and `/ready`
`stable`, and lists them first in its *Minimum Stable Set To Protect First*, followed by the
health-vs-readiness semantics. `tests/unit/test_cross_repo_compatibility.py` pins the
`/api/version` envelope and compatibility metadata, along with the status vocabularies:
runtime condition codes, readiness-blocker codes, and flow-run and agent-run statuses. The stable
surface has since grown past this anchor, to the stable syscalls (`_STABLE_SYSCALLS`),
`PUBLIC_API_CONTRACT.md` and `SDK_CONTRACT.md`, as "anchored *first*" anticipated. It was not
superseded: no later decision replaced it; later work built on it.

---

### DEC-010
**Status:** `accepted` (2026-09-16)

**Decision**
This log is the single register of runtime decisions. A decision made in conversation is recorded
here as `DEC-NNN` **in the PR that acts on it** — the same discipline `changelog.d/` enforces for
changelog entries. `TECH_DEBT.md` entries and `docs/design/` documents keep the decision's
*narrative* inline (they need the context) and **cite the id**; `CLAUDE.md` §Recorded decisions
is an **index** of ids, never the record. Decisions made before this date stay where they are
(`DEC-001..009` here; `TECH_DEBT.md` `DECISIONS-2026-08-01`) with pointers; they are not
back-filled except where a decision from the week this rule was written had no other formatted
home (DEC-011..019 below).

**Why**
Three places held decisions and none had a rule for which (#648 flagged it 2026-09-13). The one
with a format — this log — had not been written to since June, so the six decisions made in the
week of 2026-09-15 landed as `DECIDED` / `DECLINED` markers in prose with no id anyone could
cite. Re-litigation is prevented by a citable id, not by prose.

**Implications**
- a PR that records a decision touches this file; `tests/unit/test_decision_log_integrity.py`
  pins that every `DEC-NNN` cited anywhere in the repo exists here and that ids are unique
- an inline `DECIDED` / `DECLINED` in an entry or design doc should carry `(DEC-NNN)`; the guard
  does not enforce that yet (phase 2 if the markers drift)
- `Status` values: `accepted`, `provisional`, `superseded`, `declined` — `declined` is added for
  a considered-and-refused option, which is what most of the entries below are

**Related Docs**
- `../../CLAUDE.md` §Recorded decisions (the index), §CHANGELOG protocol (the sibling rule)
- `../../TECH_DEBT.md` `DECISIONS-2026-08-01` (the legacy batch, unchanged)

---

### DEC-011
**Status:** `accepted` (2026-09-15, #677 — `WAIT-TYPED-CONTRACT-1` phase 1)

**Decision**
A waiting node's declared `resume_schema` is recorded on the run's **state** under a reserved
key (`__pending_request`), not in a `flow_runs` column.

**Why**
An additive column makes every existing deployment owe `bootstrap-schema --reconcile` (Alembic
0018's operator note) for a defence-in-depth check. The stated cost: the DUR-4 history fold does
not reconstruct the record, so a run recovered from a torn snapshot resumes untyped — absent is
never a mismatch, so the degradation is to the pre-feature behaviour, never a wrong rejection.

**Implications**
- `test_a_state_reconstructed_by_the_fold_resumes_untyped` pins the degradation; changing either
  side (fold or record placement) is a decision, not a drift

**Related Docs**
- `AINDY/core/pending_request.py`; `TECH_DEBT.md` `WAIT-TYPED-CONTRACT-1` phase-1 record

---

### DEC-012
**Status:** `declined` (2026-09-15, #677)

**Decision**
A resumed Nodus script does **not** get its prior `nodus_output_state` seeded back into its
namespace. A re-run starts with an empty namespace plus `nodus_received_events`.

**Why**
The two-phase run-from-the-top shape is the documented contract (`NODUS_DEVELOPER_GUIDE.md` §4,
Tutorial 2). Seeding prior state would re-apply phase 1's effects on every re-run unless the
author guards them. What the script set before it parked stays readable on the waiting run's
`nodus_output_state`; it is not handed back.

**Related Docs**
- `NODUS_DEVELOPER_GUIDE.md` §4; `TECH_DEBT.md` `NODUS-RESUME-BRIDGE-1` (the question's origin)
- Narrowed 2026-11-18 by DEC-135: a resumed script reads its saved state through `prior_state(key)`; the namespace stays as decided here.

---

### DEC-013
**Status:** `accepted` (2026-09-15, #678 — `WAIT-PAYLOAD-PATH-1`)

**Decision**
The event bus never carries a resume payload. A payload's home is the durable **row**
(`flow_runs.state["event"]`), written and committed **before** the wake; the wake carries only
`event_type`, `correlation_id`, `run_id`. Any future payload path (webhook, connector, MCP)
writes the row, then wakes by `run_id` — `route_event(run_id=…)` is the reference shape.
`sys.v1.event.emit` stays a payload-less wake by construction: it names an event, not a run.

**Why**
This is exactly what makes a resume reconstructible from `run_id` alone (`FR-15`): the woken run
reads its payload off its own row on whichever instance claims it, after any restart. A payload
on the Redis message would be a second, non-durable copy with a size and ordering question
attached, delivering nothing the row does not.

**Related Docs**
- `AINDY/runtime/flow_engine/event_router.py`; `TECH_DEBT.md` `WAIT-PAYLOAD-PATH-1` close record

---

### DEC-014
**Status:** `accepted` (2026-09-15, #679 — `EU-WAIT-SIGNAL-DEAD-1`)

**Decision**
There is no request-level WAIT. `ExecutionWaitSignal` was **removed** rather than repaired; a
request's execution unit completes when its handler returns, by every path.

**Why**
The promise ("raise from any handler to park the request's unit, to be resumed later") was
unfulfillable by construction — a route has already answered its client before it can raise, and
nothing re-executes a request — nothing in four repos raised it, and its resume callbacks rolled
back on close. Building semantics for a surface with no possible caller would have been
`SUBSTRATE-WITNESS-1`'s shape.

**Implications**
- a request's unit cannot enter `waiting` by any path (pinned behaviourally and by AST)
- `execution.waiting` stays in the frozen-hash event enum with no emitter

**Related Docs**
- `EXECUTION_CONTRACT.md`; `TECH_DEBT.md` `EU-WAIT-SIGNAL-DEAD-1`

---

### DEC-015
**Status:** `declined` (2026-09-15, #680 — `FLOW-PARALLEL-1` phase 3b)

**Decision**
No `SwitchCaseEdgeGroup` type. An ordered list of `{"target", "when": "<name>"}` edges ending in
`when: "default"` **is** a switch-case.

**Why**
The design row came from MAF, where a switch subclasses fan-out because its edges have no
first-match semantics. Ours do: `resolve_next_node` takes the first matching edge in declaration
order, a non-terminal node with no match already fails the run loudly, and the order is already
in the graph signature. A distinct type would be a second spelling of one semantics; if ever
wanted for readability it is registration-time sugar expanding to the `when` list.

**Related Docs**
- `docs/design/FLOW_PARALLEL_DESIGN.md` §6a

---

### DEC-016
**Status:** `accepted` (2026-09-15, #681 — `AUTHORITY-NEGOTIATION-1` phase 2)

**Decision**
The authority WAIT gate's operator decisions are `skip` and `abort`. **Not `grant`** — the gate
cannot widen authority (design §7). **Provide-a-result** (human-as-the-tool) is *deferred*, not
declined: if built, it is a third decision on this gate, never a new gate.

**Why**
`grant` would be a second minting path, the one thing the enforcement matrix's single hard
cryptographic guarantee cannot survive. An asserted result is `EFFECT-PARTIAL-1`'s lie in a nicer
costume until it is designed on its own terms — who vouches, how it is marked, what downstream
steps may assume.

**Related Docs**
- `docs/design/AUTHORITY_NEGOTIATION_DESIGN.md` §5a

---

### DEC-017
**Status:** `accepted` (2026-09-16 — `WAIT-TYPED-CONTRACT-1` / `GUEST-BUILTINS-DEAD-1` step 2; PR to follow)

**Decision**
The guest wait contract is a host function, `await_event(event_type, schema=None)`, layered on
the three state keys (`nodus_wait_requested`, `nodus_wait_event_type`, `nodus_wait_resume_schema`),
which remain the wire contract. It sets the keys and raises to halt the script at the call; on
the resumed run it returns the payload. `nodus_builtins.py` (the raise-based `event.wait()` /
`NodusWaitSignal` design, 530 lines, zero importers) and `WorkerWaitSignal` are deleted.

**Why**
Two facts measured before deciding: nodus 5.13 **swallows host-function exceptions** into an
`{"ok": False}` result, so the raise-based design could never have worked on any version; and
`wait` is a **reserved nodus built-in** (`builtins/coroutine.py`) that cannot be registered over
— the `NODUS-SYS-SURFACE-1` trap under another name. The halt still works because the worker
checks `nodus_wait_requested` before it looks at `ok`. The keys were already the documented API;
the function is the ergonomic surface over them.

**Implications**
- everything before `await_event()` re-runs on resume; the `if received == nil` guard remains
  the safe pattern unless phase-1 effects are mediated (DUR-1/2) — documented, not hidden

**Related Docs**
- `NODUS_DEVELOPER_GUIDE.md` §4; `TECH_DEBT.md` `GUEST-BUILTINS-DEAD-1`, `WAIT-TYPED-CONTRACT-1`

---

### DEC-018
**Status:** `declined` (2026-08-18, *ADK research*; back-filled from `CLAUDE.md`)

**Decision**
No first-non-`None`-wins hook precedence (`HOOK-PRECEDENCE-1`).

**Why**
Our ~40 `register_*` hooks are either keyed (one handler per key — the key disambiguates) or
run-all-and-collect (nothing is discarded). First-wins makes a handler's effect depend on
registration order relative to handlers it cannot see, so one plugin can silently suppress
another and nothing records it. What would change the answer: a genuine policy-arbitration point
where exactly one handler must win and the key cannot say which — none exists; if one appears the
right shape is an explicit declared arbiter (`DISPATCH-ADMISSION-1`'s conclusion).

**Related Docs**
- `TECH_DEBT.md` `HOOK-PRECEDENCE-1`; `COMPARATIVE_RESEARCH_INDEX.md`

---

### DEC-019
**Status:** `declined` (2026-07-12, `ECOGAP-1` phase 3 reframe; back-filled from `CLAUDE.md`)

**Decision**
No kernel deterministic replay (Temporal-style: store non-deterministic results and re-run the
code with them injected).

**Why**
Determinism is a VM concern, not a kernel one; forward-resume never re-executes code, so the
problem does not arise; and it is a constraint on every line of workflow code rather than a
feature. Six audits have cited "replay" meaning three different things — `ECOGAP-1` carries the
taxonomy: (1) event-sourced state fold, **shipped** as DUR-4; (2) deterministic code replay,
**declined**; (3) ordering replay, specified in `FLOW-PARALLEL-1`. The honest residual is the
single re-run node's un-mediated side effects.

**Related Docs**
- `TECH_DEBT.md` `ECOGAP-1`; `docs/design/DURABLE_EXECUTION_PROGRAM.md`

---
### DEC-020
**Status:** `accepted` (2026-09-16 — FR-31 / `RESUME-FLOW-UNREGISTERED-1`)

**Decision**
`agent_execution` — the AGENT_FLOW backend's `flow_name` — is resolvable for **resume only**
(`resolve_resumable_flow()`) and is never registered into the public `FLOW_REGISTRY`.
`nodus_execute` is registered at boot.

**Why**
A rehydrated resume must find the flow by the row's name, and `agent_execution` had never been
registered anywhere — so a gate-parked agent run could not survive a restart. The obvious fix,
registering it beside `nodus_execute`, would have made it startable through `sys.v1.flow.run` by
any holder of `flow.run`; `agent_execute_step` checks tool capability only when the state carries
an `execution_token`, so that path runs tools with no token — approval bypassed. Resume-only
resolution gives rehydration the dict without giving `flow.run` the name.

**Implications**
- `test_agent_execution_is_resolvable_for_resume_but_never_publicly_registered` pins both halves
- any future runtime-owned flow that is started with a direct `flow=` and labelled by name must go
  through `resolve_resumable_flow`, not `register_flow`, unless it is meant to be publicly startable

**Related Docs**
- `AINDY/runtime/nodus_execution_service.py` (`ensure_runtime_flows_registered`, `resolve_resumable_flow`)
- `TECH_DEBT.md` `FR-31 / RESUME-FLOW-UNREGISTERED-1`

### DEC-021
**Status:** `declined` (2026-09-16 — from the app's `TASK-EU-NOT-PERSISTED-1`, #363)

**Decision**
`_STATUS_TRANSITIONS` gains no `waiting → completed` edge. An execution unit completes only
from `executing`; a `waiting` unit reaches a terminal state either by resuming
(`resume_execution_unit()` → `resumed → executing`) and then completing, or by `failed`.

**Why**
`waiting` is a runtime OBLIGATION, not a display state: it means the unit is parked on an event
the scheduler will deliver and its work is unfinished. `waiting → failed` exists because
abandoning a parked unit is a truthful terminal exit; "completed while parked" would not be,
and no runtime path needs it. Adding the edge would let a parked flow or agent unit be finalised
without ever resuming, and would erase the `waiting`/`resumed` distinction the audit trail is
documented to preserve (`WHAT_THE_RUNTIME_IS.md` §"a real status machine").

The app hit this because it maps a paused human task onto `waiting` (`task_service.pause_task`)
and then steps `waiting → executing → completed` on complete, through the edge kept for
backward compatibility — the one path that skips `resumed`. The mismatch is the mapping: a
paused task is not parked on a runtime event (no `wait_condition`, nothing will wake it). The
consumer-side shapes that are truthful: leave the unit `executing` across a pause, or call
`resume_execution_unit()` before completing.

**Implications**
- `tests/unit/test_eu_transitions_dec021.py` pins the absent edge and the two truthful exits
- the compat edge `waiting → executing` stays: the runtime's own gate re-entry uses it
  (`execution_gate.py::require_execution_unit` on an existing unit)
- app handoff (next release) carries the two consumer-side shapes

**Related Docs**
- `AINDY/core/execution_unit_service.py` (`_STATUS_TRANSITIONS`, `resume_execution_unit`)
- `docs/runtime/WHAT_THE_RUNTIME_IS.md`

---
### DEC-022
**Status:** `accepted` (2026-09-16 — follows `SYSTEM-STATE-TENANT-1`, #692)

**Decision**
`sys.v1.agent.list_recent_durations` is REMOVED from `SYSCALL_REGISTRY`;
`SYSCALL_REGISTRY_MIN_COUNT` 24 → 23. `sys.v1.agent.count_runs` stays (the app's
`identity_boot_service` dispatches it).

**Why**
Its only consumer was the runtime's own `compute_current_state`, which dispatched it with no
tenant and therefore never received an answer; #692 moved that read to a direct query. After
that: `stable=False`, absent from `_STABLE_SYSCALLS`, the SDK, Claw, the app, and the MCP
allowlist. It remained reachable through `POST /platform/syscall` by any holder of
`agent.read` — a per-tenant read of raw timestamps that nothing calls. `SYSCALL_SYSTEM.md` §9
justified it as kernel-owned "because runtime/platform code depends on it", which was false
once #692 merged. A surface that exists only because a caller was deleted is a surface, not a
capability; keeping it would mean documenting and guarding something with no user.

**Implications**
- consumer-visible removal — `changelog.d` entry under Removed; no major bump (experimental,
  uncalled, and the cross-repo guard does not list it)
- the floor constant's comment now states the one legitimate reason to lower it: a deliberate
  removal citing its DEC-NNN, in the same PR
- `tests/unit/test_syscall_removed_dec022.py` pins the absence so a re-registration is a decision

**Related Docs**
- `AINDY/kernel/syscall_registry.py`
- `docs/runtime/SYSCALL_REFERENCE.md`, `docs/runtime/SYSCALL_SYSTEM.md`
- `TECH_DEBT.md` `SYSTEM-STATE-TENANT-1`

### DEC-023
**Status:** `accepted` (2026-09-16 — `ROUTE-AST-UNWIRED-1`, #698)

**Decision**
The route execution contract is enforced at REQUEST time by the wrapper
`enforce_registered_route_execution` installs on every registered, non-exempt route, and by
nothing else. The boot-time AST validator `validate_registered_route_execution` is DELETED,
not wired. The boot-time property that is true — every non-exempt route on the registered app
carries the wrapper — is pinned by a derived census over the real app.

**Why**
The validator was never called by the application (three references repo-wide: its
definition and one test), and by that test it raised on a route that works — a module-level
alias of `execute_with_pipeline` — because it resolved calls by NAME inside one module. Wiring
it would fail boot on a working application; teaching it cross-module, alias-aware resolution
is building a static analyser whose only gain over the request-time refusal is catching a
bypass before the first request, on a surface the per-route probe suite (FR-25b) already
drives. Leaving a stricter, unrunnable twin beside the real guard is what let a "boot-time
refusal" be CLAIMED in the first place (catalogue variant 8). The honest guarantee is the
wrapper: it judges what HAPPENED on the request, not what the source looks like.

**Implications**
- `route_execution_guard.py` is smaller by the AST machinery; its module docstring now states
  the guarantee precisely (request-time; required only where the router declared
  `require_execution_context`; admin / user-agent / automation routers wrapped but not required)
- `test_every_registered_non_exempt_route_is_wrapped_for_execution_enforcement` replaces a
  one-route check with a derived census over `register_routes` (non-empty asserted); unwiring
  the wrapper at boot turns it red
- any future "structural proof" of the contract must be a CI check over the real app, not a
  runtime function with no call site

**Related Docs**
- `AINDY/core/route_execution_guard.py`
- `docs/runtime/EXECUTION_CONTRACT.md` (status note corrected)
- `TECH_DEBT.md` `ROUTE-AST-UNWIRED-1`

---
### DEC-024
**Status:** `accepted` (2026-09-16 — `RETRY-CLASSIFY-1`, #703)

**Decision**
`execute_with_retry` and `_execute_with_retry` in `AINDY/core/retry_policy.py` are DELETED, not
taught the new failure payload. The runtime's three retry loops — flow node
(`runner_steps.py`), tool step (`nodus_adapter.py`) and the compiled plan's guest `while` —
are inline and are the only loops; the module's retry primitive is `decide_retry()` (classify +
decide + count), which each of them calls.

**Why**
Both helpers had zero callers (the only other `execute_with_retry` in the tree is an unrelated
local closure in `scheduler_service.py`). `RETRY-CONTEXT-1`'s argument that "the runtime owns
the loop" named this helper as the loop; a channel threaded only through it would have been
covered, correct and unreachable — `ROUTE-AST-UNWIRED-1`'s shape (catalogue variant 8), and
the reason DEC-023 deleted rather than wired. `RETRY_POLICY.md` had already recorded the zero
callers; the entry's "five sites" count was the copy that was wrong.

**Implications**
- `backoff_ms` / `exponential_backoff` remain declared-and-unapplied (`RETRY_POLICY.md`
  §Backoff); introducing real backoff now means calling `_sleep_before_retry` from a loop
- phase 2 (`RETRY-CONTEXT-1`) threads its scope into the three real loops, not a helper

**Related Docs**
- `docs/design/RETRY_CLASSIFICATION_AND_CONTEXT_DESIGN.md` §2
- `docs/runtime/RETRY_POLICY.md`

---

### DEC-025
**Status:** `accepted` (2026-09-16 — `RETRY-CLASSIFY-1`, #703)

**Decision**
A failure's class is a STRING on the result dict — `failure_class`, one of
`transient | cancelled | permission | not_found | invalid | fatal` — set by the RAISING SITE
(`execute_tool`'s refusals, the dispatcher's error envelope). The substring table survives only
as the fallback for an un-classed string, and when it fires the record says so
(`classified_by="substring"`); an unmatched string stays `transient` (`"default"`), so the
flip changed nothing for any string the table did not already stop. Only `transient` is
retryable.

**Why**
Not an exception hierarchy: the three loops consume result DICTS, and the guest boundary swallows
host exceptions into `ok: False` — a type cannot cross it, a string can (the same reason
`syscall_outcome.py`'s vocabulary is strings). Not a per-tool `retryable_errors=[...]`
declaration on `register_tool`: that is the substring table moved into the manifest. Measured
before the change: `execute_tool`'s own *cancelled*, *missing token* and *enforcement crashed*
refusals matched no needle and read RETRY. `execute_tool` already returned `"cancelled": True`
beside the string on one refusal — this generalises that precedent.

**Implications**
- every `"success": False` return in `tool_registry.py` must carry `failure_class` (AST census,
  non-empty asserted; `None` allowed only where a tool's/worker's own failure is relayed)
- the dispatcher error envelope gains `failure_class` (additive; error envelopes only)
- `aindy_retry_classifications_total` is the operator signal; `classified_by="substring"` is the
  residue to drive to zero
- no schema: the record rides the `flow.node.*` / `agent.step.*` event payloads

**Related Docs**
- `docs/design/RETRY_CLASSIFICATION_AND_CONTEXT_DESIGN.md` §3–§5
- `docs/runtime/RETRY_POLICY.md` §Error classification
- `docs/runtime/SYSCALL_SYSTEM.md` (envelope)

---

### DEC-026
**Status:** `accepted` (2026-09-16 — `SYSEVENT-RETENTION-1`, #704)

**Decision**
The `system_events` retention job prunes LEAVES ONLY. A row referenced by any of the five
columns that point at `system_events.id` — `system_events.parent_event_id`,
`agent_events.system_event_id`, `memory_nodes.source_event_id`, `memory_nodes.root_event_id`,
`event_edges.source_event_id` / `target_event_id` — is never eligible, whatever its type's
class. The `event_edges` pair is in the predicate even though the database would not refuse
that delete.

**Why**
Four of the five constraints are `NO ACTION`: a referenced event cannot be deleted at all, and a
type-and-age `DELETE` on a real deployment aborts on the first parent row it meets — a job that
aborts hourly is `SYSMAX-5`'s brownout with a new cause. The fifth is `CASCADE`, on the causal
graph `build_trace_graph` reads: the delete passes and the edge vanishes silently, which is
exactly the "missing row reads as never happened" failure `EVENT-OUTBOX-1` describes. So
"referenced" is structurally "audit", and the type classes refine that rule rather than replace
it. On the SQLite harness FKs are off, so the tests exercise the module's predicate — each
anti-join paired with a control that selects the same row once its referrer is gone.

**Implications**
- a keepalive that became a parent (e.g. a decision that led to a dispatch) is kept for free
- `event_edges`' `CASCADE` is NOT changed to `NO ACTION` — the predicate is the guard, pinned
- any future referrer of `system_events.id` must be added to `_leaf_filter`, with its control

**Related Docs**
- `docs/design/SYSEVENT_RETENTION_DESIGN.md` §2
- `AINDY/core/system_event_retention.py`

---

### DEC-027
**Status:** `accepted` (2026-09-16 — `SYSEVENT-RETENTION-1`, #704)

**Decision**
An event type with no registered retention class is KEPT — never selected, and counted on
`aindy_system_events_unclassified_rows`. The class table is a registry the runtime seeds and
the app extends (`register_event_retention`, exact names or globs), not a literal keyed on the
enum; a misspelled class is refused, never read as "keep".

**Why**
`SystemEventTypes` declares 46 names, the runtime emits 22 more as literals, and the app
registers its own — a literal table would delete a new type by omission (green-check variant
12). Default-delete-with-exceptions is the shape that loses data; default-keep-with-a-gauge is
the inverse, and the gauge turns "someone should classify this" into a number an operator sees
grow.

**Implications**
- a derived test asserts every enum type has a seed class, so the runtime's own types never
  start unclassified
- the app owns classifying its types; until it does, they cost disk, never audit

**Related Docs**
- `docs/design/SYSEVENT_RETENTION_DESIGN.md` §3
- `AINDY/platform_layer/registry.py` `register_event_retention`

---

### DEC-028
**Status:** `accepted` (2026-09-16 — `SYSEVENT-RETENTION-1`, #704)

**Decision**
The seed table in `system_event_retention.py`: failure-shaped events are `audit` regardless of
family (`execution.failed` is audit while `execution.started` is operational); `capability.*`,
`auth.*`, `platform.*`, dead-letter and recovery events are audit; the execution ledger, traces,
embeddings, syscall and signal events are `operational`; `watchdog.scan.completed` and
`health.liveness.completed` are `keepalive`. **`autonomy.decision` is `operational`** — the one
class decided rather than derived.

**Why**
A failure is the row a support conversation starts from; its siblings say the run existed.
`autonomy.decision` (25k rows of "deferred" on the FR-18 stack) is also the only record of why
a trigger did not fire — but a decision old enough to prune is one nobody is still asking about,
and a decision that led to a dispatch became a parent and is kept by DEC-026. If wrong, the
class is one `register_event_retention` line.

**Related Docs**
- `docs/design/SYSEVENT_RETENTION_DESIGN.md` §4

---

### DEC-029
**Status:** `accepted` (2026-09-16 — `SYSEVENT-RETENTION-1`, #704)

**Decision**
Defaults: `operational` 90 days, `keepalive` 7 days, `audit` never by age (no override exists).
`AINDY_SYSEVENT_RETENTION` ships UNSET — no job registered, the pre-existing behaviour;
`report` runs the selection and logs per-type counts without deleting; `prune` deletes in
committed batches. An unrecognised value is off.

**Why**
An operator reads one report before the first real run, and a typo must never delete rows.
The design considered shipping `report` as the default value; the env var ships unset instead so
that upgrading changes nothing until someone chooses — the same discipline as every other
default-off capability here.

**Related Docs**
- `docs/design/SYSEVENT_RETENTION_DESIGN.md` §5, §8
- `AINDY/.env.example`

---

### DEC-030
**Status:** `accepted` (2026-09-16 — `LEASE-FENCE-1`, #705)

**Decision**
The background lease carries one integer, `background_task_leases.fence`, incremented ONLY on a
takeover of an expired lease (1 on the first claim, unchanged on renew). Alembic `0019`; a row
predating the column reads 0 and its next takeover makes it 1.

**Why**
Expiry bounds how long two leaders coexist and says nothing about what the stale one writes
before its next tick — and a job already running when the lease is lost runs to completion as
leader. A fence that moves only on takeover is exactly the generation counter Pi's writer lease
and Temporal's shard `RangeID` carry; renew must not move it, or a leader's own heartbeat would
refuse its own in-flight job.

**Related Docs**
- `docs/design/LEASE_FENCE_DESIGN.md` §3a
- `alembic/versions/0019_background_task_lease_fence.py`

---

### DEC-031
**Status:** `accepted` (2026-09-16 — `LEASE-FENCE-1`, #705)

**Decision**
The check is `assert_lease_fence(db, held)`: a `FOR SHARE` read of the lease row INSIDE the
job's own transaction, before its commit, raising `LeaseFenceLost` on mismatch. It is NOT a
wrapper that consults the elector's local `is_leader` before starting a job.

**Why**
The local boolean is the same belief the stale leader already holds — updated on its next
successful tick, which a stalled process has not had; a wrapper on it is a second copy of the
thing that is wrong. `FOR SHARE` reads the row under a lock a takeover must contend for:
a takeover's `FOR UPDATE` blocks until the job's transaction ends, so a job that passed commits
before anyone can lead; one that already committed leaves a higher fence. Refused, not asked.
On SQLite the lock clause is a no-op (as `claim_lease` already documents), so the unit suite
pins the comparison and an integration test pins the blocking.

**Implications**
- `expected_fence=None` (in-process profile; no elector) skips the check — refusing there would
  stop maintenance on every non-distributed deployment
- the elector exposes its fence only while leader; a claim that raised leaves the hold stale

**Related Docs**
- `docs/design/LEASE_FENCE_DESIGN.md` §3b, §4
- `tests/integration/test_lease_fence_contention.py`

---

### DEC-032
**Status:** `accepted` (2026-09-16 — `LEASE-FENCE-1`, #705)

**Decision**
Two jobs are fenced — `recover_orphaned_approved_runs` and `deferred_async_job_retry` — and the
other leader-only jobs are deliberately NOT.

**Why**
Read for what a second leader running the same job at the same moment would do: ten of thirteen
re-run harmlessly (CAS-guarded, status-filtered, atomic queue ops, or process-local). The orphan
job spawns `execute_run` per row, whose entry guard is a read-then-set that `CLAUDE.md` says not
to guard twice because "the 10-minute threshold ensures the original thread is dead" — an
argument that holds for ONE leader. The deferred-job path double-dispatches a handler. A fence on
the idempotent ten is a row lock per job for nothing, and contention on the lease row delays
takeover, the one thing the elector must stay fast at.

**Related Docs**
- `docs/design/LEASE_FENCE_DESIGN.md` §2, §6

---

### DEC-033
**Status:** `accepted` (2026-09-16 — `LEASE-FENCE-1`, #705)

**Decision**
`execute_run` is untouched: no second CAS is added to its entry guard.

**Why**
`CLAUDE.md` declines it, and the fence is what makes that decline hold under two leaders: the
window shrinks from "as long as the stale leader stays stale" to the length of one job's
dispatch decision. Closing the last milliseconds would mean a CAS in a path that `approve_run`
also calls, for a race the fence has already made unobservable in practice.

**Related Docs**
- `docs/design/LEASE_FENCE_DESIGN.md` §3c
- `CLAUDE.md` §Agent approve path

---

### DEC-034
**Status:** `accepted` (2026-09-16 — `OTEL-GENAI-SEMCONV-1`, #706)

**Decision**
"Adopt the GenAI semantic conventions" means EMIT three new span kinds — `chat {model}`,
`execute_tool {tool}`, `invoke_agent {agent}` — at the three chokepoints that already exist
(the four provider clients, `execute_tool`, `execute_run`), additively. The two existing span
names, `syscall.{name}` and `async_job.{task}`, are unchanged: semconv has no vocabulary for a
syscall, and a `gen_ai.*` name for one would be false alignment.

**Why**
Measured before the change, the runtime emitted no LLM, tool or agent span at all and
`set_attribute` had zero call sites; the entry's "rename a public surface" risk applied to five
attribute keys on two span kinds. Standard tooling could not read our traces not because the
names were wrong but because the operations it looks for were not there.

**Related Docs**
- `docs/design/OTEL_GENAI_SEMCONV_DESIGN.md` §1, §2

---

### DEC-035
**Status:** `accepted` (2026-09-16 — `OTEL-GENAI-SEMCONV-1`, #706)

**Decision**
The token meter lives INSIDE the span helper: a provider client wraps its raw call in
`with llm_operation(...) as op:` and calls `op.record(response)`, which is the one call to
`observe_llm_usage`. A direct `observe_llm_usage` call in a client is refused by the derived
census guard, and a `with` that never records is refused too.

**Why**
One seam, one shape: a client cannot meter without tracing or trace without metering, and the
census (`test_token_meter.py`, itself the answer to catalogue variant 12) asserts exactly that
with one more `With` node to find. The meter's own accounting is untouched — `record` calls it
exactly once, and the double-count guard moved its count from `observe_llm_usage` to `record`.

**Related Docs**
- `docs/design/OTEL_GENAI_SEMCONV_DESIGN.md` §3
- `AINDY/platform_layer/genai_telemetry.py`

---

### DEC-036
**Status:** `accepted` (2026-09-16 — `OTEL-GENAI-SEMCONV-1`, #706)

**Decision**
`enduser.id` is emitted beside `user.id` on the `syscall.*` span for one release; `user.id`
is dropped the release after. This is the only rename; `trace.id` stays (redundant with the
span's own trace id, not wrong, and a consumer may filter on it).

**Why**
The entry's "additive first, both emitted for a release, documented removal" protocol, applied
to the only key it actually applies to — `user.id` exists on the syscall span alone; the async
job span carries `job.name`/`job.id`/`trace.id`.

**Related Docs**
- `docs/design/OTEL_GENAI_SEMCONV_DESIGN.md` §5

---

### DEC-037
**Status:** `accepted` (2026-09-16 — `OTEL-GENAI-SEMCONV-1`, #706)

**Decision**
`gen_ai.client.token.usage` and `gen_ai.client.operation.duration` are emitted through an OTel
`MeterProvider` beside the `TracerProvider`, over the same OTLP endpoint — BESIDE the Prometheus
`aindy_llm_*` counters, never instead of them. Dimensions stop at provider and model (plus
`gen_ai.token.type`); tenant attribution stays on the span (`enduser.id`) where cardinality is
free.

**Why**
The Prometheus names are the operator surface the governor accrues from and the soak harness
reads; two names for one number on two pipelines is the design. Per-tenant labels on a metric
are a time series per customer (`token_meter.py` records why they were left out).

**Related Docs**
- `docs/design/OTEL_GENAI_SEMCONV_DESIGN.md` §6, §7

---

### DEC-038
**Status:** `accepted` (2026-09-16 — `OTEL-GENAI-SEMCONV-1`, #706)

**Decision**
Content capture is OUT: no `gen_ai.input.messages` / `gen_ai.output.messages`, no prompt or
completion bodies on any span or event, and a test refuses any `gen_ai.input*` / `gen_ai.output*`
attribute on an emitted span. Auto-instrumentation packages (`opentelemetry-instrumentation-openai`
et al.) are NOT used — they patch the SDK clients, would produce a second span per call beside
ours, and enable content capture by default in some versions.

**Why**
A data-handling decision with its own answer — MAF ships it opt-in for exactly that reason — and
it needs its own proposal. Our seam is the four clients we own.

**Related Docs**
- `docs/design/OTEL_GENAI_SEMCONV_DESIGN.md` §6, §7

---

### DEC-039
**Status:** `accepted` (2026-09-16 — `ORCHESTRATOR-SPLIT-1`, #707)

**Decision**
Option (a) of `ORCHESTRATOR-SPLIT-1` — implement `WorkflowStore` over this runtime's PostgreSQL
and inject it so the guest's workflow store (store 4) collapses into `flow_runs` — is DECLINED
at HEAD. The trigger that reopens it is the first time the runtime wants to READ guest run
state (a guest-side resume, a `nodus workflow` inspection surfaced in the operator console, or
`RECOVERY-GRANULARITY-1` resuming a segment from the guest's step ordinal). Until then stores
3 and 4 are write-only and advisory, and INV-OWN-003 pins that nothing under `AINDY/` imports
`nodus_lang_workflow`.

**Why**
The entry kept (a) open as the only option that made the crash-overlap moot. The contract
(`DURABLE_STATE_OWNERSHIP_CONTRACT.md` §4) shows the overlap is already moot for a different
reason: the runtime never reads store 4, nodus's sweep can only dead-letter and is declared off
(#611), and a resumed node runs a fresh VM that creates a new record (DEC-012). After a crash
there is no second layer *acting* — two records of one run, not two executions. Moving a
write-only advisory store into Postgres would give the authority table a second copy of runs it
already tracks, written by the guest, read by nobody, and reaped by nothing (`running` is
non-terminal there too). A migration of state nothing consumes is not a durability improvement.

**Implications**
- `ORCHESTRATOR-SPLIT-1` closes on the contract plus this decision; `QUEUE-DURABILITY-CLASS-1`
  folds into the contract's §6 and closes with it
- INV-OWN-001..003 are adopted in `EXECUTION_INVARIANTS.md` §7
- the import census going red is the signal to re-decide §4 — not a reason to delete the test

**Related Docs**
- `docs/runtime/DURABLE_STATE_OWNERSHIP_CONTRACT.md` §4, §7
- `tests/unit/test_durable_state_ownership.py`
- `docs/design/WORKFLOW_STORE_DECLARATION_PROPOSAL.md`

---

### DEC-040
**Status:** `accepted` (2026-09-17 — `FR-35`, #712)

**Decision**
LLM usage spent inside the Nodus worker rides the worker reply as a fourth DEFERRED collection
(`llm_usage`, beside `memory_writes` / `emitted_events` / `simulated_effects`) and is recorded
in the parent by `record_llm_usage`. The filing's ask 1.

**Why**
The reply is the one channel a guest already has for things it cannot do across the process
boundary — commit, emit, accrue. One counter, one process, one registry; the same channel
carries the timing that lets the parent emit the span the worker could not.

**Related Docs**
- `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` §1–§2

---

### DEC-041
**Status:** `accepted` (2026-09-17 — `FR-35`, #712)

**Decision**
Inside the worker's deferral scope, `observe_llm_usage` appends to the ledger and observes
NOTHING else — no local counters, no `_attribute_usage`. Deferral replaces observation.

**Why**
Two accrual sites are the double-count the meter's own design rejects
(`test_a_chat_call_is_metered_exactly_once`): on a Redis-backed resource manager the worker's
accrual and the parent's replay would both land in the tenant window. The worker's Prometheus
registry is never scraped, so nothing is lost by not counting there.

**Related Docs**
- `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` §3

---

### DEC-042
**Status:** `accepted` (2026-09-17 — `FR-35`, #712)

**Decision**
The governor's ADMISSION (reserve before the call) stays in the worker: `run_one` enters
`llm_attribution_scope(tenant_id=ctx.user_id, run_id=<agent run>)` so `resolve_llm_subject()`
answers there. It is real only with a Redis-backed resource manager; with an in-memory one the
worker's window is empty and admission is vacuous on the guest path — stated, not hidden.
ACCOUNTING is the parent's, from the reply, correct on every backend.

**Why**
`llm_budget_reservation` is reserve → call → reconcile and reconcile only releases the estimate;
the call is made in the worker and cannot be refused from outside it. The two halves of the
governor therefore have different homes, and pretending one place serves both would either
double-count (accrue in the worker) or never refuse (reserve in the parent).

**Related Docs**
- `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` §3

---

### DEC-043
**Status:** `accepted` (2026-09-17 — `FR-35`, #712)

**Decision**
The parent attributes the replayed usage from the reply's EXPLICIT context — `run_id` (the agent
run when the segment belongs to one), `execution_unit_id`, `user_id` — with the ambient
ContextVars as the fallback, field by field.

**Why**
A ContextVar that happened to be set on the calling thread is how this spend was lost to begin
with; a resumed segment runs from the scheduler with no scope at all. The request context is
already carried to the worker and is the run's real identity.

**Related Docs**
- `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` §5

---

### DEC-044
**Status:** `accepted` (2026-09-17 — `FR-35`, #712)

**Decision**
For each per-call record the parent replays a `chat {model}` span with the record's own
`started_at_ms` / `duration_ms` as explicit start and end times, nested under the current span,
marked `aindy.deferred = true`, carrying `gen_ai.tool.name` when the seam knew the tool.

**Why**
The worker has no tracer provider, so #706's span was started and dropped there. A late span
with true timestamps says when the call happened, in the trace the operator is looking at; a
span with the replay's timestamps would be a lie about a call that had already finished.

**Related Docs**
- `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` §5
- `AINDY/platform_layer/genai_telemetry.py::replay_deferred_llm_span`

---

### DEC-045
**Status:** `accepted` (2026-09-17 — `FR-35`, #712)

**Decision**
The ledger carries at most `AINDY_NODUS_LLM_LEDGER_MAX` (default 256) per-call records; calls
past the cap are aggregated per `(provider, model)` into a tail of `{calls, prompt_tokens,
completion_tokens}`. Accounting reads both halves; spans are replayed from records only.

**Why**
A guest loop that makes ten thousand calls must not produce a ten-thousand-entry reply. The
tail keeps the accounting exact; what it gives up is per-call spans past the cap, which is the
right thing to lose.

**Related Docs**
- `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` §4

---

### DEC-046
**Status:** `accepted` (2026-09-17 — `HTTP-SCOPE-GAP-1` remainder; recorded provisional in #716, accepted by the owner 2026-09-17, #723 — the entry closes with it)

**Decision**
A scope answers *which verb* and a row filter answers *whose data*; they are two checks and
stay two. `execution.read`-class scopes are not widened to answer "may I read someone else's",
and no cross-owner read path is added. A run is readable by its owner (row filter
`FlowRun.user_id == user_id`, `flow_definitions_engine.py:60`) under the route's scope
(`flow_router.py:39` `_REQUIRE_PLATFORM_ADMIN` on the run routes); an operator who needs
another owner's run reads it through the operator surfaces (`/platform/*`), which are
`is_operator_principal`-gated and row-unfiltered by design.

**Why**
The entry's remainder was a design question — *"`execution.read` conflates scope with data
ownership"*. Measured at HEAD it does not conflate them: the scope is checked by the
dependency and the ownership by the query, and neither is asked the other's question. Making
a scope carry ownership (`execution.read:any`) would put an authorisation decision into a
string the key's issuer types, which is `KEY-SCOPE-ESCALATION-1`'s shape from the other side.

**Implications**
- `HTTP-SCOPE-GAP-1` closes on acceptance; its three gotchas move to the closed line.
- Any future cross-owner read is an operator route, never a scope variant.

**Related Docs**
- `TECH_DEBT.md` `HTTP-SCOPE-GAP-1`; `AINDY/services/auth_service.py::is_operator_principal`

---

### DEC-047
**Status:** `accepted` (2026-09-17 — `CLI-EXEC-SURFACE-1`; recorded provisional in #716, accepted by the owner 2026-09-17, #723 — the entry closes with it)

**Decision**
The operator half of the runtime (resume, flow list/get, queue + DLQ, trace, health) stays
HTTP-only. It is **not** added to the syscall vocabulary, so no transport — `/platform/syscall`,
the MCP allowlist, or a CLI — can reach it by being a transport. No CLI is built.

**Why**
The scope doc's §8 reframe: a terminal command is a transport over the syscall vocabulary,
and a transport cannot grant authority it does not have. The question was whether the
*operator* half should be syscall-addressable, and the answer is decided by what an operator
syscall opens — three doors at once (a route-ungated `/platform/syscall`, the MCP allowlist
where an LLM client sits, and any future CLI). A DLQ drain reachable by an LLM client is a
decision, and it is declined. The execution half (`flow.run`, `nodus.execute`, `agent.*`,
`job.submit`, `memory.*`) is already syscall-addressable and unchanged.

**Implications**
- `CLI-EXEC-SURFACE-1` closes on acceptance. `INITIATOR-IDENTITY-1` and
  `QUOTA-ACCRUAL-ORPHAN-1`'s transport notes stand on their own.
- Reopening requires a per-syscall answer to "which of the three doors", not a CLI proposal.

**Related Docs**
- `docs/design/CLI_EXECUTION_SURFACE_SCOPE.md` §8; `AINDY/mcp_server.py`

---

### DEC-048
**Status:** `accepted` (2026-09-16 — `EGRESS-INPROC-1`, #718)

**Decision**
The egress decision for a tool call — `EgressDecision(mode, domains)` — is resolved ONCE in
`execute_tool`, BEFORE the isolation branch, from the capability policies' domain allowlist and
the tool's effective `authority.network` (declared spec clamped to the tool floor, which is
`open`). Resolution: `none` → deny-all whatever the policies say; any policy domains → `scoped`
to exactly those; `scoped` with no domains → deny-all (fail-closed); `open` with no domains →
nothing to enforce. `egress_guard.resolve_egress_decision` is the one place this is computed.

**Why**
The allowlist was already computed at the right place; the *enforcement* was attached to the
wrong branch. `egress_scope` was entered around the in-process call only, and the isolated
branch returned above that `with` — so the tool the runtime distrusts enough to move out of
process was the one tool the guard never covered, flag on or off. Making the decision a value
resolved before the branch is what lets each provider enforce it; folding `authority.network`
in is what stops the spec and the policy being two vocabularies for one question.

**Implications**
- A tool that declares `authority.network="none"` is now deny-all when the flag is on — on
  both branches. Before, the tool seam ignored that axis entirely.
- Flag off: no decision is resolved, nothing changes — byte-identical envelopes.

**Related Docs**
- `docs/design/EGRESS_INPROC_DESIGN.md` §2; `AINDY/platform_layer/egress_guard.py`

---

### DEC-049
**Status:** `accepted` (2026-09-16 — `EGRESS-INPROC-1`, #718)

**Decision**
The tool worker receives the DECISION in its request payload (`{"egress": {"mode",
"domains"}}`, an additive key) and installs the socket guard PROCESS-GLOBALLY from it
(`install_process_egress`) before the plugin stack loads or the function is resolved. It never
reads capability policy. The process-global install is what closes the raw-`threading.Thread`
contextvar bypass in the worker; in-process that bypass stays open and documented.

**Why**
`tool_worker.py`'s standing rule: authority is not re-evaluated in the process the boundary
distrusts, and the worker has no db to evaluate it with. A worker runs exactly one tool, so
"this process" and "this call" are the same scope there — a global install is strictly stronger
than the contextvar and costs nothing. Closing the same bypass in-process would mean wrapping
`threading.Thread` globally, which the guard's docstring declines; the worker is where it can be
closed without that.

**Related Docs**
- `AINDY/agents/tool_worker.py`; `tests/unit/test_egress_inproc_worker.py`

---

### DEC-050
**Status:** `accepted` (2026-09-16 — `EGRESS-INPROC-1`, #718)

**Decision**
The mechanism that applied is REPORTED, never assumed: the worker's reply carries
`egress_mechanism`, and the parent's envelope carries `egress: {mode, mechanism}` (only when
enforcement is on) with `aindy.egress.mode` / `aindy.egress.mechanism` on the `execute_tool`
span. Values: `socket_guard` (in-process, both documented bypasses apply),
`socket_guard:worker` (thread bypass closed), `none` (nothing enforced — flag off, or a worker
that never saw the decision). A provider that cannot enforce a declared mode REPORTS rather
than refuses.

**Why**
The design named `env_applied.network` as the channel; that column is per execution UNIT and a
unit runs many tools, so the per-call truth belongs on the call's envelope and span. Reporting
over refusing: every host today lacks a container runner, so refusing a `none` that only the
socket guard can approximate would fail every declared tool everywhere — and the point of
`EXEC-ENV-BIND-1` was that a reader learns what BOUND, not what was asked. A reply with no
mechanism reads as `none` on purpose: a dropped decision is visible on the envelope, not
silently open.

**Related Docs**
- `docs/design/EGRESS_INPROC_DESIGN.md` §2 (the table); `EXECUTION_ENVIRONMENT_SPEC_DESIGN.md`

---

### DEC-051
**Status:** `accepted` (2026-09-16 — `EGRESS-INPROC-1`, #718)

**Decision**
`AINDY_EGRESS_ENFORCEMENT` remains the single switch and remains default-off. This change moves
WHERE a decision is enforced when the switch is on; it does not turn it on. Flipping the default
is `MEB-2b`'s soak, not this entry.

**Why**
The defect is closed for every deployment that has the flag on, and a deployment that has it off
is exactly as it was. Coupling the fix to the flip would have made a correctness fix wait on
evidence it does not need.

**Related Docs**
- `docs/design/MEDIATED_EFFECT_BOUNDARY_PROGRAM.md` (MEB-2b)

---

### DEC-052
**Status:** `accepted` (2026-09-17 — `AUDIT-CORRELATION-1`, #719)

**Decision**
Joins (1) capability → dispatch and (3) effect → dispatch close by ADDITIVE payload keys, no
schema: `syscall.executed` gains `capability` (the entry's required capability), `guarantee`
(the entry's declared execution guarantee) and `action_id` (the ledger row's key, `None` unless
the idempotency gate engaged); the tool path's admission event `capability.allowed` gains
`action_id`, computed BEFORE the event (the value is a pure hash of tool, args and run scope;
the ledger is still consulted where it always was).

**Why**
The entry said join (1) would fall out of `AUTHORITY-VALUE-1`'s `ExecutionAuthority`; that
object does not exist — the entry closed as the `child_context` clamp. The capability string
plus the run's granted set is what admitted the call, and it was already a local at the emit
site. For (3), the only join was `effect_records.execution_id = payload->>'execution_unit_id'`
— unindexed JSONB, yielding every event of the UNIT rather than the one dispatch. The
`action_id` names the dispatch and was already a local too. On the tool path the event was
emitted before the id existed; hoisting the pure computation keeps the event ORDER unchanged —
moving the event below the gate would have silenced admission on a replay.

**Related Docs**
- `docs/design/AUDIT_CORRELATION_DESIGN.md` §1; `docs/runtime/IDEMPOTENCY_CONTRACT.md` §"Reconstruction join"

---

### DEC-053
**Status:** `accepted` (2026-09-17 — `AUDIT-CORRELATION-1`, #719)

**Decision**
Join (2) environment → execution is closed by `EXEC-ENV-BIND-1`'s `execution_units.env_applied`
(what bound to the unit). The attestation remainder — the strong runner self-reporting
`mount_mode` / `network_policy` — is `SANDBOX-EVIDENCE-2`, not this entry.

**Why**
Re-measured at HEAD the join already exists; recording it here stops it being re-derived as
open work under this id.

**Related Docs**
- `docs/design/EXECUTION_ENVIRONMENT_SPEC_DESIGN.md`; `TECH_DEBT.md` `SANDBOX-EVIDENCE-2`

---

### DEC-054
**Status:** `accepted` (2026-09-17 — `AUDIT-CORRELATION-1`, #719)

**Decision**
The effect ↔ event join is a DOCUMENTED CONVENTION on the unique-indexed
`effect_records.action_id` (`uq_effect_records_action_id`). No foreign key in either direction;
no `trace_id` column on `EffectRecord`; no GIN index on `system_events.payload`.
`test_audit_correlation.py` pins the absence of a cross-table FK.

**Why**
The ledger row is committed in the gate's own session BEFORE the handler runs
(`_resolve_effect_record` commits); the event is written AFTER, on a separate session, under a
swallowing `try`. An FK from effect to event would require the event first; from event to
effect it would turn a swallowed emit failure into a constraint violation. `execution_id` is
already the stronger key on the ledger; `action_id` lookups are forensic, not hot.

**Related Docs**
- `docs/design/AUDIT_CORRELATION_DESIGN.md` §3; CLAUDE.md "EffectRecord rules"

---

### DEC-055
**Status:** `accepted` (2026-09-17 — `AUDIT-CORRELATION-1`, #719)

**Decision**
`syscall.executed` stays `operational` under `SYSEVENT-RETENTION-1` (90 d default). The join is
time-bounded by the shorter of the operational window and the effect-record TTL, and
`IDEMPOTENCY_CONTRACT.md` says so. A deployment that wants the join for longer sets
`AINDY_SYSEVENT_RETENTION_OPERATIONAL_DAYS` to match its effect TTL; it does not reclass the event.

**Why**
`syscall.executed` is the highest-volume event type; keeping it forever is the growth the
retention entry was built to stop. An effect record is a dedup key with a TTL, not a permanent
audit row, so a join bounded on both sides is the honest shape. The `error.*` / `capability.*`
classes the retention entry protected stay KEEP.

**Related Docs**
- `docs/design/SYSEVENT_RETENTION_DESIGN.md`; `AINDY/core/system_event_retention.py`

---

### DEC-056
**Status:** `accepted` (2026-09-17 — `AUTHORITY-LIFETIME-1`, #720)

**Decision**
Authority ends with the run. A capability token presented for a run in a TERMINAL status
(`TERMINAL_RUN_STATUSES` = the kernel's `AGENT_TERMINAL_STATUSES` + `refused`) is refused at
exactly the two sites `CANCEL-REACH-1` already reads — `check_tool_capability`, BEFORE the HMAC
check, and the dispatcher's agent-span gate — and nowhere else. `verify_token` / `validate_token`
stay stateless (AST-pinned): the planner path and any caller without a run keep the pure HMAC
check. A cancelled run keeps the envelope CANCEL-REACH-1 promised (`failure_class="cancelled"`,
`cancelled=True`); every other terminal status refuses as `permission`.

**Why**
`TOKEN_TTL_HOURS = 24` bound the token to the clock; a run that finished in 90 s could present
its token all day — not as a bearer escape (the ceiling and run binding hold) but as a stale
worker, a replayed request or a leaked token continuing a finished run's work. The cancel
chokepoints are the two places an effect is about to happen under a run's authority; a third
site would be a third read on the hot path for the same fact.

**Related Docs**
- `docs/design/AUTHORITY_LIFETIME_DESIGN.md` §2; `AINDY/kernel/cancellation.py`

---

### DEC-057
**Status:** `accepted` (2026-09-17 — `AUTHORITY-LIFETIME-1`, #720)

**Decision**
The read is `cancellation.py`'s existing own-session, per-run-cached read, widened to return
the status (`run_terminal_status`); `is_run_cancelled` is `== "cancelled"` over it, behaviour
pinned identical. A terminal answer is STICKY for the process lifetime — the negative cache is
the cache — so after the first terminal read a finished run costs zero queries.

**Why**
This adds NO read to the hot path: `is_run_cancelled` already ran once per tool call and once
per dispatch on every agent run. A run never leaves a terminal state (`_STATUS_TRANSITIONS`),
so re-asking is pure cost; a separate revocation list would be a second store to keep in sync.

**Related Docs**
- `docs/design/AUTHORITY_LIFETIME_DESIGN.md` §3; `tests/unit/test_authority_lifetime.py`

---

### DEC-058
**Status:** `accepted` (2026-09-17 — `AUTHORITY-LIFETIME-1`, #720)

**Decision**
Fail-OPEN, as cancel does: an unreadable run status answers "live". The token's HMAC expiry
remains the outer bound.

**Why**
Refusing an effect because a database blip made the answer unreadable would abort live work
nobody ended, and an aborted effect is not recoverable by retrying the check. A missed refusal
costs one more effect under a finished run's ceiling; a false refusal costs the run.

**Related Docs**
- `AINDY/kernel/cancellation.py` module docstring ("why it fails open")

---

### DEC-059
**Status:** `accepted` (2026-09-17 — `AUTHORITY-LIFETIME-1`, #720)

**Decision**
A `waiting` run KEEPS its authority. OpenHands' "nulled on pause" is declined; so is revocation
on `pending_approval` (no token exists yet) and any token version / rotate-on-resume.

**Why**
A parked run resumes with the same token (`FR-31`); revoking on wait would make every resume a
re-mint, which needs a grant path the authority WAIT gate was deliberately denied (`DEC-016`).
The run id is the version; a resumed run is the same run.

**Related Docs**
- `docs/design/AUTHORITY_LIFETIME_DESIGN.md` §2, §4; `DEC-016`

---

### DEC-060
**Status:** `accepted` (2026-09-17 — `EVENT-OUTBOX-1`, #721)

**Decision**
Inside a request pipeline, a queued system event is ADDED to the handler's session (add +
flush, `_persist_system_event(commit=False)`) and never committed by the event path. It rides
whatever the handler commits next; the FR-30 execution-unit finalize is the last commit on every
request, so a read-only handler's events ride that. The post-handler pass (`_apply_event_signals`)
runs only the DERIVED effects for a persisted entry — internal handlers, feedback signals, memory
capture, webhooks, the scheduler wake (`run_post_persist_effects`) — and keeps its swallowing
`try`, which is now correct: what it does is derived from the record, not the record. No outbox
table, no relay. The non-pipeline branch is untouched (it already wrote on the caller's session
and committed).

**Why**
The in-memory bucket was written AFTER the handler, on separate commits, under a swallowing
`try`: a crash between the handler's commit and that flush kept the work and lost the record —
"better index, weaker record". One store, one connection: the row belongs in the transaction
that holds the work. Every reason the buffer had is either gone (the provisional id is a
client-side uuid4 either way) or preserved (post-handler-only content still goes post-handler).

**Related Docs**
- `docs/design/EVENT_OUTBOX_DESIGN.md` §2–§3; `AINDY/core/execution_signal_helper.py`

---

### DEC-061
**Status:** `accepted` (2026-09-17 — `EVENT-OUTBOX-1`, #721)

**Decision**
The event's id stays client-assigned (`SystemEvent.id` defaults to `uuid4`); the id
`queue_system_event` returns IS the row's id. Nothing changes for a caller holding it.

**Why**
The provisional id the bucket handed out was already a client-side `uuid4`; a row added with
that id is referenceable before commit exactly as the buffered dict was.

**Related Docs**
- `tests/unit/test_event_outbox.py::test_the_returned_id_is_the_rows_id`

---

### DEC-062
**Status:** `accepted` (2026-09-17 — `EVENT-OUTBOX-1`, #721)

**Decision**
A handler that RAISES leaves no event row. The pipeline rolls the request session back before
recording `execution.failed` (`_safe_rollback_handler_work`), and only when the handler raised —
once the handler has returned, its work stands whatever the post-handler machinery does. To
make that safe, the execution-unit row is committed where it is created (`_safe_require_eu`),
so the finalize that follows the rollback still finds it.

**Why**
The design said "a handler that raises rolls back its session … the error event is written on
its own session, as today" — measured at implementation, neither held: nothing rolled the
request session back, and the pipeline's `execution.failed` emit committed the REQUEST session
through `_persist_system_event`, landing the handler's pending writes — and now its queued
events — as a side effect (that function's own comment says it wants to avoid exactly that).
Rollback semantics are the point of riding the transaction, so the pipeline now provides them.
★ Behaviour change beyond events: a handler that raises no longer has its uncommitted writes
landed by the failure event. ★ Test rule: under the shared fixture the app's rollback reaches
the OUTER transaction and erases the test's own rows — a route that answers 4xx must be tested
on the private engine (`tests/fixtures/db.py::build_private_engine`).

**Related Docs**
- `AINDY/core/execution_pipeline/resources.py`; `tests/unit/test_auth_password_change.py` (moved to the private engine)

---

### DEC-063
**Status:** `accepted` (2026-09-17 — `RECOVERY-GRANULARITY-1`, #722)

**Decision**
The per-step durable write happens at the WORKER seam — `nodus_worker.run_agent_tool`, the
`call_tool` host function — on its own short-lived session, committed, as each step completes
and before the segment's script returns. The parent's segment-end batch
(`_run_agent_segment_flow`) becomes an upsert by `(run_id, step_index)` that inserts only what
the worker did not write and fills the plan's descriptive fields (risk, description,
correlation) on rows the worker did.

**Why**
That seam already holds a session for `execute_tool`; the write crosses no new process
boundary. A crash between the tool returning and the row committing is the only window left,
and the parent's upsert covers it. Nothing about `_count_completed_segments` changes — it still
picks the segment holding the first unfinished step; replay is what makes re-running it cheap.

**Related Docs**
- `docs/design/RECOVERY_GRANULARITY_DESIGN.md` §1–§2; `AINDY/runtime/nodus_worker.py::_record_step`

---

### DEC-064
**Status:** `accepted` (2026-09-17 — `RECOVERY-GRANULARITY-1`, #722)

**Decision**
The row is `agent_steps`, keyed `(run_id, step_index)`. No new table, no new column, no unique
constraint added (query-then-write; the seam is the only concurrent writer for a run's step).
`steps_completed` keeps FR-34's meaning (successes).

**Why**
`AgentStep` already carries `(run_id, step_index, status, result, error_message, executed_at)`
— DBOS's `operation_outputs` shape. A second table would be a copy read by the same reader.

**Related Docs**
- `AINDY/db/models/agent_run.py` (`AgentStep`)

---

### DEC-065
**Status:** `accepted` (2026-09-17 — `RECOVERY-GRANULARITY-1`, #722)

**Decision**
Identity is the plan's STEP INDEX, emitted by the compiler as a third `call_tool` argument
(`call_tool(tool, args, N)`; `register_function` arity `(2, 3)`), never a call ordinal. A
hand-written `call_tool(name, args)` is unkeyed and unrecorded, as before. A failed attempt
writes a `failed` row that the next attempt of the SAME index overwrites.

**Why**
The compiled plan's retry loop lives INSIDE the guest, so attempt 2 of step 3 is the next
`call_tool` in ordinal terms; an ordinal would record it as step 4 — the mutation the suite
pins. The compiled source already knows `N` (`__step_N_result`).

**Related Docs**
- `AINDY/runtime/agent_plan_compiler.py::_step_source`; `tests/unit/test_recovery_granularity.py::test_a_retry_overwrites_the_same_row`

---

### DEC-066
**Status:** `accepted` (2026-09-17 — `RECOVERY-GRANULARITY-1`, #722)

**Decision**
Replay only on a CONTINUED run (`continuation=True`, set by `continue_crashed_agent_runs`,
threaded through the resume callback → segment chain → segment flow → `__continuation` in flow
state → the worker context) and only from a `success` row; the replayed result carries
`replayed: True`, no new row is written and no step event is emitted for it. A fresh run never
replays; a `failed` row never replays; an unreadable row executes. Not kernel replay
(`DEC-019`): a finished step's RESULT is recorded, nothing is intercepted.

**Why**
A run id is never reused, so a fresh run with a matching row is an upstream bug, and even then
executing is the safe direction. Replayed steps make no LLM call, so the FR-35 ledger and the
effect gate see nothing — which is the cost the entry is about. ★ Implementation note: the
first draft returned `None` for "no row", which also meant "a success row whose result is
`None`" — a tool that returned nothing re-ran on every continuation; found by a surviving
mutation, fixed with a sentinel.

**Related Docs**
- `docs/design/RECOVERY_GRANULARITY_DESIGN.md` §4; `AINDY/runtime/nodus_worker.py::_read_recorded_step`

---

### DEC-067
**Status:** `accepted` (2026-09-20 — `FR-40`, #731)

**Decision**
Declared-args validation outcomes observed in a nodus_vm pool worker ride the worker reply as
`args_validation` — the FIFTH deferred collection, beside `llm_usage` — as a per-tool tally
`{valid, invalid, mode, errors[], dropped_errors}`. Deferral REPLACES observation in the worker
(`DEC-041` applies unchanged): inside `args_validation_deferral_scope()` `execute_tool` neither
increments `aindy_tool_args_validation_total` nor logs the `warn` line. The parent
(`nodus_runtime_adapter.run_script`) increments the counter under the api's registry by the
tallied counts and re-emits ONE `warn` WARNING per tool naming the call count, the carried
errors and the origin. The errors carried per tool are capped at
`AINDY_TOOL_ARGS_VALIDATION_LEDGER_MAX` (default 32); past the cap only `dropped_errors` grows
and the WARNING says how many were not carried. A reply without the key records nothing.

**Why**
The 2.20.0 recipe for FR-33 — leave at `warn`, watch `outcome=invalid` read zero, then
`enforce` — could not be followed on the backend the app runs: the worker's registry never
serves `/metrics` and the pool opens it with `stderr=DEVNULL`, so "every step validated clean"
and "validation never ran" were indistinguishable from the api. Piping worker stderr into the api
log was declined by the filing and here: the frame channel is the design, and `llm_usage` is the
precedent for what crosses it. A tally rather than per-call records because the consumer is a
counter; the errors are carried because the WARNING is useless without them, and capped because
a guest can loop a malformed call. Counts are never dropped: the counter is the witness.

**Related Docs**
- `AINDY/agents/tool_registry.py::ArgsValidationLedger`, `apply_deferred_args_validation`;
  `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` (the mechanism this copies)

---

### DEC-068
**Status:** `accepted` (2026-09-20 — `FR-38` / `AUTHORITY-NEGOTIATION-1` §9; filed provisional in #732, accepted by the build, #734)

**Decision**
On the `nodus_vm` backend the WAIT gate is a GUEST WAIT raised from inside `call_tool`: the worker
sets the three guest-wait state keys (`nodus_wait_event_type = "agent.authority.decision"`, the
§5a `resume_schema`, and an `authority_gate` record) and halts the guest exactly as
`await_event()` does; the reply reads `waiting`, and the parent parks the run mid-segment with
`wait_state {event_type, authority_gate, resume_segment_index: this segment, continuation: true}`.

**Why**
The vm chain parks only between segments, at waits the plan declared; a denial happens inside a
segment, in the worker, where nothing can park today. Every primitive needed exists (the guest
wait, the durable `wait_state`, the resume route); a second wait mechanism beside DEC-017's would
be the vocabulary drift `FS-SCOPE-1` warns about. The halt-from-inside-a-compiled-step is the one
unproven assumption and is the first thing the build must test (§9.6 step 1).

★ **Refined by the build (#734).** The guest wait is raised in the worker exactly as decided, but
the FLOW layer does not park on it: inside an agent segment the `nodus.execute` node reports the
gate as a TERMINAL node result (`nodus_status: "authority_gate"`) and the segment chain — which
owns the AgentRun's park, rehydration and atomic claim, and must run the segments after this
one — parks the AgentRun and registers the re-drive. Two waits on one event would have competed,
and a flow-level resume runs on a scheduler thread the Python chain cannot be continued from.
Also found: the halt raised from `call_tool` is redundant with the compiled step's own `throw`
while `permission` stays non-retryable — kept anyway, because it halts AT the call (no failed
`__step_N_result` for the parent to ignore) and covers a hand-written script; the test pins the
difference.

---

### DEC-069
**Status:** `accepted` (2026-09-20 — `FR-38` / `AUTHORITY-NEGOTIATION-1` §9; filed provisional in #732, accepted by the build, #734)

**Decision**
An operator's `skip` on the `nodus_vm` gate is recorded as the `agent_steps` row for
`(run_id, step_index)` with `status="skipped"` and the note, and the segment is re-driven as a
continuation; `_read_recorded_step` replays a `skipped` row as
`{"success": true, "skipped": true, "result": null, "replayed": true}`. This WIDENS `DEC-066`
("replay only a `success` row") to `success | skipped` — both terminal outcomes that a tool or an
operator decided; a `failed` row still never replays. A skipped step never increments
`steps_completed`, on either backend.

**Why**
The re-drive already replays finished steps and executes the rest fresh; the skip only has to look
like a finished step to the compiled plan. Writing the row the worker would have written keeps
the record honest (the step index has an outcome, and it says `skipped`, with who said so), and
keeps `steps_completed` a count of successes (FR-34) — the filing's second small thing was a
`skipped` step counted as completed on `agent_flow`.

---

### DEC-070
**Status:** `accepted` (2026-09-20 — `FR-38` / `AUTHORITY-NEGOTIATION-1` §9; filed provisional in #732, accepted by the build, #734)

**Decision**
`AUTHORITY_NEGOTIATED` is recorded FROM THE WORKER on its own short-lived session, the way
`agent_steps` rows are (DEC-063); the negotiation counter is process-local there and rides the
worker reply as a `{outcome: n}` map beside FR-40's `args_validation`, recorded in the parent.

**Why**
The worker already owns a per-step durable write at this seam; a second write on the same
session pattern is not a new mechanism. The counter cannot be observed in the worker (FR-35,
FR-40 — same shape), and a tally is the right carrier because the consumer is a counter.

---

### DEC-071
**Status:** `accepted` (2026-09-22 — `FR-42`, #750)

**Decision**
The capability-mapping audit row is owed per RUN. `create_run_capability_mappings` writes the
run-scoped `agent_capability_mappings` rows only when the run id is an `agent_runs` row; for any
other scope (a first-party consumer's session, `SUBSTRATE-WITNESS-1`) it writes the agent-type
rows, skips the run rows deliberately, logs at INFO, and the minted token carries
`mapping_recorded: false` — informational, outside the HMAC. The mint never fails on its audit
trail; the foreign key stays.

**Why**
The alternative (drop the FK, record grants per token) was a schema step to serve a row nobody
reads yet; the row's consumers (`AUDIT-CORRELATION-1`'s joins) are keyed on runs. Before this the
non-agent case was a foreign-key violation caught by a broad `except` and logged as a failure —
indistinguishable from a real write failure, and silent to the consumer. A decision that says so
on the token is what the witness needed. If a non-agent consumer ever needs its grants recorded,
that is a per-token table, filed then, not a widened FK now.

**Related Docs**
- `AINDY/agents/capability_service.py::create_run_capability_mappings`; `TECH_DEBT.md` FR-42

---

### DEC-072
**Status:** `accepted` (2026-09-22 — `FR-15`, #751)

**Decision**
FR-15's process-boundary evidence is gathered on ONE dev-host topology, `docker-compose.fr15-evidence.yml`
+ `docker/fr15-evidence/Dockerfile`: the shipped runtime image plus a docker CLI, with the host's
docker socket mounted into the api and worker containers, `EXECUTION_MODE=distributed`,
`AINDY_ASYNC_SCHEDULER_DISPATCH=1`, and the production-safe sandbox chain satisfied minimally and
explicitly (`containerized_oci`, a digest-pinned `python:3.11-alpine` — the gate's own digest — no
source/issuer policy). That file is an evidence instrument: it is never a deployment profile, its
socket mount is never copied into `docker-compose.yml` / `docker-compose.prod.yml` or an operator
document, and it says so in its own header.

**Why**
The distributed half shipped 2026-09-02 and its evidence has never been obtained: the
production-safe profiles demand a container-grade sandbox (`shutil.which("docker")` + a daemon),
the shipped image has no docker binary and the shipped compose grants no daemon, so the stack
crash-loops on its own correct guards (the 2026-09-08 attempt). Lowering the profile is refused
by design; relaxing the guards would be the wrong fix. Mounting the socket gives whatever runs
in those containers root-equivalence on the host — acceptable exactly once, on a machine the
owner controls, to read two numbers (`aindy_execution_dispatch_total{mode="async"}` moving,
`aindy_async_queue_dlq_depth` flat). Production unblocking is a different decision: a nested
container runtime or a sandbox host the worker delegates to, and it is not taken here.

**Related Docs**
- `docker-compose.fr15-evidence.yml`; `TECH_DEBT.md` FR-15 (the 2026-09-08 blocker and the evidence)

★ What the run added to the file: the worker must NOT depend on the api (the `distributed-api`
readiness REQUIRES a worker heartbeat — a worker waiting on a healthy api never starts); the
blank database is bootstrapped with `bootstrap-schema`, not `AINDY_SCHEMA_RECONCILE` (FK order);
the pgvector init script is mounted; the working tree is overlaid on site-packages so a fix is
witnessed before it ships; the docker CLI is downloaded on the host (the build VM's network
fetched it at ~7 KB/s for three hours). Evidence obtained the same day: FR-15 losses #5 and #6.

---

## Future Decisions To Record

*(Checked 2026-09-13. Every item below was resolved by 2026-06-06 and none was added here —
the log stopped being where decisions were recorded. They are listed with where each landed,
rather than back-filled as `DEC-010..014`, because a second copy of a decision that already has
a canonical home is the drift this docset keeps paying for.)*

- ~~final runtime ownership boundary after extraction/contraction review~~ — `RUNTIME_BOUNDARY.md`
  and `README.md` §Ownership Boundary (resolved 2026-06-05; `ROUTE_OWNERSHIP_INVENTORY.md` for
  the per-route answer)
- ~~exact distributed profile support definition~~ — `DEPLOYMENT_PROFILES.md`,
  `PROFILE_SUPPORT_MATRIX.md`, enforced by `deployment_contract.py`
- ~~final stable surface list for downstream reliance~~ — `PUBLIC_RUNTIME_SURFACES.md`,
  `SDK_CONTRACT.md`, `UI_CONTRACT.md`, pinned by `tests/unit/test_cross_repo_compatibility.py`
- ~~stronger or revised extension support posture if adopted~~ — the two-tier isolation contract,
  `EXTENSION_TRUST_MODEL.md` and `SANDBOX_CONTRACT.md` (2026-05-23 decision; design record in
  `docs/archive/ISOLATION_MODEL_PLAN.md`)
- ~~explicit readiness-blocker policy by profile~~ — `ReadinessBlockerCode` in
  `AINDY/kernel/condition_codes.py`, documented in `CONDITION_CODES.md` and
  `DEGRADED_MODE_MATRIX.md` (2026-06-06)

**Where decisions are recorded now — DEC-010 (2026-09-16).** Here, as `DEC-NNN`, in the PR
that acts on the decision. `TECH_DEBT.md` entries and `docs/design/` documents keep the narrative
and cite the id; `CLAUDE.md` §Recorded decisions indexes the ids. `TECH_DEBT.md`
`DECISIONS-2026-08-01` (seven owner answers from 2026-08-01) is the one legacy batch outside this
log and stays there with a pointer. `tests/unit/test_decision_log_integrity.py` pins that every
`DEC-NNN` cited anywhere in the repo exists here, once.

**Pending — designs filed 2026-09-16, each listing the decisions it asks for; recorded here as
`DEC-NNN` by the PR that implements (or declines) them, per DEC-010:**
`docs/design/RETRY_CLASSIFICATION_AND_CONTEXT_DESIGN.md` §9 (three left — 1 and 2 are DEC-024/025), `SYSEVENT_RETENTION_DESIGN.md`
§8 (none — DEC-026..029), `LEASE_FENCE_DESIGN.md` §7 (none — DEC-030..033), `OTEL_GENAI_SEMCONV_DESIGN.md` §8 (none — DEC-034..038), and
`docs/runtime/DURABLE_STATE_OWNERSHIP_CONTRACT.md` §7 (none — DEC-039). All five designs' decisions are
now recorded (DEC-024..039); the paragraph stays as the record of how they arrived.
`docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md` §8 (six) — recorded as DEC-040..045 (#712).
**Next tier, filed 2026-09-17:** `EVENT_OUTBOX_DESIGN.md` §6 (three), `RECOVERY_GRANULARITY_DESIGN.md` §6 (four),
`AUTHORITY_LIFETIME_DESIGN.md` §5 (four), `INITIATOR_IDENTITY_DESIGN.md` §5 (four), `AUDIT_CORRELATION_DESIGN.md` §4 (four),
`EGRESS_INPROC_DESIGN.md` §5 (four) — pending. *(Resolved, noted 2026-12-26: all recorded.
Egress is DEC-048..051, audit correlation DEC-052..055, authority lifetime DEC-056..059, the
event outbox DEC-060..062, recovery granularity DEC-063..066, and initiator identity DEC-145,
which accepts all four but is **unbuilt**. The one design here with decisions still unrecorded
is `RETRY_CLASSIFICATION_AND_CONTEXT_DESIGN.md` §9 (three left), whose carry half waits on
RETRY-CONTEXT-1.)* `HTTP-SCOPE-GAP-1` remainder and `CLI-EXEC-SURFACE-1` needed no design:
each is one decision, recorded PROVISIONAL as DEC-046 / DEC-047 and accepted (closing the entry) or declined by the owner.

---

## When To Add Or Update An Entry

Add or revise a decision when:

- the runtime adopts a new durable boundary
- a support or security claim becomes narrower or stronger
- release discipline changes meaningfully
- a cross-repo compatibility promise is formalized
- a previously provisional decision becomes accepted or is superseded

---

## Decision Smells

These are warning signs that a decision should be logged but is not.

- the same architectural debate keeps recurring
- release reviews depend on unwritten assumptions
- downstream repos rely on behavior that no one has formally accepted as contract
- a profile or security claim is widely used but not explicitly recorded
- maintainers cannot explain why a boundary exists without tracing old context

---

## What Maturity Looks Like

Decision-log maturity is reached when:

- core runtime decisions are easy to find
- maintainers can distinguish accepted decisions from open questions
- important changes are explained in terms of prior decisions rather than memory
- fewer debates depend on historical guesswork

The runtime should increasingly preserve reasoning, not just code.

---

## Relationship To Other Docs

This document should align with:

- `../archive/OPEN_QUESTIONS.md` (all eleven resolved; archived 2026-09-13)
- `RUNTIME_BOUNDARY.md`
- `SECURITY_POSTURE.md`
- `PROFILE_SUPPORT_MATRIX.md`
- `RUNTIME_STABILITY_INDEX.md`
- `RELEASE_GATES.md`
- `CHANGE_IMPACT_MATRIX.md`

### DEC-073
**Status:** `accepted` (2026-09-25 — `FR-46`; `docs/design/FR46_STEP_REFERENCES_DESIGN.md` §3.1–3.2; accepted by the owner, built #764)

**Decision**
A plan step's argument value may be exactly `{"$from_step": N, "path": "<dot.path>"}` (path
optional): tool step N's result, or a field inside it, replacing the placeholder whole. N is the
tool-step ordinal, strictly earlier. The path uses the verifier's `_resolve_path` vocabulary,
lifted to one shared helper. It is validated at plan time in `generate_plan` and in
`_create_run_from_plan`; an invalid reference refuses the plan. There are no string templates,
no expressions, and no references to anything but an earlier tool step's result.

**Why**
The app's first real goal ran its second half blind (FR-46). One reference form is what it asked
for. A `$`-key cannot collide with an argument name and survives every JSON hop unchanged, and
the runtime already has one path vocabulary into a step result.

### DEC-074
**Status:** `accepted` (2026-09-25 — `FR-46`; design §3.3; accepted by the owner, built #764)

**Decision**
References are resolved by one pure resolver in the two callers of `execute_tool`, before it:
`agent_execute_step` (lookup: flow state `step_results`) and `nodus_worker.run_agent_tool`
(lookup: the `agent_steps` row by `(run_id, step_index)`, which covers WAIT boundaries and
durable step granularity; guest state does not). The idempotency key, `args_schema` validation
and the recorded `tool_args` all see the resolved args. A continuation replay returns before
resolution, unchanged.

**Why**
`execute_tool` is the one seam, but it carries no step context, and threading plan semantics
into it would reach direct tool calls, MCP and syscalls. Resolving before it is what makes
FR-33's `enforce` mode validate the value rather than the placeholder, and what keeps two runs'
different findings from deduping against each other.

### DEC-075
**Status:** `accepted` (2026-09-25 — `FR-46`; design §3.4–3.5; accepted by the owner, built #764)

**Decision**
An unresolvable reference (no entry, a status other than `success` including an authority-gate
`skipped`, or a missing path) fails the step with `failure_class: "invalid"`. The step is never
called with the literal or a partial resolution. The feature ships behind
`AINDY_PLAN_STEP_REFERENCES`, off by default. When it is on, the runtime's tool catalog
(`_build_planner_prompt`) carries the one planner line, so no app prompt has to.

**Why**
A step that runs on a placeholder is the quiet `success` FR-46 was filed for. `invalid` is not
retried (DEC-025) because no retry can make an earlier result appear. Capabilities ship
default-off until evidence; the evidence is the app's own goal re-run.

### DEC-076
**Status:** `accepted` (2026-09-25 — `IDEM-14`, by the owner; #763)

**Decision**
The tool seam's idempotency key is scoped to ONE STEP when the caller knows the step:
`compute_action_id(tool, args, scope=f"{run_id}#step:{step_index}")`. Both agent backends pass
the plan's tool-step index. Every caller without one (syscalls, MCP, extensions, a hand-written
`call_tool(name, args)`) keeps the run scope. A re-attempt of one step is one effect and replays;
two steps asking for the same effect are two effects.

**Why**
Scoped to the run, a plan whose steps 1 and 4 call the same `EXACTLY_ONCE` tool with identical
args ran step 1 and REPLAYED it as step 4. The second effect never happened, and the run said
`success`. The owner's call: "idempotent per tool call / individual step — that's the actual
safe bet". The at-most-once the gate exists for is about a RETRY; a retry never changes its step.

**Accepted cost**
An in-flight step whose effect completed under the old run-scoped key and re-drives across the
upgrade does not find that row. On `nodus_vm` the continuation replays from `agent_steps` before
`execute_tool`, so only an effect whose step row was never recorded is exposed.

### DEC-077
**Status:** `accepted` (2026-09-26 — `FR-48`; approved by the owner with the build)

**Decision**
A tool may declare `result_schema=` on `register_tool`, in the `args_schema` dialect, nested
through `properties`, `items` and `additionalProperties`. It is a PLANNER contract only. It is
rendered in the catalog as `returns=…` whenever it is declared, and with
`AINDY_PLAN_STEP_REFERENCES` on, every `{"$from_step": N, "path"}` naming that tool's step is
checked against it at plan time. A node that declares `properties` is CLOSED (a key it does not
list is refused) unless it sets `additionalProperties` (`true` = open; a schema = every other
key's shape). A node that declares no `properties`, `items` or scalar `type` is open. A tool
that declares nothing gets the DEC-073 form check only. The result is never validated at run
time.

**Why**
The point is what the planner knows and a refusal before step 0 runs (the app's `615b67ea`
guessed `results` for a tool returning `{raw_result}`; the research ran and was paid for before
the step failed). JSON Schema's own default is open, but under an open default a declared shape
could never refuse the key the planner guessed, so the check would never fire. An author who
means "and more" says so with `additionalProperties`. Run-time validation was explicitly not
asked for and would be a second enforcement layer for a contract whose consumer is the planner.

### DEC-078
**Status:** `accepted` (2026-09-26 — `FR-48`; the owner: "fail run creation as today")

**Decision**
A plan refused by the path check fails plan generation exactly like any other invalid
reference (DEC-073): `_plan_failure` carries the reason and run creation fails. The runtime does
not send the errors back to the planner for a second attempt.

**Why**
FR-48's filing assumed a refused plan is "re-planned"; no such loop exists. Building one is a new
capability with its own cost (a second LLM call per refusal, a retry bound, and a decision about
what the planner is told). Failing before any step runs already removes the paid-for,
half-executed run the finding was about.

### DEC-079
**Status:** `accepted` (2026-09-26 — `FR-46` / `FR-48`; by the owner)

**Decision**
FR-46's default flip (`AINDY_PLAN_STEP_REFERENCES` on) waits until FR-48 has shipped.

**Why**
The flip's evidence condition was met (the app's run `19dcf508`), but one of the two evidence
runs guessed a result path wrong. Default-on without result shapes makes every app's planner
guess. The app already runs with the flag on, so holding the default costs it nothing.

### DEC-080
**Status:** `accepted` (2026-09-26 — `DEBT-COMPAT-1`; built at the owner's request)

**Decision**
The consumer-compatibility comparison runs in the runtime at `load_plugins`, not in a client of
`/api/version`. It reads the installed metadata of the distribution that owns each plugin
module, compares its declared `aindy-runtime` range with the running version, and WARNS on
`unsatisfied`, `undeclared` or an unbounded range. It never refuses a boot. The results are served as
`compatibility.consumers` on `/api/version`.

**Why**
The entry's fix was "one comparison where `/api/version` is fetched", but nothing fetches it:
neither the SDK nor the app does. Both known drifts were in-process consumers (a flagship a
major behind with no declaration; a dev venv five releases under the app's own range), and
plugin load is the one place that sees both the running runtime and the consumer's declaration.
A refusal would turn a patch bump into an outage, which is why the entry said "warn, never refuse".

### DEC-081
**Status:** `accepted` (2026-09-26 — `AUTHORITY-NEGOTIATION-1` phase 3; the owner: "yes on AUTHORITY-NEGOTIATION-1")

**Decision**
`AINDY_AUTHORITY_NEGOTIATION` defaults ON. Only `0` / `false` / `no` / `off` disable it; any other
value, blank included, is the default (the parse `AINDY_SYSCALL_IDEMPOTENCY` took when it
flipped, IDEM-11). With the flip, the `nodus_vm` worker pre-checks a tool's capability only when
the tool DECLARED a recovery (`degraded_variant` or `on_denial="wait"`,
`declares_denial_recovery`). For any other tool it goes straight to `execute_tool`, whose own
check produces the ordinary denial.

**Why**
The phase-3 condition was met on both backends. A real tool (the app's `leadgen.act`,
`on_denial="wait"`) was denied, parked, resumed `skip` from another process and completed on
`agent_flow` (FR-38's filing) and on `nodus_vm` (the app's 09-23 re-run). A tool that declares
nothing behaves exactly as with the flag off, and negotiation cannot grant authority (§7).
Without the pre-check narrowing, the flip would have run `check_tool_capability` twice on every
`nodus_vm` tool step (the app's default backend) for tools with nothing to negotiate.

**Accepted cost**
On `nodus_vm` an undeclared tool's denial no longer increments
`aindy_authority_negotiation_total{outcome="no_variant"}`: it is never offered to negotiation. On
`agent_flow` it still does, because that backend negotiates only after the denial.

### DEC-082
**Status:** `accepted` (2026-09-26 — `TEST-ORDER-RUNTIME-STATE-1`; built at the owner's request)

**Decision**
`tests/unit/conftest.py` restores the published runtime state
(`deployment_contract._api_runtime_state` and `_worker_runtime_state`) after every unit test,
**silently**. It does not fail the test that changed it. Tests that need a profile publish it
through `monkeypatch.setitem`.

**Why**
The entry preferred failing the leaker, which is the ContextVar guard's shape. Built that way, the
first census failed a dozen tests across four files, and nearly all of them were legitimate: every
test that boots the app publishes the profile from startup. The ContextVar guard fails because a
ContextVar cannot always be restored without the leaker's token. This state is two plain dicts
and is always fully restorable, so the restore alone removes the order dependence, which was the
defect. Failing would add only attribution, at the cost of rewriting a dozen correct startup tests.

### DEC-083
**Status:** `accepted` (2026-09-30 — `FR-49`; the owner: "build 1 and 2, decline 3, and hold the flip for a counter window")

**Decision**
A recall failure is COUNTED: `aindy_memory_recall_failures_total{site, stage}` (`recall`,
`own_session`, `setup`), and the pipeline's pre-recall failure is WARNING. The per-request
`side_effects` map is NOT persisted into `execution.completed`. `AINDY_MEMORY_RECALL_OWN_SESSION`
(DB-NODUS-BUDGET-1) is flipped only after one soak window in which this counter reads 0.

**Why**
The app's soak evidence was real (1,339 recalls, no failure seen), but every failure witness was a
log line, and its api was recreated about six times in the window. A counter survives that. The
side-effects map carries almost nothing for recall, because a failure inside the recall is
caught by the orchestrator and never reaches the pipeline's map. Persisting it per request would
grow `system_events`, the table FR-18 found at 99.6% of a database. Flipping on log evidence the
counter could have confirmed would skip the cheap step.

### DEC-084
**Status:** `accepted` (2026-10-03 — `FR-46` phase 3; the owner: "yes do … FR-46 flip")

**Decision**
`AINDY_PLAN_STEP_REFERENCES` defaults ON. Only `0` / `false` / `no` / `off` disable it; any other
value, blank included, is the default (the parse DEC-081 used).

**Why**
DEC-079 held the flip until FR-48 shipped, because half the evidence runs guessed a result path.
FR-48 shipped in 2.25.0, and the app declared `result_schema` on every tool a later step may
reference. The planner now sees each result shape, and a path into a key the tool does not return
is refused at plan time, before step 0 runs. A plan without references is unaffected: both
resolution seams are gated on `contains_reference(args)`, an in-memory walk.

### DEC-085
**Status:** `accepted` (2026-10-03 — `EFFECT-OUTCOME-UNKNOWN-1`; `docs/design/EFFECT_OUTCOME_UNKNOWN_DESIGN.md` §2; accepted by the owner: "accept all and start phase 1")

**Decision — A replay never re-runs an `unknown` effect; it returns the recorded outcome.**
`_resolve_existing_row` returns the recorded `unknown` outcome (the caller gets the `unknown` envelope again, with `reconcile_required: true`) instead of reclaiming the slot, counted `unknown_held`. The handler does not run.

**Why**
Today every status except `success` and a live `pending` falls through to reclaim, so the first honest `unknown` would be executed again on the next retry: the duplicate the status exists to prevent. Returning it (rather than failing) tells the caller the true state.

### DEC-086
**Status:** `accepted` (2026-10-03 — `EFFECT-OUTCOME-UNKNOWN-1`; `docs/design/EFFECT_OUTCOME_UNKNOWN_DESIGN.md` §2; accepted by the owner: "accept all and start phase 1")

**Decision — `partial` gets the same never-re-run rule.**
A replay of a `partial` row returns the recorded per-unit outcome, counted `partial_held`.

**Why**
Re-running a partial effect re-applies the units that landed. This changes a retried lenient fan-out (FLOW-PARALLEL-1), which re-ran every branch, including the ones that landed.

### DEC-087
**Status:** `accepted` (2026-10-03 — `EFFECT-OUTCOME-UNKNOWN-1`; `docs/design/EFFECT_OUTCOME_UNKNOWN_DESIGN.md` §2; accepted by the owner: "accept all and start phase 1")

**Decision — An unresolved `unknown` row is excluded from TTL cleanup.**
The effect-record TTL job also excludes `status == "unknown"` until it is reconciled to `success` or `failed`. Exposed as `aindy_effect_unknown_unresolved`, warned in the scan line when nonzero.

**Why**
Reaping an unresolved `unknown` lets a later retry find no slot and run the effect again. `unknown` is rare by construction, so the table stays bounded.

### DEC-088
**Status:** `accepted` (2026-10-03 — `EFFECT-OUTCOME-UNKNOWN-1`; `docs/design/EFFECT_OUTCOME_UNKNOWN_DESIGN.md` §2; accepted by the owner: "accept all and start phase 1")

**Decision — An isolated tool killed mid-call records `unknown` only if it declares an effect guarantee.**
A budget- or cancel-killed isolated worker records the effect `unknown`, with `failure_class: "unknown"`, when the tool declares `EXACTLY_ONCE` or `AT_MOST_ONCE`. An `AT_LEAST_ONCE` tool keeps today's `transient` / `cancelled`.

**Why**
The kill is the clearest in-tree ambiguity, and today it is `transient` (retried), so an `EXACTLY_ONCE` isolated tool can act twice. A tool that declared repeats acceptable keeps its retry.

### DEC-089
**Status:** `accepted` (2026-10-03 — `EFFECT-OUTCOME-UNKNOWN-1`; `docs/design/EFFECT_OUTCOME_UNKNOWN_DESIGN.md` §2; accepted by the owner: "accept all and start phase 1")

**Decision — `AT_MOST_ONCE` joins the guarantee vocabulary now, and never degrades.**
`AT_MOST_ONCE` is valid on `register_syscall` and `register_tool` and engages the effect gate. Unlike `EXACTLY_ONCE` it always takes the strict advisory lock (whatever the STRICT flags say), and on lock timeout it refuses with `failure_class: "transient"` (knowably not dispatched). `unknown` is a legitimate terminal outcome for it; under `EXACTLY_ONCE` an `unknown` counts as a contract shortfall.

**Why**
A non-transactional counterparty's honest guarantee is at-most-once with a recorded outcome. `EXACTLY_ONCE` degrades to at-least-once under contention (IDEM-11), which an at-most-once effect cannot. The owner asked for it now rather than last.

### DEC-090
**Status:** `accepted` (2026-10-03 — `EFFECT-OUTCOME-UNKNOWN-1`; `docs/design/EFFECT_OUTCOME_UNKNOWN_DESIGN.md` §2; accepted by the owner: "accept all and start phase 1")

**Decision — `failure_class: "unknown"` exists, and nothing retries it.**
`FAILURE_CLASSES` gains `"unknown"`, not in `RETRYABLE_CLASSES`. Every retry loop (both agent backends, `decide_retry`, the compiled `nodus_vm` loop) stops on it; `is_retryable_error` reads it from the whole envelope.

**Why**
An ambiguous outcome is the one case where a retry is worst: it may duplicate a landed effect.

### DEC-091
**Status:** `accepted` (2026-10-04 — `SYSMAX-3`; decided by the owner: "Leave deferred")

**Decision — Per-unit memory for in-process units stays deferred; `ru_maxrss` in `check_quota` is not the fix.**
`SYSMAX-3`'s recorded resolution (read `getrusage(RUSAGE_SELF).ru_maxrss` in the quota check) is
not built. The entry is corrected, and stays deferred on its trigger (the first production OOM, or
`hostile-third-party` becoming the default profile).

**Why**
`ru_maxrss` is the process's peak, and the server runs many units on many threads. Enforced
per unit it would refuse innocent units once anything spiked, and never recover. Per-unit memory
needs a process or a cgroup per unit; the guest worker already has its bound (`AINDY_NODUS_MAX_MEMORY_MB`).

### DEC-092
**Status:** `accepted` (2026-10-04 — `FS-SCOPE-1` phase 2, #795; accepted by the owner: "accept DEC-092..094")

**Decision — At the tool seam, a declared filesystem scope is enforced by a Python audit hook in the isolated worker, and reported as `audit_hook:worker`, never as a boundary.**
The parent resolves the decision; the worker installs it before anything loads, exactly like egress (DEC-048..050). The deployment's assurance does not change.

**Why**
The container runner is the boundary and the tool seam cannot reach it. Without the hook, a declared scope was recorded and never applied, which is the failure EXEC-ENV-BIND-1 exists to prevent. The hook covers the tool's own Python file I/O; naming it honestly keeps anyone from citing it as isolation.

### DEC-093
**Status:** `accepted` (2026-10-04 — `FS-SCOPE-1` phase 2, #795; accepted by the owner: "accept DEC-092..094")

**Decision — The filesystem scope is enforced whenever a tool declares one; there is no flag.**

**Why**
Declaring the scope is the opt-in. The flags elsewhere (DEC-051) gate behaviour that changes undeclared tools; this changes only a tool that asked for it, and no tool declares one today. A flag would let a declaration be silently unapplied again.

### DEC-094
**Status:** `accepted` (2026-10-04 — `FS-SCOPE-1` phase 2, #795; accepted by the owner: "accept DEC-092..094")

**Decision — The import path (interpreter prefixes and `sys.path` at install time) is readable under every scope, never writable.**

**Why**
The hook is installed before the plugin stack loads and tool functions import lazily, so code must stay readable or nothing runs. In a wheel install that is site-packages; in a source checkout it includes the repo root. Writes there are refused, and bytecode writing is turned off in the worker.

### DEC-095
**Status:** `accepted` (2026-10-04 — `SYSMAX-4`; decided by the owner: "Soak, then flip")

**Decision — `AINDY_RUN_SCOPED_QUOTA` defaults ON: a run is the subject of the per-execution syscall cap.**
Only `0/false/no/off` disable it. A guest's `sys()` calls and every dispatch under an agent run accrue on the run (`run.id`) and are checked against its cap, on both agent backends; the Nodus worker charges the unit the parent names and reports what it added.

**Why**
With it off, each such dispatch minted a one-call unit, so `AINDY_QUOTA_MAX_SYSCALLS` never applied to them (`QUOTA-ACCRUAL-ORPHAN-1`). The soak on real Postgres showed accrual and refusal at the cap on both backends, after fixing the worker half, which had never reached the run.

### DEC-096
**Status:** `accepted` (2026-10-04 — `SYSMAX-4`; decided by the owner: "Count syscalls only")

**Decision — The run-scoped binding counts syscalls, not their wall time.**
`bind_execution_unit(..., syscalls_only=True)` at `execute_run` and in the Nodus worker: nested dispatches add to the run's syscall count and record no duration. The wall-time cap stays per dispatch, as before.

**Why**
The wall cap is a sum of syscall durations (300 s default), and a real `memory.recall` step takes 30–40 s, so a run-level sum would refuse a long LLM-heavy run mid-way where nothing refuses it today. A run wall budget is a separate decision that needs a measured default.

### DEC-097
**Status:** `accepted` (2026-10-04 — `FLOW-PARALLEL-1` phase 4; decided by the owner: "Build evidence, then flip")

**Decision — `AINDY_FLOW_FAN_OUT` defaults ON, on the runtime's own real-Postgres soak rather than an app flow.**
Only `0/false/no/off` disable it. This amends the gate in `FLOW_PARALLEL_DESIGN.md` §8 row 4 and `SOAK_REGISTER.md` item 6 ("one real declaring flow completing under the flag").

**Why**
No flow in the app or the runtime declares a group, and the register forbids declaring one for the soak's sake, so the written gate could never be met. The flag gates timing, never results. The soak exercised what the fakes could not: concurrent branches on real per-branch connections, committed writes, the process-wide width under concurrent runs, and the `partial` outcome. It also found and fixed the runner holding a transaction across the superstep.

### DEC-098
**Status:** `accepted` (2026-10-08 — #810, python-jose → PyJWT; decided by the owner: "Align deps in workflow")

**Decision — Boot Smoke installs the checkout's declared `[project].dependencies` on top of the published wheel.**
The step runs after the wheel install, logs a `pip freeze` diff, and is a no-op whenever the checkout's pins equal the release's (on `main` between dependency changes, and at release through `publish.yml`'s `workflow_call`).

**Why**
`PYTHONPATH: .` means Boot Smoke boots the checkout's SOURCE, not the wheel's; the wheel contributes only its dependency set and package data. A PR whose source needs a dependency the published release lacks therefore failed a required check that only a release could clear, and a release cannot be cut without merging. #810 hit it first (`No module named 'jwt'`). Declined: a two-step migration (ship both libraries, switch imports after a release) — it keeps pip-audit red, and every PR blocked with it, for a release cycle. What the check still proves at release is unchanged: there the checkout is the tag, so the two dependency sets are the same set.

### DEC-099
**Status:** `accepted` (2026-10-14 — `FR-53` (b), #831; decided by the owner: "go with C")

**Decision — Each transport that dispatches an outside-written payload binds its `user_id` to the authenticated caller before dispatch: filled when absent, refused when different, never overwritten.**
`kernel/payload_identity.py::bind_payload_user_id`, called by the MCP tool handler, the Nodus `sys()` seam and `POST /platform/syscall`. A refusal is `TENANT_VIOLATION` with `failure_class: permission` (403 on the route). An AST census requires every listed transport to bind before it dispatches.

**Why**
The dispatcher authenticates the caller but never compared it with a payload `user_id`, and app handlers read the payload's. Over MCP the outside AI writes it, and a Nodus script writes it in `sys()`, so the assertion selected whose data a handler served. That is `INITIATOR-IDENTITY-1`'s prohibition: an asserted subject may constrain, never select. Refuse, not overwrite: a silent rewrite would let a wrong assumption in the caller run against a different user than the one it named. Fill when absent: app handlers require the key, and input schemas ignore undeclared ones. Declined for now: refusing in the dispatcher for every caller (DEC-100).

### DEC-100
**Status:** `accepted` (2026-10-14 — `FR-53` (b); decided by the owner: "go with C")

**Decision — The dispatcher-wide rule is built count-first: the dispatcher OBSERVES a payload `user_id` that differs from the context, as a counter and a warning, and refuses only after a window reads zero.**
Tracked as `PAYLOAD-IDENTITY-DISPATCH-1`; the flip is its own change with its own decision.

**Why**
Refusing in the dispatcher covers every present and future transport, but the app has ~60 in-process dispatch sites that nobody has audited for a system-context call made on behalf of another user. Refusing there blind could break a working path that has no outside writer. This is the same count-then-flip method as DEC-083.

### DEC-101
**Status:** `accepted` (2026-10-14 — `FR-53` (a), #831; decided by the owner: "go with A" over warn-and-continue and stop-only-if-an-allowlisted-syscall-is-missing)

**Decision — `aindy-runtime mcp-server` loads the selected plugin manifest before it builds its tool registry, and a plugin that fails to load stops the server.**
The manifest is chosen exactly as at boot (`AINDY_PLUGIN_MANIFEST` / `AINDY_BOOT_PROFILE`). Stdout points at stderr for the load at both the Python and file-descriptor level, because stdout is the stdio MCP channel.

**Why**
The process held only the runtime's syscalls, so every app syscall in the allowlist was skipped with a warning. Continuing past a failed plugin would bring that silent skip back in another form. Declined: loading lazily on the first tool call, because the allowlist is resolved against the registry once, at start. Also declined: warn-and-continue, which is that silent skip again, and stopping only when an allowlisted syscall is missing, which would decide against a half-loaded registry because `load_plugins()` fails the whole profile. Stopping matches the API server's own boot. **The escape for an operator who serves runtime tools only** (the case this breaks on upgrade, when a plugin is broken): `AINDY_BOOT_PROFILE=platform-only` for the MCP process, or, with a legacy flat `{"plugins": […]}` manifest, which ignores profiles, leave `AINDY_PLUGIN_MANIFEST` unset.

### DEC-102
**Status:** `accepted` (2026-10-22 — `FR-54`; decided by the owner: "Range >=2026.10.19" over an exact `==2026.10.19`)

**Decision — `certifi` is declared as a lower bound (`certifi>=2026.10.19`), not an exact pin, in both `pyproject.toml` and `AINDY/requirements.txt`. It is the one exception to the tree's exact-pin rule (`packaging>=24.0` predates the rule).**
The bound moves up only when an advisory names a floor. Raising it is a normal dependency change.

**Why**
A CA bundle is the one dependency whose newest release is the safest by construction: its releases remove trust, they don't add API. PYSEC-2026-4320 (emSign roots with compromised intermediates) showed what the exact pin cost. The fix was on PyPI, but an app with a constraint on `certifi` could not install it alongside `aindy-runtime==2.28.0` until the runtime cut a release. With a lower bound the app (or an operator's image rebuild) takes the next bundle without waiting on us. Declined: `==2026.10.19`. It keeps the rule uniform, but the next CA revocation would again need a runtime release before anyone downstream could adopt it. What a range gives up: CI and the wheel can resolve different certifi versions over time. That is acceptable for a data-only package, and `test_dependency_pin_agreement.py` still requires both files to declare the same spec.

### DEC-103
**Status:** `accepted` (2026-10-29 — `PAYLOAD-IDENTITY-DISPATCH-1`, #866; decided by the owner: "yes build it with the flag", after "wait for window 3" on 2026-10-22)

**Decision — The dispatcher refuses a payload `user_id` that names anyone but the authenticated caller, for every caller, as `TENANT_VIOLATION` with `failure_class: permission`. `AINDY_PAYLOAD_IDENTITY_DISPATCH=observe` restores DEC-100's count-only behaviour.**
The check sits right after Step 2b (the caller must have a user id), before the quota and the idempotency gate. `aindy_payload_identity_mismatch_total{syscall}` still counts every mismatch, refused or observed. Only the exact value `observe` (case and surrounding spaces ignored) disables refusal; anything else, including a typo, refuses. A comparison that raises also refuses.

**Why**
DEC-100 made the refusal wait on the counter. It read 0 over 2,289 app dispatches: window 1 (0 / 1,496, 10-15 → 10-22) and window 3 (0 / 793, 10-22 → 10-30, on 2.28.1). Window 2 was lost to a container recreate. The owner chose to wait for window 3 rather than flip on window 1 alone. A counter sees only the paths that ran, so the app also checked all 93 in-process dispatch sites. Exactly one would be refused: `watcher_signals_list_node` passes `user_id` to `sys.v1.watcher.query` as a FILTER, it is reachable only by an operator through the generic flow runner, and the app is fixing it on its side. One class is refused on purpose: a flow whose whole state is its payload, started through `/platform` with another user's id in that state.
The flag exists because the windows only covered traffic that actually ran. An operator whose code hits a path nobody exercised gets the old behaviour back without a downgrade, and the counter shows which syscall. Declined: no flag. It is simpler, but a rare broken path would then need a runtime release to unblock. Also declined: a flag that defaults to `observe`, which would be DEC-100 again with no end date. The refusal message matches the transports' (DEC-099), so a caller reads one rule wherever it is refused.

### DEC-104
**Status:** `accepted` (2026-11-01 — FR-56, #871; decided by the owner: "yes build it the sweep-owns way")

**Decision — The one-minute sweep owns memory embedding on the instance that runs it. `enqueue_embedding` submits no job there; the sweep closes any open embedding job row for a node it embeds; rows already stranded are settled only by an operator command.**
Where no scheduler runs in the process (a follower, or before boot finishes), `enqueue_embedding` still submits the job, which runs inline or on the distributed queue and closes its own row. The `return log_id` that stranded queued jobs for `execute_inline_in_test_mode=False` is removed: that flag governs the SQLite inline fallback and nothing else. `aindy-runtime memory settle-embedding-logs` (dry-run unless `--yes`) turns a never-started `memory.generate_embedding` row whose node is embedded into `success` with `result.superseded_by: memory.embedding_sweep`, and walks its unit `pending → executing → completed`.

**Why**
The app found 2,387 embedding rows `pending` with no `started_at` while every node was embedded: the sweep had done all the work and the jobs never ran. `pending` counts against the async admission caps, so the boot warning's recommended per-user cap of 2 would have refused every async job for a user with 1,696 such rows. Declined: removing the early return alone and keeping the job. It is the smaller change, but the queued job and the sweep would then both embed the same node, paying the provider twice. Declined: settling stranded rows from the sweep on every tick. That would change rows in an operator's database on upgrade without being asked; the command makes it their call. `success` rather than a new `superseded` status, because a new status is a vocabulary every reader of `job_logs` would have to learn, and `result.superseded_by` already says who did the work.

**Correction (2026-11-03, reported by the app; the decision stands).** The Why above overstates the risk. The 2,387 `pending` rows were in `automation_logs`, the app's mirror. In `job_logs` our own `_cleanup_stale_logs` had already failed every one, an hour or two after creation, so the admission caps never saw them and the dry run settled 0. On 2.29.0 a row still held a slot for that hour or two, so a cap of 2 could refuse a burst of memory writes, but never "every async job". The sweep-owns decision is unaffected: the job never ran, and that was the bug. See DEC-105.

### DEC-105
**Status:** `accepted` (2026-11-03 — `JOB-STALE-CLEANUP-1`, #882; decided by the owner: "yes", to the proposal answering the app's question in its `RUNTIME_2_29_1_UPGRADE.md` §4)

**Decision — `_cleanup_stale_logs` closes what it fails: the execution unit goes `failed` in the same commit, and `job_log.written` fires per row after it. `memory settle-embedding-logs` does NOT take `failed` rows.**
The unit goes through `finalize_for_run_status`, so a unit already terminal keeps its status. The event fires after the commit and the session close, because a handler reads the row from its own session. Units stranded before this fix are left as they are.

**Why**
The cleanup failed job rows without closing the unit or firing the event, so its unit stayed `pending` forever and the app's mirror of `job_logs` stayed `pending` too. That drift is what misdirected FR-56 (DEC-104's correction). The app asked whether the settle command should also turn its 2,387 `failed` embedding rows into `success`, since the sweep did that work. Declined: "never started" is true of those jobs, the rows hold no admission slot, and the only gain is a cleaner history on one stack, paid for by rewriting failure records. Also declined: closing old units from the upgrade or the cleanup itself. As in DEC-104, changing an operator's existing rows is their call; a command waits on the app's count, because it only earns its place if that count is large.

### DEC-106
**Status:** `accepted` (2026-11-03 — `DB-NODUS-BUDGET-1`, #885; decided by the owner: "flip it now")

**Decision — `AINDY_MEMORY_RECALL_OWN_SESSION` defaults ON. Only `0` / `false` / `no` / `off` disable it; any other value, blank included, is the default (the parse DEC-081 used). No further soak window.**

**Why**
DEC-083's condition was met on 2026-10-09: on the app's stack `aindy_memory_recall_failures_total` read zero at every site and stage from 10-02 to 10-09, over 405 recalls through the flagged path, with no pool exhaustion (the app's `RUNTIME_2_25_0_UPGRADE.md`). That also meets `SOAK_REGISTER.md` row 1's 7 days / 200 runs. The caveat stands: no agent ran in that window. The app has run the flag on since 2026-09-23, so this default changes nothing on its stack, and the week of counters the 11-02 plan gave this flip could not have observed anything there. Declined: that window, for that reason. The flip gets its own release anyway, because for any other deployment it does change behaviour: recall no longer sees the caller's uncommitted writes, and each recall takes a second pooled connection for the read. The one-default-at-a-time rule still holds for pgvector 0.5.0 and IDEM-13, which do change the app's stack; their readout has no fresh window from this flip to wait for, only a release to land after. `test_sequential_double_approve_executes_once` moved to the private engine with this flip: on the shared SQLite fixture every session is one raw connection under `StaticPool`, so closing the read session rolled back the outer transaction and erased the run. A probe showed the same double-approve on a private engine answers 200, 200 and runs once, with the flag on.

### DEC-107
**Status:** `accepted` (2026-11-03 — `JOB-STALE-CLEANUP-1`, #886; decided by the owner: "yes build the command")

**Decision — `aindy-runtime jobs settle-stale-units` fails the execution units the stale cleanup stranded before DEC-105. It is operator-run and dry-run unless `--yes`. It moves a unit only `pending → failed`, only when its `job_log` row is `failed` with the cleanup's exact message, and never changes the job row.**

**Why**
DEC-105 held this command until the app's count came back, and said it earns its place only if that count is large. It came back 2,387: every row the old cleanup failed on that stack, created 07-22 to 11-01. They hold no slot, but they stay `pending` forever and `observability_router.py` reports units by status. `failed` rather than `completed` because the job row says the job never ran, unlike DEC-104's settle, where the sweep did the work. The predicate is the exact message rather than any `failed` row, so a unit in some other inconsistent state is left to be noticed, not swept up. Under a new `jobs` group rather than `memory`, because the cleanup strands any job type. As in DEC-104, changing an operator's rows is their call, so nothing runs on upgrade.

### DEC-108
**Status:** `accepted` (2026-11-04 — `UNDO-COMPENSATORS-1`, #891; decided by the owner: "we'll ship the first part compensator", which needs this first)

**Decision — The effect ledger sets `EffectRecord.execution_id` when it reserves a row. The ambient run from `execute_tool` wins, then the LLM attribution span, then the caller's scope, which may name the unit or the run. A failed lookup leaves the row unlinked and never stops the effect. A tool that only wraps a syscall declares `effect_syscall`, and its own row stays unlinked. No schema change.**

**Why**
Undo selects on a column nothing wrote, so it returned an empty summary for every run. The default agent write dispatches under a freshly minted unit id, so its scope cannot name the run, and the attribution span does not reach a Nodus worker subprocess; `execute_tool` always knows its `run_id` in both places. This extends the ledger's existing ambient attribution rather than adding a context field. An unlinked wrapper row avoids showing undo one write twice, once reversible and once irreversible. The link costs one query per reserved effect, recorded in `test_work_budget.py`; a replay costs nothing extra. Attribution must not be able to cost a caller its effect, which is why the lookup cannot raise.

### DEC-109
**Status:** `accepted` (2026-11-04 — `UNDO-COMPENSATORS-1`, #891; decided by the owner: "yes go with your recommendation")

**Decision — `sys.v1.memory.write`'s compensator hard-deletes the node it wrote, and refuses by raising (`failed`, retryable, node kept) if its content, tags or type changed, or it has edit history, a link in either direction, or a trace membership. Reads and feedback do not refuse. Causal edges cascade. A node already gone counts as reversed. Compensators run in a savepoint on undo's session.**

**Why**
The delete cascades and cannot be undone, so it must not destroy what others built on the node. Usage and feedback only move counters, and a recalled node would otherwise become undeletable almost at once. A causal edge records where the node came from, so it goes with it. Refusing rather than skipping keeps the effect visible and retryable under IDEM-12. The savepoint exists because a statement error would otherwise poison the Postgres transaction and lose every other effect's audit row. `sys.v1.memory.delete`'s lack of a compensator stands: it is a hard delete with nothing to restore from.

### DEC-110
**Status:** `accepted` (2026-11-04 — `UNDO-COMPENSATORS-1`, #891; decided by the owner: "yes go with your recommendation")

**Decision — On `VERIFY_FAILED` the Verifier reports `reversible` and `irreversible` on the agent event and changes nothing. `AINDY_VERIFY_FAILED_AUTO_UNDO` (default off) makes it reverse them. An explicit `sys.v1.agent.undo` works regardless.**

**Why**
AGENT-HARDEN-6 designed the Verifier to roll back, but that was never observed: the engine found nothing to reverse. Fixing the link would have turned on automatic deletion of memory on any failed check, with nobody looking, on every deployment at once. Capabilities ship default-off until evidence. The cost is that a failed run keeps its memory until someone calls undo, which is recoverable, where a wrong automatic delete is not.

### DEC-111
**Status:** `accepted` (2026-11-04 — `UNDO-COMPENSATORS-1`; decided by the owner: "yes but wait until a failed run needs one")

**Decision — `sys.v1.agent.undo` gets no HTTP route for now. It stays reachable only from in-process code or an operator's `AINDY_MCP_SERVER_TOOLS`. The trigger to revisit is a real `VERIFY_FAILED` run whose effects someone needs reversed.**

**Why**
A route is a new way to delete data, and it needs its own scope and design. Nothing asks for one yet: as of 2026-11-04 the app has no undo caller and no plan declaring `expects`, so no run of its can fail verification. The cost is that an operator reading a `VERIFY_FAILED` report cannot act on it over HTTP, which leaves DEC-110's explicit undo reachable only through code or MCP until the trigger fires.

### DEC-112
**Status:** `accepted` (2026-11-06 — `MCP-GRANT-1`; decided by the owner: "yes open the PR")

**Decision — The MCP server grants each tool the capability its syscall declares, and nothing else. The allowlist decides what is exposed. Inference from the name stays for every other caller of `dispatch_syscall` without `capability=`. This reverses the FR-53 (c) answer for MCP only.**

**Why**
Inference refused `memory.search`, `memory.tree` and `memory.trace`, three of the five tools the server exposes by default, and `memory.delete` when writes are on. FR-53 (c) called that deliberate least-privilege and told authors to choose names that match, but the runtime's own syscalls do not, and renaming stable syscalls breaks callers. The grant is still one capability, and it is one the operator's allowlist already chose to expose, so inference added refusals and no protection. Widening `_infer_dispatch_capability` was rejected: it would not fix `memory.delete`, and it would change the Nodus and worker seams, where a guest writes the syscall name, so the name rule does gate something. The cost is that `memory.delete` now really deletes on a server with `AINDY_MCP_SERVER_ALLOW_WRITES`, and any mismatched syscall an operator named in `AINDY_MCP_SERVER_TOOLS` starts working. Both are what those settings say they do.

### DEC-113
**Status:** `accepted` (2026-11-07 — decided by the owner: "yes start on the 2.31.2 fix")

**Decision — Identity comes from authentication at every step of a call. A `user_id` in the part of a payload that a syscall forwards (`job.submit`, `flow.run`, `flow.execute_intent`, `nodus.execute`) is held to DEC-103's rule, and transports refuse it even under `observe`. The Nodus tool seam needs a token bound to the run and user, checked without expiry. A flow node uses an `agent_run_id` from state only if the caller owns that run. A unit source id from `memory.nodus` carries the user. An identity that doesn't parse sees nothing on owner-only memory reads.**

**Why**
Each of these trusted a value the caller can write, past the point where the caller was authenticated. The token check sits at the seam, not as a list of refused state keys, because more than one route reaches that seam and a list has to be kept complete. Expiry is left out because a crash re-drive can replay its own recorded steps on an expired token, and `execute_tool` still checks expiry before any tool runs. No user at all stays unfiltered on those reads, because that is trusted in-process code.

### DEC-114
**Status:** `accepted` (2026-11-07 — decided by the owner: "yes")

**Decision — The agent registry's routes need an operator: `GET /agents`, `GET /agents/status`, `POST /agents/register`, heartbeat and deregister. `GET /graph` stays open, and shows a non-operator only the agents in their own events. The runtime's own self-registration and delegation ranking are unchanged. No owner column.**

**Why**
`agent_registry` has no owner, so any signed-in user could read every agent's `current_state`, change any agent, or add one that delegation would rank. An owner column means a migration and a design for agents shared between tenants, for a feature with no users: on the app's stack on 2026-11-07 the table held only the built-in local agent, none of 49 agent runs had been delegated, and `request_metrics` shows only one or two calls per route out of about 463,000 requests. No app client, ui-kit or SDK code calls these routes. The cost is that a non-admin caller now gets 403, which includes the app's `scripts/smoke_autonomy.py` if run with a non-admin login. An owner column can still be added if a real need appears.

### DEC-115
**Status:** `accepted` (2026-11-07 — decided by the owner: "wait until app adopts", then "yes High, request a CVE, go ahead add the security.md - turn on the private reporting if you can")

**Decision — The advisory for the 2.31.2 and 2.31.3 tenant fixes (`GHSA-6r8r-pjjp-hpcv`) goes out after the app has adopted 2.31.3, rated High (CVSS 8.1), with a CVE. Reports come in through GitHub's private vulnerability reporting. Findings the audit made that aren't fixed stay out of public records until they ship.**

**Why**
The app is the deployment we know has several users, so publishing first would have pointed at a stack that was still exposed. It went live on 2.31.3 at 08:14:02Z on 2026-11-07. The repository is public, so a record of an open finding is itself a disclosure.

### DEC-116
**Status:** `accepted` (2026-11-07 — the owner asked for the fix: "Proceed with the unfixed audit findings". This shape is Claude Code's, reviewed in #907)

**Decision — Webhook delivery, script names and workflow names answer to an owner. A subscription receives its creator's events unless the creator is an admin at delivery, or it has no creator. A script or workflow name can be replaced by whoever registered it, or by an operator. Something with no recorded owner can only be replaced by an operator. No schema change.**

**Why**
These are shared registries reached with a scope that says nothing about other users: `webhook.manage` and `flow.execute`. Reading `is_admin` at delivery, cached for 60 seconds, means existing subscriptions need no migration and a demotion takes effect without touching them. A column would have been more explicit, but it costs a schema step for a fact the user row already holds. The workflow check reads the table as well as memory because the registry is per process, and an unreadable table is a refusal. `nodus_workflows.created_by` already existed and was never written, so older rows have no owner and fall to operators, which is the safe side for workflows a plugin registered.

**Not decided here:** `/watcher/signals` trusts a shared key to name the user. That needs a design for per-user watcher keys, and it stays open until the owner picks one.

### DEC-117
**Status:** `accepted` (2026-11-07 — the owner chose per-user keys: "per-user keys". This shape is Claude Code's, reviewed in #908)

**Decision — A watcher on a user's machine uses that user's own key. Any signed-in user can mint one at `/watcher/keys`, with the fixed scope `watcher.signals`. The signals belong to the key's owner. A key holding only that scope is refused everywhere except the watcher routes, at `_resolve_platform_key_as_user`. The shared `X-API-Key` stays, as a service credential.**

**Why**
The SDK's watcher runs on the user's machine and needed `AINDY_API_KEY`, a server secret that can name any user. Ordinary users couldn't get a key of their own, because `/platform/keys` sits behind the operator gate. Opening that route wasn't an option: the `/platform` gate admits any key, and many routes accept a key as a full session, so a key any user can mint and leave on a laptop has to be confined. The refusal sits in the resolver so every route and transport is covered without knowing about it, and only the watcher routes opt out. Keys are managed from a session so a stolen key can't mint its replacement.

**Declined:** making `X-API-Key` read a platform key too. The existing client would have worked with no release, but one header would then mean two kinds of authority.

### DEC-118
**Status:** `accepted` (2026-11-07 — the owner asked for the fix: "Proceed with the 2 low severitty audit items". This shape is Claude Code's, reviewed in #912)

**Decision — (1) Someone else's agent run answers exactly like a missing one: 404, same detail, at `_get_owned_run`, the run-events lookup and `/coordination/runs/{id}/children`. (2) The effect ledger refuses a slot whose recorded tenant differs from the caller's (`EffectTenantMismatch`, counted `tenant_mismatch`). It does so before any outcome, including the reclaim that re-attributes a failed row. A row or caller with no tenant keeps today's behaviour. The action id is unchanged.**

**Why**
(1) A 403 beside a 404 told a caller which run ids are real. Run ids are UUIDs, so it was an oracle and not a way in, and the fix costs nothing.
(2) The action id hashes the action, input and scope, never the tenant. Every scope that reaches it has been owner-bound since 2.31.2, so no cross-tenant collision is known, and this is defence in depth. If one ever happened, the ledger would hand one tenant another's cached result, or reclaim their failed row. Every call site already treats a ledger exception as "run without the gate", or refuses under `AT_MOST_ONCE`, and none of them completes the other row afterwards. So an exception is safe everywhere without touching the call sites.

**Declined:** putting the tenant into the action id. It's the more complete fix, but every id would change across the upgrade, and a continuation that crosses it would re-run an effect its own ledger row had already recorded.

### DEC-119
**Status:** `accepted` (2026-11-08 — the owner asked for the fix: "proceed with MEM-PATH-NULL-1". This shape is Claude Code's, reviewed in #917)

**Decision — A memory node saved without a path stores the path every reader already showed for it, `derive_legacy_path`: `/memory/{user}/_legacy/{memory_type}/{id}`. `MemoryNodeDAO.save` does this for an owned node, and `aindy-runtime memory backfill-paths` does it for older rows, operator-run and dry-run unless `--yes`, as DEC-104 settled. A node with no owner gets none.**

**Why**
The path tools filter on the stored column, so 1,371 of the app's 1,397 nodes were invisible to them while every reader showed them a path. Storing that same path changes nothing a caller has seen. Giving new writes `memory.write`'s `general` form instead would show one path today and store another, and the backfill would have to choose between them.

**Declined:** naming the namespace something other than `_legacy` for new nodes. The name reads oddly for a node written today, but changing it would move every path already shown. A rename can come later as its own decision. Writers that know their namespace should pass a path, as `memory.write` does.

### DEC-120
**Status:** `accepted` (2026-11-08 — the owner approved building FR-57, FR-58 and FR-60: "yes". These shapes are Claude Code's, reviewed in #918)

**Decision — (1) FR-57: `AINDY_REGISTRATION` is `open` (default) or `closed`. Closed returns the same 202 and body, after the same hashing cost, and creates and sends nothing, including no notice to an existing address. Any other value counts as `closed`; empty means unset. Invite tokens, the request's optional second step, are not built. (2) FR-58: `/db` needs an operator (`require_admin_principal`) instead of the shared key, on the router, so every mount of it is covered. (3) FR-60: the trace helpers take an optional `user_id`, keeping only that user's events and memory nodes and the edges whose both ends remain; depth is counted inside that graph. The execution-graph route passes the caller to any helper that accepts it.**

**Why**
(1) The enumeration fix (FR-6 Phase C) depends on one answer for every request, so closing must not add a second. Failing closed on a typo is the safe side for a switch whose purpose is to keep strangers out. (2) The schema is operator diagnostics, and the app mounts this router at its root behind nothing else. (3) Nothing today puts two users' events in one trace, so the parameter is defence in depth, and optional so the app's own helpers keep working until they adopt it.

**Not decided here:** invite-only registration, and FR-59 (per-user provider keys), which gets a design for the owner's sign-off first.

(3) narrowed 2026-11-19 by DEC-137: a scoped graph also keeps an edge to the caller's own event in another trace, dangling.

### DEC-121
**Status:** `accepted` (2026-11-08 — the owner: "go with your recommendations on D1-D6", for `docs/design/PROVIDER_KEYS_PER_USER_DESIGN.md`)

**Decision — FR-59 is built, in the design's four phases, default off (`AINDY_PROVIDER_KEYS=server`). D1: build now, schema step included. D2: the master key is its own secret, `provider_key_encryption_keys`, fetched through `secret_broker` and never derived from `SECRET_KEY`. D3: a key is not checked against its provider when set; the first failing call raises `ProviderKeyRejected`. D4: embeddings stay on the server's key for now. D5: a call with no user resolves to the server's key. D6: the store accepts `openai`, `anthropic`, `deepseek`, `azure_openai` and `perplexity`, and resolution is generic over the name.**

**Why**
Recorded in the design's §8, one recommendation per question. D4 is the one with product weight: putting embeddings on a user's key would take semantic recall away from a user without one, which the app has not asked for; it can be revisited with the `key_source` data phase 2 adds to the token meter.

### DEC-122
**Status:** `accepted` (2026-11-08 — the owner: "yes on the decisions", for `docs/design/MEM_EXPAND_SEMANTIC_DESIGN.md` §7)

**Decision — MEM-EXPAND-DEAD-1 is built in two releases. D1: take pgvector 0.5.1. D2: the semantic half of `expand()` is behind `AINDY_MEMORY_EXPAND_SIMILAR`, off in the release that takes the bump and turned on in the next by its own decision. D3: expansion gets a floor, `AINDY_MEMORY_EXPAND_MIN_SIMILARITY`, default 0.75. D4: `find_similar()` drops its two `count()`s and `expand()` fetches its nodes in one query, so the similar half costs 1 + n queries. D5: `_embedding_is_usable()` is not widened.**

**Why**
Measured on PostgreSQL in the design's §1: on 0.4.2 the similar half returned `[]` on every call; on 0.5.1 it works, and with no floor it also returned an unrelated node. DEC-106's one-default-per-release rule names this bump, so the dependency and the switch ship separately. An app soak would observe nothing, because the app calls neither expansion path; the evidence for the flip is the PostgreSQL suite and the work budget. The floor is a starting value, not a measured one: every neighbour carries its `similarity`, so a readout can move it without code.

### DEC-123
**Status:** `accepted` (2026-11-08 — the owner, for FR-61's existing rows: "A one-time backfill command")

**Decision — FR-61: an outbound call's `external.call.*` events record the user whose call it was: the call site's own `user_id`, else one attributed with `external_calls_attributed_to(...)` (the embedding job attributes the node's owner), else the current request's caller from its execution context. Events written before this get their trace's user from a one-time, operator-run command, `aindy-runtime events backfill-call-users`, only in a trace whose other events all belong to one user. FR-60's per-user graph rule is unchanged.**

**Why**
The app found its largest traces cut apart: the embedding call was the hub, and it had no user, so FR-60's scoping dropped it and every edge through it. Declined: letting a scoped graph keep userless events that share a trace with the caller's (it would loosen FR-60's rule for every read, permanently), and fixing only new events (the app's existing traces would stay broken). A trace with two users, or none, is left alone because the call's owner is not known there.

### DEC-124
**Status:** `accepted` (2026-11-08 — the owner: "we'll go with your recommendation", for FR-64's open half)

**Decision — a runtime write handler on a caller-owned session (`metadata["_db"]`) puts its work in a savepoint (`_begin_handler_write`) and, on failure, rolls back to it; it no longer rolls back the caller's session. Runtime handlers only: `memory.write`, `memory.link`, `memory.delete`, `event.emit`, `agent.ensure_initial_run`. A savepoint the handler's DAO already closed by committing is skipped.**

**Why**
`_acquire_handler_db`'s contract says a handler must not roll back a caller's session, but `_finish_handler_write` did. On a real session that discarded what the caller had not committed (the flow runner's queued events, a route's earlier writes); under a test fixture sharing one outer transaction it erased the caller's `FlowRun`, which is how the app saw FR-64. Not covered, and recorded: an app handler that calls `rollback()` on the session itself, and `MemoryNodeDAO.save()`'s own `rollback()` on a database error, both still roll back everything (a savepoint can't stop a session-level rollback). `memory.write` and `memory.link` still commit a caller's session through their DAO, as routes rely on; unchanged.

### DEC-125
**Status:** `accepted` (2026-11-09 — the owner, on FR-66's D3: "I agree it'll need a new release")

**Decision — FR-66's streamable HTTP transport is built in `nodus-mcp`, as `NodusServer.streamable_http_app()` (0.1.6), not in the runtime. The runtime asks for it in `docs/handoffs/NODUS_HANDOFF_mcp_streamable_http.md`, and its `--transport http` waits on that release. The app the method returns runs the SDK session manager in its own lifespan and takes the host's `routes` and `middleware`, so the runtime's OAuth endpoints and bearer check go into the same app instead of mounting it.**

**Why**
nodus-mcp already owns the SDK-major branching and the per-call header context the runtime's `auth_hook` reads. A runtime-side copy would reach into `NodusServer._server`, a private attribute, and would have to repeat the branching for every SDK major. Declined: building it in the runtime now (kept as the fallback if nodus-mcp can't ship it), and mounting a nodus-mcp app inside a runtime app (Starlette does not run a mounted app's lifespan, so the session manager would never start). D1, D2 and D4–D7 of the design are not decided by this entry.

### DEC-126
**Status:** `accepted` (2026-11-09 — the owner: "fold it into FR-66's phase 1")

**Decision — an MCP call made with a platform key is held to the key's scopes, on every transport (SSE and streamable HTTP; stdio has no per-call credential). The rule is `POST /platform/syscall`'s, read from one shared map, `auth/api_key_auth.py::DISPATCH_CAPABILITY_SCOPES`, through `key_scopes_authorize`: the key must hold a scope that authorizes the tool's declared capability, or `platform.admin`. A capability the map does not list is refused to any key without `platform.admin`. A session JWT is not scope-gated, as on that route, and the single configured identity is unchanged. The refusal is `failure_class: permission`, before payload binding and before an execution unit is claimed. The hook clears the identity and scopes before it resolves a call, so one call's credential never reaches the next.**

**Why**
The multi-tenant hook resolved a platform key to its owner only, and each tool then ran with the capability its syscall declares (DEC-112), so the key's scopes decided nothing. The same key got two answers to one authority question from two doors. One map, not a copy, so they can't drift apart. Declined: gating session JWTs here (`POST /platform/syscall` doesn't, and a session already holds the user's authority), and allowing unmapped capabilities to any key (no scope names them, so there is nothing to check against; fail closed). Folded into FR-66 phase 1, because phase 1 is where per-call credentials meet a new transport, and phase 2's OAuth tokens carry scopes held to the same rule.

### DEC-127
**Status:** `accepted` (2026-11-09 — chosen while building FR-66 phase 1; accepted by the owner the same day: "accept D-127")

**Decision — `mcp-server --transport http` checks `Host` and `Origin` and fails closed. It binds `127.0.0.1` by default, where only loopback names are accepted. On any other bind it refuses to start unless `AINDY_MCP_SERVER_ALLOWED_HOSTS` lists the public host name(s); `AINDY_MCP_SERVER_ALLOWED_ORIGINS` lists browser origins, and a request with no `Origin` passes. SSE keeps its historical `0.0.0.0` default and no check.** *(DEC-159 changes the SSE default to `127.0.0.1`, and DEC-160 adds the check to SSE.)*

**Why**
nodus-mcp 0.1.6's `streamable_http_app()` passes `security_settings` through, and with none it checks nothing (its own `run()` protects only a loopback bind). Behind a proxy the public name is not known to the process, so the only safe default without it is to refuse. Declined: starting unchecked with a warning (a log line is not a control), and changing SSE's defaults in the same PR (a behaviour change for existing deployments, not asked for).

### DEC-128
**Status:** `accepted` (2026-11-09 — the owner, on FR-66's D5: "refuse write tools unless ALLOW_WRITES is set"; and on how a write is known: "Declared read_only")

**Decision — the MCP server refuses to start with a write in its tool list unless `AINDY_MCP_SERVER_ALLOW_WRITES` is set, whether the list is the default or `AINDY_MCP_SERVER_TOOLS`. A syscall is a read only when it declares `read_only=True` (a new `register_syscall` / `SyscallEntry` argument, default `False`); anything undeclared counts as a write. The runtime declares its ten reads. Checked when the server is built, after the app's syscalls are registered; the error names each refused syscall.**

**Why**
`AINDY_MCP_SERVER_TOOLS` replaced the allowlist outright, writes included, and only the app's own launcher refused that. Syscalls carried no read/write marker, and capability names don't say (`work.context`, `research.query`, `external_api_call`), so a guess would either refuse a read or pass a write. Declared and fail-closed means a misclassification can only refuse. Declined: refusing only the runtime's four known writes (an app write would pass unflagged) and inferring from capability names. The app must declare `read_only=True` on the read tools its launcher exposes (`sys.v1.work.context`, `sys.v1.work.facts`) when it adopts the release, or its launcher refuses to start.

### DEC-129
**Status:** `accepted` (2026-11-09 — the owner took every recommendation for FR-66's D1, D2, D4, D6 and D7)

**Decision — FR-66 phase 2 (OAuth for the MCP endpoint) is built as the design proposes. D1: the runtime is its own authorization server, for the MCP endpoint only, on the `mcp` SDK's handlers; users sign in with their existing account on a server-rendered consent page that never registers anyone. D2: a 1-hour access JWT signed with a domain-separated key (never a session token, and a session token never one of these), behind a revocable grant row with a rotating refresh token (reuse revokes the grant); a password change ends every grant; two tables, Alembic `0022`. D4: dynamic client registration is open, with a cap on clients, a rate limit, and unused clients pruned after 30 days; an operator can close it and pre-register. D6: off by default (`AINDY_MCP_OAUTH` unset); on needs `AINDY_MCP_PUBLIC_URL` over https. D7: FR-66 closes when a real claude.ai connector and a real ChatGPT connector each read one memory node on the app's stack through its HTTPS — not on tests.**

**Why**
The reasoning is the design's (`docs/design/MCP_REMOTE_TRANSPORT_DESIGN.md` §5–§9). In short: an external identity provider would make every operator run one and would need an explicit account link (INITIATOR-IDENTITY-1); reusing platform keys as access tokens would mint a key row per refresh and give a token every HTTP route; both target clients register themselves, so closed registration may not work with them; capabilities ship default-off until evidence; and both products change often enough that only a real connector is evidence.

### DEC-130
**Status:** `accepted` (2026-11-10 — the owner: "accept DEC-130"; made 2026-11-09 while building FR-66 phase 2, choices DEC-129 and the design left open)

**Decision — four build-time choices in the MCP OAuth layer. (1) A scope that names a tool's capability exactly authorizes it, for an MCP OAuth grant only (`key_scopes_authorize(..., exact_capability=True)`); the consent page offers that name when no runtime scope covers the capability (an app's `work.context`). Platform keys keep the map-only rule: `flow.execute` is both a key scope and the capability of the unmapped `sys.v1.flow.execute_intent`, and the exact rule would have widened such a key. (2) An `/authorize` request with no `resource` is accepted, and one naming another resource is refused; every token's audience is this server's resource either way. The design (§8) listed a missing `resource` as refused. (3) A client secret is sealed with MultiFernet over keys derived from the signing keys; after a signing-key rotation's grace window a confidential client must register again. (4) With OAuth on, `/mcp` accepts only MCP access tokens; session JWTs and platform keys there get `401`.**

**Why**
(1) Without it, an OAuth grant could never reach the app's read tools, whose capabilities no scope names. Granting it to keys too would change what an existing `flow.execute` key reaches. A test that checked the overlap caught that the first version did exactly this. (2) A token is bound to this server's audience whatever the request said, so refusing a missing `resource` buys nothing and risks a client that omits it, which D7's evidence would then fail on. (3) The SDK compares the client secret in plaintext, so it can't be hashed. Sealing keeps the design's "nothing secret in the clear", and the secret is low-value: without a PKCE-bound code or a hashed refresh token it gets nothing. (4) One credential type per endpoint mode: header keys remain available on SSE, or over HTTP with OAuth off.

### DEC-131
**Status:** `accepted` (2026-11-11 — the owner chose both recommended options for FR-67: refuse a caller-supplied leaf; repair the old rows by command, dry-run first)

**Decision — A stored memory path ends with its node's id. (1) `MemoryNodeDAO.save` takes the row id from the leaf of the path it is given, and refuses a path whose leaf is not a UUID or that has no leaf (`InvalidMemoryPath`, `failure_class: invalid`). (2) `sys.v1.memory.write` refuses a `path` that names a leaf; a caller names the namespace and type and the id is assigned. (3) `aindy-runtime memory backfill-paths` also rewrites a stored path whose leaf is not its row's id to end with that id, keeping tenant, namespace and type; dry-run unless `--yes`. Ids never change; a stored path that is no address is counted and left alone.**

**Why**
The write resolver minted a leaf and threw it away, and the DAO stored the row under a uuid4 of its own, so 81 of the app's nodes had a path naming an id that did not exist; claude.ai found it reading a node over MCP. Every caller stores the returned `node.id` (the app's release handoff and agent tool, `POST /memory/nodes`), and links and embeddings name it, so the id is the stable value and the path must follow it. Putting the rule in `save()` makes it hold for every writer, not only the one that drifted.

**Declined:** (a) honouring a caller-supplied UUID leaf as the row id — the primary key is global, so a collision would tell a caller that another tenant's node id exists; no runtime or app caller supplies a leaf. (b) Swapping a supplied leaf for the assigned id — it silently stores something other than what was asked. (c) Re-keying old rows to their path's leaf — it would break every stored id. (d) Leaving old rows as they are — the documented shape would stay false for them. The cost of (3) is that a repaired node's old address stops resolving.

### DEC-132
**Status:** `accepted` (2026-11-11 — the owner chose "docs + tests, no new knob" for FR-68)

**Decision — FR-68 is answered with uvicorn's own `FORWARDED_ALLOW_IPS`, not a runtime setting. Behind a proxy, the operator names the proxy's address or network there, on the `mcp-server` process; uvicorn's `ProxyHeadersMiddleware` (on by default) then rewrites the client address to the right-most untrusted `X-Forwarded-For` hop, which is what the consent page's limit keys on. The runtime documents it (`MCP_INTEGRATION.md`, OAuth section) and pins it with tests that drive the real OAuth app under uvicorn: unset reproduces the lockout, set gives each client its own bucket, a forged left-hand hop buys nothing, and `serve_http` passes uvicorn no override.**

**Why**
The app asked for `AINDY_MCP_TRUSTED_PROXIES`. uvicorn already does exactly that, with CIDRs and the right-most-untrusted rule, and `serve_http` runs under `uvicorn.run` without overriding it. A second setting for the same trust would need a rule for when the two disagree, and a proxy trusted in one but not the other is the kind of mismatch that fails open.

**Declined:** `AINDY_MCP_TRUSTED_PROXIES` mapped onto `forwarded_allow_ips`. It would match the `AINDY_*` naming, but it is a second name for one list. Revisit if the server ever runs under something other than uvicorn.

### DEC-133
**Status:** `accepted` (2026-11-17 — FR-70; decided by the owner: "yes" to option 1, a public dependency, over option 2, an app-registrable exclusive scope)

**Decision — `AINDY.services.auth_service.get_activity_caller` is the public FastAPI dependency for an app route that ingests the caller's own activity. It takes a signed-in session, or a platform key in `X-Platform-Key` holding `watcher.signals` or `platform.admin`, including the watcher-only key from `POST /watcher/keys`. It never takes the shared `X-API-Key`. A key without one of those scopes is refused there even if `get_current_user` would take it. `_watcher_caller` and `get_activity_caller` share one rule, `_resolve_activity_key`.**
The resolver still refuses a watcher-only key everywhere else (DEC-117); a route opts in by naming this dependency, so the key's reach grows by exactly the routes that do. The principal has `get_current_user`'s shape (`sub` is the user id). It is used instead of `get_current_user`, never beside it: `enforce_api_key_scope` resolves through `get_current_user`, so a route that adds one refuses the watcher key again (pinned by a test).

**Why**
The app's laptop hook runs unattended, so its key sits in a file. The watcher key is the only narrow key a user can mint, and every app route refused it. The alternative, an ordinary platform key, reaches almost every app route, since few check a scope. Option 1 reuses the watcher routes' existing rule and adds no vocabulary. It keeps one kind of narrow key a user can hold, which is easier to reason about than one per app.

**Declined:** (2) `register_key_scope(name, exclusive=True)`, a scope an app registers that works only on routes naming it. It would give one key per purpose, but it needs a registration API, minting for app scopes, and a rule for how exclusive scopes meet the resolver's watcher check. Revisit if a second app needs a narrow key the person should hold separately from their watcher key. Also declined: taking the shared `X-API-Key`, as `_watcher_caller` does: it names no user, and an activity route must know whose activity it stores.

### DEC-134
**Status:** `accepted` (2026-11-17 — DEP-UPGRADE-DEFERRED-1; decided by the owner: "build option A", naming psycopg2 in the URL, over option B, moving to psycopg 3)

**Decision — The runtime takes SQLAlchemy 2.1 and stays on psycopg2. `AINDY.config.normalize_database_url` rewrites a bare `postgresql://` to `postgresql+psycopg2://` as text, and every engine the runtime creates (`AINDY/` and `alembic/env.py`) passes its URL through it. Operators change nothing: their bare `DATABASE_URL` keeps working. An explicit driver in the URL is left alone.**
The rewrite is done at the engine sites, not in the settings validator, so `settings.DATABASE_URL` still reads as the operator wrote it. `test_database_url_driver.py` derives the census of engine sites from source and fails on any that skips the function.

**Why**
SQLAlchemy 2.1 changed the default PostgreSQL driver from psycopg2 to psycopg 3, which this package does not install, so the bump failed every PG job. Every URL in operators' settings and the docs is the bare form. SQLAlchemy's 2.1 notes say psycopg2 "remains fully supported" when named in the URL, so naming it takes 2.1 with no change to the driver's behaviour under the runtime.

**Declined:** (B) moving to psycopg 3 now. It is the actively developed driver, but it changes the layer under every query: pgvector's integration, how Postgres arrays come back (`auth_service.py` relies on psycopg2's), the advisory locks behind exactly-once execution, and error wrapping. That needs real-PG re-testing and the soak, and nothing forces it. Also declined: asking operators to change their `DATABASE_URL`, which would break every existing deployment on upgrade, and rewriting through `make_url`, whose `str()` escaping also changed in 2.1.

---

### DEC-135
**Status:** `accepted` (2026-11-18 — FR-55 (b); decided by the owner: "separate accessor", over keeping DEC-012 as is and over reversing it)

**Decision — A resumed Nodus guest reads what its node saved before it parked through a new read-only host function, `prior_state(key)`. `get_state` and the namespace are unchanged: a re-run still starts empty plus `nodus_received_events` (DEC-012 stands for that). Every park carries the node's saved keys forward, merged over what earlier parks saved, under the run-state key `nodus_prior_state` (`{"node": <node name>, "saved": {...}}`). The runtime's own wire keys (`nodus_*`, `__*`) are never carried. The key is scoped to its node and dropped when the node finishes.**
`prior_state` returns nil on a first run and for a key never saved, and returns a copy: changing it changes nothing, and it reaches the run's output only if the script saves it again.

**Why**
DEC-012 declined seeding saved state back because it "would re-apply phase 1's effects on every re-run". Read against the code, that is backwards: the effects re-run anyway, because the whole script re-runs from the top; saved state is what lets a script skip them. FR-55's loop (ask a batch, sleep, repeat) showed the cost: without it a resumed loop starts again at the first batch, so every wake repeats every earlier batch's external calls. What DEC-012 protects is real but different: changing what `get_state` returns would break existing scripts (`set_state("n", get_state("n") + 1)` counts twice; any "is this key nil yet?" check flips), would hand the wait keys back (`nodus_wait_requested`), and would reach compiled agent plans' `__step_N_result` keys. A separate accessor gives scripts their progress without touching any of that, so DEC-012 is narrowed, not reversed.

**Declined:** keeping DEC-012 unqualified (loops rebuild progress from the app's own tables, or encode it in distinct wait names: workable, but it is the state machine a workflow port exists to remove). Reversing DEC-012 by seeding `get_state` (the breakage above). Carrying only the last park's keys instead of merging (a key saved once and not re-saved would vanish two parks later, a silent loss that is hard to see in a script).

**Related Docs**
- `NODUS_DEVELOPER_GUIDE.md` §4; `TECH_DEBT.md` `FR-55`; DEC-012, DEC-017

---

### DEC-136
**Status:** `accepted` (2026-11-18 — FR-55 (a) and (c); decided by the owner with DEC-135: "decide + build (a)+(b)")

**Decision — A guest wait can end at its own deadline and resume instead of failing. A new host function `await_event_for(event_type, schema, seconds)` parks like `await_event` and returns either the delivered payload or, once `seconds` pass, `{"timed_out": true, "deadline": <ISO-8601>}` on the resumed run. The deadline is the run's existing `wait_deadline` column, set from the wait itself; the policy (`on_timeout: "resume"`) rides the run's state. A dedicated scheduler job (leader-only, every 15 s) delivers the marker through the same per-run resume path a `POST …/resume` uses, without the wait's resume-schema check (the marker is runtime-authored). `await_event` keeps today's behaviour exactly: the flow-level deadline, and failure at it. FR-55 (c), a per-workflow timeout, is answered by the per-wait deadline and gets no separate knob.**
Bounds: 1 second to 30 days; precision is the job's interval. The two scans that fail a waiting run past a deadline skip a run whose policy is `resume`, and the stuck-run scan stops dead-lettering a waiting run whose own `wait_deadline` is still in the future (today it applies the global 30 minutes to every wait, whatever the run's deadline says).

**Why**
nodus-lang's own runner already has these semantics (`on_timeout: "resume"`), and FR-55's loop needs exactly them: the sleep is a wait that nothing will ever wake. Building on `wait_deadline` and the per-run resume path keeps one source of truth (the run row, which survives restarts and needs no new rehydration) and one wake mechanism, which already scopes the wake to the run across instances. A new function rather than a third argument because nodus fixes `await_event`'s arity at 2. The marker is a payload, not an exception, because nodus swallows host exceptions (DEC-017's finding).

**Declined:** a `sleep_until(ts)` builtin (it is `await_event_for` with a name nothing emits; one primitive is enough). A per-workflow `wait_timeout_minutes` on `register_nodus_workflow` for (c) (a per-wait deadline is finer and the script decides what a timeout means). Folding the resume into the 5-minute `expire_timed_out_waits` job (a 1-minute sleep would wait up to 6). Running the marker through the resume schema (a typed wait would refuse its own deadline).

**Related Docs**
- `NODUS_DEVELOPER_GUIDE.md` §4; `TECH_DEBT.md` `FR-55`; DEC-017, DEC-135

---

### DEC-137
**Status:** `accepted` (2026-11-19 — the app's 2.34.0 report, §6 item 5, asked; the owner chose "keep, pointing outside" and "decide + build")

**Decision — A trace graph scoped to one user (`build_trace_graph(..., user_id=…)`, FR-60) also keeps an edge whose far end is that SAME user's event in another trace, dangling, as the unscoped graph keeps it. The far event is not added as a node: the nodes stay this trace's events and the caller's memory nodes. An edge whose far end is another user's event, a userless event, or a memory node not kept is still dropped. Root and terminal detection run over the kept edges unchanged (so a node that queued the caller's own work is no longer terminal, as in the unscoped graph); scoped depth counts only edges between two nodes.**

**Why**
Queued work runs under its own trace, so every `async_child` edge crosses traces. On the app's trace `d534a3fd…` the scoped graph dropped 290 such edges, each to the owner's own `execution.started`, and the scoped and unscoped graphs disagreed on what was terminal. FR-60's rule ("both ends kept") was there to keep other users' events out; hiding the caller's own events from the caller protects nobody. Keeping the edge dangling, rather than adding the event, gives the scoped graph the unscoped graph's shape minus other users, and leaves `node_count` meaning "events of this trace".

**Declined:** adding the far event as a node (nodes would span traces; `node_count` and root detection would read events of other traces). Leaving the rule as it was (the caller loses the link to its own queued work, and terminal counts disagree between the two views). Following the edge into the other trace for depth, as unscoped `calculate_depth` does (scoped depth stays inside the trace, per DEC-120 (3)).

**Related Docs**
- `AINDY/platform_layer/event_trace_service.py`; DEC-120

---

### DEC-138
**Status:** `accepted` (2026-11-19 — `DEP-UPGRADE-DEFERRED-1`'s openai half; the owner: "yes build it", after the check found 3.0's only breaking change is the transport)

**Decision — The runtime moves to `openai==3.57.0`, whose transport is `httpx2`, and pins `httpx2`, `httpcore2` (2.16.2) and `truststore` (0.10.5) beside `httpx`, which stays for FastAPI's `TestClient` and the other callers: two HTTP stacks. The OpenAI/DeepSeek/Azure calls therefore verify TLS against the operating system's trust store (in the image, Debian's `ca-certificates`), not certifi; `SSL_CERT_FILE` / `SSL_CERT_DIR` still override it. The SDK's contract tests mock the boundary with `httpx2.MockTransport` on the client the adapter builds (`tests/fixtures/sdk_transport.py`), failing closed on an unrouted request, never with `respx`.**

**Why**
3.0.0's only breaking change is the transport; nothing in 3.1–3.57 touches our call sites, and 216 unit tests over the LLM and embedding paths passed on 3.57 unchanged. Staying on 2.x meant an ignored major that drifts further each week. `respx` (last release April 2026) patches only `httpx`, so on openai 3 a respx-mocked contract test silently reaches the real API; openai's migration guide names `MockTransport` as the replacement. The OS trust store is the normal source for a container and is refreshed by every image rebuild; it is what `httpx2` does by default, and overriding it back to certifi would be our own TLS configuration to maintain.

**Declined:** staying on 2.x (no advisory forces it today, but the ignore only grows). openai's legacy-`httpx` escape hatch (runtime-only, may be discontinued, and keeps respx's silent fall-through alive). Forcing certifi into the SDK's client (`verify=certifi.where()` at every construction site, a second trust policy beside the one `httpx2` documents). DEC-102 stands for what still uses certifi; it no longer governs these three providers.

**Related Docs**
- `TECH_DEBT.md` `DEP-UPGRADE-DEFERRED-1`; DEC-102

---

### DEC-139
**Status:** `accepted` (2026-11-22 — `NODUS-STDLIB-ROOT-1`; the owner: "yes, build the fix", after the investigation reproduced every guest import failing in the 2.40.0 image)

**Decision — A Nodus guest's `project_root` is a directory each worker process creates once in the system temp dir and fills with a copy of the runtime's own `.nd` modules (`nodus_worker._guest_project_root`), removed at exit by the process that made it; never the installed `AINDY/nodus/stdlib`. Those `.nd` modules ship in the wheel and sdist; nodus's `.nodus/` cache under them is neither shipped nor tracked.**

**Why**
nodus writes its bytecode cache and `deps.json` under `project_root/.nodus/` on every module import, with no error handling and no switch to turn it off. With `project_root` in site-packages, the image's non-root `aindy` user got `[Errno 13] Permission denied` on every guest `import`; root wrote into site-packages; a checkout wrote into the repo. `project_root` also resolves a bare `import "memory"`, so it must hold `memory.nd`, which had never shipped (package-data was `*.json` only), leaving installed guests on nodus's unrelated `std:memory`. One root per process because nodus saves `deps.json` non-atomically, so two workers sharing a root would race. A guest cannot write the root: its `allowed_paths` is its own scratch directory. nodus resolves only modules and this cache against `project_root`; run state follows the working directory, so nothing durable moves.

**Declined:** keeping `AINDY/nodus/stdlib` and falling back to a temp root only when it is unwritable (dev keeps writing into the repo, root installs into site-packages, and the `deps.json` race stays). One shared, fixed cache directory (the race again, and a second location to configure). `project_root=None` (nodus then falls back to `NODUS_PROJECT_ROOT`, a `nodus.toml` found above the base directory, or the base directory itself, so the cache lands wherever that resolves). Asking nodus for a cache switch first (the image is broken today; the fix does not need one).

**Related Docs**
- `TECH_DEBT.md` `NODUS-STDLIB-ROOT-1`; `AINDY/runtime/nodus_worker.py`; Install Smoke step "Guest module imports with a read-only installed package"

---

### DEC-140
**Status:** `accepted` (2026-11-29 — `IDEM-15`; the owner: "start on Idem-15 and make sure to measure the syscall path"; the shape was the agent's, accepted by the owner merging #1017 the same day)

**Decision — A strict-mode lock WAITER holds no database connection between attempts. `acquire_effect_lock` checks a connection out for one `pg_try_advisory_lock`, returns it before sleeping if the lock is not granted, and backs off from 20 ms to 250 ms; only the caller that gets the lock keeps a connection. On the tool seam, a lock that cannot be taken at all is counted once as `degraded_gate_error` and the call runs without the ledger, exactly as the syscall dispatcher already does. The lock stays on the SAME engine and pool; no second engine.**

**Why**
The original shape held one connection per waiter for the whole wait (up to 300 s on the syscall path). Measured on the app server on 2026-11-29 (runtime 2.42.0, default pool 10 + 20): on the syscall path, strict held at 25 concurrent callers and failed at 32 (14 handler runs for 8 keys) and 40 (23 for 8), each burst stalling 30 s on the pool timeout; on the tool path a real consumer (Claw) failed at 25 (21 deliveries for 5 keys), counted as contention. While the pool is starved, every other request on the process waits too. With waiters holding nothing, the same bursts measured 32, 40 and 60 concurrent syscall callers at one run per key in under a second, and Claw's 25-way at one delivery per key. Lock connections now scale with the effects in flight, not with the duplicates waiting on them, and the fix is local to one function.

**Declined:** a separate engine and pool for lock connections (still one connection per waiter, only moved; a second pool to size and a new exhaustion mode to count). Taking the lock on the caller's own session (FR-27 §4.1: `_gate_db` commits mid-gate and the handler's session is `#157`). `pg_advisory_lock` blocking on one held connection (the original cost exactly). Raising the default pool (moves the cliff, does not remove it). Keeping the ledger write after a lock failure on the tool seam (it wrote on the starved pool, where a success finalize failed and stranded a row `pending`, and it double-counted the call).

**Not changed:** a caller's OWN session is still its own. A consumer that opens and connects one session per concurrent call (Claw's seam does, through the real capability check) still needs a pool that fits its fan-in; 40 such callers against 30 connections fail before the lock is reached, now counted `degraded_gate_error` once.

**Related Docs**
- `TECH_DEBT.md` `IDEM-15`, `IDEM-13`; `docs/runtime/IDEMPOTENCY_CONTRACT.md` → *Strict at-most-once under contention*; `docs/upgrades/SOAK_REGISTER.md` rows 2 and 9

### DEC-141
**Status:** `accepted` (2026-11-29 — `FR-27`, soak register row 2; the owner: "go ahead with the syscall strict flip")

**Decision — `AINDY_SYSCALL_IDEMPOTENCY_STRICT` defaults ON. Unset, empty or any value other than `0`/`false`/`no`/`off` takes the strict lock on an engaged `EXACTLY_ONCE` (or durable-run) syscall on PostgreSQL; an explicit falsy value restores the base gate. Nothing else moves: the wait stays `AINDY_SYSCALL_IDEMPOTENCY_STRICT_WAIT_SECONDS` (default 300 s), SQLite still reports `unsupported` and behaves as before, `AT_MOST_ONCE` still forces the lock whatever the flag, and the tool seam keeps its own flag (`AINDY_TOOL_IDEMPOTENCY_STRICT`, `IDEM-13`, still default OFF).**

**Why**
Row 2's flip condition was a refused duplicate on a real stack, and it was met: the app ran strict from 2026-09-30, and its 2026-10-07 readout showed 8-way bursts of an `EXACTLY_ONCE` syscall at one run per burst (`replayed` 35, against 8 runs and `degraded` 35 with strict off) and 7 days of live traffic with every ledger row `success` and no `degraded*`. The flip was held for one reason, `IDEM-15`: a waiting loser held a pool connection, so past the pool's capacity strict mode starved itself and degraded. #1017 (DEC-140) fixed that, and 32, 40 and 60 concurrent syscall callers then ran once per key in under a second on the default pool. With the default off, `EXACTLY_ONCE` means "once unless two callers race", which is not what the name promises.

**Cost, stated:** a contending loser now WAITS for the winner (up to the 300 s ceiling) where it used to run at once; a default EXACTLY_ONCE dispatch on PostgreSQL issues two more statements (`pg_try_advisory_lock`, `pg_advisory_unlock`) on a short-lived connection of its own, recorded in `tests/integration/test_work_budget.py`.

**Declined:** flipping the tool seam in the same change (`IDEM-13` waits on its own consumer soak, Claw, to about 2026-12-06; the two flags were split for exactly this). Lowering the 300 s wait as part of the flip (a handler slower than the wait degrades, counted `degraded_lock_timeout`; a deployment with a known slow handler should tune it, and nothing measured says the ceiling is wrong). Removing the flag (the opt-out is the escape hatch if the wait shows up in someone's latency).

**Related Docs**
- `TECH_DEBT.md` `FR-27`, `IDEM-11`, `IDEM-15`; `docs/runtime/IDEMPOTENCY_CONTRACT.md` → *Strict at-most-once under contention*; `docs/upgrades/SOAK_REGISTER.md` row 2; DEC-140

### DEC-142
**Status:** `accepted` (2026-11-30 — `ROUTE-EFFECT-BYPASS-1`, the last route; the owner chose "New syscall" over extending `sys.v1.memory.search` or accepting the bypass)

**Decision — `POST /memory/nodes/search` dispatches a new syscall, `sys.v1.memory.similar`: read-only (DEC-128), capability `memory.read`, experimental (`stable=False`), payload `query` / `limit` / `node_type` / `min_similarity`, making the route's own `MemoryNodeDAO.find_similar` call with the embedding generated first. The route's request and response are unchanged. `_dispatch_memory` grants the registry entry's declared capability, falling back to the name-based guess only for an unregistered name.**

**Why**
The route was the last memory route that reached the DAO directly, so a similarity search passed no tenant-isolation check, no quota accounting and no `syscall.executed` audit. It could not be pointed at `sys.v1.memory.search`, which runs hybrid recall (`dao.recall`) and takes neither `node_type` nor `min_similarity`: the rewire would have changed the route's results. A separate syscall keeps both searches honest about what they are.

**Declined:** extending `sys.v1.memory.search` with the two fields and a mode switch (one stable name would then mean two different searches depending on a flag). Accepting the bypass (it was read-only and scope-gated, but the dispatcher's tenant check, quota and audit are the reason routes go through it). A dedicated capability (a read of the caller's own nodes is what `memory.read` already grants; `memory.link` earned its own because a graph edit is a different power from a node write).

**Recorded, not changed:** `memory.read` is on the public dispatch surface, so `POST /platform/syscall` can reach `memory.similar`, exactly as it reaches the other experimental `memory.read` syscalls (`list`, `tree`, `trace`). MCP exposes it only when allowlisted. The registry floor moves 23 → 24.

**Related Docs**
- `TECH_DEBT.md` `ROUTE-EFFECT-BYPASS-1`; `docs/runtime/SYSCALL_REFERENCE.md` → `sys.v1.memory.similar`; DEC-128

### DEC-143
**Status:** `accepted` (2026-11-30 — `SANDBOX-EVIDENCE-2`; the owner chose "record + fix attestation" after the planned live probe turned out to have no launcher to probe)

**Decision — The strong runner's launch attestation never reports a field `verified` from its own launch argv. The argv-derived fields (`mount_mode`, `writable_temp`, `host_path_access`, `network_mode`, `resource_limit_mode`, the hardening controls, and the `mount_mediation_model` / `network_mediation_model` assurance properties) are reported as `requested_in_argv`, with `verified: false` and `verified_by: post-launch-probe`. Strong certification and its validation layer check "requested" for them and keep requiring the post-launch probe's live mount/network results. Hostile third-party admission accepts "requested" and now ENFORCES the three live results its published requirements always listed (artifact writes blocked, host paths blocked, outbound denied by default).**

**Why**
The planned evidence step was a live `/proc` probe of the strong runner on the app server. It cannot run: the `aindy-sandbox-vm` launcher does not exist anywhere (not in this repo, not published, not on the server; `MACOS_CONTAINER_POLICY.md` already said so). Meanwhile the attestation said `verified: True` for a read-only mount and a deny-default network because its own argv contained `--mount-readonly` and `--network-deny-default`: catalogue variant 7 (the check reads its own input), emitted at runtime. And hostile admission used that field as its only mount evidence, while the three live checks it published as required were never enforced.

**Cost, stated:** none for any running deployment, because no launcher exists. When one does, a strong worker must pass the live mount/network probe to be certified or admitted; the argv no longer stands in for it. **Residual:** the hard resource limits have no live probe field, so they remain an argv request (reported as such), not evidence.

**Declined:** recording only (the attestation would keep emitting a false `verified`). Running the containerized escape suite on the server instead (CI already runs it on every tag; it does not touch the strong tier). Building the launcher (C3-scale work, a scope decision of its own). Changing the containerized runner's attestation (its argv is backed by the 17-test escape suite, which exercises the container behaviourally on every release tag).

**Related Docs**
- `TECH_DEBT.md` `SANDBOX-EVIDENCE-2`; `docs/runtime/SANDBOX_CONTRACT.md` §4 coverage gaps; `docs/governance/TRUSTING_A_GREEN_CHECK.md` variant 7

### DEC-144
**Status:** `accepted` (2026-11-30 — `RIPPLE-ROUTES-001`; the owner first chose to remove the viewer, then, told the runtime serves its own trace graph, chose to repoint it)

**Decision — The platform SPA keeps a runtime-owned Trace Graph page that reads `GET /platform/observability/execution_graph/{trace_id}` (declared in `RUNTIME_ROUTES.TRACE`). It keeps the graph, summary, insights and node inspector; the app-domain tabs (narrative, predictions, recommendations, causal chain) and the app-domain client `platform/src/api/rippletrace.js` are removed. The ui-kit's `RIPPLETRACE` route group is left to the app.**

**Why**
The page called the app's route without its `/apps` mount, and in a runtime-only deployment there is no rippletrace app at all. The runtime already serves a per-trace graph with the same shape (RTR-7), falling back to its own causal graph and using the app's when registered, so an operator gets a working trace view with no app dependency.

**Declined:** removing the page outright (the operator console would have no trace view while the runtime serves one). Fixing the app paths and keeping all tabs (app-domain UI inside the runtime console). Fixing the ui-kit's `RIPPLETRACE` group upstream (the app owns those paths and already corrects them in its client).

**Related Docs**
- `TECH_DEBT.md` `RIPPLE-ROUTES-001`; `docs/runtime/UI_CONTRACT.md`; app `TECH_DEBT` `UIKIT-ROUTE-DRIFT-1`

### DEC-145
**Status:** `accepted` (2026-11-30 — `INITIATOR-IDENTITY-1`; the owner chose "approve design, build later")

**Decision — The four decisions in `docs/design/INITIATOR_IDENTITY_DESIGN.md` §5 are accepted as written: (1) `SyscallContext.subject` is asserted, set by the transport, `None` by default, and `user_id` stays the authenticated owner of authorisation, ownership and memory; (2) its readers are constrain-only and enumerated (a per-subject quota sub-key under the tenant, an LLM attribution label, an event payload key, OTel `enduser.pseudo.id`), and the forbidden set (authorisation, ownership filters, memory namespace) is pinned by an AST census; (3) the `X-AINDY-Subject` header is honoured only for API-key principals, never a session; (4) no schema: payload and metadata keys only. Nothing is built now. The P0 trigger is restated as an inbound consumer serving people other than its operator.**

**Why**
The entry's trigger, "an inbound-driven consumer ships", fired in name with Claw on Telegram, but Claw's only allowed user is its operator, so every collapse the entry describes (quota, LLM spend, audit attributed to the operator) is still correct attribution. Approving the shape now means the day a second person appears, the build starts from settled decisions instead of re-opening them under pressure.

**Recorded for the build:** Claw embeds the runtime and calls `execute_tool` directly, so no §3 transport writer reaches it; an embedded consumer sets `subject` itself, under the same constrain-only rule.

**Declined:** building now (it would attribute every call to one peer, the operator). Leaving the design unapproved (the next builder would have to get the same four decisions signed off).

**Related Docs**
- `TECH_DEBT.md` `INITIATOR-IDENTITY-1`; `docs/design/INITIATOR_IDENTITY_DESIGN.md`; DEC-036, DEC-099

### DEC-146
**Status:** `accepted` (2026-12-02 — Dependabot #1035, batched in #1043; the owner chose "include it")

**Decision — The runtime takes `passlib==1.9.5`, accepting the libpass fork (notypecheck/passlib) as passlib's successor under the original PyPI name. Its only use stays `CryptContext(schemes=["bcrypt"], deprecated="auto")` in `services/auth_service.py`, with `bcrypt==4.0.1` unchanged.**

**Why**
passlib 1.7.4 (2020) was the last release from the original project; the fork shipped 1.7.5–1.9.4 as `libpass` and 1.9.5 under `passlib`. A Dependabot bump was the first sign that the package behind an auth dependency had changed hands, so the change was checked before it was taken: 1.9.5 is trusted-published from `notypecheck/passlib`'s `publish.yml` (PyPI provenance read back), and with AINDY's own `pwd_context` a 1.7.4 hash verifies under 1.9.5, a wrong password is refused, `needs_update()` is `False` (no rehash on login), and a 1.9.5 hash verifies under 1.7.4 (rollback is safe).

**Declined:** holding the bump for a separate review (the verification above is that review; the remaining risk is trusting a new maintainer, which holding does not reduce). Staying on 1.7.4 with a Dependabot ignore (it freezes an unmaintained auth dependency and keeps blocking `bcrypt` past 4.0.1).

**Recorded:** a future `bcrypt` upgrade is now possible but not done here. bcrypt 5 raises on passwords over 72 bytes, so that bump needs its own look at the register and password-change paths.

**Related Docs**
- `pyproject.toml`, `AINDY/requirements.txt`; `changelog.d/1043-deps-batch-2026-12-02.md`

### DEC-147
**Status:** `accepted` (2026-12-02 — #1044; the owner approved building the bcrypt 5 item, proposed as "400 on all four paths". The build changed the login half after measuring, as recorded below.)

**Decision — A password being SET (register, change, reset) over 72 UTF-8 bytes is refused with a 400. Hashing and verifying feed bcrypt the first 72 UTF-8 bytes, byte-exact with bcrypt 4's silent truncation, so login never refuses or raises on length. `bcrypt` moves 4.0.1 → 5.1.0. `check_new_password()` in `auth_service.py` is the one place the set-path rules live.**

**Why**
bcrypt 5 raises `ValueError` past 72 bytes where 4.x truncated (measured with passlib 1.9.5: on 4.0.1 an 80-byte password hashes and verifies; on 5.1.0 both raise). Accounts registered under bcrypt 4 with a longer password hold a hash of only their first 72 bytes and log in with the full password. The proposal refused long passwords at login too; that would have locked exactly those users out, so login truncates instead. Hashing must never raise either, because the closed-registration branch hashes the raw submitted password before validation, for timing equalisation. Refusing on set is the honest half: bytes past 72 were never checked.

**Declined:** refusing at login (the lockout above). Pre-hashing with SHA-256 (`bcrypt_sha256`) to lift the limit (a new stored-hash format and a migration path, for passwords longer than 72 bytes that the runtime now simply refuses). Staying on bcrypt 4.0.1 (no advisory, but Dependabot's bump of it would pass CI and ship the lockout).

**Related Docs**
- `AINDY/services/auth_service.py` (`MAX_PASSWORD_BYTES`, `check_new_password`); `tests/unit/test_password_bcrypt_72_bytes.py`; `changelog.d/1044-bcrypt-72-byte-limit.md`; DEC-146

### DEC-148
**Status:** `accepted` (2026-12-07 — `IDEM-13`, soak register row 9; the owner approved the flip after the soak readout)

**Decision — `AINDY_TOOL_IDEMPOTENCY_STRICT` defaults ON. Unset, empty or any value other than `0`/`false`/`no`/`off` takes the strict lock when the tool gate is engaged (`AINDY_TOOL_IDEMPOTENCY` on with an `EXACTLY_ONCE` tool and a `run_id`, or a durable run) on PostgreSQL; an explicit falsy value restores the base gate. Nothing else moves: the wait stays `AINDY_TOOL_IDEMPOTENCY_STRICT_WAIT_SECONDS` (default 60 s), SQLite still reports `unsupported` and behaves as before, `AT_MOST_ONCE` still forces the lock whatever the flag, and `AINDY_TOOL_IDEMPOTENCY` itself stays default off — this decision changes how a loser behaves where the gate is already on, never whether the gate is on.**

**Why**
The owner's rule (2026-11-29) was no flip without a real consumer exercising it. Claw ran strict on the app server from 2026-11-29, on runtime 2.43.0 (which carries the `IDEM-15` fix, #1017) from 2026-11-30 01:09Z. Readout 2026-12-07 03:18Z: 111 `success` ledger rows, every one a `claw.channel.send`; no `pending` row created after 2026-11-30 01:09Z (the only `pending` row is the known 11-29 pool-starvation probe); the gate counter `reserved=8` and nothing else — exactly the 8 rows created since the container's last start (2026-11-30 06:42Z, the config-reload restart that reset the counter), no `degraded*`. The contention half was measured on the same server before the window: live Telegram 3×3 delivered 3 messages with strict on and 9 with it off, and 25 concurrent sends of one key delivered once per key after #1017. With the default off, an `EXACTLY_ONCE` tool means "once unless two callers race", which is the measured failure this entry was filed for (5 concurrent sends → 5 messages).

**Stated limit of the evidence:** the window's live traffic was light (about one send a day) and contained no concurrent duplicates. The readout shows strict mode is harmless in steady state on a real consumer; it does not add live contention evidence beyond the probes above.

**Cost, stated:** a contending loser now WAITS for the winner (up to 60 s) where it used to run at once; an engaged tool call on PostgreSQL issues two more statements (`pg_try_advisory_lock`, `pg_advisory_unlock`) on a short-lived connection of its own, recorded in `tests/integration/test_work_budget.py` (`STRICT_LOCK_BUDGET`, shared with the syscall path).

**Declined:** turning `AINDY_TOOL_IDEMPOTENCY` (the base tool gate) on in the same change (no consumer soak has asked for it, and it engages the ledger for every `EXACTLY_ONCE` tool). Lowering or raising the 60 s wait (nothing measured says it is wrong). Removing the flag (the opt-out is the escape hatch if the wait shows up in someone's latency).

**Related Docs**
- `TECH_DEBT.md` `IDEM-13`, `IDEM-15`, `SUBSTRATE-WITNESS-1`; `docs/runtime/IDEMPOTENCY_CONTRACT.md` → *The same mode on the TOOL seam*; `docs/upgrades/SOAK_REGISTER.md` row 9; DEC-140, DEC-141

### DEC-149
**Status:** `accepted` (2026-12-10 — the owner approved fixing the bug: mark the run failed when a step fails)

**Decision — A registered `flow-graph` workflow or goal that ends with a failed step, or returns an error instead of a result, is a FAILED run. The invocation the runtime appends reads what `run_workflow`/`run_goal` returned and throws. A step declared `allow_failure` does not fail the run. A `script`-kind workflow is unchanged: it runs exactly as written.**

**Why**
nodus absorbs a step's `throw` and reports it only in the return value. The appended call discarded that value, so every failed `flow-graph` run was recorded as `success` with no error (reproduced on nodus 6.4.0 and 6.7.0). The agent path was never affected: it reads each step's own result.

**Stated consequence:** a caller passing `error_policy="retry"` now really retries a failed workflow, from its first step, so the steps that succeeded run again. The default policy does not retry. A run parked before the upgrade keeps the script it was started with, and so the old behaviour.

**Declined:** checking in the worker through a new host function (a run parked by one version and resumed by a worker on another would hit an undefined name). Using nodus builtins such as `type()` in the check (an author's top-level `let type = …` rebinds them and would fail a healthy run). Parsing a `script` for its own `run_workflow` call (the author may be handling the result).

**Related Docs**
- `AINDY/runtime/nodus_workflow_registry.py` (`_INVOCATION`); `tests/unit/test_flow_graph_step_failure.py`; `docs/runtime/NODUS_WORKFLOW_CONTRACT.md` §5; `TECH_DEBT.md` `FLOW-GRAPH-FAILURE-1`

### DEC-150
**Status:** `accepted` (2026-12-22 — the owner: "We'll switch it on in the next release")

**Decision — `AINDY_MEMORY_EXPAND_SIMILAR` defaults ON. The semantic half of memory expansion (`POST /memory/nodes/expand`, and recall with `expand_results: true`) returns similar nodes above the `AINDY_MEMORY_EXPAND_MIN_SIMILARITY` floor (0.75) without any setting. Only `0`, `false`, `no` or `off` turn it off. This is DEC-122's D2 second step.**

**Why**
DEC-122 shipped the switch off in 2.33.0, the release that took pgvector 0.5.1, and named this flip as its own decision in a later release (DEC-106's one-default-change-per-release rule). The evidence it named is in CI: `tests/integration/test_memory_expand_semantic.py` on PostgreSQL (switch off returns nothing and queries nothing; on, it returns the near node, the floor drops the far one, and another user's node is never returned) and `test_work_budget.py` (1 + n queries). An app soak could add nothing, because the app calls neither expansion path.

**Not settled:** whether 0.75 suits a given embedding model. The 2.33.0 handoff asked the app for real `similarity` values, and none came back. The floor stays configurable. The flip was later listed as "on hold" in session notes, but no decision or reason for a hold was ever recorded; this decision replaces that note.

**Related Docs**
- `AINDY/db/dao/memory_node_dao.py` (`expand_similar_enabled`); `tests/unit/test_memory_expand_similar_default.py`; `docs/design/MEM_EXPAND_SEMANTIC_DESIGN.md` §7; `TECH_DEBT.md` `MEM-EXPAND-DEAD-1`; DEC-122

### DEC-151
**Status:** `accepted` (2026-12-25 — the owner: "log it and build 1 and 2 as a patch")

**Decision — FR-72, asks 1 and 2. (1) The embedding sweep stops a run at the first call the provider's circuit breaker refuses; the next run's first call is the breaker's probe once its window has passed. A `429` whose code is `insufficient_quota` (no credits) is not retryable, in the OpenAI and DeepSeek clients and in the embedding service's own retry loop. (2) A call the breaker refuses is recorded as `external.call.rejected` (operational, under `external.call.*`), with no `error.external_call` event. A call that reached the provider and failed is still `external.call.failed` + `error.external_call`, audit class, as before. Ask 3 (an env switch to pause the sweep) is declined: with (1) an open circuit already costs one refused call a minute.**

**Why**
On the app's server (2.45.1) the OpenAI account ran out of credits on 2026-12-25 and the breaker opened. The sweep still tried 25 nodes a minute. Each refusal ran `perform_external_call`'s failure path, because the breaker sits inside its `operation`, and wrote two audit rows that retention never prunes: ~3,000 an hour, ~1M over the two-week outage. A refused call never left the process; recording it as a provider failure made an outage's length into permanent rows.

The app saw every one of its 1,478 errors in an hour as "Circuit 'openai' is open", with no `429`, though the breaker lets one probe through each minute. The probe did reach OpenAI: tenacity retried its `RateLimitError`, the failed probe had already reopened the breaker, so the retry was refused and the refusal replaced the real error. With no-credits not retryable, the probe now records the `429` itself.

**Remaining:** a probe that fails is a real failure and stays audit, about one pair every one to two minutes while the account is empty. Rows written before this release stay; retention never touches audit rows. Operational rows are pruned only when `AINDY_SYSEVENT_RETENTION` is `prune`.

**Related Docs**
- `AINDY/memory/embedding_jobs.py` (`process_pending_embeddings`); `AINDY/platform_layer/external_call_service.py` (`perform_external_call`); `AINDY/platform_layer/llm_client.py` (`is_circuit_refusal`, `is_quota_exhausted`); `tests/unit/test_fr72_circuit_open_sweep.py`; `TECH_DEBT.md` `FR-72`

### DEC-152
**Status:** `accepted` (2026-12-25 — the owner: "go with your classification")

**Decision — classify the 24 `AINDY.*` modules the app imports that `PUBLIC_API_CONTRACT.md` did not list. Public: `AINDY.agents.runtime_api`, `AINDY.platform_layer.connector_service`, `AINDY.platform_layer.email_channel`, `AINDY.platform_layer.provider_keys`, `AINDY.platform_layer.llm_client` (the four `platform_layer` ones added to `platform_layer.__all__`). Transitional: the other 19 — 12 imported from `apps/` and 7 from the app's `scripts/` and `alembic/`.**

**Why**
Measured 2026-12-25 against the app at `81c76c9`: its production code imported 24 modules on neither list, and nothing checked (`API-CONTRACT-UNENFORCED-1`). The five promoted were built for the app to call (the route-facing agent API; FR-1 connectors; FR-6 email; FR-59 provider keys; the LLM client the app wraps), so calling them internal was wrong. The rest are real dependencies the runtime does not want to promise; transitional records them as current exceptions, which is what they are. Classifying the tooling imports the same way keeps one rule: anything the app imports is on a list.

**Consequence:** a change to a public module's importable names is an API change and goes in the changelog. The guard that would stop a 25th undeclared import is still open (`API-CONTRACT-UNENFORCED-1`); it belongs in the app repo and is asked for in the next release's handoff.

**Related Docs**
- `docs/runtime/PUBLIC_API_CONTRACT.md`; `AINDY/platform_layer/__init__.py` (`__all__`, `PUBLIC_MODULES`); `tests/unit/test_platform_layer_boundary.py`; `TECH_DEBT.md` `API-CONTRACT-UNENFORCED-1`

### DEC-153
**Status:** `accepted` (2026-12-26 — the owner: "add the rule")

**Decision — `AGENT_WORKING_RULES.md` gains §8a: an agent at a boundary it cannot resolve stops and says so. It names the boundary and its options with a recommendation, leaves the disputed thing as it is while doing the rest of the task, corrects its own earlier mistakes openly, and records the answer where it binds.**

**Why**
`CODEX.md` had pointed agents to this doc for "how to behave at a boundary you cannot resolve" since #369 (2026-08-05), and no such section ever existed (found in #1170). The practice was already how work here is done; it was written down nowhere an agent is sent. Declined: a looser "ask when unsure", which leaves the agent to decide what counts as unsure. The rule lists the cases instead: unclear approval tier, two sources disagreeing, a finding outside the task, and the agent's own earlier error.

**Related Docs**
- `docs/governance/AGENT_WORKING_RULES.md` §8a; `CODEX.md`; `CLAUDE.md` (header companion line)

### DEC-154
**Status:** `accepted` (2026-12-27 — the owner: "yes do the cleanup PR now")

**Decision — the `TECH_DEBT.md` prefix registry in `CLAUDE.md` lists only items an agent must know before changing code: every P0–P2, and a P3 only when it is a trap (code that behaves differently from how it reads, or a change that would silently break something). A P3 that is doc drift or a test gap is filed in `TECH_DEBT.md` alone, with no `CLAUDE.md` line. Nine such lines filed during the 2026-12 docs pass were removed; their `TECH_DEBT.md` entries are unchanged.**

**Why**
`CLAUDE.md` is loaded into every session and has a 40 KB limit. The docs pass added a registry line for every finding, and the file reached about 39.6 KB, most of the growth being P3 doc-drift lines no agent needs before editing code. The owner asked why debt was being filed in `CLAUDE.md` at all, when `TECH_DEBT.md` is the record. Nothing required a line per item: `test_debt_registry_accuracy.py` checks only the lines that exist. Declined: dropping the registry entirely, because the P0–P2 lines and the trap lines are what stop an agent repeating a known mistake.

**Kept as traps:** WATCHER-FLOW-OWNERSHIP-1, UI-BOOT-MODE-UNWIRED-1, NODUS-MEMORY-IMMEDIATE-1, RUNTIME-ONLY-UVICORN-1, AGENT-STATUS-CENSUS-1, SCOPE-NAMING-1. **Removed:** MEMORY-INGEST-UNREACHABLE-1, REHYDRATION-GUARD-TESTS-1, SYSCALL-REF-SYNC-1, ERROR-SHAPE-DRIFT-1, DOCS-INDEX-SYNC-1, AUDIT-DEAD-IGNORE-1, PROFILE-STABILITY-DRIFT-1, MACOS-SANDBOX-CERT-1, HOSTILE-PROFILE-REQUIRES-1 (and SYSCALL-STATUS-ENUM-1 was never added).

**Related Docs**
- `CLAUDE.md` (Registry conventions; prefix registry); `TECH_DEBT.md`; `tests/unit/test_debt_registry_accuracy.py`

### DEC-155
**Status:** `accepted` (2026-12-27 — the owner: "skip the provider when no key is configured")

**Decision — A provider with no API key configured is never called. Each provider client (OpenAI, DeepSeek, Azure OpenAI, Anthropic) refuses with `LLMProviderNotConfiguredError` before touching its SDK client, unless a client was injected (tests, FR-59 per-user keys). The breaker wrapper refuses first, so a missing key neither reserves budget nor counts toward opening the circuit. The refusal is not retryable. The embedding provider makes no external call at all for it, and the embedding sweep stops on the first one. On any other path it is recorded like a breaker refusal (DEC-151): `external.call.rejected`, operational class, with no audit failure.**

**Why**
Every client built its SDK client with a placeholder key (`missing-openai-api-key` and so on) when none was set, because the SDK constructors require one. Calls then went over the network anyway and came back 401. Seen live on 2026-12-27 on a server with no `OPENAI_API_KEY`: each memory write's embedding request was sent three times before the breaker opened. An operator who leaves a key empty expects nothing to be sent to that provider.

**Declined:** removing the placeholder and constructing no SDK client when the key is empty. That changes when construction errors surface and touches every factory, while the guard at the call gives the same guarantee in one place per client. Also declined: making `generate_embedding` return a zero vector when unconfigured. That would store a meaningless embedding as if it were real; the node stays pending instead, as it does for any provider failure.

**Related Docs**
- `AINDY/platform_layer/llm_client.py` (`LLMProviderNotConfiguredError`, `client_is_configured`, `is_provider_unconfigured`); the four `*_client.py` (`is_configured`, `_require_configured`); `AINDY/memory/embedding_providers.py`, `embedding_service.py`, `embedding_jobs.py`; `AINDY/platform_layer/external_call_service.py`; `tests/unit/test_provider_unconfigured.py`; DEC-151

### DEC-156
**Status:** `accepted` (2026-12-27 — the owner: "/ready yes it should fail — Quota Backend — yes and make it opt in")

**Decision — (a) `/ready` fails with `syscall_registry` when fewer syscalls are registered than `SYSCALL_REGISTRY_MIN_COUNT`. (b) An opt-in fail-closed quota mode, `AINDY_QUOTA_FAIL_CLOSED` (default off). With it on and `REDIS_URL` set, an unreachable or unreadable quota Redis refuses admission with `QUOTA_BACKEND_UNAVAILABLE`, which the pipeline answers with HTTP 503, and `/ready` fails with `quota_backend`. Off, an outage falls back to per-process counting as before. With no `REDIS_URL`, per-process counting is the design and the switch changes nothing.**

**Why**
`DEGRADED_MODE_MATRIX.md` promised both and the runtime had neither (DEGRADED-MATRIX-UNMET-1). A runtime whose Phase 8 syscall registration stopped part-way answered `/ready` 200, and only `/health/deep` showed it. A quota-Redis outage silently let a tenant reach N x `MAX_CONCURRENT_PER_TENANT` across N API processes. The registry check had no reason to be optional: the check existed, and a broken boot should not take traffic. Refusing work during a quota outage changes what running deployments do, so it is opt-in.

**Declined:** answering the quota refusal with 429 like a tenant at its limit, because that tells the client to back off and retry against the same instance. Also declined: making fail-closed the default. Also declined: applying it with no `REDIS_URL` configured, where there is no shared counter to lose.

**Related Docs**
- `AINDY/platform_layer/health_service.py` (`get_readiness_report`); `AINDY/kernel/resource_manager.py` (`quota_fail_closed_enabled`, `QUOTA_BACKEND_UNAVAILABLE`); `AINDY/core/execution_pipeline/pipeline.py`; `AINDY/kernel/condition_codes.py` (`ReadinessBlockerCode`); `tests/unit/test_dec156_readiness_and_quota.py`; `docs/operations/DEGRADED_MODE_MATRIX.md`; `TECH_DEBT.md` `DEGRADED-MATRIX-UNMET-1`

### DEC-157
**Status:** `accepted` (2026-12-27 — the owner: "yes", to closing FR-15 and splitting out the distributed evidence)

**Decision — Close FR-15 as a defect: its fix (async scheduler dispatch) has been default-on in thread mode since 2026-09-01, and every live deployment runs thread mode. File the distributed half's missing production evidence as DISTRIBUTED-DISPATCH-EVIDENCE-1 (P2, deferred until a distributed deployment is planned), carrying the dev-host evidence (#751) and the sandbox-capable-worker prerequisite.**

**Why**
FR-15 stayed P0 for four months on the premise that production was distributed (`docker-compose.prod.yml` sets it). A read-only check of the app server on 2026-12-27 found the app's API in `EXECUTION_MODE=thread` with no worker container, Claw in thread mode, and `async_scheduler_dispatch_enabled()` returning True in the app. The remaining work, a production distributed run, waited on a deployment no one planned and on an unmade infrastructure decision, a sandbox-capable worker. A P0 that no running system has is not a P0. The entry's second remaining item, reconstruction-primary waits, had already been done (#558, #679, `core/resume_reconstruction.py`).

**Declined:** keeping FR-15 open as P0 until a production distributed run. That run needs a decision to give a worker container real sandbox capability, which is its own review. Also declined: deleting the distributed record. It moves, with its "do not recommend distributed mode until it has run" rule.

~~**Not settled:** the app's confirmation that its 177-second gap is gone on thread mode. Asked in the next app handoff.~~ *Settled 2026-12-28:* the app confirmed it in its #741. Every Genesis turn since thread mode finished within 10.7 s, against the 177 s gap.

**Related Docs**
- `TECH_DEBT.md` `FR-15`, `DISTRIBUTED-DISPATCH-EVIDENCE-1`; `AINDY/core/execution_dispatcher.py` (`async_scheduler_dispatch_enabled`); `AINDY/core/resume_reconstruction.py`; `docker-compose.yml` header; DEC-072

### DEC-158
**Status:** `accepted` (2026-12-27 — the owner: "go with your recs", after reviewing which events should survive a failed request)

**Decision — An event emitted during a request pipeline's handler, on the handler's own session, rides the handler's transaction: it lands with the handler's writes and rolls back with a failure. `emit_system_event` never commits or rolls back the request session itself. An event recording a fact already final outside that transaction is emitted `independent=True`: it is written and committed on its own session against the same database, and survives a failed request. Those events are `external.call.*` with its `error.external_call` companion, the five `auth.*` events and `platform.secret_key.rotated`.**

**Why**
`emit_system_event(db=<request session>)` committed the handler's pending writes mid-request, so a later failure could not roll them back (EVENT-COMMIT-SIDE-EFFECT-1, the planner's external call). On a failed emit it rolled the request session back, discarding the handler's pending writes. Classifying the in-request emits by what each records showed two kinds:
- **Events about the handler's own work** belong to its transaction.
- **Events recording a fact that has already happened** belong in their own transaction: the outbound call left the process, the auth services commit before they emit, and key rotation changes memory that no rollback can undo. If they rode the transaction, a failed request would erase the audit record of something that happened.

**Declined:**
- Routing everything through the handler's transaction: that loses the external and security facts above.
- Making every in-request event independent: an event about work that rolled back would then describe something that did not happen.
- Using the process-default `SessionLocal` for independent events: the caller's database, from `db.get_bind()`, is the one the fact belongs in.

**Related Docs**
- `AINDY/core/system_event_service.py` (`emit_system_event`, `_is_handler_session`, `_is_pipeline_session`, `_emit_on_own_session`); `AINDY/platform_layer/trace_context.py` (`is_handler_active`); `AINDY/core/execution_pipeline/pipeline.py`; `tests/unit/test_dec158_event_sessions.py`; `TECH_DEBT.md` `EVENT-COMMIT-SIDE-EFFECT-1`; DEC-060, DEC-062

### DEC-159
**Status:** `accepted` (2027-01-02 — chosen while building it; accepted by the owner the same day)

**Decision — `mcp-server` refuses to start on a bind other than loopback unless every call carries its own credential: `AINDY_MCP_SERVER_MULTI_TENANT=true` over SSE or HTTP, or `AINDY_MCP_OAUTH=on` over HTTP. The single configured identity is served over stdio or on loopback only. SSE now binds `127.0.0.1` by default, as HTTP does. This replaces DEC-127's last clause, which kept SSE's `0.0.0.0` default.**

**Why**
In single-identity mode the server acts as one configured user and asks the caller for nothing, which suits one operator on one machine. On a network bind, the port is then the only boundary. HTTP's `Host` check does not authenticate anyone, because the caller writes that header, so both transports get the rule. A host is a network bind unless it is one of the known loopback names, so a mistake refuses instead of exposing.

**Declined:** a warning in the log (not a control). Also declined: a switch that allows an unauthenticated network bind, for a server behind an operator's own authenticating proxy or in a container. Multi-tenant mode already covers both: the proxy or the client sends a platform key, which also limits the call to the key's scopes.

**Related Docs**
- `AINDY/platform_layer/mcp_server.py` (`_require_caller_authentication`); `AINDY/runtime_only.py` (`_MCP_DEFAULT_HOST`); `tests/unit/test_mcp_network_bind_auth.py`; `docs/runtime/MCP_INTEGRATION.md`; DEC-126, DEC-127, DEC-129

### DEC-160
**Status:** `accepted` (2027-01-02 — the owner: "yes", to adding the check to SSE before the next release)

**Decision — `mcp-server --transport sse` runs the `Host` and `Origin` check HTTP already had (DEC-127), on both of its endpoints. On loopback, only loopback names are accepted unless `AINDY_MCP_SERVER_ALLOWED_HOSTS` and `AINDY_MCP_SERVER_ALLOWED_ORIGINS` say otherwise. On a network bind it runs when `AINDY_MCP_SERVER_ALLOWED_HOSTS` is set, and its absence does not stop SSE from starting.**

**Why**
A loopback bind keeps other machines out, but not a web page in a browser on the same machine. The `Host` and `Origin` headers are what tell those requests apart. nodus-mcp's `run_sse_app()` takes no security settings, so the runtime wraps the app with the SDK's own check instead of writing a second one.

**Declined:** requiring `AINDY_MCP_SERVER_ALLOWED_HOSTS` for a network SSE bind, as HTTP does. DEC-159 already makes every call there carry a credential in a header, and requiring the list would stop working multi-tenant servers.

**Related Docs**
- `AINDY/platform_layer/mcp_server.py` (`_with_transport_security`, `http_security_settings`); `tests/unit/test_mcp_network_bind_auth.py`; `docs/runtime/MCP_INTEGRATION.md`; DEC-127, DEC-159

### DEC-161
**Status:** `accepted` (2027-01-02 — the owner: "yes i agree", to limiting scripts by the credential that started them, leaving sessions unlimited, and default on with an off switch)

**Decision — A Nodus script started with an API key or an MCP grant is held to that credential's scopes, by the map `POST /platform/syscall` and the MCP server already use. It covers `sys()`, the memory functions, `memory_context` and native events, and any script the script starts. The limit is set where the credential is resolved, carried to the worker beside the script, recorded on the flow run, background job or schedule it creates, and never read from flow state. A record is run under exactly the limit it holds, whoever wakes it. A signed-in session, the single configured MCP identity and trusted in-process callers carry no limit and are unchanged. On by default; `AINDY_SCRIPT_CALLER_LIMIT=0` turns it off.**

**Why**
A script calls the runtime from another process, so the scopes checked at the route have to travel with it. Each check uses the capability the syscall declares, not one inferred from its name. Flow state is the caller's to write, so a limit kept there could be replaced by the caller.

**Declined:**
- One fixed list for every script: it cannot tell one key from another, and every app syscall would need listing.
- Scripts declaring what they need: the script's author would write their own limit.
- Limiting sessions: a session is the account owner acting for themselves, and `POST /platform/syscall` already treats it so.
- Counting first and enforcing later.

**Consequences:** three nullable `caller_limit` columns (Alembic `0023`); NULL means not limited, so runs, jobs and schedules older than the column are unchanged. A key whose scripts use memory or events needs those scopes as well as `flow.execute`. An app syscall has no scope, so a script started with a key reaches one only with `platform.admin`. Watcher routes (`get_activity_caller`) set no limit: the caller supplies activity, not a script.

**Related Docs**
- `AINDY/auth/caller_limit.py`; `AINDY/services/auth_service.py` (`get_current_user`); `AINDY/core/execution_helper.py`; `AINDY/runtime/nodus_worker.py` (`_grant_under_caller_limit`); `AINDY/nodus/runtime/memory_bridge.py`; `tests/unit/test_script_caller_scopes.py`; `tests/unit/test_caller_limit_durable.py`; `docs/runtime/NODUS_DEVELOPER_GUIDE.md` §1.2; DEC-099, DEC-112, DEC-126, DEC-130

### DEC-162
**Status:** `accepted` (2027-01-02 — the owner agreed to both as the third part of DEC-161's work)

**Decision — (a) A script's `allowed_operations` are enforced in the worker. A memory function outside the list is refused, and `sys("sys.v1.memory.*")` is held to it: a read needs a read operation in the list, anything else a write operation. Syscalls outside memory are not affected, because the list does not name them. (b) In a simulation, `sys()` runs only a syscall declared `read_only` (DEC-128), and the memory write functions are refused. Both are fields of DEC-161's `CallerLimit`, so a script the first one starts is held to them too. `AINDY_SCRIPT_CALLER_LIMIT=0` turns off (a), never (b).**

**Why**
`allowed_operations` was checked by searching the script's text for function names, which is a courtesy to the author rather than a boundary, and it never covered `sys()`. Simulation replaced only `call_tool`. Compiled agent plans, the only thing simulated today, use nothing else, so no simulation has made a change this way.

**Declined:** refusing reads in a simulation, which would make a rehearsal less like the run and protects nothing. Also declined: removing the text search. It gives a clear 403 before anything runs.

**Related Docs**
- `AINDY/auth/caller_limit.py`; `AINDY/runtime/nodus_execution_service.py` (`execute_nodus_task_payload`); `AINDY/runtime/nodus_worker.py`; `AINDY/runtime/nodus_security.py`; `tests/unit/test_script_declared_limits.py`; `docs/runtime/MEMORY_BRIDGE_CONTRACT.md`; DEC-128, DEC-161
