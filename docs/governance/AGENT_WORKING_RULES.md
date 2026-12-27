---
title: "Agent Working Rules"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Agent Working Rules

This document defines enforceable collaboration boundaries for AI agents operating in this repository. It is directive and governance-focused.

> **Re-verified 2026-12-26.** The rules are the owner's and are unchanged. Corrected, inline: the
> files and docs they point at.
> - **§1:** background work no longer lives in `AINDY/main.py`.
> - **§4:** the schema steps were missing the schema-contract protocol and the Alembic head
>   constant.
> - **§7:** it required updating two docs this repo does not have. It now names the ones that
>   exist here, and the decision and changelog protocols.
> - **`CODEX.md`:** it promised a section here on "how to behave at a boundary you cannot
>   resolve", which never existed. The owner then had it written: **§8a** (DEC-153).

> **How this is reached.** [`CLAUDE.md`](../../CLAUDE.md) is the authoritative
> agent-instruction surface and links here from its header; `CODEX.md` is a pointer to
> `CLAUDE.md`. That chain is load-bearing — until 2026-08-05 nothing referenced this file,
> so a document calling itself directive was in practice read by no one. If you restructure
> the agent-instruction docs, keep a path from `CLAUDE.md` to here.
>
> Division of labour: `CLAUDE.md` records what is *true* about the codebase (invariants,
> protocols, hazards). This file records what you are *permitted to do* to it.

