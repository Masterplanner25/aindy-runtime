"""PERF-BASELINE-1 — work budgets on the real paths, counted, on real Postgres.

The entry asked for "a per-effect and per-turn number on the real path, recorded, with a
regression bound", and warned against two failure modes: a wall-clock threshold on shared CI (a
flake generator, `FLAKY-1`), and a check that is green because it measured nothing (variant 9).
So every number here is COUNTED WORK (`tests/integration/work_counter.py`), and every bound has a
control that makes it fail.

Three paths, the two that regressed once and the one the flag backlog is waiting on:

1. **Recall's query count does not grow with its candidate set** (`MEM-RECALL-N1-1`, fixed #458:
   it issued 3 queries per candidate). Asserted through the full `MemoryNodeDAO.recall()`, not a
   helper.
2. **Recall holds no connection across the query-embedding call** (`RT-MEMTXN-LEAK-1`: a held
   connection sat `idle in transaction` through a seconds-long API call and drained the pool).
   Asserted as a HOLD COUNT sampled inside the call, with a control that holds one on purpose.
3. **The durable path's per-effect cost**, the number the eight "soak then flip" items had no
   instrument for: an `EXACTLY_ONCE` dispatch through the real dispatcher and effect ledger. The
   gate's overhead (gate on minus gate off) is RECORDED as a budget, and the per-effect count must
   not grow as the ledger fills.

Budgets are exact counts observed on Postgres 15 when this was written. A change that ADDS work
fails here and must either be fixed or raise the budget in the same PR, where review can see it.
A change that removes work should lower the budget, so that it stays tight.
"""
from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest

from tests.integration.work_counter import count_work

pytestmark = pytest.mark.integration


@pytest.fixture
def engine(test_engine):
    if test_engine.dialect.name != "postgresql":
        pytest.skip("work budgets are recorded on Postgres")
    return test_engine


# ── 1. recall: no per-candidate queries ─────────────────────────────────────────────────────


def _seed_tagged(session, user_id, tag: str, n: int) -> None:
    from AINDY.memory.memory_persistence import MemoryNodeModel

    # Owned rows: recall's owner scope does not return ownerless ones.
    for i in range(n):
        session.add(MemoryNodeModel(content=f"note {i} about {tag}", tags=[tag], node_type="insight",
                                    memory_type="insight", user_id=user_id,
                                    embedding_pending=False, embedding_status="skipped"))
    session.flush()


def _recall_queries(engine, session, user_id, tag: str) -> tuple[int, int]:
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    with count_work(engine) as work:
        results = MemoryNodeDAO(session).recall(tags=[tag], limit=5, user_id=str(user_id))
    work.assert_saw_work()
    return work.queries, len(results)


def test_recall_query_count_does_not_grow_with_candidates(engine, db_session, test_user):
    small, large = f"few-{uuid.uuid4().hex[:6]}", f"many-{uuid.uuid4().hex[:6]}"
    _seed_tagged(db_session, test_user.id, small, 2)
    _seed_tagged(db_session, test_user.id, large, 15)  # limit=5: the tag path takes up to limit*3 = 15

    few_q, few_n = _recall_queries(engine, db_session, test_user.id, small)
    many_q, many_n = _recall_queries(engine, db_session, test_user.id, large)
    print(f"[work-budget] recall(tags, limit=5): {few_q} queries for {few_n} results; "
          f"{many_q} queries for {many_n} results")

    assert few_n == 2 and many_n == 5, "control: the seeded rows are what recall returned"
    assert many_q == few_q, (
        f"recall issued {many_q} queries over 15 candidates and {few_q} over 2: the count grows with "
        f"the candidate set, so a per-candidate query is back (MEM-RECALL-N1-1)"
    )
    assert many_q <= RECALL_TAG_QUERY_BUDGET, (many_q, RECALL_TAG_QUERY_BUDGET)


# ── 1b. expand(): the similar half costs 1 + n (MEM-EXPAND-DEAD-1, DEC-122) ──────────────────


