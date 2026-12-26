---
title: "Runtime → SDK Contract"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime → SDK Contract

Defines what `aindy-sdk` can rely on from `aindy-runtime` across releases.

> **Re-verified 2026-12-26** against runtime `main` and `aindy-sdk` 1.2.1.
>
> **What the shipped Python SDK calls:**
> - `POST /platform/syscall` (every `client.memory/flow/events/execution` method)
> - `GET /platform/syscalls`
> - `/platform/nodus/run|upload|scripts`
> - `GET /health/sandbox`
> - `/watcher/signals` (watcher client)
>
> **What it does not call:** `/api/version`, `/auth/*`, `/ready` or any `/apps/memory/*` route.
> It authenticates with a platform key or a JWT it is given. Those sections below describe
> surfaces other HTTP clients (the platform SPA, the app) depend on, and are kept because the
> guarantees still hold. Corrections from this pass are marked *2026-12-26*.

See `CROSS_REPO_COMPATIBILITY.md` for the breaking-change policy and release gate
requirements.  See `PUBLIC_RUNTIME_SURFACES.md` for the full stability index.

---

## Version Contract

`GET /api/version` returns a **bare body** (the route passes `return_result=True`, so there is
no `data` wrapper and no `X-AINDY-Envelope` header). Clients use it for version negotiation and
boot-mode detection; the platform SPA reads `runtime.boot_mode`.

*Corrected 2026-12-26:* this table listed `data.version`, `data.compatibility.breaking_change_policy`,
`data.compatibility.min_client_version` and `data.system.runtime.boot_mode`. None of those paths exist.
The fields are top-level, there is no package-version field outside `compatibility.runtime_package`,
and boot mode lives under `runtime`. Pinned by `test_api_version_envelope_shape_stable_sdk` and
`tests/api/test_version_api.py`.

**Stable fields:**

| Field | Type | Notes |
|---|---|---|
| `api_version` | string | API major.minor |
| `min_client_version` | string | `API_MIN_CLIENT_VERSION`; older `X-Client-Version` headers get a version warning |
| `breaking_change_policy` | string | Non-empty; describes the policy |
| `compatibility.runtime_package.name` | string | Always `"aindy-runtime"` |
| `compatibility.runtime_package.version` | string | Installed package version |
| `compatibility.apps_repo_contract` | object | `recommended_runtime_requirement`, `compatible_runtime_major`, `compatible_api_major` |
| `compatibility.consumers` | list | Each plugin distribution's declared range, checked (DEBT-COMPAT-1) |
| `runtime.boot_mode` | string | `"runtime-only"` or `"full"` |

**SDK's declared range:** `aindy-runtime>=2.22.0` (aindy-sdk `pyproject.toml`). *This line read
`>= 1.0, < 2.0` — the runtime has been on 2.x since before 2.22.0.*

---

## Authentication Contract

`POST /auth/login` accepts `{"email": ..., "password": ...}` and returns the pipeline envelope:

```json
{"status": "success", "data": {"access_token": "<jwt>", "token_type": "bearer"}, "trace_id": "...", ...}
```

A client unwraps it (the response carries `X-AINDY-Envelope: v1`) and passes `access_token` as a
Bearer token. **The `access_token` field must always be present in the unwrapped data.** `is_admin`
is a claim inside the JWT, not a field of the body.

*Corrected 2026-12-26:* the request field is `email`, not `username`; the envelope status is
`"success"`, not `"ok"`.

`POST /auth/register` does **not** return a token. It answers a uniform `202` with no token for both
a new and an existing address; the token comes from `POST /auth/verify-email`. *This line said
register "follows the same envelope shape".*

`POST /auth/password/change` (Bearer JWT required; `{"current_password", "new_password"}`)
returns the **same** `{access_token, token_type}` payload inside that envelope. The change
invalidates every prior session, so a client must replace its stored token with the returned
one or the next request will 401.

---

## Watcher Endpoint Contract

The watcher client (`aindy_sdk/watcher/signal_emitter.py`) calls:

