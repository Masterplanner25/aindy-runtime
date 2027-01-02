---
title: "App Handoff — Runtime v2.49.2"
api_version: "1.0"
last_verified: "2027-01-02"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.49.2

**Upgrade promptly if more than one user can sign in to your stack.** This is a security patch, and a later advisory
will carry the details.

There's no schema step: Alembic stays at `0022` and the schema contract at `2026-11-09`. No route, scope or environment
variable changes. No ui-kit or aindy-sdk release.

You are on **2.49.1**. Bump the `constraints.txt` pin to `==2.49.2` and release it as `docs/operations/DEPLOYMENT.md`
§7 says. The `mcp` service uses the API's image, so **recreate it too**.

> ## ★ After the deploy: confirm what you are running, in both containers
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> docker exec <mcp-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> # expect, from each: 2.49.2 6.8.0
> ```

**Upgrade Path Guard:** this release has no runtime schema change, so the guard's main job passes trivially. Its
`negative-control` job is the half that carries meaning here.

---

## 1. Memory feedback and child links check the node's owner (#1221)

Recording an outcome on a memory node, and linking the children named in `extra["children"]` when a node is saved, now
follow the owner rule the other memory writes already used. A node the caller doesn't own is skipped, with no error.

`MemoryFeedbackEngine.record_usage` now **requires** `user_id`. We searched your repo and found no direct use of it.

**We expect no visible change on your stack, but we have not run this against it.**

## 2. nodus-lang 6.7.0 → 6.8.0 (#1220)

An upstream security fix (GHSA-jcm2-32jj-vqcq). The runtime was not exposed: a guest script can write only to its own
temporary directory. 6.7.1, included, stops a program failing because its bytecode cache could not be written.

`nodus.services.api` is removed upstream. We found no import of it in your repo.

## 3. Your register

Nothing opens or closes with this release. **Asked:** the pin bump, the deploy of both services, and the two confirm
lines.
