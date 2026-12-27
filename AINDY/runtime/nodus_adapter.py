"""
NodusAgentAdapter — Sprint N+6 Deterministic Agent
+ nodus.execute / nodus_record_outcome / nodus_handle_error flow nodes

Sprint N+6
==========
Replaces the N+4 sequential executor for-loop with a PersistentFlowRunner
backed workflow, giving the agent per-step retry semantics, DB checkpointing
after every step, and FlowHistory → Memory Bridge capture on completion.

Architecture
============
execute_with_flow()
  └─ PersistentFlowRunner(AGENT_FLOW, ...)
       ├─ agent_validate_steps   validate plan, initialise iteration state
       ├─ agent_execute_step     execute one step, loop back until all done
       └─ agent_finalize_run     mark AgentRun completed, write step results

Retry policy (per step, enforced inside agent_execute_step)
===========================================================
  low / medium risk  → retry up to MAX_STEP_RETRIES (3) times, then FAILURE
  high risk          → FAILURE immediately on first tool error (no retry)

High-risk no-retry rule prevents restricted tools from being silently replayed
if they partially succeed.

nodus.execute node (bottom of this file)
========================================
Registers the "nodus.execute" flow node so any flow graph can execute a Nodus
script or file as a first-class node.  See NodusRuntimeAdapter in
nodus_runtime_adapter.py for the full execution contract.

  State inputs:  nodus_script | nodus_file_path, nodus_input_payload,
                 nodus_error_policy ("fail" | "retry")
  State outputs: nodus_status, nodus_output_state, nodus_events,
                 nodus_memory_writes, nodus_execute_result

Also registers helper end-nodes for NODUS_SCRIPT_FLOW:
  nodus_record_outcome  — log results on success path
  nodus_handle_error    — surface error on failure path
"""
import logging
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from AINDY.core.execution_signal_helper import queue_system_event, record_agent_event
emit_system_event = queue_system_event
from AINDY.agents.capability_service import check_execution_capability, check_tool_capability
from AINDY.agents.tool_registry import execute_tool
from AINDY.runtime.flow_engine import PersistentFlowRunner, register_node
from AINDY.runtime.nodus_execution_service import build_nodus_execution_summary
from AINDY.runtime.nodus_execution_service import execute_nodus_runtime
from AINDY.core.system_event_service import emit_error_event
from AINDY.core.system_event_types import SystemEventTypes
from AINDY.platform_layer.registry import emit_event as emit_registry_event
from AINDY.platform_layer.user_ids import parse_user_id

logger = logging.getLogger(__name__)

# FR-38 — the gate's event and state key, shared with the worker seam and the segment chain.
from AINDY.agents.authority_negotiation import (  # noqa: E402
    AUTHORITY_DECISION_EVENT as _AUTHORITY_DECISION_EVENT,
    GATE_STATE_KEY as _AUTHORITY_GATE_STATE_KEY,
)
from AINDY.core.observability_events import emit_observability_event

MAX_STEP_RETRIES = 3  # kept for reference; retry gate now reads RetryPolicy

from AINDY.core.retry_policy import classify_failure, decide_retry, resolve_retry_policy as _resolve_retry_policy  # noqa: E402


def _agent_run_belongs_to(db, agent_run_id, user_id, token) -> bool:
    """Whether ``agent_run_id`` from flow state is this user's. Fails closed.

    A token bound to the run answers it with no query, which is the agent path. Without one,
    only the row can say.
    """
    try:
        if isinstance(token, dict):
            from AINDY.agents.capability_service import token_binds_run

            return token_binds_run(token, str(agent_run_id), str(user_id))
        from AINDY.db.models import AgentRun
        from AINDY.platform_layer.user_ids import parse_user_id

        owner = parse_user_id(user_id)
        if owner is None:
            return False
        return (
            db.query(AgentRun.id)
            .filter(AgentRun.id == _db_run_id(agent_run_id), AgentRun.user_id == owner)
            .first()
            is not None
        )
    except Exception as exc:
        logger.warning("[nodus.execute] could not check the agent run's owner: %s", exc)
        return False


def _db_run_id(run_id):
    parsed = parse_user_id(run_id)
    return parsed if parsed is not None else run_id


# ── Node: agent_validate_steps ────────────────────────────────────────────────

@register_node("agent_validate_steps")
def agent_validate_steps(state: dict, context: dict) -> dict:
    """
    Validate the plan contains at least one step and initialise iteration
    state for the executor loop.

    Returns FAILURE when plan is empty so the flow halts immediately rather
    than reaching agent_finalize_run with nothing to record.
    """
    steps = state.get("steps", [])
    if not steps:
        return {
            "status": "FAILURE",
            "error": "Plan has no steps to execute",
            "output_patch": {},
        }
    logger.info(
        "[NodusAdapter] Validating %d-step plan for AgentRun %s",
        len(steps),
        state.get("agent_run_id"),
    )
    return {
        "status": "SUCCESS",
        "output_patch": {
            "current_step_index": 0,
            "step_results": [],
        },
    }


# ── AUTHORITY-NEGOTIATION-1 phase 2 — the WAIT gate ──────────────────────────


def _sync_agent_eu_terminal(db, agent_run_id, status: str) -> None:
    """Mirror a terminal AgentRun status onto its execution unit, if it is not terminal already.

    `execute_run`'s tail does this on the ORIGINAL path; a run resumed from the authority gate
    finishes on a scheduler thread where that tail never runs (the nodus_vm chain has the same
    problem and `_sync_agent_eu_status` for it). Guarded on the current status so the ordinary
    path's second sync is a no-op rather than an "invalid transition" warning.
    """
    try:
        from AINDY.core.execution_unit_service import ExecutionUnitService

        eus = ExecutionUnitService(db)
        eu = eus.get_by_source("agent_run", str(agent_run_id))
        # EU-DOUBLE-FINALIZE-1 — the guard this site always had is now the service's one rule.
        if eu is not None and eus.finalize_for_run_status(eu.id, status):
            db.commit()
    except Exception:
        logger.debug("[NodusAdapter] agent EU terminal sync skipped", exc_info=True)


def _mark_agent_run_failed(db, agent_run_db_id, *, error_msg: str, step_results: list) -> None:
    """Terminal `failed` on the AgentRun from inside the node.

    ★ Needed because a run RESUMED from the gate runs outside `execute_agent_flow_orchestration`,
    whose post-hoc "flow did not succeed → AgentRun failed" block only runs after the original
    `runner.start` returns. On the original path this is redundant with that block (which is
    guarded by `status == "executing"` and becomes a no-op); on the resumed path it is the only
    thing that keeps the AgentRun from staying `waiting` forever after the flow has failed.
    """
    from datetime import datetime, timezone

    from AINDY.db.models import AgentRun

    agent_run = db.query(AgentRun).filter(AgentRun.id == agent_run_db_id).first()
    if agent_run is None or agent_run.status not in ("executing", "waiting"):
        return
    agent_run.status = "failed"
    agent_run.error_message = error_msg
    agent_run.completed_at = datetime.now(timezone.utc)
    agent_run.result = {"steps": step_results}
    agent_run.wait_state = None
    db.commit()
    _sync_agent_eu_terminal(db, agent_run.id, "failed")