| Method | Path | Auth | Notes |
|---|---|---|---|
| `POST` | `/watcher/signals` | `X-Platform-Key` (a user's own key) or `X-API-Key` (a service) | Batched signal ingestion |
| `GET` | `/watcher/signals` | `X-Platform-Key` (a user's own key) or `X-API-Key` (a service) | Paginated signal query |

**Stability: stable.** These paths must not change without a major version bump.
The watcher client hardcodes these paths.

**Request shape for POST** (`SignalBatch`, 1–100 signals):
```json
{
  "signals": [
    {
      "signal_type": "session_started | session_ended | distraction_detected | focus_achieved | context_switch | heartbeat",
      "session_id": "<uuid-string>",
      "timestamp": "<ISO 8601 UTC>",
      "app_name": "<string>",
      "window_title": "",
      "activity_type": "work | communication | distraction | idle | unknown",
      "metadata": {},
      "user_id": "<uuid-string, optional>"
    }
  ]
}
```

*Corrected 2026-12-26:* `session_id`, `timestamp`, `app_name` and `activity_type` are required and
were missing here. `user_id` is optional. With `X-Platform-Key` the signals belong to the key's
user, and naming anyone else is a `403`.

---

## Memory API Contract

**The Python SDK does not use these routes.** `client.memory.*` dispatches `sys.v1.memory.*`
syscalls through `POST /platform/syscall` (see the Syscall Contract). The HTTP memory routes below
serve other clients (the platform SPA, the app):

| Method | Path | Stability |
|---|---|---|
| `GET` | `/apps/memory/nodes` | conditionally stable |
| `POST` | `/apps/memory/nodes` | conditionally stable |
| `GET` | `/apps/memory/nodes/{node_id}` | conditionally stable |
| `POST` | `/apps/memory/nodes/search` | conditionally stable |

*Corrected 2026-12-26:* `GET /apps/memory/search` does not exist; search is
`POST /apps/memory/nodes/search` (`route_inventory.json`). Read `X-AINDY-Envelope` to decide
whether to unwrap (see the Response Envelope Contract); the envelope status is `"success"`.

---

## Syscall Contract

The SDK may dispatch syscalls via `POST /platform/syscall` or via the flow engine.
The following syscalls are stable and must not be renamed or removed before the
next major version:

| Syscall Name | Capability Required |
|---|---|
| `sys.v1.memory.read` | `memory.read` |
| `sys.v1.memory.write` | `memory.write` |
| `sys.v1.memory.delete` | `memory.delete` |
| `sys.v1.memory.search` | `memory.read` |
| `sys.v1.memory.tree` | `memory.read` |
| `sys.v1.memory.trace` | `memory.read` |
| `sys.v1.memory.list` | `memory.read` |
| `sys.v1.execution.get` | `execution.read` |
| `sys.v1.flow.run` | `flow.run` |
| `sys.v1.flow.execute_intent` | `flow.execute` |
| `sys.v1.event.emit` | `event.emit` |
| `sys.v1.nodus.execute` | `nodus.execute` |
| `sys.v1.job.submit` | `job.submit` |
| `sys.v1.agent.execute` | `agent.execute` |
| `sys.v1.observability.support_metrics` | `execution.read` |

Verified against the registry 2026-08-05. Three corrections, all of which would have
misled an integrator:

- **`sys.v1.flow.execute_intent` requires `flow.execute`, not `flow.run`.** The table said
  `flow.run`, so a caller granted exactly what the doc specified would have been denied.
- **`sys.v1.memory.delete` and `sys.v1.agent.execute` were missing.** Both are in the
  enforced stable set, so both carry the same no-rename-before-major guarantee — an
  integrator had no way to know that from this document.
- ~~`sys.v1.execution.get` was listed here but is not in the enforced stable set.~~
  *Superseded 2026-12-26:* on 2026-08-13 `_STABLE_SYSCALLS` gained both `sys.v1.memory.list`
  and `sys.v1.execution.get`, because the shipped SDK dispatches them. This table was not
  updated, so for four months it said the opposite of the test. Both are now listed above.
  Membership is a rename/removal guarantee, not a maturity claim: `memory.list`, `tree` and
  `trace` are registered `stable=False` on purpose (see the test's module docstring).

**The authoritative list is `_STABLE_SYSCALLS` in
`tests/unit/test_cross_repo_compatibility.py`** — it is CI-enforced, so it cannot drift from
the registry silently. This table is a human-readable copy of it; when they disagree, the
test wins. Keep them in step when adding a stable syscall.

Experimental syscalls (`stable=False`) may change between minor releases.

### Capability grant through `POST /platform/syscall`

The dispatch route grants **exactly the requested syscall's own required
capability** (least-privilege, one per dispatch). JWT (`/auth/login`) callers
receive it without a scope check. Platform-API-key callers must additionally
carry an authorizing scope (or `platform.admin`):

| Capability | Backing SDK call | API-key scope |
|---|---|---|
| `memory.read` | `client.memory.read/search/list/tree/trace` | `memory.read` or `memory.write` |
| `memory.write` | `client.memory.write` | `memory.write` |
| `memory.delete` | none (no SDK method; `sys.v1.memory.delete`) | `memory.delete` |
| `flow.run` | `client.flow.run` | `flow.execute` |
| `event.emit` | `client.events.emit` | `event.emit` |
| `execution.read` | `client.execution.get`, observability support-metrics fetch | `execution.read` |

`client.flow.run` (`sys.v1.flow.run`) is authorized by the **`flow.execute`**
scope — the same scope that gates `POST /platform/flows/{name}/run`. `client.events.emit`
(`sys.v1.event.emit`) requires the **`event.emit`** scope (added 2026-07-07);
emitting can resume waiting flow/agent runs, so it is a side-effecting grant.
`client.execution.get` (`sys.v1.execution.get`) is read-only and tenant-scoped —
only ExecutionUnit rows owned by the caller's tenant — and requires the
`execution.read` scope. `sys.v1.observability.support_metrics` (same `execution.read`
capability/scope) is the read-only, tenant-scoped aggregate the app-side Infinity
support layer fetches (request/health + agent/async/loop-event rollup;
INFINITY-RUNTIME-1 item 3). `client.nodus.*` uses the dedicated `/platform/nodus/*`
routes, not syscall dispatch. Off-surface syscalls (`agent.*`, `job.submit`,
`nodus.execute`, `flow.execute_intent`, `memory.link`, admin) get an empty grant from this public
route. The mapping is `DISPATCH_CAPABILITY_SCOPES` in `AINDY/auth/api_key_auth.py`.
*Added 2026-12-26:* `memory.delete` was missing from the table above. `platform.admin` authorizes
every capability.

---

## Response Envelope Contract (FR-19)

**A response says whether its body is the execution envelope. Read the header; do not guess
from the route.**

Routes that pass through `ExecutionPipeline` return the canonical envelope:

```json
{"status": "success", "data": {...}, "trace_id": "...", "duration_ms": 12}
```

Every other route returns a bare body. Both live under the same URL space, so since
2026-08-22 the runtime marks the enveloped ones:

```
X-AINDY-Envelope: v1
```

**Client rule:** unwrap `data` when the header is present; use the body as-is when it is not.
That puts the knowledge in one helper instead of in every API module — which is the defect this
closes: a consumer that guessed wrong rendered a **blank surface with no error**, because an
envelope has no `.length`, so the empty-state branch did not fire either.

**Three things that are easy to get wrong:**

- **`X-Trace-ID` is not a discriminator.** Middleware sets it on *every* response.
- **A blanket unwrap is not a substitute.** A bare body may legitimately carry a `data` key, and
  unwrapping it corrupts the response.
- **The header is absent on error responses, on handler-built `Response` objects, and on routes
  with a registered response adapter** — because those bodies are not the envelope. Absence means
  "not enveloped", never "unknown".

Browser clients on another origin can read it: the runtime lists it in
`Access-Control-Expose-Headers` along with `X-Trace-ID`, `X-Request-ID`, `X-EU-ID`,
`X-API-Version` and `X-Version-Warning`. Before FR-19 none of those were readable cross-origin — `allow_headers` governs
the *request* direction, and a browser exposes only the CORS safelist unless the server names the
rest.

**Versioning:** `v1` is the current envelope shape. A future shape bumps the value; the header
name is stable. Treat any unrecognised value as enveloped and check the value only if you branch
on shape.

## Route Inventory (FR-22)

**The runtime publishes its own HTTP surface as a machine-readable file, and CI keeps it
honest.** `AINDY/route_inventory.json` ships inside the wheel, so a consumer reads the
inventory for the exact version they installed without booting anything:

```python
import json
from importlib.resources import files

inventory = json.loads(files("AINDY").joinpath("route_inventory.json").read_text())
served = {(entry["method"], entry["path"]) for entry in inventory["routes"]}
```

Shape: `{"schema": 1, "boot_mode": "runtime-only", "route_count": N, "routes": [{"method",
"path", "tags"}]}`. It is generated from the app's OpenAPI schema by
`scripts/check_route_inventory.py` and pinned by `tests/unit/test_route_inventory.py`,
which fails when the served surface and the file disagree **in either direction**. A
published inventory with no check is just a second document that can go stale.

**What "runtime-owned" means here: the boot profile, not the path prefix.** The inventory
is everything served in `runtime-only` mode — no plugins, no app routers — so it needs no
hand-curated ownership list that could drift on its own.

> **★ `/apps/*` is NOT an app-ownership boundary.** 35 routes under that prefix —
> coordination, memory, agent — are served by the runtime alone. A guard that treats
> `/apps/*` as "the app's surface" is wrong about a third of it. The useful consequence:
> subtract this inventory from your booted app's surface to get the genuinely app-owned
> set, instead of curating one by hand.

Two caveats worth stating, because absence has to mean something precise:

- **The legacy alias surface is excluded.** Unprefixed aliases (`/flows/runs`,
  `/coordination/agents`, …) exist only when `AINDY_ENABLE_LEGACY_SURFACE=true`; the
  inventory publishes the supported surface, not the compatibility shims.
- **No version field, deliberately.** The file is committed, so stamping a version would
  make every release bump edit it and every branch conflict on it. The wheel it ships in
  identifies the version.

**A removal in this file is a breaking change for anyone pinned to it** and belongs in the
changelog as such.

## Health/Readiness Contract

| Endpoint | HTTP Status | Semantics |
|---|---|---|
| `GET /health` | `200` | Healthy or degraded (not unhealthy) |
| `GET /health` | `503` | Unhealthy |
| `GET /ready` | `200` | Ready for traffic |
| `GET /ready` | `503` | Not ready (startup_incomplete, restore_pending, etc.) |

A client may poll `GET /ready` before dispatching requests. The response always
includes `{"status": "..."}`.

`GET /health/sandbox` (used by `client.sandbox`) returns the sandbox posture payload with `200`.

---

## Leakage Risks

The following SDK assumptions rely on currently-stable but not formally-frozen behavior:

1. **Envelope shape** — *closed by FR-19 (2026-08-22):* an enveloped response carries
   `X-AINDY-Envelope: v1`; see the Response Envelope Contract above.

2. **Agent run status values** — the SDK does not read them. The set is pinned for operators by
   `_STABLE_AGENT_RUN_STATUSES` in `test_cross_repo_compatibility.py`. It also covers
   `awaiting_delegation`, `waiting`, `delegated`, `cancelled` and `verify_failed`. `rejected` is
   written but not in the enum (`AGENT-STATUS-CENSUS-1`).

3. **Syscall input/output schema fields** — individual field names within stable
   syscall schemas are not individually versioned.  Adding optional fields is safe;
   removing fields requires a major bump.

---

## Regression Tests

```bash
pytest tests/unit/test_cross_repo_compatibility.py -v -k sdk
pytest tests/unit/test_runtime_compatibility_metadata.py -v
```
