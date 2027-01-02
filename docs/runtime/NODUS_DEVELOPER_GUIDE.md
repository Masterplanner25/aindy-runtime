---
title: "Nodus Developer Guide"
api_version: "1.0"
last_verified: "2026-12-26"
status: current
owner: "platform-team"
---

# Nodus Developer Guide

This guide is for developers writing Nodus scripts that run inside A.I.N.D.Y. It covers the
runtime-injected context, every available built-in function, WAIT/RESUME semantics, error
handling, and practical examples.

For the full Nodus language syntax, types, and stdlib reference see the `nodus-lang` package
documentation. A.I.N.D.Y. pins **nodus-lang == 6.7.0** (see §8; *corrected 2026-12-26: this
line said 4.2.0*).

> **Re-verified 2026-12-26** against `runtime/nodus_worker.py` and
> `nodus/runtime/memory_bridge.py`.
> - **Still true:** WAIT/RESUME (§4) and the injected globals (§2).
> - **Wrong signatures (§3.2):** the memory host functions take a **fixed** number of
>   arguments, and `remember`'s order is `(content, node_type, tags)`. As printed, the §7.1 and
>   §7.2 examples would fail: one passes the wrong arity, and both use `node_type` `"execution"`,
>   which the node-type check refuses.
> - **Not deferred:** guest memory writes **commit immediately**, not after the script
>   (NODUS-MEMORY-IMMEDIATE-1).
> - **Also corrected:** the quota env var names; the guest filesystem bound; the version pins.

---

## 1. Execution model

Nodus scripts run in a subprocess launched by `nodus_worker.py`. The subprocess:

1. Receives the script source, initial state, memory context, and input payload via stdin.
2. Compiles and runs the script with a set of injected globals and host functions.
3. Writes a JSON result envelope to stdout: `{status, output_state, memory_writes, emitted_events, error}`.

Scripts are **not** long-running processes. Each invocation runs to completion (or to a WAIT
suspension) and exits. State is carried forward between invocations via the flow's `output_state`.

### 1.1 What a script may not do (GUEST-CONFINE-1)

A script is treated as **submitted content, not first-party code**, so the VM is constructed with
three host capabilities denied. These builtins are registered as blocked stubs and any call fails
with a `SandboxError` naming the flag:

**31 builtins are denied in total** — every one verified blocked by driving the real worker
(2026-08-15), not inferred from the flags:

| Denied | Count | Builtins affected | Flag |
|---|---|---|---|
| Subprocess execution | 7 | `subprocess_run`, `subprocess_shell`, `subprocess_spawn`, `subprocess_spawn_shell`, `subprocess_shell_quote`, and the `_async` variants of run/shell | `allow_subprocess=False` |
| Network access | 18 | `http_get`, `http_post`, `http_put`, `http_patch`, `http_delete`, `http_head`, `http_request`, `http_stream`, `http_sse`, `http_options_verb`, and the nine `_async` variants | `allow_network=False` |
| Host environment | 6 | `env_get`, `env_has`, `env_list`, `env_list_keys`, **`env_set`**, **`env_unset`** | `allow_env=False` |

Note the **writes** in the last two rows — `env_set` / `env_unset` mutate the host environment
and `subprocess_spawn` starts a detached process. The earlier version of this table listed only
`env_get` and trailed off in an ellipsis, which understated what is denied.

**Checking whether a builtin is blocked?** Call it with its real arity. A bare `http_get()` returns
an *arity* error, not a `SandboxError` — which looks like the guard is absent when it is not.

Filesystem access is confined separately. *Corrected 2026-12-26:* `allowed_paths` is **not** the
working directory. The worker passes a **per-execution scratch root** explicitly (never
`os.getcwd()`, which in Docker is `/home/aindy` and holds `alembic/`). That also makes
`NODUS_ALLOWED_PATHS` inert (`SANDBOX_CONTRACT.md` invariant 4). Note the demonstrated escape that
prompted this went *through subprocess*, which is not subject to the path check at all.

