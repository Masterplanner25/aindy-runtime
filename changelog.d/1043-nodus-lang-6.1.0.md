### Changed — nodus-lang 6.1.0, a security release (#1043)

- **nodus-lang 6.0.2 → 6.1.0.** Upstream security fix: setting `allow_subprocess`, `allow_network` or `allow_env` on a VM *after* it was built changed the flag but left the real builtins (`subprocess_run`, the `http_*` builtins, `env_get`) installed. That reached `nodus serve` (since 5.10.0) and a workflow resume that runs on a derived child VM under a confined `NodusRuntime`.
- **No known AINDY path is exposed.** The runtime passes all three flags to `NodusRuntime` at construction (`nodus_runtime_kwargs`), never assigns them afterwards, does not run `nodus serve`, and calls no nodus workflow resume. Upgrade anyway; it is defence in depth for the guest sandbox. If you run `nodus serve` yourself for code you didn't write, read nodus's 6.1.0 notes.
- Pinned at all four sites: `pyproject.toml`, `AINDY/requirements.txt`, and both `Install MCP extra` steps in `runtime-ci.yml`. nodus-mcp stays 0.1.6.