def _expand_queries(engine, session, user_id, ids) -> tuple[int, int]:
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    with count_work(engine) as work:
        out = MemoryNodeDAO(session).expand(ids, user_id=str(user_id), include_linked=False, limit_per_node=2)
    work.assert_saw_work()
    return work.queries, sum(len(v["similar"]) for v in out["expansion_map"].values())


def test_expand_similar_costs_one_fetch_plus_one_query_per_node(engine, db_session, test_user, monkeypatch):
    """Before DEC-122 D4 each node cost four: its own fetch, two count()s that fed only a debug
    line, and the vector query. Now one fetch for all of them and one vector query each."""
    from AINDY.memory.embedding_providers import resolve_embedding_column_dimensions
    from AINDY.memory.memory_persistence import MemoryNodeModel

    monkeypatch.setenv("AINDY_MEMORY_EXPAND_SIMILAR", "true")
    monkeypatch.setenv("AINDY_MEMORY_EXPAND_MIN_SIMILARITY", "0")
    dims = resolve_embedding_column_dimensions()
    ids = []
    for i in range(3):
        # each expanded node gets its own near partner, so every expansion has a neighbour
        # outside the expanded set and the control below can't pass or fail on a tie
        for partner in (False, True):
            v = [0.0] * dims
            v[i] = 1.0
            if partner:
                v[i + 10] = 0.2
            node = MemoryNodeModel(content=f"n{i}{'p' if partner else ''}", tags=[], node_type="insight",
                                   memory_type="insight", user_id=test_user.id, embedding=v,
                                   embedding_pending=False, embedding_status="complete")
            db_session.add(node)
            db_session.flush()
            if not partner:
                ids.append(str(node.id))

    one_q, one_found = _expand_queries(engine, db_session, test_user.id, ids[:1])
    three_q, three_found = _expand_queries(engine, db_session, test_user.id, ids[:3])
    print(f"[work-budget] expand(similar): {one_q} queries for 1 node, {three_q} for 3")

    assert one_found >= 1 and three_found >= 3, ("control: the vector query ran and found neighbours", one_found, three_found)
    assert one_q == 1 + 1, one_q
    assert three_q == 1 + 3, (three_q, "a per-node fetch or count() is back")


# ── 2. recall: no connection held across the embedding call ─────────────────────────────────


def _held_during_embedding(engine, session) -> int:
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    seen: list[int] = []
    with count_work(engine) as work:
        def _embed(_query):
            seen.append(work.held)
            return None  # unusable: recall falls back to text matching, which still queries
        with patch("AINDY.memory.embedding_service.generate_query_embedding", _embed):
            MemoryNodeDAO(session).recall(query="how did we handle auth", limit=3)
    work.assert_saw_work()
    assert seen, "the embedding call was never reached; the probe measured nothing"
    return seen[0]


def test_recall_holds_no_connection_across_the_embedding_call(engine, testing_session_factory):
    session = testing_session_factory()
    try:
        assert _held_during_embedding(engine, session) == 0, (
            "a pooled connection was checked out while the query embedding was being generated; "
            "on a seconds-long API call that is RT-MEMTXN-LEAK-1's idle-in-transaction pool drain"
        )
    finally:
        session.close()


def test_control_a_session_already_in_a_transaction_is_seen_holding(engine, testing_session_factory):
    """Liveness for the probe above: a session that queried first DOES hold its connection, and
    the probe must say so, or the zero above would mean nothing."""
    from sqlalchemy import text

    session = testing_session_factory()
    try:
        with count_work(engine) as work:
            session.execute(text("SELECT 1"))
            held_after_query = work.held
        assert held_after_query == 1, "control: the counter does not see a held connection"
    finally:
        session.close()


# ── 3. the durable path: per-effect work ────────────────────────────────────────────────────


class _OkRm:
    def check_quota(self, _x):
        return True, None

    def record_usage(self, _x, _u):
        return None


