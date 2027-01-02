from AINDY.auth.caller_limit import bind_recorded_limit, limit_to_record, reset_caller_limit
from AINDY.core.retry_policy import classify_failure as _classify_failure
from AINDY.runtime.flow_engine.runner_completion import (
    capture_flow_completion,
)
from AINDY.runtime.flow_engine.runner_failure import fail_execution
from AINDY.runtime.flow_engine.runner_steps import (
    _advance_to_next_node,
    _check_resources,
    _park_execution_unit,
    _release_slot_on_wait,
    _claim_waiting_run,
    _execute_current_node,
    _handle_node_status,
    _execute_superstep,
    _merge_superstep,
    _queue_node_failure,
    _record_resource_usage,
)
from AINDY.runtime.flow_engine.serialization import (
    _format_execution_response,
    _json_safe,
)
from AINDY.runtime.flow_engine.shared import (
    Session,
    SystemEventTypes,
    emit_event,
    emit_system_event,
    get_trace_id,
    logger,
    normalize_uuid,
    queue_system_event,
    reset_parent_event_id,
    reset_trace_id,
    set_parent_event_id,
    set_trace_id,
    uuid,
)


def _emit_execution_completed(context: dict):
    payload = {
        **context,
        "flow_id": context.get("run_id"),
        "status": "success",
        "context": context,
    }
    return emit_event(SystemEventTypes.EXECUTION_COMPLETED, payload)


def _emit_execution_failed(context: dict):
    payload = {
        **context,
        "flow_id": context.get("run_id"),
        "status": "failed",
        "context": context,
    }
    return emit_event(SystemEventTypes.EXECUTION_FAILED, payload)


