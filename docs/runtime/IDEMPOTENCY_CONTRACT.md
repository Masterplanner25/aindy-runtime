---
title: "Idempotency Contract"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Idempotency Contract

> **Re-verified 2026-12-26.** These match the code: the strict-mode sections (FR-27,
> IDEM-13, DEC-141/148), the gate outcome labels, the `action_id` algorithm, the stale
> threshold, and the cleanup constants.
>
> **The sections written in May 2026 had drifted**, and are corrected inline:
> - **Layer 1:** every index name and condition was wrong.
> - **What engages the gate:** the guarantee comes from `SyscallEntry`, not
>   `ExecutionUnit.extra` (IDEM-10).
> - **Concurrent duplicates:** several passages still said they degrade unless the
>   *application* adds advisory locking. Strict mode is now the default.
> - **IDEM-6 and IDEM-7** were listed as open questions; both closed in June.
> - **Retry backoff:** the doc said every policy has `backoff_ms=0`.
> - **Stale figures:** the migration chain, schema version and test counts.

## Purpose and Scope

This document is the single canonical reference for how A.I.N.D.Y. prevents duplicate
execution of real-world side effects. It covers three enforcement layers, the
`EffectRecord` lifecycle, the `action_id` derivation contract, and the interaction with
the retry and execution contracts.

Scope: runtime-owned execution paths only. App-layer routes, Memory subsystem, and
MongoDB collections are excluded (see **What This Contract Does Not Cover**).

---

## Three Idempotency Layers

### Layer 1 — Database-Level Uniqueness Constraints

Partial unique indexes on runtime-owned tables prevent duplicate rows at the storage
layer regardless of application logic:

*Corrected 2026-12-26:* every index name and condition in this table was wrong. The real ones,
from the models and migration `0002`:

| Table | Index | Columns | Condition |
|---|---|---|---|
| `webhook_subscriptions` | `uq_webhook_subscriptions_event_url_active` | `(event_type, callback_url)` | `is_active = true` |
| `platform_api_keys` | `uq_platform_api_keys_user_name_active` | `(user_id, name)` | `is_active = true` |
| `platform_api_keys` | column `key_hash` `unique=True` | `key_hash` | all rows |
| `execution_units` | `uq_execution_units_source` | `(source_type, source_id)` | both NOT NULL |
| `dynamic_flows` | `uq_dynamic_flows_name` | `name` | all rows |
| `dynamic_nodes` | `uq_dynamic_nodes_name` | `name` | all rows |

These indexes are created by Alembic migration `0002_idempotency_constraints`. They are
the last line of defense: a runtime bug that bypasses application-level checks will still
fail at the DB constraint boundary.

### Layer 2 — Alembic Migration Idempotency

The Alembic migration chain uses a separate version table (`alembic_version_runtime`)
so runtime migrations never conflict with monolith migrations. Each migration script is
idempotent when run against an already-migrated database because `CREATE TABLE IF NOT
EXISTS` / `CREATE INDEX IF NOT EXISTS` guards are used throughout.

Migration chain at the time of writing: `0001` (empty baseline) → `0002` (idempotency
constraints) → `0003` (effect_records table) → `0004` (completed_at composite partial index for
TTL cleanup). *Since then:* the chain continues to `0022`. Effect-specific revisions include
`0011` (EffectRecord tenant/session attribution, MEB-3b). The head is
`RUNTIME_ALEMBIC_HEAD_REVISION` in `AINDY/db/alembic_head.py`.

### Layer 3 — Effect-Level Idempotency Gate (NF-5)

The gate in `SyscallDispatcher._dispatch()` prevents a handler from executing more than
once for the same logical operation on `EXACTLY_ONCE` syscalls. It sits between Step 2e
(deprecation check) and Step 3 (handler execution). See **EffectRecord Lifecycle** below.

---

## Required Invariants

1. **Every `EXACTLY_ONCE` syscall with a non-empty `execution_unit_id` must produce
   exactly one `EffectRecord` row before the handler executes.** The row is inserted with
   `status="pending"` by `_resolve_effect_record()` in `syscall_dispatcher.py` and
   committed immediately so it is durable across session close.

2. **A cache-hit response must return the stored `result_payload` without calling the
   handler.** When `_resolve_effect_record()` finds an existing row with
   `status="success"`, the dispatcher returns the cached envelope directly. The handler
   is not invoked.

3. **A handler exception must transition the `EffectRecord` to `status="failed"` and
   set `completed_at`.** `_complete_effect_record()` is called on all error exit paths
   (handler exception, non-dict return, stable schema mismatch). The session is committed
   before close.

