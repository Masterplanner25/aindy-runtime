"""The caller's limit outlives the request that set it (DEC-161).

A script can be parked and resumed, scheduled, or handed to a background job. Each record keeps the
limit, and whatever runs it later is held to the record's limit, not its own. The fixtures and the
"what did the script write" reader are `test_script_caller_scopes`'s.
"""
from __future__ import annotations

import ast
import contextvars
from pathlib import Path

import pytest

from AINDY.auth.caller_limit import CallerLimit, caller_limit_scope, current_caller_limit
from tests.unit.test_script_caller_scopes import (  # noqa: F401  (fixtures)
    ALICE,
    SYS_WRITE,
    client,
    in_process_worker,
    key,
    session,
    written,
)

pytestmark = pytest.mark.runtime_only

EVENT = "go.161"
PARKS_THEN_WRITES = f'await_event("{EVENT}", nil)\n{SYS_WRITE}'
NARROW = CallerLimit(frozenset({"flow.execute"}))


def _elsewhere(fn):
    """Run ``fn`` with no context of ours, as another thread or host would."""
    return contextvars.Context().run(fn)


# -- parked and resumed ------------------------------------------------------------------------


def _resume(db_session_factory, run_id: str) -> dict:
    """What the scheduler does for a delivered event: put it in the state, drive the run."""
    from AINDY.db.models.flow_run import FlowRun
    from AINDY.runtime.flow_engine import FLOW_REGISTRY, PersistentFlowRunner

    db = db_session_factory()
    try:
        run = db.query(FlowRun).filter(FlowRun.id == run_id).one()
        state = dict(run.state)
        state["event"] = {"ok": True}
        state["nodus_received_events"] = {EVENT: {"ok": True}}
        run.state = state
        db.commit()
        runner = PersistentFlowRunner(
            flow=FLOW_REGISTRY["nodus_execute"], db=db, user_id=ALICE, workflow_type=run.workflow_type
        )
        return runner.resume(run_id)
    finally:
        db.close()


def _park(client, headers) -> str:  # noqa: F811
    body = client.post("/platform/nodus/run", json={"script": PARKS_THEN_WRITES}, headers=headers).json()
    assert body["data"]["status"] == "WAITING", body
    return body["data"]["run_id"]


def test_a_resumed_script_keeps_its_limit(client, key, written, db_session_factory):  # noqa: F811
    run_id = _park(client, key("flow.execute"))
    _elsewhere(lambda: _resume(db_session_factory, run_id))
    assert written() == 0

    run_id = _park(client, key("flow.execute", "memory.write"))  # control: it does resume and write
    result = _elsewhere(lambda: _resume(db_session_factory, run_id))
    assert written() == 1, result


def test_whoever_wakes_a_run_does_not_lend_it_their_limit(client, session, written, db_session_factory):  # noqa: F811
    run_id = _park(client, session)

    def _woken_by_a_scoped_key():
        with caller_limit_scope(NARROW):
            result = _resume(db_session_factory, run_id)
            assert current_caller_limit() == NARROW  # and the waker has its own back
            return result

    result = _elsewhere(_woken_by_a_scoped_key)
    assert written() == 1, result


def test_the_off_switch_also_covers_a_recorded_limit(client, key, written, db_session_factory, monkeypatch):  # noqa: F811
    run_id = _park(client, key("flow.execute"))
    monkeypatch.setenv("AINDY_SCRIPT_CALLER_LIMIT", "0")
    _elsewhere(lambda: _resume(db_session_factory, run_id))
    assert written() == 1


# -- scheduled ---------------------------------------------------------------------------------


@pytest.mark.parametrize("scopes, count", [(("flow.execute",), 0), (("flow.execute", "memory.write"), 1)])
def test_a_scheduled_script_keeps_its_limit(client, key, written, db_session_factory, monkeypatch, scopes, count):  # noqa: F811
    from AINDY.db.models.nodus_scheduled_job import NodusScheduledJob
    from AINDY.runtime import nodus_schedule_service

    created: list[dict] = []
    columns = [c.name for c in NodusScheduledJob.__table__.columns]
    monkeypatch.setattr(
        nodus_schedule_service, "_register_with_scheduler",
        lambda row, _trigger: created.append({c: getattr(row, c) for c in columns}),
    )
    response = client.post(
        "/platform/nodus/schedule", json={"script": SYS_WRITE, "cron": "0 3 * * *"}, headers=key(*scopes)
    )
    assert response.status_code == 201, response.text
    assert created[0]["caller_limit"]["scopes"] == sorted(scopes)

    # The shared fixture's transaction loses the row when the request ends, so put back exactly
    # what the route stored before firing it.
    db = db_session_factory()
    db.add(NodusScheduledJob(**created[0]))
    db.commit()
    _elsewhere(lambda: nodus_schedule_service._run_scheduled_nodus_job(created[0]["id"]))
    db.close()
    assert written() == count


# -- background jobs ---------------------------------------------------------------------------


@pytest.fixture
def seen(monkeypatch):
    """A job handler that records the limit it ran under."""
    from AINDY.platform_layer import async_job_service

    limits: list = []
    monkeypatch.setitem(
        async_job_service._JOB_REGISTRY, "test.161", lambda payload, db: limits.append(current_caller_limit())
    )
    return limits


@pytest.mark.parametrize("limit", [NARROW, None])
def test_a_background_job_keeps_its_limit(client, seen, db_session_factory, limit):  # noqa: F811
    from AINDY.platform_layer import async_job_service as jobs

    def _defer():
        with caller_limit_scope(limit):
            return jobs.defer_async_job(
                task_name="test.161", payload={}, user_id=ALICE, source="test", decision={"decision": "defer"}
            )

    log_id = _elsewhere(_defer)

    def _run_by_someone_else():
        with caller_limit_scope(CallerLimit(frozenset({"event.emit"}))):
            jobs._execute_job(log_id, "test.161", {})

    _elsewhere(_run_by_someone_else)
    assert seen == [limit]


def test_a_submitted_job_keeps_its_limit(client, seen, db_session_factory):  # noqa: F811
    from AINDY.db.models.job_log import JobLog
    from AINDY.platform_layer import async_job_service as jobs

    def _submit():
        with caller_limit_scope(NARROW):
            return jobs.submit_async_job(task_name="test.161", payload={}, user_id=ALICE, source="test")

    log_id = _elsewhere(_submit)
    db = db_session_factory()
    try:
        assert db.get(JobLog, str(log_id)).caller_limit == NARROW.to_payload()
    finally:
        db.close()


# -- nothing creates one of these records without deciding -------------------------------------

#: Jobs the runtime starts for itself; no caller's script runs in them.
_SYSTEM_JOB_LOGS = {
    "platform_layer/scheduler_service.py",  # run_task_now: a callable the runtime supplies
    "runtime/nodus_schedule_service.py",  # the log of a schedule's fire; the schedule carries it
}


def test_every_created_record_says_what_its_limit_is():
    root = Path(__file__).resolve().parents[2] / "AINDY"
    found, missing = 0, []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).as_posix()
        if rel.startswith("db/models/"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
                continue
            if node.func.id not in {"FlowRun", "JobLog", "NodusScheduledJob"}:
                continue
            found += 1
            if node.func.id == "JobLog" and rel in _SYSTEM_JOB_LOGS:
                continue
            if "caller_limit" not in {k.arg for k in node.keywords}:
                missing.append(f"{rel}:{node.lineno} {node.func.id}")
    assert found >= 6, "the scan found too few creators to mean anything"
    assert missing == []
