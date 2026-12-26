---
title: "App and Agent Registration"
api_version: "1.0"
last_verified: "2026-12-25"
status: current
owner: "platform-team"
---

# App and Agent Registration

> **Verified against source 2026-12-25.** The app half held. The agent half predated FR-12
> (2026-08-15): the system roster moved to `SYSTEM_AGENT_SPECS` in `AINDY/db/models/agent.py`,
> system namespaces are reserved, there is a restore endpoint and an in-process
> `register_agent`, and users can own agents. Corrected below.

Two distinct registration models exist in the runtime. **Apps** are router/flow-connected
services. **Agents** are namespaced, memory-connected entities. They are orthogonal — an app
is not an agent, and an agent does not require an app.

The runtime's only concern is registration. How you surface an agent (CLI, web UI, API
consumer, app tab) is your decision, made outside the runtime.

---

## Apps

An app connects to the runtime by registering routers and flows at bootstrap time. Once
registered, the app appears in the **Execution Console → Connected Apps** panel and its
execution pipeline metrics are tracked per-prefix.

### Required call

In your app's bootstrap module (the file loaded by `aindy_plugins.json`), call:

```python
from AINDY.platform_layer.registry import publish_bootstrap_registration

publish_bootstrap_registration("your-app-name")
```

Call this **after** registering routers and flows. Without it, the app runs normally but
does not appear in the Connected Apps panel — silent absence is the footgun.

### Optional additions

```python
from AINDY.platform_layer.registry import (
    publish_bootstrap_registration,
    publish_core_domains,
    register_health_check,
)

publish_bootstrap_registration("your-app-name", dependencies=["other-app"])
publish_core_domains(["social", "search"])          # domains your app owns
register_health_check("your-app-name", my_check_fn) # fn returns {"status": "ok"} or {"status": "degraded"}
```

`publish_core_domains` controls the **Domain Health** panel in the Execution Console.
`register_health_check` adds a health check callable the platform can invoke.

### Verification

After restart, `GET /platform/observability/system` returns `connected_apps` with your
app's entry. The Execution Console shows it under Connected Apps.

---

## Agents

An agent is a named entity with a stable **memory namespace** — a string identifier that
tags every memory node the agent writes. Agents appear in the **Agent Registry** screen,
where their memory stats and recall capability are surfaced.

### System agents (auto-seeded)

The roster is `SYSTEM_AGENT_SPECS` in `AINDY/db/models/agent.py`, the one declaration both the
boot seed and the reserved-namespace guard read. Boot (`startup._bootstrap_system_agents`, phase
5.6) **seeds and repairs** these rows by namespace: `name`, `agent_type` and `description` are
restored from the spec. `is_active` is **not** repaired, because deactivating one is a
deliberate operator action (see below). Their namespaces are **reserved**: nobody can register
them.

| Name     | Namespace  | Purpose                                      |
|----------|------------|----------------------------------------------|
| ARM      | `arm`      | Adaptive Reasoning Module — planning agent   |
| Genesis  | `genesis`  | World-building and initialization            |
| Nodus    | `nodus`    | Script execution and flow orchestration      |
| SYLVA    | `sylva`    | Synthesis and language variant               |
| Platform | `platform` | Runtime platform operations                  |
| Runtime  | `runtime`  | Core execution environment                   |
| Memory   | `memory`   | Memory ingestion and retrieval               |

### Registering a custom agent

Two ways, both idempotent on `memory_namespace`:

- **From an app bootstrap, in process:** `AINDY.platform_layer.registry.register_agent(name,
  memory_namespace, *, agent_type="custom", description=None, owner_user_id=None, metadata=None,
  overwrite=False)`. A reserved namespace raises `ValueError`.
- **Over HTTP, admin only:** the endpoint below. A reserved namespace answers **409**.
  Re-posting an existing namespace updates `name`, `agent_type` and `description` **and
  reactivates it** (`is_active=true`), without creating a duplicate.

```http
POST /platform/admin/agents/register
Authorization: Bearer <admin-jwt>
Content-Type: application/json

{
  "name": "LeadGen",
  "memory_namespace": "leadgen",
  "agent_type": "custom",
  "description": "Lead generation and qualification agent."
}
```

Response:

```json
{
  "id": "...",
  "name": "LeadGen",
  "memory_namespace": "leadgen",
  "agent_type": "custom",
  "description": "Lead generation and qualification agent.",
  "is_active": true,
  "owner_user_id": null,
  "created_at": "2026-06-14T...",
  "created": true
}
```

`created: false` means the namespace already existed and was updated.

### Listing registered agents

```http
GET /platform/admin/agents
Authorization: Bearer <admin-jwt>
```

Returns `{ "agents": [...] }`.

### Deactivating an agent

```http
DELETE /platform/admin/agents/{namespace}
Authorization: Bearer <admin-jwt>
```

Soft-delete only. The agent row is marked `is_active=false`; all memory nodes tagged with
that namespace are preserved. The agent disappears from agent listings, memory routing and the
Agent Registry screen. The response carries `deactivated: true`, and for a system agent a
`warning`: a restart does **not** re-enable it.

### Restoring an agent

```http
POST /platform/admin/agents/{namespace}/restore
Authorization: Bearer <admin-jwt>
```

Sets `is_active=true`; for a system agent it also restores the identity fields from the spec.
No restart needed.

### User-owned agents (FR-12)

A signed-in user can own agents, separately from the admin roster: `GET /platform/agents`,
`POST /platform/agents`, `PATCH` / `DELETE /platform/agents/{slug}`, and
`POST /platform/agents/{slug}/restore` (`routes/platform/agents_router.py`). Every read is scoped
to the caller; admin listings show `owner_user_id`.

### Memory namespace convention

The namespace is a lowercase slug (`leadgen`, `arm`, `my-agent`). All memory nodes
written by the agent should set `source_agent` to this value so the registry's recall and
federated search panels can query them by namespace.

---

## Key distinction

| | Apps | Agents |
|---|---|---|
| Registered via | `publish_bootstrap_registration()` in bootstrap module | `registry.register_agent()` in a bootstrap, `POST /platform/admin/agents/register`, or a user's `POST /platform/agents` |
| Visible in | Execution Console → Connected Apps | Agent Registry |
| Primary identifier | App name string | Memory namespace |
| Runtime concern | Router/flow registration, execution pipeline tracking | Memory namespace, agent type, active state |
| Interface layer | Your choice — not the runtime's concern | Your choice — not the runtime's concern |

---

## Footgun checklist

- **App not appearing in Connected Apps?** Check that `publish_bootstrap_registration` is
  called in the bootstrap module *and* that the bootstrap module is listed in
  `aindy_plugins.json`.
- **Agent not appearing in Agent Registry?** Register it (`registry.register_agent()` or
  `POST /platform/admin/agents/register`), or restore it if it was deactivated
  (`POST /platform/admin/agents/{namespace}/restore`). Only platform components belong in
  `SYSTEM_AGENT_SPECS`; editing it is a change under `AINDY/db/models/` and costs a schema-contract
  bump (`AGENT-ROSTER-VOCAB-1`).
- **409 on register?** The namespace is reserved for a system agent.
- **Domain Health showing nothing?** Call `publish_core_domains(["your-domain"])` in the
  bootstrap module.
- **Health check not running?** Register via `register_health_check("app-name", fn)` where
  `fn` returns `{"status": "ok"}` or `{"status": "degraded", "reason": "..."}`.
