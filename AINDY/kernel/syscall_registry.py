"""
Syscall Registry — A.I.N.D.Y. system call table.

Maps sys.v{N}.{domain}.{action} names to handler functions, required
capabilities, and ABI contracts.  Handlers are plain callables — no HTTP,
no FastAPI dependencies.

Registry structure
------------------
``SYSCALL_REGISTRY`` is a ``VersionedSyscallRegistry`` that supports both:

Flat key access (backward compatible)::

    entry = SYSCALL_REGISTRY["sys.v1.memory.read"]
    SYSCALL_REGISTRY["sys.v2.memory.read"] = SyscallEntry(...)

Versioned view::

    view = SYSCALL_REGISTRY.versioned        # {"v1": {"memory.read": entry}, …}
    v1   = SYSCALL_REGISTRY.get_version("v1")

Handler contract
----------------
Every handler must accept (payload: dict, context: SyscallContext) -> dict.
Handlers may raise — the dispatcher catches and wraps all exceptions.
Handlers may reuse a caller-provided SQLAlchemy session via
``context.metadata["_db"]``. If no session is provided, the handler opens and
owns its own session. Caller-owned sessions must never be committed, rolled
back, or closed by the handler.

ABI contract
------------
Each SyscallEntry carries:
  input_schema  — lightweight schema validated before execution
  output_schema — shape validated after execution (non-fatal)
  stable        — False marks the syscall as experimental
  deprecated    — True causes the dispatcher to emit a warning
  replacement   — full syscall name callers should migrate to
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from collections.abc import MutableMapping
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

logger = logging.getLogger(__name__)


# ── Execution context ─────────────────────────────────────────────────────────

@dataclass
class SyscallContext:
    """Immutable execution context passed into every syscall handler.

    Built by the dispatcher caller (e.g. NodusRuntimeAdapter) before
    dispatching. Handlers must not mutate this object.

    Attributes:
        execution_unit_id: Correlates to the active ExecutionUnit / FlowRun.
        user_id:           Authenticated caller; used for ownership enforcement.
        capabilities:      Explicit set of granted syscall capabilities.
        trace_id:          Propagated trace ID (equals execution_unit_id in
                           standard PersistentFlowRunner runs).
        memory_context:    Pre-loaded memory nodes available to the script.
        metadata:          Arbitrary caller-supplied key/value pairs.
    """
    execution_unit_id: str
    user_id: str
    capabilities: list[str]
    trace_id: str
    memory_context: list = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def db(self):
        return self.metadata.get("_db")


def _acquire_handler_db(context: SyscallContext) -> tuple[Any, bool]:
    """Return (db, owns_session) for a syscall handler.

    Contract:
    - If ``context.metadata["_db"]`` is present, the caller owns that session.
      Handlers may use it but must not close it and must not commit/rollback it; a write
      handler puts its work in a savepoint (``_begin_handler_write``, DEC-124).
    - Otherwise the handler opens ``SessionLocal()`` and owns cleanup.
    """
    external_db = context.metadata.get("_db")
    if external_db is not None:
        return external_db, False

    from AINDY.db.database import SessionLocal

    return SessionLocal(), True


def _begin_handler_write(db: Any, *, owns_session: bool) -> Any:
    """A savepoint around a write handler's work on a caller-owned session (DEC-124).

    On failure ``_finish_handler_write`` rolls back to it, so only the handler's own work is
    undone. Rolling back the caller's session instead discarded whatever the caller had not
    committed yet (the flow runner's queued node event, a route's earlier writes) and, under a
    test fixture sharing one outer transaction, the caller's ``FlowRun`` itself (FR-64).
    ``None`` for a session the handler owns, or when no savepoint can be opened.
    """
    if owns_session:
        return None
    try:
        return db.begin_nested()
    except Exception:
        logger.debug("[syscall_registry] could not open a savepoint on the caller's session", exc_info=True)
        return None


def _finish_handler_write(db: Any, *, owns_session: bool, success: bool, savepoint: Any = None) -> None:
    """Finalize DB state for write-capable handlers.

    Caller-owned sessions keep transaction ownership outside the syscall
    boundary: handlers only ``flush()`` on success and never close.
    Handler-owned sessions commit/rollback and close locally.

    DEC-124: with the ``savepoint`` from ``_begin_handler_write``, a failure rolls back to it and
    leaves the caller's own work alone. A savepoint the handler's DAO already closed (a DAO that
    commits) is skipped: that work is committed, there is nothing of the handler's left to undo.
    """
    if owns_session:
        try:
            if success:
                db.commit()
            else:
                db.rollback()
        finally:
            db.close()
        return

    if savepoint is not None:
        try:
            if getattr(savepoint, "is_active", False):
                if success:
                    savepoint.commit()
                else:
                    savepoint.rollback()
        except Exception:
            logger.debug("[syscall_registry] closing the handler savepoint failed", exc_info=True)
            if not success:
                # The handler is already raising; never mask that. Fall back to the old behaviour.
                try:
                    db.rollback()
                except Exception:
                    logger.debug("[syscall_registry] rollback on external DB session failed", exc_info=True)
                return
        if success:
            db.flush()
        return

    if success:
        db.flush()
        return

    try:
        db.rollback()
    except Exception:
        logger.debug("[syscall_registry] rollback on external DB session failed", exc_info=True)


def _resolve_tenant_user_id(context: SyscallContext, payload: dict[str, Any]) -> str | None:
    """Return the tenant-scoped user_id a handler may operate on.

    The caller context is authoritative. Handlers may accept an optional
    ``payload["user_id"]`` only when it matches the caller's tenant.
    """
    from AINDY.platform_layer.user_ids import parse_user_id

    context_user_id = parse_user_id(context.user_id)
    if context_user_id is None:
        return None

    requested_user_id = payload.get("user_id")
    if requested_user_id is None:
        return context_user_id

    normalized_requested = parse_user_id(requested_user_id)
    if normalized_requested is None:
        return None
    if normalized_requested != context_user_id:
        raise PermissionError(
            f"TENANT_VIOLATION: syscall may not access user_id {requested_user_id!r} "
            f"from tenant context {context.user_id!r}"
        )
    return context_user_id


# ── Capability constants ──────────────────────────────────────────────────────

# Default capability set granted to all Nodus script executions.
DEFAULT_NODUS_CAPABILITIES: list[str] = [
    "memory.read",
    "memory.write",
    "memory.search",
    "event.emit",
    "execution.read",
]


# ── Registry entry ────────────────────────────────────────────────────────────

class SyscallEntry:
    """Binds a handler callable to its required capability and ABI contract.

    All parameters after *description* are optional and default to safe values
    so existing code that constructs ``SyscallEntry(handler, capability)``
    continues to work without any changes.
    """

    __slots__ = (
        "handler", "capability", "description",
        "input_schema", "output_schema",
        "stable", "deprecated", "deprecated_since", "replacement",
        "compensate", "execution_guarantee", "read_only",
    )

    def __init__(
        self,
        handler: Callable[[dict, SyscallContext], dict],
        capability: str,
        description: str = "",
        input_schema: dict | None = None,
        output_schema: dict | None = None,
        stable: bool = True,
        deprecated: bool = False,
        deprecated_since: str | None = None,
        replacement: str | None = None,
        compensate: Callable[[dict, "SyscallContext"], dict | None] | None = None,
        execution_guarantee: str = "AT_LEAST_ONCE",
        read_only: bool = False,
    ) -> None:
        self.handler = handler
        # DEC-128: the syscall changes nothing a user would call data (it reads). Declared,
        # never inferred: undeclared counts as a write, and the MCP server refuses to expose a
        # write unless AINDY_MCP_SERVER_ALLOW_WRITES is set.
        self.read_only = bool(read_only)
        self.capability = capability
        self.description = description
        self.input_schema: dict = input_schema or {}
        self.output_schema: dict = output_schema or {}
        self.stable = stable
        self.deprecated = deprecated
        self.deprecated_since = deprecated_since
        self.replacement = replacement
        # MEB-1b: per-syscall idempotency declaration — "AT_LEAST_ONCE" (default) or
        # "EXACTLY_ONCE". EXACTLY_ONCE opts the syscall into the dispatcher effect
        # boundary (dedup per (execution_unit_id, syscall, payload)), and only when the
        # global AINDY_SYSCALL_IDEMPOTENCY flag is also on. This is the addressable
        # guarantee source that replaces the dead ExecutionUnit.extra lookup (IDEM-10).
        self.execution_guarantee = execution_guarantee
        # AGENT-HARDEN-3: optional compensating-undo hook. When set, a completed
        # effect of this syscall is *reversible* — undo_run_effects invokes it with
        # (effect: dict, context) to roll the effect back. None → the effect is
        # irreversible and is surfaced (never silently skipped) during undo.
        self.compensate = compensate

    @property
    def reversible(self) -> bool:
        """True when this syscall declares a compensating-undo hook (AGENT-HARDEN-3)."""
        return self.compensate is not None

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"SyscallEntry(capability={self.capability!r}, "
            f"handler={self.handler.__name__!r}, "
            f"deprecated={self.deprecated!r})"
        )


# ── Versioned registry ────────────────────────────────────────────────────────

class VersionedSyscallRegistry(MutableMapping):
    """MutableMapping that supports BOTH flat and versioned access patterns.

    **Flat access (backward compatible)**::

        registry["sys.v1.memory.read"]       # → SyscallEntry
        registry["sys.v1.memory.read"] = e   # write
        del registry["sys.v1.memory.read"]   # delete
        registry.get("sys.v1.memory.read")   # get-with-default
        "sys.v1.memory.read" in registry     # containment
        list(registry.keys())                # all registered full names

    **Versioned access**::

        registry.versioned                   # {"v1": {"memory.read": e}, …}
        registry.get_version("v1")           # {"memory.read": entry, …}
        registry.versions()                  # ["v1", "v2", …]

    Write operations (``__setitem__``, ``__delitem__``, ``pop``) keep
    both views in sync automatically.
    """

    def __init__(self) -> None:
        self._flat: dict[str, SyscallEntry] = {}
        self._versioned: dict[str, dict[str, SyscallEntry]] = {}

    # ── dict-like interface ────────────────────────────────────────────────

    @staticmethod
    def _split(key: str) -> tuple[str | None, str | None]:
        """Return (version, action) from 'sys.v1.memory.read', or (None, None)."""
        if not key.startswith("sys."):
            return None, None
        rest = key[4:]
        dot = rest.find(".")
        if dot == -1:
            return None, None
        return rest[:dot], rest[dot + 1:]

    def __getitem__(self, key: str) -> SyscallEntry:
        return self._flat[key]

    def __setitem__(self, key: str, value: SyscallEntry) -> None:
        if key in self._flat:
            existing = self._flat[key]
            if existing.handler is not value.handler:
                raise ValueError(
                    f"[SyscallRegistry] Syscall '{key}' is already registered with a "
                    f"different handler. Previous: "
                    f"{getattr(existing.handler, '__qualname__', repr(existing.handler))!r}  "
                    f"New: {getattr(value.handler, '__qualname__', repr(value.handler))!r}. "
                    "Each syscall must have exactly one registration point."
                )
        self._flat[key] = value
        version, action = self._split(key)
        if version and action:
            if version not in self._versioned:
                self._versioned[version] = {}
            self._versioned[version][action] = value

    def __delitem__(self, key: str) -> None:
        del self._flat[key]
        version, action = self._split(key)
        if version and action and version in self._versioned:
            self._versioned[version].pop(action, None)
            if not self._versioned[version]:
                del self._versioned[version]

    def __iter__(self) -> Iterator[str]:
        return iter(self._flat)

    def __len__(self) -> int:
        return len(self._flat)

    def __contains__(self, key: object) -> bool:
        return key in self._flat

    def pop(self, key: str, *args) -> SyscallEntry:  # type: ignore[override]
        val = self._flat.pop(key, *args)
        version, action = self._split(key)
        if version and action and version in self._versioned:
            self._versioned[version].pop(action, None)
            if not self._versioned[version]:
                del self._versioned[version]
        return val

    # ── Versioned views ────────────────────────────────────────────────────

    @property
    def versioned(self) -> dict[str, dict[str, SyscallEntry]]:
        """Return a shallow copy of the versioned registry."""
        return {v: dict(actions) for v, actions in self._versioned.items()}

    def get_version(self, version: str) -> dict[str, SyscallEntry]:
        """Return all entries registered under *version*."""
        return dict(self._versioned.get(version, {}))

    def versions(self) -> list[str]:
        """Return a sorted list of registered version strings."""
        return sorted(self._versioned.keys())


# ── Handlers ──────────────────────────────────────────────────────────────────
# Each handler:
#   - Accepts (payload: dict, context: SyscallContext)
#   - Returns a plain dict (becomes the "data" field in the response envelope)
#   - May reuse context.metadata["_db"] when the caller owns the transaction;
#     otherwise the handler opens and owns its own SessionLocal().
#   - May raise ValueError for bad payload; other exceptions = handler failure


def _handle_memory_read(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.read — recall memory nodes for the calling user.

    Payload keys (all optional):
        path      (str)        — MAS path or wildcard expression (overrides tag/query if exact)
        query     (str)        — semantic search string
        tags      (list[str])  — tag filter
        limit     (int)        — max results, default 5
        node_type (str)        — filter by node_type
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    path: str | None = payload.get("path")
    query: str | None = payload.get("query")
    tags: list | None = payload.get("tags")
    limit: int = int(payload.get("limit", 5))
    node_type: str | None = payload.get("node_type")

    db, owns_session = _acquire_handler_db(context)
    try:
        dao = MemoryNodeDAO(db)
        if path:
            nodes = dao.query_path(
                path_expr=path,
                query=query,
                tags=tags,
                user_id=context.user_id,
                limit=limit,
            )
        else:
            nodes = dao.recall(
                query=query,
                tags=tags,
                limit=limit,
                user_id=context.user_id,
                node_type=node_type,
            )
        return {"nodes": nodes, "count": len(nodes)}
    finally:
        if owns_session:
            db.close()


def _handle_memory_write(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.write — persist a new memory node for the calling user.

    Payload keys:
        content      (str)        — required; node text
        tags         (list[str])  — optional; classification tags
        node_type    (str)        — default "insight"
        significance (float)      — relevance weight 0.0-1.0, default 0.5
        path         (str)        — optional MAS path; auto-generated if omitted
        namespace    (str)        — optional namespace segment
        addr_type    (str)        — optional sub-category segment
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO
    from AINDY.memory.memory_address_space import path_from_write_payload

    content: str = payload.get("content", "")
    if not content:
        raise ValueError("sys.v1.memory.write requires non-empty 'content'")

    tags: list = payload.get("tags") or []
    node_type: str = payload.get("node_type", "insight")
    source: str = payload.get("source", "syscall")

    full_path, namespace, addr_type = path_from_write_payload(
        {**payload, "node_type": node_type},
        tenant_id=str(context.user_id),
    )
    from AINDY.memory.memory_address_space import parent_path_of
    parent_path = parent_path_of(full_path)

    db, owns_session = _acquire_handler_db(context)
    savepoint = _begin_handler_write(db, owns_session=owns_session)  # DEC-124
    try:
        dao = MemoryNodeDAO(db)
        node = dao.save(
            content=content,
            tags=tags,
            user_id=context.user_id,
            node_type=node_type,
            source=source,
            source_agent="syscall_dispatcher",
            # ROUTE-EFFECT-BYPASS-1 — merge the caller's `extra` rather than replacing it.
            # This previously hard-set `{"execution_unit_id": ...}`, so any caller-supplied
            # `extra` was silently dropped. That blocked routing `POST /memory/nodes` through
            # this syscall: the route passes `extra=body.extra`, and a naive rewire would have
            # been a silent data loss rather than a visible failure. The execution id still
            # wins on a key collision — it is provenance, not caller data.
            extra={**(payload.get("extra") or {}),
                   "execution_unit_id": context.execution_unit_id},
            path=full_path,
            namespace=namespace,
            addr_type=addr_type,
            parent_path=parent_path,
        )
        result = {"node": node, "path": full_path}
    except Exception:
        _finish_handler_write(db, owns_session=owns_session, success=False, savepoint=savepoint)
        raise
    _finish_handler_write(db, owns_session=owns_session, success=True, savepoint=savepoint)
    return result


def _handle_memory_link(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.link — link two memory nodes owned by the caller.

    Payload keys:
        source_id (str)   — required; node the link starts from
        target_id (str)   — required; node the link points to
        link_type (str)   — default "related"
        weight    (float) — default 0.5

    ROUTE-EFFECT-BYPASS-1 (item C). `POST /memory/links` previously reached
    ``MemoryNodeDAO.create_link`` directly, so building the memory graph passed no capability
    check, no tenant-isolation check and no effect ledger.

    ★ It carries its own ``memory.link`` capability rather than reusing ``memory.write``. A
    syscall that adds mediation but no authority granularity is not worth the public surface —
    and writing a *node* is a different power from wiring the graph between them. This follows
    ``memory.delete``, which likewise holds a capability ``memory.write`` does not grant.

    Both endpoints are resolved **tenant-scoped first**, so a caller cannot discover or link to
    another tenant's node: a foreign id is indistinguishable from a missing one.
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    source_id = str(payload.get("source_id") or "").strip()
    target_id = str(payload.get("target_id") or "").strip()
    if not source_id or not target_id:
        raise ValueError("sys.v1.memory.link requires 'source_id' and 'target_id'")

    link_type: str = payload.get("link_type") or "related"
    weight: float = float(payload.get("weight") if payload.get("weight") is not None else 0.5)
    user_id = str(context.user_id or "")

    db, owns_session = _acquire_handler_db(context)
    savepoint = _begin_handler_write(db, owns_session=owns_session)  # DEC-124
    try:
        dao = MemoryNodeDAO(db)
        # Tenant-scoped existence check before the write. `create_link` also rejects a missing
        # node, but only as a generic ValueError — resolving here lets the caller distinguish
        # "no such node" from "invalid link", which the HTTP route maps to 404 vs 422.
        if dao.get_by_id(source_id, user_id=user_id) is None:
            raise LookupError(f"source node {source_id!r} not found")
        if dao.get_by_id(target_id, user_id=user_id) is None:
            raise LookupError(f"target node {target_id!r} not found")

        link = dao.create_link(source_id, target_id, link_type, weight, user_id=user_id)
        result = {"link": link}
    except Exception:
        _finish_handler_write(db, owns_session=owns_session, success=False, savepoint=savepoint)
        raise
    _finish_handler_write(db, owns_session=owns_session, success=True, savepoint=savepoint)
    return result


def _handle_memory_delete(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.delete — hard-delete a memory node owned by the caller.

    Payload keys:
        node_id (str) — required; UUID of the node to delete.

    Tenant-scoped and idempotent: deleting a missing node, or a node owned by another
    tenant, returns ``{"deleted": False, "node_id": ...}`` without error and without
    revealing existence. Hard delete — the DB cascades to the node's history, trace
    memberships, causal edges, and links (irreversible).
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    node_id = payload.get("node_id", "")
    if not node_id:
        raise ValueError("sys.v1.memory.delete requires 'node_id'")

    db, owns_session = _acquire_handler_db(context)
    savepoint = _begin_handler_write(db, owns_session=owns_session)  # DEC-124
    try:
        dao = MemoryNodeDAO(db)
        deleted = dao.delete_by_id(str(node_id), user_id=context.user_id)
        result = {"deleted": bool(deleted), "node_id": str(node_id)}
    except Exception:
        _finish_handler_write(db, owns_session=owns_session, success=False, savepoint=savepoint)
        raise
    _finish_handler_write(db, owns_session=owns_session, success=True, savepoint=savepoint)
    return result


def _memory_write_reversal_refusal(db: Any, node_id: str, recorded: dict, current: dict) -> str | None:
    """Why a written node must not be deleted, or ``None`` when it may be (DEC-109).

    The delete cascades, so it is refused when anything has been built on the node. Reads and
    feedback do not refuse: they change counters, not the node. Causal edges do not refuse either:
    they record where the node came from, and they go with it.
    """
    import uuid as _uuid

    from AINDY.db.models.memory_node_history import MemoryNodeHistory
    from AINDY.db.models.memory_trace_node import MemoryTraceNode
    from AINDY.memory.memory_persistence import MemoryLinkModel

    for key in ("content", "tags", "node_type"):
        if recorded.get(key) != current.get(key):
            return f"its {key} changed after the write"
    node_uuid = _uuid.UUID(str(node_id))
    if db.query(MemoryNodeHistory.id).filter(MemoryNodeHistory.node_id == node_uuid).first():
        return "it has been edited since the write"
    linked = (
        db.query(MemoryLinkModel.id)
        .filter(
            (MemoryLinkModel.source_node_id == node_uuid)
            | (MemoryLinkModel.target_node_id == node_uuid)
        )
        .first()
    )
    if linked:
        return "another node links to it or from it"
    if db.query(MemoryTraceNode.id).filter(MemoryTraceNode.node_id == node_uuid).first():
        return "it belongs to a memory trace"
    return None


def _compensate_memory_write(effect: dict, context: SyscallContext) -> dict:
    """Reverse ``sys.v1.memory.write`` by deleting the node it wrote (UNDO-COMPENSATORS-1, DEC-109).

    Raising records the effect as ``failed``, which stays retryable, and leaves the node in place.
    A node that is already gone counts as reversed. The delete is scoped to the caller, so another
    tenant's node reads as gone and is never touched.
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    result = effect.get("result_payload")
    recorded = result.get("node") if isinstance(result, dict) else None
    node_id = recorded.get("id") if isinstance(recorded, dict) else None
    if not node_id:
        raise ValueError("the effect record holds no node id to reverse")
    user_id = str(getattr(context, "user_id", "") or "")
    if not user_id:
        raise ValueError("reversing a memory write requires the owner's tenant context")

    db, owns_session = _acquire_handler_db(context)
    try:
        dao = MemoryNodeDAO(db)
        current = dao.get_by_id(str(node_id), user_id=user_id)
        if current is None:
            receipt = {"node_id": str(node_id), "deleted": False}
        else:
            refusal = _memory_write_reversal_refusal(db, str(node_id), recorded, current)
            if refusal:
                raise ValueError(f"memory node {node_id} was not deleted: {refusal}")
            receipt = {"node_id": str(node_id), "deleted": bool(dao.delete_by_id(str(node_id), user_id=user_id))}
    except Exception:
        # A caller-owned session belongs to `undo_run_effects`, whose savepoint unwinds this. A
        # rollback here would also discard the audit rows of the effects already processed.
        if owns_session:
            _finish_handler_write(db, owns_session=True, success=False)
        raise
    if owns_session:
        _finish_handler_write(db, owns_session=True, success=True)
    return receipt


