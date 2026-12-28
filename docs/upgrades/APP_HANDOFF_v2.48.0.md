---
title: "App Handoff — Runtime v2.48.0"
api_version: "1.0"
last_verified: "2026-12-27"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.48.0

This release adds one readiness check and one opt-in switch (DEC-156), makes the runtime's table
lists public, and fixes four reported values. There's no schema step: Alembic stays at `0022` and
the schema contract at `2026-11-09`. No route started enforcing a scope, and no Python dependency
moved. No ui-kit or aindy-sdk release.

**If you are still on 2.46.0, read [`APP_HANDOFF_v2.47.0.md`](./APP_HANDOFF_v2.47.0.md) first.**
Its asks stand and this release includes it: a provider with no key is no longer called
(DEC-155), check for a leftover `dev-key`, and add the import guard. Bump straight to `==2.48.0` in
`constraints.txt` and release it as `docs/operations/DEPLOYMENT.md` §7 says.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v; from AINDY.db.model_registry import runtime_owned_table_names as o; print(v.__version__, len(o()))"
> # expect: 2.48.0 39
> ```

**Upgrade Path Guard:** this release has no runtime schema change, so the guard's main job passes
trivially. Its `negative-control` job is the half that carries meaning here.

---

## 1. `/ready` can fail with `syscall_registry` (DEC-156 a, #1197)

`/ready` now answers 503 with `syscall_registry` in `required_failures` when fewer syscalls are
registered than `SYSCALL_REGISTRY_MIN_COUNT`, meaning domain registration did not finish. It used
to answer 200, and only `/health/deep` showed the gap. A healthy boot registers all of them and is
unaffected. If your orchestrator or container healthcheck polls `/ready`, a boot that stops part-way
will now stay out of service, which is the intent.

## 2. New, opt-in: `AINDY_QUOTA_FAIL_CLOSED` (DEC-156 b, #1197)

Default off, and nothing changes unless you set it. With it on **and** `REDIS_URL` set, a quota-Redis
outage no longer falls back to per-process counting, which would let a tenant reach
N × `AINDY_QUOTA_MAX_CONCURRENT` across N API processes. Instead:
- admission is refused with `QUOTA_BACKEND_UNAVAILABLE`, which routes answer with **HTTP 503** (a
  tenant at its own limit still gets **429**);
- `/ready` fails with `quota_backend` until Redis is back.

Turn it on if over-admitting during an outage is worse for you than refusing work.

## 3. Values that were reported wrong, now right

- **`memory_writes_count` / `events_emitted`** on a Nodus run (#1193) now include the script's
  completed `sys()` writes and emits. They read 0 for them before. What is written or emitted is
  unchanged; only the counts change.
- **`GET /platform/nodus/schedule`** (#1192) reports each job's `next_run_at`. It was always `None` in
  the listing.
- **`SyscallResponseStatus`** (#1195) now has `PARTIAL` and `UNKNOWN`, the full envelope vocabulary.
  Values were only added.
- **`hostile-third-party`** (#1196) now requires the Redis, event bus, queue and worker its contract
  declares. It cannot be satisfied yet, so no deployment changes.

## 4. Asks for your repo

1. **Import the runtime's table list (ALEMBIC-TABLE-LIST-1, #1191).** Your `alembic/alembic/env.py`
   keeps a hand-copied `_RUNTIME_TABLES`. It lacks six runtime tables (`effect_records`,
   `effect_reversals`, `mcp_oauth_clients`, `mcp_oauth_grants`, `nodus_workflows`,
   `user_provider_keys`) plus `memory_nodes` and `memory_links`. So app autogenerate treats them as
   app tables. Replace it with:

   ```python
   from AINDY.db.model_registry import runtime_owned_table_names

   _RUNTIME_TABLES = set(runtime_owned_table_names())
   ```

   That is every runtime-owned table, Alembic-tracked or `create_all`-managed: 39 today. It is
   exactly the set your `include_object` should drop. `AINDY.db.model_registry` is a public module.
   The runtime's own `env.py` uses the derived list since this release.
2. **Still open from 2.47.0:** the import guard (API-CONTRACT-UNENFORCED-1) and the `dev-key` check.

## 5. Your register

**Opens:** nothing. **Closes on your report:** ALEMBIC-TABLE-LIST-1 (app half), when your
`env.py` imports the list. **Asked:** the pin bump, the deploy, the confirm line, ask 1, and
2.47.0's two asks if not done.