> **Post-split note (2026-06-27):** Relocated into `aindy-runtime` from the
> pre-split monolith archive. File paths have been updated for the
> runtime/apps split: paths under `AINDY/...` are runtime-owned in this repo;
> paths under `apps/...` and `client/...` are app-owned and now live in the
> **aindy-apps-monolith** repo. `INVARIANTS.md` is now split — the runtime half
> is [`docs/governance/INVARIANTS.md`](./INVARIANTS.md) in this repo
> and the app-domain half lives in aindy-apps-monolith. `DATA_MODEL_MAP.md` is
> now relocated (runtime-scoped, Tier-2 surgery — `docs/runtime/DATA_MODEL_MAP.md`).
> Two governance docs referenced below were not part of this migration pass.
> Re-checked 2026-08-05: `SYSTEM_SPEC.md` exists in **neither** repo and its references
> are historical only; `GOVERNANCE_INDEX.md` does **not** exist here but does exist in
> aindy-apps-monolith at `docs/GOVERNANCE_INDEX.md`, so references to it mean that file.
> *(2026-12-26: §7 no longer points at either; it names this repo's equivalents.)* The rules themselves are repo-agnostic and remain normative.

## 1. Scope of Authority

### Allowed Without Approval
- Documentation updates limited to `/docs` that reflect current implementation.
- Small, localized code changes that fix clear defects without changing public API, schema, or runtime behavior.
- Test additions that validate existing behavior without altering runtime logic.

### Requires Explicit Human Approval
- Any change to API contracts in `AINDY/routes/` or `client/src/api.js` _(app-owned, aindy-apps-monolith)_.
- Any change to database schema, including ORM models in `AINDY/db/models/`.
- Any change to `AINDY/config.py` or `AINDY/db/database.py`.
- Any change to Memory Bridge logic (`AINDY/memory/memory_persistence.py`; `apps/bridge/routes/bridge_router.py` _(app-owned, aindy-apps-monolith)_).
- Any change to Genesis session or masterplan logic (`apps/masterplan/routes/genesis_router.py`, `apps/masterplan/services/masterplan_factory.py`, masterplan ORM model — all app-owned, aindy-apps-monolith).
- Any change to background tasks or concurrency behavior (`AINDY/platform_layer/scheduler_service.py` and `leadership.py`; the background threads in `kernel/event_bus.py`, `core/flow_continuation.py`, `core/agent_continuation.py`, `platform_layer/job_recovery.py`, `memory/ingest_queue.py`; `apps/tasks/services/task_service.py` _(app-owned, aindy-apps-monolith; renamed from `task_services.py`)_). *(Corrected 2026-12-26: this named `AINDY/main.py`, which is now ~95 lines of app assembly and starts nothing itself.)*

### Prohibited Without Exception
- Removing security checks or permission validation.
- Changing or deleting existing Alembic migration files.
- Introducing new frameworks or replacing core libraries without a written proposal and approval.

## 2. Refactoring Rules

### Refactoring Is Allowed Only If
- The refactor is small and localized, or
- A plan-first proposal has been approved for larger changes.

### Refactoring Must Preserve
- All invariants in `docs/governance/INVARIANTS.md` _(runtime half; app-domain invariants in aindy-apps-monolith)_.
- Public API contracts (FastAPI routes and request/response shapes).
- Migration compatibility for existing database state.

### Refactoring Must Not
- Change the database schema without a new Alembic migration.
- Alter cross-module boundaries (e.g., move responsibilities across `routes/`, `services/`, `db/`).
- Modify the runtime concurrency model (threads, async behavior, background loops).

### Large Refactors
- Require a proposal-first plan and explicit approval before any implementation.

## 3. Sensitive Files and Directories

The following are high-sensitivity areas and require explanation of impact and explicit confirmation before any modification:
- `AINDY/db/models/`
- `alembic/`
- `AINDY/config.py`
- `AINDY/db/database.py`
- Memory Bridge logic: `AINDY/memory/memory_persistence.py`; `apps/bridge/routes/bridge_router.py` _(app-owned)_
- Genesis session logic: `apps/masterplan/routes/genesis_router.py`, `apps/masterplan/services/masterplan_factory.py`, masterplan ORM model _(all app-owned)_

## 4. Database and Migration Safety Rules
- Never edit existing Alembic migration files after they have been applied.
- Schema changes must include:
- ORM model update.
- New Alembic revision (blank-DB safe; CLAUDE.md §Alembic conventions), with `RUNTIME_ALEMBIC_HEAD_REVISION` in `AINDY/db/alembic_head.py` bumped to match, and a new table added to `_RUNTIME_TABLES` in `alembic/env.py`. *(Added 2026-12-26.)* `memory_nodes` / `memory_links` are the exception: they are create_all-managed through the schema contract and have no migration.
- The schema-contract protocol for any edit under `AINDY/db/models/` or to `memory_persistence.py`, including no-DDL edits: bump `SCHEMA_CONTRACT_VERSION`, run `python scripts/check_schema_version.py`, update the two assertions in `tests/unit/test_runtime_schema_contract.py`. *(Added 2026-12-26; CLAUDE.md §Schema contract version protocol.)*
- Documentation update in `docs/runtime/DATA_MODEL_MAP.md` _(runtime-scoped; app-domain tables tracked in aindy-apps-monolith)_.
- Never remove constraints without explicit approval.

## 5. Concurrency and Session Rules
- Never share SQLAlchemy sessions across threads or requests.
- Never introduce global mutable state.
- Do not modify background loop behavior without approval.

## 6. Testing Requirements Before Merge
- New business logic requires tests.
- Changes that affect invariants require test coverage.
- Schema changes require migration validation instructions.
- Do not remove existing tests without approval.

## 7. Documentation Discipline
- Any architectural change must update:
- `docs/runtime/ARCHITECTURE.md` and `docs/runtime/RUNTIME_MODULE_MAP.md` (if structural). *(Corrected 2026-12-26: this named `docs/architecture/SYSTEM_SPEC.md`, which exists in neither repo.)*
- `docs/governance/INVARIANTS.md` (if enforcement changes) _(runtime half; app-domain invariants in aindy-apps-monolith)_.
- `docs/runtime/DATA_MODEL_MAP.md` (if schema changes) _(runtime-scoped; app-domain tables tracked in aindy-apps-monolith)_.
- Documentation must reflect actual implementation, not intended behavior.
- A doc made of measurements (counts, sizes, percentages) is generated by a script, not written by hand. `ARCHITECTURE_RISK.md` was archived when only 2 of its 7 numbers still held.
- A new live doc gets a row in `docs/README.md`, the index (nothing checks it yet: DOCS-INDEX-SYNC-1). A doc re-read against source gets a new `last_verified` in its frontmatter, and only then. *(Corrected 2026-12-26: this said to update `docs/GOVERNANCE_INDEX.md`, which is the app repo's file; this repo has none.)*
- A choice made in conversation is recorded as `DEC-NNN` in `docs/governance/DECISION_LOG.md` in the PR that acts on it. A change to behaviour, API, config, schema, or what a green check means gets a `changelog.d/` fragment. Never hand-edit `## Unreleased`. *(Added 2026-12-26; CLAUDE.md §Decisions + changelog protocols.)*

## 8. Proposal-First Rule

For any of the following, a proposal must be written and approved before implementation:
- Large refactors.
- Schema redesign.
- Runtime behavior changes.
- Cross-layer boundary changes.

The proposal must include:
- A structured change plan.
- Impact analysis on invariants in `docs/governance/INVARIANTS.md` _(runtime half; app-domain invariants in aindy-apps-monolith)_.
- Migration and API contract implications.

## 8a. At a Boundary You Cannot Resolve

*Added 2026-12-26 (DEC-153).* When an agent reaches a point it cannot settle from the request, the
code, these rules or `CLAUDE.md`, it **stops and says so**. It does not guess, widen its own
scope, or pick the convenient reading. That covers:
- a change that may need approval under §1 or §3, or a written proposal under §8, when it is unclear which;
- two sources that disagree (a doc and the code, two docs, the request and a rule);
- a finding that turns out to be outside the task (a defect, a security problem, a stale claim);
- something the agent wrote earlier that turns out to be wrong.

What it does instead:
- **Name the boundary** in a sentence or two: what it found, why it cannot settle it, and what
  each option would do. Give a recommendation when it has one.
- **Leave the disputed thing as it is.** Do the rest of the task, and do not act on the open
  point until the owner answers. A finding outside the task goes where it belongs (a
  `TECH_DEBT.md` entry, or a private advisory for a security problem), not into the current change.
- **Correct its own mistake openly**: say what was wrong, fix it in the next change, and mark the
  correction there. Never quietly rewrite it.
- **Record the answer** where it binds: a `DEC-NNN` for a decision, or the doc or rule it settles.

Why: a guess at a boundary turns into an unapproved change that looks approved, and a correction
nobody sees reads as if the original had been right.

## 9. Non-Goals

AI agents must not:
- Optimize prematurely.
- Replace libraries without clear justification and approval.
- Introduce new frameworks.
- Rewrite working subsystems.
