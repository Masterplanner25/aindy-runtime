---
title: "Cross-Repo Compatibility"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Cross-Repo Compatibility

Defines the compatibility obligations that `aindy-runtime` must satisfy before
a release reaches `aindy-sdk` or `aindy-ui-kit` consumers.

> **Re-verified 2026-12-26** against `version_router.py`, `test_cross_repo_compatibility.py`,
> `aindy-sdk` 1.2.1 and `aindy-ui-kit`. Corrected inline:
> - **The `/api/version` shape (§1).** It is a bare body. There is no `status`/`data`
>   envelope and no `system` key.
> - **The stable-syscall table (§2).** It now matches the 15-entry `_STABLE_SYSCALLS`.
> - **The login contract (§4).** `is_admin` is a JWT claim.
> - **The SDK surface list and compatibility window.** This was SDK-CONTRACT-SYNC-1's open half.
> - **The SPA boot-mode row.** It is unwired (UI-BOOT-MODE-UNWIRED-1).
> - **The changelog step** in the breaking-change policy.
> - **The watcher routes (§3)** need the app (WATCHER-FLOW-OWNERSHIP-1).

Companion documents:
- `RELEASE_GATES.md` — gate policy (when to block a release)
- `RELEASE_CHECKLIST.md` — operator verification steps
- `PUBLIC_RUNTIME_SURFACES.md` — surface stability classification

---

## What Must Hold Before Any Release

These obligations apply to every release regardless of risk class.

### 1. Version Envelope Shape

`GET /api/version` must return the declared shape. *Corrected 2026-12-26:* this showed a
`{"status": "ok", "data": {…}}` envelope with `data.version` and `data.system.runtime.boot_mode`.
The route returns a **bare body** (`VersionResponse`, `return_result=True`) with no envelope,
no `version`, and no `system`:

```json
{
  "api_version": "<N.N>",
  "min_client_version": "<semver>",
  "breaking_change_policy": "<non-empty>",
  "changelog_url": null,
  "compatibility": {
    "runtime_package": {"name": "aindy-runtime", "version": "<semver>", "...": "..."},
    "apps_repo_contract": {"recommended_runtime_requirement": ">=MAJOR.0,<MAJOR+1.0", "...": "..."},
    "consumers": []
  },
  "public_contract": {"...": "..."},
  "runtime": {"boot_mode": "<non-empty>", "...": "..."}
}
```

Consumers: the app's deploy and inventory scripts (`runtime.boot_mode`). *(Corrected
2026-12-26: this said "`aindy-sdk` version checks". `aindy-sdk` 1.2.1 never calls
`/api/version`. The platform SPA does not read it today either (UI-BOOT-MODE-UNWIRED-1).)*

**Test:** `tests/unit/test_cross_repo_compatibility.py::test_api_version_envelope_shape_stable_sdk`

### 2. Stable Syscall Names

No syscall in `_STABLE_SYSCALLS` may be renamed or removed without a major version bump.
*Corrected 2026-12-26:* this table was a hand copy of the `stable=True` registry entries as of
2026-08-05. The guarantee is the rename guard, `_STABLE_SYSCALLS`, which has 15 entries. Three of
them are flagged experimental (`stable=False`) on purpose: the shape may change, but the name
won't. Three registry-stable syscalls (`agent.cancel`, `.simulate`, `.undo`) are **not** in the
guard; that is SYSCALL-STABILITY-2.

| Syscall | Capability | Registry `stable` |
|---|---|---|
| `sys.v1.memory.read` | `memory.read` | stable |
| `sys.v1.memory.write` | `memory.write` | stable |
| `sys.v1.memory.delete` | `memory.delete` | stable |
| `sys.v1.memory.search` | `memory.read` | stable |
| `sys.v1.memory.tree` | `memory.read` | **experimental** |
| `sys.v1.memory.trace` | `memory.read` | **experimental** |
| `sys.v1.memory.list` | `memory.read` | **experimental** |
| `sys.v1.execution.get` | `execution.read` | stable |
| `sys.v1.flow.run` | `flow.run` | stable |
| `sys.v1.event.emit` | `event.emit` | stable |
| `sys.v1.nodus.execute` | `nodus.execute` | stable |
| `sys.v1.job.submit` | `job.submit` | stable |
| `sys.v1.flow.execute_intent` | `flow.execute` | stable |
| `sys.v1.agent.execute` | `agent.execute` | stable |
| `sys.v1.observability.support_metrics` | `execution.read` | stable |

