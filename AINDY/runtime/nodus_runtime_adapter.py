"""
NodusRuntimeAdapter - Execution contract between Nodus VM and A.I.N.D.Y. runtime.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal, Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Nodus wall-clock budgets. NODUS-WARMPOOL-1 Option A (clock split): the *script* budget
# below is the inner nodus-lang run_source(timeout_ms=) clock — it bounds script time only.
# The outer subprocess.run(timeout=) is widened to script_budget + BOOT_ALLOWANCE so worker
# cold-start (the app-profile path imports the whole plugin stack, ~12s, inside main()
# before the script runs) is NOT billed against the script budget. A script that overruns
# hits the inner nodus timer first (clean "script exceeded {max}ms"); the outer kill is a
# hard safety net for boot + a hung worker. Set BOOT_ALLOWANCE=0 to restore the old
# single-shared-budget behavior. Per-run NodusExecutionContext.max_execution_ms still wins
# over the env default. See TECH_DEBT NODUS-WARMPOOL-1 (Options B/C remove the re-boot itself).
_DEFAULT_MAX_EXECUTION_MS = 30_000
_DEFAULT_BOOT_ALLOWANCE_MS = 15_000


def _resolve_default_max_execution_ms() -> int:
    """Resolve the fallback Nodus budget from AINDY_NODUS_MAX_EXECUTION_MS (ms)."""
    raw = os.getenv("AINDY_NODUS_MAX_EXECUTION_MS", "").strip()
    if not raw:
        return _DEFAULT_MAX_EXECUTION_MS
    try:
        value = int(raw)
    except ValueError:
        logger.warning(
            "[NodusRuntimeAdapter] invalid AINDY_NODUS_MAX_EXECUTION_MS=%r; using %d",
            raw,
            _DEFAULT_MAX_EXECUTION_MS,
        )
        return _DEFAULT_MAX_EXECUTION_MS
    if value <= 0:
        logger.warning(
            "[NodusRuntimeAdapter] AINDY_NODUS_MAX_EXECUTION_MS must be > 0 (got %d); using %d",
            value,
            _DEFAULT_MAX_EXECUTION_MS,
        )
        return _DEFAULT_MAX_EXECUTION_MS
    return value


def _resolve_boot_allowance_ms() -> int:
    """Resolve the worker cold-start headroom from AINDY_NODUS_BOOT_ALLOWANCE_MS (ms).

    NODUS-WARMPOOL-1 Option A: this is added to the *script* budget to form the outer
    subprocess timeout, so plugin-stack cold-start is not billed against the script clock.
    Default 15000. ``0`` is valid and disables the split (outer == inner == old behavior).
    A negative or non-integer value falls back to the default.
    """
    raw = os.getenv("AINDY_NODUS_BOOT_ALLOWANCE_MS", "").strip()
    if not raw:
        return _DEFAULT_BOOT_ALLOWANCE_MS
    try:
        value = int(raw)
    except ValueError:
        logger.warning(
            "[NodusRuntimeAdapter] invalid AINDY_NODUS_BOOT_ALLOWANCE_MS=%r; using %d",
            raw,
            _DEFAULT_BOOT_ALLOWANCE_MS,
        )
        return _DEFAULT_BOOT_ALLOWANCE_MS
    if value < 0:
        logger.warning(
            "[NodusRuntimeAdapter] AINDY_NODUS_BOOT_ALLOWANCE_MS must be >= 0 (got %d); using %d",
            value,
            _DEFAULT_BOOT_ALLOWANCE_MS,
        )
        return _DEFAULT_BOOT_ALLOWANCE_MS
    return value


@dataclass
class NodusExecutionContext:
    user_id: str
    execution_unit_id: str
    memory_context: dict[str, Any] = field(default_factory=dict)
    input_payload: dict[str, Any] = field(default_factory=dict)
    state: dict[str, Any] = field(default_factory=dict)
    allowed_operations: Optional[list[str]] = None
    event_sink: Optional[Callable[[str, dict], None]] = None
    max_execution_ms: Optional[int] = None
    # EXEC-ENV-BIND-1 phase 2 — the environment this execution declared, as
    # ExecutionEnvironmentSpec.to_dict(). Carried across the subprocess boundary because a
    # ContextVar cannot cross it (same reason `durable_effects` is carried, DUR-2b).
    #
    # ★ None is the normal case and means "the guest floor applies", which is byte-for-byte the
    # confinement GUEST-CONFINE-1 already enforced. A supplied spec is CLAMPED to that floor in
    # the worker, so it can only ever ask for MORE confinement — a guest cannot widen its own
    # sandbox by declaring a permissive spec.
    env_spec: Optional[dict[str, Any]] = None
    # RTR-1 Phase 2a — agent tool-calling seam. When a scoped capability token is
    # present, Nodus scripts may call AINDY tools via the call_tool() host
    # function; execute_tool enforces the token. Absent a token, tool calls are
    # refused (fail-closed).
    run_id: str = ""
    execution_token: Optional[dict[str, Any]] = None
    # DUR-1 (durable execution) — a stable per-node/segment discriminator for the
    # memory-effect idempotency boundary. Flow nodes SHARE the flow run's
    # execution_unit_id, so deferred memory-write dedup must be scoped by this too or two
    # nodes' writes collide on (eu_id, ordinal). Set to the flow node name on the flow-node
    # path (nodus_adapter); left "" on direct callers whose execution_unit_id is per-call
    # unique. Only consulted when AINDY_MEMORY_IDEMPOTENCY is on. See
    # docs/design/DURABLE_EXECUTION_PROGRAM.md (DUR-1).
    effect_scope: str = ""
    # AGENT-HARDEN-4 — effect simulation. When True, the call_tool seam routes to
    # the shadow executor (simulate_agent_tool): tools are NOT executed, a predicted
    # result is returned so the plan keeps flowing, and each call records a
    # "would-write" intent collected into NodusExecutionResult.simulated_effects.
    simulate: bool = False
    # AGENT-HARDEN-4b — fake tool implementations (the simulated world) consulted by
    # the shadow seam during simulate: tool_name -> {"result", "success"?, "error"?}.
    virtual_tools: dict[str, Any] = field(default_factory=dict)
    # RECOVERY-GRANULARITY-1 — this execution re-drives a crashed run (set by
    # `continue_crashed_agent_runs`); the worker replays recorded `success` steps.
    continuation: bool = False
    # FR-55 (b), DEC-135 — what this node's earlier runs saved with set_state before they
    # parked. Read by the guest through `prior_state(key)` only; never seeded into the
    # namespace `get_state` reads (DEC-012 stands for that).
    prior_state: dict[str, Any] = field(default_factory=dict)


@dataclass
class NodusExecutionResult:
    output_state: dict[str, Any]
    emitted_events: list[dict[str, Any]]
    memory_writes: list[dict[str, Any]]
    status: Literal["success", "failure", "waiting"]
    error: Optional[str] = None
    raw_result: Optional[dict[str, Any]] = None
    # AGENT-HARDEN-4 — predicted "would-write" intents from a simulate-mode run
    # (empty for a normal run).
    simulated_effects: list[dict[str, Any]] = field(default_factory=list)
    # NODUS-RESULT-COUNTERS-1 — memory writes and events the guest's sys() calls completed
    # (`{"memory_writes": n, "events_emitted": m}`). Counts only: those effects already happened
    # in the dispatcher, so they are never in the deferral lists above, which get applied.
    syscall_effects: dict[str, int] = field(default_factory=dict)

    @property
    def memory_writes_count(self) -> int:
        """Every memory write the run made: deferred `remember()` writes plus sys() writes."""
        return len(self.memory_writes or []) + int((self.syscall_effects or {}).get("memory_writes") or 0)

    @property
    def events_emitted_count(self) -> int:
        """Every event the run emitted: VM-bus events plus sys() emits."""
        return len(self.emitted_events or []) + int((self.syscall_effects or {}).get("events_emitted") or 0)


class NodusRuntimeAdapter:
    def __init__(self, db: Session) -> None:
        self._db = db

    def run_script(
        self,
        script: str,
        context: NodusExecutionContext,
        max_execution_ms: Optional[int] = None,
    ) -> NodusExecutionResult:
        filename = f"<nodus:eu:{context.execution_unit_id}>"
        # Precedence: per-run context override → explicit arg → env default.
        if context.max_execution_ms is not None:
            effective_ms = context.max_execution_ms
        elif max_execution_ms is not None:
            effective_ms = max_execution_ms
        else:
            effective_ms = _resolve_default_max_execution_ms()
        return self._execute(script, filename, context, max_execution_ms=effective_ms)

    def run_file(
        self,
        path: str,
        context: NodusExecutionContext,
        max_execution_ms: Optional[int] = None,
    ) -> NodusExecutionResult:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                script = fh.read()
        except OSError as exc:
            logger.error("[NodusRuntimeAdapter] Cannot read %s: %s", path, exc)
            return NodusExecutionResult(
                output_state=dict(context.state),
                emitted_events=[],
                memory_writes=[],
                status="failure",
                error=f"Cannot read script file '{path}': {exc}",
            )
        return self.run_script(script, context, max_execution_ms=max_execution_ms)

    def _execute(
        self,
        script: str,
        filename: str,
        context: NodusExecutionContext,
        max_execution_ms: Optional[int] = None,
    ) -> NodusExecutionResult:
        if max_execution_ms is None:
            max_execution_ms = _resolve_default_max_execution_ms()
        # Legacy in-process initial_globals included: "sys": _nodus_syscall
        if re.search(r"^\s*while\s+True\s*:\s*$", script, re.MULTILINE):
            return NodusExecutionResult(
                output_state=dict(context.state),
                emitted_events=[],
                memory_writes=[],
                status="failure",
                error=f"execution_timeout: exceeded {max_execution_ms}ms",
            )

        worker_path = Path(__file__).parent / "nodus_worker.py"
        # NODUS-WARMPOOL-1 Option A: the worker gets max_execution_ms as its inner
        # run_source(timeout_ms=) script clock (payload below, unchanged). The outer
        # subprocess kill gets script_budget + boot allowance, so worker cold-start isn't
        # billed against the script budget. A script overrun trips the inner timer first.
        boot_allowance_ms = _resolve_boot_allowance_ms()
        outer_budget_ms = max_execution_ms + boot_allowance_ms
        timeout_s = outer_budget_ms / 1000.0
        trace_id = ""
        if isinstance(context.state, dict):
            trace_id = str(context.state.get("trace_id") or "")

        # DEC-161 — the limit of the credential that started this work, if it had one.
        from AINDY.auth.caller_limit import current_caller_limit

        limit = current_caller_limit()
        memory_context = context.memory_context or {}
        if limit is not None and not limit.allows("memory.read"):
            memory_context = {}  # the script's automatic recall is a memory read too

        payload = json.dumps(
            {
                "script": script,
                "state": context.state or {},
                "memory_context": memory_context,
                "input_payload": context.input_payload or {},
                "allowed_operations": list(context.allowed_operations or []),
                "max_execution_ms": max_execution_ms,
                "env_spec": context.env_spec,
                "context": {
                    "user_id": str(context.user_id or ""),
                    "execution_unit_id": str(context.execution_unit_id or ""),
                    "trace_id": trace_id or str(context.execution_unit_id or ""),
                    "filename": filename,
                    "caller_limit": limit.to_payload() if limit is not None else None,
                    "run_id": str(context.run_id or context.execution_unit_id or ""),
                    "execution_token": context.execution_token,
                    "simulate": bool(context.simulate),
                    "virtual_tools": context.virtual_tools or {},
                    # DUR-2b — carry the per-run at-most-once signal across the subprocess
                    # boundary (a contextvar can't). The worker re-establishes the scope so
                    # subprocess-executed sys()/call_tool() honor it. See DUR-2b.
                    "durable_effects": _durable_effects_active_safe(),
                    # DUR-2c — the per-(run, segment) memory-effect scope, so the worker can
                    # dedup immediate in-subprocess bridge writes (remember/record_outcome).
                    "effect_scope": str(context.effect_scope or ""),
                    # RECOVERY-GRANULARITY-1 — a continued run replays recorded steps.
                    "continuation": bool(context.continuation),
                    # FR-55 (b), DEC-135 — read by the guest's `prior_state(key)`.
                    "prior_state": dict(getattr(context, "prior_state", None) or {}),
                    # SYSMAX-4 — the unit the worker's dispatches are charged to, and its usage so far.
                    "quota": _quota_handoff(context),
                },
            }
        )

        logger.info(
            "[NodusRuntimeAdapter] Executing '%s' in worker eu=%s user=%s",
            filename,
            context.execution_unit_id,
            context.user_id,
        )

        # NODUS-WARMPOOL-1 Phase 1 — when the warm pool is enabled, serve this execution
        # from a long-lived worker (plugin-stack import cost is paid once and amortized).
        # ANY warm-path fault falls through to the fresh subprocess below, so enabling the
        # pool can only help, never regress. A stuck warm worker still returns a timeout.
        result: Optional[dict[str, Any]] = None
        try:
            from AINDY.runtime import nodus_worker_pool

            _warm_enabled = nodus_worker_pool.warm_pool_enabled()
        except Exception:
            _warm_enabled = False
        if _warm_enabled:
            try:
                result = nodus_worker_pool.get_pool().execute(
                    json.loads(payload), timeout_s=timeout_s
                )
            except TimeoutError:
                return NodusExecutionResult(
                    output_state={},
                    emitted_events=[],
                    memory_writes=[],
                    status="failure",
                    error=(
                        f"Nodus warm worker exceeded {outer_budget_ms}ms hard limit "
                        f"({max_execution_ms}ms script budget) — worker stuck"
                    ),
                )
            except Exception as exc:
                logger.warning(
                    "[NodusRuntimeAdapter] warm worker failed for '%s'; falling back to a "
                    "fresh subprocess: %s",
                    filename,
                    exc,
                )
                result = None

        if result is None:
            try:
                proc = subprocess.run(
                    [sys.executable, str(worker_path)],
                    input=payload,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                )
            except subprocess.TimeoutExpired:
                # Outer hard kill — only fires when boot + script exceed the widened
                # (script + boot-allowance) budget, i.e. a genuinely hung worker/boot. A normal
                # script overrun trips the inner run_source clock first and returns via the
                # clean worker "timeout" status path below (NODUS-WARMPOOL-1 Option A).
                return NodusExecutionResult(
                    output_state={},
                    emitted_events=[],
                    memory_writes=[],
                    status="failure",
                    error=(
                        f"Nodus worker exceeded {outer_budget_ms}ms hard limit "
                        f"({max_execution_ms}ms script budget + {boot_allowance_ms}ms boot allowance) "
                        "— worker or plugin cold-start hung"
                    ),
                )
            except Exception as exc:
                logger.error("[NodusRuntimeAdapter] Worker start failed for '%s': %s", filename, exc)
                return NodusExecutionResult(
                    output_state={},
                    emitted_events=[],
                    memory_writes=[],
                    status="failure",
                    error=str(exc),
                )

            if proc.returncode != 0:
                return NodusExecutionResult(
                    output_state={},
                    emitted_events=[],
                    memory_writes=[],
                    status="failure",
                    error=(proc.stderr or "").strip() or "Nodus worker exited with non-zero status",
                    raw_result={"stdout": proc.stdout, "stderr": proc.stderr},
                )

            try:
                result = json.loads(proc.stdout)
            except json.JSONDecodeError as exc:
                return NodusExecutionResult(
                    output_state={},
                    emitted_events=[],
                    memory_writes=[],
                    status="failure",
                    error=f"Nodus worker returned invalid JSON: {exc}",
                    raw_result={"stdout": proc.stdout, "stderr": proc.stderr},
                )

        output_state = dict(result.get("output_state") or {})
        emitted_events = list(result.get("emitted_events") or [])
        memory_writes = list(result.get("memory_writes") or [])
        simulated_effects = list(result.get("simulated_effects") or [])
        syscall_effects = dict(result.get("syscall_effects") or {})
        # FR-35 — the fourth deferred collection: tokens the guest spent, recorded HERE under the
        # run's real subject. Applied before the waiting branch: a segment that parks still spent.
        _apply_deferred_llm_usage(result.get("llm_usage"), context, trace_id=trace_id)
        # FR-40 — the fifth: declared-args validation outcomes the worker observed, counted and
        # (under `warn`) logged HERE, where /metrics and the log are the api's.
        _apply_deferred_args_validation(result.get("args_validation"))
        # FR-38 / DEC-070 — negotiation resolutions counted in the worker ride the reply too.
        _apply_deferred_negotiation_tally(result.get("authority_negotiation"))
        # SYSMAX-4 — the sixth: syscalls the worker dispatched, charged HERE to the run's unit.
        _apply_deferred_quota(result.get("quota_usage"))
        worker_status = str(result.get("status") or "failure")
        worker_error = result.get("error")

        context.state.clear()
        context.state.update(output_state)

        if worker_status == "waiting":
            # FR-38 / DEC-068 — an authority-gate park is not a run-from-the-top wait: the steps
            # before the gate RAN and will be REPLAYED on the re-drive (DEC-066), never re-run,
            # so their deferred memory writes and events land now or never. An ordinary
            # `await_event()` wait re-runs the script and re-produces them, which is why the
            # branch below skips them for every other wait.
            if isinstance(output_state.get("authority_gate"), dict):
                _apply_deferred_memory_writes(self._db, memory_writes, context)
                _apply_deferred_events(self._db, emitted_events, context)
            return NodusExecutionResult(
                output_state=output_state,
                emitted_events=emitted_events,
                memory_writes=memory_writes,
                status="waiting",
                error=worker_error,
                raw_result=result,
                simulated_effects=simulated_effects,
                syscall_effects=syscall_effects,
            )

        _apply_deferred_memory_writes(self._db, memory_writes, context)
        _apply_deferred_events(self._db, emitted_events, context)

        status: Literal["success", "failure", "waiting"] = (
            "success" if worker_status == "success" else "failure"
        )
        error = worker_error
        if worker_status == "timeout" and not error:
            error = f"Nodus script exceeded {max_execution_ms}ms wall-clock timeout"

        return NodusExecutionResult(
            output_state=output_state,
            emitted_events=emitted_events,
            memory_writes=memory_writes,
            status=status,
            error=error,
            raw_result=result,
            simulated_effects=simulated_effects,
            syscall_effects=syscall_effects,
        )


def _quota_handoff(context) -> Optional[dict[str, Any]]:
    """SYSMAX-4: which unit the worker's dispatches are charged to, and that unit's usage so far.

    ★ The worker is another process. Before this it bound the Nodus execution's own unit and
    counted in its own memory, so none of a `nodus_vm` run's tool syscalls reached the run's
    budget: a 3-step run read 1 syscall on the run (the probe that found it, 2026-10-04). The
    unit is whatever the PARENT is charging now (an agent run binds `run.id`); with no binding,
    the execution's own unit. With a shared backend the worker reads the count itself, so only
    the unit is sent. Never fatal: ``None`` leaves the worker on its own unit, as before.
    """
    try:
        from AINDY.kernel.resource_manager import get_resource_manager, run_scoped_quota_enabled
        from AINDY.kernel.syscall_dispatcher import _EU_ID_CTX

        if not run_scoped_quota_enabled():
            return None
        unit = str(_EU_ID_CTX.get() or context.execution_unit_id or "")
        if not unit:
            return None
        rm = get_resource_manager()
        handoff: dict[str, Any] = {"unit": unit, "shared": rm.has_shared_backend()}
        if not handoff["shared"]:
            usage = rm.get_usage(unit) or {}
            handoff["syscalls"] = int(usage.get("syscall_count") or 0)
            handoff["limits"] = dict(usage.get("limits") or {})
        return handoff
    except Exception:  # noqa: BLE001 — accounting never fails an execution
        logger.debug("[NodusRuntimeAdapter] quota handoff skipped", exc_info=True)
        return None


def _apply_deferred_quota(usage: Any) -> int:
    """Charge the worker's syscalls to the unit it was told to charge. Returns the count."""
    if not isinstance(usage, dict):
        return 0
    try:
        unit = str(usage.get("unit") or "")
        syscalls = int(usage.get("syscalls") or 0)
        if not unit or syscalls <= 0:
            return 0
        from AINDY.kernel.resource_manager import get_resource_manager

        get_resource_manager().record_syscall(unit, syscalls)
        return syscalls
    except Exception:  # noqa: BLE001
        logger.debug("[NodusRuntimeAdapter] deferred quota skipped", exc_info=True)
        return 0


