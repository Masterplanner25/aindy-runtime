"""A failed Nodus run tells its caller why (FLOW-GRAPH-FAILURE-1's remainder).

The flow runner reports a failure under `data.error`; every reader looked at the top level of
the result, where it never is, so the response said `FAILED` with a null error. The routes are
called for real, with the real flow runner and worker code.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from AINDY.runtime import nodus_workflow_registry as nwr
from AINDY.services.auth_service import get_current_user

pytestmark = pytest.mark.runtime_only

THROWS = 'workflow w { step a { throw("boom") } }'
SUCCEEDS = 'workflow w { step a { set_state("a", 1) } }'


@pytest.fixture
def client(runtime_only_app, monkeypatch, tmp_path):
    pytest.importorskip("nodus.runtime.embedding")
    from AINDY.auth.api_key_auth import derive_session_scopes
    from AINDY.runtime import nodus_worker
    from AINDY.runtime import nodus_worker_pool as pool_mod

    class _InProcessPool:
        def execute(self, payload, *, timeout_s):
            return nodus_worker.run_one(payload)

    # nodus keeps its workflow records under the cwd.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODUS_WORKFLOW_STORE_BACKEND", "sqlite")
    monkeypatch.setenv("AINDY_NODUS_WARM_POOL", "1")
    monkeypatch.setattr(pool_mod, "get_pool", lambda: _InProcessPool())
    nwr._NODUS_WORKFLOWS.clear()
    uid = str(uuid.uuid4())
    runtime_only_app.dependency_overrides[get_current_user] = lambda: {
        "sub": uid, "user_id": uid, "auth_type": "jwt", "is_admin": True,
        "session_scopes": derive_session_scopes(is_admin=True),
    }
    with TestClient(runtime_only_app, raise_server_exceptions=False) as c:
        yield c
    nwr._NODUS_WORKFLOWS.clear()


def _find(body, key):
    """Read the route's payload out of the pipeline's envelope."""
    data = body.get("data") if isinstance(body.get("data"), dict) else body
    return data[key] if key else data


def test_the_flow_route_reports_why_a_workflow_failed(client):
    response = client.post("/platform/nodus/flow", json={"flow_name": "wf", "script": THROWS})
    assert response.status_code == 200, response.text
    run = _find(response.json(), "run_result")
    assert run["status"] == "FAILED"
    assert "failed at step 'a': boom" in run["error"]


def test_the_flow_route_reports_no_error_on_success(client):
    response = client.post("/platform/nodus/flow", json={"flow_name": "wf", "script": SUCCEEDS})
    assert response.status_code == 200, response.text
    run = _find(response.json(), "run_result")
    assert (run["status"], run["error"]) == ("SUCCESS", None)


def test_the_run_route_reports_why_a_script_failed(client):
    response = client.post("/platform/nodus/run", json={"script": 'throw("boom")'})
    assert response.status_code == 200, response.text
    body = _find(response.json(), None)
    assert body["status"] == "FAILED"
    assert "boom" in str(body["error"])


def test_the_run_route_reports_no_error_on_success(client):
    response = client.post("/platform/nodus/run", json={"script": 'set_state("a", 1)'})
    assert response.status_code == 200, response.text
    body = _find(response.json(), None)
    assert (body["status"], body["error"]) == ("SUCCESS", None)


def test_a_successful_script_may_return_its_own_error_key():
    """Only a FAILED run's `data` is read for an error: a guest's own data is not one."""
    from AINDY.runtime.nodus_execution_service import format_nodus_flow_result, nodus_flow_error

    result = {"status": "SUCCESS", "data": {"status": "success", "error": None}, "state": {}}
    assert nodus_flow_error(dict(result, data={"error": "guest data"})) is None
    assert format_nodus_flow_result(result)["error"] is None
