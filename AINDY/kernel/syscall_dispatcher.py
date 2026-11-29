"""
SyscallDispatcher â€" single entry point for all A.I.N.D.Y. system calls.

All sys.v{N}.{domain}.{action} calls route through dispatch(). The dispatcher:

  1. Parses version and action from the syscall name.
  2. Validates the syscall name exists in the registry.
  3. Enforces the required capability against the caller's SyscallContext.
  4. Checks caller identity: a non-empty user_id, a payload user_id that matches it, and
     extension-call tenant metadata. Row-level ownership is the handler's job.
  5. Checks the resource quota.
  6. Validates the payload against the entry's input_schema (required fields and top-level
     types only; see kernel/syscall_versioning.py::validate_payload).
  7. Sets a deprecation warning if the syscall is marked deprecated.
  8. Runs the idempotency gate when it engages (may replay or refuse without running the handler).
  9. Refuses if the current run has already ended.
 10. Executes the registered handler.
 11. Validates output against output_schema: an error envelope for a stable syscall, a logged
     warning for an experimental one.
 12. Records usage and emits a SYSCALL_EXECUTED SystemEvent (both non-fatal).
 13. Wraps the result in the standard response envelope.

docs/runtime/SYSCALL_SYSTEM.md is the full contract.

Standard response envelope
--------------------------
All calls return::

    {
        "status":            "success" | "partial" | "unknown" | "error",
        "data":              dict,      # handler output on success, {} on error
        "outcome":           dict|None, # per-unit detail when status is partial/unknown
        "trace_id":          str,
        "execution_unit_id": str,
        "syscall":           str,       # fully-qualified syscall name
        "version":           str,       # parsed ABI version (e.g. "v1")
        "duration_ms":       int,
        "error":             str | None,
        "warning":           str | None, # set when syscall is deprecated
        "failure_class":     str,       # on error and unknown envelopes only
    }

``status`` gained ``partial`` and ``unknown`` in `EFFECT-PARTIAL-1`. **A consumer must treat
any unrecognised status as *not success* and reconcile** — a batched effect that half-applied is
neither of the two original values, and forcing it into one is either a lie or a waste. A handler
opts in via `AINDY.kernel.syscall_outcome`; see that module for why widening the set was safe to
land.

The dispatcher never raises for transient or expected errors — every such path
returns the envelope. The one exception is SyscallContractViolation, which is
raised when a handler returns a non-dict value while the idempotency gate is engaged
for the call (with no gate engaged, the same mistake is a `fatal` error envelope). This is a
programming error and callers must not catch it silently.

Usage
-----
    from AINDY.kernel.syscall_dispatcher import get_dispatcher, SyscallContext

    ctx = SyscallContext(
        execution_unit_id="run-123",
        user_id="user-456",
        capabilities=["memory.read", "event.emit"],
        trace_id="run-123",
    )
    result = get_dispatcher().dispatch("sys.v1.memory.read", {"query": "auth"}, ctx)
    assert result["status"] == "success"
    nodes = result["data"]["nodes"]
    version = result["version"]   # "v1"
"""
from __future__ import annotations

import contextlib as _contextlib
import json as _json
import logging
import os
import time
import uuid as _uuid
from contextvars import ContextVar

# MEB-1a — the EffectRecord idempotency primitive is shared with the agent tool path
# (MEB-0) in kernel/effect_ledger.py. The dispatcher gate uses it via these aliases;
# the previously-duplicated private copies were removed here. See
# docs/design/MEDIATED_EFFECT_BOUNDARY_PROGRAM.md.
from AINDY.kernel.cancellation import current_run_id as _current_run_id_for_cancel
from AINDY.kernel.cancellation import note_authority_ended as _note_authority_ended
from AINDY.kernel.cancellation import note_effect_refused as _note_effect_refused
from AINDY.kernel.cancellation import run_terminal_status as _run_terminal_status
from AINDY.kernel.effect_ledger import (
    STALE_PENDING_THRESHOLD_SECONDS,
    complete_effect_record as _complete_effect_record,
    durable_effects_active as _durable_effects_active,
    resolve_effect_record as _resolve_effect_record,
)
from typing import Any, Optional

from AINDY.config import settings
from AINDY.kernel.circuit_breaker import CircuitOpenError
# Re-export SyscallContext so callers only need one import.
from AINDY.kernel.syscall_registry import (  # noqa: F401
    DEFAULT_NODUS_CAPABILITIES,
    SYSCALL_REGISTRY,
    SyscallContext,
    SyscallEntry,
    register_syscall,
)
from AINDY.kernel.syscall_versioning import (
    parse_syscall_name,
    validate_input,
    validate_output,
    resolve_version,
    SYSCALL_VERSION_FALLBACK,
)
from AINDY.platform_layer.otel import get_tracer, span_context_from_trace_id

try:
    from opentelemetry import trace
    from opentelemetry.trace import NonRecordingSpan, Status, StatusCode, set_span_in_context

    _OTEL_AVAILABLE = True
except ImportError:
    trace = None
    NonRecordingSpan = None
    Status = None
    StatusCode = None
    set_span_in_context = None
    _OTEL_AVAILABLE = False

__all__ = [
    "SyscallDispatcher",
    "SyscallContractViolation",
    "STALE_PENDING_THRESHOLD_SECONDS",
    "SyscallContext",
    "DEFAULT_NODUS_CAPABILITIES",
    "register_syscall",
    "get_dispatcher",
    "dispatch_syscall",
    "make_syscall_ctx_from_flow",
    "make_syscall_ctx_from_tool",
    "child_context",
]

# â"€â"€ Trace propagation ContextVars â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
# These carry the root trace_id and execution_unit_id across nested dispatch()
# calls within the same thread or asyncio task.  The root dispatch() sets them
# and always resets them in a finally block â€" nested calls inherit them without
# writing a new token.
_TRACE_ID_CTX: ContextVar[str] = ContextVar("syscall_trace_id", default="")
_EU_ID_CTX: ContextVar[str] = ContextVar("syscall_eu_id", default="")
#: SYSMAX-4 (DEC-096) — the bound unit counts syscalls only, not their wall time. Set by a
#: run-scoped binding: a run's syscall time summed against the 300 s cap would refuse a long
#: LLM-heavy run mid-way, which per-dispatch accounting never did.
_SYSCALLS_ONLY_CTX: ContextVar[bool] = ContextVar("syscall_unit_syscalls_only", default=False)


from AINDY.kernel.effect_ledger import DEGRADED as _DEGRADED
from AINDY.kernel.syscall_registry import AT_MOST_ONCE, GATED_GUARANTEES
from AINDY.kernel.syscall_outcome import (
    ENVELOPE_STATUS_ERROR,
    ENVELOPE_STATUS_SUCCESS,
    ENVELOPE_STATUS_UNKNOWN,
    resolve_outcome,
    EffectOutcomeUnknown,
    HeldOutcome,
    HELD_LEDGER_STATUSES,
    held_record_payload,
    OUTCOME_KEY,
)


def _count_contract_shortfall(guarantee: str, seam: str) -> None:
    """DEC-089 — an effect ended `unknown` under a guarantee that promised completion."""
    try:
        from AINDY.platform_layer.metrics import effect_contract_shortfall_total

        effect_contract_shortfall_total.labels(guarantee=guarantee, seam=seam).inc()
    except Exception:  # noqa: BLE001
        pass


def _count_outcome(name: str, status: str) -> None:
    """Record the envelope status this dispatch resolved to. Never fatal."""
    try:
        from AINDY.platform_layer.metrics import syscall_outcome_total

        syscall_outcome_total.labels(syscall=name, status=status).inc()
    except Exception:  # pragma: no cover - metrics optional
        logger.debug("[SyscallDispatcher] outcome metric skipped", exc_info=True)


def _count_outcome_refused(name: str, reason: str) -> None:
    """Record a malformed outcome claim. ★ A handler bug, not a workload property."""
    try:
        from AINDY.platform_layer.metrics import syscall_outcome_refused_total

        syscall_outcome_refused_total.labels(syscall=name, reason=reason).inc()
    except Exception:  # pragma: no cover - metrics optional
        logger.debug("[SyscallDispatcher] refusal metric skipped", exc_info=True)


# QUOTA-ACCRUAL-ORPHAN-1 — metadata key set by the context builders when THEY minted the
# execution unit id rather than the caller naming one. The dispatcher cannot tell a caller's
# run id from a helper's uuid4() by looking at the string, and the distinction is what
# decides who reaps the unit: a named unit belongs to whoever named it; a minted one belongs
# to the dispatch that carried it and dies with it.
_EU_MINTED_KEY = "_eu_minted"


