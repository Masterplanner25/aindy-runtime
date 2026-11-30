"""ROUTE-EFFECT-BYPASS-1, the last route — `POST /memory/nodes/search` through `sys.v1.memory.similar` (DEC-142).

The route called `MemoryNodeDAO.find_similar` directly with the request's session, so a similarity
search passed no tenant-isolation check, no quota accounting and no `syscall.executed` audit. It
was left as the one pinned bypass because `sys.v1.memory.search` runs hybrid RECALL
(`dao.recall`) and has no `node_type` / `min_similarity`: pointing the route there would have
changed its results. `sys.v1.memory.similar` makes the route's own call.

★ The tests that carry the claim CALL THE ROUTE with the real dispatcher (only the DAO and the
embedding are stubbed: no pgvector, no embedding API) and assert both that `find_similar` received
the route's four parameters and that the call went through `dispatch` with `memory.read`.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.runtime_only

_USER = "00000000-0000-0000-0000-000000000142"
_NODES = [{"id": "n1", "content": "close", "similarity": 0.91}]


def _entry():
    from AINDY.kernel.syscall_registry import SYSCALL_REGISTRY

    return SYSCALL_REGISTRY["sys.v1.memory.similar"]


@pytest.fixture
def client(runtime_only_app, runtime_only_client):
    from AINDY.services.auth_service import get_current_user

    runtime_only_app.dependency_overrides[get_current_user] = lambda: {
        "sub": _USER, "user_id": _USER, "auth_type": "jwt",
        "session_scopes": ["memory.read"],
    }
    yield runtime_only_client
    runtime_only_app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def calls(monkeypatch):
    """Stub the two external edges and record what reached them, in order."""
    import AINDY.memory.embedding_service as emb
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    seen: dict = {"order": [], "find_similar": []}

    def _embed(query):
        seen["order"].append("embed")
        return [0.25] * 8

    def _find_similar(self, **kw):
        seen["order"].append("find_similar")
        seen["find_similar"].append(kw)
        return list(_NODES)

    monkeypatch.setattr(emb, "generate_query_embedding", _embed)
    monkeypatch.setattr(MemoryNodeDAO, "find_similar", _find_similar, raising=True)
    return seen


@pytest.fixture
def dispatched(monkeypatch):
    """Record every dispatch the request makes, through the real dispatcher."""
    from AINDY.kernel import syscall_dispatcher

    real_get = syscall_dispatcher.get_dispatcher
    seen: list = []

    def _get():
        real = real_get()

        class _Spy:
            def dispatch(self, name, payload, ctx):
                seen.append((name, dict(payload), list(ctx.capabilities)))
                return real.dispatch(name, payload, ctx)

        return _Spy()

    monkeypatch.setattr(syscall_dispatcher, "get_dispatcher", _get)
    return seen


# --------------------------------------------------------------------------------------
# ★ The route: same results, now mediated
# --------------------------------------------------------------------------------------


def test_the_route_returns_what_find_similar_returned(client, calls, dispatched):
    body = {"query": "graph edits", "limit": 3, "node_type": "insight", "min_similarity": 0.4}
    response = client.post("/memory/nodes/search", json=body)

    assert response.status_code == 200, response.text[:400]
    payload = response.json()
    data = payload.get("data", payload)
    assert data["query"] == "graph edits"
    assert data["count"] == 1 and data["results"] == _NODES

    # the route's four parameters reached the same DAO call, scoped to the caller
    assert calls["find_similar"] == [{
        "query_embedding": [0.25] * 8, "limit": 3, "user_id": _USER,
        "node_type": "insight", "min_similarity": 0.4,
    }]


def test_the_route_goes_through_the_dispatcher_with_memory_read(client, calls, dispatched):
    """The mediation itself. Before DEC-142 this list was empty: the route never dispatched."""
    response = client.post("/memory/nodes/search", json={"query": "q"})
    assert response.status_code == 200, response.text[:400]

    similar = [d for d in dispatched if d[0] == "sys.v1.memory.similar"]
    assert len(similar) == 1, dispatched
    _name, payload, capabilities = similar[0]
    assert capabilities == ["memory.read"], "least privilege: the syscall's declared capability only"
    # FR-50: optional fields left out are dropped, never sent as None
    assert payload == {"query": "q", "limit": 5, "min_similarity": 0.0}


def test_the_embedding_is_made_before_the_session_is_touched(client, calls, dispatched):
    """RT-MEMTXN-LEAK-1: the slow embedding call must not run while a pooled connection is held."""
    client.post("/memory/nodes/search", json={"query": "q"})
    # The request pipeline's own memory-signal capture may embed again AFTER the handler; what
    # matters is that the handler's embedding precedes its query.
    assert calls["order"][:2] == ["embed", "find_similar"], calls["order"]


def test_a_caller_without_memory_read_is_refused(runtime_only_app, runtime_only_client, calls):
    """Control: the route's scope gate is unchanged."""
    from AINDY.services.auth_service import get_current_user

    runtime_only_app.dependency_overrides[get_current_user] = lambda: {
        "sub": _USER, "user_id": _USER, "auth_type": "api_key", "api_key_scopes": ["memory.delete"],
    }
    try:
        response = runtime_only_client.post("/memory/nodes/search", json={"query": "q"})
    finally:
        runtime_only_app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 403, response.text[:300]
    assert calls["find_similar"] == []


# --------------------------------------------------------------------------------------
# The syscall's contract
# --------------------------------------------------------------------------------------


def test_the_entry_is_a_read_only_experimental_memory_read():
    entry = _entry()
    assert entry.capability == "memory.read"
    assert entry.read_only is True, "DEC-128: MCP refuses a tool that does not declare read_only"
    assert entry.stable is False, "experimental: not pinned in the SDK rename guard (DEC-142)"
    assert entry.execution_guarantee != "EXACTLY_ONCE", "a read has no effect to dedupe"


def test_it_is_not_memory_search():
    """Why a new syscall at all: the existing one is a different search."""
    from AINDY.kernel.syscall_registry import SYSCALL_REGISTRY

    search = SYSCALL_REGISTRY["sys.v1.memory.search"].input_schema["properties"]
    similar = _entry().input_schema["properties"]
    assert "min_similarity" not in search and "node_type" not in search
    assert {"min_similarity", "node_type"} <= set(similar)


def test_the_handler_scopes_to_the_context_user_not_the_payload(calls):
    from AINDY.kernel.syscall_registry import _handle_memory_similar

    class _Session:
        def close(self):
            pass

    class _Ctx:
        user_id = "tenant-a"
        execution_unit_id = ""
        metadata = {"_db": _Session()}

    out = _handle_memory_similar({"query": "q", "user_id": "tenant-b"}, _Ctx())
    assert out == {"nodes": _NODES, "count": 1}
    assert calls["find_similar"][0]["user_id"] == "tenant-a"


def test_a_missing_query_is_refused():
    from AINDY.kernel.syscall_registry import _handle_memory_similar

    class _Ctx:
        user_id = "tenant-a"
        execution_unit_id = ""
        metadata = {}

    with pytest.raises(ValueError, match="query"):
        _handle_memory_similar({}, _Ctx())
