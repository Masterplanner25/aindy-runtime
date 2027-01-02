from __future__ import annotations

import atexit
import contextlib
import io
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import uuid
from dataclasses import replace
from typing import Any, Optional

# ★ This module had NO logger, and that is not an oversight to fix casually: the worker's
# STDOUT IS THE PROTOCOL CHANNEL — the adapter and the warm pool both parse it as JSON frames,
# so anything printed there corrupts the response. `logging` is safe because it never writes to
# stdout unless a handler is configured to; the default lands on stderr, which the pool sends to
# DEVNULL and the one-shot path captures. Never use `print()` in this module.
logger = logging.getLogger(__name__)

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

_STDLIB_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nodus", "stdlib"))

# NODUS-STDLIB-ROOT-1 — the guest's nodus `project_root`, one per worker process.
_guest_root_lock = threading.Lock()
_guest_root: Optional[tuple[int, str]] = None  # (creating pid, path)


def _remove_guest_root(pid: int, path: str) -> None:
    # A forked child inherits this handler; only the process that made the directory removes it.
    if os.getpid() == pid:
        shutil.rmtree(path, ignore_errors=True)


def _guest_project_root() -> str:
    """A writable directory holding the runtime's ``.nd`` modules, for ``NodusRuntime(project_root=)``.

    ★ ``project_root`` is where nodus resolves a bare ``import "memory"`` (``<root>/memory.nd``)
    AND where it WRITES its bytecode cache and ``deps.json`` on every module import, with no error
    handling. It used to be ``AINDY/nodus/stdlib`` itself, which in an installed runtime is
    site-packages: read-only for the Docker image's ``aindy`` user, so every guest ``import``
    (``std:strings``, ``std:json``, ``memory``) failed with ``[Errno 13] Permission denied:
    …/.nodus/cache``. Running as root it succeeded by writing into site-packages; in a checkout it
    wrote into the repo.

    So each worker process copies the ``.nd`` files once into its own temp directory and points
    nodus there. A guest cannot write it (its ``allowed_paths`` is its scratch root). One per
    process because nodus writes ``deps.json`` non-atomically: two workers sharing it would race.
    Nodus resolves only modules and the cache against this root; run state follows the cwd.
    """
    global _guest_root
    with _guest_root_lock:
        if _guest_root is not None and _guest_root[0] == os.getpid() and os.path.isdir(_guest_root[1]):
            return _guest_root[1]
        root = tempfile.mkdtemp(prefix="aindy-nodus-root-")
        if os.path.isdir(_STDLIB_DIR):
            for name in os.listdir(_STDLIB_DIR):
                if name.endswith(".nd"):
                    shutil.copy2(os.path.join(_STDLIB_DIR, name), os.path.join(root, name))
        atexit.register(_remove_guest_root, os.getpid(), root)
        _guest_root = (os.getpid(), root)
        return root


class _AwaitHalt(Exception):
    """Raised INSIDE the guest by `await_event()` to stop the script at the call.

    ★ It never reaches the worker: nodus 5.13 converts a host-function exception into an
    ``{"ok": False, "errors": [...]}`` result (measured 2026-09-16 — DEC-017). That is fine, and
    it is the whole design: `await_event` sets the three wait keys BEFORE raising, and `run_one`
    checks ``nodus_wait_requested`` before it looks at ``ok``, so the run is reported ``waiting``
    with the script halted exactly where it asked. The raise is a halt, not a signal.

    This replaces ``WorkerWaitSignal``, which was the vestigial half of a design that assumed a
    host exception would propagate out of the guest — it cannot, on any nodus version, and its
    ``except`` branch was dead by construction (`GUEST-BUILTINS-DEAD-1`).
    """

    def __init__(self, event_type: str) -> None:
        self.event_type = event_type
        super().__init__(f"nodus.await_event:{event_type}")


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return str(value)


class DeferredMemoryBuiltins:
    def __init__(self, memory_context: dict[str, Any], user_id: str, execution_unit_id: str) -> None:
        self._memory_context = memory_context
        self._user_id = user_id
        self._execution_unit_id = execution_unit_id
        self._writes: list[dict[str, Any]] = []

    def recall(self, tags: Any = None, limit: int = 5, *_args: Any) -> list[dict[str, Any]]:
        nodes = list(self._memory_context.values()) if isinstance(self._memory_context, dict) else []
        if isinstance(tags, str):
            tags = [tags]
        if tags:
            tag_set = set(tags)
            nodes = [n for n in nodes if tag_set.intersection(set((n or {}).get("tags") or []))]
        return [_json_safe(n) for n in nodes[: max(1, int(limit or 1))]]

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        if not query:
            return []
        lowered = str(query).lower()
        nodes = list(self._memory_context.values()) if isinstance(self._memory_context, dict) else []
        matches = [n for n in nodes if lowered in str((n or {}).get("content") or "").lower()]
        return [_json_safe(n) for n in matches[: max(1, int(limit or 1))]]

    def write(
        self,
        content: str,
        tags: Any = None,
        node_type: str = "insight",
        significance: float = 0.5,
    ) -> dict[str, Any]:
        tags_list = [tags] if isinstance(tags, str) else list(tags or [])
        result = {
            "id": f"deferred-memory-{uuid.uuid4()}",
            "content": content,
            "tags": tags_list,
            "node_type": node_type,
            "significance": significance,
            "source": "nodus_script",
            "memory_type": "deferred",
        }
        self._writes.append(
            {
                "kind": "memory.write",
                "execution_unit_id": self._execution_unit_id,
                "user_id": self._user_id,
                "content": content,
                "tags": tags_list,
                "node_type": node_type,
                "significance": significance,
                "result": result,
                "args": [content, tags_list, node_type, significance],
            }
        )
        return result