def _register_probe():
    from AINDY.kernel import syscall_registry as R

    name = f"sys.v1.test.budget_{uuid.uuid4().hex[:8]}"
    runs: list[int] = []

    def handler(payload, ctx):
        runs.append(1)
        return {"ok": True}

    R.SYSCALL_REGISTRY[name] = R.SyscallEntry(handler=handler, capability="test.budget",
                                              execution_guarantee="EXACTLY_ONCE")
    return name, runs


def _dispatch_counted(engine, name: str, eu_id: str, payload: dict) -> int:
    from AINDY.kernel import syscall_dispatcher as D
    from AINDY.kernel import syscall_registry as R

    dispatcher = D.SyscallDispatcher()
    # One user per execution unit, as in production. A fresh user per call on a shared unit is the
    # cross-tenant collision the ledger refuses (DEC-118), so a replay would never happen.
    ctx = R.SyscallContext(execution_unit_id=eu_id, user_id=str(uuid.uuid5(uuid.NAMESPACE_URL, eu_id)),
                           capabilities=["test.budget"], trace_id="budget")
    with patch.object(D, "_get_rm", lambda: _OkRm()), count_work(engine) as work:
        envelope = dispatcher.dispatch(name, payload, ctx)
    assert envelope.get("status") == "success", envelope
    _last_work[:] = [work]
    return work.queries


_last_work: list = []


def test_the_gate_overhead_per_effect_is_recorded(engine, monkeypatch):
    """The per-effect number: what the effect ledger adds to one EXACTLY_ONCE dispatch."""
    name, runs = _register_probe()
    eu = str(uuid.uuid4())

    # The base gate's cost; the strict lock (default ON, DEC-141) is measured on its own below.
    monkeypatch.setenv("AINDY_SYSCALL_IDEMPOTENCY_STRICT", "0")
    monkeypatch.setenv("AINDY_SYSCALL_IDEMPOTENCY", "false")
    off = _dispatch_counted(engine, name, eu, {"n": "off"})
    monkeypatch.setenv("AINDY_SYSCALL_IDEMPOTENCY", "true")
    on = _dispatch_counted(engine, name, eu, {"n": "on"})
    replay = _dispatch_counted(engine, name, eu, {"n": "on"})
    print(f"[work-budget] EXACTLY_ONCE dispatch: gate off {off} queries; gate on {on} "
          f"(overhead {on - off}); replay {replay}")

    assert len(runs) == 2, "control: the replay must not re-run the handler, or the gate is not engaged"
    assert on > off, "the gate added no queries; it did not run, and the overhead below is vacuous"
    assert on - off <= GATE_OVERHEAD_BUDGET, (on - off, GATE_OVERHEAD_BUDGET)
    assert on <= EFFECT_QUERY_BUDGET, (on, EFFECT_QUERY_BUDGET)
    assert replay <= REPLAY_QUERY_BUDGET, (replay, REPLAY_QUERY_BUDGET)


def test_the_strict_lock_costs_two_statements_per_effect(engine, monkeypatch):
    """DEC-141 made the strict lock the default, so a default EXACTLY_ONCE dispatch on Postgres also
    takes and releases an advisory lock: `pg_try_advisory_lock` and `pg_advisory_unlock`, on a
    connection of their own (DEC-140), for a fresh effect and for a replay alike."""
    name, runs = _register_probe()
    eu = str(uuid.uuid4())
    monkeypatch.setenv("AINDY_SYSCALL_IDEMPOTENCY", "true")

    monkeypatch.setenv("AINDY_SYSCALL_IDEMPOTENCY_STRICT", "0")
    base = _dispatch_counted(engine, name, eu, {"n": "base"})
    base_replay = _dispatch_counted(engine, name, eu, {"n": "base"})
    assert _last_work[0].matching("advisory") == [], "control: strict off takes no lock"

    monkeypatch.delenv("AINDY_SYSCALL_IDEMPOTENCY_STRICT", raising=False)  # the default
    strict = _dispatch_counted(engine, name, eu, {"n": "strict"})
    locks = _last_work[0].matching("advisory")
    strict_replay = _dispatch_counted(engine, name, eu, {"n": "strict"})
    print(f"[work-budget] EXACTLY_ONCE strict: {strict} queries (base {base}); "
          f"replay {strict_replay} (base {base_replay})")

    assert len(runs) == 2, "control: each replay must not re-run the handler"
    assert len(locks) == STRICT_LOCK_BUDGET, f"the default did not take the strict lock: {locks}"
    assert strict - base == STRICT_LOCK_BUDGET, (strict, base)
    assert strict_replay - base_replay == STRICT_LOCK_BUDGET, (strict_replay, base_replay)