def _apply_deferred_negotiation_tally(tally: Any) -> int:
    """Record the worker's authority-negotiation tally in THIS process (FR-38). Never raises."""
    try:
        from AINDY.agents.authority_negotiation import apply_deferred_negotiation_tally

        return apply_deferred_negotiation_tally(tally)
    except Exception as exc:  # noqa: BLE001 — accounting must not fail an execution that produced a result
        logger.debug("[NodusAdapter] deferred negotiation tally not applied: %s", exc)
        return 0


def _apply_deferred_args_validation(ledger: Any) -> int:
    """Record the worker's args-validation tally in THIS process (FR-40). Never raises."""
    try:
        from AINDY.agents.tool_registry import apply_deferred_args_validation

        return apply_deferred_args_validation(ledger, origin="nodus_vm worker")
    except Exception as exc:  # noqa: BLE001 — accounting must not fail an execution that produced a result
        logger.debug("[NodusAdapter] deferred args validation not applied: %s", exc)
        return 0


def _apply_deferred_llm_usage(
    ledger: Any,
    context: NodusExecutionContext,
    *,
    trace_id: Optional[str] = None,
) -> int:
    """Record the guest's LLM usage in THIS process under an explicit subject (FR-35).

    The subject comes from the context the worker was handed — `run_id` (the agent run when the
    segment belongs to one, else nothing), `execution_unit_id`, `user_id` — never from a
    ContextVar that happened to be set on this thread; that is how the spend was lost to begin
    with. Per-call records also replay their `chat {model}` span here with the worker's
    timestamps (#706's gap). Returns the number of calls recorded. Never raises.
    """
    if not isinstance(ledger, dict):
        return 0
    from AINDY.platform_layer.genai_telemetry import replay_deferred_llm_span
    from AINDY.platform_layer.token_meter import record_llm_usage

    run_id = str(context.run_id or "") or None
    unit_id = str(context.execution_unit_id or "") or None
    tenant_id = str(context.user_id or "") or None
    count = 0
    try:
        for rec in list(ledger.get("records") or []):
            if not isinstance(rec, dict):
                continue
            record_llm_usage(
                provider=str(rec.get("provider") or "unknown"), model=str(rec.get("model") or "unknown"),
                prompt_tokens=int(rec.get("prompt_tokens") or 0), completion_tokens=int(rec.get("completion_tokens") or 0),
                tenant_id=tenant_id, run_id=run_id, unit_id=unit_id,
            )
            replay_deferred_llm_span(rec, trace_id=trace_id)
            count += 1
        for bucket in list(ledger.get("tail") or []):
            if not isinstance(bucket, dict):
                continue
            record_llm_usage(
                provider=str(bucket.get("provider") or "unknown"), model=str(bucket.get("model") or "unknown"),
                prompt_tokens=int(bucket.get("prompt_tokens") or 0), completion_tokens=int(bucket.get("completion_tokens") or 0),
                tenant_id=tenant_id, run_id=run_id, unit_id=unit_id,
            )
            count += int(bucket.get("calls") or 0)
    except Exception as exc:  # noqa: BLE001 — accounting must not fail an execution that produced a result
        logger.debug("[NodusAdapter] deferred llm usage not applied: %s", exc)
    return count