class PersistentFlowRunner:
    _emit_execution_completed = staticmethod(_emit_execution_completed)
    _emit_execution_failed = staticmethod(_emit_execution_failed)
    _capture_flow_completion = capture_flow_completion
    _claim_waiting_run = _claim_waiting_run
    _execute_current_node = _execute_current_node
    _check_resources = _check_resources
    _park_execution_unit = _park_execution_unit
    _release_slot_on_wait = _release_slot_on_wait
    _queue_node_failure = _queue_node_failure
    _record_resource_usage = _record_resource_usage
    _handle_node_status = _handle_node_status
    _merge_superstep = _merge_superstep
    _execute_superstep = _execute_superstep

    def _allocate_sequence_numbers(self, run, count: int) -> list[int]:
        """FLOW-PARALLEL-1 phase 0 — a contiguous block of `FlowHistory` ordinals for one superstep.

        Returns ``count`` ordinals in ascending order, to be consumed in **declaration order**.

        ★★ **This exists because the allocation it replaces documented its own precondition, and
        fan-out is what removes it.** The previous code read ``max(sequence_number) + 1`` under
        the comment *"max()+1 is safe: a run's nodes execute sequentially (no concurrent
        writers)"*. That is true today and is exactly what a fan-out group ends — two branches
        allocating concurrently would collide, and `DUR-4`'s fold depends on the ordinal being a
        deterministic total order.

        ★ Allocating for the whole superstep **at the barrier**, rather than per branch as it
        finishes, is what keeps history order and merge order identical: both are declaration
        order, by construction rather than by luck. Design section 4.

        ★ The runner is the only caller and the only `FlowHistory` writer (design section 3c), so
        one read-then-write needs no lock here. **If a second writer is ever introduced this
        becomes a race** — that, not the arithmetic, is the part to protect.
        """
        if count < 1:
            return []
        from sqlalchemy import func as _sqlfunc

        # Imported here, not at module scope: `runtime_only.py`'s CLI entry depends on this
        # module chain not pulling in `AINDY.db` at import time (see CLAUDE.md, CLI entry point).
        from AINDY.db.models.flow_run import FlowHistory

        highest = (
            self.db.query(_sqlfunc.max(FlowHistory.sequence_number))
            .filter(FlowHistory.flow_run_id == run.id)
            .scalar()
            or 0
        )
        return [highest + offset for offset in range(1, count + 1)]
    _advance_to_next_node = _advance_to_next_node

    def __init__(
        self,
        flow: dict,
        db: Session,
        user_id: str = None,
        workflow_type: str = None,
        job_log_id: str = None,
        priority: str = "normal",
    ):
        self.flow = flow
        self.db = db
        self.user_id = normalize_uuid(user_id) if user_id is not None else None
        self.workflow_type = workflow_type
        self.job_log_id = job_log_id
        self.priority = priority

    def _fail_execution(
        self,
        error_message: str,
        *,
        failed_node: str,
        parent_event_id: str | None = None,
    ):
        return fail_execution(
            self,
            self._current_run,
            self._current_state,
            self._root_event_id,
            error_message,
            failed_node=failed_node,
            parent_event_id=parent_event_id,
        )

    def start(self, initial_state: dict, flow_name: str = "default") -> dict:
        from AINDY.db.models.flow_run import FlowRun
        from AINDY.runtime.flow_engine.graph_signature import flow_topology_signature
        from AINDY.platform_layer.async_execution_context import (
            activate_async_execution_context,
            deactivate_async_execution_context,
        )

        async_token = activate_async_execution_context()
        # TEST-ORDER-CONTEXTVAR-1 — this used `ensure_trace_id`, which SETS the ambient trace
        # id with no token when none is current, and nothing here ever reset it. Inside a
        # request the middleware has already set one, so nothing changed; on a scheduler
        # thread (no ambient trace) the first flow pinned that thread's trace id for every
        # later flow it ran — unrelated runs sharing a trace_id. Same value, now with a token,
        # released in the finally below.
        ambient_trace = get_trace_id()
        requested_trace = initial_state.get("trace_id") if isinstance(initial_state, dict) else None
        trace_id = ambient_trace or str(requested_trace or uuid.uuid4())
        ensure_token = None if ambient_trace else set_trace_id(trace_id)
        try:
            return self._start_run(initial_state, flow_name, trace_id)
        finally:
            if ensure_token is not None:
                reset_trace_id(ensure_token)
            deactivate_async_execution_context(async_token)

    def _start_run(self, initial_state: dict, flow_name: str, trace_id: str) -> dict:
        from AINDY.db.models.flow_run import FlowRun
        from AINDY.runtime.flow_engine.graph_signature import flow_topology_signature

        run = FlowRun(
            id=str(uuid.uuid4()),
            flow_name=flow_name,
            workflow_type=self.workflow_type,
            state=_json_safe(initial_state),
            current_node=self.flow["start"],
            status="running",
            trace_id=str(trace_id),
            user_id=self.user_id,
            job_log_id=self.job_log_id,
            # FLOW-GRAPH-SIGNATURE-1: what shape this run was planned against. Recorded at
            # start because that is the only moment the answer is unambiguous — by resume time
            # the registry may hold a different definition, which is the whole point.
            graph_signature=flow_topology_signature(self.flow),
            caller_limit=limit_to_record(),  # DEC-161 — resume() binds it on every drive
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        self._initialize_execution_unit(run, flow_name)

        if isinstance(initial_state, dict):
            if not initial_state.get("trace_id"):
                initial_state["trace_id"] = run.trace_id or str(run.id)
            run.state = _json_safe(initial_state)
            if not run.trace_id:
                run.trace_id = initial_state.get("trace_id") or str(run.id)
            self.db.commit()

        logger.info(
            "FlowRun started: %s (%s/%s)",
            run.id,
            flow_name,
            self.workflow_type,
        )
        from AINDY.runtime import flow_engine as flow_engine_module

        root_event_id = flow_engine_module.emit_system_event(
            db=self.db,
            event_type=SystemEventTypes.EXECUTION_STARTED,
            user_id=self.user_id,
            trace_id=run.trace_id or str(run.id),
            parent_event_id=None,
            source="flow",
            payload={
                "run_id": str(run.id),
                "flow_name": flow_name,
                "workflow_type": self.workflow_type,
                "current_node": self.flow["start"],
            },
            required=True,
        )
        if isinstance(initial_state, dict) and root_event_id:
            initial_state["root_event_id"] = str(root_event_id)
            run.state = _json_safe(initial_state)
            self.db.commit()

        trace_token = set_trace_id(run.trace_id or str(run.id))
        parent_token = set_parent_event_id(str(root_event_id) if root_event_id else None)
        try:
            return self.resume(run.id)
        finally:
            reset_parent_event_id(parent_token)
            reset_trace_id(trace_token)

    def _initialize_execution_unit(self, run, flow_name: str) -> None:
        try:
            from AINDY.core.execution_unit_service import ExecutionUnitService

            tenant_id = str(self.user_id) if self.user_id else ""
            eu = ExecutionUnitService(self.db).create(
                eu_type="flow",
                user_id=self.user_id,
                source_type="flow_run",
                source_id=run.id,
                flow_run_id=run.id,
                status="executing",
                extra={
                    "flow_name": flow_name,
                    "workflow_type": self.workflow_type,
                    "tenant_id": tenant_id,
                    "priority": self.priority,
                },
            )
            if eu is None:
                raise RuntimeError(
                    f"ExecutionUnit creation returned None for flow_run={run.id!r} "
                    f"flow={flow_name!r} - execution cannot start without a valid EU. "
                    f"Check DB connectivity and ExecutionUnit constraints."
                )
            self._eu_id = eu.id
            self._tenant_id = tenant_id
            # ACTIVE-COUNT-WAIT-LEAK-1 — the tenant slot is NOT taken here any more. It is
            # acquired by `_check_resources` at node entry, once, after `can_execute` — the
            # same place a RESUMED runner acquires. Taking it here unconditionally and then
            # asking `can_execute` at the first node judged the run against a count that
            # already included it (QUOTA-ACCRUAL-ORPHAN-1's shape), and left no single
            # point that a WAIT could release and a resume could re-acquire.
        except RuntimeError:
            try:
                run.status = "failed"
                run.error_message = "ExecutionUnit creation failed - execution aborted"
                self.db.commit()
            except Exception:
                pass
            raise
        except Exception as exc:
            logger.warning("[EU] flow hook create failed - non-fatal | error=%s", exc)
            self._eu_id = None
            self._tenant_id = str(self.user_id) if self.user_id else ""

    def resume(self, run_id: str) -> dict:
        from AINDY.db.models.flow_run import FlowHistory, FlowRun
        from AINDY.platform_layer.async_execution_context import (
            activate_async_execution_context,
            deactivate_async_execution_context,
        )
        from AINDY.runtime.flow_engine.graph_signature import (
            flow_topology_signature,
            signatures_conflict,
        )

        async_token = activate_async_execution_context()
        db_run_id = str(run_id)
        run = self.db.query(FlowRun).filter(FlowRun.id == db_run_id).first()
        if not run:
            try:
                return _format_execution_response(
                    status="FAILED",
                    trace_id=db_run_id,
                    result={"error": f"FlowRun {run_id} not found"},
                    events=[],
                    next_action=None,
                    run_id=db_run_id,
                )
            finally:
                deactivate_async_execution_context(async_token)

        # ── FLOW-GRAPH-SIGNATURE-1 ────────────────────────────────────────────
        # Does the shape this run was planned against still match the definition loaded now?
        #
        # ★ Checked BEFORE the claim, deliberately. `move_to_dead_letter` transitions from
        # `waiting`, and `_claim_waiting_run` moves the row to `executing` — so claiming first
        # would leave a quarantined run stuck in `executing` with nothing driving it, which is
        # a worse outcome than the silent resume this guard replaces.
        #
        # ★ Absent on either side means "cannot tell", never "mismatch" — a run predating the
        # column, or a flow no longer registered, must proceed exactly as before. See
        # `signatures_conflict`.
        recorded = getattr(run, "graph_signature", None)
        current = flow_topology_signature(self.flow)
        if signatures_conflict(recorded, current):
            reason = (
                f"flow topology changed while run was suspended: planned against "
                f"{recorded[:12]}…, definition loaded now is {current[:12]}…. Resuming would "
                f"execute this run against a graph it was never planned for."
            )
            logger.error("[FlowRun %s] QUARANTINED — %s", db_run_id, reason)
            try:
                from AINDY.agents.dead_letter_service import move_to_dead_letter

                move_to_dead_letter(self.db, db_run_id, reason=reason)
                return _format_execution_response(
                    status="FAILED",
                    trace_id=str(run.trace_id or db_run_id),
                    result={"error": reason, "quarantined": True},
                    events=[],
                    next_action=None,
                    run_id=db_run_id,
                )
            finally:
                deactivate_async_execution_context(async_token)

        claim_response = self._claim_waiting_run(run, db_run_id)
        if claim_response is not None:
            try:
                return claim_response
            finally:
                deactivate_async_execution_context(async_token)

        # A resumed runner is a fresh object: it never ran `_initialize_execution_unit`, so it
        # has no EU id and no tenant. Recover both from the run, or the slot it acquires at the
        # first node is charged to tenant "" and the EU it parks is nobody's.
        if getattr(self, "_eu_id", None) is None:
            self._tenant_id = str(self.user_id) if self.user_id else ""
            try:
                from AINDY.core.execution_unit_service import ExecutionUnitService

                eus = ExecutionUnitService(self.db)
                eu = eus.get_by_source("flow_run", run.id)
                self._eu_id = eu.id if eu is not None else None
                # The WAIT parked the EU (`_park_execution_unit`). The scheduler callback
                # already moves it waiting → resumed → executing before calling us; a resume
                # that did not come through the callback must do the same, or completion's
                # waiting → completed is an invalid transition. Idempotent either way.
                if eu is not None and eu.status == "waiting":
                    eus.resume_execution_unit(eu.id)
            except Exception as exc:
                logger.debug("[EU] resumed runner could not recover its EU: %s", exc)
                self._eu_id = None

        def _reload_run() -> FlowRun | None:
            return self.db.query(FlowRun).filter(FlowRun.id == db_run_id).first()

        # ★ A COPY, never the ORM attribute itself. `run.state` is a plain JSON column: the
        #   working dict is mutated in place by every merge, and if it IS the loaded value then
        #   `run.state = _json_safe(state)` later assigns something equal to what SQLAlchemy
        #   recorded as the original — no history, no UPDATE, and the snapshot silently never
        #   advances. Production sessions expire on commit, which happened to break the alias
        #   before the first write; a session with `expire_on_commit=False` (every test fixture)
        #   does not, and the WAIT snapshot was lost that way while writing
        #   `NODUS-RESUME-BRIDGE-1`'s second-run test. Correctness must not depend on expiry.
        state = _json_safe(run.state or {})
        if isinstance(state, dict) and not state.get("trace_id"):
            state["trace_id"] = run.trace_id or get_trace_id() or str(run.id)
            run.state = _json_safe(state)
            if not run.trace_id:
                run.trace_id = state["trace_id"]
            self.db.commit()

        root_event_id = state.get("root_event_id") if isinstance(state, dict) else None
        current_node = run.current_node
        trace_token = set_trace_id(
            run.trace_id
            or (state.get("trace_id") if isinstance(state, dict) else str(run.id))
        )
        parent_token = set_parent_event_id(root_event_id)
        context = {
            "run_id": run.id,
            "trace_id": run.trace_id
            or (state.get("trace_id") if isinstance(state, dict) else None),
            "user_id": self.user_id,
            "workflow_type": self.workflow_type,
            "flow_name": run.flow_name,
            "attempts": {},
            "db": self.db,
        }
        self._current_run = run
        self._current_state = state
        # FLOW-PARALLEL-1 phase 1 — a superstep's branches need the execution context, and
        # `_advance_to_next_node` (where the frontier is resolved) does not receive it. Stashed
        # beside the run and state that are already kept here for the same reason.
        self._current_context = context
        self._root_event_id = root_event_id
        # DEC-161 — the run's own limit, whoever is driving it now.
        limit_token = bind_recorded_limit(getattr(run, "caller_limit", None))

        try:
            while True:
                run = _reload_run()
                if not run:
                    return _format_execution_response(
                        status="FAILED",
                        trace_id=db_run_id,
                        result={"error": f"FlowRun {db_run_id} disappeared during execution"},
                        events=[],
                        next_action=None,
                        run_id=db_run_id,
                    )
                input_snapshot = dict(state)
                node_started_event_id = queue_system_event(
                    db=self.db,
                    event_type=SystemEventTypes.FLOW_NODE_STARTED,
                    user_id=self.user_id,
                    trace_id=run.trace_id or str(run.id),
                    parent_event_id=root_event_id,
                    source="flow",
                    payload={
                        "run_id": str(run.id),
                        "workflow_type": self.workflow_type,
                        "node": current_node,
                    },
                    required=True,
                )

                execute_response = self._execute_current_node(
                    run,
                    state,
                    context,
                    current_node,
                    node_started_event_id,
                )
                if execute_response.get("final_response") is not None:
                    return execute_response["final_response"]

                run = _reload_run()
                if not run:
                    return _format_execution_response(
                        status="FAILED",
                        trace_id=db_run_id,
                        result={"error": f"FlowRun {db_run_id} disappeared after node execution"},
                        events=[],
                        next_action=None,
                        run_id=db_run_id,
                    )

                result = execute_response["result"]
                node_status = result["status"]
                patch = result.get("output_patch", {})
                exec_ms = result.get("_execution_time_ms", 0) or execute_response["exec_ms"]

                # DUR-4 / FLOW-PARALLEL-1 phase 0 — ordinals are allocated for the whole
                # SUPERSTEP at the barrier, in declaration order, not per branch as it finishes.
                # A superstep is one node today, so this is exactly the max()+1 it replaces.
                _next_seq = self._allocate_sequence_numbers(run, 1)[0]
                self.db.add(
                    FlowHistory(
                        flow_run_id=run.id,
                        node_name=current_node,
                        status=node_status,
                        input_state=_json_safe(input_snapshot),
                        output_patch=_json_safe(patch),
                        execution_time_ms=exec_ms,
                        error_message=result.get("error"),
                        sequence_number=_next_seq,
                    )
                )
                self.db.commit()
                queue_system_event(
                    db=self.db,
                    event_type=(
                        SystemEventTypes.FLOW_NODE_COMPLETED
                        if node_status in {"SUCCESS", "WAIT"}
                        else SystemEventTypes.FLOW_NODE_FAILED
                    ),
                    user_id=self.user_id,
                    trace_id=run.trace_id or str(run.id),
                    parent_event_id=node_started_event_id,
                    source="flow",
                    payload={
                        "run_id": str(run.id),
                        "workflow_type": self.workflow_type,
                        "node": current_node,
                        "status": node_status,
                        "execution_time_ms": exec_ms,
                        # RETRY-CLASSIFY-1 — the failure's class on a failed attempt, so the
                        # event says WHY the retry gate decided what it did (None otherwise)
                        "retry": (
                            _classify_failure(result, site="flow_node").as_dict()
                            if node_status not in {"SUCCESS", "WAIT"} and isinstance(result, dict)
                            else None
                        ),
                        "error": result.get("error"),
                    },
                    required=True,
                )

                # FLOW-PARALLEL-1 phase 0 — the superstep's branches, in DECLARATION order.
                # One node today; the list is what fan-out lengthens, and it is built here rather
                # than inside per-node status handling because the merge belongs to the superstep.
                self._merge_superstep(
                    state,
                    [{"node": current_node, "patch": patch, "status": node_status}],
                )

                node_response = self._handle_node_status(
                    run,
                    state,
                    context,
                    current_node,
                    result,
                    patch,
                    node_status,
                    node_started_event_id,
                )
                if node_response == "retry":
                    continue
                if node_response is not None:
                    return node_response

                next_response = self._advance_to_next_node(
                    run,
                    state,
                    current_node,
                    node_started_event_id,
                )
                if isinstance(next_response, dict):
                    return next_response
                current_node = next_response
        finally:
            reset_caller_limit(limit_token)
            reset_parent_event_id(parent_token)
            reset_trace_id(trace_token)
            deactivate_async_execution_context(async_token)