def run_agent_tool(
    tool_name: str,
    args: Any,
    *,
    user_id: str,
    run_id: str,
    execution_token: Optional[dict],
    session_factory: Any = None,
    step_index: Optional[int] = None,
    continuation: bool = False,
    correlation_id: Optional[str] = None,
) -> dict[str, Any]:
    """Execute an AINDY agent tool from inside a Nodus run (RTR-1 Phase 2a seam).

    ★ RECOVERY-GRANULARITY-1 (DEC-063..066) — THIS seam is where a step becomes durable. It
    already holds a session for `execute_tool`; with a ``step_index`` (the compiler's third
    `call_tool` argument, absent for a hand-written script) it writes the `agent_steps` row for
    ``(run_id, step_index)`` as soon as the tool returns, on its own short-lived session,
    committed — BEFORE the segment's script returns and the parent checkpoints. A failed attempt
    writes a `failed` row that the next attempt overwrites; keyed on the plan index, a retry
    is the same row, never a new one. On a CONTINUED run (``continuation`` set by
    `continue_crashed_agent_runs` and carried in the worker context) a `success` row for the
    key is REPLAYED: the recorded result is returned with ``replayed: True`` and the tool does
    not run — no LLM call, no ledger record, no effect reaching the gate. A fresh run never
    replays; a `failed` row never replays. The write never breaks the call: a failure to record
    is logged and the live result still returns.

    This is the capability-enforced bridge from the Nodus VM to
    ``AINDY.agents.tool_registry.execute_tool``. It is registered as the
    ``call_tool(name, args)`` host function so a workflow step can run
    ``let r = call_tool("send_email", {to: "x"})``.

    Fail-closed: a scoped capability token is **required**; without one the call
    is refused (it never reaches the tool). With a token, ``execute_tool``
    enforces ``check_tool_capability`` (token validity/expiry/hash, granted
    tools, required capabilities ⊆ allowed). Returns the same
    ``{"success", "result", "error"}`` contract as ``execute_tool`` (with the
    result made JSON-safe so the Nodus script receives clean values).

    Note: the native ``action tool "x"`` workflow construct is NOT this seam — it
    lowers to nodus's built-in ``__action_tool`` (its own 4-tool stub, no
    capability enforcement) and cannot be overridden. Generated AINDY workflows
    must call ``call_tool(...)``.
    """
    if not execution_token:
        return {
            "success": False,
            "result": None,
            "error": "tool execution requires a capability token",
            # RETRY-CLASSIFY-1 — structural; the guest loop must not re-attempt it
            "failure_class": "permission",
        }
    # Everything below reads or writes `agent_steps` by `run_id`, which that table does not tie
    # to a user. The token is what ties them, so it is checked before any of it.
    from AINDY.agents.capability_service import token_binds_run

    if not token_binds_run(execution_token, run_id, user_id):
        return {
            "success": False,
            "result": None,
            "error": "the capability token does not belong to this run",
            "failure_class": "permission",
        }
    tool_args = dict(args) if isinstance(args, dict) else {}

    if session_factory is None:
        from AINDY.db.database import SessionLocal as session_factory

    keyed = step_index is not None and bool(run_id)
    if keyed and continuation:
        recorded = _read_recorded_step(session_factory, run_id, int(step_index))
        if recorded is not _NO_RECORD:
            status, result = recorded
            if status == "skipped":
                # DEC-069 — the operator skipped this step at the authority gate; the compiled
                # plan sees a success and advances, and the result says what happened.
                return {"success": True, "result": None, "error": None, "replayed": True,
                        "skipped": True, "authority_gate": _json_safe(result)}
            return {"success": True, "result": _json_safe(result), "error": None, "replayed": True}

    # ── FR-46 / DEC-074 — resolve step references BEFORE `execute_tool` ─────────────────
    # From the `agent_steps` rows this seam commits per step, never from guest state (which
    # forgets every earlier segment). A continued run's replayed step returned above, with the
    # args it originally resolved to recorded on its row. Unresolvable: the step fails `invalid`
    # and the tool never runs (DEC-075).
    from AINDY.agents.step_references import (
        contains_reference,
        lookup_from_agent_steps,
        reference_failure,
        resolve_step_references,
        step_references_enabled,
    )

    if step_references_enabled() and run_id and contains_reference(tool_args):
        _resolved, _ref_errors = resolve_step_references(
            tool_args, lookup_from_agent_steps(session_factory, run_id)
        )
        if _ref_errors:
            outcome = reference_failure(_ref_errors)
            if keyed:  # the plan's args as written: there was no call
                _record_step(session_factory, run_id, int(step_index), str(tool_name), tool_args, outcome, correlation_id)
            return outcome
        tool_args = _resolved

    from AINDY.agents.tool_registry import execute_tool

    # ── FR-38 / DEC-068..070 — the fifth denial site negotiates ─────────────────────────
    # `execute_tool`'s own `check_tool_capability` is where a nodus_vm step is refused: in this
    # process, before any adapter code. Ask the same question first, the way
    # `agent_execute_step` does on the other backend, and offer the same two recoveries: one
    # downgrade to a declared variant the token already grants (§4's bound), else — for a tool
    # that declared `on_denial="wait"` — a GATE the closure turns into a guest wait. Rebinding
    # `tool_name` grants nothing: `execute_tool` re-checks the variant at the chokepoint. Under
    # the flag only; off, a denial fails exactly as it always did. DEC-081: only a tool that
    # DECLARED a recovery is pre-checked; for any other, negotiation has nothing to offer, and a
    # pre-check would be a second `check_tool_capability` on every step for nothing.
    from AINDY.agents.authority_negotiation import authority_negotiation_enabled, declares_denial_recovery

    tool_name = str(tool_name)
    if authority_negotiation_enabled() and declares_denial_recovery(tool_name):
        gated = _negotiate_denial(
            session_factory, tool_name=tool_name, tool_args=tool_args, user_id=user_id,
            run_id=run_id, execution_token=execution_token, step_index=step_index,
            correlation_id=correlation_id,
        )
        if isinstance(gated, dict):
            return gated
        tool_name = gated

    db = session_factory()
    from AINDY.platform_layer.token_meter import llm_usage_tool_scope

    try:
        with llm_usage_tool_scope(tool_name):
            result = execute_tool(
                tool_name=str(tool_name),
                args=tool_args,
                user_id=user_id,
                db=db,
                run_id=run_id,
                execution_token=execution_token,
                # IDEM-14 / DEC-076 — the key is per step; a hand-written `call_tool(name, args)`
                # has no index and keeps the run scope
                step_index=int(step_index) if step_index is not None else None,
            )
    except Exception as exc:
        # RETRY-CLASSIFY-1 — the seam's own exception is un-classed; the fallback table decides
        outcome = {"success": False, "result": None, "error": str(exc), "failure_class": None}
        if keyed:
            _record_step(session_factory, run_id, int(step_index), str(tool_name), tool_args, outcome, correlation_id)
        return outcome
    finally:
        with contextlib.suppress(Exception):
            db.close()

    outcome = {
        "success": bool(result.get("success")),
        "result": _json_safe(result.get("result")),
        "error": result.get("error"),
        # RETRY-CLASSIFY-1 — the class `execute_tool` (or the tool) declared must reach the
        # guest: the compiled plan's `is_retryable_error(__result_N)` reads it. Found by FR-35's
        # admission test: this normalisation had DROPPED it on the nodus_vm backend, so a
        # cancelled / refused / budget-exceeded step was substring-classified in the guest
        # after all. Also `cancelled`, which the parent's loop reads.
        "failure_class": result.get("failure_class"),
        "cancelled": bool(result.get("cancelled", False)),
    }
    if keyed:
        _record_step(session_factory, run_id, int(step_index), str(tool_name), tool_args, outcome, correlation_id)
    return outcome


#: "No replayable row" — distinct from a success row whose recorded result is `None` (a tool
#: may legitimately return nothing; that step still replays).
_NO_RECORD = object()


#: The row statuses a CONTINUED run replays. DEC-066 said `success` only; DEC-069 (FR-38) adds
#: `skipped` — an operator's decision at the authority gate, written as the row the tool would
#: have written. A `failed` row still never replays.
_REPLAYABLE_STEP_STATUSES = frozenset({"success", "skipped"})


def _read_recorded_step(session_factory: Any, run_id: str, step_index: int) -> Any:
    """``(status, result)`` of a replayable row for ``(run_id, step_index)``, else `_NO_RECORD`.

    `success` and `skipped` replay (DEC-066, DEC-069). A read failure is `_NO_RECORD` — the step
    executes, which is the pre-change behaviour and the safe direction: re-running costs work,
    skipping a step that never succeeded costs correctness.
    """
    try:
        from AINDY.db.models import AgentStep
        from AINDY.runtime.nodus_adapter import _db_run_id

        db = session_factory()
        try:
            row = (
                db.query(AgentStep.status, AgentStep.result)
                .filter(AgentStep.run_id == _db_run_id(run_id), AgentStep.step_index == step_index)
                .first()
            )
        finally:
            with contextlib.suppress(Exception):
                db.close()
    except Exception as exc:  # noqa: BLE001 — fail towards executing
        logger.debug("[NodusWorker] step %s/%s unreadable, executing: %s", run_id, step_index, exc)
        return _NO_RECORD
    if row is None or str(row[0]) not in _REPLAYABLE_STEP_STATUSES:
        return _NO_RECORD
    return (str(row[0]), row[1])


def _record_step(
    session_factory: Any,
    run_id: str,
    step_index: int,
    tool_name: str,
    tool_args: dict,
    outcome: dict,
    correlation_id: Optional[str],
) -> None:
    """Upsert the `agent_steps` row for ``(run_id, step_index)`` and COMMIT it — the per-step
    durable write (DEC-063/064). Query-then-write: the table has no unique constraint on the
    pair (no schema change), and the seam is the only concurrent writer for a run's step.
    """
    try:
        from datetime import datetime, timezone

        from AINDY.db.models import AgentStep
        from AINDY.runtime.nodus_adapter import _db_run_id

        status = "success" if outcome.get("success") else "failed"
        db = session_factory()
        try:
            row = (
                db.query(AgentStep)
                .filter(AgentStep.run_id == _db_run_id(run_id), AgentStep.step_index == step_index)
                .first()
            )
            if row is None:
                row = AgentStep(run_id=_db_run_id(run_id), step_index=step_index, tool_name=tool_name)
                db.add(row)
            row.tool_name = tool_name
            row.tool_args = _json_safe(tool_args)
            row.status = status
            row.result = _json_safe(outcome.get("result"))
            row.error_message = outcome.get("error")
            row.executed_at = datetime.now(timezone.utc)
            if correlation_id and not row.correlation_id:
                row.correlation_id = str(correlation_id)
            db.commit()
        finally:
            with contextlib.suppress(Exception):
                db.close()
    except Exception as exc:  # noqa: BLE001 — recording must never break the call
        logger.warning("[NodusWorker] could not record step %s/%s: %s", run_id, step_index, exc)


