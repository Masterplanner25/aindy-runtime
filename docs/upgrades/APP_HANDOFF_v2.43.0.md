---
title: "App Handoff — Runtime v2.43.0"
api_version: "1.0"
last_verified: "2026-11-29"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.43.0

**No schema step**: Alembic stays at `0022` and the schema contract at `2026-11-09`. No dependency change, no SPA
change, no ui-kit or aindy-sdk release.

You are on **2.42.0**. Bump the `constraints.txt` pin to `==2.43.0` (your contract test moves the floor with it) and
release it as `docs/operations/DEPLOYMENT.md` §7 says: CI publishes `ghcr.io/masterplanner25/aindy-api:<sha>`, and
`deploy_stack.py <sha>` on the server recreates `api` and `mcp`.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v; print(v.__version__)"
> # expect: 2.43.0
> ```

---

## 1. Syscall strict idempotency is the default (#1022, DEC-141)

`AINDY_SYSCALL_IDEMPOTENCY_STRICT` now defaults **on**. On PostgreSQL, when two callers race the same
`EXACTLY_ONCE` syscall, the second waits for the first and replays its result instead of running the handler again.
Only `0`, `false`, `no` or `off` turn it off. **Unset and empty both mean on.**

**What this means for you:** your `.env` sets it to `1`, and you have run it that way since 2026-09-30. Your
readout on 2026-10-07 is the evidence the default moved on. `docker-compose.prod.yml` passes
`${AINDY_SYSCALL_IDEMPOTENCY_STRICT:-}` to `api`, and to `mcp` through the `api-env` anchor. Before this release an
empty value meant off; now it means on. If the server's `.env` sets `1`, nothing changes. If it does not set the
variable, `api` and `mcp` both turn strict on with this release. To keep the old behaviour on either one, set `0`.

**Cost:** each engaged dispatch issues two more statements (`pg_try_advisory_lock`, `pg_advisory_unlock`) on a
connection it returns right away. The tool path is unchanged: `AINDY_TOOL_IDEMPOTENCY_STRICT` is still off by
default.

## 2. Strict mode holds above the pool size (#1017, DEC-140)

Before this release, every caller waiting on the strict lock held a pooled connection for the whole wait. Once
concurrent duplicates outnumbered `DB_POOL_SIZE` + `DB_MAX_OVERFLOW`, callers ran the effect anyway, and every
other request on the process queued behind the exhausted pool. Waiting callers now hold nothing between attempts.

On runtime 2.42.0, measured on your server's Postgres: 32 concurrent callers on the default pool ran the handler
14 times for 8 keys, with a 30 s stall. On 2.43.0, 32, 40 and 60 callers each ran once per key in under a second.
Your 8-way probe never reached the cliff, and your `api` pool (20 + 40) put it further away. `mcp`'s pool (5 + 5)
did not.

## 3. Two fixes from a consumer's soak (#1019, #1020)

- **A cold burst of tool calls starts one capability-provider worker, not one per call.** 25 concurrent first calls
  used to start 25 worker interpreters (about 1.8 GB). They now start one (about 93 MB).
- **Importing `AINDY.services.auth_service` off the main thread no longer fails.** It used to call
  `signal.signal(SIGHUP)` at import, and the module was left half-imported. Under `aindy-runtime serve` the import
  happens on the main thread, so `api` was not affected.

## 4. Your register

Nothing is open. **Asked in this release:** the pin, the deploy and the confirm line. Also check whether the
server's `.env` sets `AINDY_SYSCALL_IDEMPOTENCY_STRICT` (§1), and set `0` only if you want strict off.
