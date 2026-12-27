# CLAUDE.md

Guidance for Claude Code in this repository. **This file is the authoritative
agent-instruction surface** and is kept under Claude Code's 40 KB limit; it holds rules, hooks and
pointers, never the narrative. Companions:

- **`docs/governance/AGENT_WORKING_RULES.md`** — what an agent may change without approval, what
  needs sign-off. Read it before a change whose blast radius you are unsure of.
- **`docs/governance/TRUSTING_A_GREEN_CHECK.md`** — the 15-variant catalogue of checks that looked
  green and were not, plus the vendored-shim and test-mode-short-circuit rules. **Read before citing
  CI as evidence.**
- **`docs/governance/AGENT_EXPERIENCE.md`** — problems agents hit here, keyed by the error text.
  **On an unfamiliar failure, grep it for the message first**; add an entry when you solve a reusable one.
- **`TECH_DEBT.md`** — the full record behind every registry id below. `docs/governance/DECISION_LOG.md` — the `DEC-NNN` record.
- **`docs/archive/CLAUDE_md_2026-09-16_pre_trim.md`** — this file before it was trimmed from
  153 KB (2026-09-16). Terse rules' evidence is there.
- **`CODEX.md`** is a pointer here, not a copy.

---

## Commands

```bash
pip install -e ".[test]"
pytest tests/unit/ -v                       # unit — SQLite in-memory, no services
pytest -m runtime_only -q                   # what CI's Runtime Contracts runs (NOT tests/unit/)
pytest -m sandbox_escape -v                 # needs Docker (Linux containers), no DB
pytest -c pytest.integration.ini -v         # needs live Postgres + Redis
docker compose -f docker-compose.test.yml up -d
ruff check AINDY tests --config AINDY/ruff.toml   # exactly what CI's Runtime Lint runs
# Do NOT run `ruff format` — the tree was never formatted; 601/709 files would change (LINT-FORMAT-1)
python scripts/check_schema_version.py      # regenerate schema baseline after any model change
aindy-runtime serve                         # needs DATABASE_URL + SECRET_KEY
docker compose --profile full --profile monitoring up -d
```

Release-state facts (newest tag, `AINDY/_version.py`, the Dockerfile pin, `## Unreleased`) are
not written here — read the tree. **"On `main`" and "released" are
different claims: `git tag --contains <commit>` before telling anyone a fix shipped.**

---

## Architecture

Orientation only — the tagged per-file inventory is `docs/runtime/RUNTIME_MODULE_MAP.md`.

- **Pipeline:** every route runs inside `ExecutionPipeline` (`core/execution_pipeline/pipeline.py`):
  ContextVars, claim/release an `ExecutionUnit`, metrics, memory-signal capture, `SystemEvent`s.
  Handlers reach the kernel only via `SyscallDispatcher.dispatch()`.
- **Syscalls (`sys.v1.domain.action`):** `kernel/syscall_dispatcher.py` is the single entry:
  registry check, capabilities, tenant isolation, quota, schema validation, idempotency gate for
  `EXACTLY_ONCE` (EffectRecord), OTel span, uniform `{status, data, trace_id, duration_ms, error}`.
- **Flow WAIT/RESUME:** `FlowRun` is `running → executing → waiting → success/failed` (`completed` is legacy). A WAIT is
  triggered by `execution_gate.py`'s `{"status": "WAIT", "wait_for": …}` or the guest's
  `nodus_wait_requested` state flag — **there is no `sys.v1.event.wait` syscall** (24 in the
  registry; `event.emit` is the only `event.*`). The bus broadcasts by `run_id`, never a payload
  (DEC-013); `flow_run_rehydration.py` re-registers `waiting` rows on restart.
- **Nodus:** `runtime/nodus_worker.py` runs `.nd` scripts via `nodus-lang`. Guest `remember()` writes
  commit IMMEDIATELY (not deferred — NODUS-MEMORY-IMMEDIATE-1). The guest wait is `await_event(event, schema)` (DEC-017).
- **Agents:** `agents/agent_runtime/execution.py::execute_run` — requires `status == "approved"`,
  validates the scoped capability token, resolves tools, then `execute_agent_run_via_nodus()`.
- **Memory:** `memory_nodes` (pgvector `Vector(1536)`); writes via `memory_ingest_service.py` →
  embedding queue → worker; hybrid retrieval (vector + tags + MAS path queries).

---

## Schema contract version protocol

Any change under `AINDY/db/models/` or to `AINDY/memory/memory_persistence.py` (content-hashed):
1. bump `SCHEMA_CONTRACT_VERSION` in `AINDY/db/schema_contract.py` (`"YYYY-MM-DD"`, then `.1`, `.2` same day);
2. `python scripts/check_schema_version.py` → "Schema version baseline updated.";
3. update the two version-string assertions in `tests/unit/test_runtime_schema_contract.py`.

**Never put a vocabulary (string sets) under `db/models/`** — a no-DDL change then costs a schema
bump, so the list rots instead (AGENT-EVENT-VOCAB-1).

## Alembic conventions

- Idempotent: `IF NOT EXISTS` / `IF EXISTS` everywhere; `downgrade()` drops what `upgrade()` made.
- Table is `alembic_version_runtime`; naming `NNNN_short_description.py`.
- **Head is `RUNTIME_ALEMBIC_HEAD_REVISION` in `AINDY/db/alembic_head.py`** — bump it with every new
  migration (`bootstrap-schema` stamps from it; `alembic/` is not in the wheel). CI-enforced by
  `tests/unit/test_runtime_alembic_head.py`. This file never lists the chain; it went stale twice.
