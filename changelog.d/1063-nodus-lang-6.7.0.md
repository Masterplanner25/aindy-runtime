### Changed — nodus-lang 6.4.0 → 6.7.0 (#1063)

- **Guest workflows no longer lose steps and report success.** When a coroutine spawned by a workflow step failed, the later steps never ran and the run still read `success`. nodus 6.6.0 carries on with the remaining steps; a step that waits on the failed coroutine fails unless it catches the error. Workflows may now run steps that were silently skipped before.
- **6.7.0 is an upstream security release (GHSA-v7q6-mggc-hf2m, medium); no exposure was found in the runtime.** It affects `nodus serve` and hosts running `NodusRuntime` on several threads. The runtime runs each guest in a worker subprocess, one request at a time. An app that embeds nodus itself on several threads should upgrade promptly.
- `nodus check` no longer rejects a variable that starts as `nil` or changes between `int` and `float`.
