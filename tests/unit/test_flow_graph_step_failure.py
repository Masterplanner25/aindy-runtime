"""DEC-149 — a registered flow-graph workflow whose step fails is a FAILED run.

nodus absorbs a step's `throw`: `run_workflow(w)` returns a map naming the failed steps and the
script carries on, so the worker replied `success` and the run was recorded as one. Driven
through the real worker and the real flow runner; asserting on the composed source alone would
pass whatever nodus does with it.

Mutation-checked: restoring the bare `run_workflow(<name>)` invocation fails every failure test
here, while the controls (success, tolerated failure, wait) stay green.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.orm import sessionmaker

from AINDY.platform_layer.extension_policy import OWNER_FIRST_PARTY_APP
from AINDY.runtime import nodus_workflow_registry as nwr

pytestmark = pytest.mark.runtime_only

THROWS = """workflow w {
  step a { throw("boom") }
  step b after a { set_state("b", 2) }
}"""
SUCCEEDS = """workflow w {
  step a { set_state("a", 1) }
  step b after a { set_state("b", 2) }
}"""
TOLERATED = """workflow w {
  step a with { allow_failure: true } { throw("boom") }
  step b { set_state("b", 2) }
}"""


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    """nodus keeps workflow records under the cwd; keep them out of the repo and of each other."""
    pytest.importorskip("nodus.runtime.embedding")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODUS_WORKFLOW_STORE_BACKEND", "sqlite")
    nwr._NODUS_WORKFLOWS.clear()
    yield
    nwr._NODUS_WORKFLOWS.clear()


def _register(source: str) -> dict:
    nwr.register_nodus_workflow(
        "wf", source, kind="flow-graph", owner_class=OWNER_FIRST_PARTY_APP,
        allow_legacy_missing_provenance=True,
    )
    return nwr.get_nodus_workflow("wf")


def _run_script(script: str) -> dict:
    from AINDY.runtime import nodus_worker

    return nodus_worker.run_one({
        "script": script, "filename": "wf.nd", "state": {}, "user_id": "u",
        "execution_unit_id": str(uuid.uuid4()), "max_execution_ms": 20000,
    })


def _run(source: str) -> dict:
    return _run_script(nwr._with_workflow_invocation(_register(source)))


# ── the worker's verdict ─────────────────────────────────────────────────────


def test_a_failed_step_fails_the_run_and_names_the_step():
    reply = _run(THROWS)
    assert reply["status"] == "failure"
    assert "workflow 'w' failed at step 'a': boom" in reply["error"]
    assert "b" not in reply["output_state"]


def test_a_failed_goal_step_fails_the_run():
    reply = _run('goal g { step a { throw("boom") } }')
    assert reply["status"] == "failure"
    assert "goal 'g' failed at step 'a': boom" in reply["error"]


def test_a_run_that_returns_an_error_value_fails():
    """A goal out of budget returns an error, not a map, so it has no `failed` list to read."""
    script = nwr._compose_invocation(
        'workflow w { step a { checkpoint "c0"\n if (false) { checkpoint "c1" } } }\n'
        'goal g over w { until reached("c1")\n budget { max_iterations: 2 } }',
        runner_fn="run_goal", workflow_name="g",
    )
    reply = _run_script(script)
    assert reply["status"] == "failure"
    assert "goal 'g' did not complete:" in reply["error"]
    assert "exhausted its budget" in reply["error"]


def test_a_non_string_throw_still_fails_the_run():
    reply = _run('workflow w { step a { throw({"code": 7}) } }')
    assert reply["status"] == "failure"
    assert "failed at step" in reply["error"] and "code" in reply["error"]


def test_a_workflow_that_succeeds_still_succeeds():
    reply = _run(SUCCEEDS)
    assert (reply["status"], reply["error"]) == ("success", None)
    assert reply["output_state"] == {"a": 1, "b": 2}


def test_a_tolerated_failure_is_not_a_failed_run():
    reply = _run(TOLERATED)
    assert (reply["status"], reply["error"]) == ("success", None)
    assert reply["output_state"] == {"b": 2}


def test_a_step_that_waits_is_still_a_wait():
    reply = _run('workflow w { step a { await_event("review.approved", nil) } }')
    assert reply["status"] == "waiting"
    assert reply["wait_for"] == "review.approved"


@pytest.mark.parametrize("name", ["type", "len", "str", "has_key", "keys"])
def test_an_author_may_shadow_a_builtin(name):
    reply = _run(f"let {name} = 3\n{SUCCEEDS}")
    assert (reply["status"], reply["error"]) == ("success", None)


# ── the recorded run ─────────────────────────────────────────────────────────


@pytest.fixture
def factory(tmp_path, monkeypatch):
    from tests.fixtures.db import build_private_engine

    from AINDY.runtime import nodus_worker
    from AINDY.runtime import nodus_worker_pool as pool_mod

    class _InProcessPool:
        def execute(self, payload, *, timeout_s):
            return nodus_worker.run_one(payload)

    engine = build_private_engine(tmp_path / "wf.db")
    Session = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)
    monkeypatch.setenv("AINDY_NODUS_WARM_POOL", "1")
    monkeypatch.setattr(pool_mod, "get_pool", lambda: _InProcessPool())
    monkeypatch.setattr("AINDY.db.database.SessionLocal", Session)
    monkeypatch.setattr("AINDY.db.SessionLocal", Session)
    yield Session
    engine.dispose()


def _recorded(factory, source: str) -> tuple[dict, str]:
    from AINDY.db.models.flow_run import FlowRun

    _register(source)
    db = factory()
    try:
        result = nwr.run_nodus_workflow("wf", db=db, user_id="")
    finally:
        db.close()
    db = factory()
    try:
        row = db.query(FlowRun).one()
        return result, row.status
    finally:
        db.close()


def test_the_flow_run_records_the_failure(factory):
    result, status = _recorded(factory, THROWS)
    assert result["status"] == "FAILED"
    assert status == "failed"
    assert "failed at step 'a': boom" in result["data"]["error"]


def test_the_flow_run_records_a_success(factory):
    result, status = _recorded(factory, SUCCEEDS)
    assert result["status"] == "SUCCESS"
    assert status in ("success", "completed")
