---
title: "Soak Register — flags waiting on evidence from the app's stack"
api_version: "1.0"
last_verified: "2026-12-07"
status: current
owner: "platform-team"
---

# Soak register — flags waiting on evidence from the app's stack

**Why this file exists.** Nine `TECH_DEBT.md` entries end in *"soak, then flip"*. Every one of
them is finished code behind a default-off flag, and every one has been "waiting on soak" for
weeks without a definition of what a soak IS: which flag, on what, for how long, watching what,
and what result flips the default. `SUBSTRATE-WITNESS-1` records the cost — the flag backlog is
not blocked on courage or build effort; it is blocked on nobody having asked precisely. This
file is the precise ask. The app reports against it in its `RUNTIME_<version>_UPGRADE.md`; the
runtime flips a default in the release after the evidence lands, and the row moves to *flipped*.

**Rules of the register**

- **One flag at a time**, in the order below (blast radius ascending). A second flag goes on
  only after the first has its evidence. Two flags on at once and a regression cannot be
  attributed.
- **A soak is a stretch of ORDINARY traffic**, not a demo: the `MasterPlan` page, the daily
  Infinity jobs, whatever agents run anyway. Minimum: **7 days or 200 agent runs**, whichever
  comes second. The "what to watch" column is read at the start (baseline) and the end.
- **Evidence is a number or a row, never a sentence.** "Nothing broke" is the *absence* half;
  every row also names a *presence* signal — something that must have HAPPENED for the flag to
  have been exercised at all (variant 9: green because nothing was caught).
- **What counts as a failure** is per row. A failure does not close the ask; it is the best
  possible outcome of a soak and is filed as an FR with the row's signals attached.
- **Where to report:** the app's `RUNTIME_<version>_UPGRADE.md`, a subsection per flag, quoting
  the presence signal and the absence signal with dates. The runtime copies the result here.

---

## The order, and each row

### 1. `AINDY_MEMORY_RECALL_OWN_SESSION` — `DB-NODUS-BUDGET-1` — **status: default ON (DEC-106); the row is closed**

