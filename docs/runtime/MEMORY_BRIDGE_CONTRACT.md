---
title: "Memory Bridge Contract"
last_verified: "2026-12-25"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Memory Bridge Contract

This document defines the runtime-owned memory HTTP API (`AINDY/routes/memory_router.py`) and
its security boundary. Persistence and DAO: `AINDY/memory/memory_persistence.py`,
`AINDY/db/dao/memory_node_dao.py`. Architecture: `MEMORY_BRIDGE.md`.

> **Verified against source 2026-12-25.**
> - **Every path is under `/apps/memory`, not `/memory`.** `memory_router` is in `APP_ROUTERS`,
>   which mount under `/apps` (`routing.py`); it is still runtime-owned
>   (`ROUTE_OWNERSHIP_INVENTORY.md`: candidate). Corrected throughout.
> - **Sections 1–7 are gone.** They described the legacy `/bridge/*` API. The app retired its
>   bridge domain (aindy-apps-monolith #185, "moving its real work to apps/memory"), and the
>   `AINDY/memoryevents/` / `memorytraces/` directories they mentioned no longer exist. Read the
>   old text in git history if you need it. The memory tables they named are still runtime-owned
>   (`memory_nodes`, `memory_links`, in `memory_persistence.py`).
> - **§11 (metrics) and §12 (traces) moved to the app** on 2026-06-06 and are no longer served
>   here; kept below, marked, as a pointer.
> - Measured against `AINDY/route_inventory.json`: all 22 served `/apps/memory` routes are
>   documented below.
> - The recall score has an `impact_bonus` term the endpoints' own `formula` field omits
>   (`MEMORY-FORMULA-DRIFT-1`).

**Policy carried over from the retired sections:** no mutation endpoint without JWT; mutation
failures return JSON errors per `docs/governance/ERROR_HANDLING_POLICY.md`; a change to the
permission model updates `docs/governance/INVARIANTS.md` and needs human approval; the
uniqueness and FK constraints on `memory_links` are not removed without approval.

---

## 8. Memory Router — Phase 2 Endpoints (`/apps/memory/*`)

Added in Memory Bridge Phase 2 (2026-03-18). Authentication: JWT Bearer (`Depends(get_current_user)`). Defined in `AINDY/routes/memory_router.py`. DAO: `AINDY/db/dao/memory_node_dao.py`.

### `POST /apps/memory/nodes` (status 201)
- Auth: JWT required.
- Request body: `CreateNodeRequest`
  - `content: str` (required)
  - `source: Optional[str]`
  - `tags: Optional[List[str]]` (default `[]`)
  - `node_type: Optional[Literal["decision", "outcome", "insight", "relationship"]]` (default `None`)
  - `extra: Optional[dict]` (default `{}`)
- Behavior: dispatches `sys.v1.memory.write` (ROUTE-EFFECT-BYPASS-1, DEC-142: no memory route bypasses the dispatcher), so the write gets capability, tenant, quota and EXACTLY_ONCE effect-ledger handling. The node is persisted with `embedding_status` and embedding is generated asynchronously. Returns node dict.
- Response: node dict with `id`, `content`, `tags`, `node_type`, `source`, `user_id`, `extra`, `created_at`, `updated_at`.

### `GET /apps/memory/nodes/{node_id}`
- Auth: JWT required.
- Path param: `node_id` (UUID string).
- Response: node dict or 404.

### `GET /apps/memory/nodes/{node_id}/links`
- Auth: JWT required.
- Query params: `direction` (`in` | `out` | `both`, default `both`).
- Response: `{"nodes": [...]}` — neighbors of the given node.
- Error: 404 if node not found; 422 if direction invalid.

### `GET /apps/memory/nodes`
- Auth: JWT required.
- Query params: `tags` (comma-separated string), `mode` (`AND` | `OR`, default `AND`), `limit` (default 50).
- Response: `{"nodes": [...]}` — tag-filtered flat list (unranked).

### `POST /apps/memory/links` (status 201)
- Auth: JWT required.
- Request body: `CreateLinkRequest`
  - `source_id: str` (required)
  - `target_id: str` (required)
  - `link_type: Optional[str]` (default `"related"`)
- Response: link dict or 422 on validation failure.

### `POST /apps/memory/nodes/search`
- Auth: JWT required.
- Request body: `SimilaritySearchRequest`
  - `query: str` (required)
  - `limit: Optional[int]` (default 5)
  - `node_type: Optional[Literal[...]]`
  - `min_similarity: Optional[float]` (default 0.0)
- Behavior: generates query embedding via `generate_query_embedding(body.query)`, calls `MemoryNodeDAO.find_similar()` using pgvector `<=>` cosine distance. Filters NULL embeddings, user_id, node_type.
- Response: `{"query": str, "results": [...], "count": int}`. Each result includes `similarity` and `distance` fields.

### `POST /apps/memory/recall`
- Auth: JWT required.
- Request body: `RecallRequest`
  - `query: Optional[str]`
  - `tags: Optional[List[str]]`
  - `limit: Optional[int]` (default 5)
  - `node_type: Optional[Literal[...]]`
- Validation: at least one of `query` or `tags` must be provided; returns 400 otherwise.
- Behavior: routes recall through `MemoryOrchestrator.get_context()` which delegates to `MemoryNodeDAO.recall()`. Combines semantic path (via `find_similar()`) and tag path (via `get_by_tags()`), deduplicates, scores by resonance formula, and enforces token budgets.
- Response: `{"query", "tags", "results", "count", "scoring_version": "v2", "formula": {...}}`.
- Each result includes: `resonance_score`, `semantic_score`, `graph_score`, `recency_score`, `success_rate`, `usage_frequency`, `adaptive_weight`, `tag_score`, `impact_score`, `impact_bonus`.

### Resonance Scoring Formula (v2)
```
resonance = (semantic * 0.40)
          + (graph * 0.15)
          + (recency * 0.15)
          + (success_rate * 0.20)
          + (usage_frequency * 0.10)
          + impact_bonus             # min(1, impact_score / 5) * 0.15 — not in the
                                     # response's `formula` field (MEMORY-FORMULA-DRIFT-1)

resonance = min(1.0, resonance * adaptive_weight)
resonance = min(1.0, resonance + (tag_match * 0.1))

recency   = exp(-age_days / 30.0)   # half-life: 30 days
tag_match = |node_tags ∩ query_tags| / |query_tags|
```

## 9. Memory Router — v3 Endpoints (`/apps/memory/*`)

Added in Memory Bridge v3 (2026-03-18). Authentication: JWT Bearer (`Depends(get_current_user)`).

### `PUT /apps/memory/nodes/{node_id}`
- Auth: JWT required.
- Request body: `UpdateNodeRequest`
  - `content: Optional[str]`
  - `tags: Optional[List[str]]`
  - `node_type: Optional[Literal["decision","outcome","insight","relationship"]]`
  - `source: Optional[str]`
- Behavior: updates a memory node and records previous values in `memory_node_history` when changes occur.
- Response: node dict.

### `GET /apps/memory/nodes/{node_id}/history`
- Auth: JWT required.
- Query params: `limit` (int, default 20)
- Response: `{ "node_id": str, "history": [...], "count": int }`

### `GET /apps/memory/nodes/{node_id}/traverse`
- Auth: JWT required.
- Query params: `max_depth` (default 3, capped at 5), `link_type` (optional), `min_strength` (default 0.0)
- Response: traversal dict with `chain`, `nodes_visited`, `narrative`

### `POST /apps/memory/nodes/expand`
- Auth: JWT required.
- Request body: `ExpandRequest`
  - `node_ids: List[str]` (max 10)
  - `include_linked: bool` (default True)
  - `include_similar: bool` (default True)
  - `limit_per_node: int` (default 3)
- Response: `{ original_node_ids, expanded_nodes, expansion_count, expansion_map }`

### `POST /apps/memory/recall/v3`
- Auth: JWT required.
- Request body: `RecallV3Request`
  - `query: Optional[str]`
  - `tags: Optional[List[str]]`
  - `limit: Optional[int]`
  - `node_type: Optional[Literal[...]]`
  - `expand_results: Optional[bool]`
- Behavior: when `expand_results=true`, returns results plus expanded context.
- Response includes the same `scoring_version` and `formula` metadata as `/apps/memory/recall`.

### `POST /apps/memory/nodes/{node_id}/feedback`
- Auth: JWT required.
- Request body: `FeedbackRequest`
  - `outcome: "success" | "failure" | "neutral"`
  - `context: Optional[str]` (freeform note)
- Behavior: records feedback on the node, increments usage, adjusts adaptive weight.
- Response: outcome summary with counts, adaptive weight, success rate.
- Errors: 404 if node not found; 422 on invalid outcome.

### `GET /apps/memory/nodes/{node_id}/performance`
- Auth: JWT required.
- Response: performance metrics for the node (success/failure counts, usage, success rate, adaptive weight, graph connectivity).
- Errors: 404 if node not found.

### `POST /apps/memory/suggest`
- Auth: JWT required.
- Request body: `SuggestRequest`
  - `query: Optional[str]`
  - `tags: Optional[List[str]]`
  - `context: Optional[str]`
  - `limit: Optional[int]` (default 3)
- Behavior: returns suggestions based on high-performing past memories.
- Errors: 400 if neither `query` nor `tags` provided.

## 10. Memory Router — v5 Phase 3 Endpoints (`/apps/memory/*`)

Added in Memory Bridge v5 Phase 3 (2026-03-19). Authentication: JWT Bearer (`Depends(get_current_user)`).

### `POST /apps/memory/federated/recall`
- Auth: JWT required.
- Request body: `FederatedRecallRequest`
  - `query: Optional[str]`
  - `tags: Optional[List[str]]`
  - `agent_namespaces: Optional[List[str]]`
  - `limit: Optional[int]` (default 5)
- Validation: at least one of `query` or `tags` required; 400 otherwise.
- Response: merged, ranked results across requested agents, plus per-agent grouping.

### `GET /apps/memory/agents`
- Auth: JWT required.
- Response: list of active agents with per-user memory stats (total/shared/private).

### `GET /apps/memory/agents/{namespace}/recall`
- Auth: JWT required.
- Query params: `query` (optional), `limit` (default 5).
- Response: shared memories for the specified agent namespace.

### `POST /apps/memory/nodes/{node_id}/share`
- Auth: JWT required.
- Behavior: flips `is_shared=True` (one-way). Once shared, node is visible to all agents.
- Response: `{ node_id, is_shared, source_agent, message }`.

## 11. Metrics endpoints — moved to the app (2026-06-06)

> **Not served by the runtime.** `memory_metrics_router` was extracted to `aindy-apps-monolith`
> (`apps/memory/routes/memory_metrics_router.py`). The list below is the pre-extraction shape.

Added in Memory Bridge v5 Phase 4 (2026-03-21). Authentication: JWT Bearer (`Depends(get_current_user)`).

### `GET /apps/memory/metrics`
- Auth: JWT required.
- Response: summary impact metrics `{avg_impact_score, positive_impact_rate, zero_impact_rate, negative_impact_rate, total_runs}`.

### `GET /apps/memory/metrics/detail`
- Auth: JWT required.
- Response: list of recent runs with `impact_score`, `memory_count`, `avg_similarity`, `task_type`, `created_at`.

### `GET /apps/memory/metrics/dashboard`
- Auth: JWT required.
- Response: `{summary, recent_runs, insights}` for lightweight dashboard rendering.

## 12. Trace endpoints — moved to the app (2026-06-06)

> **Not served by the runtime.** `memory_trace_router` was extracted to `aindy-apps-monolith`
> (`apps/memory/routes/memory_trace_router.py`). The list below is the pre-extraction shape.

Added in Memory Bridge v5 Phase 5 (2026-03-21). Authentication: JWT Bearer (`Depends(get_current_user)`).

### `POST /apps/memory/traces`
- Auth: JWT required.
- Request body: `{title?, description?, source?, extra?}`
- Response: trace metadata with `id`.

### `POST /apps/memory/traces/{trace_id}/append`
- Auth: JWT required.
- Request body: `{node_id, position?}`
- Response: appended trace node record.

### `GET /apps/memory/traces`
- Auth: JWT required.
- Response: `{traces: [...], count}`.

### `GET /apps/memory/traces/{trace_id}`
- Auth: JWT required.
- Response: trace metadata.

### `GET /apps/memory/traces/{trace_id}/nodes`
- Auth: JWT required.
- Query params: `limit` (default 200), `include_nodes` (default false)
- Response: `{trace_id, nodes, count}` with ordered nodes.

## 13. Memory Router - Execution (`/apps/memory/*`)

Added in Memory Bridge v5 Phase 6 (2026-03-21). Authentication: JWT Bearer (`Depends(get_current_user)`).

### `POST /apps/memory/execute`
- Auth: JWT required.
- Request body: `ExecutionLoopRequest {workflow, input, session_tags?, recall_before?, remember_after?, auto_feedback?}`
- Execution path: canonical flow/orchestrator-backed execution path
- Response: standardized execution envelope
  - `status`
  - `result`
  - `events`
  - `next_action`
  - `trace_id`

### `POST /apps/memory/execute/complete`
- Status: deprecated compatibility path
- Not part of the current canonical execution contract

### `POST /apps/memory/nodus/execute`
- Auth: JWT required.
- Request body: `NodusTaskRequest {task_name, task_code, session_tags?, context?, allowed_operations?, execution_id?, capability_token?}`
- Security model:
  - source validation blocks import, eval/exec, subprocess/system access, file access, and network primitives
  - only the allowed operations may run (DEC-162). The worker refuses any other memory function, and holds
    `sys("sys.v1.memory.*")` to the same list: a read needs a read operation in it, anything else a write operation.
    A script this one starts is held to it too. *Corrected 2027-01-02:* this said the others are not registered; they
    are registered, and refused when called
  - default operation set is read-only memory access
  - write-capable operations (`remember`, `record_outcome`, `share`) require a scoped capability token plus execution ID
- Response includes:
  - `status`
  - `result`
  - `allowed_operations`
  - `required_capabilities`
  - `restricted_operations`

### Endpoint Model Map (Phase 2 additions)
| Endpoint | Request Model | Response |
|---|---|---|
| `POST /apps/memory/nodes` | `CreateNodeRequest` (`routes/memory_router.py`) | node dict |
| `GET /apps/memory/nodes/{id}` | none | node dict or 404 |
| `GET /apps/memory/nodes/{id}/links` | none | `{"nodes": [...]}` |
| `GET /apps/memory/nodes` | query params | `{"nodes": [...]}` |
| `POST /apps/memory/links` | `CreateLinkRequest` | link dict |
| `POST /apps/memory/nodes/search` | `SimilaritySearchRequest` | `{"query", "results", "count"}` |
| `POST /apps/memory/recall` | `RecallRequest` | `{"query", "tags", "results", "count", "scoring_version", "formula"}` |
| `POST /apps/memory/nodes/{node_id}/feedback` | `FeedbackRequest` | outcome + counts + weight |
| `GET /apps/memory/nodes/{node_id}/performance` | None | performance metrics |
| `POST /apps/memory/suggest` | `SuggestRequest` | suggestions list |