4. **`AT_LEAST_ONCE` syscalls must not create any `EffectRecord` rows** (except under a
   durable continued run, DUR-2, which engages the gate for any syscall). *Corrected
   2026-12-26:* the gate does not read `eu.extra["retry_policy"]`. That lookup never matched the
   id a syscall carries (IDEM-10). The guarantee comes from the **`SyscallEntry`**
   (`entry.execution_guarantee`).

   The gate engages when all of these hold:
   - the entry declares `EXACTLY_ONCE` or `AT_MOST_ONCE`, or durable effects are active;
   - the caller named an execution unit, and its id is a usable scope (`_gate_scope_engaged`);
   - `AINDY_SYSCALL_IDEMPOTENCY` is on (the default), or durable effects are active, or the
     entry is `AT_MOST_ONCE`.

   Otherwise no gate session is opened.

5. **A syscall without an `execution_unit_id` must skip the gate entirely.** The
   dispatcher captures `_orig_eu_id = context.execution_unit_id or ""` before
   `_resolve_trace_context()` synthesizes a UUID. If `_orig_eu_id` is empty, no gate
   session is opened and no `EffectRecord` is created.

6. **Gate DB failures must not fail the syscall.** The EU lookup is wrapped in
   `try/except`; on failure the gate is skipped (`_guarantee = "AT_LEAST_ONCE"`) and a
   warning is logged. Only the `EffectRecord` write itself is a hard invariant.

7. **The `action_id` is the deduplication key and must be deterministic.** Given the
   same `(action_type, input_payload, scope)` tuple, `compute_action_id()` must always
   produce the same SHA-256 hex digest. See **action_id Contract** below.

8. **`EffectRecord.action_id` must be unique across all rows.** Enforced by the
   `uq_effect_records_action_id` unique index on the `effect_records` table (migration
   0003). A race between two concurrent retries attempting to insert the same `action_id`
   results in a unique-constraint violation — the losing insert is rolled back and the
   in-band recovery path in `_resolve_effect_record()` decides whether to return the
   cached result, reset a stale/failed row, or degrade to AT_LEAST_ONCE for a live
   concurrent call. See **Stale Pending Recovery** below. *Note 2026-12-26:* with strict mode
   on (the default since DEC-141, PostgreSQL), a concurrent caller never reaches this race. It
   waits on the advisory lock and replays. See **Strict at-most-once under contention**.
   `_resolve_effect_record` / `_complete_effect_record` are re-exports in `syscall_dispatcher.py`
   of `resolve_effect_record` / `complete_effect_record` in `AINDY/kernel/effect_ledger.py`.

---

## EffectRecord Lifecycle

```
                  [syscall dispatched, EXACTLY_ONCE, eu_id present]
                                      |
                         _resolve_effect_record()
                                      |
               +----------------------+----------------------+
               |                                             |
         record not found                          record found, status="success"
               |                                             |
       INSERT pending row                         RETURN cached result_payload
       (commit immediately)                       (handler NOT called)
               |
    handler executes
               |
     +----------+----------+
     |                     |
  success              exception / non-dict / schema-mismatch
     |                     |
  UPDATE status=success  UPDATE status=failed
  SET result_payload     SET completed_at=now()
  SET completed_at=now() (commit immediately)
  (commit immediately)
     |
  return success envelope
```

State transition table:

| From state | Trigger | To state | Side effect |
|---|---|---|---|
| _(absent)_ | first dispatch, cache miss | `pending` | `INSERT` committed |
| `pending` | handler returns dict | `success` | `result_payload` persisted, `completed_at` set |
| `pending` | handler raises | `failed` | `completed_at` set |
| `pending` | EXACTLY_ONCE handler returns non-dict | `failed` + `SyscallContractViolation` raised | `completed_at` set; exception propagates to caller |
| `pending` | AT_LEAST_ONCE handler returns non-dict | `failed` (error envelope returned) | `completed_at` not set; no EffectRecord interaction |
| `success` | subsequent dispatch | `success` | no write; cached payload returned |
| `failed` | subsequent dispatch (non-race) | handler runs; row updated in-place | `_complete_effect_record` sets `status`=success/failed, `completed_at`=now() |
| `failed` | concurrent-insert race recovery | `pending` (reset) | `status` reset, `completed_at` cleared, `created_at` refreshed; commit |
| `pending` (stale, > 15 min old) | concurrent-insert race recovery | `pending` (reset) | `created_at` refreshed, `completed_at` cleared; commit |
| `pending` (fresh, ≤ 15 min old) | concurrent-insert race — live call in flight | `pending` (unchanged) | gate degrades to AT_LEAST_ONCE for this call; warning logged. **`AT_MOST_ONCE` refuses instead** (the ledger returns `DEGRADED`, DEC-089) |
| `pending` | handler returns an `unknown` claim, or raises `EffectOutcomeUnknown` | `unknown` | outcome (units, detail) stored beside the data |
| `unknown` / `partial` | subsequent dispatch | unchanged | **HELD, never re-run** (DEC-085/086): the recorded outcome is returned (`outcome.held`, and for `unknown` `reconcile_required` + `failure_class: "unknown"`); `unknown` is never reaped by TTL (DEC-087) |
| `unknown` | operator `POST /platform/effects/{action_id}/resolve` | `success` or `failed` | `success`: the held wrapper is replaced by the recorded data, later calls replay it; `failed`: the slot is freed and a retry runs. Refused (409) for any other status. Audit event `effect.reconciled` in the same transaction (who, to what, the note) |

---

### Stale Pending Recovery

A `pending` row with `completed_at IS NULL` and `created_at` older than
`STALE_PENDING_THRESHOLD_SECONDS` (900 s = 15 min) is considered abandoned — the
handler was interrupted mid-execution and never called `_complete_effect_record`.

**How recovery works (in-band, at insert time):**

When `_resolve_effect_record()` attempts to `INSERT` a new pending row and receives an
`IntegrityError` on `uq_effect_records_action_id`, it:

1. Rolls back the failed insert (within the same session).
2. Re-queries the existing row by `action_id`.
3. Branches on the found row's state:
   - **`status="success"`** — the concurrent call already succeeded; return the cached
     `result_payload` (identical to the normal cache-hit path).
   - **`status="pending"` and `created_at >= now() - 900s`** — a live call is in
     flight. The gate degrades to `AT_LEAST_ONCE` for this invocation: return
     `(False, None)` and log a warning. *Corrected 2026-12-26:* this said strict at-most-once
     "requires application-layer advisory locking". The runtime does that locking itself:
     strict mode (FR-27) is on by default (DEC-141). This branch is reached only off
     PostgreSQL, with strict mode opted out, after a lock timeout, or after a winner's process
     crash.
   - **`status="pending"` and `created_at < now() - 900s`** — stale abandoned row.
     Reset in-place: `status="pending"`, `completed_at=NULL`,
     `created_at=now()`. Commit. The dispatcher takes ownership of the slot and
     the handler executes normally.
   - **`status="failed"`** — prior failure, not a live call. Reset in-place
     (same as stale pending). Consistent with the non-race retry-after-failure
     behavior: failed rows do not permanently block future attempts.

**Why in-band rather than a background sweeper:** recovery happens at the point of
contention, in the same transaction window, without any scheduler dependency.

**Threshold rationale:** 15 minutes is chosen to exceed the maximum expected handler
wall-clock time (including any downstream call timeouts) plus a safety margin.
The value lives in `AINDY/kernel/effect_ledger.py` as
`STALE_PENDING_THRESHOLD_SECONDS = 900` (*corrected 2026-12-26: it said `syscall_dispatcher.py`*).

---

## action_id Contract

`compute_action_id(action_type, input_payload, scope)` in `AINDY/core/execution_gate.py`:

```python
canonical = json.dumps(
    {"action_type": action_type, "input": input_payload, "scope": scope},
    sort_keys=True,
    separators=(",", ":"),
)
return hashlib.sha256(canonical.encode()).hexdigest()
```

Rules:

- **`action_type`** — the fully-qualified syscall name (e.g. `sys.v1.memory.write`).
- **`input_payload`** — the raw `payload` dict passed to `dispatch()`. Must be
  JSON-serialisable. Key order is normalised by `sort_keys=True`.
- **`scope`** — `str(context.execution_unit_id)` at the time of dispatch (the original
  EU id, before trace context synthesis). Two retries of the same EU id with the same
  payload produce the same `action_id`.
- **On the tool seam** (`execute_tool`), `action_type` is the tool name, `input_payload` is the
  tool's args, and `scope` is `tool_effect_scope(run_id, step_index)`: `"<run_id>#step:<N>"`
  when an agent backend names the plan step, otherwise `str(run_id)` (IDEM-14, DEC-076). A retry
  of one step replays; two steps with identical args are two effects. The algorithm is
  unchanged; only the tool seam's scope input narrowed.
