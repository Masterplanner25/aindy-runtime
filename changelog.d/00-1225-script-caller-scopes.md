### Changed — a Nodus script started with an API key is held to the key's scopes (DEC-161, #1225)

- **Check your API keys before upgrading if they run Nodus scripts.** A key needs a scope for what its scripts do, as
  well as `flow.execute`: `memory.read` or `memory.write` for memory, `event.emit` for events, `execution.read` for
  execution reads. Anything no scope names, such as `job.submit`, `agent.*` or an app's own syscall, needs
  `platform.admin`. The same applies to scripts started through an MCP sign-in.
- A refused `sys(...)` call returns an error envelope with `failure_class: permission`. A refused memory function ends
  the script with an error that names the missing scope.
- Why: the scopes were checked at the route and did not reach the worker process where the script makes its calls.
- `AINDY_SCRIPT_CALLER_LIMIT=0` turns the check off while you update keys.
- Unchanged: scripts run from a signed-in session, and workflows an app starts itself.