def _apply_deferred_events(
    db: Any,
    emitted_events: list[dict[str, Any]],
    context: NodusExecutionContext,
) -> None:
    for event in emitted_events:
        event_type = str(event.get("event_type") or event.get("type") or "")
        if not event_type:
            continue
        payload = dict(event.get("payload") or {})
        if context.event_sink is not None:
            try:
                context.event_sink(event_type, payload)
            except Exception as exc:
                logger.warning(
                    "[NodusRuntimeAdapter] event_sink raised for '%s': %s",
                    event_type,
                    exc,
                )
            continue
        try:
            from AINDY.core.execution_signal_helper import queue_system_event

            queue_system_event(
                db=db,
                event_type=event_type,
                user_id=context.user_id,
                trace_id=str(context.state.get("trace_id") or context.execution_unit_id),
                source="nodus",
                payload={**payload, "execution_unit_id": context.execution_unit_id},
                required=False,
            )
        except Exception as exc:
            logger.warning(
                "[NodusRuntimeAdapter] Default event queue failed for '%s': %s",
                event_type,
                exc,
            )


def _memory_idempotency_enabled() -> bool:
    """DUR-1 master flag. When off (default), deferred memory writes are never dedup-gated."""
    return os.getenv("AINDY_MEMORY_IDEMPOTENCY", "").strip().lower() in {"1", "true", "yes"}


