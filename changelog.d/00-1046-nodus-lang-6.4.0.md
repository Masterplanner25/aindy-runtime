### Changed — nodus-lang 6.4.0, a security release (#1046)

- **Read before upgrading: upgrade promptly.** nodus-lang 6.1.0 → 6.4.0. Upstream 6.2.0 and 6.3.0 are security releases: GHSA-6qxw-vwfr-mxqv, GHSA-q4rf-c4xg-8hf5 (critical) and GHSA-23q4-82vg-4x2v. Every earlier runtime release carries an affected nodus-lang. 6.4.0 adds follow-up fixes.
- **Not additive upstream, for code that uses nodus directly:** an import that resolves outside the project root now fails. Code run through nodus's `nodus_execute` tool runs with only its caller's authority. `syscall(...)` with a `nil` or list payload now returns an error (pass `{}`). If your app embeds nodus itself, read nodus's 6.2.0–6.4.0 notes. AINDY's own guest paths were re-tested on 6.4.0.
- Pinned at all four sites: `pyproject.toml`, `AINDY/requirements.txt`, and both `Install MCP extra` steps in `runtime-ci.yml`. nodus-mcp stays 0.1.6.