- **Blank-DB safety (ALEMBIC-FRESH-DB-1):** compose runs `alembic upgrade head` before `create_all`.
  Any DML or `CREATE INDEX ON <table>` must sit inside a `DO $$ … IF EXISTS (SELECT 1 FROM
  pg_catalog.pg_tables WHERE tablename='t' AND schemaname='public') THEN … END IF; END $$` guard.
  `IF NOT EXISTS` on the index name alone still raises `UndefinedTable`.
- `memory_nodes` is runtime-owned but create_all-managed, NOT alembic-tracked — deliberate.

## Decisions + changelog protocols — in the PR that acts on it

- **Decisions:** a choice made in conversation (declined option, chosen shape, deferral) is
  `DEC-NNN` in `docs/governance/DECISION_LOG.md` in the same PR (DEC-010); entries cite the id;
  `test_decision_log_integrity.py` fails on a cited id that does not exist.
- **Changelog:** a PR that changes behaviour, API, config, schema, or **what a green check means**
  writes `changelog.d/<PR>-<slug>.md` (prefix `00-` if an operator must read it before upgrading).
  **Never hand-edit `## Unreleased`** (three collisions in one afternoon silently reverted an entry);
  `scripts/assemble_changelog.py` folds them at release. Format `### Added|Changed|Fixed|Removed —
  title (#PR)` + bullets saying *why it was wrong*. Never rewrite a published entry — correct it
  with a new dated one. Doc-only edits and pure refactors need none.

---

## Scheduler job pattern (`scheduler_service.py`)

Reference: `_cleanup_stale_logs`. All imports and `SessionLocal()` **inside** the `try`;
`db.commit()` + `db.close()` before the `except`; `logger.error` for fatal, `warning` for
recoverable. Tests patch at the source: `patch("AINDY.db.database.SessionLocal", …)` — patching
`scheduler_service.SessionLocal` raises `AttributeError`.

## EffectRecord rules

`_resolve_effect_record` / `_complete_effect_record` use `db.commit()`, not `flush()` — durability
across session close is load-bearing. Pending rows are never TTL-deleted. Status: `pending |
success | failed | partial | unknown` (`pending` is REFUSED as a completion — see
EFFECT-OUTCOME-UNKNOWN-1); resolved at ONE point, `kernel/syscall_outcome.py`.

## Agent approve path

`approve_run()` (`agents/agent_runtime/approvals.py`) is an atomic CAS from `pending_approval`
only; `execute_run` runs on a daemon thread. A crash before its first commit strands the run in
`approved`; `_recover_orphaned_approved_runs` (every 5 min, threshold 10 min, **lease-fenced** —
LEASE-FENCE-1) re-dispatches. **Do not add a second CAS in `execute_run`** (DEC-033). The path
bypasses `SyscallDispatcher` — no EffectRecord idempotency. Patch `AINDY.agents.agent_runtime.execute_run`
(the re-export), and `approvals.mint_token` / `approvals.record_agent_event` directly.

## Admin bootstrap — grant-only

`AINDY_BOOTSTRAP_ADMIN_EMAIL` and `aindy-runtime auth promote-admin <email>` only ever set
`is_admin=True`. **First-registered-user-gets-admin is forbidden under any framing** — register is
public, so it is a privilege-escalation race. Flow: register (neutral `202`, no token; verify-email
issues it) → promote. `_bootstrap_admin_email()` is startup Phase 5.5, idempotent.

## Platform UI (SPA under `platform/`, served at `/platform`)

- `_SPAStaticFiles` (`AINDY/routing.py`) falls back to `index.html` only when the path does NOT
  start with `assets/` — `/platform/assets/missing.js` must 404, never 200+HTML.
- `PlatformGuard` rules and the ui-kit build loop: `platform/CLAUDE.md` (loads under `platform/`).
- **Docker installs the SPA prebuilt from the PyPI wheel** (`platform/dist/**` is package data);
  there is no node stage. A UI change reaches no container until a release is cut AND the Dockerfile
  pin bumped. Verify UI work with `npm run dev`; the container shows the last *released* UI.

## Import hazards

- **`AINDY.routes` shadow:** `from AINDY.routes import health_router` returns the `APIRouter`, not
  the module (same for every exported router). Import the function directly
  (`from AINDY.routes.health_router import _check_…`) or go through `sys.modules`.
- **`PLATFORM_ROUTERS`** carry bare prefixes and are mounted under `/platform`; `GET
  /platform/syscalls` lives on `platform_router.routes`, not in `PLATFORM_ROUTERS`.
- **`runtime_only.py`** lazy-loads `app` via module `__getattr__` so `--help` / `sandbox` never
  import `AINDY.db` (whose `create_engine(DATABASE_URL)` runs at import). Add nothing at module
  scope that reaches `AINDY.main` or `AINDY.db`; `AINDY.platform_layer.health_service` is known
  unsafe for `_run_sandbox_check()`.
- **`SyscallContractViolation`** (and any exception callers must catch) needs an explicit
  `except X: raise` **before** `dispatch()`'s broad `except Exception`.
- **FastAPI `_IncludedRouter`:** walk routes with `_iter_api_routes`; `app.routes` scanned for a
  prefix finds ZERO; router-level `dependencies` are invisible to a per-route `dependant` walk.

## `_maybe_wrap_runtime_callback` — subprocess isolation

