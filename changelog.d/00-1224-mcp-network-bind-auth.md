### Changed — an MCP server reachable from the network needs callers to authenticate, and SSE checks `Host` (DEC-159, DEC-160, #1224)

- **Check before upgrading if you run `aindy-runtime mcp-server --transport sse` or `http`.** On any `--host` other
  than loopback it now refuses to start unless `AINDY_MCP_SERVER_MULTI_TENANT=true`, or `AINDY_MCP_OAUTH=on` over HTTP.
  In multi-tenant mode each call sends `X-Platform-Key` or `Authorization: Bearer`.
- **SSE now binds `127.0.0.1` by default**, as HTTP already did. It bound `0.0.0.0`. To keep serving the network, pass
  `--host 0.0.0.0` with multi-tenant mode on.
- **SSE now checks `Host` and `Origin`**, as HTTP does. On loopback it accepts loopback names only. If a local proxy
  forwards a public name to it, list that name in `AINDY_MCP_SERVER_ALLOWED_HOSTS`.
- Why: with `AINDY_MCP_SERVER_USER_ID` alone, every call acts as that one user and the caller is asked for nothing. That
  suits one operator on one machine, not a network port. The HTTP `Host` check does not identify a caller. A loopback
  bind keeps out other machines but not a web page open on the same one, which is what SSE's new check is for.
- Unchanged: stdio, OAuth, and local clients that connect to a loopback name.