*Corrected 2026-08-05: three syscalls were missing (`memory.delete`, `agent.execute`,
`observability.support_metrics`) and `flow.execute_intent` was listed as `flow.run` — its
capability is `flow.execute`, so a caller granted what this table specified would have been
denied. The same error existed in `SDK_CONTRACT.md`; both are now corrected.*

> **`_STABLE_SYSCALLS` in the test below is authoritative.** It is CI-enforced, so it cannot
> drift from the registry silently. This table is a human-readable copy; when they disagree,
> the test wins. Note also that **capability is not an API-key scope** — `sys.v1.flow.run`
> requires capability `flow.run` but is granted by the `flow.execute` *scope*.

Consumers: `aindy-sdk` syscall dispatch, `aindy-apps` flow definitions.

**Test:** `tests/unit/test_cross_repo_compatibility.py::test_stable_syscall_names_present_sdk`

### 3. Watcher Endpoint Path

`POST /watcher/signals` and `GET /watcher/signals` must remain accessible with
API-key authentication. These paths are hardcoded in `aindy-sdk`'s watcher client. *Note
2026-12-26:* both are runtime-owned routes, but they do their work through an app-registered flow
and syscall, so a bare runtime answers 500 (WATCHER-FLOW-OWNERSHIP-1).

Consumers: `aindy-sdk`.

**Test:** `tests/unit/test_cross_repo_compatibility.py::test_watcher_endpoint_registered_sdk`

### 4. Auth Envelope Shape

**Corrected 2026-08-05 — this section asserted a guarantee that 2.0.0 deliberately broke.**
It required `POST /auth/register` to return `access_token`. It does not, and must not.

| Endpoint | Contract |
|---|---|
| `POST /auth/login` | Returns an envelope unwrapping to `{access_token, token_type}`. *Corrected 2026-12-26:* `is_admin` is **not** a body field. It is a claim inside the JWT (with `sub` and `email`), and ui-kit's `AuthContext` decodes it client-side. Removing the claim breaks `PlatformGuard`. |
| `POST /auth/register` | Returns **HTTP 202** with `{"status": "verification_sent"}` and **no token**, whether or not the address already exists. A consumer must not destructure `access_token` from it. |

The register change is a *security* contract, not an oversight: a response that differed
between "created" and "already exists" — including by carrying a token in one case — is an
account-enumeration oracle. Restoring a token here would reopen it.

All three of `loginUser`, `registerUser` and `bootIdentity` still call
`.then(unwrapEnvelope)`; that part of the original text stands. `@aindy/ui-kit` 2.0.0 already
adapted `register()` to treat a missing token as the verification-sent path rather than an
error — **the consumer moved before this document did.**

Consumers: `aindy-ui-kit` auth API (`src/api/auth.js`), `AuthContext.register()`.

### 5. Health/Ready HTTP Semantics

- `GET /health` must return HTTP 200 for healthy/degraded; 503 only for unhealthy.
- `GET /ready` must return HTTP 503 before startup completes and HTTP 200 after.
- Both must return a JSON body with a `status` field.
- `GET /health/deep` must include `syscall_registry` in `checks` (IDEM-7 guarantee).

Consumers: `aindy-sdk` readiness polling, operator load balancers, platform SPA.

**Test:** `tests/unit/test_operability_contracts.py`

---

## aindy-sdk Dependencies

*Corrected 2026-12-26 (SDK-CONTRACT-SYNC-1).* The table here listed `/api/version`, `/health`,
`/ready`, `/auth/login`, `/apps/memory/...` and `/apps/agent/runs/...` as SDK dependencies, and
gave a `>= 1.0, < 2.0` window. Neither matches the SDK.

