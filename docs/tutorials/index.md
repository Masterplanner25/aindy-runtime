---
title: "Tutorials"
last_verified: "2026-12-27"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Tutorials

> **Re-verified 2026-12-27** against `routes/auth_router.py`, `services/auth_service.py`
> (scope enforcement, operator check), `routes/flow_router.py`, `routes/platform/nodus_router.py`
> and `flows_router.py`, `memory_address_space.py`, the flow registries on a booted bare
> runtime, and aindy-sdk 1.2.1's `client.py`. The prerequisites hold. Corrected inline:
> - The login password did not match the one QUICKSTART registers.
> - "`NODE_REGISTRY` is empty on a bare runtime" was wrong.
> - `NODUS-RESUME-BRIDGE-1` has shipped (2.14.0).
> - The exported `AINDY_API_KEY` collides with a server setting of the same name.
>
> The three tutorials themselves are verified in their own PRs.

Three tutorials. Each takes under ten minutes, runs against a **bare runtime** — no app
plugins, no custom nodes — and ends with something you can see in memory.

| # | Tutorial | What you'll see |
|---|---|---|
| 1 | [Memory-Driven Task Analyzer](./01-memory-driven-workflow.md) | Write → read → analyze in a Nodus script → write back → emit |
| 2 | [Event-Driven Automation](./02-event-driven-automation.md) | A script suspends the run; a resume re-runs it with the approval payload. ~~**On 2.13.0 the payload never arrives** (`NODUS-RESUME-BRIDGE-1`, fixed on `main` 2026-09-13) — the tutorial shows exactly where.~~ *Updated 2026-12-27:* the fix shipped in **2.14.0**; on any current release the payload arrives. |
| 3 | [Scheduled Intelligence](./03-scheduled-execution.md) | The same kind of script on a cron, with a webhook on its event |

> **Corrected 2026-09-13, then run live against 2.13.0 the same day.** Every call was checked
> against the SDK source, the runtime's syscall registry and routes, and the installed Nodus
> interpreter (5.13.0); then all three complete scripts were executed against a real server.
> Tutorials 1 and 3 complete. Tutorial 2 reached its resume and stopped on a runtime defect it
> documents (`NODUS-RESUME-BRIDGE-1` — fixed on `main` later the same day; 2.13.0 still has it). The
> previous versions had been "re-validated on relocation" in June with inline *Runtime note*
> callouts — but the callouts described things that do not exist (`event.wait()`, `emit()`,
> `sys.v1.event.wait`, a `flat` key on `memory.tree`, an `analyze_tasks` flow), and every
> script in them failed to parse on the current interpreter (`if`/`while` need parentheses
> since nodus 5). The largest correction is in Tutorial 2: a guest script does not "pause
> mid-execution and pick up where it left off" — it exits, and **runs again from the top** on
> resume. The tutorial now shows that shape.

## Prerequisites

**1. A running server.** Follow [`docs/operations/QUICKSTART.md`](../operations/QUICKSTART.md)
up to and including the *Create the first admin* step. You need Postgres; SQLite is for unit
tests only.

**2. An admin token.** The SDK accepts either a platform API key (`aindy_…`, sent as
`X-Platform-Key`) or a JWT (sent as `Bearer`). The simplest path is the JWT of the admin you
just created — an admin JWT carries every scope, including `platform.admin`, which Tutorial 2's
resume step needs:

```bash
curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "changeme1"}'   # the password QUICKSTART registered
# {"status": "success", "data": {"access_token": "eyJ...", "token_type": "bearer", ...}, ...}
#   ^ the token is under data — every route answers in the pipeline envelope

export AINDY_BASE_URL="http://localhost:8000"
export AINDY_API_KEY="eyJ..."        # data.access_token — the SDK's parameter is named api_key
```

*Corrected 2026-12-27:* the login line used `changeme`, but QUICKSTART registers `changeme1`, so
the login failed with 401.

*Note 2026-12-27:* **do not start the server from this shell.** The tutorial scripts read
`AINDY_API_KEY`, and so does the runtime, as its own machine-to-machine bearer key (see
QUICKSTART). A server started here would take your JWT as that key. Run `aindy-runtime serve` in
another shell, or `unset AINDY_API_KEY` first.

If you would rather use a scoped key, mint one at `POST /platform/keys` as that admin with
scopes `memory.read`, `memory.write`, `flow.execute`, `event.emit` (Tutorials 1 and 3) plus
`platform.admin` (Tutorial 2's resume) and `webhook.manage` (the optional webhook steps).
`KEY-SCOPE-ESCALATION-1`: a key can only be granted scopes its creator holds.

**3. Your tenant id.** Memory paths are `/memory/{tenant}/{namespace}/{type}/{id}` and the
tenant is your user id — the JWT's `sub`. Tutorial 1 Step 1 derives it (`tenant_from_jwt`);
Tutorials 2 and 3 import that helper. A path under any other tenant is refused with
`TENANT_VIOLATION` — which is what every previous version of these tutorials did on its first
line of real work (`/memory/demo/…` put `demo` in the tenant slot).

**4. The SDK.**

```bash
pip install "aindy-sdk>=1.0.1"   # imported as `aindy_sdk`
```

**Use aindy-sdk ≥ 1.0.1.** 1.0.0 had three wire mismatches against this runtime, found when
these tutorials were first run live (`docs/handoffs/SDK_HANDOFF_1_0_0_wire_mismatches.md`):
`events.emit()` sent `type` for `event_type`, `nodus.upload_script()` sent `source` for
`content`, and `memory.tree()`'s docstring promised a `flat` key that does not exist. All three
shipped in 1.0.1 (2026-09-21) and the tutorials use the typed methods again — each was
re-verified against a live 2.22.0 server with the published 1.0.1 the same day.

**5. On Windows,** `set PYTHONIOENCODING=utf-8` before running the scripts — the sample
output uses `→` and `•`, which the default console code page cannot encode.

## What the tutorials deliberately do not use

- **Custom flow nodes.** `POST /platform/flows` requires `platform.admin` *and* every node
  named in the flow to exist in `NODE_REGISTRY` — ~~which is empty on a bare runtime~~ (*corrected
  2026-12-27:* a booted bare runtime registers 37 nodes and 32 flows, but all of them back the
  runtime's own routes (`memory_*_node`, `flow_run_*_node`, `agent_*`, `observability_*`). None is a
  building block for a tutorial flow.) Composable nodes come from app plugins. The analysis step in Tutorial 1 is therefore a Nodus script run through
  `POST /platform/nodus/run` (`flow.execute` scope), which the runtime owns end to end.
- **`sys.v1.flow.run` from a script.** Same reason: a bare runtime has no flow meant for a script
  to run (its registered flows are the route flows above).
- **Bus-delivered event payloads.** An event emitted through `sys.v1.event.emit` can *wake* a
  waiting run, but the event bus carries no payload — the resumed script would see nothing.
  Tutorial 2 resumes through `POST /platform/flows/runs/{run_id}/resume`, the one path that
  injects the payload. (`WAIT-PAYLOAD-PATH-1` in `TECH_DEBT.md` records the asymmetry.)
