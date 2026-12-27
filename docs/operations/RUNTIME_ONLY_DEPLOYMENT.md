---
title: Runtime-Only Deployment
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime-Only Deployment

> **Re-verified 2026-12-26** against `AINDY/runtime_only.py`, `platform_layer/registry.py`,
> `deployment_contract.py`, `runtime_agent_defaults.py` and `AINDY/route_inventory.json`
> (136 routes, generated in runtime-only mode). The corrections, marked inline:
> - **Activation:** the server is `aindy-runtime serve`; with no subcommand it prints help.
>   `uvicorn AINDY.runtime_only:app` does not select runtime-only mode (RUNTIME-ONLY-UVICORN-1).
> - **Entry points:** `aindy-runtime-api` no longer exists.
> - **Agent routes:** the `/apps/agent/*` routes moved to the apps repo on 2026-06-06, so
>   runtime-only mode mounts no route that creates an agent run.
> - **Frontend:** the described client-shell behavior was the monolith's client. The shipped
>   `/platform` SPA does not read `boot_mode` (UI-BOOT-MODE-UNWIRED-1).
> - **Tools:** the baseline also registers the diagnostic `runtime.selftest` tool.

This is the authoritative contract for running AINDY without loading any
`apps/*` plugins.

Stability: `stable` external boot contract.

Scope limit:

- this is a stable runtime boot contract, not a claim that every mounted route
  or extension surface is stable
- extension isolation is not provided for trusted Python code
- experimental route and extension surfaces keep their experimental status even
  when they are reachable in runtime-only mode
- frontend or shell behavior described here should not be read as expanding runtime ownership beyond the narrower boundary defined in `RUNTIME_BOUNDARY.md`

This document defines the runtime-only HTTP and extension surface. Deployment
topology is a separate contract; see [Deployment Profiles](./DEPLOYMENT_PROFILES.md).
The runtime invariants that must hold across refactors and releases are catalogued
in [Execution Invariants](../runtime/EXECUTION_INVARIANTS.md).

Repository ownership:

- this document belongs to `aindy-runtime`
- the broader documentation split map lives in
  [Runtime Docset Boundary](../archive/RUNTIME_DOCSET_BOUNDARY.md)

Use this mode through one of the supported first-class activation paths
(*corrected 2026-12-26*):

- `aindy-runtime serve` (it sets `AINDY_BOOT_MODE=runtime-only` with `setdefault`, so an
  explicit value still wins)
- `python -m AINDY.runtime_only serve` (the same CLI)
- `AINDY_BOOT_MODE=runtime-only` with any ASGI entry (`uvicorn AINDY.main:app` or
  `uvicorn AINDY.runtime_only:app`)

Bare `aindy-runtime` and `python -m AINDY.runtime_only` print help and exit 0.
`uvicorn AINDY.runtime_only:app` **without** `AINDY_BOOT_MODE` is not runtime-only by
construction. It returns `AINDY.main.app` unchanged, so it boots the app manifest if one is found
(`AINDY_APP_PLUGIN_MANIFEST`, or `aindy_plugins.json` in the working directory). It falls back to
the runtime manifest only when there is none (RUNTIME-ONLY-UVICORN-1). Set the variable explicitly
on that path.

The runtime-only contract is intentionally narrower than the default monolith
profile. It is supported, but it is not the same thing as `default-apps`.

Configuration precedence is:

1. explicit profile argument passed to registry/bootstrap helpers
2. `AINDY_BOOT_PROFILE`
3. `AINDY_PLUGIN_PROFILE`
4. `AINDY_BOOT_MODE=runtime-only` -> resolves to `platform-only`
5. the selected manifest's `default_profile`

Manifest ownership and selection are separate from profile selection:

- `AINDY/runtime_plugins.json` is the runtime-owned manifest and is the source
  of truth for runtime-only boot.
- repo-root `aindy_plugins.json` is the app-owned manifest in the monolith and
  is the source of truth for app-profile boot.
- `AINDY_PLUGIN_MANIFEST` overrides manifest selection entirely.
- `AINDY_RUNTIME_PLUGIN_MANIFEST` overrides only the runtime manifest path.
- `AINDY_APP_PLUGIN_MANIFEST` overrides only the app manifest path.
- when no explicit profile is requested, the monolith prefers the app manifest
  if present; otherwise startup falls back to the runtime manifest

Ownership boundary:

- the runtime-owned manifest may declare only `runtime-built-in` extensions
- `first-party-app` and `external-third-party` extensions belong in app or
  explicitly selected non-runtime manifests, not in the runtime-only profile

## Supported Boot Behavior