@_contextlib.contextmanager
def bind_execution_unit(eu_id: str, trace_id: str | None = None, *, syscalls_only: bool = False):
    """Make every dispatch inside the block NESTED under `eu_id` — accrue on it, be checked
    against its ceilings — without touching what the caller's own context names.

    The bridge the pipeline builds per request and `worker_loop` builds per job, as one
    reusable form (EXEC-ENV-BIND-1 phase 4: the guest `sys()` seam and the agent execution span
    use it when `AINDY_RUN_SCOPED_QUOTA` is on). ★ Accounting only: the idempotency gate keys on
    the id the CALLER's context arrived with (`_orig_eu_id`), which this does not change. Both
    ids are set — a trace with no unit would make nested dispatches inherit `""` as their unit.
    Token-holding; nothing outlives the block.

    ``syscalls_only`` (SYSMAX-4, DEC-096): nested dispatches add to the unit's syscall count but
    not its wall time. The run-scoped bindings pass it; the wall-time cap stays per dispatch.
    """
    eid = str(eu_id or "")
    if not eid:
        yield
        return
    tok_trace = _TRACE_ID_CTX.set(str(trace_id or eid))
    tok_eu = _EU_ID_CTX.set(eid)
    tok_only = _SYSCALLS_ONLY_CTX.set(bool(syscalls_only))
    try:
        yield
    finally:
        _SYSCALLS_ONLY_CTX.reset(tok_only)
        _EU_ID_CTX.reset(tok_eu)
        _TRACE_ID_CTX.reset(tok_trace)


def _count_unowned_unit(name: str) -> None:
    """Record a root dispatch that had to mint its own execution unit. Never fatal."""
    try:
        from AINDY.platform_layer.metrics import syscall_unowned_unit_total

        syscall_unowned_unit_total.labels(syscall=name).inc()
    except Exception:  # pragma: no cover - metrics optional
        logger.debug("[SyscallDispatcher] unowned-unit metric skipped", exc_info=True)


def _is_uuid(value: Any) -> bool:
    """True when ``value`` is a bare UUID (str or uuid.UUID)."""
    if isinstance(value, _uuid.UUID):
        return True
    if not isinstance(value, str):
        return False
    try:
        _uuid.UUID(value)
        return True
    except (ValueError, AttributeError, TypeError):
        return False


def _count_gate_outcome(outcome: str) -> None:
    """Record a gate outcome from the dispatcher side (see effect_ledger._count_gate).

    Best-effort and import-local, for the same reason the ledger's twin is: the gate is the
    correctness path and the counter is observability. A metrics failure must never change
    whether an effect executes.
    """
    try:
        from AINDY.platform_layer.metrics import effect_gate_outcomes_total

        effect_gate_outcomes_total.labels(outcome=outcome).inc()
    except Exception:  # pragma: no cover - observability must never break the effect path
        pass


PAYLOAD_IDENTITY_DISPATCH_ENV = "AINDY_PAYLOAD_IDENTITY_DISPATCH"


def _payload_identity_mode() -> str:
    """DEC-103 — ``refuse`` (default) or ``observe``.

    Only ``observe`` turns refusal off: it restores the DEC-100 count-only behaviour for an
    operator whose in-process code hits a path the soak windows never exercised. Any other value,
    including a typo, refuses.
    """
    raw = os.getenv(PAYLOAD_IDENTITY_DISPATCH_ENV, "").strip().lower()
    return "observe" if raw == "observe" else "refuse"


def _check_payload_identity(name: str, payload: Any, context: SyscallContext) -> Optional[str]:
    """FR-53 / DEC-103 — refuse a payload ``user_id`` that differs from the caller.

    The transports with an outside writer already refuse before dispatch (DEC-099,
    ``kernel.payload_identity.bind_payload_user_id``), so a mismatch seen here comes from
    in-process code. DEC-100 counted it first; ``aindy_payload_identity_mismatch_total`` read 0
    over 2,289 app dispatches in two windows (``PAYLOAD-IDENTITY-DISPATCH-1``), so the dispatcher
    now refuses too. ``AINDY_PAYLOAD_IDENTITY_DISPATCH=observe`` restores count-only.

    Returns the refusal message, or ``None`` to proceed. The counter and the warning fire in
    both modes and are best-effort: a metrics failure never changes the decision. A comparison
    that raises refuses (fails closed) in ``refuse`` mode.
    """
    mode = _payload_identity_mode()
    try:
        from AINDY.kernel.payload_identity import (
            forwarded_user_id_mismatch,
            payload_user_id_mismatch,
        )

        mismatch = payload_user_id_mismatch(payload, context.user_id) or forwarded_user_id_mismatch(
            name, payload, context.user_id
        )
    except Exception as exc:
        if mode == "observe":
            return None
        logger.warning(
            "[SyscallDispatcher] payload user_id for %r could not be compared; refused: %s",
            name, exc,
        )
        return (
            f"TENANT_VIOLATION: payload user_id for {name!r} could not be checked against the "
            f"authenticated caller"
        )
    if not mismatch:
        return None
    logger.warning(
        "[SyscallDispatcher] payload user_id differs from the caller for %r (%s — "
        "PAYLOAD-IDENTITY-DISPATCH-1)",
        name,
        "observed, not refused" if mode == "observe" else "refused",
    )
    try:
        from AINDY.platform_layer.metrics import payload_identity_mismatch_total

        payload_identity_mismatch_total.labels(syscall=name).inc()
    except Exception:  # pragma: no cover - observability must never change the decision
        pass
    if mode == "observe":
        return None
    return (
        f"TENANT_VIOLATION: payload user_id for {name!r} does not match the authenticated "
        f"caller; a payload may not choose the user it acts on"
    )


def _gate_scope_engaged(value: Any) -> bool:
    """True when a run scope should engage the idempotency gate: a bare UUID, or a
    prefixed run id whose tail (after the last ``_`` or ``:``) is a UUID — e.g.
    ``run_<uuid>`` or ``flow:<uuid>``.

    Historically the gate only fired for a bare UUID because it bound the scope to a
    UUID primary-key column and PostgreSQL aborts the transaction on a bad cast (#157).
    MEB-1b removed that EU-PK lookup — the scope is now only hashed into the ``action_id``
    (never cast) — so this widened match is #157-safe and lets the gate cover real
    flow/run scopes that carry a ``run_``/``flow:`` prefix.
    """
    if _is_uuid(value):
        return True
    if isinstance(value, str) and value:
        tail = value
        for sep in ("_", ":"):
            if sep in tail:
                tail = tail.rsplit(sep, 1)[-1]
        return _is_uuid(tail)
    return False


def _syscall_idempotency_enabled() -> bool:
    """MEB-1b global gate. **Default ON since 2026-08-19.** ``AINDY_SYSCALL_IDEMPOTENCY=0`` disables.

    ★ **What the gate does and, precisely, does not guarantee.** It dedups an
    ``EXACTLY_ONCE`` syscall on ``(action_type, input, scope)`` where the scope is the
    **execution unit id** — so a retry *within one run* replays the cached result instead of
    re-executing, and two legitimate calls in *different* runs are untouched. That scoping is
    what makes this safe to default on.

    **It is NOT exactly-once under contention.** When the gate loses the insert race against a
    live pending row it degrades to ``AT_LEAST_ONCE`` for that call and logs a warning — strict
    at-most-once needs advisory locking. Measured: 8 concurrent identical calls ran the handler
    twice. Watch ``aindy_effect_gate_outcomes_total{outcome="degraded"}``; a deployment where
    that is a meaningful fraction of ``reserved`` has a weaker guarantee than the name suggests.
    Pinned by ``tests/integration/test_soak_idempotency_contention.py``.

    ★ This flip did not close IDEM-12, and IDEM-12 is closed WITHOUT it (2026-09-16):
    ``undo_run_effects`` now skips any effect carrying a ``reversed`` audit row, so a
    deliberate second ``sys.v1.agent.undo`` re-invokes no compensator whether this gate is on
    or off. The gate remains defence-in-depth for a same-payload retry; reversal correctness
    does not depend on an env var — the shape IDEM-10 already paid for.
    """
    return os.getenv("AINDY_SYSCALL_IDEMPOTENCY", "").strip().lower() not in {"0", "false", "no", "off"}


