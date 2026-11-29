"""EffectRecord idempotency ledger — the reusable primitive for the Mediated Effect
Boundary program (MEB). See docs/design/MEDIATED_EFFECT_BOUNDARY_PROGRAM.md.

Write-ahead effect-record upsert giving side-effecting calls at-most-once semantics:
write a ``pending`` row keyed by a deterministic ``action_id``, execute, then finalize
``success``/``failed`` (caching the result for replay). Race-safe via the unique
constraint on ``action_id`` with stale-pending recovery.

Both effect-boundary chokepoints use this module: the agent tool path (``execute_tool``,
MEB-0) and the syscall dispatcher gate (which imports ``resolve_effect_record`` /
``complete_effect_record`` as ``_resolve_effect_record`` / ``_complete_effect_record``
since MEB-1a consolidated its duplicated private copies away).

MEB-3b adds optional tenant/session attribution: pass ``tenant_id`` / ``session_id`` to
``resolve_effect_record`` (or set them ambiently via ``set_effect_attribution``) to record
which tenant/session produced each effect. Attribution is stored on the row only — never
part of the ``action_id`` dedup hash.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import logging
import uuid
from datetime import timedelta
from typing import Any, Optional

from AINDY.kernel.clock import utcnow

logger = logging.getLogger(__name__)

# Abandoned ``pending`` rows older than this are reclaimable (mirrors the dispatcher).
STALE_PENDING_THRESHOLD_SECONDS = 900

# MEB-3b — ambient attribution for effect records. A write site that can't pass tenant/
# session explicitly (e.g. a syscall dispatched several frames below a multi-tenant MCP
# auth_hook) sets this contextvar; ``resolve_effect_record`` reads it as a per-field
# fallback. Contextvars propagate down the synchronous/async call tree within one
# execution context, so a value set in the MCP auth_hook is visible to the effect write
# inside the handler's ``dispatch_syscall``. Attribution/audit only — never part of the
# action_id dedup hash.
_effect_attribution: contextvars.ContextVar[tuple[Optional[str], Optional[str]]] = (
    contextvars.ContextVar("aindy_effect_attribution", default=(None, None))
)


def set_effect_attribution(
    *, tenant_id: Optional[str] = None, session_id: Optional[str] = None
) -> contextvars.Token:
    """Set the ambient (tenant_id, session_id) attribution for effect records written in
    this execution context. Returns the token so a caller can ``reset_effect_attribution``.
    Either field may be None to leave that field unattributed."""
    return _effect_attribution.set((tenant_id, session_id))


def reset_effect_attribution(token: contextvars.Token) -> None:
    """Restore the attribution contextvar to its prior value (pairs with the returned token)."""
    try:
        _effect_attribution.reset(token)
    except (ValueError, LookupError):
        # Token from a different context (e.g. reset on another thread) — best-effort.
        pass


def current_effect_attribution() -> tuple[Optional[str], Optional[str]]:
    """Return the ambient (tenant_id, session_id) attribution, or (None, None)."""
    return _effect_attribution.get()


# DUR-2 (durable execution) — per-run "at-most-once" signal. A continuation driver sets
# this while re-driving a crashed run so the effect-boundary chokepoints (memory / syscall /
# tool) dedup that run's effects WITHOUT each tool/syscall having to declare EXACTLY_ONCE —
# i.e. declaration-free at-most-once, scoped to the re-driven run. Like all contextvars it
# stays within one execution context: it reaches parent-side effects (deferred memory
# writes) and in-process dispatches, but NOT a nodus worker subprocess (that propagation is
# DUR-2b). See docs/design/DURABLE_EXECUTION_PROGRAM.md (DUR-2).
_durable_effects: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "aindy_durable_effects", default=False
)


@contextlib.contextmanager
def durable_effects_scope():
    """Mark the current execution context as at-most-once for all effects written in it.

    Effect-boundary chokepoints consulted via ``durable_effects_active()`` will dedup even
    when the individual tool/syscall is AT_LEAST_ONCE and its per-effect master flag is off.
    """
    token = _durable_effects.set(True)
    try:
        yield
    finally:
        _durable_effects.reset(token)


def durable_effects_active() -> bool:
    """True inside a ``durable_effects_scope()`` — the run wants declaration-free at-most-once."""
    return _durable_effects.get()


# UNDO-COMPENSATORS-1 / DEC-108 — the run an effect belongs to. `undo_run_effects` selects on
# `EffectRecord.execution_id`, and an agent tool's inner syscall dispatches under a freshly minted
# unit, so its scope cannot name the run. `execute_tool` always knows its `run_id`, including inside
# a Nodus worker subprocess, where the LLM attribution span is absent. Attribution only, like the
# tenant and session above: never part of the action_id dedup hash.
_UNLINKED = object()
_effect_run: contextvars.ContextVar[Any] = contextvars.ContextVar("aindy_effect_run", default=None)


@contextlib.contextmanager
def effect_run_scope(run_id: Any):
    """Attribute effects written in this context to ``run_id``. A no-op when there is no run."""
    if not run_id:
        yield
        return
    token = _effect_run.set(str(run_id))
    try:
        yield
    finally:
        _effect_run.reset(token)


@contextlib.contextmanager
def unlinked_effect_scope():
    """Leave effects written in this context unlinked from any execution unit.

    For a wrapper's own ledger row when the effect it wraps records itself: linking both would
    show undo one effect twice, once as reversible and once as irreversible.
    """
    token = _effect_run.set(_UNLINKED)
    try:
        yield
    finally:
        _effect_run.reset(token)


def _linked_execution_id(db, execution_ref: Optional[str]) -> Optional[uuid.UUID]:
    """The ``execution_units.id`` an effect belongs to, or ``None``. Never raises.

    The ambient run wins, then the LLM attribution span, then the caller's scope. A scope may be
    the unit's own id or a run id, so one query matches either. Only a row that exists is returned,
    so the foreign key cannot fail, and a text or UUID comparison cannot poison the transaction.
    """
    ambient = _effect_run.get()
    if ambient is _UNLINKED:
        return None
    try:
        from sqlalchemy import or_

        from AINDY.db.models.execution_unit import ExecutionUnit
        from AINDY.kernel.cancellation import current_run_id

        ref = ambient or current_run_id() or execution_ref
        if not ref:
            return None
        ref = str(ref)
        matches = [
            (ExecutionUnit.source_type.in_(("agent_run", "flow_run")))
            & (ExecutionUnit.source_id == ref)
        ]
        try:
            matches.append(ExecutionUnit.id == uuid.UUID(ref))
        except ValueError:
            pass
        row = (
            db.query(ExecutionUnit.id)
            .filter(or_(*matches))
            .order_by(ExecutionUnit.created_at.desc())
            .first()
        )
        linked = row[0] if row else None
        return linked if isinstance(linked, uuid.UUID) else None
    except Exception as exc:
        logger.warning("[effect_ledger] could not link effect to its execution unit: %s", exc)
        return None


def _count_gate(outcome: str) -> None:
    """Record a gate resolution (IDEM-11).

    ★ Best-effort and import-local on purpose. A metrics failure must never change whether an
    effect executes — the ledger is the correctness path and the counter is observability, and
    inverting that would let a Prometheus problem become a duplicate side effect.
    """
    try:
        from AINDY.platform_layer.metrics import effect_gate_outcomes_total

        effect_gate_outcomes_total.labels(outcome=outcome).inc()
    except Exception:  # pragma: no cover - observability must never break the effect path
        pass


def count_gate_outcome(outcome: str) -> None:
    """Public alias of the gate counter, for callers outside this module (IDEM-13's tool path).

    Observability must never break the effect path, so this cannot raise.
    """
    _count_gate(outcome)


# FR-27 — strict at-most-once under contention. The gate below degrades every concurrent
# duplicate (measured N−1 of N, pinned at N with a slow handler) because a *pending* row
# protects nothing until it is *success*. An advisory lock keyed on the action_id, held across
# reserve→handler→complete, makes a loser BLOCK until the winner finishes and then replay.
#
# ★ The lock lives on a DEDICATED connection, never ``_gate_db`` (which commits between reserve
# and complete — a transaction-scoped lock would release on that commit) and never the handler's
# session (#157). Session-scoped ``pg_advisory_lock`` with an EXPLICIT unlock (the §4.1 decision,
# 2026-09-12): the connection is closed on release, which also drops the lock, so a missed
# release cannot outlive the pool connection. Opt-in, PostgreSQL-only; everywhere else the gate
# behaves exactly as before (degrade under contention).
#
# ★ IDEM-15 (DEC-140): a WAITER holds no connection between attempts. It checks a connection out
# for one ``pg_try_advisory_lock``, and gives it back before it sleeps; only the caller that gets
# the lock keeps one. Holding it across the whole wait (the original shape) made every waiting
# duplicate cost a pool connection for up to the wait ceiling: past ~30 concurrent callers on the
# syscall path (~16-25 on the tool path, which also holds the caller's session) the pool ran out,
# a loser could not even ASK for the lock, and the call ran anyway -- measured 2026-11-29 on a real
# consumer (32 callers -> 14 handler runs for 8 keys) -- while every other request on the process
# waited behind the starved pool. The poll backs off, so many waiters do not hammer the pool.
_STRICT_LOCK_POLL_SECONDS = 0.02
_STRICT_LOCK_POLL_MAX_SECONDS = 0.25
_STRICT_LOCK_POLL_BACKOFF = 1.5


def _lock_key(action_id: str) -> int:
    """A stable signed 64-bit key for pg_advisory_lock from the action_id."""
    return int.from_bytes(hashlib.sha256(action_id.encode()).digest()[:8], "big", signed=True)


class EffectLock:
    """A held session-scoped advisory lock on a dedicated connection. ``release()`` is idempotent
    and always closes the connection (which itself drops the lock, so release cannot leak it)."""

    def __init__(self, conn, key: int) -> None:
        self._conn = conn
        self._key = key
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        from sqlalchemy import text

        try:
            self._conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": self._key})
        except Exception:  # pragma: no cover - defensive; the close below still drops the lock
            logger.warning("[effect_ledger] advisory unlock failed for key=%s", self._key)
        finally:
            try:
                self._conn.close()
            except Exception:  # pragma: no cover
                pass


def acquire_effect_lock(db, action_id: str, *, wait_seconds: float = 300.0):
    """Acquire the strict-mode advisory lock for ``action_id``.

    Returns ``(state, lock)`` where state is ``"acquired"`` (hold ``lock``, release it at the end),
    ``"timeout"`` (waited ``wait_seconds``, gave up — caller proceeds and is counted
    ``degraded_lock_timeout``), or ``"unsupported"`` (non-PostgreSQL — caller proceeds as today).

    The lock is taken on a fresh connection from the same engine, in AUTOCOMMIT, so it is
    independent of both ``_gate_db`` and the request's session.

    ★ IDEM-15 (DEC-140): each attempt checks a connection out and, if the lock is not granted,
    returns it BEFORE sleeping. Only the caller that gets the lock holds a connection, so lock
    connections scale with the effects in flight, not with the duplicates waiting on them.
    A failure to check one out (a pool already exhausted elsewhere) raises, as before; callers
    count it ``degraded_gate_error``.
    """
    import time

    from sqlalchemy import text

    bind = db.get_bind()
    engine = getattr(bind, "engine", bind)
    if engine.dialect.name != "postgresql":
        return "unsupported", None

    key = _lock_key(action_id)
    deadline = time.monotonic() + max(0.0, wait_seconds)
    pause = _STRICT_LOCK_POLL_SECONDS
    while True:
        conn = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        try:
            got = conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}).scalar()
        except Exception:
            try:
                conn.close()
            except Exception:  # pragma: no cover
                pass
            raise
        if got:
            return "acquired", EffectLock(conn, key)
        # Not ours yet: give the connection back BEFORE waiting (the IDEM-15 fix).
        conn.close()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "timeout", None
        time.sleep(min(pause, remaining))
        pause = min(pause * _STRICT_LOCK_POLL_BACKOFF, _STRICT_LOCK_POLL_MAX_SECONDS)


#: DEC-089 — the second slot of `(False, DEGRADED)`: a live concurrent call holds this effect's
#: slot and the gate let this call through AT_LEAST_ONCE. An `AT_MOST_ONCE` caller refuses on it.
DEGRADED = object()


class EffectTenantMismatch(Exception):
    """An existing slot was recorded for another tenant (DEC-118).

    The action id hashes the action, input and scope, never the tenant, and every scope that
    reaches the ledger is owner-bound. So this is a scoping bug somewhere upstream. Every caller
    already treats a ledger exception as "run without the gate", or refuses under
    `AT_MOST_ONCE`, and none of them completes the other tenant's row afterwards.
    """


def _tenants_differ(recorded, caller) -> bool:
    """Both known and different. A row written before attribution existed has no tenant, and
    refusing it would break replay for its own owner."""
    if not recorded or not caller:
        return False
    return str(recorded).strip().lower() != str(caller).strip().lower()


def _resolve_existing_row(db, record, action_id, eff_tenant, eff_session, execution_ref=None):
    """Decide what to do about an EffectRecord row that already exists.

    ★ Extracted 2026-08-22 because this decision existed in only ONE of the two places that
    reach it, and the missing copy was a silent third path to ``AT_LEAST_ONCE``.

    A caller finds an existing row by one of two routes, and *which* route is decided purely
    by whether its ``SELECT`` lands before or after the winner's ``COMMIT``:

    * lost the ``INSERT`` race  -> ``IntegrityError`` -> re-query -> this decision (counted)
    * read the committed row    -> the opening ``SELECT`` already returned it (was UNCOUNTED)

    Both are the same situation and must produce the same outcome and the same counter. They
    did not: the second fell through to a bare ``return False, None``, so the handler ran a
    second time and **no gate counter moved at all** — invisible to
    ``aindy_effect_gate_outcomes_total``, which is the only signal an operator gets that
    ``EXACTLY_ONCE`` did not hold. It also skipped the reclaim, so a ``failed`` row was
    re-executed without being re-attributed or having its staleness clock reset.

    Found by ``test_the_gate_degrades_to_at_least_once_under_contention`` firing the exact
    message it was written to fire: *"look for a THIRD path to AT_LEAST_ONCE that nothing
    counts."*
    """
    # DEC-118 — before any outcome, including the reclaim below, which re-attributes the row.
    if _tenants_differ(record.tenant_id, eff_tenant):
        _count_gate("tenant_mismatch")
        logger.warning(
            "[EffectLedger] slot %s belongs to another tenant; refused (DEC-118)", action_id
        )
        raise EffectTenantMismatch(action_id)

    if record.status == "success":
        _count_gate("replayed")
        return True, record.result_payload

    # EFFECT-OUTCOME-UNKNOWN-1 (DEC-085, DEC-086). A `partial` or `unknown` effect is HELD: the
    # recorded outcome comes back and the handler does not run. Reclaiming it (the fall-through
    # below) re-ran an effect that may have landed (`unknown`) or did land in part (`partial`):
    # the duplicate those statuses exist to prevent.
    from AINDY.kernel.syscall_outcome import HELD_LEDGER_STATUSES, held_outcome_from_record

    if record.status in HELD_LEDGER_STATUSES:
        _count_gate(f"{record.status}_held")
        return True, held_outcome_from_record(record.status, record.result_payload)

    stale_cutoff = utcnow() - timedelta(seconds=STALE_PENDING_THRESHOLD_SECONDS)
    if record.status == "pending" and record.created_at >= stale_cutoff:
        # A live concurrent call holds the slot; degrade to AT_LEAST_ONCE for this
        # invocation (strict at-most-once under concurrency needs advisory locking —
        # see IDEMPOTENCY_CONTRACT.md).
        _count_gate("degraded")
        logger.warning(
            "[effect_ledger] concurrent pending EffectRecord for action_id=%s;"
            " degrading to AT_LEAST_ONCE for this call",
            action_id,
        )
        # DEC-089 — `DEGRADED` (not None) so an AT_MOST_ONCE caller can REFUSE instead of running.
        # Callers that ignore the second slot when the first is False are unaffected.
        return False, DEGRADED

    # Stale pending (abandoned) or prior failure: reclaim the slot in-place and
    # re-attribute it to the writer that is reclaiming it (MEB-3b).
    record.status = "pending"
    record.completed_at = None
    record.created_at = utcnow()
    record.tenant_id = eff_tenant
    record.session_id = eff_session
    if record.execution_id is None:
        # DEC-108 — a row written before the link existed gains it when its effect re-runs.
        record.execution_id = _linked_execution_id(db, execution_ref)
    db.commit()
    _count_gate("reclaimed")
    return False, None


def resolve_effect_record(
    db,
    action_id: str,
    action_type: str,
    payload: dict,
    *,
    tenant_id: Optional[str] = None,
    session_id: Optional[str] = None,
    execution_ref: Optional[str] = None,
) -> tuple[bool, Any]:
    """Claim or replay an effect slot. Returns ``(already_succeeded, cached_result)``.

    ``execution_ref`` is the caller's scope (an execution unit id or a run id), used to link the
    row to its execution unit when no ambient run names one (DEC-108). It is never hashed.

    ``(True, cached)`` — this ``action_id`` already completed successfully; the caller
    must NOT re-execute and should return ``cached``.
    ``(False, None)`` — the slot is claimed ``pending`` (or degraded to AT_LEAST_ONCE
    under a live concurrent call); the caller executes, then calls
    ``complete_effect_record``.
    """
    from AINDY.db.models.effect_record import EffectRecord
    from sqlalchemy.exc import IntegrityError

    # MEB-3b — resolve attribution: explicit kwargs win per-field; else the ambient
    # contextvar. Recorded on the row only; never folded into action_id/input_hash.
    _ctx_tenant, _ctx_session = current_effect_attribution()
    eff_tenant = tenant_id if tenant_id is not None else _ctx_tenant
    eff_session = session_id if session_id is not None else _ctx_session

    record = db.query(EffectRecord).filter(EffectRecord.action_id == action_id).first()
    if record is not None:
        # ★ Every existing-row outcome goes through the shared decision — including the
        # non-success ones, which used to fall through to `return False, None` uncounted.
        return _resolve_existing_row(db, record, action_id, eff_tenant, eff_session, execution_ref)
    if record is None:
        payload_bytes = json.dumps(
            dict(payload or {}), sort_keys=True, separators=(",", ":")
        ).encode()
        input_hash = hashlib.sha256(payload_bytes).hexdigest()
        execution_id = _linked_execution_id(db, execution_ref)
        try:
            db.add(
                EffectRecord(
                    action_id=action_id,
                    action_type=action_type,
                    input_hash=input_hash,
                    execution_id=execution_id,
                    status="pending",
                    tenant_id=eff_tenant,
                    session_id=eff_session,
                )
            )
            db.commit()
            _count_gate("reserved")
        except IntegrityError as exc:
            # Only the action_id unique-constraint race is recoverable; anything else
            # (FK, check) must propagate.
            _err = str(exc) + str(getattr(exc, "orig", ""))
            if "uq_effect_records_action_id" not in _err:
                raise
            db.rollback()
            record = (
                db.query(EffectRecord).filter(EffectRecord.action_id == action_id).first()
            )
            if record is None:
                raise
            return _resolve_existing_row(db, record, action_id, eff_tenant, eff_session, execution_ref)
    return False, None


def complete_effect_record(db, action_id: str, status: str, result_payload) -> None:
    """Finalize an effect slot, caching a dict result for replay.

    ``status`` must be one of :data:`TERMINAL_EFFECT_STATUSES` — ``success``, ``failed``,
    ``partial`` (`EFFECT-PARTIAL-1`) or ``unknown`` (`EFFECT-OUTCOME-UNKNOWN-1`).

    ★ Validated rather than documented. The column is a plain ``String(32)`` with no CHECK and
    this function accepted any ``str``, so the "vocabulary" was a docstring and a habit: a typo
    wrote a status nothing would ever query for, and the TTL job — which reaps by
    ``status != "pending"`` — would have quietly treated it as terminal. A vocabulary that
    cannot refuse a value is not one.

    ★ ``pending`` is refused here specifically. It is the *initial* state, and moving a row back
    to it would make the row invisible to TTL cleanup and start the stale-handler warning
    against a completed effect.
    """
    from AINDY.db.models.effect_record import (
        EFFECT_STATUS_PENDING,
        TERMINAL_EFFECT_STATUSES,
        EffectRecord,
    )

    if status not in TERMINAL_EFFECT_STATUSES:
        raise ValueError(
            f"cannot complete effect {action_id!r} with status {status!r}. A completed effect "
            f"must be one of {sorted(TERMINAL_EFFECT_STATUSES)}"
            + (
                f" — {EFFECT_STATUS_PENDING!r} is the initial state, and returning a row to it "
                f"hides it from TTL cleanup and reads as a stuck handler."
                if status == EFFECT_STATUS_PENDING
                else "."
            )
        )

    record = db.query(EffectRecord).filter(EffectRecord.action_id == action_id).first()
    if record is not None:
        record.status = status
        record.result_payload = result_payload if isinstance(result_payload, dict) else None
        record.completed_at = utcnow()
        db.commit()


# ── EFFECT-OUTCOME-UNKNOWN-1 phase 4: reconciliation ─────────────────────────────────────────


class EffectNotFound(LookupError):
    """No effect record has this action_id."""


class EffectNotReconcilable(ValueError):
    """The effect is not `unknown`, so there is nothing to reconcile."""


#: What an operator may resolve an `unknown` effect to. `success` means "it landed": later calls
#: replay it. `failed` means "it did not land": the slot is freed and a retry may run it.
RECONCILE_STATUSES = frozenset({"success", "failed"})


def count_unknown_effects(db) -> int:
    from AINDY.db.models.effect_record import EffectRecord
    from sqlalchemy import func

    return int(db.query(func.count(EffectRecord.id)).filter(EffectRecord.status == "unknown").scalar() or 0)


def list_unknown_effects(db, *, limit: int = 100) -> list[dict]:
    """Unresolved `unknown` effects, oldest first, with their recorded detail (DEC-087 keeps
    them out of TTL cleanup, so this list is the operator's worklist)."""
    from AINDY.db.models.effect_record import EffectRecord
    from AINDY.kernel.syscall_outcome import held_outcome_from_record

    rows = (
        db.query(EffectRecord)
        .filter(EffectRecord.status == "unknown")
        .order_by(EffectRecord.completed_at.asc(), EffectRecord.created_at.asc())
        .limit(max(1, min(int(limit), 500)))
        .all()
    )
    out = []
    for r in rows:
        held = held_outcome_from_record(r.status, r.result_payload)
        outcome = held.outcome or {}
        out.append({
            "action_id": r.action_id,
            "action_type": r.action_type,
            "tenant_id": r.tenant_id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "detail": outcome.get("detail"),
            "units": outcome.get("units") or [],
        })
    return out


def reconcile_effect_record(db, action_id: str, status: str, *, commit: bool = True) -> dict:
    """Resolve an `unknown` effect to `success` or `failed` (EFFECT-OUTCOME-UNKNOWN-1 phase 4).

    Refused for any row that is not `unknown`: a `success` is already settled, a `failed` is
    already retryable, a `pending` is live, and a `partial` names its units and is not this
    question. On `success` the held wrapper is replaced by the recorded data, so a later replay
    returns that data like any other success. ``commit=False`` lets a route put the audit event in
    the same transaction (EVENT-OUTBOX-1).
    """
    from AINDY.db.models.effect_record import EffectRecord
    from AINDY.kernel.syscall_outcome import held_outcome_from_record

    if status not in RECONCILE_STATUSES:
        raise ValueError(f"an unknown effect resolves to one of {sorted(RECONCILE_STATUSES)}, not {status!r}")
    record = db.query(EffectRecord).filter(EffectRecord.action_id == action_id).first()
    if record is None:
        raise EffectNotFound(action_id)
    if record.status != "unknown":
        raise EffectNotReconcilable(f"effect {action_id!r} is {record.status!r}, not 'unknown'")
    held = held_outcome_from_record(record.status, record.result_payload)
    previous_detail = (held.outcome or {}).get("detail")
    record.status = status
    record.result_payload = held.data if status == "success" else None
    record.completed_at = utcnow()
    if commit:
        db.commit()
    return {
        "action_id": record.action_id,
        "action_type": record.action_type,
        "status": status,
        "previous_status": "unknown",
        "previous_detail": previous_detail,
    }