def _negotiate_denial(
    session_factory: Any,
    *,
    tool_name: str,
    tool_args: dict,
    user_id: str,
    run_id: str,
    execution_token: dict,
    step_index: Optional[int],
    correlation_id: Optional[str],
) -> Any:
    """Return the tool to attempt (``tool_name`` or its granted variant), or a GATE outcome dict
    for the closure to park on. Never raises: any failure here is "attempt the tool as asked",
    which is the ordinary denial the chokepoint will produce."""
    try:
        from AINDY.agents.authority_negotiation import (
            OUTCOME_WAITING,
            build_authority_gate,
            count_gate_outcome,
            denial_gate_declared,
            negotiate_capability_denial,
        )
        from AINDY.agents.capability_service import check_tool_capability

        check = check_tool_capability(
            token=execution_token, run_id=run_id, user_id=user_id, tool_name=tool_name,
        )
        if check.get("ok"):
            return tool_name
        negotiation = negotiate_capability_denial(
            tool_name=tool_name, token=execution_token, run_id=run_id, user_id=user_id,
        )
        if negotiation.granted:
            _record_authority_event(
                session_factory, run_id=run_id, user_id=user_id, correlation_id=correlation_id,
                payload={
                    "step_index": step_index, "denied_tool": tool_name,
                    "denied_error": check.get("error"), "fallback_tool": negotiation.variant,
                    "outcome": negotiation.outcome,
                },
            )
            logger.warning(
                "[NodusWorker] step %s: capability denied for %s (%s); negotiated down to declared fallback %s",
                step_index, tool_name, check.get("error"), negotiation.variant,
            )
            return str(negotiation.variant)
        # A gate needs a step index to key the operator's decision on; a hand-written
        # `call_tool(name, args)` has none and takes the ordinary denial.
        if step_index is None or not denial_gate_declared(tool_name):
            return tool_name
        gate = build_authority_gate(
            step_index=int(step_index), tool_name=tool_name, denied_error=check.get("error"),
            negotiation_outcome=negotiation.outcome, variant=negotiation.variant,
        )
        gate["tool_args"] = _json_safe(tool_args)
        _record_authority_event(
            session_factory, run_id=run_id, user_id=user_id, correlation_id=correlation_id,
            payload={
                "step_index": int(step_index), "denied_tool": tool_name,
                "denied_error": check.get("error"), "fallback_tool": negotiation.variant,
                "outcome": OUTCOME_WAITING, "negotiation_outcome": negotiation.outcome,
            },
        )
        count_gate_outcome(OUTCOME_WAITING)
        return {
            "success": False, "result": None, "error": check.get("error"),
            "failure_class": "permission", "authority_gate": gate,
        }
    except Exception as exc:  # noqa: BLE001 — negotiation failing must degrade to the ordinary denial
        logger.debug("[NodusWorker] negotiation skipped for %s: %s", tool_name, exc)
        return tool_name


def _record_authority_event(
    session_factory: Any, *, run_id: str, user_id: str, correlation_id: Optional[str], payload: dict,
) -> None:
    """`AUTHORITY_NEGOTIATED`, written from the worker on its own short-lived session and
    committed (DEC-070) — the same pattern as `_record_step`. Never breaks the call."""
    try:
        from AINDY.core.execution_signal_helper import record_agent_event

        db = session_factory()
        try:
            record_agent_event(
                run_id=run_id, user_id=user_id, event_type="AUTHORITY_NEGOTIATED", db=db,
                correlation_id=correlation_id, payload=_json_safe(payload), required=False,
            )
            db.commit()
        finally:
            with contextlib.suppress(Exception):
                db.close()
    except Exception as exc:  # noqa: BLE001
        logger.warning("[NodusWorker] could not record AUTHORITY_NEGOTIATED for %s: %s", run_id, exc)


def _remember_factory(memory: DeferredMemoryBuiltins) -> Any:
    def _remember(*args: Any) -> dict[str, Any]:
        content = str(args[0]) if args else ""
        tags = args[1] if len(args) > 1 else None
        node_type = str(args[2]) if len(args) > 2 else "insight"
        significance = float(args[3]) if len(args) > 3 else 0.5
        result = memory.write(content, tags, node_type, significance)
        memory._writes[-1]["kind"] = "remember"
        memory._writes[-1]["args"] = [content, tags, node_type, significance]
        return result

    return _remember


_STD_SYS_GUARD_MESSAGE = (
    "std:sys is not routed to the AINDY syscall dispatcher under aindy-runtime — the "
    'idiomatic `import "std:sys"` resolves to nodus\'s in-process, ephemeral syscall stub '
    "(no capability enforcement, quota, idempotency, or persistence). Use the bare "
    '`sys("<name>", <payload>)` builtin instead.'
)


def _install_std_sys_guard() -> bool:
    """NODUS-SYS-SURFACE-1 — fail loud on the idiomatic `std:sys` path.

    A `.nd` script has two name-disjoint syscall surfaces: the bare ``sys(name, payload)``
    builtin AINDY registers (routes to ``dispatch_syscall`` — kernel, capabilities,
    Postgres), and nodus's native ``syscall`` builtin reached via ``import "std:sys"``
    (routes to ``nodus.services.syscall_runtime.call_syscall``, a hardcoded 4-syscall
    in-process ephemeral stub). The native path cannot be aliased to ``_sys_dispatch``:
    ``register_function`` forbids overriding a builtin, and the VM resolves native builtins
    before host functions. So convert the silent wrong-backend into an immediate, clear
    error by replacing the underlying ``call_syscall`` (``builtin_syscall`` re-imports it
    per call, so the module-attribute swap takes effect). Never raises during setup.

    Returns True if the guard was installed.
    """
    try:
        import nodus.services.syscall_runtime as _sr

        def _guard(name: Any, payload: Any, *, vm: Any = None) -> Any:
            raise RuntimeError(f"{_STD_SYS_GUARD_MESSAGE} (attempted syscall: {name!r})")

        _sr.call_syscall = _guard
        return True
    except Exception:
        return False


_COUNTED_SYSCALL_ACTIONS = {"memory.write": "memory_writes", "event.emit": "events_emitted"}


def _count_syscall_effect(counts: dict[str, int], name: Any, result: Any) -> None:
    """NODUS-RESULT-COUNTERS-1: count a guest sys() call that wrote memory or emitted an event.

    Only a `success` envelope counts. A `partial` or `unknown` one is not a completed write, and
    an `error` did nothing. Matched on the action, so any version (`sys.v1.`, `sys.v2.`) counts.
    Never raises: accounting must not fail a guest call.
    """
    try:
        if not isinstance(result, dict) or result.get("status") != "success":
            return
        from AINDY.kernel.syscall_versioning import parse_syscall_name

        _, action = parse_syscall_name(str(name))
        key = _COUNTED_SYSCALL_ACTIONS.get(action)
        if key is not None:
            counts[key] = counts.get(key, 0) + 1
    except Exception:  # noqa: BLE001
        return


