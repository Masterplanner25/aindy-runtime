"""FR-71 — `GET /platform/observability/requests` failed whenever it had a request to list.

Its flow returned `created_at` as a raw `datetime`. The flow's output becomes the payload of its
own `execution.completed` event, the JSON column refused it, and the failed flush rolled back
the request's session. With no rows it succeeded, so the rows here are the point of the test.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal
from enum import Enum

import pytest
from fastapi.testclient import TestClient

from AINDY.services.auth_service import get_current_user

pytestmark = pytest.mark.runtime_only

WHEN = datetime(2026, 12, 6, 2, 21, 33, 354782)


@pytest.fixture
def uid():
    return uuid.uuid4()


@pytest.fixture
def client(runtime_only_app, uid):
    from AINDY.auth.api_key_auth import derive_session_scopes

    runtime_only_app.dependency_overrides[get_current_user] = lambda: {
        "sub": str(uid), "user_id": str(uid), "auth_type": "jwt", "is_admin": True,
        "session_scopes": derive_session_scopes(is_admin=True),
    }
    with TestClient(runtime_only_app, raise_server_exceptions=False) as c:
        yield c


def _add_metrics(db, uid):
    from AINDY.db.models.request_metric import RequestMetric

    for status in (200, 500):
        db.add(RequestMetric(
            request_id=f"r{status}", trace_id="t", user_id=uid, method="GET", path="/x",
            status_code=status, duration_ms=12.5, created_at=WHEN,
        ))
    db.commit()


def test_the_route_lists_requests(client, db_session, uid):
    _add_metrics(db_session, uid)
    response = client.get("/platform/observability/requests")
    assert response.status_code == 200, response.text
    body = response.json()
    data = body.get("data") or body
    data = data.get("observability_requests_result", data)
    assert {r["request_id"]: r["created_at"] for r in data["recent"]} == {
        "r200": WHEN.isoformat(), "r500": WHEN.isoformat(),
    }
    assert [(r["request_id"], r["created_at"]) for r in data["recent_errors"]] == [("r500", WHEN.isoformat())]


# ── the class: no payload value may fail its own event ───────────────────────


class _Colour(Enum):
    RED = "red"


class _Opaque:
    def __str__(self):
        return "opaque"


UID = uuid.uuid4()


@pytest.mark.parametrize("value, stored", [
    (WHEN, WHEN.isoformat()),
    (WHEN.replace(tzinfo=timezone.utc), "2026-12-06T02:21:33.354782+00:00"),
    (date(2026, 12, 6), "2026-12-06"),
    (time(2, 21), "02:21:00"),
    (UID, str(UID)),
    (Decimal("1.10"), "1.10"),
    (_Colour.RED, "red"),
    ({"only"}, ["only"]),
    (float("nan"), "nan"),  # json.dumps writes NaN, which Postgres JSONB refuses
    (float("inf"), "inf"),
    (_Opaque(), "opaque"),
    ("text", "text"),
    (3, 3),
    (1.5, 1.5),
    (True, True),
    (None, None),
])
def test_any_payload_value_can_be_stored(db_session, value, stored):
    from AINDY.core.system_event_service import _persist_system_event
    from AINDY.db.models.system_event import SystemEvent

    event_id = _persist_system_event(
        db=db_session, event_type="test.payload", user_id=None, trace_id="t", parent_event_id=None,
        source="test", agent_id=None, payload={"nested": [{"v": value}]},
    )
    db_session.expire_all()
    payload = db_session.query(SystemEvent).filter(SystemEvent.id == event_id).one().payload
    assert payload["nested"][0]["v"] == stored
    json.dumps(payload, allow_nan=False)