def _register_tool_probe():
    from AINDY.agents import tool_registry as tr

    name = f"budget.tool_{uuid.uuid4().hex[:8]}"
    runs: list[int] = []

    def _fn(args, user_id, db):
        runs.append(1)
        return {"ok": True}

    tr.register_tool(
        name=name, risk="low", description="work-budget probe", capability="c",
        required_capability="c", category="test", egress_scope="none",
        execution_guarantee="EXACTLY_ONCE",
    )(_fn)
    return name, runs


def _execute_tool_counted(engine, session_factory, name: str, run_id: str) -> dict:
    import contextlib

    from AINDY.agents import tool_registry as tr

    db = session_factory()
    try:
        with patch("AINDY.agents.capability_service.check_tool_capability",
                   return_value={"ok": True, "allowed_capabilities": [], "granted_tools": []}),              patch.object(tr, "queue_system_event", lambda **k: None),              patch("AINDY.platform_layer.secret_broker.capability_scope",
                   lambda caps: contextlib.nullcontext()),              count_work(engine) as work:
            out = tr.execute_tool(name, {"k": "v"}, "user-1", db, run_id=run_id, execution_token={"t": 1})
    finally:
        db.close()
    assert out.get("success") is True, out
    work.assert_saw_work()
    return {"queries": work.queries, "locks": work.matching("advisory"), "out": out}


def test_the_tool_strict_lock_costs_two_statements_per_effect(engine, testing_session_factory, monkeypatch):
    """DEC-148 made the strict lock the default on the TOOL seam too, so an engaged EXACTLY_ONCE
    tool on Postgres also takes and releases an advisory lock — the same two statements as the
    syscall path, on a connection of their own — for a fresh effect and for a replay alike."""
    from AINDY.agents import tool_registry as tr

    name, runs = _register_tool_probe()
    try:
        monkeypatch.setenv("AINDY_TOOL_IDEMPOTENCY", "1")

        monkeypatch.setenv("AINDY_TOOL_IDEMPOTENCY_STRICT", "0")
        run_base = str(uuid.uuid4())
        base = _execute_tool_counted(engine, testing_session_factory, name, run_base)
        base_replay = _execute_tool_counted(engine, testing_session_factory, name, run_base)
        assert base["locks"] == [] and base_replay["locks"] == [], "control: strict off takes no lock"
        assert base_replay["out"].get("idempotent_replay") is True, "control: the base gate is engaged"

        monkeypatch.delenv("AINDY_TOOL_IDEMPOTENCY_STRICT", raising=False)  # the default
        run_strict = str(uuid.uuid4())
        strict = _execute_tool_counted(engine, testing_session_factory, name, run_strict)
        strict_replay = _execute_tool_counted(engine, testing_session_factory, name, run_strict)
        print(f"[work-budget] tool EXACTLY_ONCE strict: {strict['queries']} queries "
              f"(base {base['queries']}); replay {strict_replay['queries']} (base {base_replay['queries']})")

        assert len(runs) == 2, "control: each replay must not re-run the tool"
        assert len(strict["locks"]) == STRICT_LOCK_BUDGET, f"the default did not take the strict lock: {strict['locks']}"
        assert len(strict_replay["locks"]) == STRICT_LOCK_BUDGET, strict_replay["locks"]
        assert strict["queries"] - base["queries"] == STRICT_LOCK_BUDGET, (strict["queries"], base["queries"])
        assert strict_replay["queries"] - base_replay["queries"] == STRICT_LOCK_BUDGET, (
            strict_replay["queries"], base_replay["queries"])
    finally:
        tr.TOOL_REGISTRY.pop(name, None)