Registered callbacks run in a subprocess (`runtime_callback_host.py` / `_worker.py`) with
`cwd=Path(__file__).resolve().parents[2]` — **read-only site-packages in a wheel**, so any
import-time relative file I/O fails; guard `mkdir` with `except PermissionError` and `FileHandler`
with `except OSError` (`config.py::_build_log_handler`). A failing subprocess collapses to
`_decision("defer", …)` and a 202 — silent permanent deferral. **Exceptions that run in-process**
(`_STATEFUL_IN_PROCESS_CALLBACK_SURFACES`): `run_tool_provider`, `planner_context`,
`agent_completion_hook` — they need live `TOOL_REGISTRY` / app state; completion hooks get `run_id`
and re-fetch, never a db handle.

## Tests — hazards that bite

- **`tests/unit/conftest.py` auto-marks `runtime_only`** and snapshots/restores runtime ContextVars
  per test (failing the leaker), and restores published deployment state silently. **Outside `tests/unit/` nothing marks a file** and
  `pytest.integration.ini` reaches only `tests/integration` — a new test dir needs a job.
- **`pytest.mark.integration` skips the whole test when `DATABASE_URL` is not live Postgres** — the
  hook in `tests/integration/conftest.py` sees the whole session. Docker-only suites use
  `pytest.mark.sandbox_escape` alone; the Redis wire test is marked `redis`, not `integration`.
- **`pythonpath = . AINDY`** makes `import apscheduler` resolve to the shim in `AINDY/apscheduler/`
  for every test — anything the shim lacks is untested by construction (bit three times). **Grow the
  shim to the guard, never the reverse**; `test_apscheduler_shim_parity.py` derives the census.
  `AINDY/nodus/` shadows the installed `nodus` the same way (pinned to resolve installed).
- The shared `db_session` / `runtime_only_app` fixture puts app and test on ONE connection in ONE
  transaction: **a flush reads as a commit** (variant 15) — and the app's `rollback()` erases the
  test's own rows. A durability assertion, or a route that answers 4xx/5xx, runs on the private engine
  (`tests/fixtures/db.py::build_private_engine`) with a liveness control first. Under `StaticPool`,
  closing ANY other session rolls that transaction back (own-session recall hits this).
- `ResourceManager.can_execute` is `(True, None)` under `settings.is_testing` (a pydantic property —
  patch it on the class); test-mode short-circuits above the real decision make the real path
  unreachable while green (`async_heavy_execution_enabled`, `get_queue` — put the guard BELOW the
  switch; assert the backend/branch you think you are exercising actually ran).
- **A route test must call the route** — the status code is the contract; source-text assertions are
  a supplement, never the coverage (prefer the AST if you must read source). A guard that iterates a
  collection must DERIVE it from source and assert non-empty. A test asserting an absence needs a
  liveness control. `caplog` cannot see a worker thread — assert on the Prometheus counter.
- Mutation-test a new suite (verify the mutation bites). Never pipe a flaky run through `tail`. A
  partial local sweep is not evidence — check host memory first (want > ~1500 MB free).
- Module-import-time env reads are invisible to behavioural tests — grep the source when auditing
  env handling. MCP `call_tool()` never raises; check `result.isError`.

## Docs frontmatter

Every `*.md` under `docs/{runtime,operations,governance,upgrades,handoffs,design,tutorials}/` needs
`title`, `api_version`, `last_verified` (real, `>= 2026-05-17`), `status`, `owner` or
`Runtime Docs Validation` fails. `docs/archive/` is deliberately unchecked.

## Branch protection — `main`

Direct pushes blocked (`enforce_admins`). **All twelve checks required, `strict: true`** (rebase when
`main` moves; Integration Tests ~7 min sets merge latency — batch dependency bumps): Runtime Lint ·
Runtime Docs Validation · Runtime Contracts (`-m runtime_only` + schema + native) · Native Crate Build
· Integration Tests (PG+Redis) · Platform UI Build · Runtime Package Build · Install Smoke Test ·
pip-audit (OSV) · Boot Smoke (published wheel vs real PG) · Upgrade Path Guard · its Negative control
(required BESIDE the main job: with no schema change the main job passes trivially — variant 9).
**A thirteenth must have no `paths:` filter and no job-level `if:`** — a filtered required check
never reports and blocks every unrelated PR forever. `pip-audit` asks about the OUTSIDE world: read
the run date (`gh run list --workflow=… --branch …`) before citing it; it also runs on `push: main`.

## Registry conventions (`TECH_DEBT.md`)

Numbers are sequential per prefix and never reused (next: **FR-73**, **IDEM-16**). Closing an entry:
`Status: CLOSED (YYYY-MM-DD)` + what shipped and what remains. **Write findings in `TECH_DEBT.md`,
not here** — the registry below is one line per item, enforced by
`tests/unit/test_debt_registry_accuracy.py` (UTF-8 byte cap per entry; a closed entry may not sit
under `### Open`; the registry may not exceed 60% of this file). **Measure the whole file before and
after a trim** — #487 reported −15 KB while the file grew 18 KB. Provenance tags like *(Aider
research)* mean a comparative audit (`docs/governance/COMPARATIVE_RESEARCH_INDEX.md`) — absent
vocabulary, not broken wiring; read the index before acting on one.

**Phase (2026-08-20): runtime testing.** App-side FRs are the testing method, not scope creep.
**Soak happens HERE** (`tests/integration/soak_harness.py`, live PG+Redis on every PR) — it found
`EXACTLY_ONCE` is not exactly-once under contention. Capabilities ship default-off until evidence.
A soak assertion must not be stricter than the contract.

---

## TECH_DEBT.md — prefix registry

**An index, not the record. Read the `TECH_DEBT.md` entry before acting on any item.**

### Open — P0