def _syscall_idempotency_strict_enabled() -> bool:
    """FR-27 strict at-most-once. **Default ON since 2026-11-29 (DEC-141)** — set
    ``AINDY_SYSCALL_IDEMPOTENCY_STRICT=0`` (or false/no/off) to opt out.

    On, a concurrent-duplicate loser BLOCKS on an advisory lock until the winner finishes and then
    replays, instead of degrading to AT_LEAST_ONCE and running the handler a second time. No
    effect unless the base gate is engaged (EXACTLY_ONCE or a durable run, flag on, PG backend);
    on SQLite the lock is unsupported and the gate behaves as before.

    ★ Why the default moved: the app ran it on from 2026-09-30, and its 7-day readout passed
    (8-way probe, one run per burst, 0 ``degraded*``). What held the flip was IDEM-15 — every
    waiting loser held a pool connection, so past the pool's capacity the gate starved itself.
    #1017 (DEC-140) fixed that, and 32/40/60 concurrent callers then ran once per key in under a
    second. Opt-out stays because a strict loser now WAITS (up to
    ``AINDY_SYSCALL_IDEMPOTENCY_STRICT_WAIT_SECONDS``) where it used to run immediately.
    """
    return os.getenv("AINDY_SYSCALL_IDEMPOTENCY_STRICT", "").strip().lower() not in {"0", "false", "no", "off"}


def _syscall_idempotency_strict_wait_seconds() -> float:
    """FR-27 loser wait before a timed-out loser degrades (``degraded_lock_timeout``). Default 300s
    — the syscall wall-clock ceiling — so only a pathologically slow handler trips it. Read at call
    time (never import) so a deployment can retune without a restart surprise."""
    raw = os.getenv("AINDY_SYSCALL_IDEMPOTENCY_STRICT_WAIT_SECONDS", "").strip()
    if not raw:
        return 300.0
    try:
        value = float(raw)
    except ValueError:
        return 300.0
    return value if value >= 0 else 300.0


def _child_context_clamp_enabled() -> bool:
    """AUTHORITY-VALUE-1 gate. **Default ON since 2026-08-19** — a child narrows, never widens.

    Set ``AINDY_CHILD_CONTEXT_CLAMP=0`` to restore the old permissive behaviour, in which a
    widening request is granted and only logged.

    ★ **Why the default moved, and why the old reasoning was wrong in its conclusion rather
    than its facts.** The flag shipped opt-in because clamping intersects the app's
    ``_dispatch_owner_syscall`` pattern to the EMPTY set — that mechanic is real and is still
    pinned by test. What was never measured was the *consequence*, and measuring it (2026-08-19,
    against ``aindy-apps-monolith``) changed the answer:

    * **18 of the 19 functions that widen are never registered.** They are unreachable — the
      dispatcher cannot call them, so a clamp cannot break them.
    * **The one live caller degrades gracefully.** ``_handle_agent_suggest_tools`` widens to
      ``analytics.read`` for an optional cached-suggestions lookup, wrapped in ``try/except``
      with a full KPI-based fallback beneath it. Denied, it logs a warning and recomputes.

    So "clamping denies a call that works today" was true of one optional optimisation with a
    fallback, not of a working feature. A boundary should be tightened on a count, and the
    count is 1 degradation and 0 outages.

    Resolved per call rather than cached at import — the standing rule, learned from FR-10 and
    the ``AINDY_REDIS_URL`` alias: an import-time env read is invisible to behavioural tests, so
    the flag could not be exercised without a module reload.
    """
    raw = os.getenv("AINDY_CHILD_CONTEXT_CLAMP", "").strip().lower()
    if raw in {"0", "false", "no", "off"}:
        return False
    return True


# Lazy import of ResourceManager to avoid circular imports at module load.
# The resource manager is only consulted inside dispatch(), so it's safe.
def _get_rm():
    from AINDY.kernel.resource_manager import get_resource_manager
    return get_resource_manager()

logger = logging.getLogger(__name__)

def _quota_backend_failure_may_fail_open() -> bool:
    return bool(settings.is_testing or settings.is_dev)


def _validate_runtime_owned_call_metadata(context: SyscallContext) -> str | None:
    metadata = context.metadata if isinstance(context.metadata, dict) else {}
    extension_call = metadata.get("_extension_call")
    if extension_call is None:
        return None
    if not isinstance(extension_call, dict):
        return "TENANT_VIOLATION: extension runtime call metadata must be a dict"
    tenant_user_id = str(extension_call.get("tenant_user_id") or "").strip()
    extension_name = str(extension_call.get("extension_name") or "").strip()
    if not tenant_user_id:
        return "TENANT_VIOLATION: extension runtime call is missing tenant_user_id"
    if not extension_name:
        return "TENANT_VIOLATION: extension runtime call is missing extension_name"
    if tenant_user_id != str(context.user_id or ""):
        return (
            f"TENANT_VIOLATION: extension runtime call tenant {tenant_user_id!r} "
            f"does not match execution context {context.user_id!r}"
        )
    return None


class SyscallContractViolation(Exception):
    """Raised when an EXACTLY_ONCE syscall handler returns a non-dict value.

    This is a programming error in the handler, not a transient failure.
    The EffectRecord is finalized as 'failed' before this exception is raised.

    AT_LEAST_ONCE handlers never raise this — non-dict returns on that path
    produce a normal error envelope so execution continues.

    Layer 2 note: registration-time return-annotation checking is not implemented.
    execution_guarantee is an EU-level attribute (ExecutionUnit.extra), not a
    per-syscall attribute. A single syscall name may be dispatched from both
    AT_LEAST_ONCE and EXACTLY_ONCE EUs, so the guarantee is not knowable at
    registration time. Contract enforcement happens here, at dispatch time.
    """


# _resolve_effect_record / _complete_effect_record now live in kernel/effect_ledger.py
# (imported as the private aliases at the top of this module). MEB-1a removed the
# duplicated copies; the gate call sites below are unchanged. See
# docs/design/MEDIATED_EFFECT_BOUNDARY_PROGRAM.md.


def _exception_failure_class(exc: BaseException) -> Optional[str]:
    """The failure class a handler's exception declares as its ``failure_class`` attribute, if
    it is one of ``FAILURE_CLASSES``; ``None`` leaves the decision to the fallback table."""
    from AINDY.core.retry_policy import FAILURE_CLASSES

    declared = getattr(exc, "failure_class", None)
    return declared if isinstance(declared, str) and declared in FAILURE_CLASSES else None


def _classified_failure_class(name: str, message: str, declared: Optional[str]) -> str:
    """Resolve a refusal's failure class and count the classification (RETRY-CLASSIFY-1)."""
    from AINDY.core.retry_policy import FAILURE_CLASS_KEY, classify_failure, record_retry_classification

    source: Any = {"error": message, FAILURE_CLASS_KEY: declared} if declared else message
    record = classify_failure(source, site="syscall")
    record_retry_classification(record, decision="stop")
    return record.failure_class


