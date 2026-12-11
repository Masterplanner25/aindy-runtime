### Fixed — a registered flow-graph workflow reported success when a step failed (#1064)

- **Read before upgrading:** runs that were recorded as successful may now be recorded as `failed`. nodus reports a failed step only in what `run_workflow`/`run_goal` returns, and the runtime discarded it, so a `flow-graph` workflow whose step threw read `success` with no error in every release through 2.44.0. The run now fails and its error names the step (DEC-149).
- **If you pass `error_policy="retry"`,** a failed workflow now really retries, from its first step, so steps that had succeeded run again. The default policy does not retry.
- To let a step fail without failing the run, declare it `with { allow_failure: true }`. `script` workflows are unchanged: one that calls `run_workflow` itself must check `result["failed"]`. A run parked before the upgrade keeps the old behaviour.
