### Changed — nodus-lang 6.7.0 → 6.8.0 (#1220)

- **6.8.0 is an upstream security release (GHSA-jcm2-32jj-vqcq, high); the runtime is not exposed in its shipped configuration.** A confined program could write into nodus's own run state or bytecode cache, and the forged content later ran outside the sandbox. A guest here may write only to its per-execution scratch directory, and any other root a run declares is dropped. An app that runs untrusted code through its own `NodusRuntime` or `nodus serve` should upgrade promptly.
- **Run state is now refused to a guest by nodus as well**, including a SQLite store moved by `NODUS_WORKFLOW_STORE_PATH`, which 6.7.0 did not protect. Both bounds are tested through the real worker.
- From 6.7.1: a program no longer fails because its bytecode cache could not be written.
- `nodus.services.api` is removed upstream. The runtime never used it; an app that imports it must move to `nodus.services.server`.
