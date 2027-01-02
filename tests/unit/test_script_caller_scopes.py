"""A Nodus script started with an API key is held to that key's scopes (DEC-161).

Real keys, through the real routes, the real flow runner and the real worker code (in process).
What a script did is read from the database, because a refused call and a failed one can look alike
in a response. Every refusal has a control: the same script with the scope, where it does run.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.runtime_only

ALICE = uuid.UUID("00000000-0000-0000-0000-00000000a161")
MARK = "written-by-the-script"

SYS_WRITE = 'set_state("r", sys("sys.v1.memory.write", {"content": "%s", "path": "/memory/%s/notes"}))' % (MARK, ALICE)
SYS_EMIT = 'set_state("r", sys("sys.v1.event.emit", {"event_type": "script.sys", "payload": {}}))'
REMEMBER = f'set_state("r", remember("{MARK}", "insight", []))'
NATIVE_EMIT = 'emit("script.native", {"a": 1})'


@pytest.fixture
def in_process_worker(monkeypatch, tmp_path):
    pytest.importorskip("nodus.runtime.embedding")
    from AINDY.runtime import nodus_worker
    from AINDY.runtime import nodus_worker_pool as pool_mod

    payloads: list[dict] = []

    class _InProcessPool:
        def execute(self, payload, *, timeout_s):
            import contextvars
            import json

            payloads.append(payload)
            # A worker is another process: it gets the JSON payload and none of our contextvars.
            return contextvars.Context().run(nodus_worker.run_one, json.loads(json.dumps(payload)))

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODUS_WORKFLOW_STORE_BACKEND", "sqlite")
    monkeypatch.setenv("AINDY_NODUS_WARM_POOL", "1")
    monkeypatch.setattr(pool_mod, "get_pool", lambda: _InProcessPool())
    return payloads


@pytest.fixture
def client(runtime_only_app, db_session_factory, in_process_worker, monkeypatch):
    from sqlalchemy import JSON, inspect

    from AINDY.db.models.api_key import PlatformAPIKey
    from AINDY.db.models.user import User

    monkeypatch.setattr(PlatformAPIKey.__table__.c.scopes, "type", JSON())
    # The ORM caches each class's INSERT on its mapper, for the whole process. One an earlier test
    # compiled keeps the ARRAY type and ignores the patch above, so use an empty cache here.
    monkeypatch.setattr(inspect(PlatformAPIKey), "_compiled_cache", {})
    db = db_session_factory()
    db.add(User(id=ALICE, email="alice-161@example.test", hashed_password="x"))
    db.commit()
    db.close()
    with TestClient(runtime_only_app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def key(db_session_factory):
    from AINDY.platform_layer.api_key_service import create_api_key

    def _make(*scopes: str) -> dict:
        db = db_session_factory()
        try:
            _, raw = create_api_key(str(ALICE), f"k-{uuid.uuid4()}", list(scopes), db)
            return {"X-Platform-Key": raw}
        finally:
            db.close()

    return _make


@pytest.fixture
def session(runtime_only_app):
    """A signed-in session, which is never limited."""
    from AINDY.auth.api_key_auth import derive_session_scopes
    from AINDY.services.auth_service import get_current_user

    runtime_only_app.dependency_overrides[get_current_user] = lambda: {
        "sub": str(ALICE), "user_id": str(ALICE), "auth_type": "jwt", "is_admin": True,
        "session_scopes": derive_session_scopes(is_admin=True),
    }
    return {}


@pytest.fixture
def written(db_session_factory):
    def _count() -> int:
        from AINDY.memory.memory_persistence import MemoryNodeModel

        db = db_session_factory()
        try:
            return db.query(MemoryNodeModel).filter(MemoryNodeModel.content == MARK).count()
        finally:
            db.close()

    return _count


@pytest.fixture
def emitted(db_session_factory):
    def _count(event_type: str) -> int:
        from AINDY.db.models.system_event import SystemEvent

        db = db_session_factory()
        try:
            return db.query(SystemEvent).filter(SystemEvent.type == event_type).count()
        finally:
            db.close()

    return _count


def _run(client, headers, script):
    response = client.post("/platform/nodus/run", json={"script": script}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# -- sys() and the memory functions ------------------------------------------------------------


@pytest.mark.parametrize("script", [SYS_WRITE, REMEMBER], ids=["sys", "remember"])
def test_a_script_cannot_write_memory_without_the_scope(client, key, written, script):
    _run(client, key("flow.execute"), script)
    assert written() == 0

    _run(client, key("flow.execute", "memory.read"), script)
    assert written() == 0

    _run(client, key("flow.execute", "memory.write"), script)  # control
    assert written() == 1


@pytest.mark.parametrize("script, event_type", [(SYS_EMIT, "script.sys"), (NATIVE_EMIT, "script.native")],
                         ids=["sys", "native emit"])
def test_a_script_cannot_emit_events_without_the_scope(client, key, emitted, script, event_type):
    _run(client, key("flow.execute", "memory.write"), script)
    assert emitted(event_type) == 0

    _run(client, key("flow.execute", "event.emit"), script)  # control
    assert emitted(event_type) == 1


def test_a_script_is_not_handed_memories_without_the_scope(client, key, in_process_worker, monkeypatch):
    """`memory_context` is filled in by the flow engine before the script runs."""
    from AINDY.runtime import nodus_adapter

    real = nodus_adapter.execute_nodus_runtime
    monkeypatch.setattr(
        nodus_adapter, "execute_nodus_runtime",
        lambda **kw: real(**{**kw, "memory_context": {"nodes": ["private"]}}),
    )
    _run(client, key("flow.execute"), "let x = 1")
    assert in_process_worker[-1]["memory_context"] == {}

    _run(client, key("flow.execute", "memory.read"), "let x = 1")  # control
    assert in_process_worker[-1]["memory_context"] == {"nodes": ["private"]}


def test_the_refusal_says_which_capability_is_missing(client, key):
    body = _run(client, key("flow.execute"), SYS_WRITE)
    assert "needs 'memory.write'" in str(body)
    body = _run(client, key("flow.execute"), REMEMBER)
    assert "remember() needs 'memory.write'" in body["data"]["error"].replace("\\'", "'")


def test_who_is_not_limited(client, key, session, written):
    """A signed-in session, as before."""
    _run(client, session, SYS_WRITE)
    _run(client, session, REMEMBER)
    assert written() == 2


def test_platform_admin_is_not_limited(client, key, written):
    _run(client, key("platform.admin"), SYS_WRITE)
    assert written() == 1


def test_the_off_switch(client, key, written, monkeypatch):
    monkeypatch.setenv("AINDY_SCRIPT_CALLER_LIMIT", "0")
    _run(client, key("flow.execute"), SYS_WRITE)
    assert written() == 1


# -- every way in ------------------------------------------------------------------------------


def _via_flow_compiler(script):
    return "/platform/nodus/flow", {"flow_name": "wf161", "script": "workflow wf161 { step a { %s } }" % script}


def _via_syscall(script):
    payload = {"flow_name": "nodus_execute", "initial_state": {"nodus_script": script}}
    return "/platform/syscall", {"name": "sys.v1.flow.run", "payload": payload}


def _via_syscall_claiming_more(script):
    """Flow state is the caller's to write, so a limit found there must mean nothing."""
    path, body = _via_syscall(script)
    claim = {"scopes": ["platform.admin"], "exact_capability": False}
    body["payload"]["initial_state"]["caller_limit"] = claim
    return path, body


