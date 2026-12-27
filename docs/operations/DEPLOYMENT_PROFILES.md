---
title: Deployment Profiles
last_verified: "2026-12-27"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Deployment Profiles

> **Re-verified 2026-12-27** against `AINDY/platform_layer/deployment_contract.py`,
> `leadership.py` and `startup.py`. The three profiles below are described correctly: their
> enforcement examples, worker-presence rule, lease defaults (20 s heartbeat, 60 s TTL,
> `background_task_leases`) and runtime-state keys all match the code. *Added:* the fourth
> profile the code accepts, `hostile-third-party`, which this doc never listed. Filed
> HOSTILE-PROFILE-REQUIRES-1: some of that profile's checks do not run.


This document defines the runtime-owned deployment topology contract.

Boot mode and deployment profile are separate axes:

- boot mode controls which HTTP and extension surface is mounted
- deployment profile controls which infrastructure guarantees must exist

`AINDY_BOOT_MODE=runtime-only` selects the runtime-only surface.
`AINDY_DEPLOYMENT_PROFILE` selects the deployment topology.

Operator scope note:

- profile enforcement covers dependency and runtime-condition guarantees for the
  declared topology
- it does not imply extension isolation, third-party code trust, or a broader
  platform security certification

If `AINDY_DEPLOYMENT_PROFILE` is unset:

- API startup infers the profile from `EXECUTION_MODE`
- worker startup defaults to `distributed-worker`

## Runtime-Owned Profiles

| Profile | Process role | Required execution mode | Required infrastructure | Notes |
| --- | --- | --- | --- | --- |
| `single-instance` | API | `thread` | PostgreSQL, runtime schema | Redis is optional. No separate worker is required. WAIT/RESUME is local-only when Redis is absent. |
| `distributed-api` | API | `distributed` | PostgreSQL, runtime schema, Redis, event bus, durable queue backend, at least one worker process | This is the multi-instance API contract. `AINDY_EVENT_BUS_ENABLED=false` and `AINDY_CACHE_BACKEND=memory` are rejected. |
| `distributed-worker` | Worker | `distributed` | PostgreSQL, runtime schema, Redis, durable queue backend | The worker process consumes queued work and can participate in lease-based background leadership. |
| `hostile-third-party` *(added 2026-12-27)* | API | `distributed` | Everything `distributed-api` needs, plus a `strong_sandbox_vm` runner, a pinned sandbox runtime identity and verified sandbox attestation | `experimental`. Meant to be the profile for cloud-marketplace and untrusted-tenant-plugin execution (CLOUD-2). **It cannot be satisfied today:** no `aindy-sandbox-vm` launcher exists (SANDBOX-LAUNCHER-1), and the strong tier is Linux-only. |

Support interpretation:

- these rows describe runtime-owned profile mechanics and dependency requirements
- they do not by themselves imply identical support level or claim strength across all deployment narratives
- current supported posture should be interpreted through `PROFILE_SUPPORT_MATRIX.md`

## Enforcement

Startup validation now fails when the selected profile and process configuration disagree.

Examples:

- `single-instance` with `EXECUTION_MODE=distributed` -> rejected
- `distributed-api` without `REDIS_URL` -> rejected
- `distributed-api` with `AINDY_EVENT_BUS_ENABLED=false` -> rejected
- `distributed-api` with `AINDY_CACHE_BACKEND=memory` -> rejected
- `distributed-worker` with `EXECUTION_MODE=thread` -> rejected
- `hostile-third-party` gets the same four `distributed-api` checks, plus the plugin-sandbox
  policy check *(added 2026-12-27)*.

For the distributed API profile, worker presence is a required dependency:

- development may surface an explicit unsafe degraded condition when no worker heartbeat is visible yet
- production startup fails rather than presenting a healthy distributed API with no workers

*Note 2026-12-27:* this worker check, and Redis counting as critical on `/ready`, apply only to
`distributed-api`. Both key off `redis_required()`, which tests for that profile alone, so
`hostile-third-party` gets neither, although its contract lists Redis and a worker as required
(HOSTILE-PROFILE-REQUIRES-1). The same function feeds the `requires` block of the deployment
contract payload, which therefore reports `redis: false` and `worker: false` under it.
*Fixed on `main` 2026-12-27 (#1196):* the four `*_required()` functions now read the active
profile's `required_dependencies`. So `hostile-third-party` gets the worker-presence check, makes
Redis critical on `/ready`, and reports all four as required, while `single-instance` and
`distributed-api` are unchanged. This ships in the release after 2.47.0.

This should be read together with:

- `DEGRADED_MODE_MATRIX.md` for readiness and fallback truth
- `DEPENDENCY_CRITICALITY_MATRIX.md` for dependency impact by profile
- `PROFILE_SUPPORT_MATRIX.md` for what the runtime is currently willing to claim as supported

## Background Leadership

Background scheduler semantics differ by profile:

- `single-instance`: `in-process`
- `distributed-api`: `lease-elected`
- `distributed-worker`: `lease-elected`
- `hostile-third-party`: `lease-elected` *(added 2026-12-27)*

Lease-elected means exactly one participating runtime process becomes leader at a
time through the runtime lease table. Follower processes remain API- or queue-only.

This is enforced (LEASE-1, `AINDY/platform_layer/leadership.py`): a leader is the
process that atomically holds the row in `background_task_leases`. Each lease-electing
process runs a `BackgroundLeadershipElector` that claims/renews the lease on a
heartbeat (`AINDY_BACKGROUND_LEASE_HEARTBEAT_SECONDS`, default 20s) within a TTL
(`AINDY_BACKGROUND_LEASE_TTL_SECONDS`, default 60s). On leader death the lease
lapses and a follower takes over within at most one TTL; a leader that loses the
lease stands its scheduler down to avoid split-brain. The lease is released on
graceful shutdown so a standby is promoted immediately. The `single-instance`
profile is `in-process`: a single local process, no lease.

## Runtime State And Health

Runtime state now reports:

- `process_role`
- `deployment_profile`
- `deployment_profile_source`
- `background_leadership_mode`

`/health` and `/ready` include the active deployment profile through the
deployment contract payload and readiness checks.

## Runtime-Only Boot Pairing

`runtime-only` boot may be paired with:

- `single-instance`
- `distributed-api`
- `hostile-third-party` (*added 2026-12-27*; `supports_runtime_only_boot: True` in the contract)

It must not be confused with `distributed-worker`, which is a worker process role
rather than an HTTP surface selection.