def test_per_effect_work_does_not_grow_as_the_ledger_fills(engine, monkeypatch):
    monkeypatch.setenv("AINDY_SYSCALL_IDEMPOTENCY", "true")
    name, runs = _register_probe()
    eu = str(uuid.uuid4())

    first = _dispatch_counted(engine, name, eu, {"n": 0})
    for i in range(1, 26):
        _dispatch_counted(engine, name, eu, {"n": i})
    later = _dispatch_counted(engine, name, eu, {"n": 26})
    print(f"[work-budget] EXACTLY_ONCE effect #1: {first} queries; effect #27: {later}")

    assert len(runs) == 27, "control: every distinct payload is a distinct effect"
    assert later == first, (
        f"effect #27 cost {later} queries and effect #1 cost {first}: per-effect work grows with "
        f"the ledger, so the gate is scanning rather than keying"
    )


# Budgets: exact counts observed on Postgres 15 when this file was written (see module docstring).
# recall(tags, limit=5): 3 queries whatever the candidate count: one `memory_nodes` SELECT and two
# grouped `memory_links` SELECTs (MEM-RECALL-N1-1's batched connectivity).
RECALL_TAG_QUERY_BUDGET = 3
# One EXACTLY_ONCE dispatch. Gate off: 1 query (the `syscall.executed` system_events INSERT). Gate on:
# 6, so the effect ledger costs 5 per effect: an `effect_records` lookup, the `execution_units` lookup
# that links the row to its unit (DEC-108), the claim INSERT, a read-back SELECT and the completing
# UPDATE. A replay is 1 `effect_records` SELECT and emits no `syscall.executed` event.
GATE_OVERHEAD_BUDGET = 5
EFFECT_QUERY_BUDGET = 6
REPLAY_QUERY_BUDGET = 1
# The strict lock (default ON on the syscall path, DEC-141, and the tool seam, DEC-148) adds two
# statements on its own connection to an effect and to a replay: `pg_try_advisory_lock` and
# `pg_advisory_unlock`.
STRICT_LOCK_BUDGET = 2


# ── 4. per turn: what one agent step costs, on both backends ────────────────────────────────
#
# The other half of the number PERF-BASELINE-1 asked for. Plans of 1, 3 and 5 `runtime.selftest`
# steps (a tool that does no DB work of its own, so the count is the RUNTIME's per-step cost) run
# through the real `execute_agent_run_via_nodus` on each backend, with a committed run and a real
# capability token (the harness of `test_agent_vm_parity.py`).
#
# Per-step cost must be CONSTANT: going from 1 to 3 steps adds exactly what going from 3 to 5 adds.
# Step N must not cost more than step 1. ★ Scope of the count on `nodus_vm`: the tool calls run in
# the worker process, on that process's own engine, so this counts the PARENT's per-step work (the
# segment chain, the run's bookkeeping). `agent_flow` runs in-process and is counted whole.


@pytest.fixture
def _restore_request_context():
    from AINDY.main import _request_id_ctx

    before = _request_id_ctx.get()
    try:
        yield
    finally:
        _request_id_ctx.set(before)


def _selftest_plan(n: int) -> dict:
    return {"steps": [
        {"tool": "runtime.selftest", "args": {"echo": i}, "risk_level": "low", "description": f"s{i}"}
        for i in range(n)
    ]}