def _via_nested_script(script):
    quoted = script.replace("\\", "\\\\").replace('"', '\\"')
    outer = 'sys("sys.v1.flow.run", {"flow_name": "nodus_execute", "initial_state": {"nodus_script": "%s"}})' % quoted
    return "/platform/nodus/run", {"script": outer}


@pytest.mark.parametrize("door", [
    _via_flow_compiler, _via_syscall, _via_syscall_claiming_more, _via_nested_script,
])
def test_every_way_to_start_a_script_is_held_to_the_key(client, key, written, door):
    from AINDY.runtime.nodus_execution_service import ensure_nodus_script_flow_registered

    ensure_nodus_script_flow_registered()
    path, body = door(SYS_WRITE)
    client.post(path, json=body, headers=key("flow.execute"))
    assert written() == 0

    response = client.post(path, json=body, headers=key("flow.execute", "memory.write"))  # control
    assert written() == 1, response.text


def test_the_memory_route_is_held_to_the_key(client, key, monkeypatch):
    """This route allows reads by default (`allowed_operations`), so it is tried with one."""
    monkeypatch.setattr("AINDY.core.execution_dispatcher.async_heavy_execution_enabled", lambda: False)
    body = {"operation_name": "t", "operation_code": 'set_state("r", recall("x", [], 3))'}
    refused = client.post("/memory/nodus/execute", json=body, headers=key("flow.execute"))
    assert "recall() needs 'memory.read'" in refused.text.replace("\\", ""), refused.text

    allowed = client.post("/memory/nodus/execute", json=body, headers=key("flow.execute", "memory.read"))
    assert allowed.status_code == 200 and "Permission denied" not in allowed.text, allowed.text