def _handle_memory_search(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.search — semantic search over the user's memory nodes.

    Payload keys:
        query  (str) — required; search string
        limit  (int) — max results, default 5
        path   (str) — optional MAS path prefix to scope the search
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    query: str = payload.get("query", "")
    if not query:
        raise ValueError("sys.v1.memory.search requires non-empty 'query'")
    limit: int = int(payload.get("limit", 5))
    path: str | None = payload.get("path")

    db, owns_session = _acquire_handler_db(context)
    try:
        dao = MemoryNodeDAO(db)
        if path:
            nodes = dao.query_path(
                path_expr=path,
                query=query,
                user_id=context.user_id,
                limit=limit,
            )
        else:
            nodes = dao.recall(
                query=query,
                limit=limit,
                user_id=context.user_id,
            )
        return {"nodes": nodes, "count": len(nodes)}
    finally:
        if owns_session:
            db.close()


def _handle_memory_similar(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.similar — nearest memory nodes by embedding similarity alone (DEC-142).

    Payload keys:
        query          (str)   — required; text to embed and compare against
        limit          (int)   — max results, default 5
        node_type      (str)   — optional; only nodes of this type
        min_similarity (float) — optional; drop results below this score (0..1), default 0.0

    ROUTE-EFFECT-BYPASS-1, the last route. ``POST /memory/nodes/search`` called
    ``MemoryNodeDAO.find_similar`` directly. ``sys.v1.memory.search`` could not take it over: that
    syscall runs hybrid recall (``dao.recall``: semantic, graph, recency, success and usage
    weights) and has no ``node_type`` or ``min_similarity``, so routing the endpoint through it
    would have changed its results under cover of a mediation fix. This is pure vector
    similarity, the same call the route made.

    The embedding is generated BEFORE the session is touched (RT-MEMTXN-LEAK-1): the embedding
    API is slow, and a session that has already queried holds a pooled connection across it. An
    embedding failure degrades to a zero vector and an empty result, as the route always did.
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO
    from AINDY.memory.embedding_service import generate_query_embedding

    query = payload.get("query")
    if not isinstance(query, str):
        raise ValueError("sys.v1.memory.similar requires 'query' (a string)")
    limit = int(payload.get("limit") if payload.get("limit") is not None else 5)
    node_type = payload.get("node_type") or None
    min_similarity = float(payload.get("min_similarity") if payload.get("min_similarity") is not None else 0.0)

    query_embedding = generate_query_embedding(query)
    db, owns_session = _acquire_handler_db(context)
    try:
        nodes = MemoryNodeDAO(db).find_similar(
            query_embedding=query_embedding,
            limit=limit,
            user_id=context.user_id,
            node_type=node_type,
            min_similarity=min_similarity,
        )
        return {"nodes": nodes, "count": len(nodes)}
    finally:
        if owns_session:
            db.close()


def _handle_memory_list(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.list — list nodes at a MAS path (one level or recursive).

    Payload keys:
        path      (str) — required; MAS prefix (use /* for one level, /** for recursive)
        limit     (int) — max results, default 50
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    path: str = payload.get("path", "")
    if not path:
        raise ValueError("sys.v1.memory.list requires 'path'")
    limit: int = int(payload.get("limit", 50))

    db, owns_session = _acquire_handler_db(context)
    try:
        dao = MemoryNodeDAO(db)
        nodes = dao.query_path(path_expr=path, user_id=context.user_id, limit=limit)
        return {"nodes": nodes, "count": len(nodes), "path": path}
    finally:
        if owns_session:
            db.close()


def _handle_memory_tree(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.tree — return a hierarchical tree of nodes under a path.

    Payload keys:
        path  (str) — required; MAS prefix
        limit (int) — max nodes to fetch before building tree, default 200
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO
    from AINDY.memory.memory_address_space import build_tree, wildcard_prefix, is_exact, normalize_path

    path: str = payload.get("path", "")
    if not path:
        raise ValueError("sys.v1.memory.tree requires 'path'")
    limit: int = int(payload.get("limit", 200))

    db, owns_session = _acquire_handler_db(context)
    try:
        dao = MemoryNodeDAO(db)
        if is_exact(path):
            nodes = dao.walk_path(normalize_path(path), user_id=context.user_id, limit=limit)
        else:
            nodes = dao.walk_path(wildcard_prefix(path), user_id=context.user_id, limit=limit)
        tree = build_tree(nodes)
        return {"tree": tree, "node_count": len(nodes), "path": path}
    finally:
        if owns_session:
            db.close()


def _handle_memory_trace(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.memory.trace — follow the causal chain from a node at a path.

    Payload keys:
        path   (str) — required; exact MAS path to start from
        depth  (int) — max hops to follow, default 5
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    path: str = payload.get("path", "")
    if not path:
        raise ValueError("sys.v1.memory.trace requires 'path'")
    depth: int = int(payload.get("depth", 5))

    db, owns_session = _acquire_handler_db(context)
    try:
        dao = MemoryNodeDAO(db)
        chain = dao.causal_trace(path=path, depth=depth, user_id=context.user_id)
        return {"chain": chain, "depth": len(chain), "path": path}
    finally:
        if owns_session:
            db.close()


def _handle_flow_run(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.flow.run — execute a registered flow by name.

    Payload keys:
        flow_name     (str)  — required; must exist in FLOW_REGISTRY
        initial_state (dict) — optional; passed to PersistentFlowRunner.start()
        workflow_type (str)  — optional; default "syscall"

    Context metadata keys (internal use):
        _db  — caller-provided SQLAlchemy Session. When present the handler
               uses it directly and skips close() so the caller's transaction
               boundary is preserved. When absent the handler opens and closes
               its own session.
    """
    from AINDY.runtime.flow_engine import FLOW_REGISTRY, PersistentFlowRunner

    flow_name: str = payload.get("flow_name", "")
    if not flow_name:
        raise ValueError("sys.v1.flow.run requires 'flow_name'")

    flow = FLOW_REGISTRY.get(flow_name)
    if flow is None:
        raise ValueError(
            f"sys.v1.flow.run: unknown flow '{flow_name}' — "
            f"not registered. Available: {sorted(FLOW_REGISTRY.keys())}"
        )

    initial_state: dict = dict(payload.get("initial_state") or {})
    workflow_type: str = payload.get("workflow_type", flow_name)
    extension_call = (
        dict(context.metadata.get("_extension_call"))
        if isinstance(context.metadata, dict) and isinstance(context.metadata.get("_extension_call"), dict)
        else None
    )
    if extension_call is not None:
        initial_state.setdefault(
            "_runtime_extension_scope",
            {
                "tenant_user_id": str(context.user_id or ""),
                "extension_name": str(extension_call.get("extension_name") or ""),
                "owner_class": str(extension_call.get("owner_class") or ""),
                "operation": str(extension_call.get("operation") or "flow.run"),
            },
        )

    db, owns_session = _acquire_handler_db(context)
    try:
        runner = PersistentFlowRunner(
            flow=flow,
            db=db,
            user_id=context.user_id,
            workflow_type=workflow_type,
        )
        result = runner.start(initial_state, flow_name=flow_name)
        from AINDY.kernel.syscall_outcome import OUTCOME_KEY

        data = {"flow_result": result}
        # FLOW-PARALLEL-1 phase 2 — a run that completed past failed fan-out branches carries
        # EFFECT-PARTIAL-1's marker; lifting it makes the ENVELOPE say `partial` and the
        # ledger record it, at the one resolution point the dispatcher already has.
        if isinstance(result, dict) and OUTCOME_KEY in result:
            data[OUTCOME_KEY] = result[OUTCOME_KEY]
        return data
    finally:
        if owns_session:
            db.close()


def _handle_event_emit(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.event.emit — emit a SystemEvent on the A.I.N.D.Y. event bus.

    Payload keys:
        event_type (str)  — required; e.g. "operation.completed"
        payload    (dict) — optional; merged into the event payload
    """
    from AINDY.core.system_event_service import emit_system_event

    event_type: str = payload.get("event_type", "")
    if not event_type:
        raise ValueError("sys.v1.event.emit requires 'event_type'")

    event_payload: dict = dict(payload.get("payload") or {})
    extension_call = (
        dict(context.metadata.get("_extension_call"))
        if isinstance(context.metadata, dict) and isinstance(context.metadata.get("_extension_call"), dict)
        else None
    )
    source = "syscall_dispatcher"
    if extension_call is not None:
        event_payload.setdefault(
            "_runtime_extension_scope",
            {
                "tenant_user_id": str(context.user_id or ""),
                "extension_name": str(extension_call.get("extension_name") or ""),
                "owner_class": str(extension_call.get("owner_class") or ""),
                "operation": str(extension_call.get("operation") or "event.emit"),
            },
        )
        extension_name = str(extension_call.get("extension_name") or "").strip()
        if extension_name:
            source = f"extension:{extension_name}"

    db, owns_session = _acquire_handler_db(context)
    savepoint = _begin_handler_write(db, owns_session=owns_session)  # DEC-124
    try:
        event_id = emit_system_event(
            db=db,
            event_type=event_type,
            user_id=context.user_id,
            trace_id=context.trace_id,
            source=source,
            payload={
                **event_payload,
                "execution_unit_id": context.execution_unit_id,
            },
        )
        result = {"event_id": str(event_id) if event_id else None}
    except Exception:
        _finish_handler_write(db, owns_session=owns_session, success=False, savepoint=savepoint)
        raise
    _finish_handler_write(db, owns_session=owns_session, success=True, savepoint=savepoint)
    return result


# ── Example v2 handler ────────────────────────────────────────────────────────
# Demonstrates ABI evolution: v2.memory.read adds structured ``filters``
# without breaking the v1 interface.

def _handle_memory_read_v2(payload: dict, context: SyscallContext) -> dict:
    """sys.v2.memory.read — enhanced recall with structured field filters.

    Extends v1 with:
        filters (dict) — optional; key/value field filters applied after recall.
            Supported keys: memory_type, node_type, min_impact (float).

    All v1 payload keys remain valid.  If *filters* is absent the response is
    identical to sys.v1.memory.read.
    """
    from AINDY.db.dao.memory_node_dao import MemoryNodeDAO

    path: str | None = payload.get("path")
    query: str | None = payload.get("query")
    tags: list | None = payload.get("tags")
    limit: int = int(payload.get("limit", 5))
    node_type: str | None = payload.get("node_type")
    filters: dict = payload.get("filters") or {}

    db, owns_session = _acquire_handler_db(context)
    try:
        dao = MemoryNodeDAO(db)
        if path:
            nodes = dao.query_path(path_expr=path, query=query, tags=tags,
                                   user_id=context.user_id, limit=limit)
        else:
            nodes = dao.recall(query=query, tags=tags, limit=limit * 2,
                               user_id=context.user_id, node_type=node_type)

        # Apply structured filters (v2 extension)
        if filters:
            if "memory_type" in filters:
                nodes = [n for n in nodes if n.get("memory_type") == filters["memory_type"]]
            if "node_type" in filters:
                nodes = [n for n in nodes if n.get("node_type") == filters["node_type"]]
            if "min_impact" in filters:
                min_imp = float(filters["min_impact"])
                nodes = [n for n in nodes if (n.get("impact_score") or 0.0) >= min_imp]

        return {"nodes": nodes[:limit], "count": min(len(nodes), limit), "version": "v2"}
    finally:
        if owns_session:
            db.close()


# ── Execution entry-point handlers ───────────────────────────────────────────
# These wrap the four top-level execution entry points so ALL code paths go
# through the syscall layer. Internal proxies (run_flow, execute_intent, …)
# call these handlers; direct callers use the public proxy functions instead.


def _handle_flow_execute_intent(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.flow.execute_intent — top-level intent execution with strategy selection.

    Payload keys:
        intent_data (dict) — required; at minimum {"workflow_type": "..."}

    Context metadata keys (internal use):
        _db — caller-provided SQLAlchemy Session (transaction preserved).
    """
    intent_data: dict = payload.get("intent_data") or {}
    if not intent_data:
        raise ValueError("sys.v1.flow.execute_intent requires non-empty 'intent_data'")

    db, owns_session = _acquire_handler_db(context)
    try:
        from AINDY.runtime.flow_engine import _execute_intent_direct
        result = _execute_intent_direct(
            intent_data=intent_data,
            db=db,
            user_id=context.user_id,
        )
        return {"intent_result": result}
    finally:
        if owns_session:
            db.close()


def _handle_nodus_execute(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.nodus.execute — execute a Nodus script via flow-backed orchestration.

    Payload keys:
        script           (str)        — required; Nodus source code
        input_payload    (dict)       — optional; script input variables
        error_policy     (str)        — optional; "halt" (default) or "continue"
        workflow_type    (str)        — optional; default "nodus_execute"
        trace_id         (str)        — optional; correlation ID
        node_max_retries (int)        — optional; per-node retry override

    Context metadata keys (internal use):
        _db                 — caller-provided SQLAlchemy Session.
        _extra_initial_state — extra keys merged into initial flow state.
    """
    script: str = payload.get("script", "")
    if not script:
        raise ValueError("sys.v1.nodus.execute requires 'script'")

    input_payload: dict = payload.get("input_payload") or {}
    error_policy: str = payload.get("error_policy", "halt")
    workflow_type: str = payload.get("workflow_type", "nodus_execute")
    trace_id: str | None = payload.get("trace_id")
    node_max_retries = payload.get("node_max_retries")
    extra_initial_state: dict | None = context.metadata.get("_extra_initial_state")

    db, owns_session = _acquire_handler_db(context)
    try:
        from AINDY.runtime.nodus_execution_service import _run_nodus_via_flow_direct
        result = _run_nodus_via_flow_direct(
            script=script,
            input_payload=input_payload,
            error_policy=error_policy,
            db=db,
            user_id=context.user_id,
            workflow_type=workflow_type,
            trace_id=trace_id,
            extra_initial_state=extra_initial_state,
            node_max_retries=node_max_retries,
        )
        return {"nodus_result": result}
    finally:
        if owns_session:
            db.close()


def _handle_job_submit(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.job.submit — submit a named async job to the automation pipeline.

    Payload keys:
        task_name    (str)  — required; name registered in _JOB_REGISTRY
        payload      (dict) — optional; forwarded to the job handler
        source       (str)  — optional; label for the AutomationLog
        max_attempts (int)  — optional; retry budget (default 1)
    """
    task_name: str = payload.get("task_name", "")
    if not task_name:
        raise ValueError("sys.v1.job.submit requires 'task_name'")

    job_payload: dict = payload.get("payload") or {}
    source: str = payload.get("source", "syscall")
    max_attempts: int = int(payload.get("max_attempts", 1))

    from AINDY.platform_layer.async_job_service import submit_async_job
    log_id = submit_async_job(
        task_name=task_name,
        payload=job_payload,
        user_id=context.user_id,
        source=source,
        max_attempts=max_attempts,
    )
    return {"log_id": log_id, "task_name": task_name, "source": source}


def _handle_agent_execute(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.agent.execute — execute an approved AgentRun via the deterministic runtime.

    Payload keys:
        run_id (str) — required; ID of an AgentRun with status "approved"

    Context metadata keys (internal use):
        _db — caller-provided SQLAlchemy Session.
    """
    run_id: str = payload.get("run_id", "")
    if not run_id:
        raise ValueError("sys.v1.agent.execute requires 'run_id'")

    db, owns_session = _acquire_handler_db(context)
    try:
        from AINDY.agents.agent_runtime import execute_run
        result = execute_run(run_id=run_id, user_id=context.user_id, db=db)
        return {"run_result": result}
    finally:
        if owns_session:
            db.close()


def _handle_agent_count_runs(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.agent.count_runs - count AgentRun rows for a user, optionally filtered by status."""
    from AINDY.db.models import AgentRun

    db, owns_session = _acquire_handler_db(context)
    try:
        query = db.query(AgentRun.id)
        normalized_user_id = _resolve_tenant_user_id(context, payload)
        if normalized_user_id is None:
            return {"count": 0}
        query = query.filter(AgentRun.user_id == normalized_user_id)

        status_filter = payload.get("status")
        if status_filter:
            statuses = status_filter if isinstance(status_filter, list) else [status_filter]
            query = query.filter(AgentRun.status.in_(statuses))

        return {"count": query.count()}
    finally:
        if owns_session:
            db.close()


def _handle_agent_list_recent_runs(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.agent.list_recent_runs - list recent AgentRun rows for a user as plain dicts."""
    from AINDY.agents.agent_runtime import run_to_dict
    from AINDY.db.models import AgentRun

    db, owns_session = _acquire_handler_db(context)
    try:
        normalized_user_id = _resolve_tenant_user_id(context, payload)
        if normalized_user_id is None:
            return {"runs": []}

        limit = int(payload.get("limit", 10))
        rows = (
            db.query(AgentRun)
            .filter(AgentRun.user_id == normalized_user_id)
            .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
            .limit(limit)
            .all()
        )
        return {"runs": [run_to_dict(row) for row in rows]}
    finally:
        if owns_session:
            db.close()


def _handle_agent_ensure_initial_run(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.agent.ensure_initial_run - find or create the initial signup AgentRun sentinel for a user."""
    from AINDY.db.models import AgentRun

    db, owns_session = _acquire_handler_db(context)
    savepoint = _begin_handler_write(db, owns_session=owns_session)  # DEC-124
    try:
        normalized_user_id = _resolve_tenant_user_id(context, payload)
        if normalized_user_id is None:
            return {"run_id": None, "created": False}

        existing = (
            db.query(AgentRun)
            .filter(
                AgentRun.user_id == normalized_user_id,
                AgentRun.goal == "Initial agent context",
            )
            .first()
        )
        if existing:
            return {"run_id": str(existing.id), "created": False}

        run = AgentRun(
            user_id=normalized_user_id,
            goal="Initial agent context",
            status="completed",
            overall_risk="low",
            steps_total=0,
        )
        db.add(run)
        _finish_handler_write(db, owns_session=owns_session, success=True, savepoint=savepoint)
        db.refresh(run)
        return {"run_id": str(run.id), "created": True}
    except Exception:
        _finish_handler_write(db, owns_session=owns_session, success=False, savepoint=savepoint)
        raise


#: AgentRun statuses from which a cooperative cancel may fire (all non-terminal).
_CANCELLABLE_AGENT_RUN_STATUSES: tuple[str, ...] = (
    "pending_approval",
    "approved",
    "executing",
    "waiting",
    "delegated",
)


def _handle_agent_cancel(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.agent.cancel — cooperatively cancel a non-terminal AgentRun (AGENT-HARDEN-1).

    Flips the run to the terminal ``cancelled`` state via an atomic compare-and-set
    from any active status (``pending_approval`` / ``approved`` / ``executing`` /
    ``waiting`` / ``delegated``). The transition is committed here so it is durable
    and visible across threads: a run mid-execution on the VM-backed segment chain
    observes the flip at the next **segment boundary** and halts before the next
    tool call (mid-tool state is never corrupted), and a parked (``waiting``) run
    never resumes because the scheduler resume claim requires ``status='waiting'``.

    Terminal runs (``completed`` / ``failed`` / ``cancelled``) are an idempotent
    no-op — the existing terminal status is returned untouched.

    Payload keys:
        run_id (str) — required; AgentRun id to cancel.
        reason (str) — optional; recorded in error_message and the CANCELLED event.

    Context metadata keys (internal use):
        _db — caller-provided SQLAlchemy Session.
    """
    import uuid as _uuid

    from AINDY.db.models import AgentRun

    run_id = str(payload.get("run_id", "")).strip()
    if not run_id:
        raise ValueError("sys.v1.agent.cancel requires 'run_id'")

    normalized_user_id = _resolve_tenant_user_id(context, {})
    if normalized_user_id is None:
        raise ValueError(
            "sys.v1.agent.cancel requires an authenticated tenant context"
        )

    try:
        run_uuid = _uuid.UUID(run_id)
    except (ValueError, AttributeError, TypeError):
        raise ValueError(f"sys.v1.agent.cancel: invalid run_id {run_id!r}")

    reason = str(payload.get("reason") or "").strip()

    db, owns_session = _acquire_handler_db(context)
    try:
        run = (
            db.query(AgentRun)
            .filter(AgentRun.id == run_uuid, AgentRun.user_id == normalized_user_id)
            .first()
        )
        if run is None:
            raise ValueError(f"sys.v1.agent.cancel: no agent run {run_id!r}")

        previous_status = run.status
        if previous_status not in _CANCELLABLE_AGENT_RUN_STATUSES:
            # Already terminal — never overwrite a completed/failed/cancelled run.
            return {"cancelled": False, "status": previous_status, "run_id": run_id}

        # Atomic CAS: exactly one caller wins even across a concurrent terminal
        # transition by the execution thread. synchronize_session=False mirrors the
        # resume-claim pattern in nodus_execution_service.
        claimed = (
            db.query(AgentRun)
            .filter(
                AgentRun.id == run_uuid,
                AgentRun.status.in_(_CANCELLABLE_AGENT_RUN_STATUSES),
            )
            .update(
                {
                    "status": "cancelled",
                    "wait_state": None,
                    "completed_at": datetime.now(timezone.utc),
                    "error_message": f"cancelled: {reason}" if reason else "cancelled",
                },
                synchronize_session=False,
            )
        )
        # Commit is load-bearing: the running execution thread reads this row in a
        # separate session and must observe the cancel at its next boundary check.
        db.commit()

        if not claimed:
            # Lost the race to a concurrent terminal transition; report the winner.
            fresh = db.query(AgentRun.status).filter(AgentRun.id == run_uuid).first()
            return {
                "cancelled": False,
                "status": fresh[0] if fresh else None,
                "run_id": run_id,
            }

        # Terminal lifecycle event — best-effort (required=False): a cancel must
        # never be blocked by an event-store hiccup.
        try:
            from AINDY.core.execution_signal_helper import record_agent_event

            record_agent_event(
                run_id=run_id,
                user_id=str(normalized_user_id),
                event_type="CANCELLED",
                db=db,
                correlation_id=None,
                payload={
                    "previous_status": previous_status,
                    "reason": reason or None,
                },
                required=False,
            )
        except Exception:
            logger.debug(
                "[syscall_registry] CANCELLED event emit skipped for %s",
                run_id,
                exc_info=True,
            )

        return {
            "cancelled": True,
            "previous_status": previous_status,
            "status": "cancelled",
            "run_id": run_id,
        }
    except Exception:
        try:
            db.rollback()
        except Exception:
            logger.debug(
                "[syscall_registry] agent.cancel rollback failed", exc_info=True
            )
        raise
    finally:
        if owns_session:
            try:
                db.close()
            except Exception:
                logger.debug(
                    "[syscall_registry] agent.cancel session close failed",
                    exc_info=True,
                )


def _handle_agent_undo(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.agent.undo — reverse a completed AgentRun's reversible effects (AGENT-HARDEN-3).

    Walks the run's successful ``EffectRecord``s newest-first and invokes each
    owning syscall's registered ``compensate`` hook. Effects whose syscall declares
    no compensator are reported as ``irreversible`` (surfaced, never silently
    skipped); compensator failures are reported as ``failed``. Every attempt is
    written to the append-only ``effect_reversals`` audit log.

    Payload keys:
        run_id (str) — required; AgentRun id whose effects to reverse.

    Context metadata keys (internal use):
        _db — caller-provided SQLAlchemy Session.
    """
    import uuid as _uuid

    from AINDY.db.models import AgentRun

    run_id = str(payload.get("run_id", "")).strip()
    if not run_id:
        raise ValueError("sys.v1.agent.undo requires 'run_id'")

    normalized_user_id = _resolve_tenant_user_id(context, {})
    if normalized_user_id is None:
        raise ValueError("sys.v1.agent.undo requires an authenticated tenant context")

    try:
        run_uuid = _uuid.UUID(run_id)
    except (ValueError, AttributeError, TypeError):
        raise ValueError(f"sys.v1.agent.undo: invalid run_id {run_id!r}")

    db, owns_session = _acquire_handler_db(context)
    try:
        # Tenant scope: the run must belong to the caller before we touch its effects.
        run = (
            db.query(AgentRun)
            .filter(AgentRun.id == run_uuid, AgentRun.user_id == normalized_user_id)
            .first()
        )
        if run is None:
            raise ValueError(f"sys.v1.agent.undo: no agent run {run_id!r}")

        from AINDY.core.effect_compensation import undo_run_effects

        return undo_run_effects(run_id, db=db, context=context, source_type="agent_run")
    finally:
        if owns_session:
            try:
                db.close()
            except Exception:
                logger.debug(
                    "[syscall_registry] agent.undo session close failed", exc_info=True
                )


def _handle_agent_simulate(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.agent.simulate — predicted-effect dry-run of an AgentRun (AGENT-HARDEN-4).

    Runs the run's plan in simulate mode: every tool call is shadowed (no real
    execution), producing a predicted result + a ``would_write`` intent. The report
    is persisted under ``run.result["simulation"]`` for the approval inbox WITHOUT
    changing the run's status — this is a preview, not an execution.

    A capability token is used so the preview reflects real grants: the run's own
    ``capability_token`` if present, otherwise a freshly minted preview token for
    the plan (so a pending-approval run can still be simulated).

    Payload keys:
        run_id (str) — required; AgentRun id to simulate.

    Context metadata keys (internal use):
        _db — caller-provided SQLAlchemy Session.
    """
    import uuid as _uuid

    from AINDY.db.models import AgentRun

    run_id = str(payload.get("run_id", "")).strip()
    if not run_id:
        raise ValueError("sys.v1.agent.simulate requires 'run_id'")

    normalized_user_id = _resolve_tenant_user_id(context, {})
    if normalized_user_id is None:
        raise ValueError("sys.v1.agent.simulate requires an authenticated tenant context")

    try:
        run_uuid = _uuid.UUID(run_id)
    except (ValueError, AttributeError, TypeError):
        raise ValueError(f"sys.v1.agent.simulate: invalid run_id {run_id!r}")

    db, owns_session = _acquire_handler_db(context)
    try:
        run = (
            db.query(AgentRun)
            .filter(AgentRun.id == run_uuid, AgentRun.user_id == normalized_user_id)
            .first()
        )
        if run is None:
            raise ValueError(f"sys.v1.agent.simulate: no agent run {run_id!r}")

        plan = run.plan or {}
        token = run.capability_token if isinstance(run.capability_token, dict) else None
        if token is None:
            # Mint a preview token so the simulation reflects the grants the run
            # would receive on approval (best-effort — None → tools show as gated).
            try:
                from AINDY.agents.capability_service import mint_token

                token = mint_token(
                    run_id=run_id,
                    user_id=str(normalized_user_id),
                    plan=plan,
                    db=db,
                    approval_mode="manual",
                )
            except Exception as exc:
                logger.debug(
                    "[syscall_registry] agent.simulate preview-token mint skipped: %s", exc
                )
                token = None

        # AGENT-HARDEN-4b — optional fake tool implementations (the simulated world).
        virtual_tools = payload.get("virtual_tools")
        if not isinstance(virtual_tools, dict):
            virtual_tools = None

        from AINDY.runtime.nodus_execution_service import simulate_agent_run

        return simulate_agent_run(
            run_id=run_id,
            plan=plan,
            user_id=str(normalized_user_id),
            db=db,
            execution_token=token,
            correlation_id=run.correlation_id,
            virtual_tools=virtual_tools,
        )
    finally:
        if owns_session:
            try:
                db.close()
            except Exception:
                logger.debug(
                    "[syscall_registry] agent.simulate session close failed", exc_info=True
                )


def _handle_execution_get(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.execution.get — status and resource metrics for an execution unit.

    Read-only introspection of a single ExecutionUnit owned by the calling
    tenant. Resolves the caller-supplied ``execution_id`` against the EU primary
    key, its soft ``source_id`` link (agent_run / flow_run id), or ``flow_run_id``
    — whichever a prior flow.run / nodus.execute / agent call returned.

    Payload keys:
        execution_id (str) — required; ExecutionUnit id, source run id, or flow_run_id.
    """
    import uuid as _uuid

    from sqlalchemy import or_

    from AINDY.db.models import ExecutionUnit

    execution_id = str(payload.get("execution_id", "")).strip()
    if not execution_id:
        raise ValueError("sys.v1.execution.get requires 'execution_id'")

    normalized_user_id = _resolve_tenant_user_id(context, {})
    if normalized_user_id is None:
        raise ValueError(
            "sys.v1.execution.get requires an authenticated tenant context"
        )

    db, owns_session = _acquire_handler_db(context)
    try:
        clauses = [
            ExecutionUnit.source_id == execution_id,
            ExecutionUnit.flow_run_id == execution_id,
        ]
        # ``id`` is a UUID column — only compare when the value is a valid UUID,
        # otherwise Postgres raises on the cast.
        try:
            clauses.insert(0, ExecutionUnit.id == _uuid.UUID(execution_id))
        except (ValueError, AttributeError, TypeError):
            pass

        row = (
            db.query(ExecutionUnit)
            .filter(ExecutionUnit.user_id == normalized_user_id)
            .filter(or_(*clauses))
            .order_by(ExecutionUnit.created_at.desc())
            .first()
        )
        if row is None:
            raise ValueError(
                f"sys.v1.execution.get: no execution unit found for "
                f"execution_id {execution_id!r}"
            )
        return {
            "execution_id": str(row.id),
            "type": row.type,
            "status": row.status,
            "syscall_count": int(row.syscall_count or 0),
            "wall_time_ms": int(row.wall_time_ms or 0),
            "memory_bytes": int(row.memory_bytes or 0),
            "priority": row.priority,
            "quota_group": row.quota_group,
            "source_type": row.source_type,
            "source_id": row.source_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        }
    finally:
        if owns_session:
            db.close()


def _handle_observability_support_metrics(payload: dict, context: SyscallContext) -> dict:
    """sys.v1.observability.support_metrics — tenant-scoped observability + execution rollup.

    INFINITY-RUNTIME-1 item 3. Returns an aggregate the app-side Infinity support
    layer consumes: per-tenant request metrics + a platform-health signal (Step 3)
    and agent-run / async-job / Infinity-loop-event distributions (Step 4), over an
    optional ``window_hours`` window (default 24, max 168). Read-only.

    Payload keys:
        window_hours (int, optional) — lookback window; clamped to [1, 168].
    """
    from AINDY.platform_layer.support_metrics_service import build_support_metrics

    normalized_user_id = _resolve_tenant_user_id(context, {})
    if normalized_user_id is None:
        raise ValueError(
            "sys.v1.observability.support_metrics requires an authenticated tenant context"
        )

    db, owns_session = _acquire_handler_db(context)
    try:
        return build_support_metrics(
            db,
            user_id=normalized_user_id,
            window_hours=payload.get("window_hours"),
        )
    finally:
        if owns_session:
            db.close()


# ── Registry ──────────────────────────────────────────────────────────────────

SYSCALL_REGISTRY: VersionedSyscallRegistry = VersionedSyscallRegistry()

# ── v1 built-in syscalls ──────────────────────────────────────────────────────

SYSCALL_REGISTRY["sys.v1.memory.read"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_memory_read,
    capability="memory.read",
    description="Recall memory nodes for the calling user.",
    input_schema={
        "properties": {
            "query": {"type": "string"},
            "tags": {"type": "list"},
            "limit": {"type": "int"},
            "node_type": {"type": "string"},
            "path": {"type": "string"},
        }
    },
    output_schema={
        "required": ["nodes", "count"],
        "properties": {"nodes": {"type": "list"}, "count": {"type": "int"}},
    },
)
SYSCALL_REGISTRY["sys.v1.memory.write"] = SyscallEntry(
    handler=_handle_memory_write,
    capability="memory.write",
    description="Persist a new memory node.",
    input_schema={
        "required": ["content"],
        "properties": {
            "content": {"type": "string"},
            "tags": {"type": "list"},
            "node_type": {"type": "string"},
            "path": {"type": "string"},
        },
    },
    output_schema={
        "required": ["node"],
        "properties": {"node": {"type": "dict"}, "path": {"type": "string"}},
    },
    # MEB-1 — memory.write is non-idempotent (a retried flow step would persist a
    # DUPLICATE node). Declaring EXACTLY_ONCE opts it into the syscall idempotency gate:
    # a retry with the same (name, payload, run scope) replays the cached node instead of
    # writing a second one. Only active when AINDY_SYSCALL_IDEMPOTENCY is enabled (default
    # off) and the run carries a gate-engaging scope. The handler's return dict is
    # JSON-safe (MemoryNodeDAO._node_to_dict stringifies ids/timestamps), so the gate can
    # cache it as JSONB for replay.
    execution_guarantee="EXACTLY_ONCE",
    compensate=_compensate_memory_write,  # DEC-109
)
SYSCALL_REGISTRY["sys.v1.memory.link"] = SyscallEntry(
    handler=_handle_memory_link,
    capability="memory.link",
    description="Link two memory nodes owned by the caller (tenant-scoped).",
    input_schema={
        "required": ["source_id", "target_id"],
        "properties": {
            "source_id": {"type": "string"},
            "target_id": {"type": "string"},
            "link_type": {"type": "string"},
            "weight": {"type": "float"},
        },
    },
    output_schema={"required": ["link"], "properties": {"link": {"type": "dict"}}},
    # IDEM-11 — non-idempotent: create_link inserts a row, so a retry builds a SECOND edge
    # between the same pair. Declaring EXACTLY_ONCE opts it into the at-most-once gate.
    execution_guarantee="EXACTLY_ONCE",
    # Experimental: the graph surface is still moving (traverse/expand are unstable too), so
    # this is deliberately NOT added to the SDK rename guard yet.
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.memory.delete"] = SyscallEntry(
    handler=_handle_memory_delete,
    capability="memory.delete",
    description="Hard-delete a memory node owned by the caller (tenant-scoped, idempotent).",
    input_schema={
        "required": ["node_id"],
        "properties": {"node_id": {"type": "string"}},
    },
    output_schema={
        "required": ["deleted"],
        "properties": {"deleted": {"type": "bool"}, "node_id": {"type": "string"}},
    },
)
SYSCALL_REGISTRY["sys.v1.memory.search"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_memory_search,
    capability="memory.read",
    description="Semantic search over user memory nodes.",
    input_schema={
        "required": ["query"],
        "properties": {
            "query": {"type": "string"},
            "limit": {"type": "int"},
            "path": {"type": "string"},
        },
    },
    output_schema={
        "required": ["nodes", "count"],
        "properties": {"nodes": {"type": "list"}, "count": {"type": "int"}},
    },
)
SYSCALL_REGISTRY["sys.v1.memory.similar"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_memory_similar,
    capability="memory.read",
    description="Nearest memory nodes by embedding similarity alone (no recall weighting).",
    input_schema={
        "required": ["query"],
        "properties": {
            "query": {"type": "string"},
            "limit": {"type": "int"},
            "node_type": {"type": "string"},
            "min_similarity": {"type": "float"},
        },
    },
    output_schema={
        "required": ["nodes", "count"],
        "properties": {"nodes": {"type": "list"}, "count": {"type": "int"}},
    },
    # Experimental (DEC-142): the name is not pinned in the SDK rename guard, like list/tree/trace.
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.memory.list"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_memory_list,
    capability="memory.read",
    description="List nodes at a MAS path prefix.",
    input_schema={
        "required": ["path"],
        "properties": {"path": {"type": "string"}, "limit": {"type": "int"}},
    },
    output_schema={
        "required": ["nodes", "count"],
        "properties": {"nodes": {"type": "list"}, "count": {"type": "int"}},
    },
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.memory.tree"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_memory_tree,
    capability="memory.read",
    description="Return a hierarchical tree of nodes under a path.",
    input_schema={
        "required": ["path"],
        "properties": {"path": {"type": "string"}, "limit": {"type": "int"}},
    },
    output_schema={
        "required": ["tree", "node_count"],
        "properties": {"tree": {"type": "dict"}, "node_count": {"type": "int"}},
    },
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.memory.trace"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_memory_trace,
    capability="memory.read",
    description="Follow the causal chain from a node at a path.",
    input_schema={
        "required": ["path"],
        "properties": {"path": {"type": "string"}, "depth": {"type": "int"}},
    },
    output_schema={
        "required": ["chain", "depth"],
        "properties": {"chain": {"type": "list"}, "depth": {"type": "int"}},
    },
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.flow.run"] = SyscallEntry(
    handler=_handle_flow_run,
    capability="flow.run",
    description="Execute a registered flow by name.",
    input_schema={
        "required": ["flow_name"],
        "properties": {
            "flow_name": {"type": "string"},
            "initial_state": {"type": "dict"},
        },
    },
    # IDEM-11 — non-idempotent: PersistentFlowRunner.start() creates a NEW FlowRun on every
    # call, so a retried step runs the flow twice. Return is {"flow_result": ...}; if that
    # nests non-JSON-safe values the dispatcher warns and replay yields None (never fatal).
    execution_guarantee="EXACTLY_ONCE",
)
SYSCALL_REGISTRY["sys.v1.event.emit"] = SyscallEntry(
    handler=_handle_event_emit,
    capability="event.emit",
    description="Emit a SystemEvent on the A.I.N.D.Y. event bus.",
    input_schema={
        "required": ["event_type"],
        "properties": {
            "event_type": {"type": "string"},
            "payload": {"type": "dict"},
        },
    },
    # IDEM-11 — non-idempotent: emit_system_event() writes a SystemEvent row, so a retry
    # produces a DUPLICATE event. Duplicated events are not cosmetic here — INFINITY-RUNTIME-1
    # closes its loop on event counts, so double-emission corrupts the signal it feeds.
    execution_guarantee="EXACTLY_ONCE",
)

# ── v2 syscalls ───────────────────────────────────────────────────────────────
# v2 extends v1 capabilities without removing or changing existing fields.

SYSCALL_REGISTRY["sys.v2.memory.read"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_memory_read_v2,
    capability="memory.read",
    description="Enhanced memory recall with structured field filters (v2).",
    input_schema={
        "properties": {
            "query": {"type": "string"},
            "tags": {"type": "list"},
            "limit": {"type": "int"},
            "node_type": {"type": "string"},
            "path": {"type": "string"},
            "filters": {"type": "dict"},   # v2 extension — optional
        }
    },
    output_schema={
        "required": ["nodes", "count"],
        "properties": {
            "nodes": {"type": "list"},
            "count": {"type": "int"},
            "version": {"type": "string"},
        },
    },
    stable=False,
)

# ── v1 execution entry-point syscalls ─────────────────────────────────────────
# These mirror the top-level execution entry points so ALL code paths — both
# internal and external — route through the syscall layer.

SYSCALL_REGISTRY["sys.v1.flow.execute_intent"] = SyscallEntry(
    handler=_handle_flow_execute_intent,
    capability="flow.execute",
    description="Top-level intent execution with learned strategy selection.",
    input_schema={
        "required": ["intent_data"],
        "properties": {
            "intent_data": {"type": "dict"},
        },
    },
    output_schema={
        "required": ["intent_result"],
        "properties": {"intent_result": {"type": "dict"}},
    },
    # IDEM-11 — non-idempotent: _execute_intent_direct() selects a strategy and starts a flow,
    # so a retry executes the intent a second time.
    execution_guarantee="EXACTLY_ONCE",
)
SYSCALL_REGISTRY["sys.v1.nodus.execute"] = SyscallEntry(
    handler=_handle_nodus_execute,
    capability="nodus.execute",
    description="Execute a Nodus script via flow-backed orchestration.",
    input_schema={
        "required": ["script"],
        "properties": {
            "script": {"type": "string"},
            "input_payload": {"type": "dict"},
            "error_policy": {"type": "string"},
            "workflow_type": {"type": "string"},
            "trace_id": {"type": "string"},
            "node_max_retries": {"type": "int"},
        },
    },
    output_schema={
        "required": ["nodus_result"],
        "properties": {"nodus_result": {"type": "dict"}},
    },
    # IDEM-11 — non-idempotent, and the widest blast radius of the six: a retry re-executes
    # arbitrary guest script source, repeating every effect that script performed.
    execution_guarantee="EXACTLY_ONCE",
)
SYSCALL_REGISTRY["sys.v1.job.submit"] = SyscallEntry(
    handler=_handle_job_submit,
    capability="job.submit",
    description="Submit a named async job to the automation pipeline.",
    input_schema={
        "required": ["task_name"],
        "properties": {
            "task_name": {"type": "string"},
            "payload": {"type": "dict"},
            "source": {"type": "string"},
            "max_attempts": {"type": "int"},
        },
    },
    output_schema={
        "required": ["log_id"],
        "properties": {
            "log_id": {"type": "string"},
            "task_name": {"type": "string"},
            "source": {"type": "string"},
        },
    },
    # IDEM-11 — non-idempotent: submit_async_job() writes an AutomationLog and enqueues work,
    # so a retry runs the job twice. Return is {"log_id": str, ...} — verified JSON-safe
    # (submit_async_job is annotated -> str), so replay returns the original log id.
    execution_guarantee="EXACTLY_ONCE",
)
SYSCALL_REGISTRY["sys.v1.agent.execute"] = SyscallEntry(
    handler=_handle_agent_execute,
    capability="agent.execute",
    description="Execute an approved AgentRun via the deterministic runtime.",
    input_schema={
        "required": ["run_id"],
        "properties": {"run_id": {"type": "string"}},
    },
    output_schema={
        "required": ["run_result"],
        "properties": {"run_result": {"type": "dict"}},
    },
)
SYSCALL_REGISTRY["sys.v1.agent.count_runs"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_agent_count_runs,
    capability="agent.read",
    description="Count AgentRun rows for a user, optionally filtered by status.",
    input_schema={
        "properties": {
            "user_id": {"type": "string"},
            "status": {"type": "list"},
        },
    },
    output_schema={
        "required": ["count"],
        "properties": {"count": {"type": "int"}},
    },
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.agent.list_recent_runs"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_agent_list_recent_runs,
    capability="agent.read",
    description="List recent AgentRun rows for a user as plain dicts.",
    input_schema={
        "properties": {
            "user_id": {"type": "string"},
            "limit": {"type": "int"},
        },
    },
    output_schema={
        "required": ["runs"],
        "properties": {"runs": {"type": "list"}},
    },
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.agent.ensure_initial_run"] = SyscallEntry(
    handler=_handle_agent_ensure_initial_run,
    capability="agent.write",
    description="Find or create the initial signup AgentRun sentinel for a user.",
    input_schema={
        "properties": {
            "user_id": {"type": "string"},
        },
    },
    output_schema={
        "required": ["run_id", "created"],
        "properties": {
            "run_id": {"type": "string"},
            "created": {"type": "bool"},
        },
    },
    stable=False,
)
SYSCALL_REGISTRY["sys.v1.agent.cancel"] = SyscallEntry(
    handler=_handle_agent_cancel,
    capability="agent.cancel",
    description="Cooperatively cancel a non-terminal AgentRun to a terminal 'cancelled' state.",
    input_schema={
        "required": ["run_id"],
        "properties": {
            "run_id": {"type": "string"},
            "reason": {"type": "string"},
        },
    },
    output_schema={
        "required": ["cancelled", "status"],
        "properties": {
            "cancelled": {"type": "bool"},
            "status": {"type": "string"},
            "previous_status": {"type": "string"},
            "run_id": {"type": "string"},
        },
    },
)
SYSCALL_REGISTRY["sys.v1.agent.undo"] = SyscallEntry(
    handler=_handle_agent_undo,
    capability="agent.undo",
    description="Reverse a completed AgentRun's reversible effects via registered compensators; surface irreversible ones.",
    input_schema={
        "required": ["run_id"],
        "properties": {"run_id": {"type": "string"}},
    },
    output_schema={
        "required": ["reversed", "irreversible", "failed"],
        "properties": {
            "reversed": {"type": "list"},
            "already_reversed": {"type": "list"},
            "irreversible": {"type": "list"},
            "failed": {"type": "list"},
            "run_id": {"type": "string"},
        },
    },
    # IDEM-11 — declared EXACTLY_ONCE as defence-in-depth for a same-payload retry.
    # IDEM-12 (CLOSED 2026-09-16): undo_run_effects is itself re-entrant — an effect with a
    # `reversed` audit row is skipped and reported `already_reversed`, so a deliberate
    # second undo (or one with the gate off) never re-invokes a compensator. The gate
    # keys on the request; the engine keys on the effect. Both hold.
    execution_guarantee="EXACTLY_ONCE",
)
SYSCALL_REGISTRY["sys.v1.agent.simulate"] = SyscallEntry(
    handler=_handle_agent_simulate,
    capability="agent.simulate",
    description="Predicted-effect dry-run of an AgentRun (tools shadowed, zero side effects); persists the report for the approval inbox.",
    input_schema={
        "required": ["run_id"],
        "properties": {
            "run_id": {"type": "string"},
            "virtual_tools": {"type": "dict"},
        },
    },
    output_schema={
        "required": ["simulated"],
        "properties": {
            "simulated": {"type": "bool"},
            "steps": {"type": "list"},
            "simulated_effects": {"type": "list"},
        },
    },
)
SYSCALL_REGISTRY["sys.v1.execution.get"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_execution_get,
    capability="execution.read",
    description="Return status and resource metrics for an execution unit.",
    input_schema={
        "required": ["execution_id"],
        "properties": {"execution_id": {"type": "string"}},
    },
    output_schema={
        "required": ["status"],
        "properties": {
            "status": {"type": "string"},
            "syscall_count": {"type": "int"},
            "wall_time_ms": {"type": "int"},
        },
    },
)


SYSCALL_REGISTRY["sys.v1.observability.support_metrics"] = SyscallEntry(
    read_only=True,  # DEC-128
    handler=_handle_observability_support_metrics,
    capability="execution.read",
    description=(
        "Tenant-scoped observability + execution support-metrics rollup "
        "(request metrics, platform health, agent/async execution behavior, "
        "Infinity loop-event counts) for the app-side Infinity support layer."
    ),
    input_schema={
        "properties": {"window_hours": {"type": "int"}},
    },
    output_schema={
        "required": ["observability", "execution", "infinity_events"],
        "properties": {
            "generated_at": {"type": "string"},
            "window_hours": {"type": "int"},
            "observability": {"type": "object"},
            "execution": {"type": "object"},
            "infinity_events": {"type": "object"},
        },
    },
)


#: The only two values ``execution_guarantee`` may take. Mirrors ``RetryPolicy``'s contract.
_VALID_EXECUTION_GUARANTEES: frozenset[str] = frozenset({"AT_LEAST_ONCE", "EXACTLY_ONCE", "AT_MOST_ONCE"})

#: DEC-089 — the guarantees that engage the effect gate. `AT_MOST_ONCE` is gated like `EXACTLY_ONCE`
#: and differs in two ways: it NEVER degrades (always the strict lock; refuse rather than run a
#: second time) and an `unknown` outcome is a legitimate end for it, not a shortfall.
GATED_GUARANTEES: frozenset[str] = frozenset({"EXACTLY_ONCE", "AT_MOST_ONCE"})
AT_MOST_ONCE = "AT_MOST_ONCE"


def register_syscall(
    name: str,
    handler: Callable[[dict, SyscallContext], dict],
    capability: str,
    description: str = "",
    input_schema: dict | None = None,
    output_schema: dict | None = None,
    stable: bool = True,
    deprecated: bool = False,
    deprecated_since: str | None = None,
    replacement: str | None = None,
    compensate: Callable[[dict, SyscallContext], dict | None] | None = None,
    execution_guarantee: str = "AT_LEAST_ONCE",
    read_only: bool = False,
) -> None:
    """Register a syscall at runtime.

    Safe to call multiple times with the same handler (no-op re-registration).
    Raises ValueError if called with a different handler for an already-registered
    name — each syscall has exactly one registration point by design.
    Not thread-safe for concurrent writes (startup-only use case).

    Args:
        name:             Fully-qualified name (must start with ``"sys."``).
        handler:          Callable(payload, context) → dict.
        capability:       Required capability string.

            **FR-53 (c) — callers that grant by NAME reach only a matching capability.**
            ``dispatch_syscall`` without ``capability=`` — the Nodus ``sys()`` seam, extension
            workers, but not the MCP server, which grants what a syscall declares (DEC-112) —
            grants exactly ``_infer_dispatch_capability(name)``:
            ``<domain>.read`` for a ``get_/list_/read_…`` verb, ``<domain>.write`` for
            ``create_/update_/write_…``, else the bare action (``sys.v1.work.context`` →
            ``work.context``). A syscall registered under any other capability (e.g.
            ``masterplan.read`` for ``sys.v1.work.context``) is refused on those surfaces with
            ``requires capability …``. That is deliberate least-privilege, not a bug: name the
            syscall so the inferred capability is the one it declares, or reach it through a
            caller that grants explicitly.
        description:      Human-readable description.
        input_schema:     Optional input validation schema.
        output_schema:    Optional output validation schema.
        stable:           False marks the syscall as experimental.
        deprecated:       True causes the dispatcher to emit a warning.
        deprecated_since: Version string when deprecation was introduced.
        replacement:      Full name of the replacement syscall.
        execution_guarantee: ``"AT_LEAST_ONCE"`` (default) or ``"EXACTLY_ONCE"``.

            **IDEM-11 — this parameter did not exist until 2026-08-15.** ``SyscallEntry``
            has always accepted it, but ``register_syscall`` never forwarded it, so every
            syscall registered through this function — i.e. **every app/plugin syscall** —
            silently got ``AT_LEAST_ONCE`` with no way to opt in. The idempotency gate was
            therefore unreachable for plugin-registered syscalls by construction, not by
            configuration.

            Declare ``"EXACTLY_ONCE"`` when a retry with the same payload would produce a
            *second* effect (a duplicate row, a second email, a second job). Leave the
            default when the call is a read, or when repeating it converges on the same
            state (delete-by-id, a CAS to a terminal status, find-or-create).

            **The handler's return value must be JSON-serializable** — the gate caches it
            in a JSONB column for replay. A non-serializable return is not fatal (the
            dispatcher warns and caches nothing), but replay then yields ``None``.

            Declaring this is inert unless the gate is engaged: ``AINDY_SYSCALL_IDEMPOTENCY``
            must be on, or the run must be a durable continuation.
        read_only:        **DEC-128.** ``True`` when the syscall only reads: it creates,
            changes and deletes nothing a user would call their data. Default ``False``, so an
            undeclared syscall counts as a write. The MCP server refuses to start with a write
            in its tool list unless ``AINDY_MCP_SERVER_ALLOW_WRITES`` is set, so a read-only
            tool you expose over MCP must say so here.

    Raises:
        ValueError: If name does not start with ``"sys."``, is already registered
            with a different handler, or ``execution_guarantee`` is not one of the two
            accepted values.
    """
    if not name.startswith("sys."):
        raise ValueError(
            f"Syscall name must start with 'sys.', got: {name!r}"
        )
    _guarantee = str(execution_guarantee or "").upper()
    if _guarantee not in _VALID_EXECUTION_GUARANTEES:
        # Fail loud rather than silently downgrading: a typo'd "EXACTLY ONCE" that quietly
        # became AT_LEAST_ONCE would be indistinguishable from never having declared it.
        raise ValueError(
            f"register_syscall({name!r}): execution_guarantee must be one of "
            f"{sorted(_VALID_EXECUTION_GUARANTEES)}, got {execution_guarantee!r}"
        )
    SYSCALL_REGISTRY[name] = SyscallEntry(
        execution_guarantee=_guarantee,
        handler=handler,
        capability=capability,
        description=description,
        input_schema=input_schema,
        output_schema=output_schema,
        stable=stable,
        deprecated=deprecated,
        deprecated_since=deprecated_since,
        replacement=replacement,
        compensate=compensate,
        read_only=read_only,
    )
    logger.debug(
        "[syscall_registry] registered '%s' (capability=%s, deprecated=%s)",
        name, capability, deprecated,
    )


def get_registered_syscalls() -> list[str]:
    """Return the names of all currently registered syscalls."""
    try:
        return sorted(SYSCALL_REGISTRY.keys())
    except Exception:
        return []


# Minimum number of syscalls expected after a complete boot (all static built-ins).
# Any count below this floor means Phase 8 did not finish, or a registration was lost.
# Add 1 per new static entry added to this file.  Do not lower this value EXCEPT in the
# PR that deliberately removes an entry, citing its DEC-NNN (DEC-022 removed
# `sys.v1.agent.list_recent_durations`, 24 → 23) — a lowered floor with no removal
# beside it is the lost-registration case this constant exists to catch.
# 23 → 24: `sys.v1.memory.similar` (DEC-142).
SYSCALL_REGISTRY_MIN_COUNT: int = 24