| | |
|---|---|
| What it changes | memory recall opens its OWN session instead of riding the caller's; the caller's transaction is never held across the recall's reads (the `RT-MEMTXN-LEAK-1` family) |
| Already on your stack? | `docker-compose.prod.yml:148` wires it from your `.env` — **confirm the value you run** |
| Presence signal | recall still returns rows (your agents' `memory.recall` steps succeed) while `SELECT count(*) FROM pg_stat_activity WHERE state = 'idle in transaction'` sampled during a recall-heavy run stays at your baseline — the flag's whole effect is that the CALLER's transaction is no longer held open across the recall |
| Absence signal | `aindy_memory_recall_failures_total` (FR-49, from the release after 2.24.0) reads **0** for every `stage` across the window; `aindy_db_pool_exhaustion_events_total` does not move; `aindy_db_pool_checkedout` / `aindy_db_pool_overflow` flat at baseline. (Before the counter: no `[MemoryOrchestrator] recall failed` in the api log, which covers the pipeline's recalls too, but a container recreate loses it.) |
| Failure looks like | recall returning stale rows the caller had just written and not committed (the entry's one behaviour change: uncommitted writes are no longer visible to recall) |
| Flips | the default in the next runtime release after 7 days / 200 runs with both signals |

### 2. `AINDY_SYSCALL_IDEMPOTENCY_STRICT=1` — `FR-27` (the strict half of `IDEM-11`) — **status: FLIPPED — default ON from the next release (DEC-141, 2026-11-29)**

| | |
|---|---|
| What it changes | `EXACTLY_ONCE` syscalls under contention wait on a session-level advisory lock (default 300 s ceiling) instead of the second caller re-executing behind a `pending` row |
| Presence signal | `aindy_effect_gate_outcomes_total` — **read every label**: `reserved` must grow (the gate engaged), and `replayed` or `reclaimed` must be non-zero at least once (a duplicate was actually refused). Zero across `replayed`/`reclaimed` after 200 runs means your traffic never contended and the soak proved nothing — say so |
| Absence signal | `degraded` stays at baseline (a `degraded` outcome is the gate giving up); p95 of your enveloped-route latency unchanged (the lock wait is the cost) |
| Failure looks like | a request stuck for 300 s (the lock ceiling) — the trace shows the syscall waiting; file it with the two `action_id`s |
| Flips | default on in the next release after the presence signal shows a refused duplicate |
| ★ CORRECTION (2026-09-23) — Claw canNOT exercise this row | measured: Claw's effects go through `execute_tool` → the TOOL gate, and this flag is read in `syscall_dispatcher` only. The tool path has no strict mode at all (`IDEM-13`), so no amount of Claw traffic moves this row. Its real traffic DOES exercise the tool gate: 10 sequential retries replayed with nothing sent; 5 concurrent sends of one key delivered 5 messages (`degraded` ×5). This row still needs a SYSCALL consumer |
| ★ RECORDED LATE (2026-11-29) — the app's readout | on since 2026-09-30T15:39Z; the app declared the row complete on 2026-10-07 (its `RUNTIME_2_24_0_UPGRADE.md` §9.3): its probe ran 8-way bursts of an `EXACTLY_ONCE` syscall — strict off 8 runs per burst, `degraded` 35; strict on **1 run per burst, `replayed` 35**; 109 ledger rows in the window, all `success`, no `degraded*` in 7 days of live traffic. This file never recorded it. **Not flipped:** `IDEM-15` (found 2026-11-29 on the tool path, same `acquire_effect_lock`) says strict degrades once concurrency exhausts the pool, and the app's bursts stayed at 8. Measure this path above the pool size before the default moves |
| ★ FLIPPED (2026-11-29, DEC-141) | `IDEM-15` fixed (#1017, DEC-140) and measured on the app server: 32, 40 and 60 concurrent syscall callers ran once per key in under a second on the default 10 + 20 pool. The default is ON from the next release; `AINDY_SYSCALL_IDEMPOTENCY_STRICT=0` opts out. The app already runs it on, so its config needs no change |
| ★ If Claw is the traffic | only a NON-WebChat channel reaches the effect seam — WebChat streams and bypasses `deliver()` entirely (measured 2026-09-22, 0 ledger rows from 4 live turns; `SUBSTRATE-WITNESS-1`). And a live Claw's `/metrics` is nodus-observability's registry, not the runtime's, so `aindy_effect_gate_outcomes_total` cannot be read from outside the process: read the `effect_records` rows (durable, survives a restart) or expose the runtime registry first |

### 3. `AINDY_DELEGATION_PRIVATE_MEMORY=1` — `RTR-4` — **status: never on anywhere**

| | |
|---|---|
| What it changes | a delegated (child) agent run's memory writes are stamped `owner_run_id`; the parent's recall excludes them (private to the delegation) |
| Presence signal | `SELECT count(*) FROM memory_nodes WHERE owner_run_id IS NOT NULL` goes from 0 to > 0 during the window — if it stays 0 your workload never delegated and the row is unexercised |
| Absence signal | your delegating agents' completion hooks still `loop_enforced: true`; no `[MemoryNodeDAO]` warnings |
| Failure looks like | a parent run that used to read a child's finding and now cannot (a `score.computed` that regressed on a delegating run) — that is the entry's intended change and may be the wrong default for you; report it either way |
| Flips | default on after the presence signal, unless the failure row is reported — then the default stays off and the entry records why |

### 4. `AINDY_DURABLE_CONTINUATION=1` (then `AINDY_DURABLE_CONTINUATION_ALL=1`) — `DUR-1..4` / `ECOGAP-1` phase 3 — **status: never on anywhere**

| | |
|---|---|
| What it changes | a run whose process died mid-flight is re-claimed and driven FORWARD from its last recorded step on the next boot, instead of staying `executing` forever (`_ALL` drops the per-flow "continuation-safe" declaration, because runtime-mediated effects are at-most-once) |
| Presence signal | one real crash. Do not manufacture it in production; take it when it happens (a deploy restart mid-run counts). The api log shows `[AgentContinuation] crash-continued N agent run(s)` and the run's `agent_steps` show `replayed`-free rows before the cut and fresh rows after; the run reaches `completed` |
| Absence signal | `SELECT count(*) FROM agent_runs WHERE status='executing' AND started_at < now() - interval '1 hour'` reads 0 after each restart in the window (before the flag: every restart strands some) |
| Failure looks like | a continued run that repeated an external effect (a duplicate email, a doubled row) — the exact thing `SUBSTRATE-WITNESS-1` says nothing can witness today; if you see one, it is the most valuable report in this file |
| Flips | `AINDY_DURABLE_CONTINUATION` default on after one witnessed continuation; `_ALL` a release later |

### 5. `AINDY_PLANNER_MEMORY_INJECTION=1` → `AINDY_ASYNC_JOB_LOOP_CLOSURE=1` → `AINDY_NEXT_ACTION_ACTING=1` — `INFINITY-RUNTIME-1` — **status: never on anywhere; one at a time, in this order**

| | |
|---|---|
| What each changes | (a) the planner's prompt gains a memory block; (b) async jobs join the Infinity loop (emit the loop's events); (c) a `NextAction` from a completion hook can start ONE bounded follow-up run (`AINDY_NEXT_ACTION_MAX_CHAIN`, default 3) |
| Presence signal | (a) `recall.used` system events with `payload->>'operation_type' = 'agent_planning'` (the planner records the node ids it injected) — 0 rows means no plan was ever fed memory; (b) `score.computed` system events for async jobs (`emit_execution_score`, `source='agent'`) appearing for job ids that never had one before; (c) an `agent_runs` row whose `parent_run_id` is set, created by `next_action_dispatch` (its chain depth ≤ `AINDY_NEXT_ACTION_MAX_CHAIN`, default 3) |
| Absence signal | (a) plan quality by your own score — the entry's stated risk is plans shifting silently; (b) async job failure rate unchanged; (c) no chain deeper than the cap — walk `parent_run_id` from any run created in the window |
| Failure looks like | (a) a plan that cites memory it should not see (tenant leak — report immediately); (c) a run chain that does not stop, or a follow-up run dispatched from a run that was not approved |
| Flips | each flag's default a release after its own presence signal; (c) never flips before (b) |

### 6. `AINDY_FLOW_FAN_OUT=1` — `FLOW-PARALLEL-1` phase 4 — **status: FLIPPED 2026-10-04 on the runtime's own soak (DEC-097)**

The gate below was never meetable (no flow declares a group), so the default flipped on
`tests/integration/test_flow_fan_out_soak.py` instead. The signals still apply to the first app flow
that declares one: report it.

| | |
|---|---|
| What it changes | edges declared in a `FanOutEdgeGroup(join=all\|any\|quorum)` run concurrently (bounded by `AINDY_FLOW_FAN_OUT_MAX_WIDTH`) instead of in declaration order |
| Presence signal | a flow of yours that DECLARES a group. If none of your flows fans out today, the honest report is "no declaring flow" and this row waits — do not declare one for the soak's sake |
| Absence signal | the group's `partial` outcome never appears without a failed branch behind it; `flow_runs.state` for the group carries every branch's result |
| Flips | the default on the evidence of one real declaring flow completing under the flag |

### 7. Not flags — two questions the entries are waiting on

- **`RETRY-CONTEXT-1` (carry half):** is there a tool of yours that would do better on attempt 2
  if it knew WHY attempt 1 failed? Name it. The runtime will not build the carry without a
  consumer, and it will never fold the failure into `args` (that un-dedups the retry).
- ~~**`AUTHORITY-NEGOTIATION-1` phase 3**~~ — answered by the app's 09-23 `nodus_vm` re-run;
  `AINDY_AUTHORITY_NEGOTIATION` defaults ON since 2026-09-26 (DEC-081).

**Already default-on, not a soak ask:** `AINDY_CHILD_CONTEXT_CLAMP` (`AUTHORITY-VALUE-1`, flipped
with the caller fix), `AINDY_NODUS_WARM_POOL` (`NODUS-WARMPOOL-1`), `AINDY_SYSCALL_IDEMPOTENCY`
(`IDEM-11`, 2.5.0), `AINDY_AUTHORITY_NEGOTIATION` (`AUTHORITY-NEGOTIATION-1`, 2026-09-26). If any of these is set to `0` on your stack, that is worth knowing too.

### 8. `AINDY_VERIFY_FAILED_AUTO_UNDO=1` — `UNDO-COMPENSATORS-1` (DEC-110) — **status: never on anywhere; read the reports first**

Listed last because it deletes data. Unlike the rows above, the first half of this soak needs no flag:
from the release that carries #891, the Verifier reports what it could reverse with the flag off.

| | |
|---|---|
| What it changes | when a run fails post-condition verification, the Verifier reverses the effects it reports, which hard-deletes the memory nodes the run wrote. Off, it changes nothing and `sys.v1.agent.undo` does the same on request |
| Presence signal | a `VERIFY_FAILED` agent event whose payload has a non-empty `reversible`. Only a plan step that declares `expects` can fail verification, so if no plan of yours declares one, the honest report is "no declaring plan" and this row waits. Do not declare one for the soak's sake |
| Absence signal | for each reported run, a person reads the listed effects and confirms they would have wanted those nodes deleted. Any node they would have kept is the failure. Evidence is the run ids and that count |
| Failure looks like | a failed check on a useful run, where the memory it wrote was still worth keeping. Report it as an FR: that is the case against ever flipping this |
| Flips | never automatically. The flag goes on for a window only after the reports read clean, and the default changes only by a new owner decision, because a wrong delete cannot be undone |

### 9. `AINDY_TOOL_IDEMPOTENCY_STRICT=1` — `IDEM-13` (strict on the TOOL seam) — **status: FLIPPED — default ON from the next release (DEC-148, 2026-12-07)**

| | |
|---|---|
| What it changes | `EXACTLY_ONCE` tools called through `execute_tool` under contention wait on the advisory lock (default 60 s) and replay the winner, instead of every concurrent caller running the tool. Engages only where the tool gate does (`AINDY_TOOL_IDEMPOTENCY=1`, a durable run, or `AT_MOST_ONCE`) |
| Consumer | **Claw** — `claw.channel.send` delivers real Telegram messages; `[aindy] effects_strict = true` sets the flag with a 90 s wait (past Claw's 60 s send timeout). The app declares no `EXACTLY_ONCE` tool and cannot exercise this row |
| Presence signal | infinityclaw `scripts/effects_contention_probe.py`: K keys × C concurrent sends through the real seam. **2026-11-29, live Telegram 3×3: strict off 9 messages, strict on 3** (`replayed` 6); stub 9/10/16 concurrent: one per key |
| Absence signal | 7 days of real use with the gateway on: read `effect_records` in `claw_witness` (no row left `pending`; `success` growing) and `aindy_effect_gate_outcomes_total` at Claw's `/metrics/aindy` (no `degraded*`). Counters reset on a restart — read before every recreate |
| Failure looks like | a message delivered twice in one turn; a `pending` row that outlives the send; `degraded` with no visible contention |
| ★ Found on day 0 | **stub 5×5 (25 concurrent): strict on delivered 21, not 5** — the lock connection comes from the same pool (`IDEM-15`). Ordinary use stays far below that, so the soak can run, but the default cannot move until `IDEM-15` is fixed and a CI test runs above the pool size |
| ★ `IDEM-15` fixed (#1017, 2026-11-29) | waiters no longer hold a connection: Claw 25-way → 5 deliveries with the fix mounted. **Claw runs released 2.42.0, without it**, until a release carries it — ordinary use is far below the old cliff, so the window still counts |
| Baseline at the 18:13Z recreate (redeploy to `master`) | `effect_records`: 100 `success`, **1 `pending`** — `332446d5…`, 17:52Z, a deliberately pool-starved probe (40 sends vs pool 30), a key nothing retries. Every other row from before the window is a probe too. A `pending` row CREATED after 18:13Z is a finding |
| Flips | after a release carries #1017, Claw adopts it, and the absence window reads clean; a new owner decision either way |
| ★ READOUT (2026-12-07 03:18Z) — passed | Claw on 2.43.0 (carries #1017) from 2026-11-30 01:09Z. `effect_records`: 111 `success`, every row `claw.channel.send`; no `pending` row created after 01:09Z (only the known probe `332446d5…`). Gate counter `reserved=8`, nothing else — exactly the 8 rows created since the container's last start (06:42Z, the config-reload restart that reset the counter; the 12-02 "+2 rows vs +1 reserved" compared counts across that reset). No `degraded*`. Traffic was about one send a day (the daily brief), so the window shows steady-state harmlessness, not new live contention; contention rests on the 11-29 probes |
| ★ Rows in `claw_witness` that are not sends (found 2026-12-07) | running Claw's test suite on the server with `docker compose run … pytest` inherited the deployment's `.env`, so its two Postgres witness tests wrote 2 stub `success` rows (`claw.channel.send`, ~5 ms apart) into the live ledger per run: **2026-11-30 00:53Z, 2026-12-07 05:06Z, 2026-12-07 06:10Z** (6 rows). The 11-30 pair predates the window (01:09Z) and is inside the readout's 111; it does not change the verdict (no new `pending`, `reserved=8` counts rows created after 06:42Z). Exclude these pairs from any later count. The suite now runs against its own database (infinityclaw `deploy/run-suite.sh`, which fails if `claw_witness` changes) |
| ★ FLIPPED (2026-12-07, DEC-148) | default ON from the next release; `AINDY_TOOL_IDEMPOTENCY_STRICT=0` opts out. Claw already sets it on, so its config needs no change |

---

## Status table (the runtime keeps this current)

| # | Flag | Entry | On your stack since | Evidence received | Default flipped in |
|---|---|---|---|---|---|
| 1 | `AINDY_MEMORY_RECALL_OWN_SESSION` | `DB-NODUS-BUDGET-1` | app, on since 2026-09-23 | counter window 10-02→10-09 (split across one recreate): 0 at every `stage`, 405 recalls, no pool exhaustion; no agent ran in it | 2.30.0 (DEC-106) |
| 2 | `AINDY_SYSCALL_IDEMPOTENCY_STRICT` | `FR-27` / `IDEM-11` | app, on since 2026-09-30 | readout 2026-10-07: 8-way probe 1 run/burst, `replayed` 35; 7 days, 0 `degraded*` (recorded 2026-11-29) | next release (DEC-141) |
| 3 | `AINDY_DELEGATION_PRIVATE_MEMORY` | `RTR-4` | — | — | — |
| 4 | `AINDY_DURABLE_CONTINUATION` (+`_ALL`) | `DUR-1..4` | — | — | — |
| 5a | `AINDY_PLANNER_MEMORY_INJECTION` | `INFINITY-RUNTIME-1` | — | — | — |
| 5b | `AINDY_ASYNC_JOB_LOOP_CLOSURE` | `INFINITY-RUNTIME-1` | — | — | — |
| 5c | `AINDY_NEXT_ACTION_ACTING` | `INFINITY-RUNTIME-1` | — | — | — |
| 6 | `AINDY_FLOW_FAN_OUT` | `FLOW-PARALLEL-1` | — | runtime soak (DEC-097) | ON 2026-10-04 |
| 8 | `AINDY_VERIFY_FAILED_AUTO_UNDO` | `UNDO-COMPENSATORS-1` | — | — | — |
| 9 | `AINDY_TOOL_IDEMPOTENCY_STRICT` | `IDEM-13` | Claw (app server), on since 2026-11-29 | live Telegram 3×3: 9 → 3; stub 25-way FAILED (21) → `IDEM-15`, fixed #1017; readout 2026-12-07: 111 `success`, 0 new `pending`, `reserved` 8 = rows, 0 `degraded*` | next release (DEC-148) |