- The digest is a 64-character lowercase hex string (SHA-256).
- **Do not change this algorithm.** Any change invalidates all existing `EffectRecord`
  rows in production.

### Reconstruction join (AUDIT-CORRELATION-1, DEC-052..055)

The `action_id` is the key that joins an effect to the dispatch that produced it. Since #719 the
`syscall.executed` event carries it (with `capability` and `guarantee`), and the tool path's
`capability.allowed` admission event carries it too:

```sql
-- effect → the dispatch that produced it
SELECT * FROM system_events
 WHERE type = 'syscall.executed' AND payload->>'action_id' = :action_id;

-- dispatch → its effect (hits uq_effect_records_action_id)
SELECT * FROM effect_records WHERE action_id = :payload_action_id;
```

Rules:

- `action_id` on the event is **`NULL` unless the idempotency gate engaged** — a reader can tell
  "no effect record exists" from "the key was dropped". `capability` and `guarantee` are always
  present.
- **This is a convention, not a constraint** (DEC-054). There is no FK in either direction: the
  ledger row commits in the gate's own session before the handler runs; the event is written
  after, on another session, under a swallowing `try`. Nothing about ordering or durability
  should be inferred from the join existing.
- **The join is time-bounded on both sides** (DEC-055): `syscall.executed` is `operational`
  retention (default 90 d, `AINDY_SYSEVENT_RETENTION_OPERATIONAL_DAYS`) and completed effect
  records are reaped by the TTL cleanup job. A deployment that wants the join for longer aligns
  the two windows; it does not reclass the event.
- `action_id` lookups on the event side are forensic, not hot — there is deliberately no GIN
  index on `payload`.

---

## Execution Guarantee Labels

| Label | Meaning | EffectRecord created? | Handler call on retry |
|---|---|---|---|
| `AT_LEAST_ONCE` | Default. Handler may be called multiple times. | No | Yes (always) |
| `EXACTLY_ONCE` | Handler must execute at most once per `(name, payload, eu_id)`. | Yes | No (cache hit) |
| `AT_MOST_ONCE` | Never more than once, and **never degrades** (DEC-089): always the strict lock, whatever the STRICT flags say; engages even with `AINDY_SYSCALL_IDEMPOTENCY` / `AINDY_TOOL_IDEMPOTENCY` off. Where `EXACTLY_ONCE` would degrade to at-least-once (a live concurrent call, a lock timeout, a failed gate) it **refuses** with `failure_class: "transient"`: nothing was dispatched, so a retry is safe. An `unknown` outcome is a legitimate end for it. | Yes | No (cache hit, or refused) |

`register_tool` validates the label like `register_syscall` (it accepted any string, so a typo meant
"no gate" silently). Under `EXACTLY_ONCE` an outcome that ends `unknown` is counted as
`aindy_effect_contract_shortfall_total{guarantee="EXACTLY_ONCE", seam}`: that label promised completion.

*Corrected 2026-12-26.* The label that engages the syscall gate is
`SyscallEntry.execution_guarantee` (`register_syscall(execution_guarantee=…)`). Eight runtime
syscalls declare `EXACTLY_ONCE`; see `SYSCALL_SYSTEM.md` §9. On the tool seam it is the tool's
own declared label.

`RetryPolicy.execution_guarantee` is a separate field, which `_resolve_policy_for_eu()`
serialises into `ExecutionUnit.extra["retry_policy"]`, and **nothing reads it**
(RETRY-EU-METADATA-1). `AGENT_HIGH_RISK` in `core/retry_policy.py` is the one policy that sets
it to `EXACTLY_ONCE`, and that has no effect on the gate.

`EXACTLY_ONCE` handlers must return a `dict`. A non-dict return is treated as a hard
contract violation: the `EffectRecord` is finalized as `"failed"` and
`SyscallContractViolation` is raised from `dispatch()`, propagating to the caller.
`AT_LEAST_ONCE` handlers that return a non-dict produce a normal error envelope; no
`SyscallContractViolation` is raised and no `EffectRecord` is created.

## Strict at-most-once under contention (FR-27)

**Default ON since 2026-11-29 (DEC-141); opt out with `AINDY_SYSCALL_IDEMPOTENCY_STRICT=0`. PostgreSQL only.**
(Default-off and opt-in from 2.12.0 until then; the app ran it on from 2026-09-30.)

