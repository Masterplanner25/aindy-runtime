### Changed — nodus-lang 6.0.2 (#1026)

- **A guest workflow that raises is now recorded `failed` in the worker's workflow store, not left `running`** (nodus #1043). On 6.0.0 and 6.0.1 every raising workflow, including each one refused for a `worker:` with no dispatcher, left a `running` record under `NODUS_RUN_STATE_ROOT` with no error, and `nodus workflow cleanup` never cleared it. The runtime reads guest results from the worker's reply, not those statuses, so nothing behaved differently; the records only accumulated. Records already left `running` are not changed by the upgrade.
- **Library functions that take a callback run compiled when another module calls them** (nodus #1050): measured 10x faster on a loop with a callback.
- Not a security release. `nodus fmt` fixes in 6.0.2 (#1048, #1052: it deleted `@exactly_once` / `@retry` annotations and workflow parameters) do not reach the runtime, which never runs `fmt`. If you format your own `.nd` files with it, read nodus's 6.0.2 notes: a file it already rewrote must be repaired by hand.
- Pinned at all four sites: `pyproject.toml`, `AINDY/requirements.txt`, and both `Install MCP extra` steps in `runtime-ci.yml`.
