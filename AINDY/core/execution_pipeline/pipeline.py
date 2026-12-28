from AINDY.core.execution_pipeline.context import ExecutionResult
from AINDY.core.execution_pipeline.resources import (
    _safe_check_quota,
    _safe_finalize_eu,
    _safe_rollback_handler_work,
    _safe_require_eu,
    _safe_rm_mark_completed,
    _safe_rm_mark_started,
    _safe_rm_record_and_complete,
)
from AINDY.core.execution_pipeline.runtime_state import (
    _handle_contract_violation,
    _inject_execution_envelope,
    _record_side_effect,
    _requires_route_side_effects,
    _safe_bind_syscall_unit,
    _safe_reset_current_execution_context,
    _safe_reset_parent_event,
    _safe_reset_pipeline_active,
    _safe_set_current_execution_context,
    _safe_set_parent_event,
    _safe_set_pipeline_active,
    _safe_unbind_syscall_unit,
    _set_event_refs,
)
from AINDY.core.execution_pipeline.shared import (
    Any,
    Callable,
    HTTPException,
    Response,
    _METRICS_AVAILABLE,
    aindy_active_executions_total,
    execution_duration_seconds,
    execution_total,
    inspect,
    logger,
    time,
)
from AINDY.core.execution_pipeline.signals import (
    _apply_event_signals,
    _apply_execution_hints,
    _apply_execution_signals,
    _apply_log_signal,
    _apply_memory_signals,
    _extract_execution_result_and_signals,
    _extract_memory_context_count,
    _merge_queued_signals,
    _safe_capture_memory_hint,
    _safe_recall_memory_count,
)