The base gate is a replay cache for *sequential* duplicates. Under *concurrent* duplicates it
degrades every loser of the insert race to `AT_LEAST_ONCE` and runs the handler — a *pending*
row protects nothing until it is `success`, so N barrier-released callers of one `EXACTLY_ONCE`
action run the handler up to **N** times (measured; pinned at N with a handler slower than the
insert race). This is the gap MEB-1a's docstring named ("strict at-most-once needs advisory
locking").

Strict mode closes it with a session-scoped `pg_advisory_lock` keyed on the `action_id`, taken
on a **dedicated** connection (never `_gate_db`, which commits mid-gate; never the handler's
session — `#157`) and held across `reserve → handler → complete`. A loser **blocks** on the lock
until the winner finishes, then resolves the now-`success` row and **replays**. Result:
handler runs exactly once per `action_id` under any contention width.

- **Loser wait:** `AINDY_SYSCALL_IDEMPOTENCY_STRICT_WAIT_SECONDS` (default `300`, the syscall
  wall-clock ceiling). A loser that waits longer than this degrades honestly, counted
  `degraded_lock_timeout` — a *different* signal from contention: a handler is slower than the
  wait. Set it ≥ the slowest legitimate handler or that handler's losers degrade needlessly.
- **Winner handler failure:** leaves a `failed` row and releases the lock; the next caller
  reclaims and retries **once**, the rest replay — one retry, not N.
- **Winner process crash (not a guarantee):** leaves a `pending` row; Postgres drops the session
  lock on disconnect, and the next caller sees `pending`-young and degrades until
  `STALE_PENDING_THRESHOLD_SECONDS`. **Across-process-crash exactly-once is explicitly out of
  scope** (decided 2026-09-12) — stated here, not half-built.
- **Pool cost (DEC-140, `IDEM-15`):** a waiting loser holds **no** connection between attempts —
  it checks one out for each `pg_try_advisory_lock` and returns it before sleeping (backoff
  20 ms → 250 ms). Only a caller holding the lock keeps one, so lock connections scale with the
  effects in flight, not with the duplicates waiting. Before this, every waiter held one for its
  whole wait: past the pool's capacity a loser could not ask for the lock and ran anyway
  (measured: 32 concurrent callers → 14 runs for 8 keys on the default 10 + 20 pool). A caller's
  OWN session is still its own: a consumer that connects one session per concurrent call must
  size `DB_POOL_SIZE`/`DB_MAX_OVERFLOW` for that fan-in.
- **Lock failure:** a lock that cannot be taken at all (the pool exhausted elsewhere) is counted
  `degraded_gate_error` and the call runs without the ledger, on both the syscall and the tool
  path; `AT_MOST_ONCE` refuses instead (DEC-089).
- **Tool seam:** the same lock, behind `AINDY_TOOL_IDEMPOTENCY_STRICT` (`IDEM-13`, default ON since DEC-148, 60 s wait).
  *Corrected 2026-12-26:* the next line said "that flag is still default **off**", which
  contradicted the line above. It was written before DEC-148. The base tool gate
  `AINDY_TOOL_IDEMPOTENCY` is the one still off by default.
- **What the default costs:** a contending loser waits for the winner instead of running at once,
  and every engaged dispatch issues `pg_try_advisory_lock` + `pg_advisory_unlock` (two statements,
  on a short-lived connection) — pinned in `tests/integration/test_work_budget.py`.

### Gate outcome labels after FR-27 (`aindy_effect_gate_outcomes_total{outcome}`)

| label | meaning | expected under healthy strict-mode contention |
|---|---|---|
| `reserved` | won the insert, ran the handler | 1 per distinct `action_id` |
| `replayed` | resolved an already-terminal row (cached success, or post-lock) | N−1 |
| `degraded` | lock **not attempted** — non-PG, or strict mode off | 0 on PG with strict on |
| `degraded_lock_timeout` | waited the full wait, gave up, ran anyway | 0 unless a handler exceeds the wait |
| `degraded_gate_error` | the gate machinery itself failed | 0 |
| `reclaimed` | took over a `failed`/stale row | 0 unless a winner failed |
| `unknown_held` / `partial_held` | a replay found an ambiguous effect and returned it instead of re-running (DEC-085/086) | rare |
| `refused_at_most_once` | an `AT_MOST_ONCE` call refused where `EXACTLY_ONCE` would have degraded (DEC-089) | 0 unless contention outlasts the lock wait, or the gate fails |
| `tenant_mismatch` | an existing slot was recorded for another tenant, so it was refused: no replay, no reclaim (DEC-118). The caller then runs without the gate, or refuses under `AT_MOST_ONCE`, so `degraded_gate_error` or `refused_at_most_once` moves too | **0, always.** Anything else is a scoping bug: investigate |