**Code a script hands to nodus's own tools runs under the same denials** (`GUEST-CONFINE-2`).
`tool_call("nodus_execute", {"code": ...})` reaches nodus's built-in evaluator, not the runtime's
tool registry (that is `call_tool`). Through nodus-lang 6.2.x it ran the code with nodus's CLI
defaults, so the three denials above did not apply to it. From runtime 2.44.0 (nodus-lang 6.4.0)
the inner program inherits the caller's VM authority and is refused exactly as the script itself
would be.

**This is not a restriction you can lift from a script, and there is no env var for it.** A global
switch would re-open the boundary for every run at once. Per-execution environment declaration
shipped under `EXEC-ENV-BIND-1` (closed 2026-09-13): an `ExecutionEnvironmentSpec` may only
**narrow** the guest floor, never widen it.

**Do this instead.** The denial is on the *raw ambient* capability, not on the capability itself —
what a script loses is the unmediated path. Reach the same effects through the gated seams, which
carry capability checks, the effect ledger and quota accounting:

- **Outbound calls / side effects** → `call_tool("<tool>", {...})`, which enforces the run's scoped
  capability token (§3).
- **Runtime capabilities** → the bare `sys("<syscall>", {...})` builtin (§3, and note §3.4 — the
  idiomatic `import "std:sys"` does *not* reach A.I.N.D.Y.'s dispatcher).
- **Configuration a script needs** → pass it in via flow state or `input_payload` rather than
  reading host env.

---

### 1.2 A script started with an API key holds the key's scopes (DEC-161)

When an API key or an MCP sign-in starts a script, each call the script makes is checked against those scopes,
by the map `POST /platform/syscall` uses (`auth/api_key_auth.py::DISPATCH_CAPABILITY_SCOPES`). It applies to a
script started by a script too, and to one that waits, runs on a schedule or runs in a background job: the run, job or
schedule keeps the scopes it was created with.

| The script uses | The key needs |
|---|---|
| `sys("sys.v1.memory.read" / "search" / "list" / …)`, `recall`, `recall_from`, `recall_all`, `suggest`, `memory_context` | `memory.read` or `memory.write` |
| `sys("sys.v1.memory.write")`, `remember`, `record_outcome`, `share` | `memory.write` |
| `sys("sys.v1.memory.delete")` | `memory.delete` |
| `sys("sys.v1.event.emit")`, `emit` | `event.emit` |
| `sys("sys.v1.execution.get")` | `execution.read` |
| `sys("sys.v1.flow.run")` | `flow.execute` |
| Any other syscall, including an app's own | `platform.admin` |

- **`sys(...)`** answers a refusal with an error envelope, `failure_class: permission`.
- **A memory function** ends the script with a `Permission denied` error that names the scope.
- **`memory_context`** is empty without the scope.
- **`emit`** still runs, but without `event.emit` none of the run's native events are recorded, nodus's own workflow
  events included.

A signed-in session's scripts, and workflows an app starts itself, are not limited. `AINDY_SCRIPT_CALLER_LIMIT=0`
turns the check off.

## 2. Injected globals

Every script receives the following read-only globals from the flow context. Access them
directly as variables — no import needed.

| Global | Type | Description |
|--------|------|-------------|
| `state` | map | Current flow state (key-value pairs from prior nodes). Mutable via `set_state`/`get_state`. |
| `memory_context` | map | Snapshot of memory keys pre-loaded for this execution. |
| `input_payload` | map | Input values passed when the flow was submitted. |
| `user_id` | string | Authenticated tenant ID for this execution. |
| `execution_unit_id` | string | Unique ID for this execution unit (matches `AgentRun.id` or flow run ID). |
| `trace_id` | string | Observability trace ID propagated from the caller. |

```nd
print("Running as user: " + user_id)
print("Execution: " + execution_unit_id)

let topic = input_payload["topic"]
let prior_result = get_state("prior_result")
```

---

## 3. Built-in functions

These functions are injected into every script by the runtime. No import needed.

### 3.1 State

| Function | Returns | Description |
|----------|---------|-------------|
| `set_state(key, value)` | nil | Write a value into the flow's output state. Persisted when the script exits. |
| `get_state(key)` | any | Read a value from the current state map. Returns nil if the key is absent. |

```nd
set_state("analysis_result", "processed")
let prev = get_state("prior_step_output")
```

### 3.2 Memory

*Corrected 2026-12-26.* Each function is registered with a **fixed arity** (`register_function(…,
arity=N)`). Pass every argument, using `nil` for one you don't want; there are no optional
trailing arguments. The table used to show optional arguments, a `significance` parameter, and a
`"execution"` default, which `VALID_NODE_TYPES` refuses.

| Function | Signature (arity) | Description |
|----------|-----------|-------------|
| `remember` | `remember(content, node_type, tags)` (3) | Write a memory node for the current user. **Note the order: `node_type` before `tags`.** `node_type` `nil` → `"insight"` (valid: `decision`, `outcome`, `insight`, `relationship`). No `significance`. Returns the new node's **id** (string), or `nil` if the write failed. |
| `recall` | `recall(query, tags, limit)` (3) | Retrieve memory nodes by tag match and/or semantic query. `limit` `nil` → 3, capped at 50. Returns a list of node dicts. |
| `recall_from` | `recall_from(agent_namespace, query, tags, limit)` (4) | Recall nodes associated with a specific agent. |
| `recall_all` | `recall_all(query, tags, limit)` (3) | Recall across all agents for this user (`limit` `nil` → 5). |
| `share` | `share(node_id)` (1) | Mark a memory node as shared. Returns a bool. |
| `suggest` | `suggest(query, tags, limit)` (3) | Suggestions from past successful outcomes. |
| `record_outcome` | `record_outcome(node_id, outcome)` (2) | Record whether a recalled node helped: `outcome` `"success"` scores 1.0, anything else 0.0. |

```nd
// Write a memory node — (content, node_type, tags)
let node_id = remember("User prefers concise summaries", "insight", ["preference", "ux"])

// Read back related memories
let nodes = recall("user preferences", ["preference"], 3i)
let first = nodes[0]
print(first["content"])
```

*Corrected 2026-12-26 — memory writes are **not** deferred.* This said writes are collected and
committed after the script succeeds, so a failing script persists nothing. In fact `remember`
(and `record_outcome`) **commit immediately**, each on its own short-lived session
(`AINDYMemoryBridge`, `dao.save(commit=True)`). **A script that fails after a `remember` keeps
that node.**

Under a crash continuation (DUR-2c) or `AINDY_MEMORY_IDEMPOTENCY`, a re-run *replays* the
original node instead of writing a duplicate. That is dedup, not atomicity. The worker's
deferred-write machinery (`DeferredMemoryBuiltins`, `_remember_factory`) exists, but it has never
been registered, so the `memory_writes` the worker reports is always empty.
NODUS-MEMORY-IMMEDIATE-1 tracks that. Until it is resolved, treat each `remember` as a committed
effect, and put it after the point where the script can fail.

### Agent tools — `call_tool` (RTR-1 Phase 2a)

| Function | Signature | Description |
|----------|-----------|-------------|
| `call_tool` | `call_tool(tool_name, args)` or `call_tool(tool_name, args, step_index)` | Execute a registered AINDY agent tool with capability-token enforcement. Returns `{success, result, error}`. The optional third argument is the plan step index; compiled agent plans pass it and the runtime then records the step durably as it completes and replays it on a crash continuation (`replayed: true` on the result). A hand-written script normally omits it. |

```nd
let r = call_tool("send_email", { to: "x@example.com", subject: "hi" })
if (r["success"]) {
    print(r["result"])
} else {
    print(r["error"])
}
```

`call_tool` is the capability-enforced bridge from the Nodus VM to AINDY's tool
registry (`execute_tool`). It is **fail-closed**: the run must carry a scoped
capability token (e.g. an agent run's `capability_token`), or the call is refused
before reaching the tool. With a token, the same `check_tool_capability` checks
apply as for the Python agent path (token validity/expiry/hash, `granted_tools`,
required capabilities ⊆ allowed).

> **Do not use `action tool "x"`** to reach AINDY tools. The native nodus-lang
> `action tool` / `tool_call` construct lowers to nodus's own built-in stub
> registry (4 self-tools, **no capability enforcement**) and **cannot be
> overridden**. Always call `call_tool(...)` for AINDY tools.

### 3.3 Memory stdlib

For more structured memory operations, import the bundled memory stdlib:

```nd
import "memory" as memory

let results = memory.recall_from("agent-abc", "authentication flow", ["auth"], 5)
let shared  = memory.recall_all("user onboarding", nil, 10)
memory.share("node-id-here")
```

`memory.recall_from`, `memory.recall_all`, and `memory.share` are backed by the same
`AINDYMemoryBridge` as the top-level built-ins.

### 3.4 Syscall dispatch

```
sys(syscall_name, payload)  →  response envelope
```

`sys` is the gateway to all A.I.N.D.Y. platform capabilities from inside a Nodus script.
It calls `SyscallDispatcher.dispatch()` synchronously and returns the standard response
envelope:

```nd
let result = sys("sys.v1.memory.read", {"query": "authentication flow", "limit": 3})

if (result["status"] == "success") {
    let nodes = result["data"]["nodes"]
    print("Found: " + str(len(nodes)))
} else {
    print("Error: " + result["error"])
}
```

**The syscall never throws.** A failed dispatch returns `{status: "error", error: "...", data: nil}`.
Always check `result["status"]` before accessing `result["data"]`.

> **⚠ Use the bare `sys(...)` builtin — do NOT `import "std:sys"` (NODUS-SYS-SURFACE-1).**
> nodus-lang ships a `std:sys` stdlib module whose `sys.call(name, payload)` looks equivalent
> but resolves to nodus's *native* `syscall` builtin — an in-process, ephemeral 4-syscall stub
> with **no capability enforcement, quota, idempotency, or persistence**. It never reaches
> A.I.N.D.Y.'s dispatcher. Under aindy-runtime that path is **guarded to fail loud**: a script
> that calls `syscall(...)` (directly or via `import "std:sys"`) errors with
> *"std:sys is not routed to the AINDY syscall dispatcher … use the bare `sys("<name>", <payload>)`
> builtin"*. Only the bare `sys(...)` builtin documented above reaches the real dispatcher.

See [SYSCALL_REFERENCE.md](./SYSCALL_REFERENCE.md) for the full list of available syscalls,
their payloads, and their return shapes.

---

## 4. Suspending a flow (WAIT / RESUME)

A script can suspend the enclosing flow and wait for an external event before continuing.
**The guest wait is `await_event(event_type, schema)`** (DEC-017, 2026-09-16):

```nd
// Halts the script HERE on the first run; the flow enters "waiting".
// On the resumed run the same call RETURNS the delivered payload.
let approval = await_event("user.response.received", {
    "required": ["text"], "properties": {"text": {"type": "string"}}
})
print("User said: " + approval["text"])
```

Pass `nil` as the second argument for an untyped wait (`await_event("x", nil)` — the arity is
fixed by nodus). With a schema, a resume whose payload does not satisfy it is refused with 422 and
the run stays waiting (§4's typed waits, `WAIT-TYPED-CONTRACT-1`).

**Why `await_event` and not `wait`:** `wait` is a reserved nodus built-in (coroutines) and cannot
be registered over — the same trap `NODUS-SYS-SURFACE-1` records for `sys`. **How it halts:** the
function sets the wait keys and raises; nodus reports a host-function exception as a script
error, but the worker checks the wait flag before it looks at `ok`, so the run is reported
`waiting` with the script stopped exactly at the call.

**The wire contract underneath is three state keys**, which a script may still set directly
(this is what `await_event` does for you):

```nd
set_state("nodus_wait_requested", true)
set_state("nodus_wait_event_type", "user.response.received")
set_state("nodus_wait_resume_schema", {"required": ["text"]})   // optional
// …the script keeps running after these; make them the last thing it does.
```

On resume via `POST /platform/flows/runs/{run_id}/resume`, the payload is available in state
under `nodus_received_events`. **On 2.13.0 and earlier it was not — through any path**
(`NODUS-RESUME-BRIDGE-1`, fixed 2026-09-13): the WAIT step's output patch, which carries
`nodus_wait_event_type`, was recorded in `flow_history` but never merged into the run's state,
so the bridge that populates `nodus_received_events` on re-entry found no pending wait type and
skipped. The script re-ran, saw nil, and waited again. The runner now merges WAIT patches
(`runner_steps._MERGED_STATUSES`), and the shape below is what runs. A wake **without** a
payload — the event bus, `sys.v1.event.emit` — still re-runs the script with nothing to hand
it; since the fix that case logs a WARNING (`Resumed WITHOUT a payload`) instead of re-waiting
silently.

```nd
// On the second execution (after resume):
let received = get_state("nodus_received_events")
if (received == nil) {
    // first run — do the pre-wait work, then suspend
} else {
    let event_payload = received["user.response.received"]
    print("User said: " + event_payload["text"])
}
```

**The script runs again from the top.** It does not continue from the wait: on the resumed run
everything BEFORE `await_event()` runs again, then the call returns. It does **not** get its
prior `set_state` values back — a re-run starts with an empty namespace plus
`nodus_received_events` (DEC-012: seeding the prior state back would re-apply phase 1's effects
on every re-run; what the script set before it parked is readable on the waiting run's
`nodus_output_state`, not handed back). **So guard phase-1 effects** with the branch above
(`if (get_state("nodus_received_events") == nil)`) unless they are mediated and deduplicated
(DUR-1/2) — `await_event` makes the wait linear, not the effects idempotent.

**Reading back what you saved: `prior_state(key)`** (DEC-135, 2.39.0). The namespace stays empty, but
a resumed script can ask for what this node saved with `set_state` before it parked, in any earlier
run: `prior_state(key)` returns it, or `nil` on a first run and for a key never saved. Keys saved in
earlier parks are kept until the node finishes, even if a later run does not save them again; the
runtime's own keys (`nodus_*`, `__*`) are never handed back. The value is a copy, so to carry
progress forward, save it again. This is how a loop picks up where it left off instead of
repeating every earlier step on every wake:

```nd
let done = prior_state("batches_done")
if (done == nil) { done = 0i }          // `0i` is an integer; a bare `0` is a float in nodus
// ... do batch number `done`, once ...
set_state("batches_done", done + 1i)
let next = await_event("batch." + str(done), nil)   // a distinct name per iteration
```

Use a **distinct event name per iteration**: `await_event` returns at once for a name already in
`nodus_received_events`, so a loop that waits on one name parks only the first time.

**A wait with its own deadline: `await_event_for(event_type, schema, seconds)`** (DEC-136, 2.39.0).
`await_event` fails the run when the flow's wait deadline passes (`WAIT_TIMEOUT`, 30 minutes by
default). `await_event_for` parks the same way but sets **this wait's** deadline, and when it passes
the run is resumed, not failed: the same call returns `{"timed_out": true, "deadline": "<ISO-8601>"}`
instead of a payload. If the event arrives first you get its payload, as with `await_event`. With a
name nothing will ever emit, it is a durable sleep that survives restarts:

```nd
let done = prior_state("batches_done")
if (done == nil) { done = 0i }
// ... ask batch `done` ...
set_state("batches_done", done + 1i)
if (done + 1i < 9i) {
    let r = await_event_for("resolution.batch." + str(done), nil, 60i)   // sleep a minute
}
```

- `seconds` is a number from 1 to 30 days (2,592,000), rounded up; outside that the script fails.
- **Precision is about 15 seconds**: a scheduler job checks for due deadlines on that interval.
- A typed wait (`schema` not `nil`) still accepts its own timeout marker; only callers' payloads are
  checked against the schema.
- If the event and the deadline land in the same window, either may be the one you get: check
  `r["timed_out"]`.
- Nothing changes for `await_event`. The per-wait deadline also answers a longer wait than the flow's
  default, without raising it for every workflow.

### Declaring what may resume you (`nodus_wait_resume_schema`)

A resume payload is **checked, not trusted** (`WAIT-TYPED-CONTRACT-1`, 2026-09-15). Set a third
key beside the two above and the runtime refuses any resume whose payload does not satisfy it —
**before** the payload is injected or the run is woken, so the run keeps waiting and the caller
gets **422** with the validator's errors:

```nd
set_state("nodus_wait_requested", true)
set_state("nodus_wait_event_type", "review.approved")
set_state("nodus_wait_resume_schema", {
    "required": ["reviewer", "approved"],
    "properties": {"reviewer": {"type": "string"}, "approved": {"type": "boolean"}}
})
```

The dialect is the syscall registry's own (`required` + `properties[<name>].type`; types
`string | integer | number | boolean | object | array`) and the validator is the one
`SyscallDispatcher.dispatch()` applies to syscall inputs — deliberately, so the gate on outside
data is no looser than the gate on a syscall. Without the key the wait is **untyped** and behaves
exactly as before: any payload is accepted. Why declare one: the phase-2 branch above reads
`event_payload["text"]`; an untyped resume with `{}` is accepted, the wait is consumed, and the
script fails on its re-run — the malformed resume is not refused at the door, it destroys the
run one step later. A declaration moves that refusal to the door. Adoption is visible on
`aindy_flow_resume_payload_total{outcome="accepted|rejected|untyped"}`.

The WAIT/RESUME cycle:
1. Script calls `await_event("event.name", schema)` — or sets `nodus_wait_requested = true` and `nodus_wait_event_type = "event.name"` directly and exits.
2. Runtime suspends the `FlowRun` (`status → waiting`) and registers a scheduler wait keyed on
   the event name **and the run's `trace_id` as `correlation_id`**.
3. Something resumes it. Two paths exist and they are **not equivalent**:
   - **`POST /platform/flows/runs/{run_id}/resume`** with `{"event_type", "payload"}`
     (`platform.admin`) — injects the payload into **that run's** state (`route_event` with
     `run_id`), then publishes a wake scoped to that run on every instance. **This is the only
     path that delivers a payload.** (Until 2026-09-13 it injected into, and woke, every run
     waiting on the event name, any tenant — `RESUME-FANOUT-UNSCOPED-1`.)
   - **`sys.v1.event.emit`** / anything that calls `EventBus.publish_event` — re-enqueues the run
     through a zero-argument callback. **No payload crosses the bus.** The re-run script finds
     `nodus_received_events` absent, re-requests the wait, and the run parks again. It also only
     matches if the emit carries no `correlation_id` or the same one the wait registered — an
     emit from an unrelated request carries its own `trace_id` and is skipped. (One rule on
     every instance since 2026-09-15, `WAIT-PAYLOAD-PATH-1`: the resume route's wake names the
     run and is never vetoed by correlation — including a `correlation_id` key inside your own
     payload, which until then silently vetoed its own wake after injecting.)
   - **The bus never carries a payload, by design.** The payload's home is the run's row,
     written and committed before the wake; that is what lets whichever instance claims the run
     read it back after a restart. Anything that wants to deliver a payload writes the row and
     wakes by run id — the resume route is the reference shape.
