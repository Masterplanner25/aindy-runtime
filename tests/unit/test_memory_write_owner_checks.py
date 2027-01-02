"""Memory writes that name a node by id touch only the caller's own nodes.

Runs on a private SQLite file: these paths commit, and the shared fixture would read a flush as a
commit. Each refusal has a control showing the same call works on the caller's own node.
"""
from __future__ import annotations

import inspect
import uuid

import pytest
from sqlalchemy.orm import sessionmaker

from AINDY.db.dao.memory_node_dao import MemoryNodeDAO
from AINDY.memory.memory_persistence import MemoryLinkModel, MemoryNodeModel
from AINDY.nodus.runtime.memory_bridge import AINDYMemoryBridge
from AINDY.runtime.memory.memory_feedback import MemoryFeedbackEngine
from tests.fixtures.db import build_private_engine

pytestmark = pytest.mark.runtime_only

CALLER = uuid.UUID(int=1)
OTHER = uuid.UUID(int=2)


@pytest.fixture
def factory(tmp_path):
    engine = build_private_engine(tmp_path / "memory.db")
    yield sessionmaker(bind=engine)
    engine.dispose()


@pytest.fixture
def bridge(factory, monkeypatch):
    made = AINDYMemoryBridge(user_id=str(CALLER))
    monkeypatch.setattr(made, "_session", factory)
    return made


def _node(factory, owner) -> uuid.UUID:
    db = factory()
    row = MemoryNodeModel(
        id=uuid.uuid4(), content="x", user_id=owner, tags=[], node_type="insight", extra={},
        visibility="private", is_shared=False,
    )
    db.add(row)
    db.commit()
    node_id = row.id
    db.close()
    return node_id


def _snapshot(factory, node_id):
    db = factory()
    row = db.get(MemoryNodeModel, node_id)
    values = (row.usage_count or 0, row.success_count or 0, row.failure_count or 0,
              row.visibility, bool(row.is_shared), dict(row.extra or {}))
    db.close()
    return values


#: Guest memory calls that take a node id, and how to call them. The census below fails when the
#: bridge gains one that is not listed here.
NODE_ID_CALLS = {
    "record_outcome": lambda b, node_id: b.record_outcome(str(node_id), "success"),
    "share": lambda b, node_id: b.share(str(node_id)),
}


def test_every_bridge_call_that_takes_a_node_id_is_covered():
    found = {
        name
        for name, fn in inspect.getmembers(AINDYMemoryBridge, inspect.isfunction)
        if not name.startswith("_") and "node_id" in inspect.signature(fn).parameters
    }
    assert found, "the census found nothing, so it proves nothing"
    assert found == set(NODE_ID_CALLS)


@pytest.mark.parametrize("name", sorted(NODE_ID_CALLS))
def test_a_guest_call_leaves_another_owners_node_alone(name, bridge, factory):
    node_id = _node(factory, OTHER)
    before = _snapshot(factory, node_id)
    NODE_ID_CALLS[name](bridge, node_id)
    assert _snapshot(factory, node_id) == before


@pytest.mark.parametrize("name", sorted(NODE_ID_CALLS))
def test_control_a_guest_call_changes_the_callers_own_node(name, bridge, factory):
    node_id = _node(factory, CALLER)
    before = _snapshot(factory, node_id)
    NODE_ID_CALLS[name](bridge, node_id)
    assert _snapshot(factory, node_id) != before


@pytest.mark.parametrize("identity", ["", "not-a-uuid"])
def test_a_guest_with_no_usable_identity_records_nothing(identity, factory, monkeypatch):
    node_id = _node(factory, OTHER)
    made = AINDYMemoryBridge(user_id=identity)
    monkeypatch.setattr(made, "_session", factory)
    made.record_outcome(str(node_id), "success")
    assert _snapshot(factory, node_id)[0] == 0


def test_feedback_on_a_mixed_list_updates_only_the_callers_nodes(factory):
    mine, theirs = _node(factory, CALLER), _node(factory, OTHER)
    db = factory()
    MemoryFeedbackEngine().record_usage([str(theirs), str(mine)], 1.0, db, user_id=str(CALLER))
    db.close()
    assert _snapshot(factory, mine)[0] == 1
    assert _snapshot(factory, theirs)[0] == 0


def test_feedback_cannot_be_called_without_naming_the_user():
    with pytest.raises(TypeError):
        MemoryFeedbackEngine().record_usage(["x"], 1.0, object())


def test_saved_children_link_only_to_the_callers_nodes(factory):
    mine, theirs = _node(factory, CALLER), _node(factory, OTHER)
    db = factory()
    saved = MemoryNodeDAO(db).save(
        content="parent", source="t", tags=[], user_id=str(CALLER), node_type="insight",
        extra={"children": [str(theirs), str(mine)]}, generate_embedding=False,
    )
    db.close()
    db = factory()
    targets = {
        row.target_node_id
        for row in db.query(MemoryLinkModel).filter(MemoryLinkModel.source_node_id == uuid.UUID(saved["id"]))
    }
    db.close()
    assert targets == {mine}
