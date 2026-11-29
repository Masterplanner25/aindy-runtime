"""
AGENT-APPROVE-001a: approve idempotency contract.
AGENT-APPROVE-001b: approve returns immediately; execution runs in a background thread.

Three shapes covering the realistic failure modes described in the ticket:
  1. Sequential double-approve — second call returns run state, never calls execute_run again.
  2. Repro shape (cancel mid-execution + retry) — second call sees status "executing",
     CAS returns rowcount=0, execute_run not called again.
  3. Concurrent race repro — CAS UPDATE WHERE status='pending_approval' returns rowcount=0
     for a caller that arrives after the first commit, proving the DB-level guarantee.

Tests 1 and 2 exercise the real route (POST /apps/agent/runs/{run_id}/approve) so that
the full ExecutionPipeline → approve_agent_run_runtime → approve_run chain is covered.
Test 3 validates the CAS rowcount invariant directly against the shared session.

Since AGENT-APPROVE-001b, execute_run fires in a daemon background thread. All three
shapes use threading.Event to wait for the background thread before asserting call counts.
"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update as sqla_update
from sqlalchemy.orm import sessionmaker

from AINDY.db.models import AgentRun
from AINDY.platform_layer import registry
from AINDY.services.auth_service import get_current_user

pytestmark = pytest.mark.runtime_only


@pytest.fixture
def runtime_only_client(runtime_only_app):
    # agent_router was extracted to aindy-apps-monolith; include the deprecated
    # runtime copy here so these HTTP-contract tests can reach /apps/agent/* routes.
    from AINDY.routes.agent_router import router as _agent_router
    runtime_only_app.include_router(_agent_router, prefix="/apps")
    with TestClient(runtime_only_app, raise_server_exceptions=False) as c:
        yield c

_FAKE_TOKEN = {
    "execution_token": "test-execution-token",
    "granted_tools": [],
    "allowed_capabilities": ["agent.execute"],
    "issued_at": "2026-01-01T00:00:00+00:00",
    "expires_at": "2026-01-02T00:00:00+00:00",
}


def _fake_user() -> dict:
    uid = str(uuid.uuid4())
    return {"sub": uid, "user_id": uid, "is_admin": False, "auth_type": "jwt"}


def _make_pending_run(db, *, user_id: uuid.UUID) -> AgentRun:
    run = AgentRun(
        user_id=user_id,
        goal="idempotency test",
        plan={"steps": []},
        executive_summary="idempotency test",
        overall_risk="low",
        status="pending_approval",
        steps_total=0,
        correlation_id=f"run_{uuid.uuid4()}",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _approving_evaluator(_payload: dict) -> dict:
    return {"decision": "execute", "priority": 0.9, "reason": "approved — test sentinel"}


# ---------------------------------------------------------------------------
# Shape 1: sequential double-approve — second call returns without executing
# ---------------------------------------------------------------------------

@pytest.fixture
def private_session_factory(runtime_only_app, monkeypatch, tmp_path):
    """App and test on their own connections (`build_private_engine`).

    On the shared SQLite fixture every session is one raw connection under `StaticPool`, so
    closing the pipeline's own-session recall (DEC-106) resets it and rolls back the outer
    transaction, erasing the run between the two approves. That is the fixture, not the route.
    """
    from AINDY.db.database import get_db
    from tests.fixtures.client import _patch_session_aliases
    from tests.fixtures.db import build_private_engine

    engine = build_private_engine(tmp_path / "approve_idempotency.db")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    _patch_session_aliases(monkeypatch, factory, engine)

    def _get_private_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    runtime_only_app.dependency_overrides[get_db] = _get_private_db
    yield factory
    engine.dispose()


def test_sequential_double_approve_executes_once(
    runtime_only_app, runtime_only_client, private_session_factory, monkeypatch
):
    """Second approve on an already-approved run must not call execute_run a second time.

    Since AGENT-APPROVE-001b, execute_run fires in a background thread. The test
    uses threading.Event to wait for the first execution before asserting call counts.
    """
    user = _fake_user()
    uid = user["sub"]
    runtime_only_app.dependency_overrides[get_current_user] = lambda: user
    monkeypatch.setitem(registry._trigger_evaluators, "user", _approving_evaluator)

    with private_session_factory() as seed:
        run_id = str(_make_pending_run(seed, user_id=uuid.UUID(uid)).id)

    execute_calls: list[str] = []
    execute_event = threading.Event()

    def _fake_execute(*, run_id, user_id, db):
        execute_calls.append(str(run_id))
        execute_event.set()
        return {"run_id": str(run_id), "status": "completed"}

    with (
        patch("AINDY.agents.agent_runtime.approvals.mint_token", return_value=_FAKE_TOKEN),
        patch("AINDY.agents.agent_runtime.execute_run", side_effect=_fake_execute),
        patch("AINDY.agents.agent_runtime.approvals.record_agent_event", return_value="evt-1"),
    ):
        r1 = runtime_only_client.post(f"/apps/agent/runs/{run_id}/approve")
        assert execute_event.wait(timeout=5), "background execute_run did not fire within 5 s"
        r2 = runtime_only_client.post(f"/apps/agent/runs/{run_id}/approve")

    assert r1.status_code == 200, f"first approve failed: {r1.status_code} {r1.json()}"
    assert r2.status_code == 200, f"second approve should return run state: {r2.status_code} {r2.json()}"
    assert len(execute_calls) == 1, (
        f"execute_run should be called exactly once; called {len(execute_calls)} times"
    )


# ---------------------------------------------------------------------------
# Shape 2: repro (cancel mid-execution + retry) — execute_run not called again
# ---------------------------------------------------------------------------

def test_repro_cancel_retry_executes_once(
    runtime_only_app, runtime_only_client, private_session_factory, monkeypatch
):
    """
    Repro shape: first approve starts, execute_run runs in background (status='executing').
    Client retries. Second approve sees status 'executing', CAS returns rowcount=0.

    Since AGENT-APPROVE-001b, execute_run fires in a background thread. The test
    waits for the first execution to commit 'executing' before issuing the retry.

    Private engine, like shape 1. On the shared fixture the background thread's
    `bg_db.close()` runs AFTER `execute_event` is set, and closing any session under
    `StaticPool` rolls back the one shared transaction; when that close landed while the
    retry was reading, the run vanished and the retry got 404 "Run not found or not
    approvable" (seen once in CI, 2026-11-29, run 46222457070).
    """
    user = _fake_user()
    uid = user["sub"]
    runtime_only_app.dependency_overrides[get_current_user] = lambda: user
    monkeypatch.setitem(registry._trigger_evaluators, "user", _approving_evaluator)

    with private_session_factory() as seed:
        run = _make_pending_run(seed, user_id=uuid.UUID(uid))
        run_id = str(run.id)
        run_db_id = run.id

    execute_calls: list[str] = []
    execute_event = threading.Event()

    def _fake_execute_sets_executing(*, run_id, user_id, db):
        execute_calls.append(str(run_id))
        # Simulate server committing "executing" while client has already cancelled.
        db.execute(
            sqla_update(AgentRun)
            .where(AgentRun.id == run_db_id)
            .values(status="executing")
            .execution_options(synchronize_session=False)
        )
        db.commit()
        execute_event.set()
        return {"run_id": str(run_id), "status": "executing"}

    with (
        patch("AINDY.agents.agent_runtime.approvals.mint_token", return_value=_FAKE_TOKEN),
        patch("AINDY.agents.agent_runtime.execute_run", side_effect=_fake_execute_sets_executing),
        patch("AINDY.agents.agent_runtime.approvals.record_agent_event", return_value="evt-2"),
    ):
        r1 = runtime_only_client.post(f"/apps/agent/runs/{run_id}/approve")
        # Wait for background execution to commit 'executing' before the retry sees it.
        assert execute_event.wait(timeout=5), "background execute_run did not fire within 5 s"
        # r1 represents the request the client cancelled; server kept running and set "executing".
        r2 = runtime_only_client.post(f"/apps/agent/runs/{run_id}/approve")

    assert r1.status_code == 200, f"first approve failed: {r1.status_code} {r1.json()}"
    assert r2.status_code == 200, f"retry approve should return run state: {r2.status_code} {r2.json()}"
    assert len(execute_calls) == 1, (
        f"execute_run should be called exactly once; called {len(execute_calls)} times"
    )


# ---------------------------------------------------------------------------
# Shape 3: concurrent race — CAS rowcount=0 for a second concurrent attempt
# ---------------------------------------------------------------------------

def test_concurrent_race_repro_cas_rowcount(private_session_factory, monkeypatch):
    """
    Concurrent race: after approve_run commits 'approved', any concurrent
    UPDATE WHERE status='pending_approval' returns rowcount=0.

    This is the DB-level proof that the CAS prevents double execution when
    two callers both read 'pending_approval' before either commits.
    Under PostgreSQL READ COMMITTED the second UPDATE also blocks until the
    first commits, then finds rowcount=0. Under SQLite (test harness) the
    operations serialize naturally and the result is the same.

    Private engine: on the shared fixture the background thread's session close could roll
    back the one shared transaction, deleting the run, and the CAS below would then return
    rowcount=0 because there was no row at all. The liveness read before it rules that out.
    """
    from AINDY.agents.agent_runtime.approvals import approve_run

    user_id = uuid.uuid4()
    with private_session_factory() as seed:
        run = _make_pending_run(seed, user_id=user_id)
        run_db_id = run.id

    execute_calls: list[str] = []
    execute_event = threading.Event()

    def _fake_execute(*, run_id, user_id, db):
        execute_calls.append(str(run_id))
        execute_event.set()
        return {"run_id": str(run_id), "status": "completed"}

    with (
        patch("AINDY.agents.agent_runtime.approvals.mint_token", return_value=_FAKE_TOKEN),
        patch("AINDY.agents.agent_runtime.execute_run", side_effect=_fake_execute),
        patch("AINDY.agents.agent_runtime.approvals.record_agent_event", return_value="evt-3"),
    ):
        with private_session_factory() as caller_db:
            approve_run(run_id=str(run_db_id), user_id=str(user_id), db=caller_db)

    assert execute_event.wait(timeout=5), "background execute_run did not fire within 5 s"
    assert len(execute_calls) == 1

    # Simulate what the "second concurrent caller's" CAS UPDATE would see.
    # Both callers read 'pending_approval' before either committed; the first
    # caller already won and committed 'approved'. The second caller's UPDATE
    # must return rowcount=0, proving execute_run would not be called.
    with private_session_factory() as second_caller:
        # Liveness: the row is there and past pending_approval, so rowcount=0 below is the
        # CAS refusing, not a missing row.
        assert second_caller.get(AgentRun, run_db_id).status == "approved"
        rows = second_caller.execute(
            sqla_update(AgentRun)
            .where(AgentRun.id == run_db_id, AgentRun.status == "pending_approval")
            .values(status="approved", approved_at=datetime.now(timezone.utc))
            .execution_options(synchronize_session=False)
        ).rowcount
        second_caller.commit()

    assert rows == 0, (
        f"Concurrent second approve CAS must return rowcount=0 (status already past "
        f"pending_approval); got {rows}. Without this guarantee, a second concurrent "
        f"caller would call execute_run again."
    )