def _authority_gate(
    *, state: dict, context: dict, idx: int, tool_name: str, tool_args: dict, risk_level: str,
    description: str, capability_check: dict, negotiation,
):
    """Park the run, or act on the operator's decision. ``None`` → fall through to the ordinary
    denial (the tool declared no gate, or the flag is off)."""
    from datetime import datetime, timezone

    from AINDY.agents.authority_negotiation import (
        AUTHORITY_DECISION_EVENT,
        AUTHORITY_DECISION_SCHEMA,
        DECISION_ABORT,
        DECISION_SKIP,
        GATE_STATE_KEY,
        OUTCOME_NO_VARIANT,
        OUTCOME_WAITING,
        build_authority_gate,
        count_gate_outcome,
        denial_gate_declared,
        read_gate_decision,
    )
    from AINDY.core.execution_signal_helper import record_agent_event
    from AINDY.db.models import AgentRun, AgentStep

    db = context["db"]
    agent_run_id = state["agent_run_id"]
    agent_run_db_id = _db_run_id(agent_run_id)
    user_id = state["user_id"]
    pending = state.get(GATE_STATE_KEY)
    pending_here = isinstance(pending, dict) and pending.get("step_index") == idx
    incoming = state.get("event") if pending_here else None

    # ── Resumed with a decision ──────────────────────────────────────────────
    if pending_here and incoming is not None:
        state.pop("event", None)
        decision, note = read_gate_decision(incoming)
        if decision is None:
            # The schema admits any string; the vocabulary does not. Re-park, and say so on the
            # gate so the next operator sees what was refused. Never fall through to a denial —
            # a typo must not kill a run an operator is trying to steer.
            refused = dict(pending)
            refused["last_refused_decision"] = (incoming.get("decision") if isinstance(incoming, dict) else incoming)
            state[GATE_STATE_KEY] = refused
            logger.warning(
                "[NodusAdapter] step %s: authority gate refused decision %r for %s — re-parking",
                idx, refused["last_refused_decision"], tool_name,
            )
            return {
                "status": "WAIT",
                "wait_for": AUTHORITY_DECISION_EVENT,
                "resume_schema": AUTHORITY_DECISION_SCHEMA,
                "output_patch": {GATE_STATE_KEY: refused},
            }

        agent_run = db.query(AgentRun).filter(AgentRun.id == agent_run_db_id).first()
        if agent_run is not None and agent_run.status == "waiting":
            agent_run.status = "executing"
            agent_run.wait_state = None
        state.pop(GATE_STATE_KEY, None)
        record_agent_event(
            run_id=agent_run_id, user_id=user_id, event_type="AUTHORITY_NEGOTIATED", db=db,
            correlation_id=state.get("correlation_id"),
            payload={
                "step_index": idx, "denied_tool": tool_name, "outcome": OUTCOME_WAITING,
                "decision": decision, "note": note,
            },
            required=True,
        )
        count_gate_outcome(f"gate_{decision}")
        step_status = "skipped" if decision == DECISION_SKIP else "failed"
        error_msg = (
            None if decision == DECISION_SKIP
            else f"Step {idx} ({tool_name}) aborted by operator at the authority gate"
            + (f": {note}" if note else "")
        )
        db.add(AgentStep(
            run_id=agent_run_db_id, step_index=idx, tool_name=tool_name, tool_args=tool_args,
            risk_level=risk_level, description=description, status=step_status,
            result={"authority_gate": decision, "note": note}, error_message=error_msg,
            execution_ms=0, executed_at=datetime.now(timezone.utc),
            correlation_id=state.get("correlation_id"),
        ))
        if agent_run is not None:
            # FR-34 — a skipped or refused step is not a completed one; only the cursor moves
            agent_run.current_step = idx + 1
        db.commit()
        step_result = {
            "step_index": idx, "tool": tool_name, "status": step_status, "result": None,
            "error": error_msg, "authority_gate": {"decision": decision, "note": note},
        }
        new_step_results = list(state.get("step_results", [])) + [step_result]
        if decision == DECISION_ABORT:
            _mark_agent_run_failed(db, agent_run_db_id, error_msg=error_msg, step_results=new_step_results)
            logger.warning("[NodusAdapter] %s", error_msg)
            return {"status": "FAILURE", "error": error_msg, "output_patch": {"step_results": new_step_results}}
        logger.info("[NodusAdapter] Step %d (%s) skipped at the authority gate", idx, tool_name)
        return {
            "status": "SUCCESS",
            "output_patch": {"current_step_index": idx + 1, "step_results": new_step_results},
        }

    # ── First denial: park, if the tool asked to ─────────────────────────────
    if not denial_gate_declared(tool_name):
        return None
    gate = build_authority_gate(
        step_index=idx, tool_name=tool_name, denied_error=capability_check.get("error"),
        negotiation_outcome=(negotiation.outcome if negotiation is not None else OUTCOME_NO_VARIANT),
        variant=(negotiation.variant if negotiation is not None else None),
    )
    record_agent_event(
        run_id=agent_run_id, user_id=user_id, event_type="AUTHORITY_NEGOTIATED", db=db,
        correlation_id=state.get("correlation_id"),
        payload={
            "step_index": idx, "denied_tool": tool_name, "denied_error": gate["denied_error"],
            "fallback_tool": gate["variant"], "outcome": OUTCOME_WAITING,
            "wait_for": AUTHORITY_DECISION_EVENT,
        },
        required=True,
    )
    count_gate_outcome(OUTCOME_WAITING)
    logger.warning(
        "[NodusAdapter] step %s: capability denied for %s (%s); no variant recovered it — "
        "parking the run on %s for an operator decision (skip | abort)",
        idx, tool_name, capability_check.get("error"), AUTHORITY_DECISION_EVENT,
    )
    return {
        "status": "WAIT",
        "wait_for": AUTHORITY_DECISION_EVENT,
        "resume_schema": AUTHORITY_DECISION_SCHEMA,
        "output_patch": {GATE_STATE_KEY: gate},
    }


# ── Node: agent_execute_step ──────────────────────────────────────────────────

