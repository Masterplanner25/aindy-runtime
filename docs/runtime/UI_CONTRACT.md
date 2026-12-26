---
title: "Runtime → UI Contract"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime → UI Contract

Defines what the platform SPA (`@aindy/ui-kit` + `platform/src/`) can rely on from
`aindy-runtime` across releases.

See `CROSS_REPO_COMPATIBILITY.md` for the breaking-change policy.

> **Re-verified 2026-12-26** against the runtime, `platform/src/` and `aindy-ui-kit/src/`.
> - **Still true:** every canonical route in the table is served (checked against
>   `route_inventory.json`); the `FEATURE_FLAGS` values; the `RUNTIME_ROUTES` staging block;
>   the asset-404 rule; the envelope header.
> - **Corrected:** boot-mode detection was **never wired** in the platform SPA, and the field
>   path was wrong (UI-BOOT-MODE-UNWIRED-1). `is_admin` comes from the JWT claims, not the
>   login body. The CORS expose list was missing `X-Version-Warning`. Every "Leakage Risk" is
>   closed.

---

## Boot Mode Detection

`GET /api/version` → `runtime.boot_mode`. The response is a bare body (`return_result=True`),
not an envelope.

> **Corrected 2026-12-26 — this section described a wiring that does not exist
> (UI-BOOT-MODE-UNWIRED-1).**
> - **Wrong path:** it gave the path as `data.system.runtime.boot_mode`. There is no `data`
>   and no `system` in `/api/version`.
> - **No `/api/version` call:** `PlatformHomeRedirect`, `PlatformShell` and `AgentConsole`
>   read `system.runtime.boot_mode` from ui-kit's `SystemContext`. That context is filled by
>   `bootIdentity()`, which calls `ROUTES.IDENTITY.BOOT` = `/apps/identity/boot`, an **app**
>   route ("monolith-only, not served by aindy-runtime" in ui-kit's own route table). Nothing
>   in the SPA calls `/api/version`.
> - **Boot skipped entirely:** the platform SPA mounts `<SystemProvider skipBoot>` and has
>   since 2026-05-24, so it never calls `bootIdentity` at all. `boot_mode` stays ui-kit's
>   default, `"unknown"`, on every deployment, and the `"runtime-only"` branches (redirect to
>   `/flows`, the shell and console variants) never run.
> - **The CI pin** (`test_boot_mode_field_in_version_metadata_ui`) asserts that the field
>   exists on `/api/version`'s response model. That stays true, but nothing consumes the field.

**Invariant (as written; currently unconsumed):** the `boot_mode` string must always be present in
the version response at `runtime.boot_mode`. Removing it or changing its path is a breaking
change for any client that reads it.

**Stable values:** `"runtime-only"`, `"full"`.

**Test:** `tests/unit/test_cross_repo_compatibility.py::test_boot_mode_field_in_version_metadata_ui`

---

## Auth Flow

The platform SPA calls auth endpoints via `loginUser`, `registerUser`, and
`bootIdentity` from `aindy-ui-kit/src/api/auth.js`. All three call
`.then(unwrapEnvelope)` on the response.

**Invariant:** The unwrapped login response is `{access_token, token_type}`, and the access
token's JWT payload carries the claims the UI reads:

| Field | Where | Used by |
|---|---|---|
| `access_token` | login response body | `AuthContext` — stored as Bearer token |
| `is_admin` | **JWT claim** in that token (decoded client-side) | `AuthContext.isAdmin` → `PlatformGuard` — redirect vs `<NotAdmin />` |

*Corrected 2026-12-26:* this table listed `is_admin` as a field of the login response. It is not.
`POST /auth/login` returns only `access_token` and `token_type`, and `create_access_token` puts
`is_admin` (with `sub` and `email`) **in the token**. Removing the claim, or the token, breaks
the login flow. Adding fields is safe. `registerUser` gets a uniform `202` with no token (since
2.0.0), so a session starts only from login.

`POST /auth/password/change` (Bearer JWT; `{"current_password", "new_password"}`) returns the
same envelope-wrapped `access_token`. A UI that wires a "Change password" control **must**
store the returned token — the change invalidates every prior session, including the caller's,
so keeping the old token logs the user out on their next request.

---

## ROUTES Table Invariants

The platform SPA imports `ROUTES` from `@aindy/ui-kit`. For every `ROUTES.*.*`
constant used in `platform/src/api/*.js` or `platform/src/components/**/*.jsx`,
the target path must:

1. Be served by a registered runtime router.
2. Return a meaningful response (not 404) for authenticated requests.

**Enforced by:** `FEATURE_FLAGS` gates in `platform/src/api/_routes.js` — NavLinks
for unserved routes must be gated by a `false` flag.

**Test:** `tests/unit/test_cross_repo_compatibility.py::test_served_platform_routes_match_expected_prefixes_ui`

**Current flag state:**

| Flag | Value | Notes |
|---|---|---|
| `OPERATOR_SCHEDULER_STATUS` | `true` | Fixed 2026-06-04 |
| `OPERATOR_FLOW_STRATEGIES` | `true` | OPER-DEFER-001: closed 2026-06-15, `/platform/flows/strategies` served |
| `OPERATOR_AUTOMATION_LOGS` | `true` | OPER-DEFER-002: closed 2026-06-15, `/automation/logs` served |

`RIPPLETRACE_VIEWER` is gone (RIPPLE-ROUTES-001, 2026-11-30): the app-domain RippleTrace viewer
became the runtime's **Trace Graph** page, which reads
`/platform/observability/execution_graph/{trace_id}` and is always shown.

---

## SPA Static File Serving

`GET /platform/` and all SPA client-side routes must return `200 + index.html`.

**Asset 404 discrimination:** Paths under `/platform/assets/` must return `404` (not
index.html fallback) when the file does not exist. This is enforced by
`_SPAStaticFiles.get_response()` in `AINDY/routing.py`. Changing this to an
unconditional fallback would cause Vite-emitted asset 404s to silently serve HTML.

**Test:** `tests/unit/test_operability_contracts.py`

---

## Operator Endpoint Availability

All paths prefixed with `/platform/` and listed in `PLATFORM_ROUTERS` must be served.
The following operator surfaces are stable for the platform SPA:

| Surface | Prefix |
|---|---|
| Flow definitions | `/platform/flows/` |
| Observability (LLM, requests, scheduler) | `/platform/observability/` |
| DB verification | `/platform/db/` |
| Syscall catalog | `/platform/syscalls` |

### Canonical platform route paths (authoritative — `@aindy/ui-kit` `ROUTES` must match)

**Every runtime platform route carries the full `/platform/` prefix.** Child routers under
`AINDY/routes/platform/` declare bare paths (`/flows/strategies`) but are mounted with
`app.include_router(route, prefix="/platform", …)`, so the served path is
`/platform/flows/strategies`. **A `ROUTES` value that drops the `/platform` (or a router's
own group segment) will 404** — this is the UIKIT-ROUTE-DRIFT-1 failure mode. The canonical
runtime-owned paths a UI kit may target:

| `ROUTES` key (typical) | Canonical served path | Router |
|---|---|---|
| `OPERATOR.FLOW_STRATEGIES` | `/platform/flows/strategies` | `flows_router.py` |
| Flow definitions (list/get/run/create/delete) | `/platform/flows`, `/platform/flows/{name}`, `/platform/flows/{name}/run` | `flows_router.py` |
| Syscall catalog / dispatch | `/platform/syscalls`, `/platform/syscall` | `platform_ops_router.py` |
| Memory operator views | `/platform/memory`, `/platform/memory/tree`, `/platform/memory/trace` | `platform_ops_router.py` |
| API keys | `/platform/keys`, `/platform/keys/{key_id}` | `keys_router.py` |
| Coordination nodes | `/platform/nodes`, `/platform/nodes/{name}` | `nodes_router.py` |
| Nodus operator | `/platform/nodus/run`, `/platform/nodus/scripts`, `/platform/nodus/schedule`, `/platform/nodus/flow` | `nodus_*_router.py` |
| Queue / dead-letters | `/platform/queue/health`, `/platform/queue/dead-letters`, `/platform/queue/dead-letters/drain`, `/platform/queue/dead-letters/{job_id}`, `/platform/queue/dead-letters/{job_id}/replay` | `queue_router.py` |
| Effects awaiting reconciliation | `/platform/effects/unknown`, `/platform/effects/{action_id}/resolve` | `effects_router.py` |
| Admin | `/platform/admin/users`, `/platform/admin/agents` | `admin_router.py` |
| Webhooks | `/platform/webhooks`, `/platform/webhooks/{subscription_id}` | `webhooks_router.py` |
| Trace graph (RIPPLE-ROUTES-001; the runtime's causal graph, or the app's when registered) | `/platform/observability/execution_graph/{trace_id}` | `observability_router.py` |
| Connected MCP apps (FR-66; the signed-in user's own, not an admin view) | `/auth/mcp-grants`, `/auth/mcp-grants/{grant_id}` | `mcp_grants_router.py` |
| Tenant usage | `/platform/tenants/{tenant_id}/usage` | `platform_ops_router.py` |

**FR-21 — where these two groups' paths currently live.** The operator console's Webhooks
and Dead-Letter Queue panels declare them in `platform/src/api/_routes.js` as
`RUNTIME_ROUTES`, **not** in `@aindy/ui-kit`'s `ROUTES`, because ui-kit ships on its own
release train and a panel should not wait on one. That block is a staging area, not a second
source of truth: fold it into `ROUTES` on the next ui-kit release and delete it. The table
above stays authoritative either way, and `tests/unit/test_platform_operator_panels.py`
fails if a declared path is not served — which is the check that matters, since a URL string
is data and nothing else catches a typo until an operator clicks the tab.

**★ A path typo here cannot be caught by an HTTP probe.** `_SPAStaticFiles` is mounted at
`/platform` and falls back to `index.html` for any unmatched path, so `GET
/platform/webhook` (missing the `s`) answers **200 with HTML**, not 404. The test compares
against the OpenAPI schema for exactly this reason.

> **Runtime routes vs app routes — the ownership line for `ROUTES`.** The paths above are
> **runtime-owned**: a UI kit built on the runtime should carry these (with the full
> `/platform` prefix), and getting one wrong breaks *every* consumer. Paths like
> `/compute/*` (analytics calculations) and `/seo/*` are **NOT runtime routes** — they are
> app-domain routes served by the apps-monolith (`apps/analytics`, `apps/search`). They must
> **not** be baked into a shared UI kit; they belong in an app-owned route map that spreads
> and extends the kit's runtime `ROUTES` (mirroring the backend split: runtime owns runtime
> routes, apps own app routes). A different app on the runtime would define its own such map,
> not inherit these. See UIKIT-ROUTE-DRIFT-1.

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
  whose registered response adapter returns some other shape.** Those bodies are not the
  envelope. Absence means "not enveloped", never "unknown".
- **The runtime's own adapters stamp when their body is an envelope** (FR-45). In
  `AINDY.platform_layer.response_adapters`, `raw_canonical_adapter`, `legacy_envelope_adapter`,
  `memory_execute_adapter` and the success path of `memory_completion_adapter` all set the
  header. The rule is the one the client applies: a stamped body resolves to its top-level
  `data`, so a body is stamped exactly when it carries one. `raw_json_adapter` never stamps.
  Neither does the legacy adapter when it passes through a payload that has no `data`. **An
  app's own adapter decides for itself**: if its body is an envelope, it must set the header.
  ui-kit ≥ 2.1.0 treats every unstamped body as bare once the session has seen one stamped
  response. So an unstamped envelope is unwrapped before that point and not after it: the same
  route renders differently depending on which page was opened first.

Browser clients on another origin can read it: the runtime lists it in
`Access-Control-Expose-Headers` along with `X-Trace-ID`, `X-Request-ID`, `X-EU-ID`,
`X-API-Version` and `X-Version-Warning` (*the last added to this list 2026-12-26; it was
already exposed*). Before FR-19 none of those were readable cross-origin — `allow_headers` governs
the *request* direction, and a browser exposes only the CORS safelist unless the server names the
rest.

**Versioning:** `v1` is the current envelope shape. A future shape bumps the value; the header
name is stable. Treat any unrecognised value as enveloped and check the value only if you branch
on shape.

## Leakage Risks

*Corrected 2026-12-26:* all three risks below are **closed**. They are kept as history. The
live risk is the boot-mode one at the top of this document (UI-BOOT-MODE-UNWIRED-1).

1. ~~**ROUTES constants referencing unserved paths**~~ — `OPER-DEFER-001` / `-002` closed
   2026-06-15, and their flags are `true`. `RIPPLE-ROUTES-001` closed 2026-11-30: the flag is
   gone and the Trace Graph page reads a runtime route. Keep the `FEATURE_FLAGS` mechanism for
   the next unserved path.

2. ~~**ui-kit publish gap**~~ — `ROUTES-CONSUMER-SPLIT-1` closed 2026-06-03 (Option B: shared
   table, consumer-local policy).

3. ~~**`VITE_API_BASE_URL` bakes `localhost` into the bundle**~~ — `PLATFORM-UI-ENV-1` closed
   2026-06-05.

---

## Regression Tests

```bash
pytest tests/unit/test_cross_repo_compatibility.py -v -k ui
pytest tests/unit/test_operability_contracts.py -v
```
