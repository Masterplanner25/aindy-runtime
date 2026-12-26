---
title: "Nodus Workflow Registration Contract (RTR-1)"
api_version: "1.0"
last_verified: "2026-12-25"
status: current
owner: "platform-team"
---
# Nodus Workflow Registration Contract (RTR-1)

> **Status: implemented (RTR-1 Phase 1 + RTR-1a).** The `register_nodus_workflow`
> registration surface — register/select Nodus workflows **by name, at boot,
> without editing runtime** — is built. Phase 1 landed the surface, the
> `nodus_workflows` table, boot rehydration, and run-by-name; RTR-1a replaced the
> dead `flow.step()` DSL with nodus-lang's native `workflow {}` construct (see §5).
> §§4–9 below carry the original design plus **as-built deltas** noted inline
> where implementation refined the design.

> **As built, verified against source 2026-12-25** (nodus-lang 6.7.0):
> - **Where it lives:** `AINDY/runtime/nodus_workflow_registry.py`, not `registry.py`:
>   `register_nodus_workflow`, `run_nodus_workflow`, `rehydrate_nodus_workflows`,
>   `list_` / `get_` / `delete_nodus_workflow`. Apps import it (a transitional entry in
>   `PUBLIC_API_CONTRACT.md`). The manifest `nodus-workflow` kind is dispatched in
>   `registry._load_manifest_declarative_extensions`; `validate_nodus_workflow` is in
>   `registry_contracts.py`.
> - **Signature additions** beyond §4.1: `allow_legacy_missing_provenance`, `created_by`,
>   `enforce_owner` (refuses overwriting another owner's workflow).
> - **No `INPROC_CAP_REGISTER_NODUS_WORKFLOW` exists.** Gating is owner-class + provenance, as
>   the "as-built deltas" in §5 say; §10 and §13 still describe the original design.
> - **Not done from §9:** `nodus_script_store` was **not** folded in. `/platform/nodus` script
>   upload still uses it, unversioned (`NODUS-SCRIPT-STORE-1`). Phase 3's bytecode cache and
>   rollback API are roadmap (RTR-1).
> - **Phase 2** built the `nodus_vm` agent backend, but it is opt-in
>   (`AINDY_AGENT_EXECUTION_BACKEND=nodus_vm`); `AGENT_FLOW` is still the default and not
>   retired (`AGENT_RUNTIME.md`).
> - Line-number citations below were from 2026-06; functions are named instead where they had
>   moved.

---

## 1. Goal and non-goals

**Goal (Phase 1).** Close the gap that forces "runtime-gated" verdicts: an app
can ship a Nodus workflow and register/select it through a first-class surface,
the same way it registers tools, syscalls, models, flows, and trigger
evaluators today — never by editing runtime code.

**Non-goals (Phase 1).**
- Agent-plan → `.nd` compilation and the VM-backed agent adapter that retires the
  static `AGENT_FLOW` shim — that is **RTR-1 Phase 2** and *consumes* this surface.
- Fine-grained `NodusTraceEvent` population — **DROPPED (RTR-1 close, 2026-07-07)**.
  The per-function trace table was never wired; `SystemEvent` (`source="nodus"`) +
  `EventEdge` already cover execution observability. See §9.

## 2. Architectural lens

The runtime is "kernel primitives + registration surfaces; apps extend without
editing runtime" (`docs/runtime/DB_OWNERSHIP_CONTRACT.md`,
`docs/governance/MODEL_OWNERSHIP_POLICY.md`). The **runtime owns the mechanism
/ primitive / registration surface**; the **app owns the workflow content**
(`.nd` source, which workflow to select). This surface is therefore squarely
runtime-owned, and it must mirror the existing canonical extension pattern rather
than introduce a fourth parallel mechanism (§8).

**Canonical pattern it mirrors** (verified): a plugin manifest
(`aindy_plugins.json`) lists modules; `load_plugins()`
(`AINDY/platform_layer/registry.py`) imports each and calls its top-level
`bootstrap()`, which calls `registry.register_*(...)` gated by an in-process
capability keyed on the module's `owner_class`. Reference implementation:
`AINDY/platform_layer/runtime_agent_defaults.py:register()`.

## 3. The central constraint and the design pivot

