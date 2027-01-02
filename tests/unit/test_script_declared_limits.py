"""A script is held to the operations its request declared, and a simulation to reads (DEC-162).

`allowed_operations` was a search of the script's text for eight function names, so a call the
search could not see ran anyway. The fixtures are `test_script_caller_scopes`'s.
"""
from __future__ import annotations

import contextvars

import pytest

from AINDY.auth import caller_limit as cl
from AINDY.auth.caller_limit import CallerLimit
from tests.unit.test_script_caller_scopes import (  # noqa: F401  (fixtures)
    ALICE,
    MARK,
    REMEMBER,
    SYS_EMIT,
    SYS_WRITE,
    client,
    emitted,
    in_process_worker,
    key,
    session,
    written,
)

pytestmark = pytest.mark.runtime_only

READS = ["recall", "recall_from", "recall_all", "suggest"]
SYS_READ = 'set_state("r", sys("sys.v1.memory.read", {"limit": 1}))'
NESTED = (
    'set_state("r", sys("sys.v1.flow.run", {"flow_name": "nodus_execute", "initial_state": {"nodus_script": "%s"}}))'
    % SYS_WRITE.replace('"', '\\"')
)


@pytest.fixture
def execute(client, db_session_factory, session):  # noqa: F811
    """Run a script as `POST /memory/nodus/execute` does, for a caller with no scopes to limit it."""
    from AINDY.runtime.nodus_execution_service import (
        ensure_nodus_script_flow_registered,
        execute_nodus_task_payload,
    )

    ensure_nodus_script_flow_registered()

    def _run(script, **kwargs):
        db = db_session_factory()
        try:
            return execute_nodus_task_payload(
                task_name="t", task_code=script, db=db, user_id=str(ALICE), **kwargs
            )
        finally:
            db.close()

    return _run




@pytest.mark.parametrize("script", [SYS_WRITE, NESTED], ids=["sys", "a script it starts"])
def test_the_default_operations_are_reads_however_the_write_is_made(execute, written, script):  # noqa: F811
    result = execute(script)
    assert written() == 0
    assert "allowed_operations" in str(result["result"])


def test_declared_writes_are_allowed(written, execute, monkeypatch):  # noqa: F811
    """Control: with a write declared (which needs a token) the same script writes."""
    from AINDY.runtime import nodus_execution_service as svc

    real = svc.authorize_nodus_execution
    monkeypatch.setattr(
        svc, "authorize_nodus_execution",
        lambda **kw: {**real(**{**kw, "allowed_operations": None}), "allowed_operations": ["remember"]},
    )
    execute(SYS_WRITE)
    assert written() == 1


def test_reads_and_everything_that_is_not_memory_still_work(execute, emitted):  # noqa: F811
    read = execute(SYS_READ)
    assert read["status"] == "executed" and "Permission denied" not in str(read["result"])
    execute(SYS_EMIT)
    assert emitted("script.sys") == 1


def test_a_call_the_text_search_cannot_see_is_refused(execute, written):  # noqa: F811
    """The search looks for `remember(`, so this passes it. The worker still refuses the call."""
    result = execute(f'set_state("r", (remember)("{MARK}", "insight", []))')
    assert written() == 0
    assert "remember() is not among the allowed_operations" in str(result["result"])


def test_one_read_operation_does_not_grant_another():
    limit = CallerLimit(None, operations=frozenset({"suggest"}))
    with cl.caller_limit_scope(limit):
        cl.require_memory_operation("suggest", "memory.read")
        with pytest.raises(PermissionError, match="recall\\(\\) is not among"):
            cl.require_memory_operation("recall", "memory.read")


def test_declared_operations_narrow_a_key_and_never_widen_it():
    key_limit = CallerLimit(frozenset({"flow.execute"}))
    with cl.caller_limit_scope(key_limit):
        narrowed = cl.with_declared_operations(["remember", "recall"])
    assert narrowed.scopes == key_limit.scopes
    assert not narrowed.allows("memory.write") and not narrowed.allows("memory.read")
    with cl.caller_limit_scope(CallerLimit(None, operations=frozenset({"recall"}))):
        assert cl.with_declared_operations(["remember", "recall"]).operations == {"recall"}


def test_the_vocabulary_matches_the_one_requests_are_validated_against():
    from AINDY.runtime.nodus_security import ALLOWED_OPERATION_CAPABILITIES as declared

    assert cl._READ_OPERATIONS == {op for op, cap in declared.items() if cap == "read_memory"}
    assert cl._WRITE_OPERATIONS == {op for op, cap in declared.items() if cap == "write_memory"}


def test_every_kind_of_limit_survives_the_trip():
    for limit in (
        CallerLimit(None, operations=frozenset({"recall"})),
        CallerLimit(None, read_only=True),
        CallerLimit(frozenset(), operations=frozenset()),
        CallerLimit(frozenset({"memory.read"}), True, frozenset({"recall"}), True),
    ):
        assert cl.limit_from_payload(limit.to_payload()) == limit


# -- simulation --------------------------------------------------------------------------------


def _simulate(script: str, *, simulate: bool = True) -> dict:
    from AINDY.runtime import nodus_worker

    payload = {
        "script": script, "state": {}, "max_execution_ms": 20000,
        "context": {"user_id": str(ALICE), "execution_unit_id": "sim-162", "simulate": simulate},
    }
    return contextvars.Context().run(nodus_worker.run_one, payload)


@pytest.mark.parametrize("script", [SYS_WRITE, REMEMBER, NESTED], ids=["sys", "remember", "nested"])
def test_a_simulation_changes_nothing(client, execute, written, script):  # noqa: F811
    result = _simulate(script)
    assert written() == 0
    assert "this is a simulation" in str(result)

    _simulate(script, simulate=False)  # control
    assert written() == 1


def test_a_simulation_may_read(client):  # noqa: F811
    assert "Permission denied" not in str(_simulate(SYS_READ))
    assert "Permission denied" not in str(_simulate('set_state("r", recall("x", [], 3))'))


def test_the_off_switch_does_not_make_a_simulation_write(client, written, monkeypatch):  # noqa: F811
    monkeypatch.setenv("AINDY_SCRIPT_CALLER_LIMIT", "0")
    _simulate(SYS_WRITE)
    assert written() == 0
