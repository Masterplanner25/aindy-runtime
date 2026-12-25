---
title: "App Handoff — Runtime v2.46.0"
api_version: "1.0"
last_verified: "2026-12-25"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.46.0

This release answers **FR-72** and changes one default (DEC-150). There's no schema step: Alembic stays at `0022` and the schema contract at `2026-11-09`.
No route started enforcing a scope, and no Python dependency moved. No ui-kit or aindy-sdk release.

You are on **2.45.1**. Bump the `constraints.txt` pin to `==2.46.0` and release it as `docs/operations/DEPLOYMENT.md`
§7 says.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v; from AINDY.core.system_event_retention import retention_class_for as r; print(v.__version__, r('external.call.rejected'))"
> # expect: 2.46.0 operational
> ```

---

## 1. FR-72: an open circuit no longer writes permanent rows (DEC-151, #1100)

You asked for 1 and 2; both shipped. Ask 3 (a switch to pause the sweep) is declined in DEC-151, because with 1 an
open circuit costs about one refused call a minute.

- **The embedding sweep stops at the first refused call.** It used to try all 25 nodes every minute. The next run's
  first call is the breaker's probe once its 60-second window has passed.
- **A refused call is `external.call.rejected`**, operational class, with no `error.*` event. A call that reached
  OpenAI and failed is still `external.call.failed` + `error.external_call`, audit class, as before.
- **A `429` with code `insufficient_quota` is not retried**, by the OpenAI and DeepSeek clients or by the embedding
  service.

**Why you saw no `429`.** The breaker does let a probe reach OpenAI about every minute or two. Its `429` was
retried. By then the failed probe had reopened the breaker, so the retry was refused and that refusal replaced the
`429`. Now the probe records the real error.

**What to expect while credits are out.** Per hour: about 60 `external.call.rejected`, and about 30 to 60 pairs of
`external.call.failed` + `error.external_call` for the probes. Those failures say `429` and no credits, and stay
audit because they are real failures. You were at about 3,000 audit rows an hour.

**What this release does not do.**
- It doesn't remove the rows already written: audit rows are never pruned.
- Operational rows, `external.call.rejected` included, are pruned only when `AINDY_SYSEVENT_RETENTION=prune`.

If you want the rows already written gone, count first, then delete. The `NOT EXISTS` keeps any row another event
names as its parent:

```sql
-- count
SELECT type, count(*) FROM system_events e
WHERE type IN ('external.call.failed', 'error.external_call')
  AND e.payload->>'error' LIKE 'Circuit ''openai'' is %'
  AND NOT EXISTS (SELECT 1 FROM system_events c WHERE c.parent_event_id = e.id)
GROUP BY type;
-- then the same WHERE with DELETE FROM system_events e
```

**Asked:** a live report after the deploy, while the circuit is still open. Give the counts of
`external.call.rejected`, `external.call.failed` and `error.external_call` over one hour. FR-72 closes on it.

## 2. Default change: memory expansion returns similar nodes (DEC-150, #1098)

`AINDY_MEMORY_EXPAND_SIMILAR` now defaults on. `POST /memory/nodes/expand` and recall with `expand_results: true`
fill their `similar` lists with nodes at or above `AINDY_MEMORY_EXPAND_MIN_SIMILARITY` (0.75). They were empty before.
Each expanded node costs one vector query.

**Your code doesn't call either path**, so nothing changes for you unless you start using them. If you do, the 0.75
floor hasn't been measured on a production embedding model, and real `similarity` values would help. Set
`AINDY_MEMORY_EXPAND_SIMILAR=false` to keep the old answers.

## 3. Platform UI (#1097, #1099)

The runtime's own `/platform` UI now type-checks in CI and uses ui-kit 2.1.2. es-toolkit moved to 1.54.0 under
recharts. This is not your `client/`. ui-kit 2.1.2 is optional for you: it types `useAuth()` and `useSystem()`,
which returned `never` before.

## 4. Your register

**Opens:** nothing. **Closes on your report:** FR-72. **Asked:** the pin bump, the deploy, the confirm line, and the
FR-72 hour counts.