`aindy-sdk` 1.2.1 calls exactly these runtime paths:

| Surface | Path | Stability | Notes |
|---|---|---|---|
| Syscall dispatch | `POST /platform/syscall` | stable | every SDK memory/flow/event/execution call is a syscall |
| Syscall catalog | `GET /platform/syscalls` | stable | |
| Nodus | `POST /platform/nodus/run`, `/platform/nodus/upload`, `GET /platform/nodus/scripts` | experimental | |
| Sandbox posture | `GET /health/sandbox` | experimental | |
| Watcher signal ingestion | `POST /watcher/signals` | experimental | API-key auth; needs the app (WATCHER-FLOW-OWNERSHIP-1) |

The SDK sends a caller-supplied credential, as `X-Platform-Key` or as an `Authorization: Bearer` token; it never calls `/auth/login` itself. The syscall names
it dispatches are the SDK-called entries in `_STABLE_SYSCALLS` (§2).

**Compatibility window.** The SDK has no runtime dependency (`dependencies = []`).
`aindy-runtime>=2.22.0` is in its `test` extra only, for the wire-contract test, which installs
the latest runtime. Its README states per-feature minimums. *(Corrected 2026-12-26: this read as
if the SDK declared the runtime as a dependency.)*
The runtime advertises `compatibility.apps_repo_contract.recommended_runtime_requirement` =
`>=MAJOR.0,<MAJOR+1.0` for its current major, so `>=2.0,<3.0` on 2.x. The `>= 1.0, < 2.0`
quoted here dated from 1.x.

## aindy-ui-kit / Platform SPA Dependencies

The platform SPA (via `@aindy/ui-kit`) requires:

| Surface | Notes |
|---|---|
| ROUTES table constants match served paths | Verified by `test_cross_repo_compatibility.py` |
| `GET /api/version` → `runtime.boot_mode` | *Corrected 2026-12-26:* the path was `data.system.runtime.boot_mode`, and **the SPA does not read it.** It mounts `SystemProvider skipBoot`, so `boot_mode` is always `"unknown"` (UI-BOOT-MODE-UNWIRED-1). |
| `POST /auth/login` → unwrapped `access_token`; `is_admin` **claim** in the JWT | Used by `AuthContext` / `PlatformGuard` |
| `GET /platform/*` | All platform operator endpoints in PLATFORM_ROUTERS |
| `GET /apps/*` | App-layer endpoints in APP_ROUTERS |
| SPA asset 404 discrimination | `/platform/assets/` must 404, not fall back to HTML |

Any removal of a ROUTES constant from `@aindy/ui-kit` that maps to a served runtime
endpoint is a breaking change for the platform SPA.

---

## Compatibility Verification Before Release

Before any release that touches stable surfaces, run:

```bash
pytest tests/unit/test_cross_repo_compatibility.py -v
pytest tests/unit/test_runtime_compatibility_metadata.py -v
pytest tests/unit/test_runtime_public_contract.py -v
```

If any test fails, do not release until the surface is restored or the test is
updated to reflect a documented, intentional contract change.

---

## Breaking-Change Policy

A **breaking change** is any modification to a surface marked `stable` in
`PUBLIC_RUNTIME_SURFACES.md` or `RUNTIME_STABILITY_INDEX.md` that:

- removes a field from a response envelope
- changes an HTTP status code for an established input
- changes a path that SDK or UI hardcodes
- removes or renames a stable syscall
- removes or renames a stable HTTP route

Breaking changes require:
1. A major version bump in `AINDY/_version.py`
2. An explicit changelog entry: a `changelog.d/00-<PR>-<slug>.md` fragment (`00-` = an operator must read it before upgrading), folded into `CHANGELOG.md` at release by `scripts/assemble_changelog.py`. Never hand-edit `## Unreleased`. *(Corrected 2026-12-26.)*
3. A `min_client_version` bump in `/api/version` compatibility metadata
4. Advance notice in release notes before the change ships

The experimental surfaces listed in `PUBLIC_RUNTIME_SURFACES.md` may change between
minor releases without the above ceremony.