- The selected boot mode is `runtime-only`.
- The selected boot profile is `platform-only`.
- Startup state reports `boot_mode=runtime-only`.
- `AINDY/runtime_plugins.json` resolves that profile to an empty plugin list.
- If `AINDY_BOOT_PROFILE` or `AINDY_PLUGIN_PROFILE` explicitly requests a non-empty
  profile that does not resolve or has no registered extensions, startup aborts rather
  than silently proceeding with an empty extension set.
- No `apps/*` bootstrap module is loaded in runtime-only mode.

This means the runtime repo can boot on its own as long as it ships the
runtime manifest, even if no app manifest exists beside it.

## Packaged Runtime Use

Canonical install command (*corrected 2026-12-26*; the editable install was the monolith-
transition instruction):

- `python -m pip install aindy-runtime` (released wheels on PyPI; the Docker image installs the
  pinned wheel the same way)
- `python -m pip install -e .` for a development checkout

Canonical runtime-only entrypoint after installation:

- `aindy-runtime serve`. The console script is the only one declared:
  `aindy-runtime` → `AINDY.runtime_only:main`.

*Corrected 2026-12-26:* `aindy-runtime-api` no longer exists. CI asserts that `aindy-runtime` is
the only console script. The generic ASGI entry is `uvicorn AINDY.main:app`, and its profile
follows the precedence above.

When an apps repo depends on the installed runtime, app-profile boot
should either:

- provide `aindy_plugins.json` in the working tree the process starts from, or
- set `AINDY_APP_PLUGIN_MANIFEST=/path/to/aindy_plugins.json`

Runtime-only boot does not depend on that app manifest existing.

Runtime-only boot can be paired with either supported API deployment profile:

- `single-instance`
- `distributed-api`

It must not be confused with `distributed-worker`, which is a worker process
role rather than an HTTP boot surface.

## Mounted Route Surface

Runtime-only mode still mounts runtime-owned HTTP surfaces. *Corrected 2026-12-26:* the
generated list is `AINDY/route_inventory.json` (136 routes, checked by
`scripts/check_route_inventory.py`); this is a summary of it.

- `GET /health` (and `/health/deep`, `/health/detail(s)`, `/health/domains`, `/health/sandbox`)
- `GET /ready`, `GET /readiness`, `GET /api/version`
- `/platform/*`, all methods (flows, observability, nodus, admin, agents, queue, keys, nodes,
  webhooks, memory, effects, syscall(s), tenants, db, ops)
- `/auth/*` (register, verify-email, login, logout, password, provider-keys, mcp-grants, admin)
- `/watcher/signals`, `/watcher/keys`, `/automation/logs*`, `/client/error`, `/client/vitals`
- `/apps/memory/*` (22 routes, including `POST /apps/memory/recall` and `/apps/memory/nodes`)
- `/apps/coordination/*` (13 routes)

What does not mount:

- app routers contributed by `apps/*` bootstrap registration such as
  `/apps/tasks/*` or `/apps/social/*`
- *corrected 2026-12-26:* `/apps/agent/*` (`run`, `runs`, `tools`, `trust`, `suggestions`,
  approve/reject/recover/replay). These routes moved to the apps repo on 2026-06-06 (see
  `ROUTE_OWNERSHIP_INVENTORY.md`). A runtime-only deployment can manage agent definitions
  (`/platform/agents`) but has no HTTP route that creates an agent run.
  `sys.v1.agent.execute` executes a run that is already approved; it does not create one.

Important interpretation:

- mounted route presence is not the same thing as stable downstream contract
- use `PUBLIC_RUNTIME_SURFACES.md` and `RUNTIME_STABILITY_INDEX.md` for stability interpretation

## Frontend Behavior

This section is descriptive of current runtime-only presentation behavior. It is
not the authoritative ownership boundary for UI concerns, which remains
narrower in `RUNTIME_BOUNDARY.md`.

> *Corrected 2026-12-26:* the client shell described below (with routes such as `/memory`,
> dashboard, tasks, analytics, growth and ARM) was the monolith's client, which lives in the apps
> repo. The runtime ships only the `/platform` operator SPA. That SPA mounts
> `SystemProvider skipBoot`, so it reports `boot_mode` as `"unknown"`, and its runtime-only
> branches never run (UI-BOOT-MODE-UNWIRED-1). Its last bullet still holds: `/platform` does not
> depend on `identity/boot` to render. Read the rest as historical.

Runtime-only mode is presented intentionally in the shipped client shell:

- the authenticated app shell redirects its default entry route to `/memory`
- app-profile navigation such as dashboard, tasks, analytics, growth, and ARM
  pages is hidden
- the remaining authenticated shell presents runtime-safe identity and memory
  surfaces
- admin users still retain the platform console entrypoints, but runtime-only
  navigation omits pages that are still backed by app-domain APIs
