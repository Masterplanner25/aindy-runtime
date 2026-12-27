### Fixed — a Nodus run's write and event counts include its `sys()` calls (NODUS-RESULT-COUNTERS-1, #1193)

- `memory_writes_count` and `events_emitted` on a Nodus execution record (`POST /platform/nodus/run`,
  scheduled-job outcomes, the `nodus.execute.completed` event, the CLI) counted only writes from the
  guest's `remember()` and events on the Nodus VM's own bus. A script that wrote and emitted through
  `sys(...)`, the usual way, reported 0 and 0.
- Completed `sys()` memory writes and event emits are now counted too. A refused, `partial` or
  `unknown` call is not. Nothing is written or emitted differently: only the reported counts change.