`compile_nodus_flow(source, flow_name)`
(`AINDY/runtime/nodus_flow_compiler.py`) turns a Nodus `flow.step()` routing
script into a `PersistentFlowRunner` flow dict, but its conditional edges are
**in-memory Python closures** (`_condition_truthy` / `_condition_falsy`) that the
module docstring explicitly states "are **not** serialised to the database." This
is the exact wall that limits `register_dynamic_flow`
(`AINDY/runtime/flow_registry.py`) to data-only string edges.

**Pivot — persist source, recompile on load.** The durable, versioned artifact is
the **`.nd` source**, never the compiled flow dict. On registration and on every
boot, the runtime **(re)compiles source → `FLOW_REGISTRY`**; closures live only in
memory and are deterministically reconstructed from source. Source is the source
of truth; the compiled flow (and any `.nbc` bytecode) is ephemeral cache keyed on
content hash. This sidesteps the serialization wall and preserves full Nodus
expressiveness.

## 4. The registration surface

Two entry points, both landing in the same `register_nodus_workflow()` — the same
imperative+declarative dual precedent `register_dynamic_flow` already has.

### 4.1 Imperative (from an app `bootstrap()`)

*(As built: in `AINDY/runtime/nodus_workflow_registry.py`; see the banner.)* Mirroring
`register_run_tool_provider` / `register_flow`:

```python
def register_nodus_workflow(
    name: str,
    source: str,                  # .nd source text — the durable artifact
    *,
    kind: str = "flow-graph",     # "flow-graph" | "script"  (both supported, §5)
    version: str | None = None,   # app-supplied label; else short content hash
    capabilities: list[str] = (), # capability scope the workflow may use
    owner_class: str = OWNER_EXTERNAL_THIRD_PARTY,
    provenance: dict | None = None,
    overwrite: bool = False,
    db: Session | None = None,    # None at the boot loader; Session to persist
) -> dict: ...
```

Behavior:
1. `validate_nodus_workflow(...)` — new validator in
   `AINDY/platform_layer/registry_contracts.py` (mirrors `validate_startup_hook`
   et al.): name charset/length (reuse the `register_dynamic_flow` rule),
   `kind ∈ {"flow-graph","script"}`, non-empty source, capability list shape.
2. `_require_in_process_extension_capability(INPROC_CAP_REGISTER_NODUS_WORKFLOW)`
   — new constant added to the `INPROC_CAP_*` block and
   `_ALL_INPROC_EXTENSION_CAPABILITIES` (`registry.py:156-195`). Runtime-built-in
   and first-party-app get it; external-third-party is audited/denied like every
   other in-process surface.
3. `derive_structured_extension_provenance(...)` — same machinery
   `register_dynamic_flow` uses (`SOURCE_DATA_REGISTRATION`, owner_class).
4. Compile (kind-dependent, §5) → `register_flow(name, flow_dict)` into
   `FLOW_REGISTRY`.
5. If `db` is provided, upsert the **source row** into `nodus_workflows` (§6) —
   never the closure-bearing flow dict.
6. Return metadata `{name, kind, version, content_hash, abi_surface,
   owner_class, provenance, capabilities, dynamic: True}`.

### 4.2 Declarative (manifest extension kind)

A new `nodus-workflow` kind alongside the existing `dynamic-node` /
`webhook-subscription` / `dynamic-flow` kinds that `load_plugins` already
dispatches (`registry._load_manifest_declarative_extensions`):

```json
{ "kind": "nodus-workflow",
  "name": "weekly_digest",
  "source_path": "apps/reports/flows/weekly_digest.nd",
  "kind_hint": "flow-graph",
  "owner_class": "first-party-app",
  "capabilities": ["memory.read"] }
```

`_load_manifest_declarative_extensions` reads `source_path`, then calls
`register_nodus_workflow(..., db=None)` at boot (DB persistence for declarative
entries is the manifest itself — they re-register every boot from the `.nd` file).

## 5. Workflow kinds (as built — RTR-1a)

| `kind` | Source shape | Compilation | Use |
|---|---|---|---|
| `flow-graph` | A native Nodus `workflow { step X after Y {…} }` / `goal {}` block | `compile_nodus_flow()` parses the workflow AST (no execution) and extracts its step dependency DAG `{workflow_name, execution_kind, steps, start, edges, end}` for validation + observability | Multi-step orchestration with logic, deps, parallelism, shared state, retries, checkpoints — all native to nodus-lang (4.x then; 6.7.0 today) |
| `script` | One arbitrary `.nodus` program | None — run as-is | Self-contained Nodus logic; on-ramp for arbitrary app workflows |

