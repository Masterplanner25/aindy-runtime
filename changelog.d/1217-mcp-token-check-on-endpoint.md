### Changed — the MCP OAuth token check is attached to the endpoint, not to a path (#1217)

With `AINDY_MCP_OAUTH` on, the bearer-token check ran in a middleware that compared the request path with the
configured one, separately from the router. It now wraps the MCP endpoint's own route, so every request the router
sends there needs a token. The server refuses to start if it can't find exactly one such route. Clients see no
difference: same `401`, same `WWW-Authenticate`, and the OAuth routes stay open.
