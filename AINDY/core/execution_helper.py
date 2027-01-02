from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from fastapi import Request

from AINDY.auth.caller_limit import caller_limit_scope, limit_of_request
from AINDY.core.execution_guard import mark_execution_pipeline_entered
from AINDY.core.execution_pipeline import ExecutionContext, ExecutionPipeline
from AINDY.core.response_adapter import adapt_response
from AINDY.platform_layer.trace_context import get_current_request

logger = logging.getLogger(__name__)


async def execute_with_pipeline(
    request: Request | None,
    route_name: str,
    handler: Callable[[ExecutionContext], Any],
    *,
    user_id: str | None = None,
    input_payload: Any = None,
    metadata: dict[str, Any] | None = None,
    success_status_code: int = 200,
    return_result: bool = False,
):
    """Run ``handler`` inside the ExecutionPipeline for the route named ``route_name``.

    ``route_name`` (or ``metadata["source"]`` when given) is written as ``source`` on every
    system event the request records. **It must fit ``system_events.source`` — 128 characters
    (read it with ``system_event_service.system_event_source_max_length()``).** A longer name is
    a contract violation refused at pipeline entry (FR-41); it is never truncated.
    """
    active_request = request or get_current_request()
    ctx = ExecutionContext.from_request(active_request, route_name)
    trace_id = (metadata or {}).get("trace_id")
    if trace_id:
        ctx.request_id = str(trace_id)
    resolved_user_id = user_id
    if resolved_user_id is None and active_request is not None:
        resolved_user_id = getattr(getattr(active_request, "state", None), "user_id", None)
    ctx.user_id = resolved_user_id
    if input_payload is not None:
        ctx.input_payload = input_payload
    ctx.metadata.update(metadata or {})
    ctx.metadata["status_code"] = success_status_code
    if active_request is not None:
        active_request.state.user_id = resolved_user_id
        active_request.state.execution_context = ctx
        mark_execution_pipeline_entered(active_request)
    pipeline = ExecutionPipeline()
    # DEC-161 — work this request starts is held to the scopes of the key that made it.
    with caller_limit_scope(limit_of_request(active_request)):
        result = await pipeline.run(ctx, handler)
    if return_result:
        return result
    canonical = result.to_response()
    logger.info(
        "response.normalized",
        extra={"route": route_name, "status": canonical.get("status")},
    )
    return adapt_response(route_name, canonical, status_code=success_status_code)


def execute_with_pipeline_sync(
    request: Request | None,
    route_name: str,
    handler: Callable[[ExecutionContext], Any],
    *,
    user_id: str | None = None,
    input_payload: Any = None,
    metadata: dict[str, Any] | None = None,
    success_status_code: int = 200,
    return_result: bool = False,
):
    return asyncio.run(
        execute_with_pipeline(
            request=request,
            route_name=route_name,
            handler=handler,
            user_id=user_id,
            input_payload=input_payload,
            metadata=metadata,
            success_status_code=success_status_code,
            return_result=return_result,
        )
    )