Both register identically through one surface and run via the canonical
`nodus_execute` flow (PersistentFlowRunner → FlowRun + SystemEvent). `script`
runs its source as-is; `flow-graph` runs its `workflow{}`/`goal{}` source with a
`run_workflow(<name>)` / `run_goal(<name>)` invocation appended, so nodus executes
the steps in dependency order. The extracted DAG is stored as workflow metadata.

**A failed step fails the run (DEC-149).** nodus reports a step failure in what
`run_workflow`/`run_goal` *returns*, and the script itself carries on. For a
`flow-graph` the runtime checks that value and throws, so the `FlowRun` is `failed`
and the error names the step. A step declared `with { allow_failure: true }` does not
fail the run. A `script` that calls `run_workflow` itself owns the check: read
`result["failed"]`, or the run is recorded as a success.

> **RTR-1a — RESOLVED.** The original design routed `flow-graph` through a
> `flow.step()` host-object DSL that collided with nodus-lang 4.0.5's reserved
> `step` keyword (and host-object method calls are unsupported in 4.x). RTR-1a
> adopts nodus-lang's **native `workflow {}` / `goal {}` construct** instead:
> `compile_nodus_flow` now parses that construct and extracts the step DAG;
> execution is delegated to nodus's own workflow runner (inside AINDY's
> `nodus_execute`/FlowRun envelope). The retired `flow.step()` node-wiring intent
> is already covered by `register_dynamic_flow` (data-only DAGs of registered
> nodes), so nothing is lost. Both kinds are fully working.

### As-built deltas from the original §4 design

Two refinements landed during implementation (kept here for accuracy):

- **Gating mirrors `register_dynamic_flow`** (owner-class validation +
  `derive_structured_extension_provenance`), **not** an
  `INPROC_CAP_REGISTER_NODUS_WORKFLOW` in-process capability. The in-process caps
  gate the imperative `registry.register_*` bootstrap surfaces; source/data
  registration (like `register_dynamic_flow`) uses owner-class gating, which also
  works on the boot-rehydration and HTTP paths where no bootstrap context exists.
- **`flow-graph` does not register a `FLOW_REGISTRY` flow dict.** Native workflows
  self-orchestrate; both kinds execute through the shared `nodus_execute` flow.
  The extracted DAG is metadata only (`_NODUS_WORKFLOWS[name]["graph"]`).

## 6. Storage and versioning — `nodus_workflows` table

A new runtime ORM model under `AINDY/db/models/nodus_workflow.py`, mirroring
`dynamic_flows` but storing **source, not the flow dict**:

| column | type | note |
|---|---|---|
| `id` | UUID PK | `default=uuid.uuid4` |
| `name` | String, unique, indexed | selection key |
| `is_active` | Boolean | soft-delete / supersede |
| `source` | Text | the `.nd` artifact — durable truth |
| `kind` | String(16) | `flow-graph` \| `script` |
| `version` | String | app label or short content hash |
| `content_hash` | String(64), indexed | SHA-256 of source; cache + version key |
| `capabilities` | JSON | declared capability scope |
| `owner_class` | String | extension owner class |
| `provenance` | JSON | `derive_structured_extension_provenance` output |
| `created_by` | String, nullable | audit |
| `created_at` / `updated_at` | DateTime(tz) | audit |

This is a change under `AINDY/db/models/` → **schema-contract protocol applies**
(CLAUDE.md): bump `SCHEMA_CONTRACT_VERSION`, regenerate baseline, update the two
`test_runtime_schema_contract.py` assertions. Versioning that `nodus_script_store`
lacks comes free: a new version is a new `content_hash` row; `is_active` selects
the live one. A future runtime Alembic migration (`0006_*`) adds the table; blank-DB
bootstrap is automatic from ORM metadata.

## 7. Boot rehydration

