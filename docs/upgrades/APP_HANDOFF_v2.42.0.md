---
title: "App Handoff — Runtime v2.42.0"
api_version: "1.0"
last_verified: "2026-11-29"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.42.0

**No schema step**: Alembic stays at `0022` and the schema contract at `2026-11-09`. No ui-kit or aindy-sdk release.
**nodus-lang 5.21.0 → 6.0.1**, a nodus major (§1). Your scripts pass it as they are (§2).

You are on **2.41.0**. 2.41.1 is a security patch whose ask stands (`APP_HANDOFF_v2.41.1.md`: you set
`AINDY_NODUS_MAX_MEMORY_MB=256`, so you were exposed). Going straight to 2.42.0 carries it too; read that handoff's §1
first.

Bump the `constraints.txt` pin to `==2.42.0` (your contract test moves the floor with it). You don't pin `nodus-lang`
yourselves, so the runtime's `==6.0.1` decides it. Release it as `docs/operations/DEPLOYMENT.md` §7 says: CI publishes
`ghcr.io/masterplanner25/aindy-api:<sha>`, and `deploy_stack.py <sha>` on the server recreates `api` and `mcp`.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> # expect: 2.42.0 6.0.1
> ```

---

## 1. nodus-lang 6.0.1 (#1013)

nodus 6.0.0 turns the warnings its 5.x releases staged into errors, and 6.0.1 fixes what was found after it. A `.nd`
script can now fail where it used to warn:

- **An unknown type name in an annotation is a syntax error**: `fn f(a: itn)` used to mean `any`.
- **Two workflow steps with no order between them that write the same `state` cell and lose an update fail the run**
  (`kind: "workflow_error"`). Order them with `after`, or declare the cell's merge (`with { merge: "sum" }`,
  `"append"`, or `"any"` for deliberate last-write-wins).
- **A `worker:` declaration with no registered dispatcher fails the workflow.** The runtime registers none.
- **`run_loop()` called from an imported module fails**; use `wait(task)`.
- **Records compare by value**, and **`.tl` source files are gone** (rename to `.nd`).
- A workflow error's message now starts `Workflow error at …` instead of `Workflow_error error at …`; `error["kind"]`
  is unchanged. If anything matches on the message text, update it.

**The workflow store:** nodus 6 made SQLite its default store and refuses to open it beside JSON run records it
cannot see. The runtime's worker has declared `sqlite` explicitly since 2.11.0, which nodus honours, so your
`NODUS_RUN_STATE_ROOT` volume (`/var/lib/aindy/nodus-state`) needs nothing done to it, whatever it holds.

## 2. Your scripts

We ran nodus 6.0.1's `nodus check` on all six `.nd` files at your `origin/main` `d80ef12`: each reads `OK`.

- `infinity_recalc_v1`, `reasoning_apply_v1`, `piece_answers_v1`, `share_drafts_v1`: one step each.
- `archive_published_work_v1`: four steps, each `after` the one before, so no two are unordered.
- `resolution_check_v1`: a plain script, no workflow.

None uses a type annotation, `worker:`, `run_loop()`, a record or an import. Anything new you write is checked with
`nodus check <file>` against the installed nodus.

## 3. Your register

Nothing is open. **Asked in this release:** the pin, the deploy and the confirm line.