@register_node("agent_execute_step")
def agent_execute_step(state: dict, context: dict) -> dict:
    """
    Execute the step at state["current_step_index"].

    Retry policy
    ------------
    - high risk   : 1 attempt; return FAILURE immediately on tool error
    - low / medium: up to MAX_STEP_RETRIES attempts; return FAILURE only when
                    all attempts are exhausted

    Persistence
    -----------
    Writes one AgentStep audit row per execution; moves AgentRun.current_step on every
    call and AgentRun.steps_completed only on SUCCESS (FR-34 — it is the progress dimension).

    The PersistentFlowRunner will loop back to this node via the conditional
    edge _more_steps() while current_step_index < len(steps), then advance
    to agent_finalize_run when all steps are done.
    """
    from AINDY.db.models import AgentRun, AgentStep

    steps = state.get("steps", [])
    idx = state.get("current_step_index", 0)

    # Guard: should not be reached because the conditional edge prevents it
    if idx >= len(steps):
        return {"status": "SUCCESS", "output_patch": {}}

    step = steps[idx]
    tool_name = step.get("tool", "")
    tool_args = step.get("args", {})
    risk_level = step.get("risk_level", "high")
    description = step.get("description", "")
    agent_run_id = state["agent_run_id"]
    agent_run_db_id = _db_run_id(agent_run_id)
    user_id = state["user_id"]
    execution_token = state.get("execution_token") or state.get("capability_token")
    db: Session = context["db"]

    capability_check = {"ok": True, "error": None, "granted_tools": []}
    if "execution_token" in state or "capability_token" in state:
        capability_check = check_tool_capability(
            token=execution_token,
            run_id=agent_run_id,
            user_id=user_id,
            tool_name=tool_name,
        )
    # ── AUTHORITY-NEGOTIATION-1 phase 1 (default ON since phase 3, DEC-081) ──────
    # A denied capability terminates the step, and approval is whole-plan, so the only recovery
    # today is a human approving an entirely new run — which discards the durable state the
    # original accumulated. Offer exactly one downgrade to a fallback the TOOL declared at
    # registration, if the token in hand already authorises it.
    #
    # ★ This is the ONLY one of the four CAPABILITY_DENIED sites that can negotiate, and the
    #   design's "two sites" is a miscount corrected here. `execution.py:51` denies for a
    #   MISSING token (there is nothing to check a fallback against) and
    #   `nodus_execution_service.py:335`/`:1056` deny the run-level `execute_flow` capability,
    #   where there is no tool and therefore no `degraded_variant` to declare. Negotiation
    #   belongs where a TOOL was refused.
    #
    # ★ Rebinding `tool_name` is the whole mechanism, and it grants nothing: `execute_tool`
    #   below runs its own `check_tool_capability`, so the fallback passes exactly the gate an
    #   ordinary tool passes. Negotiation chooses what to attempt; the chokepoint still decides
    #   what may run.
    negotiated_from = None
    _negotiation = None
    if not capability_check["ok"]:
        from AINDY.agents.authority_negotiation import negotiate_capability_denial

        _negotiation = negotiate_capability_denial(
            tool_name=tool_name,
            token=execution_token,
            run_id=agent_run_id,
            user_id=user_id,
        )
        if _negotiation.granted:
            record_agent_event(
                run_id=agent_run_id,
                user_id=user_id,
                event_type="AUTHORITY_NEGOTIATED",
                db=db,
                correlation_id=state.get("correlation_id"),
                payload={
                    "step_index": idx,
                    "denied_tool": tool_name,
                    "denied_error": capability_check["error"],
                    "fallback_tool": _negotiation.variant,
                    "outcome": _negotiation.outcome,
                },
                required=True,
            )
            logger.warning(
                "[NodusAdapter] step %s: capability denied for %s (%s); "
                "negotiated down to declared fallback %s",
                idx, tool_name, capability_check["error"], _negotiation.variant,
            )
            negotiated_from = tool_name
            tool_name = _negotiation.variant
            # Re-run the ordinary check for the fallback so the value carried forward is the
            # real one — not a hand-written {"ok": True} that would diverge the moment
            # check_tool_capability learns a new rule.
            capability_check = check_tool_capability(
                token=execution_token,
                run_id=agent_run_id,
                user_id=user_id,
                tool_name=tool_name,
            )

    # ── AUTHORITY-NEGOTIATION-1 phase 2 — the WAIT gate (same flag; default ON, DEC-081) ──
    # No variant recovered the denial. A tool that declared `on_denial="wait"` parks the RUN on
    # the durable wait instead of failing it: the accumulated state survives, and an operator
    # decides — `skip` this step or `abort` the run. Never `grant` (§7). On resume the SAME node
    # re-runs at the SAME step, the check denies again, and the decision is read here.
    if not capability_check["ok"]:
        gate_response = _authority_gate(
            state=state, context=context, idx=idx, tool_name=tool_name, tool_args=tool_args,
            risk_level=risk_level, description=description, capability_check=capability_check,
            negotiation=_negotiation,
        )
        if gate_response is not None:
            return gate_response

    if not capability_check["ok"]:
        error_msg = (
            f"Capability denied for step {idx} ({tool_name}): "
            f"{capability_check['error']}"
        )

        agent_step = AgentStep(
            run_id=agent_run_db_id,
            step_index=idx,
            tool_name=tool_name,
            tool_args=tool_args,
            risk_level=risk_level,
            description=description,
            status="failed",
            result=None,
            error_message=error_msg,
            execution_ms=0,
            executed_at=datetime.now(timezone.utc),
            correlation_id=state.get("correlation_id"),
        )
        db.add(agent_step)

        agent_run = db.query(AgentRun).filter(AgentRun.id == agent_run_db_id).first()
        if agent_run:
            # FR-34 — a skipped or refused step is not a completed one; only the cursor moves
            agent_run.current_step = idx + 1
        db.commit()

        from AINDY.agents.agent_event_service import emit_event
        record_agent_event(
            run_id=agent_run_id,
            user_id=user_id,
            event_type="CAPABILITY_DENIED",
            db=db,
            correlation_id=state.get("correlation_id"),
            payload={
                "step_index": idx,
                "tool_name": tool_name,
                "error": capability_check["error"],
                "granted_tools": capability_check.get("granted_tools", []),
            },
            required=True,
        )
        emit_system_event(
            db=db,
            event_type=SystemEventTypes.AGENT_STEP,
            user_id=user_id,
            trace_id=state.get("correlation_id") or context.get("trace_id"),
            source="agent",
            payload={
                "run_id": str(agent_run_id),
                "step_index": idx,
                "tool_name": tool_name,
                "status": "failed",
                "error": error_msg,
            },
            required=True,
        )
        emit_system_event(
            db=db,
            event_type=SystemEventTypes.AGENT_STEP_FAILED,
            user_id=user_id,
            trace_id=state.get("correlation_id") or context.get("trace_id"),
            source="agent",
            payload={
                "run_id": str(agent_run_id),
                "step_index": idx,
                "tool_name": tool_name,
                "status": "failed",
                "error": error_msg,
            },
            required=True,
        )

        step_result_dict = {
            "step_index": idx,
            "tool": tool_name,
            "status": "failed",
            "result": None,
            "error": error_msg,
        }
        new_step_results = list(state.get("step_results", [])) + [step_result_dict]
        _mark_agent_run_failed(db, agent_run_db_id, error_msg=error_msg, step_results=new_step_results)
        logger.warning("[NodusAdapter] %s", error_msg)
        return {
            "status": "FAILURE",
            "error": error_msg,
            "output_patch": {"step_results": new_step_results},
        }

    # ── Memory Injection (tool execution) ─────────────────────────────────────
    # Enrich context with memories recalled for this specific tool so the tool
    # implementation (and any node that reads context["memory_context"]) can
    # adapt its behaviour based on past outcomes.
    context["tool_name"] = tool_name
    from AINDY.memory.memory_helpers import enrich_context
    enrich_context(context)
    # ──────────────────────────────────────────────────────────────────────────

    # Execute with per-step retry
    # REPLACED: hardcoded risk branches → RetryPolicy resolution
    _step_policy = _resolve_retry_policy(execution_type="agent", risk_level=risk_level)
    max_attempts = _step_policy.max_attempts
    tool_result = None
    exec_ms = 0

    # FR-46 / DEC-074 — an argument may name an earlier step's result; resolve it here, before
    # `execute_tool`, so the key, `args_schema` and the step row below all see the value. An
    # unresolvable reference is the step's outcome (DEC-075) and the tool never runs.
    reference_failure_result = None
    from AINDY.agents.step_references import (
        contains_reference,
        lookup_from_step_results,
        reference_failure,
        resolve_step_references,
        step_references_enabled,
    )

    if step_references_enabled() and contains_reference(tool_args):
        _resolved, _ref_errors = resolve_step_references(
            tool_args, lookup_from_step_results(state.get("step_results"))
        )
        if _ref_errors:
            # the row records the plan's args as written; there is no call to record
            reference_failure_result = reference_failure(_ref_errors)
        else:
            tool_args = _resolved

    for attempt in range(1, max_attempts + 1):
        if reference_failure_result is not None:
            tool_result = reference_failure_result
            break
        start_ms = int(time.time() * 1000)
        tool_result = execute_tool(
            tool_name=tool_name,
            args=tool_args,
            user_id=user_id,
            db=db,
            run_id=agent_run_id,
            execution_token=execution_token,
            step_index=idx,  # IDEM-14 / DEC-076 — the key is per step, not per run
        )
        exec_ms = int(time.time() * 1000) - start_ms

        if tool_result["success"]:
            break

        # REPLACED: if risk_level == "high": break → policy.high_risk_immediate_fail
        if _step_policy.high_risk_immediate_fail:
            break  # High-risk: no retry regardless
        # RETRY-CLASSIFY-1 — the WHOLE result, so a class the tool (or `execute_tool`'s own
        # refusal) declared decides, and the substring table is only the fallback. Counted.
        _should_retry, _failure = decide_retry(
            tool_result, site="tool_step", attempt=attempt, attempts_allowed=attempt < max_attempts,
        )
        if not _should_retry:
            break  # non-retryable class (or attempts exhausted) — recorded on the counter

        if attempt < max_attempts:
            logger.warning(
                "[NodusAdapter] Step %d (%s, risk=%s) attempt %d/%d failed: %s",
                idx, tool_name, risk_level, attempt, max_attempts,
                tool_result.get("error"),
            )

    step_status = "success" if tool_result["success"] else "failed"

    # Persist AgentStep audit record
    agent_step = AgentStep(
        run_id=agent_run_db_id,
        step_index=idx,
        tool_name=tool_name,
        tool_args=tool_args,
        risk_level=risk_level,
        description=description,
        status=step_status,
        result=tool_result.get("result"),
        error_message=tool_result.get("error"),
        execution_ms=exec_ms,
        executed_at=datetime.now(timezone.utc),
        correlation_id=state.get("correlation_id"),
    )
    db.add(agent_step)

    # Update AgentRun progress counters
    agent_run = db.query(AgentRun).filter(AgentRun.id == agent_run_db_id).first()
    if agent_run:
        # FR-34 — `steps_completed` means steps that SUCCEEDED, not steps attempted: it is the
        # `score.computed` dimension the accrual reads and the "N of M done" the console shows,
        # and a run failing on step 2 of 2 used to record 2/2. Clamped to the cursor so a
        # re-driven segment (crash continuation) cannot count a step twice on the common path.
        if step_status == "success":
            agent_run.steps_completed = min((agent_run.steps_completed or 0) + 1, idx + 1)
        agent_run.current_step = idx + 1
    db.commit()
    emit_system_event(
        db=db,
        event_type=SystemEventTypes.AGENT_STEP,
        user_id=user_id,
        trace_id=state.get("correlation_id") or context.get("trace_id"),
        source="agent",
        payload={
            "run_id": str(agent_run_id),
            "step_index": idx,
            "tool_name": tool_name,
            "status": step_status,
            "error": tool_result.get("error"),
        },
        required=True,
    )
    emit_system_event(
        db=db,
        event_type=(
            SystemEventTypes.AGENT_STEP_COMPLETED
            if step_status == "success"
            else SystemEventTypes.AGENT_STEP_FAILED
        ),
        user_id=user_id,
        trace_id=state.get("correlation_id") or context.get("trace_id"),
        source="agent",
        payload={
            "run_id": str(agent_run_id),
            "step_index": idx,
            "tool_name": tool_name,
            "status": step_status,
            "error": tool_result.get("error"),
            # RETRY-CLASSIFY-1 — how the last attempt was classified (None on success)
            "retry": (
                classify_failure(tool_result, site="tool_step", attempt=attempt).as_dict()
                if step_status != "success" else None
            ),
        },
        required=True,
    )

    step_result_dict = {
        "step_index": idx,
        "tool": tool_name,
        "status": step_status,
        "result": tool_result.get("result"),
        "error": tool_result.get("error"),
    }
    # AUTHORITY-NEGOTIATION-1 §6 — both attempts, not just the one that ran. A record showing
    # only the successful fallback describes a run that never hit a denial. Absent (rather than
    # None) on the ordinary path, so it cannot be mistaken for "negotiation ran and declined".
    if negotiated_from is not None:
        step_result_dict["negotiated_from"] = negotiated_from
    new_step_results = list(state.get("step_results", [])) + [step_result_dict]

    if not tool_result["success"]:
        retry_note = (
            "" if risk_level == "high"
            else f" after {max_attempts} attempt(s)"
        )
        error_msg = (
            f"Step {idx} ({tool_name}, {risk_level})"
            f" failed{retry_note}: {tool_result.get('error')}"
        )
        _mark_agent_run_failed(db, agent_run_db_id, error_msg=error_msg, step_results=new_step_results)
        logger.warning("[NodusAdapter] %s", error_msg)
        return {
            "status": "FAILURE",
            "error": error_msg,
            "output_patch": {"step_results": new_step_results},
        }

    logger.info("[NodusAdapter] Step %d (%s) succeeded in %dms", idx, tool_name, exec_ms)
    return {
        "status": "SUCCESS",
        "output_patch": {
            "current_step_index": idx + 1,
            "step_results": new_step_results,
        },
    }