A new startup step (next to the `dynamic_flow` load and
`core/flow_run_rehydration.rehydrate_waiting_flow_runs`): load active
`nodus_workflows` rows and **re-register each** (re-parse/validate source, restore
the in-memory `_NODUS_WORKFLOWS` entry). Deterministic and source-driven.
Runtime-only boot
finds zero rows → no-op; app-profile boot rehydrates app-owned workflows. Failures
are logged per-workflow and never abort boot (mirrors the dynamic-flow loader).

## 8. Execution path (reuses the canonical pipeline)

Selecting a registered workflow by name runs it through the **existing** path —
no new execution machinery:

```
select by name → FLOW_REGISTRY[name] → PersistentFlowRunner
  → nodus.execute node(s) → FlowRun + SystemEvent(source="nodus") on trace_id
```

Live Nodus VM runs already participate in the canonical `FlowRun` / `SystemEvent`
pipeline (verified) — this surface only adds the *registration + selection* layer
in front of it. Agent-plan → workflow (Phase 2) becomes: compile the plan to an
`.nd`, `register_nodus_workflow(..., kind="script")`, run by name.

### 8.1 Reaching app tools from a native workflow — `capability_token` (FR-5a)

A workflow whose `.nd` calls `call_tool("<app tool>", args)` needs a **scoped capability
token**, or the call is refused fail-closed (`"tool execution requires a capability
token"`). `run_nodus_workflow` exposes two paired parameters for this:

```python
run_nodus_workflow(
    name, *, db, user_id,
    input_payload=None, error_policy="halt", trace_id=None, initial_state=None,
    capability_token=None,   # a token minted via capability_service.mint_token
    run_id=None,             # the run_id that token was minted for (REQUIRED with a token)
)
```

- The token binds to `run_id` + `user_id` (`validate_token`), so **both must be supplied
  together** — a `capability_token` without a matching `run_id` raises `ValueError`.
- They are threaded into flow state as `execution_token` / `agent_run_id` — the **same keys
  the agent path uses** — so the `nodus.execute` node hands them to the `call_tool` seam and
  `execute_tool` enforces the token per tool (validity/expiry/hash, granted tools, required
  capabilities ⊆ allowed). Enforcement is unchanged; this only makes the seam reachable from
  the public entry point.
- The token rides in flow state / context **only** — never the script namespace.
- `initial_state` is merged into flow state here too (it was previously dropped).

**Caller recipe (app side):** pick a `run_id`, `mint_token(run_id, user_id, plan, db,
approval_mode, …)` with a plan granting the tools the `.nd` calls (e.g. `reasoning.evaluate`),
then `run_nodus_workflow(name, …, capability_token=token, run_id=run_id)`.

### 8.2 Reaching app syscalls from a native workflow — `sys()` (FR-5b)