@pytest.mark.parametrize("scopes, count", [({"flow.execute"}, 0), ({"flow.execute", "memory.write"}, 1)])
def test_an_mcp_call_is_held_to_its_scopes(client, written, scopes, count):
    from AINDY.platform_layer import mcp_server
    from AINDY.runtime.nodus_execution_service import ensure_nodus_script_flow_registered

    ensure_nodus_script_flow_registered()
    handler = mcp_server._make_handler("sys.v1.flow.run", None, "flow.run")
    identity = mcp_server._SESSION_IDENTITY.set(str(ALICE))
    held = mcp_server._SESSION_SCOPES.set(frozenset(scopes))
    try:
        handler({"flow_name": "nodus_execute", "initial_state": {"nodus_script": SYS_WRITE}})
    finally:
        mcp_server._SESSION_SCOPES.reset(held)
        mcp_server._SESSION_IDENTITY.reset(identity)
    assert written() == count


# -- the pieces --------------------------------------------------------------------------------


def test_every_memory_function_checks_the_limit():
    """Derived from the class, so a new method cannot be added without a check."""
    import inspect

    from AINDY.auth.caller_limit import CallerLimit, caller_limit_scope
    from AINDY.nodus.runtime.memory_bridge import AINDYMemoryBridge

    methods = [n for n, _ in inspect.getmembers(AINDYMemoryBridge, inspect.isfunction) if not n.startswith("_")]
    assert {"recall", "remember", "share"} <= set(methods)
    bridge = AINDYMemoryBridge(user_id=str(ALICE))
    with caller_limit_scope(CallerLimit(frozenset({"flow.execute"}))):
        for name in methods:
            required = [p for p in inspect.signature(getattr(bridge, name)).parameters.values() if p.default is p.empty]
            with pytest.raises(PermissionError, match="Permission denied"):
                getattr(bridge, name)(*["x"] * len(required))


def test_an_unregistered_version_is_never_run_unchecked(monkeypatch):
    from AINDY.auth.caller_limit import CallerLimit, caller_limit_scope
    from AINDY.runtime.nodus_worker import _grant_under_caller_limit

    with caller_limit_scope(CallerLimit(frozenset({"flow.execute"}))):
        assert _grant_under_caller_limit("sys.v9.memory.write") == ({"capability": "caller_limit.unresolved"}, None)


def test_an_unreadable_limit_allows_nothing():
    from AINDY.auth.caller_limit import limit_from_payload

    assert limit_from_payload(None) is None
    for raw in ({}, [], "platform.admin", {"scopes": None}):
        assert not limit_from_payload(raw).allows("memory.read")


def test_parallel_branches_keep_the_limit(monkeypatch):
    from AINDY.auth.caller_limit import CallerLimit, caller_limit_scope, current_caller_limit
    from AINDY.runtime.flow_engine import fan_out

    class _Session:
        commit = rollback = close = lambda self: None

    monkeypatch.setattr("AINDY.db.database.SessionLocal", _Session)
    monkeypatch.setattr(fan_out, "fan_out_concurrency_enabled", lambda: True)
    limit = CallerLimit(frozenset({"flow.execute"}))
    with caller_limit_scope(limit):
        results = fan_out.run_fan_out_branches(["a", "b"], {}, {}, lambda *_: current_caller_limit())
    assert [r["result"] for r in results] == [limit, limit]
    after = fan_out.run_fan_out_branches(["a", "b"], {}, {}, lambda *_: current_caller_limit())
    assert [r["result"] for r in after] == [None, None]