# ── Node: agent_finalize_run ──────────────────────────────────────────────────

@register_node("agent_finalize_run")
def agent_finalize_run(state: dict, context: dict) -> dict:
    """
    Finalise a successful agent run.

    Marks AgentRun.status = "completed" and writes the accumulated
    step_results to AgentRun.result.

    After this node returns SUCCESS, PersistentFlowRunner calls
    _capture_flow_completion() which writes the execution summary to the
    Memory Bridge via MemoryCaptureEngine.
    """
    from AINDY.db.models import AgentRun

    agent_run_id = state["agent_run_id"]
    agent_run_db_id = _db_run_id(agent_run_id)
    step_results = state.get("step_results", [])
    db: Session = context["db"]

    agent_run = db.query(AgentRun).filter(AgentRun.id == agent_run_db_id).first()

    result_payload = {"steps": step_results}
    if agent_run and state.get("user_id"):
        hook_results = emit_registry_event(
            SystemEventTypes.EXECUTION_COMPLETED,
            {
                "db": db,
                "user_id": state["user_id"],
                "trigger_event": "agent_completed",
                "source": "agent",
                "steps": step_results,
            },
        )
        orchestration = next(
            (result for result in hook_results if isinstance(result, dict)),
            {"next_action": None},
        )
        result_payload = {
            "steps": step_results,
            "loop_enforced": bool(hook_results),
            "next_action": orchestration.get("next_action"),
        }

    if agent_run:
        agent_run.status = "completed"
        agent_run.completed_at = datetime.now(timezone.utc)
        agent_run.result = result_payload
        agent_run.wait_state = None
        db.commit()
        # AUTHORITY-NEGOTIATION-1 phase 2 — a run resumed from the gate completes HERE, on a
        # scheduler thread, where `execute_run`'s tail (which syncs the EU) never runs.
        _sync_agent_eu_terminal(db, agent_run.id, "completed")
        logger.info(
            "[NodusAdapter] AgentRun %s finalised as completed (%d steps)",
            agent_run_id,
            len(step_results),
        )

    # Emit COMPLETED lifecycle event
    from AINDY.agents.agent_event_service import emit_event
    record_agent_event(
        run_id=agent_run_id,
        user_id=state.get("user_id", ""),
        event_type="COMPLETED",
        db=db,
        correlation_id=state.get("correlation_id"),
        # FR-34 / FR-38 — steps that SUCCEEDED, not steps in the list: a step the operator
        # skipped at the authority gate was counted here as completed (`1/1`).
        payload={
            "steps_completed": sum(1 for r in step_results if isinstance(r, dict) and r.get("status") == "success"),
            "steps_total": len(step_results),
            "loop_enforced": bool(result_payload.get("loop_enforced")),
        },
        required=True,
    )

    return {
        "status": "SUCCESS",
        "output_patch": {"finalized": True},
    }