A workflow may also reach app logic via `sys("sys.v1.<app syscall>", payload)`. App domains
register these into the kernel `SYSCALL_REGISTRY` (via `kernel.syscall_registry.register_syscall`
with a real `capability` + `input_schema`) from each app's `bootstrap()`. In the Nodus worker
subprocess, that registration only happens once `load_plugins()` has run — and the worker's
`sys()` seam now triggers it: `nodus_worker.dispatch_worker_syscall` calls `_ensure_tools_loaded()`
(the worker's plugin-load entry point) before dispatching, so app syscalls resolve instead of
returning `"Unknown syscall"`. This is lazy (only when `sys()` is used) and enforcement is
unchanged — the app syscall's declared capability is granted per-dispatch via
`_infer_dispatch_capability` (e.g. `get_kpi_snapshot` → `analytics.read`) and enforced by the
dispatcher. `call_tool` + `capability_token` (§8.1) and `sys()` are both supported paths;
choose `call_tool` for tool-shaped app logic, `sys()` for domain syscalls.

## 9. Consolidation — no fourth mechanism

This surface **subsumes** today's three half-mechanisms:

- `nodus_script_store` (`AINDY/platform_layer/nodus_script_store.py`) — name-keyed
  source blobs, **no versioning** → folded into `nodus_workflows` (versioned).
  `POST /platform/nodus` upload becomes a thin wrapper / deprecated alias.
- `compile_nodus_flow` (`nodus_flow_compiler.py`) — becomes the `flow-graph`
  compile step (unchanged, now invoked through the surface).
- `register_dynamic_flow` (`flow_registry.py`) — **kept** for pure data-only DAGs
  of pre-registered nodes; Nodus workflows are the superset that adds conditional
  routing via source. The two coexist; the doc cross-links them.

**Trace path: DROPPED (RTR-1 close, 2026-07-07).** The `NodusTraceEvent` model,
its reader service, the `GET /platform/nodus/trace/{trace_id}` route, and the CLI
`trace` surface were **removed** (Alembic `0009` drops the table). The writer
`_flush_nodus_traces()` never had a call site and the worker produced no per-fn
records, so no row was ever written. Phase 3's "wire-or-drop" decision resolved to
**drop**: workflow runs already emit canonical `SystemEvent`s (`source="nodus"`)
linked into the `EventEdge` causal graph (RTR-7), which the per-function table
only duplicated at finer grain. Observability surface:
`GET /platform/observability/execution_graph/{trace_id}`.

## 10. Capability, ownership, provenance

Identical to `register_dynamic_flow`: `owner_class` validated via
`validate_extension_owner_class`; provenance via
`derive_structured_extension_provenance`. *(The design's in-process capability
`INPROC_CAP_REGISTER_NODUS_WORKFLOW` was not built; see the banner.)* The workflow's own `capabilities` list is
recorded for downstream enforcement when nodes dispatch syscalls (the dispatcher
already enforces `SyscallContext.capabilities`).

## 11. Phasing

- **Phase 1 — DONE (RTR-1 closed 2026-07-07):** `register_nodus_workflow`
  (imperative + declarative), `nodus_workflows` table + schema-contract bump +
  Alembic `0006`, boot rehydration, run-by-name, both kinds, capability/provenance
  gating, tests, this contract finalized. **No agent changes.**
- **Phase 2 — built, opt-in:** agent-plan → `.nd` mapping + VM-backed agent adapter
  (`AINDY_AGENT_EXECUTION_BACKEND=nodus_vm`). `AGENT_FLOW` is still the default; not retired.
- **Phase 3 — roadmap:** managed bytecode cache keyed on `content_hash` (replaces the stale
  path+mtime `.nbc`); ~~wire-or-drop `NodusTraceEvent`~~ **resolved to drop
  (2026-07-07, RTR-1 close)**; version rollback API.

## 12. Test plan (Phase 1)

- Unit: `register_nodus_workflow` happy path (both kinds); duplicate-without-overwrite
  rejection; owner-class denial for external-third-party; validator rejects bad
  `kind` / empty source / bad name; content-hash + version derivation.
- Persistence: upsert into `nodus_workflows`; boot rehydration recompiles source
  into `FLOW_REGISTRY` and the workflow runs by name (real Postgres in the
  integration tier).
- Manifest: a declarative `nodus-workflow` entry registers at `load_plugins` time
  (mirror `test_extension_ownership.py`).
- Execution: registered `script` workflow runs via `nodus.execute` and emits
  canonical `FlowRun` + `SystemEvent(source="nodus")`.

## 13. Implementation file-touch list

| File | Change |
|---|---|
| `AINDY/runtime/nodus_workflow_registry.py` *(as built)* | `register_nodus_workflow` and the run / list / delete / rehydrate functions |
| `AINDY/platform_layer/registry.py` | manifest `nodus-workflow` dispatch in `_load_manifest_declarative_extensions` (the planned `INPROC_CAP_*` was not built) |
| `AINDY/platform_layer/registry_contracts.py` | `validate_nodus_workflow` |
| `AINDY/db/models/nodus_workflow.py` | new `NodusWorkflow` ORM model |
| `AINDY/db/schema_contract.py` + baseline + `test_runtime_schema_contract.py` | schema-contract bump |
| `alembic/versions/0006_nodus_workflows.py` | additive table migration (idempotent, table-existence-guarded) |
| `AINDY/startup.py` | boot rehydration step |
| `AINDY/platform_layer/nodus_script_store.py` + `POST /platform/nodus` | deprecate/wrap onto the new surface — **not done** (`NODUS-SCRIPT-STORE-1`) |
| `tests/unit/`, `tests/integration/` | per §12 |

---

**Related:** `TECH_DEBT.md` RTR-1 · `DB_OWNERSHIP_CONTRACT.md` ·
`NODUS_DEVELOPER_GUIDE.md` · `SYSCALL_REFERENCE.md`.