4. The scheduler re-enqueues the flow; the `nodus.execute` node runs the script again.
5. On the route path, the payload is in `state["nodus_received_events"]["event.name"]`.

---

## 5. Error semantics

### Stdlib errors

Stdlib functions that can fail return **err records** rather than throwing:

```nd
import "std:fs" as fs
let result = fs.read("data.json")
if (type(result) == "error") {
    print("Failed: " + result["message"])
    // result["kind"] is "io_error", "parse_error", etc.
} else {
    print(result)
}
```

### Syscall errors

`sys()` wraps all failures in the response envelope — it never throws:

```nd
let r = sys("sys.v1.memory.write", {"content": ""})
if (r["status"] != "success") {
    print("Syscall failed: " + r["error"])
}
```

### Unhandled exceptions

Any unhandled exception in the script causes the worker to exit with
`{status: "failure", error: "<exception message>"}`. The flow node is marked failed.
Use `try/catch` for recoverable errors; let genuine programming errors propagate so
they appear in the execution log.

### Per-node execution limits

*Corrected 2026-12-26.* The env var names in this table were wrong, and so was the per-node
framing. The caps are `ResourceManager`'s (`OS_ISOLATION_LAYER.md` §3):

| Limit | Default | Env var override |
|-------|---------|-----------------|
| Syscalls per execution unit | 100 | `AINDY_QUOTA_MAX_SYSCALLS` |
| Wall-clock time per execution unit | 5 minutes | `AINDY_QUOTA_CPU_MS` (the name is kept for compatibility; it measures wall time) |
| Guest script run time | 30 s | `AINDY_NODUS_MAX_EXECUTION_MS` (or the payload's `max_execution_ms`) |
| Guest memory | — | `AINDY_NODUS_MAX_MEMORY_MB` (SYSMAX-3 guest half) |

**Whose budget a guest `sys()` call charges:** with run-scoped quota (`AINDY_RUN_SCOPED_QUOTA`,
default on since 2026-10-04, DEC-095), a guest's `sys()` calls and every dispatch under an
agent run accrue on the **run's** execution unit. So the 100-syscall cap applies to the run,
and splitting the work across nodes or across a WAIT does not start a fresh budget. A unit over
its cap is refused with `RESOURCE_LIMIT_EXCEEDED`.

---

## 6. Type quick-reference (nodus-lang 5.13.0; spot-checked on 6.6.1)

| Value | `type()` result |
|-------|----------------|
| `42` | `"number"` (float) |
| `42i` | `"int"` |
| `"hello"` | `"string"` |
| `true` / `false` | `"bool"` |
| `nil` | `"nil"` |
| `[1, 2]` | `"list"` |
| `{"key": "val"}` | `"map"` (string keys) |
| `{field: val}` | `"record"` (bare-identifier keys) |
| err records | `"error"` |

Check stdlib return values with `type(result) == "error"` before accessing their fields.

There is **no conditional expression**: neither `c ? a : b` nor `if` used as an expression
parses (checked on nodus-lang 6.6.1). Assign inside an `if` statement instead.

---

## 7. Examples

### 7.1 Read, process, write back to memory

```nd
// Read recent memories about the user's project
let nodes = recall("project status", ["project"], 5)

let summary = ""
let i = 0i
while (i < len(nodes)) {
    summary = summary + nodes[i]["content"] + "\n"
    i = i + 1i
}

// Store the aggregated summary — (content, node_type, tags)
remember(summary, "insight", ["project", "summary"])
set_state("summary", summary)
```

### 7.2 Dispatch a syscall and use the result

```nd
// Write a memory node via syscall (alternative to remember())
let write_result = sys("sys.v1.memory.write", {
    "content":   "Agent completed onboarding step 3",
    "tags":      ["onboarding", "agent"],
    "node_type": "outcome"
})
// Corrected 2026-12-26: this passed node_type "execution" (refused) and "significance"
// (ignored by the handler). See SYSCALL_REFERENCE.md.

if (write_result["status"] == "success") {
    let path = write_result["data"]["path"]
    set_state("last_memory_path", path)
}
```

### 7.3 Submit a background job

```nd
let r = sys("sys.v1.job.submit", {
    "task_name": "generate_weekly_report",
    "payload":   {"user_id": user_id, "week": "2026-06"},
    "source":    "nodus_script"
})

if (r["status"] == "success") {
    set_state("report_job_id", r["data"]["log_id"])
}
```

### 7.4 WAIT for user confirmation

```nd
// Step 1 — emit an event asking for confirmation, then suspend
let emit_r = sys("sys.v1.event.emit", {
    "event_type": "approval.requested",
    "payload":    {"message": "Approve deletion of stale memories?", "user_id": user_id}
})

set_state("nodus_wait_requested", true)
set_state("nodus_wait_event_type", "approval.granted")
// Script exits here — flow suspends
```

```nd
// Step 2 — after "approval.granted" fires, flow resumes; this script runs
let received = get_state("nodus_received_events")
let approval  = received["approval.granted"]
set_state("approved_by", approval["approver_id"])
```

---

## 8. Nodus version and upgrade notes

A.I.N.D.Y. pins **nodus-lang == 6.7.0** (`pyproject.toml`; `NODUS-UPGRADE-1` records the four
sites a bump must touch). *Corrected 2026-12-26:* this said 5.14.0. The 6.x line came later:
6.1.0 (security), 6.4.0 (GUEST-CONFINE-2's fix, runtime 2.44.0), 6.7.0 (runtime 2.45.0). Read
the runtime CHANGELOG for each. Earlier history: 4.0.3 (2026-06-11) → 4.0.5 (2026-06-19) → 4.1.0 (2026-07-17)
→ 4.2.0 (2026-08-16) → 5.0.4 (2026-08-19, a security fix — `NODUS-UPGRADE-2`) → 5.13.0
(2026-09-09) → 5.14.0 (2026-09-20; `NodusRuntime`'s public surface is identical to 5.13.0's —
the release fixes `nodus serve` / CLI paths this runtime does not use, plus a per-process TLS
trust store, #855, that the guest's first HTTP call had paid ~0.5 s for). **Syntax change at 5.0: `if` and `while` conditions must be parenthesised** —
`if (x == 1i) { … }`, `while (i < n) { … }`. Every example in this guide was corrected
2026-09-13; the previous forms failed to parse on the current interpreter.

**4.1.0 → 4.2.0 (FR-16)** was risk-probed the same way, and one check is new since 4.1.0:
`GUEST-CONFINE-1`'s confinement now depends on the VM constructor accepting
`allow_subprocess` / `allow_network` / `allow_env`. **All three survive with identical
defaults, and all 31 gated builtins are still refused under 4.2.0** — verified against the
real VM, because a silently-renamed argument would leave the guest unconfined while every
test that mocks the VM still passed. The three long-standing fragile couplings survive too,
and `register_function` still refuses to override a builtin (which `NODUS-SYS-SURFACE-1`'s
fail-loud guard depends on).

**Its breaking change — "every error now reports the resolved absolute path" — does not affect
this repo:** nodus errors are passed through, never parsed. `nodus_adapter.py` and
`nodus_execution_service.py` only ever forward `result.get("error")`; nothing matches on error
text or location.

**★ The exact pin is why this needed a runtime release at all.** `Requires-Dist:
nodus-lang==4.1.0` means an app cannot adopt a nodus release on its own — `pip install
nodus-lang==4.2.0` succeeds and leaves the environment inconsistent with the runtime's declared
requirement, which is worse than a clean refusal. Reproduced here: an editable install of this
repo *downgraded* 4.2.0 back to 4.1.0. The pin stays exact deliberately (a language runtime is
a defensible thing to pin hard), which makes bumping it promptly the runtime's obligation.

The earlier 4.0.5 → 4.1.0 bump was risk-probed the same way: the full nodus unit surface (worker/adapter/execution/
workflow-registry/**std-sys-guard**/tool-seam) passes identically, and the three
version-fragile internal couplings the runtime depends on all survived —
`nodus.services.syscall_runtime.call_syscall` (the NODUS-SYS-SURFACE-1 fail-loud monkeypatch
target), `nodus.runtime.embedding.NodusRuntime._get_active_vm()`, and `register_function`
builtin registration. No new transitive deps.

**Notable v4 breaking changes vs v3** (none affect A.I.N.D.Y. scripts):

| Change | v3 behavior | v4 behavior |
|--------|-------------|-------------|
| `type(float)` | `"number"` | `"float"` |
| `==` across type families | coerces (`0 == false` is true) | strict (`0 == false` is false) |
| `index_of` not-found | returns `-1` | returns `nil` |
| Float `/ 0` | throws | returns `inf`/`nan` |

**Embedding API change (v3 → v4):** `NodusRuntime.last_vm` (public attribute) was replaced
by `_get_active_vm()` (method). Use `_get_active_vm()` to access the post-execution VM.
The `_last_vm` property still works but emits a `DeprecationWarning`.

**`allowed_paths` default changed:** v4 defaults to `[os.getcwd()]` (CWD-jailed). v3
defaulted to `None` (unrestricted). Pass `allowed_paths=None` explicitly to restore
unrestricted access when needed.