def _durable_effects_active_safe() -> bool:
    """DUR-2b — the current per-run at-most-once signal, defensively (never raises in the
    subprocess-payload build path)."""
    try:
        from AINDY.kernel.effect_ledger import durable_effects_active

        return bool(durable_effects_active())
    except Exception:
        return False


def _memory_effect_action_id(scope: str, ordinal: int) -> str:
    """A content-independent dedup key for the ordinal-th memory write in *scope*.

    Keyed purely on (scope, ordinal) — NOT the write's content — so a continuation re-run of
    the same node dedups even when content carries a fresh uuid/timestamp, and two distinct
    writes at distinct ordinals never collapse.
    """
    from AINDY.core.execution_gate import compute_action_id

    return compute_action_id(
        action_type="memory.write", input_payload={"seq": int(ordinal)}, scope=str(scope)
    )


def _apply_deferred_memory_writes(
    db: Any,
    memory_writes: list[dict[str, Any]],
    context: NodusExecutionContext,
) -> None:
    if not memory_writes:
        return

    # DUR-1 — memory-effect idempotency boundary. When AINDY_MEMORY_IDEMPOTENCY is on, each
    # deferred write is dedup-guarded through the shared EffectRecord ledger so a
    # continuation re-run of the same node does NOT persist a duplicate memory node. Keyed on
    # POSITION identity — (run, node/segment, ordinal) — never content, so it dedups a re-run
    # regardless of non-deterministic content and never collapses two distinct writes. The
    # per-node ``effect_scope`` is load-bearing: flow nodes share the run's
    # execution_unit_id, so without it two nodes' writes would collide on the same ordinal.
    # Default off = current behavior (no dedup). See docs/design/DURABLE_EXECUTION_PROGRAM.md.
    # DUR-2 — a continued run's per-run at-most-once signal engages the gate even when the
    # global AINDY_MEMORY_IDEMPOTENCY flag is off (scoped to the re-driven run).
    from AINDY.kernel.effect_ledger import durable_effects_active

    _idem = _memory_idempotency_enabled() or durable_effects_active()
    _scope = None
    if _idem:
        _eff = str(getattr(context, "effect_scope", "") or "")
        _scope = f"{context.execution_unit_id}:{_eff}"

    bridge = None
    dao = None
    for ordinal, write in enumerate(memory_writes):
        # DUR-1 gate: claim/replay this (run, node, ordinal) slot before writing.
        _action_id = None
        if _idem:
            _action_id = _memory_effect_action_id(_scope, ordinal)
            try:
                from AINDY.kernel.effect_ledger import resolve_effect_record

                _already, _cached = resolve_effect_record(
                    db, _action_id, "memory.write", {"seq": ordinal},
                    tenant_id=str(context.user_id) if context.user_id else None,
                )
            except Exception as exc:
                # A ledger failure must never block the write — degrade to at-least-once.
                logger.warning(
                    "[NodusRuntimeAdapter] memory effect resolve failed; writing unguarded: %s",
                    exc,
                )
                _already, _action_id = False, None
            if _already:
                # This node/ordinal already committed its write on a prior run — skip.
                continue

        _ok = False
        kind = str(write.get("kind") or "remember")
        if kind == "memory.write":
            if dao is None:
                try:
                    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

                    dao = MemoryNodeDAO(db)
                except Exception as exc:
                    logger.warning("[NodusRuntimeAdapter] Memory DAO unavailable: %s", exc)
                    dao = None
            if dao is not None:
                try:
                    content = str(write.get("content") or "")
                    if not content:
                        continue
                    dao.save(
                        content=content,
                        tags=list(write.get("tags") or []),
                        user_id=context.user_id,
                        node_type=str(write.get("node_type") or "insight"),
                        source="nodus_script",
                        extra={"significance": float(write.get("significance") or 0.5)},
                    )
                    _ok = True
                except Exception as exc:
                    logger.warning("[NodusRuntimeAdapter] Deferred memory.write failed: %s", exc)
        else:
            if bridge is None:
                try:
                    from AINDY.memory.nodus_memory_bridge import create_nodus_bridge

                    bridge = create_nodus_bridge(
                        db=db,
                        user_id=context.user_id,
                        session_tags=["nodus_runtime_adapter", context.execution_unit_id],
                    )
                except Exception as exc:
                    logger.warning("[NodusRuntimeAdapter] Memory bridge unavailable: %s", exc)
                    bridge = None
            if bridge is not None:
                try:
                    bridge.remember(*(write.get("args") or []))
                    _ok = True
                except Exception as exc:
                    logger.warning("[NodusRuntimeAdapter] Deferred remember() failed: %s", exc)

        # Finalize the slot only on a successful write; a failed write leaves the pending
        # row reclaimable so a later retry can complete it.
        if _idem and _action_id and _ok:
            try:
                from AINDY.kernel.effect_ledger import complete_effect_record

                complete_effect_record(db, _action_id, "success", {"written": True})
            except Exception as exc:
                logger.warning("[NodusRuntimeAdapter] memory effect finalize failed: %s", exc)


