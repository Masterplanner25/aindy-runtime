"""DEC-150: the semantic half of memory expansion is ON by default.

DEC-122 shipped ``AINDY_MEMORY_EXPAND_SIMILAR`` off in 2.33.0, the release that took pgvector 0.5.1,
and named the flip as its own later decision. This pins the flipped default and the values that
still turn it off. The behaviour on each side of the switch is covered on Postgres by
``tests/integration/test_memory_expand_semantic.py``.
"""
from __future__ import annotations

import pytest

from AINDY.db.dao.memory_node_dao import expand_similar_enabled


def test_unset_is_on(monkeypatch):
    monkeypatch.delenv("AINDY_MEMORY_EXPAND_SIMILAR", raising=False)
    assert expand_similar_enabled() is True


@pytest.mark.parametrize("value", ["", "1", "true", "yes", "on", "TRUE", " On ", "anything"])
def test_values_that_leave_it_on(monkeypatch, value):
    monkeypatch.setenv("AINDY_MEMORY_EXPAND_SIMILAR", value)
    assert expand_similar_enabled() is True


@pytest.mark.parametrize("value", ["0", "false", "no", "off", "FALSE", " Off "])
def test_values_that_turn_it_off(monkeypatch, value):
    monkeypatch.setenv("AINDY_MEMORY_EXPAND_SIMILAR", value)
    assert expand_similar_enabled() is False