# ── Flow graph ────────────────────────────────────────────────────────────────

def _more_steps(state: dict) -> bool:
    """Return True while there are unexecuted steps remaining."""
    return state.get("current_step_index", 0) < len(state.get("steps", []))


AGENT_FLOW = {
    "start": "agent_validate_steps",
    "edges": {
        "agent_validate_steps": ["agent_execute_step"],
        "agent_execute_step": [
            # Loop back to execute next step while steps remain
            {"condition": _more_steps, "target": "agent_execute_step"},
            # All steps done — advance to finalizer
            {"condition": lambda s: True, "target": "agent_finalize_run"},
        ],
        "agent_finalize_run": [],
    },
    "end": ["agent_finalize_run"],
}


# ── Adapter entry point ───────────────────────────────────────────────────────

class NodusAgentAdapter:
    """
    Deterministic execution adapter for agent plans (Sprint N+6).

    Delegates plan execution to PersistentFlowRunner via AGENT_FLOW,
    replacing the N+4 sequential for-loop in services/agent_runtime.py.
    """

    @staticmethod
    def execute_with_flow(
        run_id: str,
        plan: dict,
        user_id: str,
        db: Session,
        correlation_id: Optional[str] = None,
        execution_token: Optional[dict] = None,
        capability_token: Optional[dict] = None,
    ) -> dict:
        """
        Execute an agent plan as a PersistentFlowRunner workflow.

        Steps:
          1. Build initial state from plan steps.
          2. Start PersistentFlowRunner — runs validate → execute(loop) → finalize.
          3. Link FlowRun.id → AgentRun.flow_run_id for audit trail.
          4. On FAILURE: finalise the AgentRun (mark failed, write step results).

        Returns the flow result dict:
          {"status": "SUCCESS" | "FAILED", "run_id": <flow_run_id>, ...}

        Never raises — all exceptions are caught and treated as failures.
        """
        from AINDY.runtime.nodus_execution_service import execute_agent_flow_orchestration

        return execute_agent_flow_orchestration(
            run_id=run_id,
            plan=plan,
            user_id=user_id,
            db=db,
            correlation_id=correlation_id,
            execution_token=execution_token,
            capability_token=capability_token,
        )


NodusAgentAdapter.execute_with_flow.__aindy_compat_wrapper__ = True


# ── nodus.execute node ────────────────────────────────────────────────────────
#
# Registered here because this module already carries the full flow_engine
# import chain.  The execution contract (NodusExecutionContext, NodusExecutionResult,
# NodusRuntimeAdapter) lives in nodus_runtime_adapter.py.
#
# Node name: "nodus.execute"
# Flow definition: NODUS_SCRIPT_FLOW  (importable from nodus_runtime_adapter)

# FR-55 (b), DEC-135 — the run-state key that carries what a node's earlier runs saved with
# set_state, for the guest's `prior_state(key)`. Shape: {"node": <node name>, "saved": {...}}.
# Scoped to the node so a second nodus node in the same flow never reads the first one's.
PRIOR_STATE_KEY = "nodus_prior_state"


def _carryable_state(output_state: dict | None) -> dict:
    """What a parked run saved that its next run may read back through `prior_state`.

    The runtime's own wire keys stay out: `nodus_*` (the wait keys, `nodus_received_events`)
    and `__*` (compiled-plan internals). Handing a wait key back would make the resumed run
    look as if it had already asked to wait again.
    """
    if not isinstance(output_state, dict):
        return {}
    return {
        str(k): v
        for k, v in output_state.items()
        if not str(k).startswith("nodus_") and not str(k).startswith("__")
    }


def _prior_state_for(state: dict, node_name: str) -> dict:
    carried = (state or {}).get(PRIOR_STATE_KEY)
    if not isinstance(carried, dict) or str(carried.get("node") or "") != node_name:
        return {}
    saved = carried.get("saved")
    return dict(saved) if isinstance(saved, dict) else {}


def _dur_effect_scope(context: dict, state: dict) -> str:
    """DUR-1/DUR-2b — the deferred-memory dedup discriminator for a nodus execution.

    The flow node name separates sibling nodes that share a flow run's execution_unit_id
    (DUR-1). Every agent segment runs through this one ``nodus.execute`` node AND shares the
    run's execution_unit_id (correlation_id), so a caller-supplied per-segment
    ``__effect_scope`` (``agent_plan_seg<N>``, threaded via extra_initial_state) is appended
    to keep segment scopes distinct and reproduced identically on a continuation re-run.
    """
    node = str(context.get("node_name") or "")
    seg = str((state or {}).get("__effect_scope") or "")
    return f"{node}:{seg}" if seg else node


@register_node("nodus.execute")
def _effect_count(nodus_result: object, total_attr: str, list_attr: str) -> int:
    """NODUS-RESULT-COUNTERS-1: the run's total, or the list length when no integer total exists
    (an older result shape, or a test double that answers None for unknown attributes)."""
    total = getattr(nodus_result, total_attr, None)
    if isinstance(total, int):
        return total
    return len(getattr(nodus_result, list_attr, None) or [])