- the standalone `/platform` app no longer depends on `identity/boot` just to
  render its operator shell

This means runtime-only mode should appear as a deliberate runtime operator
surface, not as a partially broken monolith UI. It should not be described as a
fully hardened third-party platform.

## Baseline Agent Capability

The runtime agent layer stays available in platform-only mode with the generic
baseline only:

- generic planner prompt
- runtime-selected planner backend
- runtime-owned `memory.recall`
- runtime-owned `memory.write`
- default trigger evaluator
- runtime capability definitions: `execute_flow`, `read_memory`, `write_memory`, and
  `runtime_selftest` (*added 2026-12-26*)
- no-op completion hook
- empty tool suggestions unless a plugin registers a suggestion provider

This baseline is domain-agnostic by design. KPI enrichment, Infinity behavior,
and app-owned tools are not part of the runtime-only contract.

Planner dependency note:

- the planner contract is runtime-owned and provider-agnostic
- the default runtime-only backend is `runtime_local`, which does not require
  any external provider configuration
- the built-in compatibility backend may still call an external model provider
- that external provider choice is optional configuration, not part of the core
  planner contract

Agent enrichment boundary in runtime-only mode:

- planner context baseline: generic runtime prompt with an empty context block
- planner context enrichment: plugin-owned KPI or domain-memory guidance
- suggestions baseline: empty list
- suggestions enrichment: plugin-owned KPI-driven or persisted-loop suggestions
- completion baseline: no-op completion hook
- completion enrichment: plugin-owned post-run orchestration such as Infinity

## Memory And Tool Availability

Supported tool catalog:

- `memory.recall`
- `memory.write`
- `runtime.selftest`: a diagnostic that exercises the agent tool-execution path, with the
  `runtime_selftest` capability (*added 2026-12-26*)

The two memory tools dispatch directly to runtime/kernel-owned memory syscalls with
explicit capabilities:

- `memory.recall` → `sys.v1.memory.read`
- `memory.write` → `sys.v1.memory.write` (its `effect_syscall`, so the tool gate dedups it)

All three are registered by `platform_layer/runtime_agent_defaults.py::register()`, but only if
a plugin has not already registered a tool with the same name.

Unsupported app-owned tools fail predictably because they are not registered.
For example, `task.create` returns a normal tool-registry error instead of
silently proxying into an app layer.

## Health And Readiness

- `/health` is present in runtime-only mode.
- `/ready` is present in runtime-only mode.
- runtime state reports `boot_mode=runtime-only`
- runtime state reports `boot_profile=platform-only`
- runtime state reports `boot_profile_source=AINDY_BOOT_MODE` when booted through the first-class mode selector
- runtime state reports `deployment_profile` and `deployment_profile_source`
- runtime state reports `app_plugins_loaded=false`
- runtime state reports `app_plugin_count=0`

Health and readiness still honor the broader deployment contract for required
infrastructure such as PostgreSQL, Redis, worker mode, schema enforcement, and
event-bus requirements. Runtime-only means "no app plugins loaded", not "skip
platform safety checks".

Readiness scope:

- `/ready` means the runtime currently satisfies dependency and unsafe-condition
  checks for the active deployment profile
- it does not imply third-party extension trust, sandboxing, or a guarantee
  that every experimental surface is production-hardened

Readiness probe timing:

- `startup_complete=True` is published only after all startup phases finish
  (schema enforcement, syscall registration, flow registration, event bus start,
  WAIT-state rehydration, and startup hooks)
- `/ready` returns `503` until that point — a readiness probe hitting the runtime
  during startup will correctly receive not-ready; this is expected, not a defect
- `/health` remains reachable during startup for liveness checks; only `/ready`
  enforces the startup-complete gate
- admin account promotion (`AINDY_BOOTSTRAP_ADMIN_EMAIL`) runs before
  `startup_complete=True` is published, so it completes before the runtime serves
  any authenticated traffic

## Intentionally Unavailable Without Apps

These are outside the supported runtime-only contract:

- app-domain routers from `apps/*`
- app-owned agent tools beyond the runtime memory baseline
- app-owned planner enrichment and suggestion providers
- app-owned completion hooks and Infinity orchestration
- app-owned syscalls and startup hooks
- app-owned cross-domain flows registered only through app bootstrap

## Profile Boundary

`platform-only` and `default-apps` are distinct supported modes:

- `runtime-only` is the supported operator-facing mode and resolves to the `platform-only` profile.
- `default-apps` is the modular-monolith profile that loads `apps.bootstrap`.
- `platform-only` belongs to the runtime repo manifest and
  `default-apps` belongs to the apps repo manifest

Do not infer app behavior from runtime-only success, and do not describe
runtime-only support as if it included the app profile.
