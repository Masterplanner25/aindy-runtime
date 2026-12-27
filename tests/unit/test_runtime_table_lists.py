"""ALEMBIC-TABLE-LIST-1: the runtime's table lists are derived, and checked against source.

`alembic/env.py` kept a hand-copied `_RUNTIME_TABLES` for runtime autogenerate. It drifted:
it lacked five tables the runtime's own migrations had created (0006, 0008, 0021, 0022) and
still listed `nodus_trace_events`, which 0009 dropped. The app keeps the mirror-image copy.

Now `AINDY.db.model_registry` derives both lists from the mapper registry:
- `runtime_alembic_table_names()` — what runtime Alembic tracks: every model under `AINDY.db.models`;
- `runtime_owned_table_names()` — that plus the `create_all`-managed `memory_persistence` tables.

These tests derive the expected sets a second, independent way, from the source files and the
migration scripts, so a derivation that misses a model (the package `__init__` does not import
`nodus_workflow`) fails here.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.runtime_only

_ROOT = Path(__file__).resolve().parents[2]
_MODELS = _ROOT / "AINDY" / "db" / "models"
_VERSIONS = _ROOT / "alembic" / "versions"
_CREATE_ALL_MANAGED = {"memory_nodes", "memory_links"}


def _tablenames_in(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "__tablename__"
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)
                ):
                    names.add(node.value.value)
    return names


def _model_source_tables() -> set[str]:
    names: set[str] = set()
    for path in sorted(_MODELS.glob("*.py")):
        names |= _tablenames_in(path)
    return names


def _upgrade_sql(path: Path) -> str:
    """The text of a migration's upgrade() only (downgrade() drops what upgrade() made)."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "upgrade":
            return ast.get_source_segment(path.read_text(encoding="utf-8-sig"), node) or ""
    return ""


def _migration_live_tables() -> tuple[set[str], set[str]]:
    created: set[str] = set()
    dropped: set[str] = set()
    for path in sorted(_VERSIONS.glob("[0-9][0-9][0-9][0-9]_*.py")):
        body = _upgrade_sql(path)
        created |= set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?([a-z_]+)", body))
        created |= set(re.findall(r"create_table\(\s*['\"]([a-z_]+)['\"]", body))
        dropped |= set(re.findall(r"DROP TABLE (?:IF EXISTS )?([a-z_]+)", body))
        dropped |= set(re.findall(r"drop_table\(\s*['\"]([a-z_]+)['\"]", body))
    return created, dropped


def test_the_alembic_list_is_every_model_table_in_source():
    from AINDY.db.model_registry import runtime_alembic_table_names

    expected = _model_source_tables()
    assert len(expected) >= 30, "the source census found too few models; it is broken"
    assert "nodus_workflows" in expected  # the model the package __init__ does not import
    assert set(runtime_alembic_table_names()) == expected


def test_every_table_a_migration_created_and_did_not_drop_is_tracked():
    from AINDY.db.model_registry import runtime_alembic_table_names

    created, dropped = _migration_live_tables()
    assert {"effect_records", "mcp_oauth_clients", "user_provider_keys"} <= created  # liveness
    assert "nodus_trace_events" in dropped  # liveness: 0009
    live = created - dropped
    missing = live - set(runtime_alembic_table_names())
    assert not missing, f"tables a runtime migration created are not tracked by runtime Alembic: {sorted(missing)}"
    assert "nodus_trace_events" not in runtime_alembic_table_names()


def test_the_owned_list_adds_only_the_create_all_tables():
    from AINDY.db.model_registry import runtime_alembic_table_names, runtime_owned_table_names

    alembic_tables = set(runtime_alembic_table_names())
    owned = set(runtime_owned_table_names())
    assert alembic_tables <= owned
    assert owned - alembic_tables == _CREATE_ALL_MANAGED
    assert not (alembic_tables & _CREATE_ALL_MANAGED)


def test_alembic_env_uses_the_derived_list():
    # Supplement, not the coverage: the tests above cover the function env.py calls.
    tree = ast.parse((_ROOT / "alembic" / "env.py").read_text(encoding="utf-8-sig"))
    assigned = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "_RUNTIME_TABLES" for t in node.targets)
    ]
    assert len(assigned) == 1
    value = assigned[0].value
    assert not isinstance(value, (ast.Set, ast.List, ast.Tuple)), "env.py hand-copies the table list again"
    called = {n.func.id for n in ast.walk(value) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "runtime_alembic_table_names" in called