- **FR-15** — dispatch is serialised; DISTRIBUTED half opt-in (#551–#556). ★ 2026-09-22 evidence step (1) OBTAINED on the dev-host topology (`docker-compose.fr15-evidence.yml`, DEC-072 — socket mount, never a profile): a resume crossed api→Redis→worker, DLQ flat; found losses #5 (a FOLLOWER api queues a woken resume nothing drains → forwarded) and #6 (worker never opened its scheduler). Open for a production stack + reconstruction-primary waits. Do NOT close on the opt-in.

### Open — P1

- **SUBSTRATE-WITNESS-1** — *(Claude Code)* Claw on **Telegram** (2026-09-22): a replayed `message_key` sent nothing; gate off → duplicate arrives. WebChat cannot witness it (`deliver()` is the non-WebChat branch). SOAK half in (2026-12-07, IDEM-13 readout); open for LIVE concurrency — the window held no concurrent duplicate. Never a synthetic fixture.

### Open — P2 and below

- **API-CONTRACT-UNENFORCED-1** — P2: the app's imports outran `PUBLIC_API_CONTRACT.md` (24 undeclared, classified by DEC-152); nothing checks app → runtime imports. Open for the app-side guard; ask in the next APP_HANDOFF.
- **ALEMBIC-TABLE-LIST-1** — both repos' hand-copied `_RUNTIME_TABLES` drifted: runtime's lacks 5 of its own tables, app's lacks 6 (+ `memory_nodes`). Add a new runtime table to both until derived.
- **SIGNING-TRUST-SOURCE-1** — P2: plugin signing can't be enabled; only tests call `register_trusted_key`, so `AINDY_REQUIRE_SIGNED_PLUGINS` on production refuses every external artifact. Fails closed.
- **EXT-CAP-POLICY-DRIFT-1** — the extension capability policy on `/api/version` says writes are denied (a per-call temp dir is writable) and lists two capabilities no surface supports.
- **SYSCALL-STABILITY-2** — `SyscallEntry.stable` defaults `True`: a new syscall is advertised stable unless its author opts out (15 of 24 today).
- **EVENT-COMMIT-SIDE-EFFECT-1** — `emit_system_event(db=<request session>)` commits the handler's pending writes mid-request (confirmed: planner's `perform_external_call`). Census before fixing.
- **AGENT-ROSTER-VOCAB-1** — `SYSTEM_AGENT_SPECS` is a vocabulary under `db/models/` (predates the rule): editing a system agent costs a schema bump.
- **MEMORY-FORMULA-DRIFT-1** — recall's returned `formula` omits the `impact_bonus` term the score includes.
- **NODUS-SCRIPT-STORE-1** — `nodus_script_store` (unversioned) was never folded into `nodus_workflows` as RTR-1 §9 planned; `/platform/nodus` still uses it.
- **SANDBOX-GATE-ORDER-1** — the escape suite runs on the tag but `publish.yml` doesn't wait for it: the "gate" is checked after the wheel ships.
- **SDK-CONTRACT-SYNC-1** — `SDK_CONTRACT.md`'s stable-syscall table is a hand copy of `_STABLE_SYSCALLS`. It missed two SDK-called syscalls for four months, and nothing compares them.
- **EXT-ABI-REMOVAL-1** — the FR-23 deprecated `registry.register_syscall` / `register_agent_tool` passed their removal window at 2.14 and are still present; nothing schedules removal.
- **MEMORY-INGEST-UNREACHABLE-1** — P3: the symbolic memory-ingest queue starts on boot and shows on health, but its only producer (`ingest_paths`) has no caller.
- **WATCHER-FLOW-OWNERSHIP-1** — P3: runtime-owned `/watcher/signals` runs an app-registered flow/syscall; a bare runtime answers 500 to the SDK's watcher client.
- **REHYDRATION-GUARD-TESTS-1** — P3: #685 deleted `test_rehydration_paths.py`; flow rehydration's already-registered and no-wait-condition skips are untested.
- **SYSCALL-REF-SYNC-1** — P3: `SYSCALL_REFERENCE.md` claims registry-generated values; nothing checks it, and its payload tables drifted (`memory.write` `significance` is ignored).
- **UI-BOOT-MODE-UNWIRED-1** — P3: the platform SPA mounts `SystemProvider skipBoot`, so `boot_mode` is always `"unknown"` and its runtime-only branches never run; the CI pin guards an unread field.
- **NODUS-MEMORY-IMMEDIATE-1** — P3: guest `remember()` commits per call (a failed script keeps its nodes); the deferred-write path was never registered. Docs said deferred.
- **RUNTIME-ONLY-UVICORN-1** — P3: `uvicorn AINDY.runtime_only:app` never sets `AINDY_BOOT_MODE`; from an apps checkout it boots the app profile. Only `aindy-runtime serve` selects runtime-only.
- **ERROR-SHAPE-DRIFT-1** — P3: 5 of 9 exception handlers (429, queue, mongo, db, circuit) deviate from the `{error, message, details}` contract; the catch-all logs no traceback.
- **DOCS-INDEX-SYNC-1** — P3: `docs/README.md` claims to list every live doc; nothing checks it (two were missing, added 12-26).
- **AUDIT-DEAD-IGNORE-1** — P3: `security-audit.yml` still passes `--ignore-vuln CVE-2024-23342` (ecdsa) that the policy says was removed 10-08; suppresses nothing today, blinds the check if ecdsa returns.
- **PROFILE-STABILITY-DRIFT-1** — P3: `deployment_contract.py` labels `distributed-api`/`-worker` `stable` on the health payloads; `PROFILE_SUPPORT_MATRIX.md` says `supported with constraints` (FR-15 open). Nothing ties them.
- **MACOS-SANDBOX-CERT-1** — P3: `macos-sandbox.yml` has never run and installs only pytest (collection fails on `fastapi`); macOS is container-grade by detection, never certified.
- **HOSTILE-PROFILE-REQUIRES-1** — P3: `redis_required()` tests `distributed-api` only, so `hostile-third-party` skips the worker-presence and Redis-critical checks its contract declares. Inert until SANDBOX-LAUNCHER-1.
- **SYSCALL-STATUS-ENUM-1** — P3: the envelope can say `partial`/`unknown` (`syscall_outcome.ENVELOPE_STATUSES`); `SyscallResponseStatus` names only `success`/`error`.
- **SANDBOX-EVIDENCE-2** — argv fields report `requested_in_argv`, never `verified`; the live probe is the evidence (DEC-143). Limits stay a request.
- **SANDBOX-LAUNCHER-1** — no `aindy-sandbox-vm` exists: strong tier and `hostile-third-party` unreachable. Deferred until untrusted plugins.
- **EFFECT-PRECONDITION-1** — *(Aider)* an effect cannot name the world-version it expects. Record the external system's OWN version token; never reimplement.
- **EFFECT-MANIFEST-1** — *(Aider)* record-only: know the effect set before executing.
- **EMBEDDED-FLOOR-1** — *(Aider)* no profile below `single-instance`; a soak-and-declare gate, not a capability gap.
- **RETRY-CONTEXT-1** — *(GPT Engineer)* the classify half shipped (#703); the carry half is a SCOPE, never an argument (a failure folded into `args` un-dedups the retry). Closes on a first-party consumer.
- **PROGRESS-CHANNEL-1** — *(Codex)* no partial-output surface. If built: NO authority, NO effect, attaches to the trace, best-effort by contract.
- **AGENT-STATUS-CENSUS-1** — `reject_run` writes `rejected`, absent from `AgentRunStatus`: manual recover rewrites a rejected run to `failed` (verified). Guardrails' own active tuple omits `awaiting_delegation`. Derive, never hand-write.
- **RETRY-BACKOFF-1** — `backoff_ms` is declared on four policies and applied by no retry loop (`_sleep_before_retry` has zero callers); `/platform/flows` still reports it.
- **RETRY-EU-METADATA-1** — `ExecutionUnit.extra["retry_policy"]` is write-only, ignores per-node/per-job overrides, and labels agent EUs high-risk. Don't rely on it.
- **AGENT-ROUTER-MIRROR-1** — two unit tests drive the deprecated `AINDY/routes/agent_router.py`, which has drifted from the app's live router.
- **SCOPE-NAMING-1** — P3: `enforce_api_key_scope` gates every caller. Not renamed on purpose — a missed call site on a security dependency fails OPEN.
- **INITIATOR-IDENTITY-1** — *(OpenClaw)* initiating identity ≠ authenticated one; an asserted subject may only CONSTRAIN, never a `User` row. Design APPROVED (DEC-145), unbuilt; P0 when an inbound consumer serves people other than its operator.
- **DISPATCH-ADMISSION-1** — deferred. Do NOT build a general hook system in the kernel process (Tier 1 only).
- **LOCKFILE-PLATFORM-1** — a Windows lockfile cannot satisfy Linux `npm ci`; `Platform Lockfile` workflow regenerates. Verify with `npm ci`, never `npm install` + build.
- **DEP-UPGRADE-DEFERRED-1** — otel packages are version-locked; hand-align and `pip install --dry-run`. react-router 7→8 waits on a ui-kit release. openai 3: mock via `tests/fixtures/sdk_transport.py`.
- **C3** — non-Linux strong sandbox (C2 closed). `C3_NON_LINUX_STRONG_SANDBOX_PLAN.md`.
- **SYSMAX-3** — per-EU memory deferred: `ru_maxrss` is a process peak, never per unit (DEC-091; guest half `AINDY_NODUS_MAX_MEMORY_MB`).
- **CLI-1 · CLI-SANDBOX-FORMAT-1 · TIER3-10 · DEPLOY-TARGET-1/2 · BILLING-1..5 · LAYER-1..5 · ROUTE-EXTRACT-\* · PACK-DEBT-\* · TENANT-\* · COMPAT-\* · DATA-\* · LOCAL-\*** — deferred; see `TECH_DEBT.md`.

### Open — programs and multi-item prefixes

- **APP-FR-\*** — app-side feature requests. **Next: FR-73** (check the app's register AND its open PRs first). Open: none. Closed: FR-14, FR-43..72 (FR-72 closed 2026-12-25 on the app's live hour).
- **ECOGAP-\*** — ECOGAP-1 ph1–3 and ECOGAP-4 G4b shipped opt-in; G4a built-but-INERT until a policy is registered. ECOGAP-2 is C2/C3, ECOGAP-3 is MEMORY-EMBEDDING-PROVIDER-1 — don't double-track.
- **RTR-\*** — 1/5/6 closed; 2/3/4/7 harden-halves done. RTR-4 remaining: soak + flip `AINDY_DELEGATION_PRIVATE_MEMORY`; delegate writes take the deferred path, so `MemoryNodeDAO.save` is the chokepoint.
- **DOCS-\*** — check `APP_ROUTERS` + `ROUTE_OWNERSHIP_INVENTORY.md`, never file presence, before calling a route runtime-owned.
- **SYSCALL-STABILITY-\*** — `SyscallEntry.stable` and `_STABLE_SYSCALLS` measure different things; the duplicate guard is on `SyscallRegistry.__setitem__`; `stable` defaults `True`.
- **AUDIT-INVARIANTS-VERIFIED-1** — record: output validation is warn-only for *experimental* syscalls only; `stable` ones return an error envelope. Verify the guarantees, not just the gaps.

### Recorded decisions — an INDEX of `docs/governance/DECISION_LOG.md`, not the record

DEC-001..009 are the founding principles. From DEC-010 on every id is listed, grouped by topic
(`test_decision_log_integrity.py` pins that each is indexed and exists). **The log entry is the
decision; never act on an id from this index alone.** Per-id glosses: `docs/archive/CLAUDE_md_2026-12-07_pre_trim.md`.

- Waits, resume, flows: DEC-011 DEC-012 DEC-013 DEC-014 DEC-015 DEC-016 DEC-017 DEC-018 DEC-019 DEC-020 DEC-021
- Route contract; retry and failure class: DEC-022 DEC-023 DEC-024 DEC-025
- Retention; leases and fencing; agent approve path (DEC-033: no second CAS): DEC-026 DEC-027 DEC-028 DEC-029 DEC-030 DEC-031 DEC-032 DEC-033
- GenAI telemetry; WorkflowStore declined: DEC-034 DEC-035 DEC-036 DEC-037 DEC-038 DEC-039
- FR-35 guest LLM usage: DEC-040 DEC-041 DEC-042 DEC-043 DEC-044 DEC-045
- HTTP scope = verb, rows = ownership; CLI exec surface: DEC-046 DEC-047
- Egress in-process: DEC-048 DEC-049 DEC-050 DEC-051
- Audit correlation: DEC-052 DEC-053 DEC-054 DEC-055
- Authority lifetime: DEC-056 DEC-057 DEC-058 DEC-059
- Event outbox: DEC-060 DEC-061 DEC-062
- Recovery granularity (agent_steps): DEC-063 DEC-064 DEC-065 DEC-066
- FR-40 / FR-38 nodus_vm gate / FR-42 / FR-15 topology: DEC-067 DEC-068 DEC-069 DEC-070 DEC-071 DEC-072
- FR-46 step references, FR-48 result_schema; IDEM-14: DEC-073 DEC-074 DEC-075 DEC-076 DEC-077 DEC-078 DEC-079 DEC-084
- Plugin range; authority negotiation; unit conftest; FR-49: DEC-080 DEC-081 DEC-082 DEC-083
- EFFECT-OUTCOME-UNKNOWN-1: DEC-085 DEC-086 DEC-087 DEC-088 DEC-089 DEC-090
- SYSMAX-3/4; FS-SCOPE-1; fan-out; Boot Smoke deps: DEC-091 DEC-092 DEC-093 DEC-094 DEC-095 DEC-096 DEC-097 DEC-098
- FR-53/54 payload identity, certifi: DEC-099 DEC-100 DEC-101 DEC-102 DEC-103
- FR-56 embedding sweep; stale units; recall own session: DEC-104 DEC-105 DEC-106 DEC-107
- Undo compensators: DEC-108 DEC-109 DEC-110 DEC-111
- MCP grants; tenant audit: DEC-112 DEC-113 DEC-114 DEC-115 DEC-116 DEC-117 DEC-118 DEC-119
- FR-57..61; expand switch; handler savepoint: DEC-120 DEC-121 DEC-122 DEC-123 DEC-124
- MCP over HTTP + OAuth: DEC-125 DEC-126 DEC-127 DEC-128 DEC-129 DEC-130
- FR-67 path leaf; FR-68 proxy trust; FR-70 watcher key; SQLAlchemy 2.1: DEC-131 DEC-132 DEC-133 DEC-134
- FR-55 guest waits; trace edges; openai 3; guest root: DEC-135 DEC-136 DEC-137 DEC-138 DEC-139
- Strict idempotency: lock waiters, syscall default ON, tool default ON: DEC-140 DEC-141 DEC-148
- memory.similar; sandbox argv; Trace Graph page; initiator subject; passlib fork; bcrypt 72 bytes: DEC-142 DEC-143 DEC-144 DEC-145 DEC-146 DEC-147
- A failed flow-graph step fails the run: DEC-149
- Memory expansion's similar half on by default: DEC-150
- A circuit refusal is not an audit event; the embedding sweep stops on one (FR-72): DEC-151
- App import contract: five modules public, nineteen transitional: DEC-152
- Agent rule: at a boundary it cannot resolve, stop and say so (AGENT_WORKING_RULES §8a): DEC-153

### Standing rule — not an item

- **A test-mode short-circuit ABOVE the real decision** makes the real path untestable while every test passes (two instances in FR-15's path). Put the guard below the switch, or give it an opt-in test mode cannot veto; assert the mechanism you think you are exercising is the one running.
- **A source-text assertion is a supplement, never the coverage** — a comment satisfied `register_flows()`; prefer the AST or drive the real entry point.
- **A fixture that neutralises a dependency also neutralises any test of HOW it is used** — assert on the interaction outside the fixture; a no-op patch never proves a call did not happen (variants 13, 15).

### Closed — kept as one line because the rule still bites

- **IDEM-13** — CLOSED 2026-12-07 (DEC-148): `AINDY_TOOL_IDEMPOTENCY_STRICT` default ON; the base tool gate `AINDY_TOOL_IDEMPOTENCY` stays OFF. A gate counter resets on a consumer restart, the ledger does not — reconcile across `StartedAt`.
- **GUEST-CONFINE-2** — CLOSED 2026-12-07 (2.44.0, GHSA-prgh-7hg5-4x5w). Guest code handed to nodus's own `nodus_execute` (via `tool_call`) ran with nodus's CLI defaults, so the guest's three denials did not hold. A sandbox is every path that can run code, not the VM you built: test sibling evaluators, and read a sandbox advisory for its CLASS.
- **EFFECT-OUTCOME-UNKNOWN-1** — CLOSED 2026-10-03 (#790–#793). Replay HOLDS `unknown`/`partial`, never re-runs; `AT_MOST_ONCE` refuses where `EXACTLY_ONCE` degrades; leaves `unknown` only via `POST /platform/effects/{id}/resolve`.
- **MCP-SDK-2X-1** — CLOSED 2026-09-20 (#727): `mcp<2` lifted; nodus-mcp 0.1.4 branches per SDK major. A cap on the `[mcp]` extra must be REPEATED in the CI `Install MCP extra` step (it installs directly). Never isolate the MCP tests to go green.
- **RECOVERY-GRANULARITY-1** — CLOSED 2026-09-17 (#722; DEC-063..066). The worker seam writes `agent_steps` per step as it completes, keyed on the plan's STEP INDEX (third `call_tool` arg, arity (2,3)); a CONTINUED run replays a `success` row (`replayed: True`). ★ nodus absorbs a step's `throw` — the worker reply reads `success`; the parent reads failure from the step results.
- **EVENT-OUTBOX-1** — CLOSED 2026-09-17 (#721; DEC-060..062). In a pipeline a queued event rides the handler's session and its next commit. ★ The pipeline now ROLLS BACK the request session when the HANDLER raises (the failure emit used to commit its pending writes); the unit row commits at creation. Test a 4xx route on the private engine.
- **EU-DOUBLE-FINALIZE-1** — CLOSED 2026-09-17 (#713). Three sites finalised an agent run's unit; a verify-failed run's unit stayed `executing` forever. Use `ExecutionUnitService.finalize_for_run_status`. Read a consumer's "noise" as a claim.
- **SESSION-COMMIT-1** — CLOSED 2026-09-16. `SessionLocal()` … write … `close()` without `commit()` is a rollback that every shared-fixture test reads as a commit; four instances in a week. Guard: `test_own_session_commits.py` (derived census, empty allowlist).
- **IDEM-11** — CLOSED 2026-08-19: `AINDY_SYSCALL_IDEMPOTENCY` defaults on. NOT exactly-once under contention (8 concurrent calls ran twice; FR-27 advisory lock is the opt-in strict mode). Watch ALL labels of `aindy_effect_gate_outcomes_total`. `_durable` engages the gate for any syscall.
- **CANCEL-REACH-1** — CLOSED 2026-09-15. Fails OPEN (unreadable = not cancelled); one own-session read per run per 2 s; the isolated branch is refused pre-spawn and the parent kills the worker.
- **RETRY-CLASSIFY-1** — CLOSED 2026-09-16 (#703). Pass the WHOLE result dict to `is_retryable_error`, never `result["error"]`; the class is a string because the guest swallows host exceptions.
- **TOOL-SEAM-ISOLATION-1** — CLOSED 2026-08-19. A declared `isolation=` tool runs out of process with NO fallback — a crashed worker means the tool does not run. `db` is None there; undeclared tools run in-process by design.
- **NODUS-UPGRADE-1** — bump `nodus-lang` + `nodus-mcp` at ALL FOUR sites: `pyproject.toml`, `AINDY/requirements.txt`, two `runtime-ci.yml` steps installing directly (`--no-deps` ignores pyproject); `test_dependency_pin_agreement.py` checks them. Read release notes before assigning severity (NODUS-UPGRADE-2).
- **RT-MEMTXN-LEAK-1** — CLOSED. Never hold a shared-session transaction across a slow external call; never `rollback()` a shared session to free it; a capture must not enqueue capturable work. Touching an ORM attribute after commit silently reopens a transaction.
- **ROUTE-EFFECT-BYPASS-1** — CLOSED 2026-08-16. `memory.write` REPLACED the caller's `extra` — a naive rewire was silent data loss behind a 201. No memory route bypasses (DEC-142).
- **CAPABILITY-PROVIDER-TIMEOUT-1** — FIXED 2026-08-16. Provider checks fail CLOSED; the cache lives on the provider object, not a module global (a module latch must be added to two registry-reset dicts).
- **AGENT-EVENT-VOCAB-1** — CLOSED 2026-09-10. Never put a vocabulary under `db/models/`; the load-bearing guard is the AST census that every EMITTED type is declared.
- **NATIVE-DISCOVERY-1 / NATIVE-CI-1** — CLOSED. `cargo build` emits `libmemory_bridge_rs.so`/`.dll`; Python imports neither — rename by hand locally. A `pull_request`-triggered new workflow runs on its own PR; a `push` one does not.
- **PYPI-PUBLISH-1** — CLOSED. Bump the Dockerfile pin AND changelog in one PR; after the tag, append the `SANDBOX_ESCAPE_AUDIT.md` gate entry. `publish.yml` now `workflow_call`s Boot Smoke (which retries on PyPI CDN lag). Protocol: `docs/governance/RELEASE_CHECKLIST.md`.
- **FLAKY-1 / CI-MARKER-1 / EXEC-ENV-BIND-1 / COST-GOVERNOR-1 / QUOTA-ACCRUAL-ORPHAN-1** — CLOSED; rules kept above. Cost governor: reserve only for `METERED_METHODS`; planning has no run id, only the tenant window catches a runaway planner; a refusal reaches the route one `__cause__` down. Quota: a unit is reaped by whoever established it; reproduce where the CALLER enters.
- **DB-NODUS-BUDGET-1** — CLOSED 2026-11-03 (DEC-106): own-session recall default ON. Do NOT roll back the caller's session instead.
- **AUTHORITY-NEGOTIATION-1** — CLOSED 2026-09-26 (DEC-081): default ON; it cannot grant authority (`execute_tool` re-checks). Only `0/false/no/off` disable it.
- **PERF-BASELINE-1** — CLOSED 2026-10-04. Work budgets per effect/step (`test_work_budget.py`, every PR) + an ON-DEMAND latency floor (`test_latency_floor.py`, `AINDY_LATENCY_FLOOR=1`, ~10x headroom). COUNT WORK; never wall-clock on CI.
- **FLOW-PARALLEL-1** — CLOSED 2026-10-04: fan-out default ON (DEC-097). Width is process-wide (SYSMAX-5); a lenient join past a failed branch is `partial`; the runner commits before its branches run.
- **SYSMAX-4** — CLOSED 2026-10-04. A run is the syscall-cap subject; a Nodus worker counts in its own memory, so it charges the parent's unit and reports the delta.
- **FS-SCOPE-1** — CLOSED 2026-10-04. A declared filesystem scope is enforced in Python on both seams (nodus paths; a worker audit hook), never by the kernel; in-process tools can't be scoped.
- **NODUS-SYS-SURFACE-1** — CLOSED: `import "std:sys"` hits nodus's own stub, not the dispatcher; only bare `sys(...)` reaches `dispatch_syscall`; fail-loud guard in `nodus_worker.py`.

Adding a `SystemEventTypes` value: regenerate `tests/baselines/system_event_contract.json`.

---

## Key file locations

| What | Where |
|---|---|
| Idempotency gate / effect ledger counter | `AINDY/kernel/syscall_dispatcher.py`, `kernel/effect_ledger.py` |
| Syscall outcome vocabulary (envelope + ledger resolved once) | `AINDY/kernel/syscall_outcome.py` |
| Cancellation (fails open) | `AINDY/kernel/cancellation.py` |
| Schema version / baseline | `AINDY/db/schema_contract.py`; `scripts/schema_version_baseline.json` |
| Alembic head constant + `bootstrap-schema` | `AINDY/db/alembic_head.py`; `AINDY/runtime_only.py::_bootstrap_schema` |
| Scheduler jobs; leadership + lease fence | `AINDY/platform_layer/scheduler_service.py`; `leadership.py` |
| Retry policy; pending request on a wait; flow state conflict policy | `AINDY/core/retry_policy.py`; `core/pending_request.py`; `runtime/flow_engine/state_merge.py` |
| System-event retention | `AINDY/core/system_event_retention.py` |
| Execution environment vocabulary | `AINDY/core/execution_environment.py` — `ExecutionEnvironmentSpec` |
| Route-guard bypass; route inventory | `AINDY/core/route_execution_guard.py`; `AINDY/route_inventory.json` + `scripts/check_route_inventory.py` |
| Token meter / LLM usage ledger; GenAI telemetry | `AINDY/platform_layer/token_meter.py`; `genai_telemetry.py` |
| Connector hook + authorized outbound | `platform_layer/registry.py::register_connector`; `external_call_service.py` |
| Runtime-callback subprocess (CWD hazard) | `AINDY/platform_layer/runtime_callback_host.py`, `_worker.py`; `config.py::_build_log_handler` |
| Sandbox runner / escape posture | `AINDY/platform_layer/sandbox_runner.py`; suite `tests/sandbox/`; audit `docs/runtime/SANDBOX_ESCAPE_AUDIT.md` |
| Tool worker (out-of-process, no fallback); revocable DB handle | `AINDY/agents/tool_worker.py`; `agents/tool_session.py` |
| Native crate loader | `AINDY/memory/native_bridge.py` |
| Auth router / service; admin bootstrap | `routes/auth_router.py`; `services/auth_service.py`; `startup.py::_bootstrap_admin_email` |
| Agent admin + user-owned agent routes; system agent roster | `routes/platform/admin_router.py`, `agents_router.py`; `db/models/agent.py::SYSTEM_AGENT_SPECS` |
| SPA entry / static files / vite config | `platform/src/PlatformApp.tsx`; `AINDY/routing.py::_SPAStaticFiles`; `platform/vite.config.ts` |
| Soak harness; unit conftest + marker guard | `tests/integration/soak_harness.py`; `tests/unit/conftest.py`, `test_ci_marker_default.py` |
| Runtime contracts (idempotency, sandbox, connector, SDK, UI, invariants, durable-state ownership) | `docs/runtime/*_CONTRACT.md`, `EXECUTION_INVARIANTS.md`, `SECURITY_MATRIX.md`, `SYSCALL_REFERENCE.md`, `NODUS_DEVELOPER_GUIDE.md` |
| Design records index (every scope/design doc + status) | `docs/design/README.md` |
| Comparative research index (8 systems; what is settled) | `docs/governance/COMPARATIVE_RESEARCH_INDEX.md` |
| Release checklist; upgrades index; latest app handoff | `docs/governance/RELEASE_CHECKLIST.md`; `docs/upgrades/README.md`; `docs/upgrades/APP_HANDOFF_v2.46.0.md` |
| Outbound handoffs to Nodus | `docs/handoffs/README.md` |
| Route ownership; deployment targets | `docs/runtime/ROUTE_OWNERSHIP_INVENTORY.md`; `docs/operations/DEPLOYMENT_TARGETS.md` |
| Sibling repos | ui-kit `C:\dev\aindy-ui-kit\src\`; apps monolith `C:\dev\aindy-apps-monolith\CLAUDE.md` |