def dispatch_worker_syscall(name: str, payload: Any, *, user_id: str) -> Any:
    """Dispatch a Nodus ``sys()`` call, ensuring app syscalls are registered first (FR-5b).

    App domains register their syscalls into the kernel ``SYSCALL_REGISTRY`` from each
    app's ``bootstrap()`` (via ``kernel.syscall_registry.register_syscall`` with a real
    capability + schema). ``load_plugins()`` runs that bootstrap, but in the Nodus worker
    subprocess ``load_plugins`` is only reached lazily by ``execute_tool`` — the
    ``call_tool`` seam. The ``sys()`` seam had **no** plugin-load entry point, so a
    workflow that used ``sys("sys.v1.<app syscall>", …)`` without a prior ``call_tool``
    dispatched against an unpopulated registry → ``"Unknown syscall"``.

    Loading the stack here (idempotent + memoized; lazy — only when ``sys()`` is actually
    used, so it doesn't tax tool-only or pure-script runs) registers app syscalls in this
    subprocess. Dispatch then flows through the normal capability-enforced pipeline: the app
    syscall keeps its declared capability (e.g. ``analytics.read``), which the worker's
    ``dispatch_syscall`` grants via ``_infer_dispatch_capability`` and the dispatcher
    enforces — so this closes the resolution gap without weakening enforcement.
    """
    try:
        from AINDY.agents.tool_registry import _ensure_tools_loaded
        from AINDY.db.database import SessionLocal
        from AINDY.kernel.syscall_dispatcher import dispatch_syscall

        from AINDY.kernel.payload_identity import PayloadIdentityViolation, bind_payload_user_id

        # FR-53 (b) / DEC-099 — this was `setdefault("user_id", user_id)`, which kept a
        # `user_id` the SCRIPT supplied: a guest could name another user to any app syscall
        # whose handler reads `payload["user_id"]`. Fill when absent, refuse when different.
        try:
            call_payload = bind_payload_user_id(payload, user_id, syscall=str(name))
        except PayloadIdentityViolation as exc:
            return {
                "status": "error",
                "error": str(exc),
                "failure_class": "permission",
                "data": None,
                "syscall": name,
            }
        _ensure_tools_loaded()
        # DEC-161 — checked after the app's syscalls are registered, against the capability the
        # syscall DECLARES. Unlimited work keeps the grant inferred from the name.
        grant, refusal = _grant_under_caller_limit(str(name))
        if refusal is not None:
            return refusal
        db = SessionLocal()
        try:
            result = dispatch_syscall(name, call_payload, db=db, user_id=user_id, **grant)
        finally:
            db.close()
        return _annotate_unknown_syscall(result)
    except Exception as exc:
        return {"status": "error", "error": str(exc), "data": None, "syscall": name}


def _grant_under_caller_limit(name: str) -> tuple[dict[str, str], Optional[dict[str, Any]]]:
    """(keyword arguments for `dispatch_syscall`, refusal envelope or None) for one `sys()` call."""
    from AINDY.auth.caller_limit import current_caller_limit, refusal_message, simulation_message
    from AINDY.kernel.syscall_registry import SYSCALL_REGISTRY

    limit = current_caller_limit()
    if limit is None:
        return {}, None
    entry = SYSCALL_REGISTRY.get(name)
    if entry is None:
        # Unknown, or a version the dispatcher would rewrite to one that exists. Grant a
        # capability nothing declares, so the dispatcher answers and nothing unchecked runs.
        return {"capability": "caller_limit.unresolved"}, None
    if limit.read_only and not entry.read_only:
        message = simulation_message(name)
    elif limit.allows(entry.capability):
        # With no scopes to hold the script to, the grant stays the inferred one, as unlimited.
        return ({"capability": entry.capability} if limit.scopes is not None else {}), None
    else:
        message = refusal_message(entry.capability, name, limit)
    logger.warning("[nodus_worker] %s", message)
    return {}, {
        "status": "error",
        "error": message,
        "failure_class": "permission",
        "data": None,
        "syscall": name,
    }


def _annotate_unknown_syscall(result: Any) -> Any:
    """FR-25 (c), ask 3 — say WHY a syscall is unknown when this process knows.

    An ``"Unknown syscall"`` in the worker has two causes that look identical to the caller:
    the name is wrong, or the app plugin stack never loaded here (so the registry holds only
    the runtime's own syscalls). ``_ensure_tools_loaded`` records the second; this appends it
    to the error the caller actually reads. The envelope shape and status are untouched.
    """
    try:
        if not isinstance(result, dict) or result.get("status") == "success":
            return result
        error = result.get("error")
        if not isinstance(error, str) or not error.startswith("Unknown syscall"):
            return result
        from AINDY.agents.tool_registry import last_plugin_load_failure

        failure = last_plugin_load_failure()
        if failure:
            result = dict(result)
            result["error"] = (
                f"{error} (the app plugin stack failed to load in this worker process,"
                f" so only runtime syscalls are registered: {failure})"
            )
    except Exception:  # pragma: no cover - annotation must never break the dispatch
        pass
    return result


def _environment_kwargs(payload: dict[str, Any]) -> tuple[dict[str, Any], "tempfile.TemporaryDirectory[str]"]:
    """Confinement arguments for this execution's VM, plus the scratch dir keeping them valid.

    EXEC-ENV-BIND-1 phase 2 — the guest path *asks* rather than being hardcoded.

    * ``payload["env_spec"]`` (optional) is what the ExecutionUnit declared.
    * It is clamped to :data:`GUEST_FLOOR`, so a declared spec can only ever ask for MORE
      confinement than ``GUEST-CONFINE-1`` already enforces, never less. A guest cannot widen
      its own sandbox by declaring a permissive spec — that is the whole safety property.
    * With no declared spec the floor applies unchanged, which is byte-for-byte the confinement
      the three hardcoded literals used to provide, plus the explicit ``allowed_paths``.

    ★ The scratch directory is per-execution and returned so the caller holds it: dropping it
    would remove the only path the guest is allowed to touch, mid-run.

    ★ A malformed spec falls back to the floor rather than raising. The seam that validates is
    ``require_execution_unit``; by the time a payload reaches the worker it has already been
    accepted, and failing an execution here over a spec the gate approved would move a
    validation error to the wrong boundary. Falling back to the floor is the safe direction —
    it is the most restrictive option available.
    """
    from AINDY.core.execution_environment import (
        ExecutionEnvironmentSpec,
        clamp_to_floor,
        guest_floor,
        nodus_runtime_kwargs,
    )

    scratch = tempfile.TemporaryDirectory(prefix="aindy-nodus-guest-")

    declared = guest_floor()
    raw = payload.get("env_spec")
    if raw:
        try:
            declared, _widened = clamp_to_floor(
                ExecutionEnvironmentSpec.from_dict(raw), guest_floor()
            )
        except Exception as exc:
            logger.warning(
                "[NodusWorker] declared env_spec unusable, falling back to the guest floor: %s",
                exc,
            )
            declared = guest_floor()

    return nodus_runtime_kwargs(declared, scratch_root=scratch.name), scratch