class SyscallDispatcher:
    """Routes sys.v1.* calls to registered handlers with capability enforcement.

    Instantiate once and reuse (the module-level singleton is the normal path).
    The dispatcher itself is stateless â€" all state lives in the handlers and DB.
    """

    def dispatch(
        self,
        name: str,
        payload: dict[str, Any],
        context: SyscallContext,
    ) -> dict[str, Any]:
        """Execute a syscall and return the standard response envelope.

        Raises only SyscallContractViolation (see the module docstring). All other errorsâ€" unknown syscall, permission
        denial, handler failure â€" are captured in the returned envelope.

        Trace propagation
        -----------------
        If a parent dispatch() is already active in this thread / asyncio task,
        the child inherits its trace_id and execution_unit_id automatically via
        ContextVars â€" even if the caller passed a freshly-constructed context.
        This ensures a single trace_id across the full nested execution chain.

        If this is the root call (no parent active), the context's existing
        trace_id / execution_unit_id are used; empty strings cause a new UUID
        to be generated so observability is never missing an ID.

        Args:
            name:    Fully-qualified syscall name (sys.v1.{domain}.{action}).
            payload: Arbitrary handler-specific arguments.
            context: Caller's execution context (user_id, capabilities, trace_id).

        Returns:
            Standard response envelope (see module docstring).
        """
        t_start = time.monotonic()
        _orig_eu_id = context.execution_unit_id or ""
        # A unit is "minted" when nobody upstream named one: either the caller passed "" and
        # _resolve_trace_context fills it, or a context builder filled it and said so.
        _minted = (not _orig_eu_id) or bool(context.metadata.get(_EU_MINTED_KEY))
        context, _tok_trace, _tok_eu = self._resolve_trace_context(context)
        try:
            return self._dispatch(name, payload, context, t_start, _orig_eu_id)
        except SyscallContractViolation:
            raise
        except Exception as exc:  # belt-and-suspenders â€" _dispatch shouldn't leak
            logger.error(
                "[SyscallDispatcher] unhandled exception for '%s': %s",
                name, exc, exc_info=True,
            )
            return self._error_envelope(name, context, str(exc), t_start, already_logged=True)
        finally:
            if _tok_trace is not None:
                _TRACE_ID_CTX.reset(_tok_trace)
            if _tok_eu is not None:
                _EU_ID_CTX.reset(_tok_eu)
                # QUOTA-ACCRUAL-ORPHAN-1 — a ROOT dispatch whose unit was minted rather than
                # named is the unit's only owner, so it reaps it here. Step 4 accrues usage
                # onto context.execution_unit_id; before this, a minted unit was created by
                # that accrual and cleared by nothing (only the pipeline and the flow runner
                # call mark_completed, and neither knows this id), so every id-less caller —
                # the MCP server, agent tools, the nodus worker's sys() — left one snapshot
                # per call in the process singleton for its whole lifetime. Reaping the unit
                # in the same frame that established it is one lifecycle in one place, not a
                # second reaper for someone else's unit. A NESTED dispatch (_tok_eu is None)
                # inherited a unit it does not own and leaves it alone.
                if _minted:
                    self._reap_minted_unit(name, context.execution_unit_id)

    # â"€â"€ Private â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

    def _reap_minted_unit(self, name: str, eu_id: str) -> None:
        """Purge the usage snapshot of a unit this dispatch minted, and count it.

        The count is the point as much as the purge: a minted unit's budget is one call,
        so ``aindy_syscall_unowned_unit_total{syscall}`` is the list of callers to which no
        per-execution quota applies. Never fatal.
        """
        _count_unowned_unit(name)
        try:
            _get_rm().purge_eu(eu_id)
        except Exception as _purge_exc:
            logger.debug("[SyscallDispatcher] minted-unit purge skipped: %s", _purge_exc)

    def _resolve_trace_context(
        self,
        context: SyscallContext,
    ) -> tuple[SyscallContext, object, object]:
        """Return a (context, trace_token, eu_token) triple.

        If a parent dispatch() is active (ContextVars are set):
          - return a new SyscallContext inheriting the parent's trace_id and
            execution_unit_id; tokens are None (nothing to reset).

        If this is the root call (ContextVars are empty):
          - fill in any missing trace_id / execution_unit_id with new UUIDs,
          - set both ContextVars so nested dispatches inherit them,
          - return the tokens so dispatch() can reset them in its finally block.
        """
        inherited_trace = _TRACE_ID_CTX.get()
        inherited_eu = _EU_ID_CTX.get()

        if inherited_trace:
            # â"€â"€ Nested call â€" inherit parent trace/EU â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
            if (
                context.trace_id != inherited_trace
                or context.execution_unit_id != inherited_eu
            ):
                logger.debug(
                    "[SyscallDispatcher] trace inherit: caller trace=%r eu=%r "
                    "â†’ parent trace=%r eu=%r",
                    context.trace_id, context.execution_unit_id,
                    inherited_trace, inherited_eu,
                )
                context = SyscallContext(
                    execution_unit_id=inherited_eu or context.execution_unit_id,
                    user_id=context.user_id,
                    capabilities=context.capabilities,
                    trace_id=inherited_trace,
                    memory_context=context.memory_context,
                    metadata=context.metadata,
                )
            return context, None, None

        # â"€â"€ Root call â€" establish trace context â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        trace_id = context.trace_id or str(_uuid.uuid4())
        eu_id = context.execution_unit_id or str(_uuid.uuid4())
        if not context.trace_id or not context.execution_unit_id:
            context = SyscallContext(
                execution_unit_id=eu_id,
                user_id=context.user_id,
                capabilities=context.capabilities,
                trace_id=trace_id,
                memory_context=context.memory_context,
                metadata=context.metadata,
            )
        tok_trace = _TRACE_ID_CTX.set(context.trace_id)
        tok_eu = _EU_ID_CTX.set(context.execution_unit_id)
        return context, tok_trace, tok_eu

    def _dispatch(
        self,
        name: str,
        payload: dict[str, Any],
        context: SyscallContext,
        t_start: float,
        _orig_eu_id: str = "",
    ) -> dict[str, Any]:
        # Step 1 â€" parse version and validate syscall exists
        try:
            parsed_version, _ = parse_syscall_name(name)
        except ValueError:
            parsed_version = "unknown"

        # Version fallback: if requested version has no entries, try latest stable
        if parsed_version != "unknown":
            available = frozenset(SYSCALL_REGISTRY.versions())
            resolved = resolve_version(parsed_version, available, SYSCALL_VERSION_FALLBACK)
            if resolved is None and parsed_version not in available:
                return self._error_envelope(
                    name, context,
                    f"Unknown syscall version: {parsed_version!r}; "
                    f"available versions: {sorted(available)}",
                    t_start,
                    version=parsed_version,
                    failure_class="not_found",
                )
            # If fallback resolved to a different version, rewrite the lookup key
            if resolved and resolved != parsed_version:
                _, action = parse_syscall_name(name)
                fallback_name = f"sys.{resolved}.{action}"
                logger.warning(
                    "[SyscallDispatcher] version fallback: %r â†’ %r",
                    name, fallback_name,
                )
                name = fallback_name
                parsed_version = resolved

        entry: SyscallEntry | None = SYSCALL_REGISTRY.get(name)
        if entry is None:
            return self._error_envelope(
                name, context,
                f"Unknown syscall: {name!r}",
                t_start,
                version=parsed_version,
                failure_class="not_found",
            )

        # Step 2 â€" enforce capability
        if entry.capability not in context.capabilities:
            return self._error_envelope(
                name, context,
                f"Permission denied: '{name}' requires capability "
                f"'{entry.capability}'; caller has {context.capabilities}",
                t_start,
                version=parsed_version,
                failure_class="permission",
            )

        # Step 2b â€" tenant isolation: validate context has a user_id
        if not context.user_id:
            return self._error_envelope(
                name, context,
                "TENANT_VIOLATION: syscall requires authenticated tenant context",
                t_start,
                version=parsed_version,
                failure_class="permission",
            )
        identity_error = _check_payload_identity(name, payload, context)
        if identity_error:
            return self._error_envelope(
                name, context,
                identity_error,
                t_start,
                version=parsed_version,
                failure_class="permission",
            )
        metadata_error = _validate_runtime_owned_call_metadata(context)
        if metadata_error:
            return self._error_envelope(
                name,
                context,
                metadata_error,
                t_start,
                version=parsed_version,
                failure_class="invalid",
            )

        # Step 2c â€" resource quota check (syscall budget)
        # Quota hard denials always fail closed. Quota backend failures only
        # fail open in development/test environments; production blocks
        # execution until quota enforcement recovers.
        try:
            rm = _get_rm()
            quota_ok, quota_reason = rm.check_quota(context.execution_unit_id)
        except Exception as quota_exc:
            if _quota_backend_failure_may_fail_open():
                logger.warning("[SyscallDispatcher] resource quota check skipped: %s", quota_exc)
            else:
                logger.error("[SyscallDispatcher] resource quota check failed closed: %s", quota_exc)
                return self._error_envelope(
                    name,
                    context,
                    "Quota backend unavailable: syscall execution is blocked until quota enforcement recovers.",
                    t_start,
                    version=parsed_version,
                    already_logged=True,
                    failure_class="transient",
                )
        else:
            if not quota_ok:
                return self._error_envelope(name, context, quota_reason, t_start,
                                            version=parsed_version, failure_class="transient")

        # Step 2d â€" input validation against ABI schema
        if entry.input_schema:
            errors = validate_input(entry.input_schema, payload)
            if errors:
                return self._error_envelope(
                    name, context,
                    f"Input validation failed for {name!r}: " + "; ".join(errors),
                    t_start,
                    version=parsed_version,
                    failure_class="invalid",
                )

        # Step 2e â€" deprecation check (warn but still execute)
        deprecation_warning: str | None = None
        if entry.deprecated:
            parts = [f"Syscall '{name}' is deprecated"]
            if entry.deprecated_since:
                parts.append(f"since {entry.deprecated_since}")
            if entry.replacement:
                parts.append(f"â€” use '{entry.replacement}' instead")
            deprecation_warning = " ".join(parts) + "."
            logger.warning("[SyscallDispatcher] %s", deprecation_warning)

        # Step 2f — idempotency gate (MEB-1b). Fires only when ALL hold: the global flag
        # AINDY_SYSCALL_IDEMPOTENCY is on, the syscall declares
        # execution_guarantee="EXACTLY_ONCE", the run carries a scope, and that scope engages
        # the gate (a bare UUID or a prefixed run id like run_<uuid> — see
        # _gate_scope_engaged). Default AT_LEAST_ONCE = no dedup (current behavior). The
        # guarantee now comes from the SyscallEntry — an addressable source — NOT the
        # ExecutionUnit.extra lookup, which never matched the id a syscall carries (IDEM-10).
        # The scope is only hashed into the action_id (never cast), so the widened predicate
        # stays #157-safe. A SEPARATE _gate_db session is used so a ledger failure can never
        # poison the handler's connection (#157); on any failure we degrade to AT_LEAST_ONCE.
        _gate_db = None
        _gate_action_id = None
        _gate_lock = None
        _entry_guarantee = str(getattr(entry, "execution_guarantee", "AT_LEAST_ONCE")).upper()
        # DUR-2 — a continued run's per-run at-most-once signal engages the gate for ANY
        # syscall (declaration-free), independent of the per-syscall guarantee + master flag.
        # Reaches in-process dispatches; a nodus subprocess doesn't inherit it (DUR-2b).
        _durable = _durable_effects_active()
        # DEC-089 — AT_MOST_ONCE cannot be honoured with the gate off, so it engages the gate
        # whatever the master flag says (as `_durable` does).
        _at_most_once = _entry_guarantee == AT_MOST_ONCE
        if (
            (_entry_guarantee in GATED_GUARANTEES or _durable)
            and _orig_eu_id
            and _gate_scope_engaged(context.execution_unit_id)
            and (_syscall_idempotency_enabled() or _durable or _at_most_once)
        ):
            from AINDY.core.execution_gate import compute_action_id
            _gate_action_id = compute_action_id(
                action_type=name,
                input_payload=dict(payload or {}),
                scope=str(context.execution_unit_id),
            )
            try:
                from AINDY.db.database import SessionLocal
                _gate_db = SessionLocal()
                # FR-27 — strict mode: block on an advisory lock so a concurrent duplicate
                # replays instead of running the handler. Default ON (DEC-141), PG-only; a
                # non-PG backend or an explicit opt-out returns immediately (the old behaviour).
                if _syscall_idempotency_strict_enabled() or _at_most_once:
                    from AINDY.kernel.effect_ledger import acquire_effect_lock as _acquire_lock
                    _lock_state, _gate_lock = _acquire_lock(
                        _gate_db, _gate_action_id,
                        wait_seconds=_syscall_idempotency_strict_wait_seconds(),
                    )
                    if _lock_state == "timeout" and _at_most_once:
                        # DEC-089 — never degrade: refuse. Nothing was dispatched, so a retry is safe.
                        _count_gate_outcome("refused_at_most_once")
                        _gate_db.close()
                        _gate_db = None
                        return self._error_envelope(
                            name, context,
                            f"AT_MOST_ONCE syscall {name!r} refused: another call holds this "
                            f"effect's lock; it was not dispatched",
                            t_start, version=parsed_version, failure_class="transient",
                        )
                    if _lock_state == "timeout":
                        # The machinery gave up after the wait — an honest degrade, and a
                        # DIFFERENT signal from contention: a handler is slower than the wait.
                        _count_gate_outcome("degraded_lock_timeout")
                        logger.warning(
                            "[SyscallDispatcher] strict idempotency lock timed out for %r after "
                            "%ss; proceeding AT_LEAST_ONCE",
                            name, _syscall_idempotency_strict_wait_seconds(),
                        )
                _already_done, _cached = _resolve_effect_record(
                    _gate_db, _gate_action_id, name, payload,
                    # MEB-3b — attribute the effect to the caller (tenant_id == user_id in
                    # this single-user-per-tenant model). session_id, when present, comes
                    # ambiently from the effect-attribution contextvar (e.g. a multi-tenant
                    # MCP session set in the auth_hook).
                    tenant_id=str(context.user_id) if context.user_id else None,
                    # DEC-108 — links the row to its unit so `sys.v1.agent.undo` can find it.
                    execution_ref=str(context.execution_unit_id),
                )
            except Exception as _gate_exc:
                if _at_most_once:
                    # DEC-089 — an unguarded run could be the second one: refuse instead.
                    try:
                        if _gate_db is not None:
                            _gate_db.rollback()
                            if _gate_lock is not None:
                                _gate_lock.release()
                            _gate_db.close()
                    except Exception:
                        pass
                    _count_gate_outcome("refused_at_most_once")
                    return self._error_envelope(
                        name, context,
                        f"AT_MOST_ONCE syscall {name!r} refused: the effect gate failed "
                        f"({type(_gate_exc).__name__}); it was not dispatched",
                        t_start, version=parsed_version, failure_class="transient",
                    )
                # A ledger failure must not block the syscall — degrade to AT_LEAST_ONCE.
                if _gate_db is not None:
                    try:
                        _gate_db.rollback()
                    except Exception:
                        pass
                    try:
                        if _gate_lock is not None:
                            _gate_lock.release()
                            _gate_lock = None
                        _gate_db.close()
                    except Exception:
                        pass
                _gate_db = None
                _gate_action_id = None
                # ★ COUNT IT. There are TWO degradation paths and only one was instrumented:
                # the ledger's "a live concurrent call holds the slot" (outcome=degraded, an
                # expected contention outcome) and this one — the gate machinery itself failed.
                # Both drop the caller to AT_LEAST_ONCE, so a counter that sees only the first
                # UNDER-REPORTS the exposure, and the difference matters: one is contention,
                # the other means the gate is broken and needs investigating.
                #
                # Found in CI by the contention soak, which asserts that a second handler run is
                # never silent: the handler ran twice while `degraded` stayed flat, because the
                # downgrade came through here.
                _count_gate_outcome("degraded_gate_error")
                logger.warning(
                    "[SyscallDispatcher] idempotency gate degraded to AT_LEAST_ONCE for %r: %s",
                    name, _gate_exc,
                )
            else:
                if not _already_done and _cached is _DEGRADED and _at_most_once:
                    # DEC-089 — a live concurrent call holds the slot. EXACTLY_ONCE degrades here;
                    # AT_MOST_ONCE refuses (the other call may be dispatching this very effect).
                    _count_gate_outcome("refused_at_most_once")
                    if _gate_lock is not None:
                        _gate_lock.release()
                        _gate_lock = None
                    _gate_db.close()
                    _gate_db = None
                    return self._error_envelope(
                        name, context,
                        f"AT_MOST_ONCE syscall {name!r} refused: a concurrent call is dispatching "
                        f"this effect; it was not dispatched again",
                        t_start, version=parsed_version, failure_class="transient",
                    )
                if _already_done:
                    if _gate_lock is not None:
                        _gate_lock.release()
                        _gate_lock = None
                    _gate_db.close()
                    _gate_db = None
                    if isinstance(_cached, HeldOutcome):
                        # DEC-085 / DEC-086 — the recorded ambiguity, NOT a replayed success.
                        _held_env = {
                            "status": _cached.status,
                            "data": _cached.data if isinstance(_cached.data, dict) else {},
                            "outcome": _cached.envelope_outcome(),
                            "trace_id": context.trace_id,
                            "execution_unit_id": context.execution_unit_id,
                            "syscall": name,
                            "version": parsed_version,
                            "duration_ms": int((time.monotonic() - t_start) * 1000),
                            "error": None,
                            "warning": None,
                        }
                        if _cached.status == ENVELOPE_STATUS_UNKNOWN:
                            _held_env["failure_class"] = "unknown"  # DEC-090
                        return _held_env
                    return {
                        "status": "success",
                        "data": _cached or {},
                        "trace_id": context.trace_id,
                        "execution_unit_id": context.execution_unit_id,
                        "syscall": name,
                        "version": parsed_version,
                        "duration_ms": int((time.monotonic() - t_start) * 1000),
                        "error": None,
                        "warning": None,
                    }

        # ── CANCEL-REACH-1 residual 1 — the SECOND chokepoint, before `entry.handler` ──────
        # The run is read from the execution span (`current_run_id`), not from a new context
        # field: `COST-GOVERNOR-1` settled the span's identity once and this reuses it. Placed
        # after the effect-ledger reservation and inside its completion discipline, so a
        # refusal cannot leave a `pending` record that never resolves. Fails OPEN by construction
        # (`is_run_cancelled` never raises and reads "unreadable" as "not cancelled").
        #
        # AUTHORITY-LIFETIME-1 (DEC-056): the SAME read, widened — a run in ANY terminal status
        # has no authority left, and `cancelled` is one terminal value. The cancel envelope is
        # unchanged; every other terminal status refuses as `permission`. No third site.
        _cancel_run = _current_run_id_for_cancel()
        _run_ended = _run_terminal_status(_cancel_run) if _cancel_run else None
        if _run_ended is not None:
            _note_authority_ended(status=_run_ended, surface="syscall")
            if _run_ended == "cancelled":
                _note_effect_refused(surface="syscall")
                _ended_error = f"run {_cancel_run} was cancelled; syscall '{name}' not executed"
                _ended_class = "cancelled"
            else:
                _ended_error = (
                    f"run {_cancel_run} is {_run_ended}; authority ended with the run — "
                    f"syscall '{name}' not executed"
                )
                _ended_class = "permission"
            logger.info(
                "[SyscallDispatcher] '%s' refused — run %s is %s", name, _cancel_run, _run_ended
            )
            self._emit_syscall_event(name, context, "error", entry=entry, action_id=_gate_action_id)
            if _gate_db is not None and _gate_action_id is not None:
                _complete_effect_record(_gate_db, _gate_action_id, "failed", None)
                if _gate_lock is not None:
                    _gate_lock.release()
                    _gate_lock = None
                _gate_db.close()
                _gate_db = None
            return self._error_envelope(
                name,
                context,
                _ended_error,
                t_start,
                version=parsed_version,
                already_logged=True,
                failure_class=_ended_class,
            )

        # Step 3 â€" execute handler
        try:
            if _OTEL_AVAILABLE:
                try:
                    tracer = get_tracer("aindy.syscall")
                except Exception:
                    tracer = trace.get_tracer("noop")
                span_kwargs: dict[str, Any] = {
                    "attributes": {
                        "syscall.name": name,
                        "syscall.version": parsed_version or "unknown",
                        "syscall.capability": entry.capability if entry else "unknown",
                        # OTEL-GENAI-SEMCONV-1 — `enduser.id` is the semconv key. `user.id` was
                        # emitted beside it for one release (2.20.0, DEC-036) and dropped in 2.21.0.
                        "enduser.id": str(context.user_id or ""),
                        "trace.id": str(context.trace_id or ""),
                    }
                }
                try:
                    current_span = trace.get_current_span()
                    current_context = current_span.get_span_context()
                    if not current_context.is_valid:
                        linked_context = span_context_from_trace_id(context.trace_id)
                        if linked_context is not None:
                            span_kwargs["context"] = set_span_in_context(
                                NonRecordingSpan(linked_context)
                            )
                except Exception:
                    pass
                try:
                    span_cm = tracer.start_as_current_span(f"syscall.{name}", **span_kwargs)
                except Exception:
                    span_cm = None
                if span_cm is None:
                    data = entry.handler(payload, context)
                else:
                    with span_cm as span:
                        try:
                            data = entry.handler(payload, context)
                        except Exception as exc:
                            try:
                                span.record_exception(exc)
                                span.set_status(Status(StatusCode.ERROR, str(exc)))
                            except Exception:
                                pass
                            raise
            else:
                data = entry.handler(payload, context)
        except EffectOutcomeUnknown as exc:
            # DEC-085..090 — the handler dispatched its effect and did not observe the outcome.
            # Raising is the same claim as returning `_outcome: unknown(...)` with no data, so it
            # becomes that claim and takes the ONE outcome path below (ledger, envelope, metric).
            # ★ Must sit before the broad `except Exception`, which would record it `failed`.
            logger.warning("[SyscallDispatcher] '%s' outcome unknown: %s", name, exc)
            data = {OUTCOME_KEY: exc.outcome()}
        except Exception as exc:
            logger.warning(
                "[SyscallDispatcher] handler error '%s': %s", name, exc, exc_info=True,
            )
            self._emit_syscall_event(name, context, "error", entry=entry, action_id=_gate_action_id)
            if _gate_db is not None and _gate_action_id is not None:
                _complete_effect_record(_gate_db, _gate_action_id, "failed", None)
                if _gate_lock is not None:
                    _gate_lock.release()
                    _gate_lock = None
                _gate_db.close()
                _gate_db = None
            message = str(exc)
            if isinstance(exc, CircuitOpenError):
                message = f"HTTP_503:{message}"
            return self._error_envelope(
                name, context, message, t_start, version=parsed_version, already_logged=True,
                # A tripped breaker is the one handler failure the dispatcher KNOWS is transient.
                # Otherwise the class the exception DECLARED wins (the convention the tool seam
                # already honours, RETRY-CLASSIFY-1); an undeclared one is left to the fallback
                # table, which defaults to `transient`.
                failure_class=(
                    "transient" if isinstance(exc, CircuitOpenError) else _exception_failure_class(exc)
                ),
            )

        # Step 3b — output type check.
        # EXACTLY_ONCE: non-dict is a hard contract violation → raise SyscallContractViolation.
        # AT_LEAST_ONCE / no gate: non-dict is a normal error envelope (existing behaviour).
        if not isinstance(data, dict):
            logger.error(
                "[SyscallDispatcher] handler contract violation for '%s': expected dict,"
                " got %s (action_id=%s)",
                name,
                type(data).__name__,
                _gate_action_id or "n/a",
            )
            self._emit_syscall_event(name, context, "error", entry=entry, action_id=_gate_action_id)
            if _gate_db is not None and _gate_action_id is not None:
                _complete_effect_record(_gate_db, _gate_action_id, "failed", None)
                if _gate_lock is not None:
                    _gate_lock.release()
                    _gate_lock = None
                _gate_db.close()
                _gate_db = None
                raise SyscallContractViolation(
                    f"EXACTLY_ONCE handler '{name}' returned {type(data).__name__},"
                    f" expected dict (action_id={_gate_action_id})"
                )
            return self._error_envelope(
                name,
                context,
                f"Syscall handler contract violation: '{name}' returned {type(data).__name__}, expected dict",
                t_start,
                version=parsed_version,
                already_logged=True,
                failure_class="fatal",
            )
        # ── EFFECT-PARTIAL-1 — resolve any outcome claim BEFORE schema validation ──
        # The reserved key is stripped here so a strict `additionalProperties: false` output
        # schema never sees it. A handler must not have to widen its own declared schema in
        # order to report that its effect half-applied.
        data, _outcome = resolve_outcome(data)
        if _outcome.refusal is not None:
            # ★ Refused, not raised. The effect has already happened; raising would discard the
            # handler's data and give the caller an exception instead of an answer.
            logger.error(
                "[SyscallDispatcher] '%s' made a malformed outcome claim: %s", name, _outcome.refusal
            )
            _count_outcome_refused(name, "malformed_claim")
            self._emit_syscall_event(name, context, "error", entry=entry, action_id=_gate_action_id)
            if _gate_db is not None and _gate_action_id is not None:
                # ``failed`` is the entry's own reading of an unaccountable partial.
                _complete_effect_record(_gate_db, _gate_action_id, _outcome.ledger_status, None)
                if _gate_lock is not None:
                    _gate_lock.release()
                    _gate_lock = None
                _gate_db.close()
                _gate_db = None
            return self._error_envelope(
                name, context,
                f"Syscall handler outcome contract violation: {_outcome.refusal}",
                t_start, version=parsed_version,
                already_logged=True,
                failure_class="fatal",
            )

        # An `unknown` outcome has no result to validate, and recording it `failed` here would
        # make it reclaimable, so a retry would re-run the effect (DEC-085).
        if entry.output_schema and _outcome.status != ENVELOPE_STATUS_UNKNOWN:
            out_errors = validate_output(entry.output_schema, data)
            if out_errors:
                detail = "; ".join(out_errors)
                if entry.stable:
                    logger.error(
                        "[SyscallDispatcher] stable output schema mismatch for '%s': %s",
                        name,
                        detail,
                    )
                    self._emit_syscall_event(name, context, "error", entry=entry, action_id=_gate_action_id)
                    if _gate_db is not None and _gate_action_id is not None:
                        _complete_effect_record(_gate_db, _gate_action_id, "failed", None)
                        if _gate_lock is not None:
                            _gate_lock.release()
                            _gate_lock = None
                        _gate_db.close()
                        _gate_db = None
                    return self._error_envelope(
                        name,
                        context,
                        f"Stable syscall output validation failed for {name!r}: {detail}",
                        t_start,
                        version=parsed_version,
                        already_logged=True,
                        failure_class="fatal",
                    )
                logger.warning(
                    "[SyscallDispatcher] output schema mismatch for experimental '%s': %s",
                    name,
                    detail,
                )

        if _gate_db is not None and _gate_action_id is not None:
            # IDEM-11 — the cached result lands in a JSONB column, so a handler returning a
            # UUID / datetime / ORM object raises inside complete_effect_record's commit.
            # This call sits outside every try in _dispatch(), so before this guard such a
            # return unwound to dispatch()'s belt-and-suspenders handler and came back as an
            # ERROR ENVELOPE — *after the effect had already happened*. The caller is told a
            # side-effecting syscall failed when it succeeded, which is the same
            # "cannot tell rejected from broke" confusion as ROUTE-GUARD-1, and it surfaces
            # only once the flag is on: exactly when someone flips it.
            #
            # The tool path (MEB-0, tool_registry.py) already degraded gracefully here;
            # MEB-1b's syscall twin never got the same guard. Same shape as every other
            # "one boundary hardened, its twin not" finding in this repo — so the behaviour
            # is deliberately kept identical to the tool path: cache nothing, warn, and let
            # replay return None rather than failing a call whose effect already landed.
            _gate_payload = data
            if _outcome.ledger_status in HELD_LEDGER_STATUSES:
                # DEC-085 / DEC-086 — keep the outcome (units, detail) so a held replay returns it.
                _gate_payload = held_record_payload(data, _outcome.outcome)
            try:
                _json.dumps(_gate_payload)
            except (TypeError, ValueError):
                logger.warning(
                    "[SyscallDispatcher] %s EXACTLY_ONCE result is not JSON-serializable; "
                    "caching empty (replay will return None)",
                    name,
                )
                _gate_payload = None
            try:
                _complete_effect_record(
                    _gate_db, _gate_action_id, _outcome.ledger_status, _gate_payload
                )
            except Exception as _finalize_exc:
                # Degrade to AT_LEAST_ONCE: the handler already succeeded and its effect is
                # real, so a ledger failure must never turn that into a caller-visible error.
                logger.warning(
                    "[SyscallDispatcher] %s effect finalize failed: %s", name, _finalize_exc
                )
            try:
                if _gate_lock is not None:
                    _gate_lock.release()
                    _gate_lock = None
                _gate_db.close()
            except Exception:  # pragma: no cover - defensive
                logger.debug("[SyscallDispatcher] gate session close failed", exc_info=True)
            _gate_db = None

        # Step 4 â€" record syscall usage in ResourceManager (non-fatal)
        try:
            duration_so_far = int((time.monotonic() - t_start) * 1000)
            _get_rm().record_usage(
                context.execution_unit_id,
                # SYSMAX-4 (DEC-096) — a run-scoped unit counts the call, not its duration.
                {"syscall_count": 1, "wall_time_ms": 0 if _SYSCALLS_ONLY_CTX.get() else duration_so_far},
            )
        except Exception as _rm_exc:
            logger.debug("[SyscallDispatcher] resource record skipped: %s", _rm_exc)

        # Step 5 â€" emit observability event (non-fatal)
        try:
            self._emit_syscall_event(
                name, context,
                "success" if _outcome.status == ENVELOPE_STATUS_SUCCESS else _outcome.status,
                entry=entry, action_id=_gate_action_id,
            )
        except Exception as exc:
            logger.debug("[SyscallDispatcher] observability skipped for '%s': %s", name, exc)
        _count_outcome(name, _outcome.status)

        # Step 6 â€" return structured result
        _envelope = {
            "status": _outcome.status,
            "data": data,
            "outcome": _outcome.outcome,
            "trace_id": context.trace_id,
            "execution_unit_id": context.execution_unit_id,
            "syscall": name,
            "version": parsed_version,
            "duration_ms": int((time.monotonic() - t_start) * 1000),
            "error": None,
            "warning": deprecation_warning,
        }
        if _outcome.status == ENVELOPE_STATUS_UNKNOWN:
            _envelope["failure_class"] = "unknown"  # DEC-090: nothing retries it
            if _entry_guarantee == "EXACTLY_ONCE":
                # DEC-089 — EXACTLY_ONCE promised completion; an unknown is a shortfall against
                # that label. Under AT_MOST_ONCE it is a legitimate end and is not counted.
                _count_contract_shortfall("EXACTLY_ONCE", "syscall")
        return _envelope

    def _error_envelope(
        self,
        name: str,
        context: SyscallContext,
        message: str,
        t_start: float,
        version: str = "unknown",
        *,
        already_logged: bool = False,
        failure_class: Optional[str] = None,
    ) -> dict[str, Any]:
        # ★ THE ONLY place an `error` outcome is counted. Every error path in the dispatcher
        # funnels through here, so counting at the call sites as well would double-count —
        # the exact failure the LLM token meter walked into (a silently-2x number is a
        # fabricated measurement, which is worse than a gap).
        _count_outcome(name, ENVELOPE_STATUS_ERROR)
        # ★ And, since FR-25 (a), THE ONLY place an error is LOGGED. Thirteen paths reach
        # here and eleven of them said nothing anywhere — "Permission denied: requires
        # capability X" existed only inside a returned dict that a correctly defensive caller
        # (`!= "success"` → return 0) discards. The app team spent a session on three failing
        # syscalls with no message to read; the outcome counter told them *that* it failed and
        # nothing said *why*. Same single-funnel property as the metric: one line here cannot
        # double-count. The two call sites that already log (with a traceback, or the reason
        # a fail-closed quota check failed) pass `already_logged=True` rather than repeating.
        if not already_logged:
            logger.warning(
                "[SyscallDispatcher] %s -> error (eu=%s trace=%s): %s",
                name, context.execution_unit_id, context.trace_id, message,
            )
        return {
            "status": "error",
            "data": {},
            "outcome": None,
            "trace_id": context.trace_id,
            "execution_unit_id": context.execution_unit_id,
            "syscall": name,
            "version": version,
            "duration_ms": int((time.monotonic() - t_start) * 1000),
            "error": message,
            "warning": None,
            # RETRY-CLASSIFY-1 — the class of this refusal, declared by the path that refused
            # (`failure_class=`) or, for a handler's own exception, decided by the fallback
            # table. Error envelopes only; a success carries no failure to classify. Same
            # single-funnel property as the counter and the log line above.
            "failure_class": _classified_failure_class(name, message, failure_class),
        }

    def _emit_syscall_event(
        self,
        name: str,
        context: SyscallContext,
        status: str,
        *,
        entry: "SyscallEntry | None" = None,
        action_id: str | None = None,
    ) -> None:
        """Emit SYSCALL_EXECUTED to the A.I.N.D.Y. event bus.

        Non-fatal: all exceptions are swallowed and logged at DEBUG level
        so a broken event bus never kills a syscall execution.

        AUDIT-CORRELATION-1 (DEC-052): three additive payload keys make the two joins the audit
        trail could not make. ``capability`` / ``guarantee`` — the authority the dispatch
        required and what the gate was asked to guarantee (the entry's own declaration; there
        is no `ExecutionAuthority` object and this does not invent one). ``action_id`` — the
        ledger row's unique key, ``None`` unless the idempotency gate engaged, so a reader can
        tell "no effect record exists" from "the key was dropped". The join is a documented
        CONVENTION on `uq_effect_records_action_id` (DEC-054): the ledger row commits in its own
        session before the handler runs and this event is written after, under this swallowing
        try — an FK in either direction would be a lie about ordering or a crash on a swallowed
        emit. Both sides are TTL-bounded (DEC-055); `IDEMPOTENCY_CONTRACT.md` §"Reconstruction
        join" is where the query lives.
        """
        try:
            from AINDY.db.database import SessionLocal
            from AINDY.core.system_event_service import emit_system_event
            from AINDY.core.system_event_types import SystemEventTypes

            db = SessionLocal()
            try:
                emit_system_event(
                    db=db,
                    event_type=SystemEventTypes.SYSCALL_EXECUTED,
                    user_id=context.user_id,
                    trace_id=context.trace_id,
                    source="syscall_dispatcher",
                    payload={
                        "syscall_name": name,
                        "execution_unit_id": context.execution_unit_id,
                        "status": status,
                        "extension_call": context.metadata.get("_extension_call")
                        if isinstance(context.metadata, dict)
                        else None,
                        # AUDIT-CORRELATION-1 — joins (1) and (3); see the docstring.
                        "capability": getattr(entry, "capability", None),
                        "guarantee": (
                            str(getattr(entry, "execution_guarantee", None)).upper()
                            if getattr(entry, "execution_guarantee", None) is not None
                            else None
                        ),
                        "action_id": action_id,
                    },
                )
                db.commit()
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()
        except Exception as exc:
            logger.debug(
                "[SyscallDispatcher] observability event skipped for '%s': %s",
                name, exc,
            )