A non-zero `degraded` on PostgreSQL with strict mode on now means **misconfiguration**, not
contention — the operator signal inverts in a useful direction.

Design + measured prototype: `docs/design/FR27_ADVISORY_LOCK_DESIGN.md`.

### The same mode on the TOOL seam — `AINDY_TOOL_IDEMPOTENCY_STRICT` (IDEM-13)

**Default ON (DEC-148, 2026-12-07); `AINDY_TOOL_IDEMPOTENCY_STRICT=0` opts out. PostgreSQL only.** Everything above describes the SYSCALL path. The tool
path (`execute_tool` → `resolve_effect_record`) reaches the same ledger and had none of it until
2026-09-23: `FR-27` wired the lock into `syscall_dispatcher` alone. That mattered because the tool
path is where a consumer's real effects are declared — a tool registered `EXACTLY_ONCE`, called
inside an agent run.

**What was measured before building it** (a live Telegram channel, `SUBSTRATE-WITNESS-1`): five
concurrent sends of ONE `message_key` delivered **five messages** against one ledger row, with
`degraded` counted five times. Reproduced deterministically at 8-way contention in
`tests/integration/test_soak_idempotency_strict_tool_idem13.py`: **8 of 8 callers ran the tool.**
Not "sometimes twice" — every concurrent caller executes, because a `pending` row is not a claim.

With strict on (the default) the tool path takes the same `acquire_effect_lock` on the
same dedicated connection, across `reserve → tool → complete`, and the same 8-way contention runs
the tool **once** with 7 replays and `degraded 0`.

- **Loser wait:** `AINDY_TOOL_IDEMPOTENCY_STRICT_WAIT_SECONDS`, default **60** — deliberately
  lower than the syscall path's 300. A tool call is one external effect with its own timeouts, and
  a caller blocked behind a wedged winner is worse here than an extra delivery. A timeout degrades
  and is counted `degraded_lock_timeout`, exactly as above.
- **Release:** on every exit — success, tool exception, and the replay early-return (which returns
  before the `finally`, so it releases for itself). A lock held past an exit would wedge every
  later caller of that `action_id`.
- **Everything else is inherited:** non-PostgreSQL is `unsupported` and behaves exactly as before;
  a lock failure degrades and is logged, never blocks the tool; across-process-crash exactly-once
  remains out of scope.
- **The gate must already be engaged.** Strict mode changes how a loser behaves; it does not
  enable the gate. `AINDY_TOOL_IDEMPOTENCY=1` (or a durable run) plus a tool declared
  `EXACTLY_ONCE` plus a `run_id` are still what turn the boundary on.

Registry: `TECH_DEBT.md` `IDEM-13`. **Default ON since DEC-148 (2026-12-07).** It shipped off on
2026-09-23 and flipped after a real consumer ran it: Claw on the app server, strict on, a week of
live sends with no `pending` row left behind and no `degraded*` (soak register row 9). Set
`AINDY_TOOL_IDEMPOTENCY_STRICT=0` to restore the base gate, where a concurrent loser runs the tool.

---

---

## Interaction with the Execution Contract

The Execution Contract (`EXECUTION_CONTRACT.md`) requires every execution to produce a
durable `ExecutionUnit` record before work begins. The idempotency gate depends on this:

- *Corrected 2026-12-26:* the gate does **not** read the `ExecutionUnit` row (IDEM-10). It
  needs the caller's `execution_unit_id` only as the **scope** hashed into the `action_id`, and
  that id must pass `_gate_scope_engaged`. The guarantee comes from the `SyscallEntry`.
- The `EffectRecord.execution_id` FK references `execution_units.id` with
  `ON DELETE SET NULL`, so EU deletion does not cascade to `EffectRecord` rows.

The gate adds a Step 2f between Step 2e (deprecation check) and Step 3 (handler
execution) in `SyscallDispatcher._dispatch()`. It does not alter the observable
execution contract shape: the response envelope format, trace propagation, quota
enforcement, and observability events are unchanged.

---

## Interaction with Retry Semantics

The retry contract (`RETRY_POLICY.md`) defines when a failed operation is retried and
how many times. The idempotency contract defines what happens when a retry reaches the
syscall dispatcher.

Interaction rules:

- `is_retryable_error(error)` in `AINDY/core/retry_policy.py` gates whether a retry is
  scheduled. Non-transient errors (permission denied, 404, 401, 403, invalid, blocked by
  policy) are not retried. This check runs in the Nodus agent step loop
  (`nodus_adapter.py`) and the flow node retry loop (`runner_steps.py`).