def nodus_execute_node(state: dict, context: dict) -> dict:
    """
    Execute a Nodus script or file as a flow node.

    State inputs
    ------------
    nodus_script        str  — inline Nodus source code (takes priority over file)
    nodus_file_path     str  — path to a .nodus file
    nodus_input_payload dict — extra inputs exposed as the ``input_payload`` global
                               inside the script (optional)
    nodus_error_policy  str  — "fail" (default) | "retry"
                               fail  → VM error returns FAILURE immediately
                               retry → VM error returns RETRY (honours POLICY max_retries)
    execution_unit_id   str  — optional override; defaults to the flow run_id

    State outputs  (merged into flow state on SUCCESS / FAILURE / WAIT)
    -------------------------------------------------------------------
    nodus_status          "success" | "failure" | "waiting"
    nodus_output_state    dict — mutations made by set_state() inside the script
    nodus_events          list — events emitted by emit() / event.emit()
    nodus_memory_writes   list — memory nodes written by remember() / memory.write()
    nodus_execute_result  dict — {status, output_state, events_emitted,
                                  memory_writes, error}
    nodus_error           str  — set only on failure
    nodus_wait_event_type str  — set only on WAIT (and persisted on the run's
                                 state — the runner merges WAIT patches);
                                 cleared when a resume delivers a payload or
                                 the script completes
    nodus_wait_resume_schema dict — optional, set by the script beside the wait
                                 keys: the payload shape a resume must satisfy
                                 (syscall dialect: required + properties[type]).
                                 Becomes the node's ``resume_schema``; a resume
                                 that fails it is refused with 422 and the run
                                 stays waiting (WAIT-TYPED-CONTRACT-1)
    nodus_received_events dict — {event_type: payload} for events delivered
                                 by POST …/runs/{id}/resume after a wait
                                 (populated on resume; the script reads it
                                 via get_state("nodus_received_events"))

    Flow engine integration
    -----------------------
    * memory_context is pre-populated by execute_node() via enrich_context()
      BEFORE this function runs; it is passed through to the VM as-is.
    * Nodus emit() calls are queued as SystemEvents (source="nodus") using the
      flow's trace_id so they appear in the same trace chain.
    * Nodus remember() calls are flushed as memory captures after the script
      exits (non-fatal — a single bad write does not abort the node).
    * RETRY status lets the flow engine's attempt counter and max_retries gate
      apply exactly as they do for any other node that returns RETRY.
    """
    from AINDY.runtime.nodus_runtime_adapter import _build_event_sink, _flush_memory_writes
    from AINDY.core.execution_signal_helper import queue_system_event
    from AINDY.core.system_event_types import SystemEventTypes

    db = context["db"]
    user_id: str = str(context.get("user_id") or "")
    run_id: str = str(context.get("run_id") or "")
    trace_id: str = str(context.get("trace_id") or run_id)
    flow_name: str = str(context.get("flow_name") or context.get("workflow_type") or "")

    # ── Resume bridge ─────────────────────────────────────────────────────────
    # When route_event() resumes a waiting flow run it injects state["event"]
    # with the received event payload and clears waiting_for.  Bridge that
    # into nodus_received_events so the re-run script finds the payload under
    # get_state("nodus_received_events")[<event_type>] instead of re-waiting.
    #
    # ★ `nodus_wait_event_type` is in `state` only because the flow runner merges the WAIT
    #   patch (`runner_steps._MERGED_STATUSES`). Until 2026-09-13 it merged SUCCESS patches
    #   only, so this key reached `flow_history` and never `flow_runs.state`, the condition
    #   below was never true on a real resume, and the injected `event` was popped and lost —
    #   `NODUS-RESUME-BRIDGE-1`, observed live as `WAIT, WAIT, WAIT…`. The pinning test drives
    #   the runner through the SECOND run; a unit test of this function alone cannot see it.
    incoming_event = state.pop("event", None)
    pending_wait_type: Optional[str] = state.get("nodus_wait_event_type")
    if incoming_event is None and pending_wait_type:
        # WAIT-PAYLOAD-PATH-1 (a): a payload-less wake — `sys.v1.event.emit` / a bare
        # `publish_event` — re-runs the script with nothing to hand it, and the script will
        # re-park on the same type. Say so; before this, the re-wait was indistinguishable
        # from a first wait. The key is left in place: the re-run's own WAIT patch re-sets it,
        # and a run that completes instead clears it below.
        logger.warning(
            "[nodus.execute] Resumed WITHOUT a payload while waiting on '%s' eu=%s — the "
            "event bus carries no payload; only POST …/runs/{id}/resume delivers one. "
            "The script will re-wait.",
            pending_wait_type,
            run_id,
        )
    if incoming_event is not None and pending_wait_type:
        received = dict(state.get("nodus_received_events") or {})
        received[pending_wait_type] = (
            incoming_event if isinstance(incoming_event, dict) else {"payload": incoming_event}
        )
        state["nodus_received_events"] = received
        state.pop("nodus_wait_event_type", None)
        emit_system_event(
            db=db,
            event_type=SystemEventTypes.NODUS_EVENT_WAIT_RESUMED,
            user_id=user_id,
            trace_id=trace_id,
            source="nodus",
            payload={
                "run_id": run_id,
                "waited_for": pending_wait_type,
                "event_payload": incoming_event if isinstance(incoming_event, dict) else {},
            },
            required=False,
        )
        logger.info(
            "[nodus.execute] Resuming on '%s' eu=%s", pending_wait_type, run_id
        )

    # ── Resolve script source ─────────────────────────────────────────────────
    script: Optional[str] = state.get("nodus_script")
    file_path: Optional[str] = state.get("nodus_file_path")

    if not script and not file_path:
        return {
            "status": "FAILURE",
            "error": (
                "nodus.execute requires state['nodus_script'] "
                "or state['nodus_file_path']"
            ),
            "output_patch": {},
        }

    # ── Derive execution_unit_id ──────────────────────────────────────────────
    execution_unit_id: str = str(state.get("execution_unit_id") or run_id)

    # ── Build NodusExecutionContext ───────────────────────────────────────────
    # memory_context is already enriched by execute_node() → enrich_context().
    # Pass it through unchanged so the script sees the same memory nodes.
    # Seed the script's internal state with nodus_received_events from the flow
    # state so event.wait() returns the payload on the resume path.
    # All other flow state keys are kept out of the script's namespace.
    nodus_initial_state: dict = {}
    if state.get("nodus_received_events"):
        nodus_initial_state["nodus_received_events"] = dict(state["nodus_received_events"])

    # ── Emit nodus.execute.started ────────────────────────────────────────────
    queue_system_event(
        db=db,
        event_type=SystemEventTypes.NODUS_EXECUTE_STARTED,
        user_id=user_id,
        trace_id=trace_id,
        source="nodus",
        payload={
            "run_id": run_id,
            "execution_unit_id": execution_unit_id,
            "flow_name": flow_name,
            "source": "script" if script else "file",
            "file_path": file_path,
        },
        required=False,
    )

    # ── Agent tool-calling seam (RTR-1 Phase 2c) ──────────────────────────────
    # When an agent capability token is present in flow state, thread it (and the
    # agent run id) into the execution context so the call_tool() host function
    # can enforce it per tool. The token goes to the context only — never into the
    # script's namespace.
    _execution_token = state.get("execution_token")
    if not isinstance(_execution_token, dict):
        _execution_token = None
    _agent_run_id = str(state.get("agent_run_id") or run_id or "")
    # AGENT-HARDEN-4 — simulate mode rides the flow state (set by simulate_agent_run
    # via extra_initial_state); shadows the call_tool seam for this run. -4b: fake
    # tool implementations (the simulated world) ride alongside it.
    _simulate = bool(state.get("simulate"))
    _virtual_tools = state.get("virtual_tools")
    if not isinstance(_virtual_tools, dict):
        _virtual_tools = {}
    # RECOVERY-GRANULARITY-1 — set by the crash re-drive via extra_initial_state; the worker
    # replays this segment's recorded `success` steps.
    _continuation = bool(state.get("__continuation"))
    # Flow state can be written by the caller. A run named in it is used only if this user owns it.
    if state.get("agent_run_id") and not _agent_run_belongs_to(
        db, state.get("agent_run_id"), user_id, _execution_token
    ):
        logger.warning("[nodus.execute] ignoring agent run state the caller does not own")
        _execution_token = None
        _agent_run_id = str(run_id or "")
        _continuation = False

    # FR-55 (b), DEC-135 — what this node saved before it last parked. Merged forward on
    # every park below, so a key saved in any earlier run stays readable until the node ends.
    _node_name = str(context.get("node_name") or "")
    _prior_saved = _prior_state_for(state, _node_name)

    # ── Execute via NodusRuntimeAdapter ──────────────────────────────────────
    nodus_result = execute_nodus_runtime(
        db=db,
        user_id=user_id,
        execution_unit_id=execution_unit_id,
        script=script,
        file_path=file_path,
        memory_context=context.get("memory_context") or {},
        input_payload=state.get("nodus_input_payload") or {},
        state=nodus_initial_state,
        execution_token=_execution_token,
        run_id=_agent_run_id,
        # DUR-1/DUR-2b — the deferred-memory dedup discriminator for this execution. The flow
        # node name separates sibling nodes that share the flow run's execution_unit_id
        # (DUR-1). On the agent path all segments share the run's execution_unit_id
        # (correlation_id), so a caller-supplied per-segment ``__effect_scope`` (agent_plan_seg<N>,
        # DUR-2b) is appended to keep segment scopes distinct + re-run-stable.
        effect_scope=_dur_effect_scope(context, state),
        simulate=_simulate,
        virtual_tools=_virtual_tools,
        continuation=_continuation,
        prior_state=_prior_saved,
        event_sink=_build_event_sink(
            db=db,
            user_id=user_id,
            trace_id=trace_id,
            execution_unit_id=execution_unit_id,
        ),
    )

    # ── WAIT path ─────────────────────────────────────────────────────────────
    if nodus_result.status == "waiting":
        raw = nodus_result.raw_result or {}
        wait_for = raw.get("wait_for") or state.get("nodus_wait_event_type")
        # FR-38 / DEC-068 — an authority gate raised inside an AGENT segment (the compiled plan
        # runs as one node of a one-node flow) is reported to the segment chain as a terminal
        # result, NOT parked here as a flow wait. Two waits on one event would compete, and the
        # chain — which owns the AgentRun's park, rehydration and atomic claim, and must run
        # the segments after this one — cannot be continued from a flow-level resume. The
        # chain reads `authority_gate` off the output state and parks the AgentRun itself.
        gate = (nodus_result.output_state or {}).get(_AUTHORITY_GATE_STATE_KEY)
        if state.get("agent_run_id") and wait_for == _AUTHORITY_DECISION_EVENT and isinstance(gate, dict):
            logger.info(
                "[nodus.execute] authority gate at step %s (%s) eu=%s — reported to the agent chain",
                gate.get("step_index"), gate.get("tool"), execution_unit_id,
            )
            state.pop("nodus_wait_event_type", None)
            return {
                "status": "SUCCESS",
                "output_patch": {
                    "nodus_status": "authority_gate",
                    "nodus_output_state": nodus_result.output_state,
                    "nodus_events": nodus_result.emitted_events,
                    "nodus_memory_writes": nodus_result.memory_writes,
                    _AUTHORITY_GATE_STATE_KEY: gate,
                },
            }
        if not wait_for:
            logger.error(
                "[nodus.execute] WAIT without wait_for eu=%s", execution_unit_id
            )
            return {
                "status": "FAILURE",
                "error": "nodus.wait() called without a valid event_type",
                "output_patch": {"nodus_status": "failure"},
            }
        logger.info(
            "[nodus.execute] WAIT eu=%s waiting_for='%s'", execution_unit_id, wait_for
        )
        # WAIT-TYPED-CONTRACT-1 — passed through as the node's declaration; the runner's WAIT
        # branch records it and refuses a malformed one loudly. Absent → the wait is untyped.
        resume_schema = raw.get("resume_schema")
        return {
            "status": "WAIT",
            "wait_for": wait_for,
            "resume_schema": resume_schema,
            # FR-55 (a), DEC-136 — set only by `await_event_for`; the runner turns it into this
            # wait's own deadline and a resume (not a failure) when it passes.
            "wait_timeout_seconds": raw.get("wait_timeout_seconds"),
            # ★ This patch is MERGED into the run's state by the flow runner (not only recorded
            #   in flow_history) — `nodus_wait_event_type` is what the resume bridge above keys
            #   on. `nodus_output_state` rides along so what the script set before it parked is
            #   readable on the run while it waits; it is NOT seeded back into the re-run's
            #   namespace (only `nodus_received_events` is; DEC-012). The re-run reads it back
            #   through `prior_state(key)` instead, from PRIOR_STATE_KEY (DEC-135).
            "output_patch": {
                "nodus_status": "waiting",
                PRIOR_STATE_KEY: {
                    "node": _node_name,
                    "saved": {**_prior_saved, **_carryable_state(nodus_result.output_state)},
                },
                "nodus_wait_event_type": wait_for,
                "nodus_output_state": nodus_result.output_state,
                "nodus_events": nodus_result.emitted_events,
                "nodus_memory_writes": nodus_result.memory_writes,
                "nodus_received_events": state.get("nodus_received_events") or {},
            },
        }

    # ── Flush memory writes (non-fatal) ───────────────────────────────────────
    if nodus_result.memory_writes:
        _flush_memory_writes(
            db=db,
            user_id=user_id,
            run_id=run_id,
            memory_writes=nodus_result.memory_writes,
            flow_name=flow_name,
        )

    # ── Emit nodus.execute.completed / .failed ────────────────────────────────
    success = nodus_result.status == "success"
    queue_system_event(
        db=db,
        event_type=(
            SystemEventTypes.NODUS_EXECUTE_COMPLETED
            if success
            else SystemEventTypes.NODUS_EXECUTE_FAILED
        ),
        user_id=user_id,
        trace_id=trace_id,
        source="nodus",
        payload={
            "run_id": run_id,
            "execution_unit_id": execution_unit_id,
            "status": nodus_result.status,
            # NODUS-RESULT-COUNTERS-1 — includes the guest's sys() writes and emits.
            "events_emitted": _effect_count(nodus_result, "events_emitted_count", "emitted_events"),
            "memory_writes": _effect_count(nodus_result, "memory_writes_count", "memory_writes"),
            "error": nodus_result.error,
        },
        required=False,
    )

    # ── Map NodusExecutionResult → flow node contract ─────────────────────────
    execution_summary = build_nodus_execution_summary(nodus_result)
    output_patch: dict = {
        "nodus_status": nodus_result.status,
        "nodus_output_state": nodus_result.output_state,
        "nodus_events": nodus_result.emitted_events,
        "nodus_memory_writes": nodus_result.memory_writes,
        "nodus_execute_result": execution_summary,
    }

    # A run that finished (either way) is no longer waiting on anything. `state` is the
    # runner's live dict, so the pop persists; without it a payload-less wake followed by a
    # completing re-run would leave a stale pending type for a later nodus node to mis-bridge.
    state.pop("nodus_wait_event_type", None)
    # FR-55 (b) — the same for what it saved: a finished node's prior state is not the next one's.
    state.pop(PRIOR_STATE_KEY, None)

    if success:
        logger.info(
            "[nodus.execute] SUCCESS eu=%s events=%d writes=%d",
            execution_unit_id,
            _effect_count(nodus_result, "events_emitted_count", "emitted_events"),
            _effect_count(nodus_result, "memory_writes_count", "memory_writes"),
        )
        return {"status": "SUCCESS", "output_patch": output_patch}

    # Failure path — honour nodus_error_policy
    error_policy: str = str(state.get("nodus_error_policy") or "fail").lower()
    output_patch["nodus_error"] = nodus_result.error

    if error_policy == "retry":
        logger.warning(
            "[nodus.execute] RETRY eu=%s error=%s", execution_unit_id, nodus_result.error
        )
        return {
            "status": "RETRY",
            "error": nodus_result.error,
            "output_patch": output_patch,
        }

    logger.warning(
        "[nodus.execute] FAILURE eu=%s error=%s", execution_unit_id, nodus_result.error
    )
    return {
        "status": "FAILURE",
        "error": nodus_result.error,
        "output_patch": output_patch,
    }


