---
title: "App Handoff — Runtime v2.49.0"
api_version: "1.0"
last_verified: "2026-12-27"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.49.0

This release changes which transaction an in-request event rides (DEC-158), makes plugin signing
usable, and corrects the provenance summary. There's no schema step: Alembic stays at `0022` and
the schema contract at `2026-11-09`. No route started enforcing a scope, and no Python dependency
moved. No ui-kit or aindy-sdk release.

**If you are still finishing 2.48.0, bump straight to `==2.49.0`.** 2.49.0 includes everything in
2.48.0 and 2.47.0, and those handoffs' asks stand (§4). Release it as `docs/operations/DEPLOYMENT.md`
§7 says.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, inspect; from AINDY.core.system_event_service import emit_system_event as e; print(v.__version__, 'independent' in inspect.signature(e).parameters)"
> # expect: 2.49.0 True
> ```

**Upgrade Path Guard:** this release has no runtime schema change, so the guard's main job passes
trivially. Its `negative-control` job is the half that carries meaning here.

---

## 1. In-request events follow the request's transaction (DEC-158, #1202)

`emit_system_event` given the request's own session **during the route handler** used to commit the
handler's pending writes on the spot, so a later failure could not undo them. If the event failed
to persist, it rolled the session back instead, discarding them. Now an event about the request's
own work rides its transaction: it lands with the handler's writes and rolls back with a failure.

Events that record something **already final** are written in their own transaction and survive a
failed request:
- `external.call.*` and `error.external_call`: the call left the process. In FR-72's hour you saw
  25 `error.external_call` against 33 `external.call.failed`. The two now survive together.
- the `auth.*` events, whose changes commit before the event;
- `platform.secret_key.rotated`.

**What to check in your code:** if an app route handler calls `emit_system_event(db=<the request's
session>, …)` for something that has already happened outside the transaction (an email sent, a
provider call made), pass `independent=True`. Otherwise that event now rolls back when the request
fails. Calls outside a route handler, with their own session, are unchanged. `queue_system_event`
is unchanged.

## 2. Plugin signing can be switched on (#1201)

New `AINDY_TRUSTED_SIGNING_KEYS`: base64 raw Ed25519 public keys, logged at boot by fingerprint. A
signed plugin bundle verifies against them. `AINDY_REQUIRE_SIGNED_PLUGINS` is still default off.
You produce no signed bundles, so **leave both unset**. If you ever turn enforcement on, set keys
first: on a production-safe profile it refuses unsigned or untrusted external plugin artifacts.

## 3. The provenance summary (#1203)

The `extension_provenance` block in the health payloads gains `unverified_count` and
`by_verification`. `derived_count` now counts `runtime-derived` entries only; it used to include
two unchecked classes. Nothing changes unless you read those counts.

## 4. Asks for your repo

1. **FR-15: confirm the original gap is gone.** You filed FR-15 after a 177-second Genesis gap
   (`docs/handoffs/DEFECT_GENESIS_MESSAGE_LATENCY.md`). Its thread-mode fix has been on by default
   since 2026-09-01, and your API runs thread mode. The runtime closed FR-15 on that basis
   (DEC-157). A line confirming you no longer see the gap would complete the record.
2. **Still open from 2.48.0:** import `runtime_owned_table_names()` in place of your hand-copied
   `_RUNTIME_TABLES` (ALEMBIC-TABLE-LIST-1).
3. **Still open from 2.47.0:** the import guard (API-CONTRACT-UNENFORCED-1) and the `dev-key` check.

## 5. Your register

**Opens:** nothing. **Closes on your report:** FR-15's confirmation, ALEMBIC-TABLE-LIST-1 (app half),
API-CONTRACT-UNENFORCED-1. **Asked:** the pin bump, the deploy, the confirm line, §1's check of your
own emits, and §4.