- When a retry IS scheduled and the syscall is `EXACTLY_ONCE`, the gate will find the
  existing `EffectRecord`. If the prior attempt succeeded, the cached result is returned
  without re-executing. If the prior attempt failed, a new execution attempt is allowed.
- `AGENT_HIGH_RISK` sets both `max_attempts=1` (no retry) and
  `execution_guarantee="EXACTLY_ONCE"`. In practice this means EXACTLY_ONCE syscalls
  under `AGENT_HIGH_RISK` are both not retried AND protected against concurrent
  duplicate execution.
- *Corrected 2026-12-26:* this said `backoff_ms=0` in all policy constants. Four declare
  200–500 ms, but no retry loop applies it (RETRY-BACKOFF-1), so retries are still immediate.
  The idempotency gate itself adds no delay, except that a strict-mode loser waits for the
  winner.

---

## What This Contract Does Not Cover

- **App-layer routes** (`apps/*/routes/`) — domain POST endpoints that call service
  methods directly are not gated by the `EffectRecord` mechanism unless they go through
  `SyscallDispatcher.dispatch()`.
- **Memory subsystem** (`memory_nodes`, `memory_links`) — content-addressed write
  semantics require a separate audit. *Note 2026-12-26:* the memory **syscalls** are covered.
  `sys.v1.memory.write` and `sys.v1.memory.link` declare `EXACTLY_ONCE`, and `memory.write`
  has an undo compensator. Nodus guest memory writes are gated only under
  `AINDY_MEMORY_IDEMPOTENCY` or a durable re-drive. What is out of scope is direct DAO writes.
- **MongoDB collections** — unstructured; excluded from the idempotency audit.
- **Nodus scheduled jobs** (`nodus_scheduled_jobs`) — DB-level uniqueness on job name
  not confirmed; separate audit required.
- ~~**Race conditions between concurrent HTTP requests**~~ — *corrected 2026-12-26: now
  covered.* Strict mode (FR-27, default ON since DEC-141, PostgreSQL) holds an advisory lock
  across `reserve → handler → complete`, so a concurrent duplicate waits and replays. What
  remains out of scope is listed under strict mode: a lock-wait timeout, a non-PostgreSQL
  backend, a strict opt-out, and exactly-once across a winner's process crash.
- **EffectRecord retention policy** — TTL cleanup is implemented but operates on
  finalized rows only. See **Retention and Cleanup** below.

---

## Retention and Cleanup

`effect_records` grows unboundedly without a deletion policy. A scheduled job handles
TTL cleanup automatically.

### Cleanup job

`_cleanup_expired_effect_records()` in `AINDY/platform_layer/scheduler_service.py` runs
every `EFFECT_RECORD_CLEANUP_INTERVAL_HOURS = 24` hours. It deletes finalized rows
(status ≠ `pending`, `completed_at IS NOT NULL`) older than
`EFFECT_RECORD_TTL_DAYS = 90` days in batches of up to
`EFFECT_RECORD_DELETE_BATCH_SIZE = 10_000` rows per commit, looping until fewer than
one full batch remains.

### Invariants

- **Pending rows are never deleted**, regardless of age. A pending row may still have
  a live handler running; deleting it would cause a spurious re-execution on the next
  retry.
- **Stale pending warning** — rows with `status = 'pending'` and `created_at` older
  than 1 hour trigger a `logger.warning` at each cleanup run. These rows indicate stuck
  or abandoned handlers and should be investigated manually.
- **Batched commits** — each batch is committed before the next is fetched, so a crash
  mid-run leaves partial progress rather than rolling back the entire job.

### Supporting index (migration 0004)

`ix_effect_records_completed_at_status` is a composite partial index on
`(completed_at, status) WHERE completed_at IS NOT NULL`, created by
`alembic/versions/0004_effect_records_completed_at_index.py`. This index makes the
cleanup query's filter selective at production volume without touching the hot
`action_id` lookup path.

### Observability

At the start of each run the job logs a scan line:

```
[effect_record_cleanup] scan: total=<N> pending=<P> eligible=<E>
```

At the end:

```
[effect_record_cleanup] done: deleted=<D> elapsed_ms=<T>
```

Row-count monitoring must be set up manually — there is no automated alert. Add a
dashboard panel or startup log line that surfaces the total row count so unbounded
growth is detected without polling. (tracked in TECH_DEBT.md as IDEM-9, now closed)

