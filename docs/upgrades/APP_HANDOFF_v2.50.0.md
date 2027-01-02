---
title: "App Handoff — Runtime v2.50.0"
api_version: "1.0"
last_verified: "2027-01-02"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.50.0

**Upgrade promptly: this carries an upstream security release, nodus-lang 6.9.0.**
**Schema step: Alembic `0023`.** No route is added or removed. No ui-kit or aindy-sdk release.

You are on **2.49.2**. Bump the `constraints.txt` pin to `==2.50.0` and release it as `docs/operations/DEPLOYMENT.md`
§7 says, with the schema step in §0. The `mcp` service uses the API's image, so **recreate it too**.

> ## ★ After the deploy: confirm what you are running, in both containers
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> docker exec <mcp-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> # expect, from each: 2.50.0 6.9.0
> ```

---

## 0. ★ Schema step: Alembic `0023`, three new columns

The runtime head moves **`0022` → `0023`**, and the schema contract **`2026-11-09` → `2027-01-02`**. It adds a nullable
`caller_limit` JSON column to `flow_runs`, `job_logs` and `nodus_scheduled_jobs`. No row is rewritten.

`aindy-runtime bootstrap-schema` exits **3** (additive reconcile required) until it is applied. Your stack runs with
`AINDY_BOOTSTRAP_RECONCILE=false`, so **the new container stops on its first boot** unless you do one of these:

- apply it first, from the new image: `aindy-runtime bootstrap-schema --reconcile`; or
- set `AINDY_BOOTSTRAP_RECONCILE=1` for this deploy.

It ends with `stamped alembic_version_runtime from revision 0022 to 0023`. The running 2.49.2 containers are not
affected by the extra columns, so it can be applied before they are replaced. Take your usual backup first.

## 1. A script started with an API key is held to the key's scopes (DEC-161, #1225, #1226)

A Nodus script started with an API key or an MCP sign-in may do only what that credential's scopes allow. The limit
stays with the run, job or schedule it creates. The table is `docs/runtime/NODUS_DEVELOPER_GUIDE.md` §1.2.

**We expect no change on your stack.** Your only platform keys are watcher keys, which cannot start a script, and you have
no stored schedules. Your six workflows are started by your own code, and a signed-in user's work is not limited.

**If you later issue keys that run scripts:** a script that calls one of your own syscalls needs a key with
`platform.admin`, because no narrower scope names an app syscall.

`AINDY_SCRIPT_CALLER_LIMIT=0` turns the check off.

## 2. `allowed_operations` is enforced (DEC-162, #1227)

`POST /memory/nodus/execute`, and your `memory.nodus.execute` job handler behind it, now hold the script to
`allowed_operations` while it runs. The default is reads only, and that now covers `sys("sys.v1.memory.write")`. We found
nothing in your client that sends this request. No change to your handler is needed.

## 3. MCP servers on a network need callers to authenticate (DEC-159, DEC-160, #1224)

**Your `mcp` service is unaffected:** it runs with `AINDY_MCP_OAUTH=on`, and your launcher already refuses HTTP without
it. Your stdio launcher is unaffected too.

## 4. nodus-lang 6.8.0 → 6.9.0 (#1228)

An upstream security release (GHSA-wrxh-g24r-p8xc). None of its behaviour changes touches your `.nd` files: they import
nothing, and the runtime grants a script neither subprocess nor network access.

## 5. Your register

Nothing opens or closes with this release. **Asked:** the pin bump, the schema step, the deploy of both services, and the
two confirm lines. **We have not run this version against your stack.**
