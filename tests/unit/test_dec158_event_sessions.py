"""DEC-158 (EVENT-COMMIT-SIDE-EFFECT-1): an event emitted during a request no longer commits, or
rolls back, the handler's own transaction.

Before: `emit_system_event(db=<the handler's session>)` committed the handler's pending writes
mid-request (a later failure could not roll them back), and on a failed emit called `rollback()`
on the handler's session, discarding its pending work. Now:
- during a pipeline's handler, given the handler's own session, an event rides the handler's
  transaction: it lands with the handler's writes and rolls back with a failure;
- `independent=True` (facts already final outside the transaction: `external.call.*`, `auth.*`,
  key rotation) writes on its own session and survives a failed request;
- elsewhere, behaviour is unchanged.

Durability is asserted on a private engine (CLAUDE.md: on the shared fixture a flush reads as a
commit), through the real `execute_with_pipeline_sync`.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.orm import sessionmaker

from tests.fixtures.db import build_private_engine

pytestmark = pytest.mark.runtime_only


@pytest.fixture
def maker(tmp_path, monkeypatch):
    engine = build_private_engine(tmp_path / "dec158.db")
    maker = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr("AINDY.db.database.SessionLocal", maker)
    try:
        yield maker
    finally:
        engine.dispose()


class _Req:
    method = "POST"
    query_params: dict = {}
    path_params: dict = {}
    headers: dict = {}

    class url:
        path = "/dec158"

    class state:
        trace_id = None


def _user(email: str):
    from AINDY.db.models.user import User

    return User(id=uuid.uuid4(), email=email, hashed_password="x", is_active=True)


def _types(maker) -> list[str]:
    from AINDY.db.models.system_event import SystemEvent

    with maker() as s:
        return sorted(r[0] for r in s.query(SystemEvent.type).filter(SystemEvent.type.like("dec158.%")).all())


def _emails(maker) -> set[str]:
    from AINDY.db.models.user import User

    with maker() as s:
        return {r[0] for r in s.query(User.email).filter(User.email.like("dec158-%")).all()}


def _run(maker, handler):
    from AINDY.core.execution_helper import execute_with_pipeline_sync

    db = maker()
    try:
        return execute_with_pipeline_sync(
            request=_Req(), route_name="dec158.test", handler=lambda ctx: handler(ctx, db),
            metadata={"db": db},
        )
    finally:
        db.close()


# ── an event about the handler's own work rides its transaction ──────────────────────────────


def test_a_failing_handler_loses_its_write_and_its_event(maker):
    from AINDY.core.system_event_service import emit_system_event

    def handler(ctx, db):
        db.add(_user("dec158-fail@example.com"))
        emit_system_event(db=db, event_type="dec158.work", payload={})
        raise RuntimeError("handler failed after emitting")

    _run(maker, handler)
    assert _emails(maker) == set(), "the emit committed the handler's write before it failed"
    assert _types(maker) == []


def test_control_a_successful_handler_keeps_its_write_and_its_event(maker):
    from AINDY.core.system_event_service import emit_system_event

    def handler(ctx, db):
        db.add(_user("dec158-ok@example.com"))
        emit_system_event(db=db, event_type="dec158.work", payload={})
        return {"ok": True}

    _run(maker, handler)
    assert _emails(maker) == {"dec158-ok@example.com"}
    assert _types(maker) == ["dec158.work"]


def test_an_emit_does_not_commit_the_handlers_pending_write_mid_request(maker):
    from AINDY.core.system_event_service import emit_system_event

    seen = {}

    def handler(ctx, db):
        db.add(_user("dec158-mid@example.com"))
        emit_system_event(db=db, event_type="dec158.work", payload={})
        seen["committed_mid_request"] = "dec158-mid@example.com" in _emails(maker)  # another connection
        return {"ok": True}

    _run(maker, handler)
    assert seen["committed_mid_request"] is False
    assert _emails(maker) == {"dec158-mid@example.com"}  # control: it lands with the handler


def test_a_failed_emit_does_not_roll_back_the_handlers_work(maker, monkeypatch):
    from AINDY.core import execution_signal_helper, system_event_service
    from AINDY.core.system_event_service import emit_system_event

    real_on_session = execution_signal_helper._persist_on_session
    real_persist = system_event_service._persist_system_event

    # Fail only this test's event, on both write paths: the old code persisted through
    # _persist_system_event (and rolled the handler's session back when it raised); the new
    # in-handler path uses _persist_on_session. The pipeline's own events must still work, or the
    # handler never runs and the test measures nothing.
    def on_session(session, *, event_type, **kwargs):
        if event_type == "dec158.work":
            raise RuntimeError("event row could not be added")
        return real_on_session(session, event_type=event_type, **kwargs)

    def persist(*, event_type, **kwargs):
        if event_type == "dec158.work":
            raise RuntimeError("event row could not be added")
        return real_persist(event_type=event_type, **kwargs)

    monkeypatch.setattr(execution_signal_helper, "_persist_on_session", on_session)
    monkeypatch.setattr(system_event_service, "_persist_system_event", persist)

    def handler(ctx, db):
        db.add(_user("dec158-keep@example.com"))
        emit_system_event(db=db, event_type="dec158.work", payload={})
        return {"ok": True}

    _run(maker, handler)
    assert _emails(maker) == {"dec158-keep@example.com"}


# ── a fact recorded with independent=True survives the request failing ─────────────────────


def test_an_independent_event_survives_a_failing_handler(maker):
    from AINDY.core.system_event_service import emit_system_event

    def handler(ctx, db):
        db.add(_user("dec158-indep@example.com"))
        emit_system_event(db=db, event_type="dec158.fact", payload={}, independent=True)
        raise RuntimeError("handler failed after the fact")

    _run(maker, handler)
    assert _types(maker) == ["dec158.fact"]
    assert _emails(maker) == set(), "independent must not commit the handler's write"


def test_a_real_external_call_in_a_failing_request_keeps_its_record(maker):
    from AINDY.db.models.system_event import SystemEvent
    from AINDY.platform_layer.external_call_service import perform_external_call

    def handler(ctx, db):
        perform_external_call(service_name="dec158-svc", operation=lambda: {"ok": 1}, db=db)
        raise RuntimeError("the request failed after the outbound call")

    _run(maker, handler)
    with maker() as s:
        types = sorted(r[0] for r in s.query(SystemEvent.type).filter(SystemEvent.type.like("external.call.%")).all())
    assert types == ["external.call.completed", "external.call.started"]


def test_a_failed_external_call_in_a_failing_request_keeps_both_failure_records(maker):
    from AINDY.db.models.system_event import SystemEvent
    from AINDY.platform_layer.external_call_service import perform_external_call

    def boom():
        raise RuntimeError("provider returned 500")

    def handler(ctx, db):
        perform_external_call(service_name="dec158-svc", operation=boom, db=db)

    _run(maker, handler)
    with maker() as s:
        types = sorted(
            r[0] for r in s.query(SystemEvent.type)
            .filter(SystemEvent.type.in_(["external.call.failed", "error.external_call"])).all()
        )
    assert types == ["error.external_call", "external.call.failed"]


# ── outside a handler, unchanged ─────────────────────────────────────────────────────────────


def test_outside_a_request_an_emit_still_commits_on_the_given_session(maker):
    from AINDY.core.system_event_service import emit_system_event

    db = maker()
    try:
        emit_system_event(db=db, event_type="dec158.outside", payload={})
    finally:
        db.close()
    assert _types(maker) == ["dec158.outside"]


# ── which events are facts (supplement: the behaviour tests above cover the mechanism) ───────

_INDEPENDENT_FACTS = {
    "platform_layer/external_call_service.py": {
        "external.call.started", "external.call.completed", "external.call.failed", "external.call.rejected",
    },
    "routes/auth_router.py": {
        "auth.register.completed", "auth.login.completed", "auth.password.changed",
        "auth.email.verified", "auth.password.reset",
    },
    "routes/platform/platform_ops_router.py": {"platform.secret_key.rotated"},
}


def test_every_fact_event_is_emitted_independent():
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "AINDY"
    for rel, expected in _INDEPENDENT_FACTS.items():
        tree = ast.parse((root / rel).read_text(encoding="utf-8-sig"))
        found = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "emit_system_event":
                kw = {k.arg: k.value for k in node.keywords}
                event = kw.get("event_type")
                if isinstance(event, ast.Constant) and event.value in expected:
                    independent = kw.get("independent")
                    found[event.value] = isinstance(independent, ast.Constant) and independent.value is True
        assert set(found) == expected, f"{rel}: expected emits not found: {expected - set(found)}"
        assert all(found.values()), f"{rel}: not independent: {[e for e, ok in found.items() if not ok]}"
