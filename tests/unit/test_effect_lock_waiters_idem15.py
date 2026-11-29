"""IDEM-15 — a strict-lock WAITER holds no connection between attempts (DEC-140).

`acquire_effect_lock` used to take ONE connection and hold it for the whole wait, polling
`pg_try_advisory_lock` on it. Every waiting duplicate therefore cost a pool connection for up to the
wait ceiling; measured 2026-11-29 on a real consumer, past ~30 concurrent callers on the syscall path
(~16-25 on the tool path) the pool ran out, a loser could not even ask for the lock, and the call ran
anyway (32 callers -> 14 handler runs for 8 keys).

These pin the shape on a fake engine (no PostgreSQL needed): a connection is open only for the
attempt itself; at the moment a waiter SLEEPS it holds nothing; only the winner keeps one; the poll
backs off to a ceiling. The outcome under real contention above the pool size is the integration
test `tests/integration/test_soak_idempotency_strict_fr27.py::test_strict_holds_above_the_pool_size`.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest

pytestmark = pytest.mark.runtime_only

from AINDY.kernel import effect_ledger as L


class _Engine:
    """Counts open connections; answers `pg_try_advisory_lock` from a script."""

    def __init__(self, answers):
        self.dialect = type("D", (), {"name": "postgresql"})()
        self.engine = self
        self._answers = list(answers)
        self.open = 0
        self.connects = 0
        self.conns = []

    def connect(self):
        self.connects += 1
        self.open += 1
        conn = _Conn(self)
        self.conns.append(conn)
        return conn


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar(self):
        return self._value


class _Conn:
    def __init__(self, engine):
        self._engine = engine
        self.closed = False
        self.statements = []

    def execution_options(self, **_kw):
        return self

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.statements.append(sql)
        if "pg_try_advisory_lock" in sql:
            answer = self._engine._answers.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return _Result(answer)
        return _Result(True)

    def close(self):
        if not self.closed:
            self.closed = True
            self._engine.open -= 1


class _Db:
    def __init__(self, engine):
        self._engine = engine

    def get_bind(self):
        return self._engine


def _acquire(engine, wait=5.0):
    sleeps = []
    held_while_sleeping = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        held_while_sleeping.append(engine.open)

    with patch("time.sleep", fake_sleep):
        state, lock = L.acquire_effect_lock(_Db(engine), "idem15-action", wait_seconds=wait)
    return state, lock, sleeps, held_while_sleeping


def test_a_waiter_holds_no_connection_while_it_sleeps():
    engine = _Engine([False, False, False, True])
    state, lock, sleeps, held = _acquire(engine)
    assert state == "acquired"
    assert len(sleeps) == 3, "three refusals, three waits"
    # ★ the property: at every sleep the waiter holds NOTHING (the old shape held 1 throughout)
    assert held == [0, 0, 0]
    assert engine.connects == 4, "one connection per attempt"
    # only the winner's connection is still open, and it is the one the lock holds
    assert engine.open == 1 and not engine.conns[-1].closed
    assert all(c.closed for c in engine.conns[:-1])
    lock.release()
    assert engine.open == 0


def test_a_timed_out_waiter_leaves_nothing_open():
    engine = _Engine([False] * 1000)
    with patch("time.monotonic", side_effect=[0.0] + [0.1 * i for i in range(1, 1000)]):
        state, lock, _sleeps, held = _acquire(engine, wait=1.0)
    assert state == "timeout" and lock is None
    assert engine.open == 0
    assert set(held) == {0}


def test_the_poll_backs_off_to_a_ceiling():
    engine = _Engine([False] * 12 + [True])
    _state, lock, sleeps, _held = _acquire(engine, wait=60.0)
    assert sleeps[0] == pytest.approx(L._STRICT_LOCK_POLL_SECONDS)
    assert sleeps == sorted(sleeps), "the pause never shrinks"
    assert max(sleeps) == pytest.approx(L._STRICT_LOCK_POLL_MAX_SECONDS)
    lock.release()


def test_a_failing_attempt_closes_its_connection_and_raises():
    engine = _Engine([False, RuntimeError("pool timeout")])
    with pytest.raises(RuntimeError, match="pool timeout"):
        _acquire(engine)
    assert engine.open == 0


def test_the_winner_keeps_its_connection_until_release():
    engine = _Engine([True])
    state, lock, sleeps, _held = _acquire(engine)
    assert state == "acquired" and sleeps == []
    assert engine.open == 1
    lock.release()
    lock.release()  # idempotent
    assert engine.open == 0
    assert any("pg_advisory_unlock" in s for s in engine.conns[0].statements)


def test_the_tool_path_counts_a_lock_failure_as_a_gate_error():
    """The other half of IDEM-15: an uncounted lock failure surfaced as `degraded` (contention)."""
    from tests.unit.test_tool_idempotency_strict_idem13 import _mocks, _register, _run

    from AINDY.agents import tool_registry as tr

    saved = dict(tr.TOOL_REGISTRY)
    try:
        runs: list = []
        _register("t.idem15.lockfail", runs)
        counted: list = []
        with patch.dict("os.environ", {"AINDY_TOOL_IDEMPOTENCY_STRICT": "1"}), _mocks(
            lock_side_effect=RuntimeError("QueuePool limit reached")
        ), patch("AINDY.kernel.effect_ledger.count_gate_outcome", counted.append), patch(
            "AINDY.kernel.effect_ledger.resolve_effect_record"
        ) as m_resolve, patch("AINDY.kernel.effect_ledger.complete_effect_record") as m_complete:
            result = _run("t.idem15.lockfail")
        assert result["success"] is True and len(runs) == 1  # EXACTLY_ONCE degrades, as before
        # counted ONCE, as the gate failing -- not also as contention by the ledger afterwards
        assert counted == ["degraded_gate_error"]
        # and the ledger is not touched on the starved pool (the syscall dispatcher's shape)
        m_resolve.assert_not_called()
        m_complete.assert_not_called()
    finally:
        tr.TOOL_REGISTRY.clear()
        tr.TOOL_REGISTRY.update(saved)