class ExecutionPipeline:
    _record_side_effect = _record_side_effect
    _requires_route_side_effects = _requires_route_side_effects
    _safe_set_parent_event = _safe_set_parent_event
    _safe_reset_parent_event = _safe_reset_parent_event
    _set_event_refs = _set_event_refs
    _handle_contract_violation = _handle_contract_violation
    _safe_set_pipeline_active = _safe_set_pipeline_active
    _safe_reset_pipeline_active = _safe_reset_pipeline_active
    _safe_set_current_execution_context = _safe_set_current_execution_context
    _safe_reset_current_execution_context = _safe_reset_current_execution_context
    _safe_bind_syscall_unit = _safe_bind_syscall_unit
    _safe_unbind_syscall_unit = _safe_unbind_syscall_unit
    _inject_execution_envelope = _inject_execution_envelope
    _extract_memory_context_count = _extract_memory_context_count
    _apply_execution_hints = _apply_execution_hints
    _extract_execution_result_and_signals = _extract_execution_result_and_signals
    _apply_execution_signals = _apply_execution_signals
    _merge_queued_signals = _merge_queued_signals
    _apply_memory_signals = _apply_memory_signals
    _apply_event_signals = _apply_event_signals
    _apply_log_signal = _apply_log_signal
    _safe_capture_memory_hint = _safe_capture_memory_hint
    _safe_recall_memory_count = _safe_recall_memory_count
    _safe_require_eu = _safe_require_eu
    _safe_check_quota = _safe_check_quota
    _safe_rm_mark_started = _safe_rm_mark_started
    _safe_rm_mark_completed = _safe_rm_mark_completed
    _safe_rm_record_and_complete = _safe_rm_record_and_complete
    _safe_finalize_eu = _safe_finalize_eu
    _safe_rollback_handler_work = _safe_rollback_handler_work

    async def run(self, ctx, handler: Callable[[Any], Any]) -> ExecutionResult:
        from AINDY.core import execution_pipeline as execution_pipeline_module

        trace_id = str(ctx.request_id)
        ctx.metadata.setdefault("trace_id", trace_id)
        # FR-41: the event source is the route name, a literal — check it fits the column HERE,
        # once, rather than letting every request's required `execution.started` fail at WARNING
        # and proceed unrecorded. Enforced like every other contract violation.
        from AINDY.core.system_event_service import check_system_event_source

        source_violation = check_system_event_source(ctx.metadata.get("source") or ctx.route_name)
        if source_violation:
            self._handle_contract_violation(source_violation)
        required_side_effects = self._requires_route_side_effects(ctx)
        started_event_id: str | None = None
        parent_token: Any = None
        pipeline_token: Any = None
        execution_ctx_token: Any = None
        syscall_unit_tokens: Any = None
        rm_started = False

        logger.info("execution.entry=PIPELINE", extra={"route": ctx.route_name, "trace_id": trace_id})
        logger.info("pipeline.entry", extra={"route": ctx.route_name})
        metrics_available = execution_pipeline_module._METRICS_AVAILABLE
        active_metric = execution_pipeline_module.aindy_active_executions_total
        duration_metric = execution_pipeline_module.execution_duration_seconds
        total_metric = execution_pipeline_module.execution_total

        if metrics_available:
            try:
                active_metric.inc()
            except Exception:
                pass

        try:
            # Mark the pipeline active BEFORE emitting its own execution.started.
            # The ExecutionContract guard (system_event_service) rejects any
            # execution.* event emitted while is_pipeline_active() is False and no
            # async-execution context is set. A pipeline must satisfy that guard for
            # its OWN first event — otherwise it depends on an ambient outer context
            # that a nested/background invocation may not have (e.g. an app tool run
            # from a scheduler-driven agent resume: no request pipeline, and the
            # async context may not have propagated across the call boundary). When
            # the guard raised here it was swallowed by _safe_emit_event, but on
            # PostgreSQL the failed INSERT had already aborted the run's transaction,
            # cascading into InFailedSqlTransaction on every later query (#152).
            # Setting pipeline_active first makes the pipeline self-consistent so its
            # execution.started always passes the guard, independent of ambient state.
            pipeline_token = self._safe_set_pipeline_active()
            started_event_id = self._safe_emit_event(
                ctx,
                event_type="execution.started",
                payload={"route_name": ctx.route_name},
                required=required_side_effects,
            )
            parent_token = self._safe_set_parent_event(started_event_id)
            execution_ctx_token = self._safe_set_current_execution_context(ctx)
            self._safe_require_eu(ctx)
            if not self._safe_check_quota(ctx, started_event_id):
                from AINDY.kernel.resource_manager import QUOTA_BACKEND_UNAVAILABLE

                if str(ctx.metadata.get("quota_refusal_reason") or "").startswith(QUOTA_BACKEND_UNAVAILABLE):
                    # DEC-156 (b): the tenant is not over a limit; the runtime cannot tell. A 429
                    # would tell the client to back off and retry here; a 503 says go elsewhere.
                    return ExecutionResult(
                        success=False,
                        error="Quota backend unavailable",
                        metadata={**ctx.metadata, "status_code": 503, "detail": "Quota backend unavailable; admission refused (AINDY_QUOTA_FAIL_CLOSED)."},
                    )
                return ExecutionResult(
                    success=False,
                    error="Tenant concurrency limit exceeded",
                    metadata={**ctx.metadata, "status_code": 429, "detail": "Too many concurrent executions for this tenant."},
                )
            self._safe_rm_mark_started(ctx)
            rm_started = True
            syscall_unit_tokens = self._safe_bind_syscall_unit(ctx)
            handler_start = time.monotonic()
            # DEC-158 — mark the handler's window, so an event emitted on the handler's own
            # session during it rides the handler's transaction instead of committing it.
            from AINDY.platform_layer.trace_context import reset_handler_active, set_handler_active

            handler_token = set_handler_active(True)
            try:
                result = handler(ctx)
                if inspect.isawaitable(result):
                    result = await result
            finally:
                reset_handler_active(handler_token)
            # EVENT-OUTBOX-1 (DEC-062) — the handler RETURNED: its work stands. A failure in the
            # post-handler machinery below (signals, envelope, events) must not roll it back;
            # only a handler that raised has "work that did not happen".
            ctx.metadata["handler_returned"] = True
            if isinstance(result, Response):
                self._handle_contract_violation("ExecutionContract violation: raw Response returned")
            result, signals = self._extract_execution_result_and_signals(result)
            signals = self._merge_queued_signals(ctx, signals)

            # EU-WAIT-SIGNAL-DEAD-1 (2026-09-15) — there is no request-level WAIT. A request's
            # execution unit describes the request; when the handler returns, the request is done
            # and the unit completes. What waits is the FlowRun (or AgentRun) the handler started,
            # on its own row with its own resume path. The `ExecutionWaitSignal` branch that used
            # to sit here parked a unit nothing could ever resume — a route has no continuation —
            # and its resume callback rolled back on close anyway.
            injected_count = self._apply_execution_signals(ctx, signals)
            memory_context_count = max(
                self._extract_memory_context_count(result),
                injected_count,
                self._safe_recall_memory_count(ctx),
            )
            duration_ms = round((time.monotonic() - handler_start) * 1000, 2)
            self._safe_rm_record_and_complete(ctx, duration_ms)
            rm_started = False
            if metrics_available:
                try:
                    duration_metric.labels(route=ctx.route_name).observe(duration_ms / 1000)
                    total_metric.labels(route=ctx.route_name, status="success").inc()
                except Exception:
                    pass
            result = self._inject_execution_envelope(ctx, result, duration_ms)

            completed_event_id = self._safe_emit_event(
                ctx,
                event_type="execution.completed",
                parent_event_id=started_event_id,
                required=required_side_effects,
                payload={"route_name": ctx.route_name, "success": True},
            )
            self._set_event_refs(ctx, started_event_id, terminal_event_id=completed_event_id, completed=True)
            self._safe_finalize_eu(ctx, "completed")
            logger.info("execution.completed", extra={"route": ctx.route_name, "success": True})
            return ExecutionResult(
                success=True,
                data=result,
                memory_context_count=memory_context_count,
                metadata=ctx.metadata,
            )
        except HTTPException as exc:
            self._safe_rollback_handler_work(ctx)
            failed_event_id = self._safe_emit_event(
                ctx,
                event_type="execution.failed",
                parent_event_id=started_event_id,
                required=required_side_effects,
                payload={"route_name": ctx.route_name, "status_code": exc.status_code, "detail": exc.detail},
            )
            self._set_event_refs(ctx, started_event_id, terminal_event_id=failed_event_id, completed=False)
            self._safe_finalize_eu(ctx, "failed")
            logger.info("execution.completed", extra={"route": ctx.route_name, "success": False})
            if metrics_available:
                try:
                    total_metric.labels(route=ctx.route_name, status="failed").inc()
                except Exception:
                    pass
            return ExecutionResult(
                success=False,
                error=str(exc.detail),
                metadata={**ctx.metadata, "status_code": exc.status_code, "detail": exc.detail},
            )
        except Exception as exc:
            self._safe_rollback_handler_work(ctx)
            failed_event_id = self._safe_emit_event(
                ctx,
                event_type="execution.failed",
                parent_event_id=started_event_id,
                required=required_side_effects,
                payload={"route_name": ctx.route_name, "detail": str(exc)},
            )
            self._set_event_refs(ctx, started_event_id, terminal_event_id=failed_event_id, completed=False)
            self._safe_finalize_eu(ctx, "failed")
            logger.exception("execution.failed", extra={"route": ctx.route_name})
            if metrics_available:
                try:
                    total_metric.labels(route=ctx.route_name, status="failed").inc()
                except Exception:
                    pass
            return ExecutionResult(
                success=False,
                error=str(exc),
                metadata={**ctx.metadata, "status_code": 500, "detail": str(exc)},
            )
        finally:
            if metrics_available:
                try:
                    active_metric.dec()
                except Exception:
                    pass
            self._safe_unbind_syscall_unit(syscall_unit_tokens)
            if rm_started:
                self._safe_rm_mark_completed(ctx)
            self._safe_finalize_eu(ctx, "failed")
            self._safe_reset_current_execution_context(execution_ctx_token)
            self._safe_reset_pipeline_active(pipeline_token)
            self._safe_reset_parent_event(parent_token)

    def _safe_emit_event(
        self,
        ctx,
        *,
        event_type: str,
        payload: dict[str, Any] | None = None,
        parent_event_id: str | None = None,
        required: bool = False,
    ) -> str | None:
        # Explicit re-entrance guard: if a previous emission already failed (broken DB
        # session), skip rather than looping through the same dead path again. This makes
        # the loop-prevention a first-class invariant instead of relying on the broad
        # except-catch below being stable. See EVENT-1 in TECH_DEBT.md.
        if ctx.metadata.get("_emission_failed"):
            return None

        side_effect_name = f"system_event.{event_type}"
        db = ctx.metadata.get("db")
        if db is None:
            if required:
                self._record_side_effect(
                    ctx,
                    side_effect_name,
                    status="missing",
                    required=True,
                    error="db session is absent",
                )
            return None
        try:
            from AINDY.core.system_event_service import emit_system_event

            event_id = emit_system_event(
                db=db,
                event_type=event_type,
                user_id=ctx.user_id,
                trace_id=ctx.request_id,
                parent_event_id=parent_event_id,
                source=str(ctx.metadata.get("source") or ctx.route_name),
                payload=payload or {},
                required=required,
                skip_memory_capture=bool(ctx.metadata.get("disable_memory_capture")),
            )
            if not event_id:
                self._record_side_effect(
                    ctx,
                    side_effect_name,
                    status="missing",
                    required=required,
                    error="emit_system_event returned no event id",
                )
                return None
            self._record_side_effect(ctx, side_effect_name, status="ok", required=required)
            return str(event_id)
        except Exception as exc:
            ctx.metadata["_emission_failed"] = True
            self._record_side_effect(
                ctx,
                side_effect_name,
                status="failed",
                required=required,
                error=exc,
            )
            logger.warning("execution.event_emit_skipped", exc_info=True)
            return None
