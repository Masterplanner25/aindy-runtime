"""NODUS-RESULT-COUNTERS-1: a Nodus run's write and event counts include its sys() calls.

`memory_writes_count` and `events_emitted` on a run's execution record counted only the
deferral lists: writes from the guest's `remember()` host function and events on the Nodus VM's
own bus. A script that wrote memory and emitted an event through `sys(...)`, which is how guest
scripts normally do it, reported 0 and 0 (seen live running Tutorial 3, 2026-12-27).

The worker now tallies completed `sys()` writes and emits separately, as `syscall_effects`. The
deferral lists are APPLIED by the parent, so a `sys()` effect, which already happened in the
dispatcher, must never be put into them; that would write or emit it twice. These tests pin both
halves: the counts include `sys()` effects, and the lists stay untouched.
"""
from __future__ import annotations

import json
import uuid
from unittest.mock import MagicMock, patch

import pytest

pytestmark = pytest.mark.runtime_only


# ── the tally rule ───────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "name,status,expected",
    [
        ("sys.v1.memory.write", "success", {"memory_writes": 1, "events_emitted": 0}),
        ("sys.v1.event.emit", "success", {"memory_writes": 0, "events_emitted": 1}),
        ("sys.v2.memory.write", "success", {"memory_writes": 1, "events_emitted": 0}),
        ("sys.v1.memory.write", "error", {"memory_writes": 0, "events_emitted": 0}),
        ("sys.v1.memory.write", "partial", {"memory_writes": 0, "events_emitted": 0}),
        ("sys.v1.memory.write", "unknown", {"memory_writes": 0, "events_emitted": 0}),
        ("sys.v1.memory.read", "success", {"memory_writes": 0, "events_emitted": 0}),
        ("not a syscall name", "success", {"memory_writes": 0, "events_emitted": 0}),
    ],
)
def test_only_a_completed_write_or_emit_is_counted(name, status, expected):
    from AINDY.runtime.nodus_worker import _count_syscall_effect

    counts = {"memory_writes": 0, "events_emitted": 0}
    _count_syscall_effect(counts, name, {"status": status})
    assert counts == expected


def test_a_non_envelope_result_is_ignored_without_raising():
    from AINDY.runtime.nodus_worker import _count_syscall_effect

    counts = {"memory_writes": 0, "events_emitted": 0}
    _count_syscall_effect(counts, "sys.v1.memory.write", None)
    _count_syscall_effect(counts, "sys.v1.memory.write", "success")
    assert counts == {"memory_writes": 0, "events_emitted": 0}


# ── the worker, for real: a guest script's sys() calls ──────────────────────────────────────


@pytest.fixture
def isolated_cwd(monkeypatch, tmp_path):
    pytest.importorskip("nodus.runtime.embedding")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODUS_WORKFLOW_STORE_BACKEND", "sqlite")


_SCRIPT = """
sys("sys.v1.memory.write", {"path": "/memory/u/notes/insight", "content": "kept"})
sys("sys.v1.event.emit", {"event_type": "briefing.ready", "payload": {}})
sys("sys.v1.memory.write", {"path": "/memory/u/notes/insight", "content": "refused"})
sys("sys.v1.memory.read", {"path": "/memory/u/**"})
set_state("done", true)
"""


def _fake_dispatch(name, payload, *, user_id):
    if (payload or {}).get("content") == "refused":
        return {"status": "error", "error": "Permission denied", "data": None, "syscall": name}
    return {"status": "success", "data": {}, "syscall": name, "error": None}


def test_the_worker_counts_sys_effects_and_leaves_the_deferral_lists_alone(isolated_cwd, monkeypatch):
    from AINDY.runtime import nodus_worker

    monkeypatch.setattr(nodus_worker, "dispatch_worker_syscall", _fake_dispatch)
    reply = nodus_worker.run_one({
        "script": _SCRIPT, "filename": "counters.nd", "state": {}, "user_id": "u",
        "execution_unit_id": str(uuid.uuid4()), "max_execution_ms": 20000,
    })

    assert reply["status"] == "success", reply.get("error")
    assert reply["output_state"].get("done") is True
    assert reply["syscall_effects"] == {"memory_writes": 1, "events_emitted": 1}
    # The refused write is not counted, and nothing sys() did lands in the applied lists.
    assert reply["memory_writes"] == []
    assert reply["emitted_events"] == []


