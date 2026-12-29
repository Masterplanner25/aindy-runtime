---
title: "App Handoff — Runtime v2.49.1"
api_version: "1.0"
last_verified: "2026-12-28"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.49.1

A security patch. **Adopt it promptly if your `mcp` service (compose profile `public-mcp`) is running.** If it is
running and you can't upgrade straight away, stop it until you can.

There's no schema step: Alembic stays at `0022` and the schema contract at `2026-11-09`. No route started enforcing a
scope. No ui-kit or aindy-sdk release.

You are on **2.49.0**. Bump the `constraints.txt` pin to `==2.49.1` and release it as `docs/operations/DEPLOYMENT.md`
§7 says. The `mcp` service uses the API's image, so **recreate it too**: it keeps running the old code until you do.

> ## ★ After the deploy: confirm what you are running, in both containers
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, starlette; print(v.__version__, starlette.__version__)"
> docker exec <mcp-container> python -c "import AINDY._version as v, starlette; print(v.__version__, starlette.__version__)"
> # expect, from each: 2.49.1 1.11.2
> ```

**Upgrade Path Guard:** this release has no runtime schema change, so the guard's main job passes trivially. Its
`negative-control` job is the half that carries meaning here.

---

## 1. starlette 1.10.0 → 1.11.2: four upstream security fixes (#1216)

| Advisory | Severity | What it is |
|---|---|---|
| GHSA-g2cf-gvmv-xqv6 | high | denial of service through a client-chosen multipart charset, where forms are parsed |
| GHSA-r9ph-x68w-rx5r | medium | the router accepted a trailing newline in a request path |
| GHSA-c375-xmjr-3hg8 | medium | regex backtracking on routes with several parameters in one path segment |
| GHSA-x93w-7jmp-whwp | low | `StaticFiles` served NTFS alternate data streams on Windows |

**We read your `apps/`:** no route parses a form, and none has two parameters in one path segment. **Check your proxy:**
any rule that allows or denies by exact path should not be the only thing protecting a route.

A green `pip-audit` says nothing here: OSV returned none of the four for 1.10.0 on 2026-12-28.

**Behaviour that changes:** multipart text is always decoded as UTF-8 (latin-1 fallback), and a path ending in `%0A`
is a 404.

## 2. The MCP token check is attached to the endpoint (#1217)

With `AINDY_MCP_OAUTH` on, the bearer-token check now wraps the MCP endpoint's route instead of comparing request
paths. ChatGPT and claude.ai connectors see no difference, and existing grants keep working.

## 3. Other dependency changes (#1216)

idna 3.22, jiter 0.21.0, tqdm 4.70.2, prometheus-fastapi-instrumentator 8.1.1, and build bumps for the runtime's own
`/platform` UI and native crate. No action.

## 4. Your register

Nothing opens or closes with this release. **Asked:** the pin bump, the deploy of both services, the two confirm lines,
and one line saying whether the `mcp` service was running on 2.49.0 or earlier.
