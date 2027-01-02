### Changed — an MCP server reachable from the network needs callers to authenticate (DEC-159, #1224)

- **Check before upgrading if you run `aindy-runtime mcp-server --transport sse` or `http`.** On any `--host` other
  than loopback it now refuses to start unless `AINDY_MCP_SERVER_MULTI_TENANT=true`, or `AINDY_MCP_OAUTH=on` over HTTP.
  In multi-tenant mode each call sends `X-Platform-Key` or `Authorization: Bearer`.
- **SSE now binds `127.0.0.1` by default**, as HTTP already did. It bound `0.0.0.0`. To keep serving the network, pass
  `--host 0.0.0.0` with multi-tenant mode on.
- Why: with `AINDY_MCP_SERVER_USER_ID` alone, every call acts as that one user and the caller is asked for nothing. That
  suits one operator on one machine, not a network port. The HTTP `Host` check does not identify a caller.
- Unchanged: stdio, loopback binds, multi-tenant mode and OAuth.
