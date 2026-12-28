### Fixed — an event emitted during a request no longer commits or rolls back the handler's work (DEC-158, #1202)

- `emit_system_event` given the request's own session during the handler committed the handler's
  pending writes mid-request (a later failure could not undo them), and on a failed emit rolled
  the session back, discarding them. It now rides the handler's transaction, and never commits or
  rolls back the request session itself.
- Events that record a fact already final outside the request are written in their own
  transaction and **survive a failed request**: `external.call.*` and its `error.external_call`
  companion (the call left the process), the
  `auth.*` events (their changes commit before the event) and `platform.secret_key.rotated`. A
  request that fails after an outbound provider call keeps its `external.call.*` record, so
  `external.call.failed` and `error.external_call` counts no longer disagree.