# ── NODUS_SCRIPT_FLOW companion nodes ─────────────────────────────────────────


@register_node("nodus_record_outcome")
def nodus_record_outcome(state: dict, context: dict) -> dict:
    """
    Success-path end node for NODUS_SCRIPT_FLOW.

    Logs the script's result summary and surfaces nodus_execute_result as the
    canonical result key so _extract_execution_result("nodus_execute", state)
    returns the right value.
    """
    logger.info(
        "[nodus_record_outcome] Script completed: events=%d writes=%d",
        len(state.get("nodus_events", [])),
        len(state.get("nodus_memory_writes", [])),
    )
    return {
        "status": "SUCCESS",
        "output_patch": {
            "nodus_execute_result": state.get("nodus_execute_result", {}),
        },
    }


@register_node("nodus_handle_error")
def nodus_handle_error(state: dict, context: dict) -> dict:
    """
    Failure-path end node for NODUS_SCRIPT_FLOW.

    Surfaces the script error in nodus_handled_error so callers can inspect it
    without triggering a flow-level FAILURE.  The flow still ends as SUCCESS
    (the error is data, not a crash).
    """
    error = state.get("nodus_error") or "Nodus script failed"
    logger.warning("[nodus_handle_error] Nodus execution failed: %s", error)
    return {
        "status": "SUCCESS",
        "output_patch": {
            "nodus_handled_error": error,
            "nodus_execute_result": state.get("nodus_execute_result", {}),
        },
    }