# ── the parent: the counts reach the execution record; the lists are applied unchanged ───────


class _Proc:
    returncode = 0
    stderr = ""

    def __init__(self, reply):
        self.stdout = json.dumps(reply)


def test_the_record_reports_sys_effects_and_applies_only_the_deferred_lists(monkeypatch):
    monkeypatch.setenv("AINDY_NODUS_WARM_POOL", "0")
    from AINDY.runtime import nodus_runtime_adapter as adapter
    from AINDY.runtime.nodus_execution_service import (
        build_nodus_execution_record,
        build_nodus_execution_summary,
    )

    deferred_write = {"kind": "memory.write", "content": "via remember()"}
    reply = {
        "status": "success", "output_state": {}, "emitted_events": [],
        "memory_writes": [deferred_write],
        "syscall_effects": {"memory_writes": 2, "events_emitted": 1},
    }
    applied = {}
    monkeypatch.setattr(adapter, "_apply_deferred_memory_writes", lambda db, writes, ctx: applied.setdefault("writes", list(writes)))
    monkeypatch.setattr(adapter, "_apply_deferred_events", lambda db, events, ctx: applied.setdefault("events", list(events)))

    ctx = adapter.NodusExecutionContext(user_id=str(uuid.uuid4()), execution_unit_id="eu-1", run_id="")
    with patch("AINDY.runtime.nodus_runtime_adapter.subprocess.run", lambda *a, **k: _Proc(reply)):
        result = adapter.NodusRuntimeAdapter(MagicMock()).run_script("let x = 1", ctx)

    assert applied == {"writes": [deferred_write], "events": []}, "sys() effects must never be applied again"
    assert result.memory_writes_count == 3  # 1 remember() + 2 sys()
    assert result.events_emitted_count == 1

    summary = build_nodus_execution_summary(result)
    assert (summary["memory_writes"], summary["events_emitted"]) == (3, 1)
    record = build_nodus_execution_record(flow_status="SUCCESS", nodus_summary=summary)
    assert (record["memory_writes_count"], record["events_emitted"]) == (3, 1)


def test_control_a_reply_without_syscall_effects_counts_the_lists_as_before(monkeypatch):
    """An older warm worker's reply has no `syscall_effects`; the counts fall back to the lists."""
    monkeypatch.setenv("AINDY_NODUS_WARM_POOL", "0")
    from AINDY.runtime import nodus_runtime_adapter as adapter

    reply = {"status": "success", "output_state": {}, "emitted_events": [{"type": "x"}], "memory_writes": []}
    monkeypatch.setattr(adapter, "_apply_deferred_memory_writes", lambda *a: None)
    monkeypatch.setattr(adapter, "_apply_deferred_events", lambda *a: None)
    ctx = adapter.NodusExecutionContext(user_id=str(uuid.uuid4()), execution_unit_id="eu-2", run_id="")
    with patch("AINDY.runtime.nodus_runtime_adapter.subprocess.run", lambda *a, **k: _Proc(reply)):
        result = adapter.NodusRuntimeAdapter(MagicMock()).run_script("let x = 1", ctx)

    assert (result.memory_writes_count, result.events_emitted_count) == (0, 1)


def test_the_nodus_execute_node_is_still_the_registered_node():
    """A helper inserted under the `@register_node("nodus.execute")` decorator once replaced the
    node in the registry: every flow's Nodus step then called the helper. Unit tests that call
    `nodus_execute_node` directly cannot see that; the flow engine resolves the node by name."""
    from AINDY.runtime.flow_engine import NODE_REGISTRY
    from AINDY.runtime.nodus_adapter import nodus_execute_node

    assert NODE_REGISTRY["nodus.execute"] is nodus_execute_node
