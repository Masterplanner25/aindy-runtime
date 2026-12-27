---
title: "Docset Changelog"
last_verified: "2026-12-27"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Docset Changelog

This file records notable changes to the runtime docset structure and governance layer.

It is intentionally short.

> **Re-verified 2026-12-26.** The two entries dated 2026-08-13 and the one dated 2026-05-29 are
> records and are left as written. Since August the docs have been restructured and every
> current doc has been re-verified, and neither was recorded here. Both are now added below,
> the restructure entry retroactively and marked as such. The claims in the older entries that
> still bind were checked: `APP_ROUTERS` is still exactly `memory_router` and
> `coordination_router`, and `status: complete` is still defined in
> `RUNTIME_DOCSET_GOVERNANCE.md`.

---

## 2026-12-26 — re-verification pass over `runtime/`, `operations/`, `governance/` and `tutorials/`

A one-doc-per-PR pass, run 2026-12-25 to 2026-12-27 (PRs #1103 to #1186). Each doc was read
against source, its `last_verified` was set to the day it was checked, and it got a dated
"Re-verified" banner. Every correction is marked inline (*Corrected YYYY-MM-DD*) instead of
silently rewritten. Findings that were defects rather than doc errors were filed in
`TECH_DEBT.md`, not fixed in the doc PR.

- **`docs/runtime/`:** complete. `SANDBOX_ESCAPE_AUDIT.md` is deliberately excluded; it is
  appended at every release, so its own date is not a staleness signal.
- **`docs/governance/` and `docs/operations/`:** complete (*updated 2026-12-27*), governance
  first. `COMPARATIVE_RESEARCH_INDEX.md` was skipped by the owner's choice: it records the
  comparative audits of other systems, not governance.
- **The operations docs had drifted most from the code** (2026-12-27). Status tables lagged
  their enums (`CONDITION_CODES.md`: flows end `success`, not `completed`), and
  `DEGRADED_MODE_MATRIX.md` promised readiness checks that do not exist
  (DEGRADED-MATRIX-UNMET-1). The quickstart's Option A could not start the api as written: it
  never said to set `DATABASE_URL`, and the README's Quickstart had the same gap.
- **`docs/tutorials/`:** complete (2026-12-27). Each tutorial was verified by **running it** against
  a local server built from `main`, not by reading. Running them found what reading had missed: a
  login password that did not match QUICKSTART's, a Step 7 that crashed, two execution-record
  counters that ignore `sys()` (NODUS-RESULT-COUNTERS-1), and a schedule listing that never reports
  `next_run_at` (SCHEDULE-NEXT-RUN-1).
- **Out of scope by the owner's decision (2026-12-27):** `docs/design/`, `docs/upgrades/`,
  `docs/handoffs/` and `docs/archive/` are historical records and are not verified or updated.
- **CLAUDE.md registry scope** (DEC-154, 2026-12-27): findings from this pass went into
  `TECH_DEBT.md`. A CLAUDE.md registry line is kept only for a P0–P2, or for a P3 that is a trap.
- **The most-repeated error this time:** describing what a mechanism was *meant* to do rather
  than what it does. Examples: "every handler emits the contract" (ERROR-SHAPE-DRIFT-1), "guest
  memory writes are deferred" (NODUS-MEMORY-IMMEDIATE-1), and "`uvicorn
  AINDY.runtime_only:app` boots runtime-only" (RUNTIME-ONLY-UVICORN-1).
- **Hand-copied lists that nothing compares,** found drifted in several places:
  `SYSCALL_REFERENCE.md` (SYSCALL-REF-SYNC-1), `SDK_CONTRACT.md`'s stable table
  (SDK-CONTRACT-SYNC-1), the `_RUNTIME_TABLES` allowlists (ALEMBIC-TABLE-LIST-1), and this
  docset's own index (DOCS-INDEX-SYNC-1).
- **`docs/README.md`:** it said every live file was listed, but two were missing
  (`runtime/DURABLE_STATE_OWNERSHIP_CONTRACT.md` and `governance/AGENT_EXPERIENCE.md`). Both
  are added.

`docs/upgrades/` (63 files) and `docs/design/` (30) are historical records. They are not part of
this pass unless someone decides otherwise.

---

## 2026-09-13 — the docs split out of `docs/runtime/` (*recorded retroactively 2026-12-26*)

Until that day almost every doc lived in `docs/runtime/` (108 files), and three governance docs
sat at `docs/platform/governance/`, a path copied verbatim from the monolith. Six PRs that day
split the docset:

| PR | Change |
|---|---|
| #644 | `docs/upgrades/`: per-release app handoffs moved out of `docs/runtime/` and indexed |
| #645 | `docs/handoffs/`: outbound handoffs to Nodus, with per-ask status |
| #646 | five completed audit/plan docs archived after folding in their orphan findings |
| #647 | `docs/design/`: scope/design/program/proposal docs, with a status index |
| #648 | the test-gap backlog and `OPEN_QUESTIONS` archived; `DECISION_LOG` corrected in place |
| #649 | three-way split into `runtime/` (what it guarantees), `operations/` (how to run it) and `governance/` (how work is done); `platform/` and `architecture/` dissolved; `docs/README.md` index added |

`Runtime Docs Validation` was widened to check all seven live folders (`runtime`, `operations`,
`governance`, `upgrades`, `handoffs`, `design`, `tutorials`). `docs/archive/` stays deliberately
unchecked. `archive/README.md` records what was archived and why.

---

## 2026-08-13 — DOCS-STALE-1 closed; `status: complete` introduced

The seven documents whose `last_verified` predated this repository have all now been read
against source. Six were corrected in place; the seventh, `RUNTIME_DOCSET_BOUNDARY.md`, was a
**finished migration plan** and is now marked as one.

**New frontmatter value `status: complete`**, defined in `RUNTIME_DOCSET_GOVERNANCE.md`. It
covers a one-time plan whose work is done but whose rules may still hold — neither `current`
(the work is not ongoing) nor `outdated` (the reasoning is not wrong). The failure it prevents
is a reader treating a completed plan's task lists as a queue.

`RUNTIME_DOCSET_BOUNDARY.md` itself: all three sections verified done. The third,
*"Shared Or Split Later"*, resolved in a way the plan did not anticipate — rather than splitting
each shared monolith doc, the runtime grew its own companions under different names
(`DEPLOYMENT_PROFILES` + `PROFILE_SUPPORT_MATRIX` for `BOOT_PROFILES`; `ARCHITECTURE` +
`RUNTIME_MODULE_MAP` for `ARCHITECTURE_MAP`; the four `EXTENSION_*` docs for
`PLUGIN_REGISTRY_PATTERN`; `PUBLIC_API_CONTRACT` + `PUBLIC_RUNTIME_SURFACES` +
`ROUTE_OWNERSHIP_INVENTORY` for `API_CONTRACTS`). Intent satisfied, mechanism different.

Also corrected there: its Current Boundary Notes named *"the agent, memory, watcher, and
coordination surfaces"* as runtime-owned `/apps/*` routes. `agent_router` moved to the plugin
layer, and `watcher_router` is not an `/apps/*` route at all — it serves `/watcher/signals` from
`ROOT_ROUTERS`. `APP_ROUTERS` is exactly `memory_router` and `coordination_router`.

**The most-repeated error in the docset**, found in four separate documents during this sweep: a
router file left in `AINDY/routes/` but absent from `APP_ROUTERS` reads as runtime-owned until
you boot the runtime with no plugins.

---

## 2026-08-13 — correctness audit of all 80 runtime docs

Every file in `docs/runtime/` checked on three axes: does it matter, is it in the right folder,
is it correct. Frontmatter was already clean (80/80 complete, all `status: current`), so the
audit went after claims that resolve to something checkable.

**Repaired in place — 28 citations across 12 documents:**

- **8 phantom test files** in 6 docs, several with precise test counts. None has ever existed in
  either repo. Replaced with dated notes naming the removed claim; filed as
  `DOCS-COVERAGE-CLAIM-1`.
- **`MEMORY_ADDRESS_SPACE.md`** cited an Alembic migration (`g5h6i7j8k9l0_...`) for the MAS path
  columns. No such migration; `memory_nodes` is create_all-managed through the schema contract
  and deliberately absent from `env.py`'s `_RUNTIME_TABLES` allowlist. The four columns
  themselves were verified present and correct.
- **`EXTENSION_TRUST_MODEL.md`** — 5 links emitted as `/abs/path/C:/dev/aindy-runtime/...`,
  broken for every reader.
- **`SECURITY_MATRIX.md`** cited `AINDY/platform_layer/extension_trust_model.py`. That module
  does not exist — the *document* name `EXTENSION_TRUST_MODEL.md` had been written as if it were
  a module. The real one is `extension_policy.py`.
- **`UI_CONTRACT.md`** — both cited tests are real but carry a `_ui` suffix added later.
- **10 cross-repo references written as same-repo relative links** (`../apps/`,
  `../architecture/`) in `AGENT_RUNTIME.md` and `RUNTIME_DOCSET_BOUNDARY.md`. The targets exist —
  in `aindy-apps-monolith`. Now plain labelled paths, so the repo boundary is visible in the
  citation. This resolves residual 7 of the closed `DOCS-BUCKET-A-1`, which had recorded them as
  "unresolved by design".
- **`AGENT_RUNTIME.md`** pointed at `AINDY/runtime/RETRY_POLICY.md`; **`EXECUTION_INVARIANTS.md`**
  at `AINDY/docs/operations/DEPLOYMENT_PROFILES.md`. `docs/` is not inside the package.
- **`RUNTIME_BEHAVIOR.md`** pointed at `docs/deployment/DEPLOYMENT_MODEL.md` — absent from both
  repos. Repointed to `DEPLOYMENT_PROFILES.md`.

**Filed, not fixed:** `DOCS-STALE-1` — seven docs whose `last_verified` predates the repo's first
commit. Repairing citations does not certify prose; those need reading against source.

**Checked and cleared:** dead relative links now zero; cited symbols now zero. Bare module paths
in `RUNTIME_MODULE_MAP.md` and `UI_CONTRACT.md` (`platform/flows_router.py`) are
section-relative by design, not defects.

---

## 2026-05-29

- Introduced the runtime governance-layer docs for boundary, security posture, cross-repo compatibility, degraded-mode truth, stability interpretation, profile support, dependency criticality, release gates, test strategy, change impact, incident classification, decision logging, open questions, and docset governance.
- Added explicit docset precedence so newer narrower governing docs override broader older framing where they conflict.
- Began in-place reconciliation of older runtime docs to align current claims with the newer trusted-internal runtime posture.