# ── nodus.flow nodes ──────────────────────────────────────────────────────────
#
# These nodes compile and run Nodus flow scripts.
#
# Node: nodus.flow.compile  (RTR-1a)
#   Parses a native Nodus workflow {} / goal {} source into its step DAG.
#   State inputs:  nodus_flow_script
#   State outputs: nodus_compiled_flow (DAG structure), nodus_flow_name,
#                  nodus_flow_compile_error
#
# Node: nodus.flow.run
#   Generic PersistentFlowRunner runner for a {start, edges, end} flow dict of
#   REGISTERED nodes (e.g. a register_dynamic_flow definition).
#   State inputs:  nodus_compiled_flow, nodus_flow_name, nodus_flow_input
#   State outputs: nodus_flow_result, nodus_flow_run_id, nodus_flow_status,
#                  nodus_flow_run_error
#
# DEPRECATED chain: NODUS_COMPILE_AND_RUN_FLOW chained compile → run for the
# pre-4.x flow.step() DSL. Native workflows self-orchestrate (deps, parallelism,
# state) and are NOT run via PersistentFlowRunner-over-registered-nodes — register
# them with register_nodus_workflow and run via run_nodus_workflow (RTR-1).


@register_node("nodus.flow.compile")
def nodus_flow_compile_node(state: dict, context: dict) -> dict:
    """
    Parse a native Nodus ``workflow {}`` / ``goal {}`` source and return its step
    dependency DAG (no execution).

    RTR-1a: the pre-4.x ``flow.step()`` DSL is gone; this node now parses the
    native workflow construct. To *run* a workflow, register it with
    ``register_nodus_workflow`` and call ``run_nodus_workflow`` (the RTR-1
    surface) rather than chaining into ``nodus.flow.run``.

    State inputs
    ------------
    nodus_flow_script : str
        Nodus source containing a ``workflow {}`` or ``goal {}`` block.

    State outputs
    -------------
    nodus_compiled_flow : dict
        The extracted DAG: ``{workflow_name, execution_kind, steps, start, edges, end}``.
    nodus_flow_name : str
        The parsed workflow/goal name.
    """
    from AINDY.runtime.nodus_flow_compiler import compile_nodus_flow

    script: Optional[str] = state.get("nodus_flow_script")

    if not script:
        return {
            "status": "FAILURE",
            "error": "nodus.flow.compile requires state['nodus_flow_script']",
            "output_patch": {},
        }

    try:
        compiled_flow = compile_nodus_flow(script)
    except (ValueError, RuntimeError) as exc:
        logger.warning("[nodus.flow.compile] Parse error: %s", exc)
        return {
            "status": "FAILURE",
            "error": str(exc),
            "output_patch": {"nodus_flow_compile_error": str(exc)},
        }

    logger.info(
        "[nodus.flow.compile] Parsed %s %r — steps=%s start=%s end=%s",
        compiled_flow["execution_kind"],
        compiled_flow["workflow_name"],
        compiled_flow["steps"],
        compiled_flow["start"],
        compiled_flow["end"],
    )
    return {
        "status": "SUCCESS",
        "output_patch": {
            "nodus_compiled_flow": compiled_flow,
            "nodus_flow_name": compiled_flow["workflow_name"],
        },
    }


@register_node("nodus.flow.run")
def nodus_flow_run_node(state: dict, context: dict) -> dict:
    """
    Execute a compiled Nodus flow via a nested PersistentFlowRunner.

    State inputs
    ------------
    nodus_compiled_flow : dict
        Flow dict produced by nodus.flow.compile (or compile_nodus_flow).
    nodus_flow_name : str
        Logical name used for FlowRun.flow_name (defaults to "nodus_flow").
    nodus_flow_input : dict, optional
        Initial state for the nested flow run.

    State outputs
    -------------
    nodus_flow_result : dict
        Full result envelope from PersistentFlowRunner.start().
    nodus_flow_run_id : str
        FlowRun.id of the nested run (useful for audit queries).
    nodus_flow_status : str
        "SUCCESS" | "FAILED" from the inner runner.
    """
    compiled_flow: Optional[dict] = state.get("nodus_compiled_flow")
    flow_name: str = str(state.get("nodus_flow_name") or "nodus_flow")

    if not compiled_flow:
        return {
            "status": "FAILURE",
            "error": "nodus.flow.run requires state['nodus_compiled_flow']",
            "output_patch": {},
        }

    db = context["db"]
    user_id: str = str(context.get("user_id") or "")
    initial_state: dict = dict(state.get("nodus_flow_input") or {})

    try:
        runner = PersistentFlowRunner(
            flow=compiled_flow,
            db=db,
            user_id=user_id or None,
            workflow_type="nodus_flow",
        )
        result = runner.start(initial_state, flow_name=flow_name)
    except Exception as exc:
        logger.error("[nodus.flow.run] Runner raised for %r: %s", flow_name, exc)
        return {
            "status": "FAILURE",
            "error": str(exc),
            "output_patch": {"nodus_flow_run_error": str(exc)},
        }

    flow_status = result.get("status", "FAILED")
    logger.info(
        "[nodus.flow.run] %r completed — status=%s run_id=%s",
        flow_name,
        flow_status,
        result.get("run_id"),
    )

    output_patch = {
        "nodus_flow_result": result,
        "nodus_flow_run_id": result.get("run_id"),
        "nodus_flow_status": flow_status,
    }

    if flow_status == "SUCCESS":
        return {"status": "SUCCESS", "output_patch": output_patch}

    return {
        "status": "FAILURE",
        "error": result.get("error") or f"Nodus flow {flow_name!r} failed",
        "output_patch": output_patch,
    }


# ── NODUS_COMPILE_AND_RUN_FLOW ────────────────────────────────────────────────
#
# Two-node flow that compiles a Nodus flow script and immediately runs it.
# Use via PersistentFlowRunner or POST /platform/nodus/flow.
#
# Required initial state keys:
#   nodus_flow_script  str  — Nodus source with flow.step() calls
#   nodus_flow_name    str  — logical name (optional; defaults to "nodus_flow")
#   nodus_flow_input   dict — initial state for the inner flow (optional)

NODUS_COMPILE_AND_RUN_FLOW = {
    "start": "nodus.flow.compile",
    "edges": {
        "nodus.flow.compile": ["nodus.flow.run"],
        "nodus.flow.run": [],
    },
    "end": ["nodus.flow.run"],
}