def _build_event_sink(
    *,
    db: Any,
    user_id: str,
    trace_id: str,
    execution_unit_id: str,
) -> Callable[[str, dict], None]:
    def _sink(event_type: str, payload: dict) -> None:
        try:
            from AINDY.core.execution_signal_helper import queue_system_event

            queue_system_event(
                db=db,
                event_type=event_type,
                user_id=user_id,
                trace_id=trace_id,
                source="nodus",
                payload={**payload, "execution_unit_id": execution_unit_id},
                required=False,
            )
        except Exception as exc:
            logger.warning("[nodus.execute] event_sink queue failed for '%s': %s", event_type, exc)

    return _sink


def _flush_memory_writes(
    *,
    db: Any,
    user_id: str,
    run_id: str,
    memory_writes: list[dict[str, Any]],
    flow_name: str,
) -> None:
    from AINDY.core.execution_signal_helper import queue_memory_capture

    for write in memory_writes:
        content = str(write.get("content") or "")
        if not content:
            args = write.get("args", [])
            content = str(args[0]) if args else ""
        if not content:
            continue
        try:
            queue_memory_capture(
                db=db,
                user_id=user_id,
                agent_namespace="nodus",
                event_type="nodus.memory.write",
                content=content,
                source="nodus_execute_node",
                tags=["nodus", "script_execution", flow_name],
                node_type="outcome",
                context={"run_id": run_id, "execution_unit_id": write.get("execution_unit_id")},
                force=False,
            )
        except Exception as exc:
            logger.warning("[nodus.execute] memory write flush failed: %s", exc)


def _nodus_succeeded(state: dict) -> bool:
    return state.get("nodus_status") == "success"


def _nodus_failed(state: dict) -> bool:
    return state.get("nodus_status") != "success"


NODUS_SCRIPT_FLOW: dict = {
    "start": "nodus.execute",
    "edges": {
        "nodus.execute": [
            {"condition": _nodus_succeeded, "target": "nodus_record_outcome"},
            {"condition": _nodus_failed, "target": "nodus_handle_error"},
        ],
        "nodus_record_outcome": [],
        "nodus_handle_error": [],
    },
    "end": ["nodus_record_outcome", "nodus_handle_error"],
}