# â"€â"€ Module-level singleton â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

_DISPATCHER = SyscallDispatcher()


def get_dispatcher() -> SyscallDispatcher:
    """Return the module-level SyscallDispatcher singleton.

    Use this in all production code. Tests can instantiate SyscallDispatcher()
    directly if they need isolation.
    """
    return _DISPATCHER


def _infer_dispatch_capability(name: str) -> str:
    try:
        _, action = parse_syscall_name(name)
    except ValueError:
        return "event.emit"
    parts = action.split(".")
    domain = parts[0] if parts else ""
    verb = parts[-1] if parts else ""
    if verb in {"get", "list", "count", "read", "query", "fetch"} or verb.startswith(
        ("get_", "list_", "count_", "read_", "query_", "fetch_")
    ):
        return f"{domain}.read"
    if verb in {"create", "update", "delete", "ensure", "init", "write", "store", "observe"} or verb.startswith(
        ("create_", "update_", "delete_", "ensure_", "init_", "write_", "store_", "observe_")
    ):
        return f"{domain}.write"
    return action


def dispatch_syscall(
    name: str,
    payload: dict[str, Any],
    *,
    db=None,
    user_id: str | None = None,
    capability: str | None = None,
    trace_id: str | None = None,
    execution_unit_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ctx = make_syscall_ctx_from_tool(
        str(user_id or ""),
        run_id=str(execution_unit_id or trace_id or ""),
        capabilities=[capability or _infer_dispatch_capability(name)],
        trace_id=str(trace_id or execution_unit_id or ""),
        metadata=dict(metadata or {}),
    )
    if db is not None:
        ctx.metadata["_db"] = db
    return get_dispatcher().dispatch(name, payload, ctx)


# â"€â"€ Context builder helpers â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

def make_syscall_ctx_from_flow(
    context: dict,
    capabilities: list[str] | None = None,
) -> SyscallContext:
    """Build a SyscallContext from a flow node's execution context dict.

    Args:
        context:      The flow context dict (keys: run_id, user_id, trace_id,
                      workflow_type, flow_name, node_name, db).
        capabilities: Explicit capability list. Pass only what the node needs
                      (least-privilege). Defaults to DEFAULT_NODUS_CAPABILITIES.

    Returns:
        SyscallContext ready to pass to get_dispatcher().dispatch().
    """
    return SyscallContext(
        execution_unit_id=str(context.get("run_id") or ""),
        user_id=str(context.get("user_id") or ""),
        capabilities=list(capabilities) if capabilities is not None else list(DEFAULT_NODUS_CAPABILITIES),
        trace_id=str(context.get("trace_id") or context.get("run_id") or ""),
        metadata={
            "workflow_type": context.get("workflow_type"),
            "flow_name": context.get("flow_name"),
            "node_name": context.get("node_name"),
        },
    )


def make_syscall_ctx_from_tool(
    user_id: str,
    run_id: str = "",
    capabilities: list[str] | None = None,
    trace_id: str = "",
    metadata: dict | None = None,
) -> SyscallContext:
    """Build a SyscallContext for an agent tool call.

    Args:
        user_id:      The authenticated user ID.
        run_id:       Optional agent run ID for trace correlation.
        capabilities: Explicit capability list. Pass only what the tool needs.

    Returns:
        SyscallContext ready to pass to get_dispatcher().dispatch().
    """
    execution_unit_id = run_id or str(_uuid.uuid4())
    meta = dict(metadata or {})
    if not run_id:
        # QUOTA-ACCRUAL-ORPHAN-1 — tell the dispatcher this id is ours, not the caller's, so
        # the root dispatch that carries it reaps it on return. Still minted here rather than
        # left blank because the idempotency gate keys on the id the CALLER's context arrived
        # with (`_orig_eu_id`), and this helper's callers have relied on that for their
        # ledger rows; only ownership changes, not gating.
        meta[_EU_MINTED_KEY] = True
    return SyscallContext(
        execution_unit_id=execution_unit_id,
        user_id=str(user_id or ""),
        capabilities=list(capabilities) if capabilities is not None else list(DEFAULT_NODUS_CAPABILITIES),
        trace_id=str(trace_id or execution_unit_id),
        metadata=meta,
    )


def child_context(
    parent: SyscallContext,
    *,
    capabilities: list[str] | None = None,
    metadata: dict | None = None,
) -> SyscallContext:
    """Build a child SyscallContext that inherits trace_id and eu_id from parent.

    Use this when a handler explicitly dispatches a nested syscall and wants to
    forward the full execution identity â€" trace_id, execution_unit_id, and
    user_id â€" unchanged.  capabilities and metadata can be overridden.

    The ContextVar mechanism in dispatch() already propagates the trace
    automatically for most cases; use child_context() when you need the
    explicit form (e.g. for documentation clarity or override of capabilities).

    Example::

        def _handle_flow_run(payload, context):
            ctx = child_context(context, capabilities=["memory.read"])
            return get_dispatcher().dispatch("sys.v1.memory.read", {}, ctx)

    **AUTHORITY-VALUE-1 — a child must narrow, never widen.** ``capabilities`` is a
    *request*, and the parent's grant is the ceiling: asking for something the parent does
    not hold is escalation, not delegation. ``mint_token`` already enforces exactly this for
    delegated runs (``capability_ceiling`` — *"a delegate never receives more than the
    intersection of the parent's grant and its own registered capabilities"*); this path was
    left conventional and inherits or widens whatever it is handed.

    The clamp is **ON by default since 2026-08-19** (``AINDY_CHILD_CONTEXT_CLAMP=0`` restores
    the permissive behaviour). It shipped opt-in because it looked like it would deny a working
    app call; measuring that claim showed 18 of 19 widening callers unregistered and the one
    live caller degrading into an existing fallback. The paragraph below records the original
    reasoning, which was right about the mechanic and wrong about the consequence — it is not
    the two-line change it looks like. `aindy-apps-monolith`'s ``_dispatch_owner_syscall``
    builds a child granting the *nested* syscall's capability, while
    ``_resolve_dispatch_capabilities`` grants the parent **exactly the outer syscall's own
    capability** — so clamping intersects to the empty set and denies a call that works
    today. Enabling this without fixing that caller breaks the app's automation syscalls.

    **A widening is logged either way.** With the flag off nothing changes except a WARNING,
    which is the point: the real exposure has never been measured, and a boundary should not
    be tightened on an argument when it can be tightened on a count instead.
    """
    requested = list(capabilities) if capabilities is not None else list(parent.capabilities)
    ceiling = set(parent.capabilities)
    widened = [c for c in requested if c not in ceiling]

    if widened:
        if _child_context_clamp_enabled():
            requested = [c for c in requested if c in ceiling]
            logger.warning(
                "[SyscallContext] child_context CLAMPED: dropped %s (not held by parent); "
                "child grant is now %s",
                sorted(widened),
                sorted(requested),
            )
        else:
            logger.warning(
                "[SyscallContext] child_context WIDENED authority: %s not held by parent "
                "(granted anyway — AUTHORITY-VALUE-1, set AINDY_CHILD_CONTEXT_CLAMP=1 to "
                "deny). Parent held %s",
                sorted(widened),
                sorted(ceiling),
            )

    return SyscallContext(
        execution_unit_id=parent.execution_unit_id,
        user_id=parent.user_id,
        capabilities=requested,
        trace_id=parent.trace_id,
        memory_context=list(parent.memory_context),
        metadata=metadata if metadata is not None else dict(parent.metadata),
    )