def _turn_queries(engine, backend: str, user_id, n: int, monkeypatch) -> int:
    from tests.integration.test_agent_vm_parity import _create_executing_run, _execute, _read_run

    plan = _selftest_plan(n)
    run_id, token = _create_executing_run(user_id, plan)
    with count_work(engine) as work:
        _execute(backend, run_id=run_id, plan=plan, token=token, user_id=user_id, monkeypatch=monkeypatch)
    work.assert_saw_work()
    run = _read_run(run_id)
    assert run["status"] == "completed" and run["steps_completed"] == n, (backend, n, run)
    return work.queries


@pytest.mark.parametrize("backend, budget_name", [
    ("agent_flow", "AGENT_FLOW_STEP_QUERY_BUDGET"),
    ("nodus_vm", "NODUS_VM_STEP_QUERY_BUDGET"),
])
def test_per_turn_work_is_constant_and_recorded(engine, monkeypatch, _restore_request_context, backend, budget_name):
    """★ Each plan size runs as a FRESH user. On one user the first run carries a one-time
    surcharge, and running 1, 3, 5 in order on one user read as per-step growth (13.5 then 42):
    the history confound, not the step index."""
    from tests.integration.test_agent_vm_parity import _committed_user

    # ★ One UNCOUNTED warm-up run first. The worker pool's background pre-warm touches the database
    # on the same engine, and on the first run it landed inside the 1-step window: that run read
    # 232 one time and 227 the next, so per-step cost looked like 57.5 then 55.0 (a flake).
    _turn_queries(engine, backend, _committed_user(), 1, monkeypatch)
    q1, q3, q5 = (_turn_queries(engine, backend, _committed_user(), n, monkeypatch) for n in (1, 3, 5))
    per_step_a, per_step_b = (q3 - q1) / 2, (q5 - q3) / 2
    print(f"[work-budget] {backend}: 1 step {q1} queries, 3 steps {q3}, 5 steps {q5}; "
          f"per step {per_step_a} then {per_step_b}")

    assert per_step_a == per_step_b, (
        f"{backend}: steps 2-3 cost {per_step_a} queries each but steps 4-5 cost {per_step_b}: per-step "
        f"work grows with the step index"
    )
    assert per_step_a > 0, f"{backend}: a step added no queries; the count is not on the path that runs"
    assert per_step_a <= globals()[budget_name], (backend, per_step_a, globals()[budget_name])


@pytest.mark.parametrize("backend", ["agent_flow", "nodus_vm"])
def test_a_users_run_does_not_cost_more_as_their_history_grows(engine, monkeypatch, _restore_request_context, backend):
    """The same 2-step plan, six runs by one user. After the user's first run (a one-time
    surcharge), a run must cost the same however much history the user has. A cost that scanned
    the user's past events or memory would grow here."""
    from tests.integration.test_agent_vm_parity import _committed_user

    user_id = _committed_user()
    runs = [_turn_queries(engine, backend, user_id, 2, monkeypatch) for _ in range(6)]
    print(f"[work-budget] {backend}: same user, 2-step plan x6: {runs}")
    assert runs[0] >= runs[1], f"{backend}: the first run cost less than a later one: {runs}"
    assert len(set(runs[1:])) == 1, f"{backend}: a run's cost changes as the user's history grows: {runs}"


# Per-step budgets on Postgres 15 (see section 4). Composition per step:
#   agent_flow: ~5 system_events + 5 event_edges INSERTs and the SELECTs those emissions make (28),
#               plus agent_steps / flow_runs / flow_history / agent_runs writes.
#   nodus_vm (PARENT side only): more event emission per step, as the parent replays the worker's.
# Event emission dominates the per-step cost on both backends.
AGENT_FLOW_STEP_QUERY_BUDGET = 42
NODUS_VM_STEP_QUERY_BUDGET = 55
# Also observed: a user's FIRST run costs 57 queries more than its later ones on both backends; the
# steady-state 2-step run is 168 (agent_flow) / 230 (nodus_vm parent side).