---

## Enforcement and Verification

The idempotency contract is verified at three levels:

### Unit tests (`tests/unit/test_idempotency_gate.py`)

Twelve tests at the time of writing (18 on 2026-12-26), marked `runtime_only`, cover: gate skipped for AT_LEAST_ONCE; cache hit
short-circuit; handler called on miss; EffectRecord updated to failed on exception; gate
skipped when no EU id; deterministic action_id; EXACTLY_ONCE non-dict raises
`SyscallContractViolation`; AT_LEAST_ONCE non-dict returns error envelope; stale-pending
in-band recovery; concurrent live-pending degrades to AT_LEAST_ONCE; concurrent-success
race returns cached payload; failed-record race recovery. All use mocked sessions — no
live DB required.

### Integration tests (`tests/integration/test_schema_contract.py`)

- `test_alembic_version_runtime_at_head` — asserts `alembic_version_runtime` is at head. *(Corrected 2026-12-26: it reads the head dynamically; it does not pin `0004`.)*
- `test_effect_records_table_exists` — asserts the table is present in the schema.
- `test_effect_records_action_id_unique_index_exists` — asserts the unique index exists.

### Integration tests (`tests/integration/test_idempotency_gate_e2e.py`)

- `test_in_band_stale_pending_recovery_e2e` — commits a stale pending row, simulates
  the TOCTOU concurrent-insert race against a real Postgres instance, and asserts the
  row is reset in-place (`created_at` refreshed, `completed_at` cleared).

### Unit tests (`tests/unit/test_effect_record_cleanup.py`)

Six tests (no live DB required) cover: zero-eligible no-op; finalized rows deleted;
batch loop iterates until partial batch; single full batch drives a second iteration;
stale-pending warning logged; exception caught without propagating.

### Integration tests (`tests/integration/test_effect_record_cleanup_e2e.py`)

- `test_effect_record_cleanup_deletes_expired_rows` — inserts an expired success row, a
  pending row, and a recent success row against real Postgres; calls
  `_cleanup_expired_effect_records()`; asserts the expired row is deleted and the other
  two survive.

### Schema drift check (`scripts/check_schema_version.py`)

Hashes all files in `AINDY/db/models/` plus `AINDY/memory/memory_persistence.py` and
compares against `scripts/schema_version_baseline.json`. Fails CI if models change
without a `SCHEMA_CONTRACT_VERSION` bump in `AINDY/db/schema_contract.py`.

### Schema version (`AINDY/db/schema_contract.py`)

`SCHEMA_CONTRACT_VERSION` was `"2026-05-24.1"` when the
`ix_effect_records_completed_at_status` partial index was added to `effect_record.py`. *It is
`"2026-11-09"` on 2026-12-26.* Read the constant; do not copy it.

### Live Postgres verification (Phase 1 — 2026-05-24)

Verified against a real Postgres instance (pgvector/pg15, tmpfs):

- Migration chain 0001 → 0002 → 0003 applied cleanly from a blank database.
- `effect_records` schema matches the ORM model: 11 columns at the time (13 on 2026-12-26, after `tenant_id`/`session_id`), correct types, FK with
  `ON DELETE SET NULL`, `gen_random_uuid()` server default, both indexes present.
- Alembic version table at revision `0003`.
- Integration tier: 35 passed, 9 skipped.
- E2E gate scenarios against live DB: 5/5 passed (EXACTLY_ONCE double-dispatch,
  AT_LEAST_ONCE no-record, handler failure, absent EU id, is_retryable_error wiring).

---

## Open Operational Questions

*Corrected 2026-12-26:* both questions below were listed as open. Both **closed in June 2026**.

1. ~~**IDEM-6**~~ — CLOSED 2026-06-05. The blank-database bootstrap takes a PostgreSQL session
   advisory lock and re-inspects after acquiring it, so a second instance cold-starting at the
   same time waits instead of racing `CREATE TABLE`. See `schema_contract.reconcile_runtime_schema`
   and `SCHEMA_LIFECYCLE.md`.

2. ~~**IDEM-7**~~ — CLOSED 2026-06-04. `/health/deep` reports
   `syscall_registry: {status, count, minimum_expected}` against `SYSCALL_REGISTRY_MIN_COUNT`
   (`health_router._check_syscall_registry_status`). Separately, startup verifies the required
   syscalls are registered (`_verify_required_syscalls_registered`, fatal in production), and
   `/ready` stays 503 until startup completes (INV-STARTUP-001).
