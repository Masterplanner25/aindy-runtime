### Fixed — a failed Nodus run reported a null error (#1065)

- `POST /platform/nodus/flow` (`run_result.error`), `POST /platform/nodus/run` (`error`, also shown by the CLI) and the scheduled-job log now carry the reason a run failed. The flow runner reports it under `data.error`, and all three read the top level of the result, so they returned `FAILED` with no explanation.