def run_one(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute one Nodus request payload and return the result dict.

    Extracted from ``main()`` so the one-shot entry (``main``) and the warm-worker serve
    loop (``serve_forever``) share the exact same per-request execution. Every per-request
    object — VM, memory bridge, builtins, state, tokens — is rebuilt from ``payload`` on
    each call, so a reused (warm) worker process carries no cross-run state
    (NODUS-WARMPOOL-1 Phase 1).
    """
    # NODUS-WARMPOOL-1 Phase 3 — eager pre-warm. A ``{"__warmup__": true}`` request pays the
    # plugin-stack load cost (``_ensure_tools_loaded``) ahead of real traffic without running
    # a script, so a pre-warmed pool worker is hot before its first real execution. Opt-in
    # (only the pool's prewarm sends it), so tool-less scripts still skip the load.
    if payload.get("__warmup__"):
        try:
            from AINDY.agents.tool_registry import _ensure_tools_loaded

            _ensure_tools_loaded()
        except Exception:  # a warm-up must never fail the worker
            pass
        return {
            "status": "success",
            "output_state": {},
            "emitted_events": [],
            "memory_writes": [],
            "simulated_effects": [],
            "error": None,
            "stdout_log": "",
            "warmed": True,
        }

    script = str(payload.get("script") or "")
    if "memory." in script:
        script = re.sub(r'(?m)^(\s*)import\s+"memory"\s*$', r'\1import "memory" as memory', script)
        script = re.sub(r"(?m)^(\s*)import\s+memory\s*$", r'\1import "memory" as memory', script)
    state = dict(payload.get("state") or {})
    memory_context = dict(payload.get("memory_context") or {})
    input_payload = dict(payload.get("input_payload") or {})
    ctx = dict(payload.get("context") or {})
    user_id = str(ctx.get("user_id") or "")
    execution_unit_id = str(ctx.get("execution_unit_id") or "")
    filename = str(ctx.get("filename") or f"<nodus:eu:{execution_unit_id}>")
    trace_id = str(ctx.get("trace_id") or execution_unit_id or "")
    # RTR-1 Phase 2a — tool-calling seam context.
    tool_run_id = str(ctx.get("run_id") or execution_unit_id or "")
    tool_execution_token = ctx.get("execution_token")
    if not isinstance(tool_execution_token, dict):
        tool_execution_token = None
    # RECOVERY-GRANULARITY-1 — set by `continue_crashed_agent_runs` and carried across the
    # process boundary; a fresh run never replays a recorded step.
    tool_continuation = bool(ctx.get("continuation"))
    # AGENT-HARDEN-4 — effect simulation. When set, call_tool is shadowed: no real
    # tool runs, and each call records a predicted "would-write" intent here.
    simulate_mode = bool(ctx.get("simulate"))
    # DUR-2b — per-run at-most-once signal propagated across the subprocess boundary. When
    # set, wrap run_source so the in-subprocess sys()/call_tool() effect gates dedup
    # declaration-free (the parent's contextvar cannot cross into this process).
    durable_effects = bool(ctx.get("durable_effects"))
    # DEC-161 — the limit of the credential that started this work; None when it had none.
    from AINDY.auth.caller_limit import CallerLimit, caller_limit_scope, limit_from_payload

    caller_limit = limit_from_payload(ctx.get("caller_limit"))
    if simulate_mode:
        # `call_tool` is shadowed below; everything else a dry run calls is held to reads.
        caller_limit = replace(caller_limit or CallerLimit(None), read_only=True)
    simulated_effects: list[dict[str, Any]] = []
    # AGENT-HARDEN-4b — fake tool implementations (the simulated world).
    virtual_tools = ctx.get("virtual_tools")
    if not isinstance(virtual_tools, dict):
        virtual_tools = {}

    from nodus.runtime.embedding import NodusRuntime
    from AINDY.nodus.runtime.memory_bridge import AINDYMemoryBridge

    memory_deferral = DeferredMemoryBuiltins(memory_context, user_id, execution_unit_id)
    # DUR-2c — the per-(run, segment) scope for gating IMMEDIATE bridge writes
    # (remember/record_outcome) so a continuation re-run replays instead of re-writing.
    # Mirrors the parent-side deferred-write scope: run id + the per-segment effect_scope.
    _effect_scope = str(ctx.get("effect_scope") or "")
    _bridge_run_scope = f"{tool_run_id or execution_unit_id}:{_effect_scope}"
    bridge = AINDYMemoryBridge(user_id=user_id, run_scope=_bridge_run_scope)

    # Host functions registered with the VM.
    def _set_state(key: str, value: Any) -> None:
        state[key] = _json_safe(value)

    def _get_state(key: str) -> Any:
        return state.get(key)

    # FR-55 (b), DEC-135 — what this node's EARLIER runs saved with set_state before they
    # parked, read-only and separate from `state`. A resumed script runs from the top with an
    # empty namespace (DEC-012 stands); this is how it finds where it got to, e.g.
    # `let done = prior_state("batches_done")`. nil on a first run and for a key never saved.
    # Returned as a copy: mutating it changes nothing, and it never reaches `output_state`
    # unless the script set_state()s it again.
    _prior_state_saved = ctx.get("prior_state")
    if not isinstance(_prior_state_saved, dict):
        _prior_state_saved = {}

    def _prior_state(key: str) -> Any:
        value = _prior_state_saved.get(key)
        return _json_safe(value) if value is not None else None

    # NODUS-RESULT-COUNTERS-1 — what the guest's sys() calls did, counted apart from the
    # deferral lists. Those lists are APPLIED by the parent (`_apply_deferred_memory_writes` /
    # `_apply_deferred_events`); a sys() effect already happened in the dispatcher, so putting it
    # there would write or emit it twice. The parent only adds these to the reported totals.
    _syscall_effects = {"memory_writes": 0, "events_emitted": 0}

    def _sys_dispatch(name: str, payload_arg: Any) -> Any:
        """Dispatch a Nodus sys() call through the AINDY syscall layer.

        Delegates to the module-level ``dispatch_worker_syscall`` so the sys() path loads
        the app plugin stack (registering app syscalls) before dispatch — FR-5b.
        """
        result = dispatch_worker_syscall(name, payload_arg, user_id=user_id)
        _count_syscall_effect(_syscall_effects, name, result)
        return result

    # GUEST-CONFINE-1 — the guest VM runs submitted script content, not first-party code, so
    # it is denied the three ambient host capabilities. Without these the VM defaults to
    # allow_subprocess/network/env=True and nodus registers the *real* std:subprocess and
    # std:http modules, letting a guest script reach subprocess, network and host env
    # WITHOUT touching the dispatcher, capability token, effect ledger, egress guard or tool
    # registry — demonstrated 2026-08-15 (a guest script created a file on the host, read the
    # real PATH, and performed real DNS).
    #
    # These are deny-by-default and deliberately NOT configurable here. A per-execution
    # environment descriptor is EXEC-ENV-BIND-1; a global env flag would re-open the hole for
    # every run at once, which is the wrong shape. When a guest legitimately needs egress it
    # goes through the mediated paths (sys() / call_tool), which are gated.
    #
    # ★ CORRECTED 2026-08-19 (EXEC-ENV-BIND-1 phase 2). This comment used to read "the VM
    # already confines filesystem access: `allowed_paths` defaults to the cwd" — which was
    # WRONG in the way that mattered. nodus resolves `allowed_paths` to `[os.getcwd()]` at
    # construction time, and NO spawn path sets the worker's cwd (neither
    # nodus_worker_pool.WarmNodusWorker nor nodus_runtime_adapter's subprocess.run passes
    # `cwd=`). So the guest inherited the SERVER's working directory: `/home/aindy` in Docker,
    # which holds `alembic/` — a guest could write migrations that run on next boot — and the
    # repo root in dev, which holds `AINDY/.env`. The escape was closed; the BOUND was an
    # undeclared inherited default.
    #
    # It is now stated. `_environment_kwargs` derives every confinement argument from an
    # ExecutionEnvironmentSpec clamped to the guest floor, and passes `allowed_paths`
    # EXPLICITLY — which also makes the `NODUS_ALLOWED_PATHS` env var inert, since nodus reads
    # it only on the unspecified-default branch.
    env_kwargs, scratch_dir = _environment_kwargs(payload)
    # ★ DO NOT "clean up" this binding. `scratch_dir` is a TemporaryDirectory whose lifetime IS
    # the guest's only writable path: dropping the reference removes the directory mid-run and
    # the guest loses the one location it is permitted to touch. It is released explicitly at
    # the end of run_one, and a test asserts the directory exists while the VM does.
    if "max_memory_mb" in env_kwargs:
        # SYSMAX-3 (guest half) — a declared memory ceiling this host cannot meter is REFUSED,
        # not dropped. nodus itself raises at construction for the same reason ("a limit that
        # would not fire is worse than none"); checking first turns that into a clean failure
        # payload naming the cause instead of a worker crash the pool would retry.
        from nodus.runtime.memory import memory_metering_available

        if not memory_metering_available():
            try:
                scratch_dir.cleanup()
            except Exception:  # pragma: no cover - best-effort
                pass
            return {
                "status": "failure",
                "output_state": _json_safe(state),
                "emitted_events": [],
                "memory_writes": [],
                "simulated_effects": [],
                "error": (
                    "declared memory ceiling cannot be enforced on this host: the guest VM "
                    "could not read the worker's resident memory. Remove the ceiling "
                    "(AINDY_NODUS_MAX_MEMORY_MB / resources.memory_bytes) or run under an "
                    "OS-level limit."
                ),
                "stdout_log": "",
            }
    runtime = NodusRuntime(
        project_root=_guest_project_root(),
        **env_kwargs,
    )
    def _call_tool(tool_name: Any, args: Any, step_index: Any = None) -> Any:
        if simulate_mode:
            from AINDY.agents.step_references import (
                contains_reference,
                lookup_from_guest_state,
                reference_failure,
                resolve_step_references,
                step_references_enabled,
            )
            from AINDY.runtime.tool_simulation import simulate_agent_tool

            # FR-46 — a dry run resolves against the simulated results, so a reference to a
            # path the result will not have is reported here, before anything is real.
            if step_references_enabled() and contains_reference(args):
                args, _ref_errors = resolve_step_references(args, lookup_from_guest_state(state))
                if _ref_errors:
                    return reference_failure(_ref_errors)

            shadow = simulate_agent_tool(
                tool_name,
                args,
                user_id=user_id,
                run_id=tool_run_id,
                execution_token=tool_execution_token,
                virtual_tools=virtual_tools,
            )
            simulated_effects.append(_json_safe(shadow["would_write"]))
            return shadow["call_result"]
        outcome = run_agent_tool(
            tool_name,
            args,
            user_id=user_id,
            run_id=tool_run_id,
            execution_token=tool_execution_token,
            # RECOVERY-GRANULARITY-1 — the compiled plan passes its step index as a third
            # argument; a hand-written `call_tool(name, args)` passes nothing and is unkeyed.
            step_index=int(step_index) if isinstance(step_index, (int, float)) and not isinstance(step_index, bool) else None,
            continuation=tool_continuation,
            correlation_id=trace_id or None,
        )
        # FR-38 / DEC-068 — a refused step whose tool declared the gate PARKS the run: set the
        # three guest-wait keys plus the gate record and halt the guest exactly as
        # `await_event()` does. The halt is what keeps the compiled step's retry loop from
        # re-entering the tool, and the steps after it from running. The parent reads the gate
        # off the reply; on the re-drive the operator's `skipped` row replays (DEC-069).
        gate = outcome.get("authority_gate") if isinstance(outcome, dict) else None
        if gate and not outcome.get("success"):
            from AINDY.agents.authority_negotiation import (
                AUTHORITY_DECISION_EVENT,
                AUTHORITY_DECISION_SCHEMA,
                GATE_STATE_KEY,
            )

            state["nodus_wait_requested"] = True
            state["nodus_wait_event_type"] = AUTHORITY_DECISION_EVENT
            state["nodus_wait_resume_schema"] = _json_safe(AUTHORITY_DECISION_SCHEMA)
            state[GATE_STATE_KEY] = _json_safe(gate)
            raise _AwaitHalt(AUTHORITY_DECISION_EVENT)
        return outcome

    def _is_retryable_error(error: Any) -> bool:
        """Host function for RTR-1 Phase 2d compiled agent workflows.

        Lets a compiled step's retry loop short-circuit on non-transient tool
        errors, mirroring AGENT_FLOW's ``is_retryable_error`` gate. Kept fail-open
        (retryable) if the classifier is unavailable, so retry budget still applies.
        """
        try:
            from collections.abc import Mapping

            from AINDY.core.retry_policy import decide_retry

            # RETRY-CLASSIFY-1 — the compiled plan passes the WHOLE `call_tool` result, so a
            # `failure_class` the tool or `execute_tool` declared decides; a bare string still
            # goes to the fallback table. The guest loop owns the attempt budget, so the class
            # alone can veto here. Counted as site="compiled_plan".
            source = error if (error is None or isinstance(error, Mapping)) else str(error)
            retry, _record = decide_retry(source, site="compiled_plan", attempt=1, attempts_allowed=True)
            return bool(retry)
        except Exception:
            return True

    def _await_event(event_type: Any, schema: Any) -> Any:
        """The guest wait — DEC-017 (`WAIT-TYPED-CONTRACT-1` / `GUEST-BUILTINS-DEAD-1` step 2).

        ``await_event("review.approved", nil)`` on the FIRST run sets the three wait keys the
        runner and adapter already key on (`nodus_wait_requested`, `nodus_wait_event_type`,
        and `nodus_wait_resume_schema` when ``schema`` is not nil) and HALTS the script at the
        call. On the RESUMED run — the script runs again from the top — the payload
        `route_event` delivered is under `nodus_received_events[event_type]`, and the same call
        RETURNS it instead of halting, so a linear script reads as it means:

            let approval = await_event("review.approved", {"required": ["reviewer"]})
            set_state("reviewer", approval["reviewer"])

        ★ Everything BEFORE the call runs twice — once on each run. That is the documented
        run-from-the-top contract (DEC-012), not a property of this function; guard phase-1
        effects with `if (get_state("nodus_received_events") == nil)` unless they are mediated.

        ★ Named `await_event`, not `wait`: `wait` is a reserved nodus built-in (coroutines) and
        cannot be registered over — the `NODUS-SYS-SURFACE-1` trap under another name. The
        arity is fixed at 2 by nodus; pass ``nil`` for an untyped wait.

        The keys remain the wire contract underneath — a script may still set them directly —
        so nothing about the runner, the adapter or the resume route changes.
        """
        return _park_or_return(event_type, schema, None, "await_event")

    def _await_event_for(event_type: Any, schema: Any, seconds: Any) -> Any:
        """FR-55 (a), DEC-136 — `await_event` that resumes at its own deadline instead of failing.

        Parks exactly like `await_event`. On the resumed run the same call returns the delivered
        payload, or, if `seconds` passed first, ``{"timed_out": true, "deadline": <ISO-8601>}``.
        With nothing that will ever emit the event, it is a durable sleep. `seconds` is a number
        in [1, 30 days], rounded up; the deadline is checked every 15 s, so that is its precision.
        Use a distinct event name per iteration of a loop: a name already delivered returns at once.
        """
        from AINDY.core.wait_on_timeout import validate_wait_seconds

        return _park_or_return(event_type, schema, validate_wait_seconds(seconds), "await_event_for")

    def _park_or_return(event_type: Any, schema: Any, seconds: int | None, fn: str) -> Any:
        name = str(event_type or "").strip()
        if not name:
            raise ValueError(f"{fn}() needs a non-empty event type")
        received = state.get("nodus_received_events") or {}
        if isinstance(received, dict) and name in received:
            payload = received[name]
            return dict(payload) if isinstance(payload, dict) else {"payload": payload}
        state["nodus_wait_requested"] = True
        state["nodus_wait_event_type"] = name
        if schema is not None:
            state["nodus_wait_resume_schema"] = _json_safe(schema)
        if seconds is not None:
            state["nodus_wait_timeout_seconds"] = int(seconds)
        raise _AwaitHalt(name)

    runtime.register_function("set_state", _set_state, arity=2)
    runtime.register_function("get_state", _get_state, arity=1)
    runtime.register_function("prior_state", _prior_state, arity=1)
    runtime.register_function("await_event", _await_event, arity=2)
    runtime.register_function("await_event_for", _await_event_for, arity=3)
    runtime.register_function("sys", _sys_dispatch, arity=2)
    # arity (2, 3): `call_tool(name, args)` for scripts, `call_tool(name, args, step_index)` for
    # compiled plans (RECOVERY-GRANULARITY-1).
    runtime.register_function("call_tool", _call_tool, arity=(2, 3))
    runtime.register_function("is_retryable_error", _is_retryable_error, arity=1)
    runtime.register_function("recall", bridge.recall, arity=3)
    runtime.register_function("remember", bridge.remember, arity=3)
    runtime.register_function("suggest", bridge.get_suggestions, arity=3)
    runtime.register_function("record_outcome", bridge.record_outcome, arity=2)
    runtime.register_function("share", bridge.share, arity=1)
    runtime.register_function("recall_from", bridge.recall_from, arity=4)
    runtime.register_function("recall_all", bridge.recall_all_agents, arity=3)
    runtime.register_function("recall_all_agents", bridge.recall_all_agents, arity=3)
    # stdlib memory.nd calls these private names — must be kept in sync with memory.nd exports.
    runtime.register_function("__memory_stdlib_recall_from", bridge.recall_from, arity=4)
    runtime.register_function("__memory_stdlib_recall_all", bridge.recall_all_agents, arity=3)
    runtime.register_function("__memory_stdlib_share", bridge.share, arity=1)

    # NODUS-SYS-SURFACE-1 — fail loud if a script reaches nodus's native `syscall` builtin
    # (via `import "std:sys"`) instead of AINDY's `sys(...)` builtin.
    _install_std_sys_guard()

    def _runtime_emitted_events() -> list[dict[str, Any]]:
        _AINDY_INTERNAL = ("vm_", "runtime.", "nodus.")
        vm = runtime._get_active_vm()
        if vm is None:
            return []
        # DEC-161 — the parent records these as the user's system events. A script's own
        # `emit()` looks the same as nodus's workflow events here, and nodus does not allow
        # overriding it, so without the scope none are reported.
        if caller_limit is not None and not caller_limit.allows("event.emit"):
            logger.info("[nodus_worker] native events not reported: no event.emit scope")
            return []
        return [
            {
                "type": e.type,
                "event_type": e.type,
                "payload": e.data or {},
                "user_id": user_id,
                "execution_unit_id": execution_unit_id,
            }
            for e in vm.event_bus.events()
            if not any(e.type.startswith(p) for p in _AINDY_INTERNAL)
        ]

    data_globals = {
        "state": dict(state),
        "memory_context": memory_context,
        "input_payload": input_payload,
        "user_id": user_id,
        "execution_unit_id": execution_unit_id,
        "trace_id": trace_id,
    }

    stdout_buffer = io.StringIO()
    result_payload: dict[str, Any]
    # The adapter always populates payload["max_execution_ms"] (env-resolved via
    # AINDY_NODUS_MAX_EXECUTION_MS). The env fallback here only covers a standalone
    # worker invocation with no budget in the payload, so both entry points agree.
    _payload_budget = payload.get("max_execution_ms")
    if _payload_budget:
        max_execution_ms = int(_payload_budget)
    else:
        _env_budget = os.getenv("AINDY_NODUS_MAX_EXECUTION_MS", "").strip()
        max_execution_ms = int(_env_budget) if _env_budget.isdigit() and int(_env_budget) > 0 else 30_000

    if durable_effects:
        from AINDY.kernel.effect_ledger import durable_effects_scope

        _durable_cm = durable_effects_scope()
    else:
        _durable_cm = contextlib.nullcontext()
    # EXEC-ENV-BIND-1 phase 4 — under AINDY_RUN_SCOPED_QUOTA the guest's sys() calls accrue on
    # the RUN's unit and are checked against its ceilings, instead of each minting a one-call
    # unit (vacuous budget). Accounting only; the effect gate's scope is untouched. Off by
    # default: it makes the 100-syscall cap real for a long guest script for the first time.
    from AINDY.kernel.resource_manager import run_scoped_quota_enabled

    # SYSMAX-4 — charge the unit the PARENT names (an agent run's `run.id`), starting from its
    # usage so far, so the cap here is the run's cap. Without a shared backend this process's
    # count is invisible to the parent; the delta rides the reply (`quota_usage`).
    _quota = ctx.get("quota") if isinstance(ctx.get("quota"), dict) else None
    _quota_unit = str((_quota or {}).get("unit") or execution_unit_id or "")
    _quota_local = bool(_quota) and not bool(_quota.get("shared"))
    _quota_seeded = 0
    if run_scoped_quota_enabled() and _quota_unit:
        from AINDY.kernel.syscall_dispatcher import bind_execution_unit

        if _quota_local:
            from AINDY.kernel.resource_manager import get_resource_manager

            _rm = get_resource_manager()
            _quota_seeded = int(_quota.get("syscalls") or 0)
            _rm.seed_usage(_quota_unit, syscalls=_quota_seeded)
            _limits = _quota.get("limits") or {}
            if _limits:
                _rm.declare_limits(_quota_unit, **{k: _limits.get(k) for k in ("wall_time_ms", "syscalls", "tokens", "memory_bytes")})
        _unit_cm = bind_execution_unit(_quota_unit, trace_id, syscalls_only=True)
    else:
        _unit_cm = contextlib.nullcontext()
    # FR-35 — the guest's LLM usage is APPENDED to a ledger here and recorded by the parent
    # under the run's real subject (deferral replaces observation in this process); the
    # attribution scope is entered too so the governor's RESERVE can name a subject where the
    # resource manager is shared. Design: docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md.
    from AINDY.platform_layer.token_meter import llm_attribution_scope, llm_usage_deferral_scope

    # FR-40 — the fifth deferred collection: what `execute_tool` observed about declared-args
    # validation. This process's counter never serves and its stderr is DEVNULL, so the tally
    # rides the reply and the parent records it (deferral replaces observation, DEC-041).
    from AINDY.agents.authority_negotiation import negotiation_tally_scope
    from AINDY.agents.tool_registry import args_validation_deferral_scope

    _llm_ledger = None
    _args_ledger = None
    _negotiation_tally: Optional[dict[str, int]] = None
    _agent_run_id = tool_run_id if tool_run_id and tool_run_id != execution_unit_id else None
    with caller_limit_scope(caller_limit), llm_usage_deferral_scope() as _llm_ledger, args_validation_deferral_scope() as _args_ledger, negotiation_tally_scope() as _negotiation_tally, llm_attribution_scope(
        tenant_id=user_id or None, run_id=_agent_run_id
    ), _durable_cm, _unit_cm, contextlib.redirect_stdout(stdout_buffer), contextlib.redirect_stderr(stdout_buffer):
        try:
            raw_result = runtime.run_source(
                script,
                filename=filename,
                initial_globals=data_globals,
                timeout_ms=max_execution_ms,
                host_globals={"memory_bridge": bridge},
            )
            emitted_events = _runtime_emitted_events()

            ok = bool((raw_result or {}).get("ok", False))
            error = None if ok else str((raw_result or {}).get("error") or "Nodus execution failed")

            # ★ Checked BEFORE `ok`: `await_event()` halts the guest by raising, which nodus
            # reports as `ok=False` — the flag it set first is what says "this is a wait, not a
            # failure". Reordering these two branches would turn every await into a failure.
            if state.get("nodus_wait_requested"):
                wait_for = str(state.get("nodus_wait_event_type") or "unknown")
                state.pop("nodus_wait_requested", None)
                result_payload = {
                    "status": "waiting",
                    "output_state": _json_safe(state),
                    "emitted_events": _json_safe(emitted_events),
                    "memory_writes": _json_safe(memory_deferral._writes),
                    "simulated_effects": simulated_effects,
                    "error": None,
                    "stdout_log": stdout_buffer.getvalue(),
                    "llm_usage": _llm_ledger.as_dict() if _llm_ledger is not None else None,
                    "args_validation": _args_ledger.as_dict() if _args_ledger is not None else None,
                    "authority_negotiation": dict(_negotiation_tally) if _negotiation_tally is not None else None,
                    "wait_for": wait_for,
                    # WAIT-TYPED-CONTRACT-1 — the guest's third wait key, beside the two above:
                    # `set_state("nodus_wait_resume_schema", {...})` declares what may resume
                    # it. Forwarded verbatim; the adapter turns it into the node's
                    # `resume_schema` and the runner records it on the run.
                    "resume_schema": _json_safe(state.get("nodus_wait_resume_schema")),
                    # FR-55 (a), DEC-136 — set only by `await_event_for`: this wait resumes,
                    # rather than fails, when these seconds pass.
                    "wait_timeout_seconds": state.get("nodus_wait_timeout_seconds"),
                }
            else:
                result_payload = {
                    "status": "success" if ok else "failure",
                    "output_state": _json_safe(state),
                    "emitted_events": _json_safe(emitted_events),
                    "memory_writes": _json_safe(memory_deferral._writes),
                    "simulated_effects": simulated_effects,
                    "error": error,
                    "stdout_log": stdout_buffer.getvalue(),
                    "llm_usage": _llm_ledger.as_dict() if _llm_ledger is not None else None,
                    "args_validation": _args_ledger.as_dict() if _args_ledger is not None else None,
                    "authority_negotiation": dict(_negotiation_tally) if _negotiation_tally is not None else None,
                }
        except Exception as exc:
            result_payload = {
                "status": "failure",
                "output_state": _json_safe(state),
                "emitted_events": _json_safe(_runtime_emitted_events()),
                "memory_writes": _json_safe(memory_deferral._writes),
                "simulated_effects": simulated_effects,
                "error": str(exc),
                "stdout_log": stdout_buffer.getvalue(),
                "llm_usage": _llm_ledger.as_dict() if _llm_ledger is not None else None,
                "args_validation": _args_ledger.as_dict() if _args_ledger is not None else None,
                "authority_negotiation": dict(_negotiation_tally) if _negotiation_tally is not None else None,
            }

    result_payload["syscall_effects"] = dict(_syscall_effects)

    # ★ EXEC-ENV-BIND-1 phase 2 — release the guest's scratch root. Deliberately explicit
    # rather than left to garbage collection: a warm worker (NODUS-WARMPOOL-1) serves many
    # requests in one process, so relying on refcounting would accumulate one temp directory
    # per execution for the process lifetime. Best-effort — a cleanup failure must never fail
    # an execution that already produced a result.
    try:
        scratch_dir.cleanup()
    except Exception as exc:  # pragma: no cover - platform-dependent unlink races
        logger.debug("[NodusWorker] scratch cleanup failed (non-fatal): %s", exc)

    # SYSMAX-4 — what this process added to the parent's unit, for the parent to record. Only
    # syscalls: the wall time of this whole execution is already charged by the parent's own
    # enclosing call, so adding the guest's call durations would count it twice. The seeded
    # snapshot is dropped so a warm worker does not carry one per run.
    if _quota_local and run_scoped_quota_enabled() and _quota_unit:
        try:
            from AINDY.kernel.resource_manager import get_resource_manager

            _rm = get_resource_manager()
            _added = int((_rm.get_usage(_quota_unit) or {}).get("syscall_count") or 0) - _quota_seeded
            result_payload["quota_usage"] = {"unit": _quota_unit, "syscalls": max(0, _added)}
            _rm.purge_eu(_quota_unit)
        except Exception as exc:  # noqa: BLE001 — accounting never fails an execution
            logger.debug("[NodusWorker] quota delta skipped: %s", exc)

    return result_payload


# ── ORCHESTRATOR-SPLIT-1 store 4 — declare the guest's durable-state substrate ──────
#
# nodus's workflow framework keeps its own run records (`.nodus/workflow_framework`),
# created inside the guest VM because the runtime appends `run_workflow(<name>)` to the
# guest script source. The host reads none of them — it resumes through
# `PersistentFlowRunner.resume()` — so the records have no consumer here.
#
# That does not make the substrate a non-decision. At nodus 6.0.0 the default store flips
# `LocalWorkflowStore` (JSON) → `SQLiteWorkflowStore`, and the two do not see each other's
# records. **The defect is never having chosen**: an undeclared host changes durability
# substrate on a schedule it does not set. Approved under AGENT_WORKING_RULES §8; see
# `docs/design/WORKFLOW_STORE_DECLARATION_PROPOSAL.md`.
#
# ★ `setdefault` semantics, never assignment. An operator who sets one of these has
#   answered the question; the runtime's job is to ensure it is answered, not to win.
#   A *blank* value counts as unset, matching nodus's own `workflow_store_backend_from_env`,
#   which returns None for an empty string.
#
# ★ Called from the entry points, NOT at module import. The test suite imports this module
#   in-process, so a module-level mutation would leak into the session's environment — the
#   global mutable state §5 forbids. `nodus_worker.py` is only ever spawned by path, so the
#   entry points are the complete set of places a guest can start here.
#
# ★ The ROOT (`NODUS_RUN_STATE_ROOT`) is deliberately NOT defaulted here. There is no
#   portable correct absolute path, and inventing an `AINDY_`-prefixed alias would be a
#   second vocabulary for a question nodus already has a name for. Deployment sets it;
#   `docker-compose.yml` does, backed by a volume. Note it must be `NODUS_RUN_STATE_ROOT`
#   and not the legacy `NODUS_WORKFLOW_STORE_ROOT`, which relocates only the record half
#   and leaves `.nodus/graphs/` behind.
_GUEST_STATE_DECLARATIONS: dict[str, str] = {
    # Where 6.0.0 is heading, and one file rather than one per run. The records have no
    # consumer, so moving abandons nothing and needs no migration — which is fortunate,
    # because `migrate-store` silently carries only what `list_runs` enumerates.
    "NODUS_WORKFLOW_STORE_BACKEND": "sqlite",
    # nodus auto-starts a 30s sweep thread per long-lived process, and the warm pool being
    # default-on is what makes those processes long-lived. It calls `expire_wait_timeouts()`
    # WITHOUT `release_schedules=True`, so by nodus's own #733 comment it "has no way to
    # resume anything" — it can terminally dead-letter a waiting record and never execute
    # one. Declaring a durable root while an unowned thread mutates it is worse than the
    # ephemeral status quo, so the root and this travel together.
    "NODUS_WORKFLOW_AUTOSWEEP": "0",
}


def declare_guest_state_environment(env: Optional[dict] = None) -> dict[str, str]:
    """Declare the guest workflow store's backend and sweep policy; return what was applied.

    Idempotent, and never overrides a value an operator already set. Returns only the keys
    this call actually wrote, so a caller can tell "declared by us" from "already answered".
    """
    target = os.environ if env is None else env
    applied: dict[str, str] = {}
    for key, value in _GUEST_STATE_DECLARATIONS.items():
        if not str(target.get(key) or "").strip():
            target[key] = value
            applied[key] = value
    return applied


def main() -> int:
    """One-shot entry: read a single JSON payload from stdin, run it, write the result.

    The default execution path — the adapter spawns a fresh worker per execution unless
    the warm pool (NODUS-WARMPOOL-1) is enabled.
    """
    declare_guest_state_environment()
    raw = sys.stdin.read()
    payload = json.loads(raw or "{}")
    sys.stdout.write(json.dumps(run_one(payload)))
    return 0


# ── Warm-worker serve loop (NODUS-WARMPOOL-1 Phase 1) ─────────────────────────
# A long-lived worker loads the plugin stack once (amortized across many executions),
# then serves requests over a length-prefixed JSON framing on stdin/stdout. Each request
# runs through run_one, which rebuilds all per-request state, so process reuse never leaks
# state between runs. Launched by the pool as `nodus_worker.py --serve`.

def _read_exact(stream, n: int) -> "bytes | None":
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            return None  # EOF — parent closed the pipe
        buf.extend(chunk)
    return bytes(buf)


def serve_forever() -> int:
    import struct

    declare_guest_state_environment()

    # Frame over a private dup of stdout, then point fd 1 at devnull so nothing written
    # during a request can corrupt the protocol stream. (run_one already redirects
    # sys.stdout/err to a buffer; this is belt-and-suspenders at the OS-fd level.)
    raw_in = sys.stdin.buffer
    framing_out = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, sys.stdout.fileno())
    os.close(devnull)

    while True:
        header = _read_exact(raw_in, 4)
        if header is None:
            return 0
        (length,) = struct.unpack(">I", header)
        body = _read_exact(raw_in, length)
        if body is None:
            return 0
        try:
            result = run_one(json.loads(body.decode("utf-8")))
        except Exception as exc:  # never let one bad request kill the warm worker
            result = {
                "status": "failure",
                "output_state": {},
                "emitted_events": [],
                "memory_writes": [],
                "simulated_effects": [],
                "error": f"warm worker request error: {exc}",
                "stdout_log": "",
            }
        data = json.dumps(result).encode("utf-8")
        framing_out.write(struct.pack(">I", len(data)))
        framing_out.write(data)
        framing_out.flush()


if __name__ == "__main__":
    if "--serve" in sys.argv:
        raise SystemExit(serve_forever())
    raise SystemExit(main())
