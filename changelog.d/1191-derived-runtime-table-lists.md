### Added — the runtime's table lists are derived and public (ALEMBIC-TABLE-LIST-1, #1191)

- `AINDY.db.model_registry.runtime_owned_table_names()` returns every runtime-owned table (39 today),
  including the `create_all`-managed `memory_nodes` and `memory_links`.
  `runtime_alembic_table_names()` returns the 37 that runtime Alembic tracks.
- The runtime's `alembic/env.py` derives `_RUNTIME_TABLES` from the second instead of a hand copy.
  The copy lacked five tables the runtime's own migrations created (`effect_reversals`,
  `mcp_oauth_clients`, `mcp_oauth_grants`, `nodus_workflows`, `user_provider_keys`), so runtime
  autogenerate never saw a change to them. It also still listed `nodus_trace_events`, dropped in `0009`.
- An app's Alembic can now import `runtime_owned_table_names()` instead of copying the list.
  The import is what keeps the two from drifting again.
