# Changelog

## Unreleased

## 2.50.0 — 2027-01-02

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.50.0.md`.

1. **Schema step: Alembic `0023`** (contract `2027-01-02`). Three nullable columns. Run `aindy-runtime bootstrap-schema
   --reconcile`, or `alembic upgrade head`, before starting this version.
2. **API keys that run Nodus scripts** need a scope for what the scripts do, not only `flow.execute` (#1225).
3. **An MCP server on a network bind** needs callers to authenticate, and SSE binds loopback by default (#1224).
4. **nodus-lang 6.9.0 is a security release** (#1228). Upgrade promptly if you run scripts you did not write.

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

### Changed — a Nodus script started with an API key is held to the key's scopes (DEC-161, #1225)

- **Check your API keys before upgrading if they run Nodus scripts.** A key needs a scope for what its scripts do, as
  well as `flow.execute`: `memory.read` or `memory.write` for memory, `event.emit` for events, `execution.read` for
  execution reads. Anything no scope names, such as `job.submit`, `agent.*` or an app's own syscall, needs
  `platform.admin`. The same applies to scripts started through an MCP sign-in.
- A refused `sys(...)` call returns an error envelope with `failure_class: permission`. A refused memory function ends
  the script with an error that names the missing scope.
- Why: the scopes were checked at the route and did not reach the worker process where the script makes its calls.
- `AINDY_SCRIPT_CALLER_LIMIT=0` turns the check off while you update keys.
- Unchanged: scripts run from a signed-in session, and workflows an app starts itself.

### Added — a run, job or schedule keeps the scopes it was created with (DEC-161, #1226)

- **Migration: Alembic `0023`** adds a nullable `caller_limit` JSON column to `flow_runs`, `job_logs` and
  `nodus_scheduled_jobs`. Schema contract `2027-01-02`. Run `alembic upgrade head` before starting this version.
- A script that waits and resumes, runs on a schedule, or runs in a background job is held to the scopes of the key that
  created it (#1225). It runs under exactly what its record says, whoever wakes it.
- **Existing runs, jobs and schedules are not limited:** they have no recorded scopes. Recreate a schedule to give it
  its key's scopes.

### Changed — `allowed_operations` is enforced while a script runs, and a simulation only reads (DEC-162, #1227)

- `POST /memory/nodus/execute` holds the script to its `allowed_operations` in the worker. The default is reads only,
  and that now covers `sys("sys.v1.memory.write")` and any script it starts. To write, declare a write operation with a
  capability token, as `remember` already needed. It was a search of the script's text for function names.
- In a simulated agent run, `sys()` runs only syscalls declared `read_only`, and the memory write functions are refused.
  Only tools were simulated. Compiled agent plans use tools alone, so existing simulations are unchanged.

### Changed — nodus-lang 6.8.0 → 6.9.0 (#1228)

- **An upstream security release (GHSA-wrxh-g24r-p8xc, high). Upgrade promptly if you run Nodus scripts you did not
  write.** Four limits on a confined program could be passed by another path.
- An import is resolved inside the calling program's import root, whatever `filename` a script passes to the
  `nodus_execute`, `nodus_check` and `nodus_dis` tools.
- The limits on commands and hosts are stricter too. They apply where subprocess or network access is granted; the
  runtime grants a script neither.


## 2.49.2 — 2027-01-02

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.49.2.md`.
**Upgrade promptly if more than one user can sign in to your stack.** A security patch; a later advisory will carry the
details. No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged).

### Changed — nodus-lang 6.7.0 → 6.8.0 (#1220)

- **6.8.0 is an upstream security release (GHSA-jcm2-32jj-vqcq, high); the runtime is not exposed in its shipped configuration.** A confined program could write into nodus's own run state or bytecode cache, and the forged content later ran outside the sandbox. A guest here may write only to its per-execution scratch directory, and any other root a run declares is dropped. An app that runs untrusted code through its own `NodusRuntime` or `nodus serve` should upgrade promptly.
- **Run state is now refused to a guest by nodus as well**, including a SQLite store moved by `NODUS_WORKFLOW_STORE_PATH`, which 6.7.0 did not protect. Both bounds are tested through the real worker.
- From 6.7.1: a program no longer fails because its bytecode cache could not be written.
- `nodus.services.api` is removed upstream. The runtime never used it; an app that imports it must move to `nodus.services.server`.

### Fixed — memory feedback and child links check the node's owner (#1221)

- Recording an outcome on a memory node, and linking the children named when a node is saved, now apply the owner rule the other memory writes already used. A node the caller doesn't own is skipped.
- `MemoryFeedbackEngine.record_usage` requires `user_id`. Code that calls it directly must pass the user, or `None` for trusted code with no user.


## 2.49.1 — 2026-12-29

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.49.1.md`.
A security patch. No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). If you run the MCP server over
HTTP, upgrade and restart it as well as the API; stop it if you cannot upgrade straight away.

### Changed — dependency batch 2026-12-28, with four Starlette security fixes (#1207–#1215, #1216)

**Upgrade promptly if any HTTP surface of the runtime is reachable from outside.** `starlette` 1.10.0 → 1.11.2 fixes
four advisories published upstream on 2026-12-18 and 12-19:

- GHSA-g2cf-gvmv-xqv6 / CVE-2026-155725 (high): denial of service through a client-chosen multipart charset.
- GHSA-r9ph-x68w-rx5r / CVE-2026-155940 (medium): the router accepted a trailing newline in a request path.
- GHSA-c375-xmjr-3hg8 / CVE-2026-156195 (medium): regex backtracking on routes with several parameters in one segment.
  No route the runtime defines has that shape; an app's might.
- GHSA-x93w-7jmp-whwp / CVE-2026-152758 (low): `StaticFiles` served NTFS alternate data streams on Windows.

OSV returned none of them for 1.10.0 on 2026-12-28, so a green `pip-audit` on an earlier release does not mean it is
unaffected. The runtime pins Starlette exactly: an existing release keeps 1.10.0 until it is upgraded.

Behaviour that changes with it: multipart form text is always decoded as UTF-8 (latin-1 fallback), and a path ending in
`%0A` is a 404.

Also bumped, no security fix found in their notes: `idna` 3.22, `jiter` 0.21.0, `tqdm` 4.70.2,
`prometheus-fastapi-instrumentator` 8.1.1; `vite` 8.4.6 and `@vitejs/plugin-react` 6.4.0 (platform UI build); `cc` 1.16.0
and `uuid` 1.30.0 (native crate).

### Changed — the MCP OAuth token check is attached to the endpoint, not to a path (#1217)

With `AINDY_MCP_OAUTH` on, the bearer-token check ran in a middleware that compared the request path with the
configured one, separately from the router. It now wraps the MCP endpoint's own route, so every request the router
sends there needs a token. The server refuses to start if it can't find exactly one such route. Clients see no
difference: same `401`, same `WWW-Authenticate`, and the OAuth routes stay open.

## 2.49.0 — 2026-12-27

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.49.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No dependency changes in the Python package;
no ui-kit or aindy-sdk release.

- **Events emitted during a request follow its transaction** (DEC-158). An event about the request's own work now lands
  with it and rolls back with a failure. It no longer commits the handler's pending writes mid-request, or rolls them
  back when the event fails. Facts that already happened survive a failed request: outbound calls
  (`external.call.*` with `error.external_call`), the `auth.*` events and key rotation.
- **Plugin signing can be switched on.** New `AINDY_TRUSTED_SIGNING_KEYS`. Configure keys **before** setting
  `AINDY_REQUIRE_SIGNED_PLUGINS` on a production-safe profile.
- **The provenance summary** in the health payloads has a new `unverified_count`; `derived_count` now means
  `runtime-derived` only.

### Added — plugin signing can be switched on: an operator trust source (SIGNING-TRUST-SOURCE-1, #1201)

- **New `AINDY_TRUSTED_SIGNING_KEYS`:** base64 raw Ed25519 public keys, separated by commas or
  whitespace. A declared plugin-bundle signature now verifies against these. Before, only an
  in-process registration could add a key, and nothing outside the tests made one. Keys are logged
  at boot by fingerprint (`sha256:<hex>`); a malformed entry is rejected and logged, never trusted.
- **Signature enforcement** (`AINDY_REQUIRE_SIGNED_PLUGINS`, still default off) uses the process's
  active deployment profile, and applies on the deployment contract's production-safe profiles:
  `distributed-api`, `distributed-worker` and `hostile-third-party`. **If you set
  `AINDY_REQUIRE_SIGNED_PLUGINS` on one of these profiles, configure `AINDY_TRUSTED_SIGNING_KEYS`
  first:** an unsigned or untrusted external third-party plugin artifact is refused.
- Startup warns when enforcement is on and no trusted key is configured.

### Fixed — an event emitted during a request no longer commits or rolls back the handler's work (DEC-158, #1202)

- `emit_system_event` given the request's own session during the handler committed the handler's
  pending writes mid-request (a later failure could not undo them), and on a failed emit rolled
  the session back, discarding them. It now rides the handler's transaction, and never commits or
  rolls back the request session itself.
- Events that record a fact already final outside the request are written in their own
  transaction and **survive a failed request**: `external.call.*` and its `error.external_call`
  companion (the call left the process), the
  `auth.*` events (their changes commit before the event) and `platform.secret_key.rotated`. A
  request that fails after an outbound provider call keeps its `external.call.*` record, so
  `external.call.failed` and `error.external_call` counts no longer disagree.

### Changed — the extension provenance summary separates unverified entries (#1203)

- The `extension_provenance` summary in the health payloads counted every entry that was not
  `declared-and-verified` as `derived_count`, including the two classes whose integrity was never
  checked. `derived_count` now means `runtime-derived` only. A new `unverified_count` covers
  `legacy-restore-unverified` and `declared-no-local-bytes`, and `by_verification` gives the count
  per class.
- An `external-third-party` Python extension that declares provenance with no local source bytes
  is refused, because there is nothing to verify the declaration against. No current registration
  path reaches this; first-party extensions keep `declared-no-local-bytes`.

## 2.48.0 — 2026-12-27

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.48.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No dependency changes in the Python package;
no ui-kit or aindy-sdk release.

- **`/ready` can now fail with `syscall_registry`** (DEC-156) when domain syscall registration did not finish. A
  healthy boot is unaffected.
- **New opt-in `AINDY_QUOTA_FAIL_CLOSED`** (default off): with `REDIS_URL` set, a quota-Redis outage refuses
  admission with HTTP 503 and fails `/ready` with `quota_backend`, instead of falling back to per-process counting.
- **The runtime's table lists are public** (`AINDY.db.model_registry.runtime_owned_table_names()`); an app's Alembic
  can import them instead of copying them.

### Added — the runtime's table lists are derived and public (ALEMBIC-TABLE-LIST-1, #1191)

- `AINDY.db.model_registry.runtime_owned_table_names()` returns every runtime-owned table (39 today),
  including the `create_all`-managed `memory_nodes` and `memory_links`.
  `runtime_alembic_table_names()` returns the 37 that runtime Alembic tracks.
- The runtime's `alembic/env.py` derives `_RUNTIME_TABLES` from the second instead of a hand copy.
  The copy lacked five tables the runtime's own migrations created (`effect_reversals`,
  `mcp_oauth_clients`, `mcp_oauth_grants`, `nodus_workflows`, `user_provider_keys`), so runtime
  autogenerate never saw a change to them. It also still listed `nodus_trace_events`, dropped in `0009`.
- An app's Alembic can now import `runtime_owned_table_names()` instead of copying the list.
  The import is what keeps the two from drifting again.

### Fixed — the scheduled-job listing reports each job's next run (SCHEDULE-NEXT-RUN-1, #1192)

- `GET /platform/nodus/schedule` returned `next_run_at: None` for every job, including one that
  fires every minute. Only the create response computed it. The listing now computes it per job
  from the stored cron, the same way. A stored cron that no longer parses reads `None`, and the
  rest of the list is unaffected.

### Fixed — a Nodus run's write and event counts include its `sys()` calls (NODUS-RESULT-COUNTERS-1, #1193)

- `memory_writes_count` and `events_emitted` on a Nodus execution record (`POST /platform/nodus/run`,
  scheduled-job outcomes, the `nodus.execute.completed` event, the CLI) counted only writes from the
  guest's `remember()` and events on the Nodus VM's own bus. A script that wrote and emitted through
  `sys(...)`, the usual way, reported 0 and 0.
- Completed `sys()` memory writes and event emits are now counted too. A refused, `partial` or
  `unknown` call is not. Nothing is written or emitted differently: only the reported counts change.

### Fixed — `SyscallResponseStatus` names every envelope status (SYSCALL-STATUS-ENUM-1, #1195)

- `AINDY.kernel.condition_codes.SyscallResponseStatus` named only `success` and `error`, but a syscall
  envelope's `status` can also be `partial` (EFFECT-PARTIAL-1) or `unknown` (EFFECT-OUTCOME-UNKNOWN-1).
  It now has `PARTIAL` and `UNKNOWN`, and `kernel/syscall_outcome.py` builds `ENVELOPE_STATUSES` from the
  enum, so there is one vocabulary. Values were only added, so nothing that compares against the old
  two changes. Still treat any status you do not recognise as not-success.

### Fixed — a deployment profile requires what its contract declares (HOSTILE-PROFILE-REQUIRES-1, #1196)

- `redis_required()`, `worker_required()`, `event_bus_required()` and `queue_backend_required()`
  checked only for `distributed-api`. `hostile-third-party`, which declares all four as required,
  got no startup worker-presence check, Redis was not critical on `/ready`, and the
  deployment-contract `requires` block reported all four false. They now read the active profile's
  `required_dependencies`.
- `single-instance` and `distributed-api` behave exactly as before. `hostile-third-party` cannot
  be satisfied yet (no strong-sandbox launcher, SANDBOX-LAUNCHER-1), so no running deployment
  changes.

### Added — `/ready` checks the syscall registry; an opt-in fail-closed quota mode (DEC-156, #1197)

- **`/ready` fails with `syscall_registry`** when fewer syscalls are registered than
  `SYSCALL_REGISTRY_MIN_COUNT`, so domain registration did not finish. It used to answer 200, and only
  `/health/deep` showed the gap. A healthy boot is unaffected.
- **New, opt-in: `AINDY_QUOTA_FAIL_CLOSED`** (default off). With it on and `REDIS_URL` set, an
  unreachable quota Redis refuses admission (`QUOTA_BACKEND_UNAVAILABLE`, **HTTP 503**, not the
  limit's 429), and `/ready` fails with `quota_backend`. Off, an outage still falls back to
  per-process counting, which lets a tenant exceed `AINDY_QUOTA_MAX_CONCURRENT` across processes.
- Two new `ReadinessBlockerCode` values: `syscall_registry` and `quota_backend`.

## 2.47.0 — 2026-12-27

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.47.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No dependency changes in the Python package;
no ui-kit or aindy-sdk release.

- **A provider with no API key is no longer called (DEC-155).** If a provider in your chain has no key, it is now
  refused locally instead of answering 401, and the chain moves to the next provider at once. Nothing changes for a
  provider whose key is set.
- **The `ENV=dev` startup API-key step is removed.** If any server ever ran with `ENV=dev`, check for a platform key
  named `dev-key` and revoke it if you do not use it.

### Changed — five modules the app already imports are now public import targets (DEC-152, #1106)

- `AINDY.agents.runtime_api`, `AINDY.platform_layer.connector_service`, `AINDY.platform_layer.email_channel`,
  `AINDY.platform_layer.provider_keys` and `AINDY.platform_layer.llm_client` move into
  `PUBLIC_API_CONTRACT.md`'s public list; the four `platform_layer` ones join `platform_layer.__all__`. They were
  built for the app to call, but the contract never listed them, so a change to them was never announced as an
  API change. From now on it is.
- The 19 other runtime modules the app imports outside the contract are listed transitional (12 from `apps/`, 7
  from the app's tooling). Measured 2026-12-25 against the app on 2.46.0; nothing yet checks app → runtime imports
  (`API-CONTRACT-UNENFORCED-1`).

### Removed — the undocumented `ENV=dev` startup API-key step (#1187)

- When `ENV` was exactly `dev` and `AINDY_API_KEY` was set, startup created a platform API key
  from `AINDY_API_KEY`. The step was undocumented and untested, and it duplicated the documented
  paths. It is gone; no other `ENV` value ever ran it.
- To get an admin, use `AINDY_BOOTSTRAP_ADMIN_EMAIL` or `aindy-runtime auth promote-admin <email>`.
  To get a key, use `POST /platform/keys`. Nothing is deleted from your database: if a server ran
  with `ENV=dev`, a key named `dev-key` may exist, so revoke it if you do not use it.
- A new census test pins every place that can grant admin: the bootstrap email, the
  `promote-admin` CLI and the admin promote route (`tests/unit/test_admin_grant_sites.py`).

### Fixed — a provider with no API key configured is no longer called (DEC-155, #1188)

- With no key set (`OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `AZURE_OPENAI_API_KEY` with its endpoint,
  or `ANTHROPIC_API_KEY`), the client used a placeholder key and sent the request anyway, request
  body included, and got a 401. On a server without `OPENAI_API_KEY`, every memory write's
  embedding request went to the provider three times before the circuit breaker opened. Now the
  call is refused locally with `LLMProviderNotConfiguredError` and nothing is sent.
- The refusal is not retried, does not open the circuit, and reserves no budget. The embedding
  sweep stops on it. Nodes stay pending and are embedded once a key is configured. Where it is
  recorded, it is `external.call.rejected` (operational), not `external.call.failed`.
- No change when a key is set, or for per-user provider keys (FR-59).

## 2.46.0 — 2026-12-25

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.46.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No dependency changes in the Python package;
no ui-kit or aindy-sdk release.

- **A default changes (DEC-150): memory expansion returns similar nodes.** `POST /memory/nodes/expand` and recall
  with `expand_results: true` now fill `similar`; they were empty before. Set `AINDY_MEMORY_EXPAND_SIMILAR=false` to
  keep the old answers.
- **A refused call is no longer an audit event (FR-72, DEC-151).** A call the circuit breaker refuses is
  `external.call.rejected` (operational), not `external.call.failed` + `error.external_call`. An alert counting those
  for a provider outage now sees only real failures. The embedding sweep stops at the first refusal, and a no-credits
  `429` is not retried.
- The runtime's `/platform` UI now type-checks in CI and uses ui-kit 2.1.2.

### Changed — memory expansion returns similar nodes by default (DEC-150, #1098)

- **Read before upgrading:** `AINDY_MEMORY_EXPAND_SIMILAR` now defaults **on**. `POST /memory/nodes/expand` and recall with `expand_results: true` return semantically similar nodes at or above `AINDY_MEMORY_EXPAND_MIN_SIMILARITY` (default 0.75, on the `1 - cosine_distance / 2` scale, where an unrelated node scores 0.5). Before this release their `similar` lists were empty: in every release before 2.33.0 because the code never worked (MEM-EXPAND-DEAD-1), and from 2.33.0 because the switch was off (DEC-122).
- Each expanded node adds one vector query (1 + n in all). To keep the old answers, set `AINDY_MEMORY_EXPAND_SIMILAR=false`; only `0`, `false`, `no` and `off` turn it off.
- The 0.75 floor has not been measured on a production embedding model. If similar nodes look unrelated, raise the floor.

### Fixed — an open provider circuit no longer turns an outage into permanent audit rows (#1100)

- **Operators: read before upgrading.** A call the circuit breaker refuses is now recorded as `external.call.rejected`
  (operational class), not `external.call.failed` + `error.external_call` (audit, never pruned). A dashboard or alert
  that counts `external.call.failed` or `error.*` to see a provider outage now sees only the real failures, the
  breaker's probes; count `external.call.rejected` for refusals.
- The embedding sweep tried all 25 pending nodes every minute while the circuit was open. It now stops at the first
  refusal. On the app's server, with the OpenAI account out of credits, the old behaviour wrote ~3,000 audit rows an
  hour (FR-72, DEC-151).
- A `429` whose code is `insufficient_quota` (no credits) is no longer retried by the OpenAI and DeepSeek clients or
  the embedding service. Retrying it was why the breaker's probe reported "circuit open" instead of the real `429`.
- Rows written before this release stay. Operational rows are pruned only when `AINDY_SYSEVENT_RETENTION=prune`.

### Fixed — the platform UI now type-checks, and `Platform UI Build` checks it (PLATFORM-TYPECHECK-1, #1097)

- `Platform UI Build` ran only `vite build`, which strips types without checking them, so a green check never meant the UI type-checked. `tsc --noEmit` reported 11 errors. It now runs `npm run typecheck` before the build, at 0 errors.
- 10 of the errors came from `@aindy/ui-kit` 2.1.1, which published `useAuth(): never` and `useSystem(): never`. `never` accepts any property access, so a misspelt field compiled. `platform/` now uses ui-kit 2.1.2, which types both hooks. The last error was the `.css` import, which now has `src/vite-env.d.ts`.
- The `.jsx` components are still unchecked (`checkJs: false`, `strict: false`). The UI reaches containers only with a release.
- Platform UI: es-toolkit 1.50.0 → 1.54.0 (via recharts, #1099). 1.53.1 hardened `es-toolkit/compat` against prototype pollution and code injection; recharts uses only `compat/omit` of the affected functions, on its own props, so the UI was not exposed.


## 2.45.1 — 2026-12-22

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.45.1.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). Dependency changes only; no ui-kit or
aindy-sdk release.

- **pymongo 4.19.0 → 4.20.3 carries four upstream CVE fixes**, including an over-read in the BSON C extension.
  Exposure needs a hostile or impersonated Mongo server; Mongo is optional in the runtime.
- **cryptography 50 → 51** (major). Data sealed or signed under 50 opens under 51; nothing to re-encrypt.
- **OpenTelemetry 1.46.2:** a `grpcs://` or `tls://` OTLP endpoint now really uses TLS (it was plaintext), and a
  missing certificate file turns tracing off with a warning.
- **uvicorn 0.56.0:** access logs show the request path as sent (`/one%2Ftwo`), not decoded.

### Fixed — pymongo 4.19.0 → 4.20.3: upstream security fixes (#1093)

- pymongo 4.20.1 and 4.20.2 fix four CVEs, according to the upstream changelog: the C-extension BSON decoder could read past the end of its buffer on a truncated array (CVE-2026-135898); OCSP stapled-response handling was hardened (CVE-2026-135146); parse-error messages are sanitised (CVE-2026-129927); and credential validation was improved (CVE-2026-129926). On the day of this change OSV listed none of them against 4.19.0, so `pip-audit` would not have flagged them.
- Exposure in the runtime is narrow. Mongo is optional (`AINDY/db/mongo_setup.py`), and the driver decodes replies only from the server in `MONGO_URL`, so the decoder bug needs a hostile or impersonated Mongo server.
- Other changes in 4.20: the client handshake metadata reports a detected coding agent; the beta `*PREVIEW` encryption query types and the deprecated `text_opts` / `TextOpts` were removed (the runtime uses neither); GridFS by-name methods raise `TypeError` on a non-string filename.

### Changed — dependency batch 2026-12-15 (#1080)

- **cryptography 50.0.1 → 51.0.1** (major). The runtime uses Fernet/MultiFernet (stored MCP OAuth client secrets), AES-GCM (per-user provider keys) and Ed25519 (extension signing); data sealed or signed under 50.0.1 was checked to open and verify under 51.0.1, so nothing needs re-encrypting. Upstream changes to know about if your app code uses them: DSA is deprecated, X.509 parsing is stricter, and the `*_into` methods refuse overlapping buffers. Wheels now carry OpenSSL 4.1.1.
- **httpx2 and httpcore2 2.16.2 → 2.18.1**, moved together because httpx2 pins its httpcore2 exactly. This is the transport under the OpenAI and DeepSeek clients. `iter_lines()` now refuses a single line over 1,048,576 characters, `Proxy-Authorization` is dropped on cross-origin redirects, and transport options such as `retries` now apply to HTTP proxies instead of being silently ignored. On Python 3.13+ on Linux the default TLS context is stricter, so a non-compliant internal CA in front of a provider can be refused.
- **uvicorn 0.54.0 → 0.56.0.** Access logs now show the request target as the client sent it (`/one%2Ftwo`, previously `/one/two`), so a log filter that matches decoded paths needs a look. Keep-alive requests no longer wait about 40 ms with several workers on the asyncio loop. New, off by default: `--limit-connection-max-age`.
- ruff 0.17.2 → 0.17.7 and setuptools 84.1.0 → 84.2.1 (`AINDY/requirements.txt` only).
- Platform UI: vite 8.4.1 → 8.4.2 (rolldown 1.3.4 → 1.4.0), postcss 8.5.34 → 8.5.35. The UI reaches containers only with a release.
- Native crate: cc 1.13.0 → 1.14.0 (build-time only), chrono 0.4.45 → 0.4.46, serde 1.0.229 → 1.0.230.
- No security fix in this batch: OSV lists no advisory against the Python versions main pinned before it, and the repository had no open Dependabot alert.

### Fixed — the lint checks now run the ruff version we pin (#1081)

- Runtime Lint and the publish workflow's lint job installed a literal `ruff==0.15.6`, while `AINDY/requirements.txt` had moved to 0.17.7. A green lint check on a ruff bump therefore said nothing about the new version. Both jobs now read the pin from `requirements.txt`, and `test_dependency_pin_agreement.py` fails if a workflow repeats a ruff version. The tree passes 0.17.7 with no code change.

### Changed — dependency batch 2026-12-21 (#1093)

- **opentelemetry 1.46.1 → 1.46.2** (api, sdk, exporter-otlp-proto-grpc) and **instrumentation-fastapi 0.67b1 → 0.67b2**. The runtime builds its OTLP exporter with `insecure=True`. Before this release, pointing `OTEL_EXPORTER_OTLP_ENDPOINT` at a `grpcs://` or `tls://` URL still produced a plaintext connection; it now uses TLS. A missing `OTEL_EXPORTER_OTLP_CERTIFICATE` file now raises instead of being skipped, and `platform_layer/otel.py` catches that: tracing turns off with an `[otel] OTLP exporter setup failed` warning, and the app keeps running. Baggage header scanning is now bounded.
- click 8.5.0 → 8.5.1 (fixes only; `Argument.get_help_record()` now always returns a tuple). charset-normalizer 3.5.2 → 3.5.3 (detection fixes; the legacy `detect()` now reports `ISO-8859-1` for Latin-1).
- ruff 0.17.7 → 0.17.8 (`AINDY/requirements.txt` only). 0.17.8 turns on more rules by default; `AINDY/ruff.toml` selects `E,F,W` explicitly, so CI's lint is unchanged.
- Platform UI: typescript 7.0.2 → 7.1.2, vite 8.4.2 → 8.4.4, react-router-dom 7.18.7 → 7.18.8, @types/react 19.3.3 → 19.3.4. The UI reaches containers only with a release.
- Native crate: cc 1.14.0 → 1.15.0 (build-time only).

## 2.45.0 — 2026-12-11

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.45.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). Dependency and platform UI changes; no ui-kit
or aindy-sdk release.

- **Runs that read as successful may now read `failed` (DEC-149).** A registered `flow-graph` workflow whose step
  failed was recorded as a success in every earlier release. With `error_policy="retry"`, such a run now really
  retries from its first step, so steps that had succeeded run again. The default policy does not retry.
- **nodus-lang 6.4.0 → 6.7.0.** Upstream 6.7.0 is a security release (GHSA-v7q6-mggc-hf2m, medium); no exposure was
  found in the runtime. 6.6.0 stops guest workflows from silently losing steps.
- **A failed Nodus run now says why**, in both Nodus routes, the CLI and the scheduled-job log.
- **`GET /platform/observability/requests` works again (FR-71).**

### Fixed — a registered flow-graph workflow reported success when a step failed (#1064)

- **Read before upgrading:** runs that were recorded as successful may now be recorded as `failed`. nodus reports a failed step only in what `run_workflow`/`run_goal` returns, and the runtime discarded it, so a `flow-graph` workflow whose step threw read `success` with no error in every release through 2.44.0. The run now fails and its error names the step (DEC-149).
- **If you pass `error_policy="retry"`,** a failed workflow now really retries, from its first step, so steps that had succeeded run again. The default policy does not retry.
- To let a step fail without failing the run, declare it `with { allow_failure: true }`. `script` workflows are unchanged: one that calls `run_workflow` itself must check `result["failed"]`. A run parked before the upgrade keeps the old behaviour.

### Fixed — guest scripts could escape their sandbox through nodus's `nodus_execute` tool; fixed in 2.44.0 (#1049)

- **What was wrong (every release before 2.44.0):** a guest Nodus script is denied subprocess, network and host-environment access (GUEST-CONFINE-1). Code it passed to nodus's built-in `nodus_execute` tool, through the `tool_call` builtin, ran on a fresh VM with nodus's defaults instead, so it could read the host environment (`SECRET_KEY`, `DATABASE_URL`), start processes and open connections. Upstream GHSA-q4rf-c4xg-8hf5 (critical). **2.44.0 fixed it** by pinning nodus-lang 6.4.0 (#1046). This entry records it for the runtime (TECH_DEBT `GUEST-CONFINE-2`).
- **If you ran an earlier release where untrusted users could submit Nodus code** (the execute routes, agent runs on the `nodus_vm` path, app flows that run user scripts): upgrade, then rotate `SECRET_KEY` and every credential in the runtime's environment.
- **What a green check means:** `tests/unit/test_guest_confinement.py` now drives env, subprocess and network access through `nodus_execute` via the real worker, and asserts each is refused after the inner program was reached. A control shows ordinary code still runs through it. On nodus-lang 6.1.0 the three escape tests fail.

### Changed — dependency batch 2026-12-07 (#1061)

- **starlette 1.7.0 → 1.10.0.** URL-encoded forms parse faster and keep their last field when a stream ends early; `request.url` percent-encodes `?`, `#`, `\` and a leading `//` in the path; `Host` routing and `TrustedHostMiddleware` match host names case-insensitively; `TestClient.stream()` streams the body. Behaviour changes to know about if your app code uses them: `QueryParams`/`FormData` equality now respects the order of repeated values, and `starlette.formparsers.FormMessage` is deprecated. The runtime uses neither. starlette now requires Python ≥3.11 (as the runtime already does); fastapi 0.165 accepts it (`starlette>=1.6.0`).
- **OpenTelemetry 1.45.2 → 1.46.1, instrumentation 0.66b2 → 0.67b1** (api, sdk, otlp-grpc exporter, fastapi instrumentation, moved together). The SDK now enforces a default limit of **2,000 attribute combinations per metric** (the overflow goes to `otel.metric.overflow`). The runtime's only OTel metrics are the GenAI client metrics, whose attributes (operation, provider, model) stay far below that.
- passlib 1.9.5 → 1.9.6 (same libpass publisher, trusted-published from notypecheck/passlib; adds Python 3.9/3.10 support, no change to hashing), annotated-doc 0.0.5 → 0.0.7 (drops Python ≤3.10), pyphen 0.18.1 → 0.19.0 (dictionary additions).
- Platform UI: vite 8.4.0 → 8.4.1, @vitejs/plugin-react 6.3.0 → 6.3.1 (HMR works again under Vite 8.4's `server.fs.strict: 'extended'`), recharts 3.11.2 → 3.11.3 (tooltip and sizing fixes). The UI reaches containers only with a release.
- Native crate: cc 1.12.0 → 1.13.0 (build-time only). CI: actions/setup-node 7.1.0 → 7.2.0.
- No security fix in this batch: no published advisory affects the versions main pinned before it.

### Added — CI fails when a workflow installs nodus at a different version than `pyproject.toml` declares (#1062)

- **`tests/unit/test_dependency_pin_agreement.py` now covers the workflow install steps.** Two `runtime-ci.yml` steps (Runtime Contracts' `Install MCP extra` and Integration Tests' install step) run `pip install "nodus-lang==…" "nodus-mcp>=…"` directly, so a spec there is re-resolved over the declared pins and CI tests a set nobody ships. Until now nothing checked either step: the docs said nodus was pinned at "three sites" while there were four, and the fourth stayed current only because each bump found it by grep. Every quoted spec on a workflow `pip install` line, for a package `pyproject.toml` declares, must now match a declared spec; a liveness test requires at least two sites each for nodus-lang and nodus-mcp. Mutation-checked: a drifted pin, a drifted floor and a removed site each fail it.

### Changed — nodus-lang 6.4.0 → 6.7.0 (#1063)

- **Guest workflows no longer lose steps and report success.** When a coroutine spawned by a workflow step failed, the later steps never ran and the run still read `success`. nodus 6.6.0 carries on with the remaining steps; a step that waits on the failed coroutine fails unless it catches the error. Workflows may now run steps that were silently skipped before.
- **6.7.0 is an upstream security release (GHSA-v7q6-mggc-hf2m, medium); no exposure was found in the runtime.** It affects `nodus serve` and hosts running `NodusRuntime` on several threads. The runtime runs each guest in a worker subprocess, one request at a time. An app that embeds nodus itself on several threads should upgrade promptly.
- `nodus check` no longer rejects a variable that starts as `nil` or changes between `int` and `float`.

### Fixed — a failed Nodus run reported a null error (#1065)

- `POST /platform/nodus/flow` (`run_result.error`), `POST /platform/nodus/run` (`error`, also shown by the CLI) and the scheduled-job log now carry the reason a run failed. The flow runner reports it under `data.error`, and all three read the top level of the result, so they returned `FAILED` with no explanation.

### Fixed — `GET /platform/observability/requests` failed whenever it had a request to list (FR-71, #1066)

- The route answered 500: its flow returned a raw `datetime`, which the flow's own `execution.completed` event could not store as JSON, and the failed write rolled back the request. It now returns ISO text.
- **No system-event payload can fail the request it describes.** The event writer converted UUIDs but refused dates, decimals, enums, sets and, on PostgreSQL, NaN/Infinity. It now stores all of them, and any unknown type as text.


## 2.44.0 — 2026-12-07

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.44.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). Dependency and platform UI changes; no ui-kit
or aindy-sdk release.

- **Security: upgrade promptly.** nodus-lang 6.1.0 → 6.4.0 carries upstream security fixes GHSA-6qxw-vwfr-mxqv,
  GHSA-q4rf-c4xg-8hf5 (critical) and GHSA-23q4-82vg-4x2v. Every earlier runtime release carries an affected
  nodus-lang.
- **`AINDY_TOOL_IDEMPOTENCY_STRICT` defaults ON (DEC-148).** Where the tool gate is engaged on PostgreSQL, a
  concurrent duplicate of an `EXACTLY_ONCE` tool call waits for the first and replays its result. `=0` opts out.
  `AINDY_TOOL_IDEMPOTENCY` (the tool gate itself) is still off by default.
- **Passwords over 72 UTF-8 bytes are refused when set** (register, change, reset → 400; DEC-147). Login is
  unchanged and no stored password is invalidated. bcrypt 4.0.1 → 5.1.0 (no macOS Intel wheels: builds from source
  there). passlib 1.9.5 is the libpass fork (DEC-146).
- **New experimental syscall `sys.v1.memory.similar`** (DEC-142); registry 24, floor 24. **Trace Graph page** in the
  operator console (DEC-144). Strong-sandbox attestation reports argv as requested, not verified (DEC-143).

### Changed — strict idempotency is the default on the tool seam (#1045)

- **Read before upgrading:** `AINDY_TOOL_IDEMPOTENCY_STRICT` now defaults ON (DEC-148). On PostgreSQL, where the tool gate is engaged (`AINDY_TOOL_IDEMPOTENCY` on with an `EXACTLY_ONCE` tool and a `run_id`, or a durable run), a second caller racing the same tool call now **waits** for the first to finish (up to `AINDY_TOOL_IDEMPOTENCY_STRICT_WAIT_SECONDS`, default 60 s) and replays its result, where before it ran the tool a second time. To keep the old behaviour, set `AINDY_TOOL_IDEMPOTENCY_STRICT=0`. A deployment that leaves `AINDY_TOOL_IDEMPOTENCY` off (the default) sees no change.
- **Why it was wrong:** with the default off, an `EXACTLY_ONCE` tool held only for sequential duplicates. Measured on a real Telegram channel: 5 concurrent sends of one key delivered 5 messages. Claw ran strict mode on a production-shaped server for a week on 2.43.0: 111 sends, each one ledger row; no row left `pending`; no `degraded*` gate outcome.
- **Cost:** each engaged tool call on PostgreSQL issues two more statements (`pg_try_advisory_lock`, `pg_advisory_unlock`) on a short-lived connection. A tool slower than the wait degrades and is counted `degraded_lock_timeout`; raise the wait if you have one.
- **Unchanged:** SQLite (no advisory locks), `AT_MOST_ONCE` (always took the lock), and `AINDY_TOOL_IDEMPOTENCY` itself, which stays default off.
- **What a green check means:** `test_work_budget.py` now records the tool path's strict lock as two statements per effect and per replay. The base-gate tool contention soak sets strict to `0` explicitly instead of relying on the default.

### Changed — nodus-lang 6.4.0, a security release (#1046)

- **Read before upgrading: upgrade promptly.** nodus-lang 6.1.0 → 6.4.0. Upstream 6.2.0 and 6.3.0 are security releases: GHSA-6qxw-vwfr-mxqv, GHSA-q4rf-c4xg-8hf5 (critical) and GHSA-23q4-82vg-4x2v. Every earlier runtime release carries an affected nodus-lang. 6.4.0 adds follow-up fixes.
- **Not additive upstream, for code that uses nodus directly:** an import that resolves outside the project root now fails. Code run through nodus's `nodus_execute` tool runs with only its caller's authority. `syscall(...)` with a `nil` or list payload now returns an error (pass `{}`). If your app embeds nodus itself, read nodus's 6.2.0–6.4.0 notes. AINDY's own guest paths were re-tested on 6.4.0.
- Pinned at all four sites: `pyproject.toml`, `AINDY/requirements.txt`, and both `Install MCP extra` steps in `runtime-ci.yml`. nodus-mcp stays 0.1.6.

### Changed — nodus-lang 6.0.2 (#1026)

- **A guest workflow that raises is now recorded `failed` in the worker's workflow store, not left `running`** (nodus #1043). On 6.0.0 and 6.0.1 every raising workflow, including each one refused for a `worker:` with no dispatcher, left a `running` record under `NODUS_RUN_STATE_ROOT` with no error, and `nodus workflow cleanup` never cleared it. The runtime reads guest results from the worker's reply, not those statuses, so nothing behaved differently; the records only accumulated. Records already left `running` are not changed by the upgrade.
- **Library functions that take a callback run compiled when another module calls them** (nodus #1050): measured 10x faster on a loop with a callback.
- Not a security release. `nodus fmt` fixes in 6.0.2 (#1048, #1052: it deleted `@exactly_once` / `@retry` annotations and workflow parameters) do not reach the runtime, which never runs `fmt`. If you format your own `.nd` files with it, read nodus's 6.0.2 notes: a file it already rewrote must be repaired by hand.
- Pinned at all four sites: `pyproject.toml`, `AINDY/requirements.txt`, and both `Install MCP extra` steps in `runtime-ci.yml`.

### Added — `sys.v1.memory.similar`; `POST /memory/nodes/search` goes through the dispatcher (#1027)

- **What was wrong:** `POST /memory/nodes/search` was the last memory route that called `MemoryNodeDAO` directly with the request's session. Its searches passed no tenant-isolation check, no quota accounting and no `syscall.executed` audit. It could not be routed through `sys.v1.memory.search`, which runs hybrid recall (semantic, graph, recency, success and usage weights) and takes no `node_type` or `min_similarity`: its results would have changed.
- **Now:** the route dispatches a new syscall, **`sys.v1.memory.similar`** (DEC-142): pure embedding similarity, payload `query`, `limit`, `node_type`, `min_similarity`; capability `memory.read`; read-only; experimental (`stable=False`). The route's request and response are unchanged, and so are its results. The embedding is still generated before the database is touched.
- **Reachable from:** `POST /platform/syscall` for a caller holding `memory.read` (as the other experimental `memory.read` syscalls are); the MCP server only when allowlisted; Nodus guests through `sys(...)`.
- **Registry:** 24 syscalls; `SYSCALL_REGISTRY_MIN_COUNT` 23 → 24.
- **Fixed alongside:** the memory routes' dispatch helper granted a capability guessed from the syscall's name. It now grants the capability the registry entry declares, which is the same for every existing route.
- **What a green check means:** `test_memory_similar_syscall.py` calls the route through the real dispatcher (only the DAO and the embedding are stubbed) and asserts the call dispatched with `memory.read` and reached `find_similar` with the route's parameters; it fails against the old route. The bypass census now pins zero direct-DAO routes.

### Fixed — the strong sandbox runner no longer reports its own launch arguments as verified (#1028)

- **What was wrong:** the `strong_sandbox_vm` runner's launch attestation reported `verified: true` for a read-only mount, host-path denial, deny-default network and hard resource limits because its own launch argv contained the flags that ask for them. That is a claim about what the runtime asked the launcher for, not what the launcher did. Hostile third-party admission used it as its only mount evidence, and never enforced the three live probe results (artifact writes blocked, host paths blocked, outbound denied by default) that `hostile_third_party_attestation_requirements()` publishes as required.
- **Now (DEC-143):** those fields are reported as `requested_in_argv`, with `verified: false` and `verified_by: post-launch-probe`; `hardening_profiles.verified_controls` is empty and the requests are in `requested_controls_in_argv`. Strong certification checks that the controls were requested and still requires the post-launch probe's live mount/network results. Hostile admission accepts the request and now enforces the three live results.
- **Who is affected:** nobody running today. The `aindy-sandbox-vm` launcher the strong runner needs does not exist, so no deployment can select `strong_sandbox_vm` successfully or reach `strong-sandbox-certified` / `hostile-third-party`. If you read the strong runner's `launch_attestation` from `/platform` endpoints, the argv-derived fields now say `requested_in_argv` instead of `verified`.
- **Still a request, stated:** the hard resource limits have no live probe field, so they are reported as requested, not verified.
- **Unchanged:** the containerized (OCI) runner's attestation, which the 17-test sandbox-escape suite exercises behaviourally on every release tag.
- **What a green check means:** `test_strong_certification_needs_the_live_mount_probe_not_just_argv` and `test_hostile_admission_live_evidence.py` fail against the old code (mutation-checked).

### Changed — the operator console's RippleTrace page is now a working Trace Graph page (#1030)

- **What was wrong:** the platform SPA's RippleTrace page called `GET /rippletrace/{trace_id}`, which nothing serves: the app's route is mounted at `/apps/rippletrace/{trace_id}`, and a runtime-only deployment has no rippletrace app at all. The page was hidden behind a feature flag (`RIPPLE-ROUTES-001`) on the belief that the runtime had no per-trace route; it has one, `GET /platform/observability/execution_graph/{trace_id}`.
- **Now:** the page is **Trace Graph** (`/platform/trace`, in the nav). It reads the runtime's own execution graph: the runtime's causal graph, or the app's richer graph when the app has registered it. It shows the graph, the trace summary, insights (when the app provides them) and a node inspector. The app-only tabs (narrative, predictions, recommendations, causal chain) are removed; the app keeps its own full RippleTrace viewer.
- **Ships with the wheel:** the SPA is prebuilt into the package, so this reaches a container only with a runtime release and the Dockerfile pin.
- **What a green check means:** `test_platform_operator_panels.py` now asserts the trace route is declared, served with GET, routed, in the nav and admin-guarded; a typo in the path fails it (mutation-checked).

### Changed — dependency batch 2026-12-02 (#1043)

- **passlib 1.7.4 → 1.9.5, and the project behind the name changed** (DEC-146). The PyPI name `passlib` now publishes the libpass fork (notypecheck/passlib); 1.7.4 had been unmaintained since 2020. The runtime uses it only for bcrypt password hashing (`bcrypt==4.0.1` unchanged). Existing hashes verify, nothing is rehashed on login, and a 1.9.5 hash still verifies under 1.7.4, so rolling back is safe. If your own code imports `passlib` beyond `CryptContext`, read the fork's changelog: it requires Python ≥3.11.
- fastapi 0.162.0 → 0.165.0 (configurable form-parsing limits), httpx 0.28.1 → 0.29.0 (requires Python ≥3.10), cloudpickle 3.1.2 → 3.1.3, python-dotenv 1.2.3 → 1.2.4 (empty-value parsing fixes).
- Platform UI: vite 8.3.8 → 8.4.0, react-router-dom 7.18.6 → 7.18.7, recharts 3.11.0 → 3.11.2, postcss 8.5.33 → 8.5.34, @types/react 19.3.0 → 19.3.3. The UI reaches containers only with a release.
- Native crate: cc 1.11.3 → 1.12.0 (build-time only).
- No security fix in this batch; the security change in this PR is nodus-lang 6.1.0.

### Changed — nodus-lang 6.1.0, a security release (#1043)

- **nodus-lang 6.0.2 → 6.1.0.** Upstream security fix: setting `allow_subprocess`, `allow_network` or `allow_env` on a VM *after* it was built changed the flag but left the real builtins (`subprocess_run`, the `http_*` builtins, `env_get`) installed. That reached `nodus serve` (since 5.10.0) and a workflow resume that runs on a derived child VM under a confined `NodusRuntime`.
- **No known AINDY path is exposed.** The runtime passes all three flags to `NodusRuntime` at construction (`nodus_runtime_kwargs`), never assigns them afterwards, does not run `nodus serve`, and calls no nodus workflow resume. Upgrade anyway; it is defence in depth for the guest sandbox. If you run `nodus serve` yourself for code you didn't write, read nodus's 6.1.0 notes.
- Pinned at all four sites: `pyproject.toml`, `AINDY/requirements.txt`, and both `Install MCP extra` steps in `runtime-ci.yml`. nodus-mcp stays 0.1.6.

### Changed — passwords over 72 bytes are refused when set; bcrypt 5.1.0 (#1044)

- **Register, password change and password reset now answer 400 for a new password over 72 UTF-8 bytes** (DEC-147). bcrypt reads only the first 72 bytes, so anything past that was silently ignored: two long passwords with the same first 72 bytes were interchangeable. The limit is in bytes; non-ASCII characters take 2–4 bytes each, so 25 CJK characters (75 bytes) are refused. A downstream form that allowed longer passwords now gets a 400 with that reason.
- **Login is unchanged, and no stored password is invalidated.** An account registered earlier with a password over 72 bytes holds a hash of its first 72 bytes and keeps logging in with the full password: hashing and verifying feed bcrypt the first 72 bytes, exactly as bcrypt 4 did.
- **bcrypt 4.0.1 → 5.1.0.** bcrypt 5 raises on input over 72 bytes instead of truncating. Bumped without the truncation above, it would have turned every long-password login into a 500 and locked those accounts out. Your own code that calls `bcrypt` directly with long input needs the same truncation.
- **Install:** bcrypt 5.1.0 publishes no macOS Intel (x86-64) wheels. On that platform pip builds it from source and needs a Rust toolchain. The Docker image, Linux, Windows and Apple Silicon are unaffected.


## 2.43.0 — 2026-11-29

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.43.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No dependency, UI, ui-kit or aindy-sdk change.

- **`AINDY_SYSCALL_IDEMPOTENCY_STRICT` defaults ON (DEC-141).** On PostgreSQL, a concurrent duplicate of an
  `EXACTLY_ONCE` syscall now waits for the first call and replays its result instead of running the handler again.
  `AINDY_SYSCALL_IDEMPOTENCY_STRICT=0` restores the old behaviour. If you already set it to `1`, nothing changes.
- **Strict mode no longer breaks above the database pool size (IDEM-15, DEC-140).** Waiting callers hold no
  connection, so bursts larger than `DB_POOL_SIZE` + `DB_MAX_OVERFLOW` run once per key instead of degrading.
- **Two fixes found by a real consumer's soak:** concurrent cold tool calls start one capability-provider worker
  process instead of one each (CAPABILITY-PROVIDER-HERD-1), and importing `auth_service` off the main thread no
  longer fails (AUTH-SIGNAL-THREAD-1).

### Changed — strict idempotency is the default on the syscall path (#1022)

- **Read before upgrading:** `AINDY_SYSCALL_IDEMPOTENCY_STRICT` now defaults ON (DEC-141). On PostgreSQL, when two callers race the same `EXACTLY_ONCE` syscall, the second now **waits** for the first to finish (up to `AINDY_SYSCALL_IDEMPOTENCY_STRICT_WAIT_SECONDS`, default 300 s) and replays its result, where before it ran the handler a second time. To keep the old behaviour, set `AINDY_SYSCALL_IDEMPOTENCY_STRICT=0`. Deployments that already set it to `1` see no change.
- **Why it was wrong:** with the default off, `EXACTLY_ONCE` held only for sequential duplicates. Concurrent duplicates ran the handler once per caller (measured: 8 barrier-released callers, 8 runs). The app has run strict mode since 2026-09-30: its 8-way bursts went to 1 run per burst, and 7 days of live traffic showed no `degraded*` outcomes. The flip waited on `IDEM-15`, which made strict mode fail once concurrency exceeded the database pool; #1017 fixed that.
- **Cost:** each engaged dispatch on PostgreSQL issues two more statements (`pg_try_advisory_lock`, `pg_advisory_unlock`) on a short-lived connection. A handler slower than the wait degrades and is counted `degraded_lock_timeout`; raise the wait if you have one.
- **Unchanged:** SQLite (no advisory locks; the gate behaves as before), `AT_MOST_ONCE` (always took the lock), and the tool seam: `AINDY_TOOL_IDEMPOTENCY_STRICT` is still default off, pending its own consumer soak (`IDEM-13`).
- **What a green check means:** `test_work_budget.py` now records the base gate's cost with strict pinned off, plus the lock's two statements separately. The base-gate contention soak and the unit suites that test the base gate now set strict to `0` explicitly instead of relying on the default.

### Fixed — strict idempotency no longer breaks once concurrency exceeds the database pool (#1017)

- **What was wrong:** in strict mode (`AINDY_SYSCALL_IDEMPOTENCY_STRICT`, `AINDY_TOOL_IDEMPOTENCY_STRICT`), every caller waiting on another call's lock held a pooled database connection for its whole wait, up to 300 s on the syscall path. Once concurrent duplicates outnumbered the pool (default `DB_POOL_SIZE` 10 + `DB_MAX_OVERFLOW` 20), a waiting caller could not even ask for the lock, so the effect ran anyway. Meanwhile every other request in the process queued behind the exhausted pool. Measured on runtime 2.42.0: 32 concurrent syscall callers ran the handler 14 times for 8 keys, with a 30 s stall; a real consumer's 25 concurrent tool sends delivered 21 messages for 5 keys (`IDEM-15`).
- **Now:** a waiting caller checks out a connection for each lock attempt and returns it before sleeping, with backoff from 20 ms up to 250 ms. Only the call holding the lock keeps a connection. The same bursts (32, 40 and 60 concurrent syscall callers; 25 tool sends) ran once per key in under a second (DEC-140).
- **Tool seam:** when the lock cannot be taken at all, the call is counted once as `degraded_gate_error` and runs without the ledger, the same as the syscall path. Before, the call was counted `degraded` (the label for ordinary contention) and wrote ledger rows on the starved pool, where a successful send could fail to record its success and leave the row `pending`.
- **Still yours to size:** a caller's own session. An embedded consumer that opens and connects one session per concurrent call needs a pool that fits that fan-in.
- **What a green check means:** both strict soaks now include `test_strict_holds_above_the_pool_size`, which drives the pool's capacity + 10 concurrent callers. Every earlier width (2–16) fit inside the pool, so none of those tests could detect this.

### Fixed — cold concurrent tool calls no longer spawn one capability-provider subprocess each (#1019)

- **What was wrong:** the runtime loads its capability bundle on the first tool call, in a subprocess (about 55 MB), and caches it. Nothing stopped concurrent callers from all starting that load: every call that arrived before the first load finished spawned its own subprocess. On a real consumer's image, 25 cold concurrent tool calls ran 25 subprocesses, peaked at 1.83 GB and took 11.4 s; under tighter memory limits the process was killed. Any process whose first tool calls arrive together is exposed, including an API right after a restart under load (`CAPABILITY-PROVIDER-HERD-1`).
- **Now:** the first load is single-flight. One caller runs the provider and the others wait for its result: 1 subprocess, 93 MB, 2.2 s for the same 25 callers. If that attempt fails, the callers already waiting share the failure (fail closed) rather than each re-running a slow provider in turn. The next call after that retries, so a failure is still never cached. A warm process never takes the lock.

### Fixed — importing `auth_service` off the main thread no longer fails; embedded consumers get the key ring (#1020)

- **What was wrong:** `AINDY/services/auth_service.py` installed its SIGHUP key-rotation handler when the module was imported, and `signal.signal` raises off the main thread. So when the first import happened in a worker thread, the import failed. That's the case for an embedded consumer whose capability calls run in threads, such as Claw's effect seam via `asyncio.to_thread`. The consumer's tokens were then signed with the plain `SECRET_KEY` fallback ("KeyRing unavailable for token MAC"), later imports saw a half-initialised package, and key rotation never applied to it (`AUTH-SIGNAL-THREAD-1`). The app's API imports the module on its main thread and was not affected.
- **Now:** the import always succeeds and the key ring loads. The handler is installed only from the main thread, through the new idempotent `install_sighup_handler()`. An embedder that wants SIGHUP rotation calls it from its own main thread.
- **Existing tokens:** none are invalidated, because the key ring's active key is `SECRET_KEY`.


## 2.42.0 — 2026-11-29

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.42.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No ui-kit or aindy-sdk release.

- **nodus-lang 5.21.0 → 6.0.1 (a nodus major).** Guest behaviours that warned through 5.x now fail: unknown type
  names, unordered workflow steps that lose a `state` update, `worker:` with no dispatcher, and `run_loop()` from an
  imported module. Records now compare by value, and `.tl` files are gone. **A `.nd` script you wrote can now
  fail where it used to warn**; the entry below lists each case and its fix. Check a script with `nodus check <file>`.
- **No store migration.** The worker declares the SQLite workflow store explicitly, so old JSON run records under
  `NODUS_RUN_STATE_ROOT` are left alone.

### Changed — nodus-lang 6.0.1: seven guest behaviours that warned through 5.x are now refused (#1013)

- **Guest script authors, read this before upgrading.** nodus 6.0.0 turns seven staged warnings into errors and removes four old surfaces; 6.0.1 fixes what was found after it. The runtime's own guest code (the agent-plan compiler's output, `memory.nd`) uses none of them, and every guest, wait/resume, agent and MCP test passes unchanged. A `.nd` script you wrote yourself can now fail where it used to warn:
  - **An unknown type name in an annotation is a syntax error** (#609): `fn f(a: itn)` used to mean `any`; it now fails to parse, naming the near miss.
  - **Two unordered workflow steps that write the same `state` cell and lose an update fail the run** (#547) with `kind: "workflow_error"`. Order the steps with `after`, or declare the cell `with { merge: "sum" }` / `"append"`, or `merge: "any"` for deliberate last-write-wins.
  - **A `worker:` declaration with no registered dispatcher fails the workflow** before any step runs (#798). The runtime registers none, so remove the declaration.
  - **`run_loop()` called from an imported module fails** (#1021); use `wait(task)`. It was a warning in 5.21.0.
  - **Records compare by value** (#545): `record {x: 1i} == record {x: 1i}` is now `true`.
  - **Removed:** `.tl` source files (rename to `.nd`), the `language` launchers, `nodus.tooling.tiny_vm_lang_functions` and `NodusRuntime._last_vm`.
  - A workflow error's message now starts `Workflow error at …` (was `Workflow_error error at …`). `error["kind"]` is unchanged.
- **Operators: nothing to migrate.** nodus 6 made SQLite its default workflow store and refuses to open it beside JSON run records it cannot see (#797). The worker has declared `NODUS_WORKFLOW_STORE_BACKEND=sqlite` since 2.11.0 (#611), and an explicit `sqlite` keeps its old meaning, so a run-state root that still holds JSON records from before 2.11.0 is left alone. The host reads none of those records. Pinned by `test_a_stranded_json_store_does_not_stop_a_declared_sqlite_guest` (`tests/unit/test_guest_state_declaration.py`), with a control showing that the same store refuses an undeclared guest on nodus 6.
- **Not affected:** #917 (a resumed nodus run refuses to repeat a top-level effect) applies to nodus's own durable resume, which the runtime does not use; its waits and crash continuation re-run the script from the top.
- **What a green check means changed for the test suite:** `tests/conftest.py` now gives every test session its own empty `NODUS_RUN_STATE_ROOT`. Tests that ran guest workflows in-process wrote nodus run records into the checkout's own `.nodus/`; on a dev machine with thousands of them, nodus 6 refused every in-process workflow test while a fresh CI checkout passed. An explicit `NODUS_RUN_STATE_ROOT` still wins.
- Bumped at all sites: `pyproject.toml`, `AINDY/requirements.txt`, and both CI install steps. `nodus-mcp` is unchanged (`>=0.1.6`, which requires `nodus-lang>=4.0.0`, uncapped); the MCP tests pass against nodus 6.0.1.


## 2.41.1 — 2026-11-29

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.41.1.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No ui-kit or aindy-sdk release.

- **Security: the guest memory ceiling now holds when a script ends inside one check interval** (nodus-lang
  5.17.0 → 5.21.0). If you set `AINDY_NODUS_MAX_MEMORY_MB` or declare `resources.memory_bytes`, a guest that grew
  past it in a few instructions and then ended used to report `success`; it now fails with `Memory limit exceeded`.
  With no ceiling set, nothing changes. An OS or container memory limit still bounds a single allocation.
- **Hot guest functions run as generated Python by default** (same results and limits by nodus's contract;
  `NODUS_COMPILE_FUNCTIONS=0` turns it off).
- Dependency batch #1008: no security fix.

### Changed — nodus-lang 5.21.0: the guest memory ceiling holds when a script ends inside one check interval (#1009)

- **Through nodus-lang 5.17.0, a guest could grow past its memory ceiling and still report success** if it did so in few instructions and then ended. nodus sampled resident memory every 256 instructions and nowhere else, so `AINDY_NODUS_MAX_MEMORY_MB` / `resources.memory_bytes` (SYSMAX-3 guest half) missed a burst such as one large string followed by the end of the script (nodus measured 200 MB through a 50 MB ceiling). nodus 5.18.0 (#999) checks once more on every exit from guest code. Pinned by `test_a_burst_past_the_ceiling_that_ends_at_once_is_still_refused` in `tests/unit/test_guest_memory_ceiling.py`: a 96 MB string under a 16 MB ceiling now fails with `Memory limit exceeded`, and on 5.17.0 the same run reports `success`. A single allocation is still served before it is checked; only an OS limit prevents that.
- **Who was exposed:** only deployments that set a guest memory ceiling (`AINDY_NODUS_MAX_MEMORY_MB`, or a declared `resources.memory_bytes`). With neither set (the default) there is no ceiling to get past. Where one was set, a guest script could grow the worker process past it by allocating in a few instructions and ending at once, and the run reported `success` with the oversized result. An OS or container memory limit, where the deployment set one, still held: the runtime's own guidance since 2.19.0 has been to set both, because the ceiling never stopped a single allocation.
- **Operators: a guest that bursts past its ceiling now fails where it used to succeed.** Its memory use was always this large; it was not measured. The error still starts with `Memory limit exceeded`; the rest now names the run's growth and the limit you set (it used to quote baseline + limit).
- **Hot guest functions now run as generated Python by default** (nodus 5.19.0/5.20.0, #976). nodus's contract is the same results, errors, instruction counts and limits as interpreted code, with only speed different; the runtime's guest-bounds and wait/resume tests pass unchanged. `NODUS_COMPILE_FUNCTIONS=0` in the worker's environment turns it off.
- **`std:strings.repeat` and `join` are linear** (5.18.0, #992/#998), and count a handful of instructions toward the step limit instead of one batch per copy or item. `join` with a non-string separator is still a type error, now naming `str_join`; a map of two or more entries is a type error where it was a missing-key error. `tests/unit/test_nodus_guest_bounds_in_stdlib.py` moved its slow stdlib call to `std:collections.list_sum`, because `repeat` no longer takes long enough for a 100 ms deadline to stop it.
- **A guest module that calls `run_loop()` now prints a `StagedFlipWarning`** (5.21.0, #1021); at nodus 6.0.0 it is an error. Use `wait(task)`. The runtime's own `.nd` code does not call it.
- **Embedders:** `register_function` now refuses `__settle` and `str_join` (new builtins). The runtime registers neither.
- **Not taken: nodus-lang 6.0.0** (released 2026-11-28), which turns seven staged warnings into refusals and removes four surfaces.
- Bumped at all sites: `pyproject.toml`, `AINDY/requirements.txt`, and both CI install steps. `nodus-mcp` is unchanged (`>=0.1.6`, current).

### Changed — dependency batch of 2026-11-23 (#1008)

- Runtime pins (`pyproject.toml` and `AINDY/requirements.txt`): `pydantic` 2.14.3 → 2.14.4 (fixes
  the memory problem the previous `jiter` release introduced), `typing-inspection` 0.4.4 → 0.4.5,
  `tzdata` 2026.5 → 2026.6 (new tz data), `tenacity` 9.1.4 → 9.2.1, `pytest-mock` 3.15.1 → 3.17.0
  (test only; drops Python 3.9).
- Platform UI: `react-router-dom` 7.18.5 → 7.18.6, `recharts` 3.10.1 → 3.11.0.
- Native crate (`memory_bridge_rs`, lockfile only): `uuid` 1.29.2 → 1.29.3, `cc` 1.11.2 → 1.11.3.
- None is a security fix. No GitHub advisory names any of these packages since 2026-10-01, and
  there were no open Dependabot alerts at the time of the batch.


## 2.41.0 — 2026-11-23

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.41.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No ui-kit or aindy-sdk release.

- **nodus-lang 5.16.0 → 5.17.0.** A guest's time limit (`AINDY_NODUS_MAX_EXECUTION_MS`) and memory ceiling now hold
  inside stdlib and imported module calls. A script that spends long there can now stop with `Execution timed out`
  where it used to finish; raise the limit if a script you trust does.
- **Guest `import` works in the runtime's Docker image** (it failed with `Errno 13` for the non-root user), and
  `import "memory"` reaches the runtime's memory module in any install (DEC-139). Nothing to do on upgrade.

### Changed — nodus-lang 5.17.0: a guest's time and memory bounds now hold inside stdlib and imported modules (#994)

- **Through nodus-lang 5.16.0, a guest script could step past its bounds by doing its work inside a module call.** Each call into an imported or stdlib module (`import "std:strings"`, ...) ran on a child VM that kept the guest's authority but not its bounds: no deadline, no step limit, no memory ceiling. The runtime's inner script clock (`AINDY_NODUS_MAX_EXECUTION_MS`, default 30 s) and the guest memory ceiling (`AINDY_NODUS_MAX_MEMORY_MB` / `resources.memory_bytes`, SYSMAX-3) did not reach that work. The worker's outer subprocess timeout still applied; the memory ceiling had no second line in the runtime (only an OS-level limit, if the deployment sets one). nodus 5.17.0 hands every child VM the caller's remaining bounds and charges its steps back; the time bound is tested here, the memory bound rests on nodus's own notes. Pinned by `tests/unit/test_nodus_guest_bounds_in_stdlib.py`, which drives `nodus_worker.run_one`: a 100 ms budget now stops a `std:strings.repeat` call, and on 5.16.0 the same run reports `success`.
- **Operators: a guest that spends long in stdlib or imported functions can now stop with `Execution timed out`** where it used to finish. Its work was always this large; it was not measured. Raise `AINDY_NODUS_MAX_EXECUTION_MS`, or the run's declared budget, if a script you trust now stops.
- **Guest scripts can behave differently in three narrow cases** (all were nodus bugs that silently gave `nil` or wrong values): `let` is now lexical (`fn f(x) { let x = x + 1i }` reads the parameter; a local closure bound by `let` can recurse; two local closures that call each other now fail with `Undefined function`); a parameter keeps its argument when a later block reuses its name; and a `return` from inside a `for ... in` loop or a `match` no longer leaves values on the caller's stack. The bytecode optimizer runs again after being dead since nodus v1.0 (cached bytecode is `BYTECODE_VERSION` 5 and recompiles once).
- **Embedders:** `register_function` now refuses `substring`, `str_substring`, `str_span` and `str_span_until` (new builtins). The runtime registers none of them.
- Not affected: nodus durable coroutines refuse a continuation saved by an earlier version, but the runtime never uses them (its crash continuation and FR-55 waits re-run the script from the top).
- Bumped at all sites: `pyproject.toml`, `AINDY/requirements.txt`, and both CI install steps. `nodus-mcp` is unchanged (`>=0.1.6`, current).

### Fixed — guest module imports work in the Docker image, and `import "memory"` reaches the runtime (NODUS-STDLIB-ROOT-1) (#995)

- **In the runtime's Docker image every guest `import` failed** with `[Errno 13] Permission denied: …/AINDY/nodus/stdlib/.nodus/cache`: `import "std:strings"`, `std:json`, `memory`, any of them. nodus writes its bytecode cache under the guest's `project_root` on every module import, and that root was the installed stdlib directory in site-packages, read-only for the image's non-root `aindy` user. Each worker process now gets its own temp directory as the root (DEC-139). A deployment running as root was writing into site-packages instead, and a checkout into the repo; both stop.
- **An installed guest's `import "memory"` never reached the runtime's memory module.** `memory.nd` was never packaged (only `*.json` was), so the import fell through to nodus's own `std:memory`, a local key/value store with different signatures: `memory.recall_from(...)` as documented failed with `recall_from expected 2 args, got 4`. It ships now, and the import resolves to it.
- **Removed:** the wheel and sdist no longer carry `AINDY/nodus/stdlib/.nodus/deps.json`, nodus's per-machine cache file (it held a developer's absolute path). It is regenerated per process.
- **What a green check means:** Install Smoke now makes the installed stdlib read-only and runs guest `std:` imports and the `memory` resolution against the built wheel. Before, no CI job ran a guest that imports, and the job's venv was writable.


## 2.40.0 — 2026-11-20

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.40.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No ui-kit or aindy-sdk release.

- **openai 2.54.0 → 3.57.0, and four new pins** (`httpx2`, `httpcore2`, `truststore`; `httpx` stays). A constraints
  file that pins `openai` must move with it.
- **Custom CAs only:** OpenAI, DeepSeek and Azure OpenAI calls now verify TLS against the OS trust store, not
  `certifi` (DEC-138). A deployment behind a TLS-intercepting proxy or a private CA needs that CA in the OS store, or
  `SSL_CERT_FILE` / `SSL_CERT_DIR`. A stock deployment needs nothing.
- **Trace graphs scoped to one user** keep that user's edges to their own events in other traces (DEC-137).

### Changed — openai 3.57.0: the SDK's HTTP transport is httpx2, and its TLS trusts the OS store (#991)

- **Operator note (custom CAs):** OpenAI, DeepSeek and Azure OpenAI calls now verify TLS against the operating
  system's trust store (in the published image, Debian's `ca-certificates`), not the `certifi` bundle. A deployment
  that reaches these providers through a TLS-intercepting proxy or a private CA must have that CA in the OS store, or
  set `SSL_CERT_FILE` / `SSL_CERT_DIR`. A stock deployment needs nothing. The `certifi` floor (DEC-102) no longer
  applies to these calls; they pick up CA updates when the image is rebuilt (DEC-138).
- openai 2.54.0 → 3.57.0. 3.0's only breaking change moves the SDK's transport from `httpx` to `httpx2`; new pins
  `httpx2==2.16.2`, `httpcore2==2.16.2`, `truststore==0.10.5`. `httpx` stays for the other callers.
- The OpenAI and DeepSeek contract tests were mocked with `respx`, which patches only `httpx`: on openai 3 they reached
  the real API. They now use an `httpx2.MockTransport` on the client the adapter builds, and fail on any request they
  did not route.

### Changed — a trace graph scoped to one user keeps that user's edges to their own events in other traces (#990)

- Filtered to one user (`build_trace_graph(..., user_id=…)`, FR-60), the trace graph kept only edges whose both ends
  were nodes. Queued work runs under its own trace, so every `async_child` edge to it crosses traces: filtered to
  its owner, one app trace lost 290 such edges, all to the owner's own events. The unfiltered graph keeps them, so the
  two views also disagreed on which events are terminal.
- Such an edge is now kept, pointing to the event in the other trace, which is not added as a node (DEC-137).
  An edge to another user's event, or to an event with no user, is still dropped. The filtered depth counts only edges
  between two nodes.


## 2.39.0 — 2026-11-19

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.39.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No dependency pin moved. No ui-kit or aindy-sdk
release. Nothing to do on upgrade.

- **FR-55: two new Nodus guest functions.** `prior_state(key)` reads what a resumed script saved before it waited
  (DEC-135; `get_state` unchanged). `await_event_for(event_type, schema, seconds)` is a wait that resumes at its own
  deadline with `{"timed_out": true, …}` instead of failing (DEC-136). Together they let a workflow loop and sleep.
- **One behaviour change for existing waits:** the stuck-run watchdog no longer dead-letters a waiting run whose own
  `wait_deadline` is still ahead (it applied the global `FLOW_WAIT_TIMEOUT_MINUTES` to every wait). Only a flow with
  `wait_timeout_minutes` above the global value is affected, and it now gets the wait it declared.

### Added — `prior_state(key)`: a resumed Nodus script reads what it saved before it waited (FR-55 (b), DEC-135) (#986)

- **New guest host function `prior_state(key)`.** A script that waits runs again from the top when it is resumed,
  with an empty namespace. Before, what it had saved with `set_state` was recorded on the run but unreachable from
  the script, so a loop that waits between batches could not tell where it had got to: every wake started again at
  the first batch and repeated its external calls. `prior_state` returns what this node saved in any earlier run,
  or `nil`.
- **`get_state` is unchanged** (DEC-012 is narrowed, not reversed): seeding saved values into it would double-count
  `set_state("n", get_state("n") + 1)`, flip "is this key nil yet?" checks in existing scripts, and hand the wait
  keys back. The runtime's own keys (`nodus_*`, `__*`) are never returned.
- Saved keys carry across parks until the node finishes, under the run-state key `nodus_prior_state`, scoped to the
  node. Nothing changes for a script that doesn't call it.

### Added — `await_event_for`: a Nodus wait that resumes at its own deadline (FR-55 (a)/(c), DEC-136) (#987)

- **New guest host function `await_event_for(event_type, schema, seconds)`.** A guest wait could end only on its
  event or in failure: the deadline failed the run with `WAIT_TIMEOUT`, so a workflow could not sleep between
  batches. It parks like `await_event` with its own deadline (1 second to 30 days), and when that passes the run is
  resumed and the call returns `{"timed_out": true, "deadline": …}`. A new leader-only scheduler job,
  `resume_deadline_waits` (every 15 s, the recovery lane), delivers it through the per-run resume path.
- **A per-wait deadline instead of the global 30 minutes** answers the per-workflow timeout ask without raising it
  for everyone. `await_event` is unchanged.

### Fixed — the stuck-run watchdog ignored a waiting run's own deadline (#987)

- It dead-lettered every run waiting longer than `FLOW_WAIT_TIMEOUT_MINUTES`, even one whose `wait_deadline` (from a
  flow's `wait_timeout_minutes`) was still ahead. It now leaves those, and the runs `await_event_for` resumes, alone.


## 2.38.0 — 2026-11-18

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.38.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No ui-kit or aindy-sdk release. No runtime
route, scope or default changed.

- **★ SQLAlchemy 2.1.8: fix your own engines in the same change as the pin.** On 2.1 a bare `postgresql://` means
  psycopg 3, which nothing installs. The runtime's own engines name psycopg2 for you; **any engine your code creates
  from `DATABASE_URL`** (Alembic `env.py`, entrypoint and deploy scripts, inline CI Python) fails with
  `No module named 'psycopg'` until it does too. Wrap the URL in `AINDY.config.normalize_database_url` (new in 2.38.0)
  or write `postgresql+psycopg2://`. Leave `psycopg2.connect(...)` (libpq) calls on the bare URL.

### Changed — SQLAlchemy 2.1.8, staying on psycopg2 (DEC-134) (#981)

- **SQLAlchemy 2.0.52 → 2.1.8.** 2.1 changed the default PostgreSQL driver for a bare `postgresql://` URL from
  psycopg2 to psycopg 3, which this package does not install. The bump therefore failed on every PostgreSQL
  deployment until the URL named its driver.
- **Operators change nothing.** The runtime now rewrites a bare `postgresql://` in `DATABASE_URL` to
  `postgresql+psycopg2://` where it creates each engine (`AINDY.config.normalize_database_url`), including Alembic's.
  `settings.DATABASE_URL` still reads as you wrote it. A URL that already names a driver is left alone, so
  `postgresql+psycopg://` still means psycopg 3, which you would have to install yourself.
- **★ Before upgrading: your own engines.** SQLAlchemy reaches you through this package's pin, so any engine
  *your* code creates from a bare `postgresql://` (your Alembic `env.py`, deploy scripts, test fixtures) fails
  on 2.1 with `No module named 'psycopg'`. Pass each URL through
  `from AINDY.config import normalize_database_url`, or write `postgresql+psycopg2://` in it. Do this before
  the upgrade reaches a deploy that runs your migrations.
- Also in 2.1, the ORM session now autoflushes before raw `text()` queries as well, so pending ORM writes reach
  the database before such a query runs. See SQLAlchemy's 2.1 migration notes for the rest (none of the other
  listed changes touch the runtime's models).


## 2.37.0 — 2026-11-17

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.37.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No ui-kit or aindy-sdk release. Nothing
changes for a deployment that doesn't use the new dependency.

- **New public auth dependency `get_activity_caller`** (FR-70, DEC-133): an app route that ingests the caller's own activity can now admit the user's watcher key. Use it instead of `get_current_user`, never beside it.

### Added — `get_activity_caller`: an app route can admit the user's watcher key (FR-70, DEC-133) (#978)

- **New public auth dependency, `AINDY.services.auth_service.get_activity_caller`,** for an app route that ingests the
  caller's own activity. It takes a signed-in session, or an `X-Platform-Key` holding `watcher.signals` or
  `platform.admin`, including the watcher-only key a user mints at `POST /watcher/keys`. Before, that key was refused
  on every route except `/watcher`, and app code had no public way to opt in. An unattended client on a user's
  machine therefore needed an ordinary platform key, which reaches almost every app route from a file on disk.
- The watcher-only key is still refused everywhere else (DEC-117). Its reach grows by exactly the routes that name
  this dependency.
- **Narrower than a session:** a key without one of those scopes is refused there, even one `get_current_user` would
  take. It never takes the shared `X-API-Key`: the caller is always a user. The principal has `get_current_user`'s
  shape (`sub` is the user id).
- Use it **instead of** `get_current_user`, not beside it: `enforce_api_key_scope` resolves through
  `get_current_user`, so a route that adds one refuses the watcher key again.
- The `/watcher` routes now resolve keys through the same rule; their behaviour is unchanged.


## 2.36.1 — 2026-11-16

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.36.1.md`.
**Security patch: rebuild the image.** No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged).
No runtime behaviour, route, scope or default changed. No ui-kit or aindy-sdk release.

- **★ `dnspython` 2.9.2** (CVE-2026-128089 / GHSA-vvf4-9x63-8xvv, high). Exposure nil in practice, but every pip-audit flags a 2.36.0 image. Drop any audit ignore you added for it.
- **`python-dateutil` 4.0.0**: `isoparse` now refuses numeric fields that are not exactly the expected digits (`2014- 4-21`, `20200728121240`). The runtime does not import it; check your own `isoparse` callers.

### Fixed — `dnspython` 2.9.0 → 2.9.2 for CVE-2026-128089 / GHSA-vvf4-9x63-8xvv (FR-69, #975)

- `dns.rdata.from_text()` did not bound a WKS record's service number, so crafted zone-file text
  allocated memory without limit (high, availability only). The exact pin held every downstream
  install on 2.9.0: the app could not constrain past it and carried an audit ignore (its FR-69).
- The runtime's exposure is nil in practice: nothing in `AINDY/` imports `dns`, and pymongo uses
  only dnspython's resolver (wire format, for `mongodb+srv`), never zone-file text. Still an exact
  pin: DEC-102's range exception is for the CA bundle only.

### Changed — dependency batch of 2026-11-16 (#975)

- Runtime pins: `python-dateutil` 3.0.0 → 4.0.0 (requires Python >= 3.11, which this package
  already does; drops its `six` dependency; `isoparse` is stricter about numeric fields; nothing in
  `AINDY/` imports it), `idna` 3.19 → 3.20 (Unicode 18), `regex` 2026.9.29 → 2026.11.9, `tzlocal`
  5.4.4 → 5.4.5.
- Native crate: `cc` 1.11.1 → 1.11.2, `uuid` 1.29.1 → 1.29.2. Platform UI (dev): `vite` 8.3.6 →
  8.3.8, `@vitejs/plugin-react` 6.2.1 → 6.3.0, `postcss` 8.5.32 → 8.5.33.
- `SQLAlchemy` stays on 2.0.x: 2.1 resolves a bare `postgresql://` URL to psycopg 3 rather than the
  `psycopg2` this package ships, so engine creation fails on PostgreSQL. Deferred under
  DEP-UPGRADE-DEFERRED-1.


## 2.36.0 — 2026-11-11

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.36.0.md`.
No schema step (Alembic `0022`, contract `2026-11-09`, both unchanged). No ui-kit or aindy-sdk release.

- **★ Run `aindy-runtime memory backfill-paths` once** (dry run first, then `--yes`). It rewrites stored memory paths whose last segment is not the node's id (FR-67, DEC-131). Ids never change; the old address stops resolving.
- **`memory.write` now refuses a `path` that names its own last segment** (`failure_class: invalid`). Pass `/memory/{you}/{namespace}/{type}`; the id is assigned.
- **Behind an HTTPS proxy, set `FORWARDED_ALLOW_IPS` on `mcp-server`** to the proxy's network (FR-68, DEC-132), or the consent page's rate limit is one bucket for everyone.
- **nodus-lang 5.16.0**: column numbers in a script's error messages change.

### Fixed — a memory node's path now ends with its own id (FR-67) (#957)

- **A node written through `sys.v1.memory.write` is now stored under the id its path names.** Paths are documented as `/memory/{tenant}/{namespace}/{type}/{node_id}`, but the write resolver minted a UUID for the leaf and dropped it, and the row was stored under a different one. Reading by path worked. Taking the id from the path, as an MCP client did, gave an id that did not exist. `MemoryNodeDAO.save` now takes the row id from the path's leaf, so this holds for every writer (DEC-131).
- **Changed: `memory.write` refuses a `path` that names a leaf** (`failure_class: invalid`). Name the namespace and type (`/memory/{you}/{namespace}/{type}`); the id is assigned. Before, the caller's leaf was stored as given under a row with another id. No runtime or known app caller passes one.
- **`aindy-runtime memory backfill-paths` also repairs nodes written before this fix.** It rewrites each stored path whose last segment is not the node's id so that it ends with the id. **Ids never change.** The old address stops resolving. Like before, it is a dry run unless `--yes`. A stored path that isn't an address is counted and left alone.

### Added — guidance for the MCP consent page behind a proxy (FR-68) (#958)

- **Behind an HTTPS proxy, set `FORWARDED_ALLOW_IPS` on the `mcp-server` process to the proxy's address or network.** The consent page limits sign-in attempts per client address. Behind a proxy, every request comes from the proxy, so without this everyone shares one bucket, and ten bad sign-ins a minute from anyone lock the owner out of connecting a client. This is uvicorn's own setting (IPs and CIDRs); the runtime adds none of its own (DEC-132). Never set it to `*` on a server clients can reach directly. See `docs/runtime/MCP_INTEGRATION.md`, "OAuth for `/mcp`".

### Changed — nodus-lang 5.16.0 (#959)

- **Error columns in a Nodus script's errors and stack traces change** (nodus #921). An error raised by a call used to point at the call's last argument; it now points at what is called (`len` in `len(...)`). Lines are unchanged. Anything that parses the column out of a failed run's error will see new numbers.
- **A Nodus rebuild that re-runs a top-level effect now warns** (`StagedFlipWarning`, nodus #917), and nodus 6.0.0 will refuse it. The runtime never asks Nodus to rebuild a run (it re-drives runs itself), so this reaches us only through a guest's own `resume_workflow`. No script in this repo or the app does that, or uses `checkpoint`, whose rules also changed.
- Also in 5.16.0, opt-in and unused here: durable coroutines (`durable_spawn`), a faster dispatch loop (~1.6x on CPython), and `nodus workflow resume`/`replay` exiting 1 on failure. Not a security release.
- Bumped at all three sites: `pyproject.toml`, `AINDY/requirements.txt`, and both CI install steps. `nodus-mcp` is unchanged (`>=0.1.6`, current).


## 2.35.0 — 2026-11-10

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.35.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current. Pairs with `aindy-sdk` 1.2.1 (the watcher's half of FR-65; 1.2.0 breaks a launcher that replaces `classifier.classify`).

- **★ Schema step: Alembic `0022`** (`mcp_oauth_clients`, `mcp_oauth_grants`), schema contract `2026-11-09`. A bare `bootstrap-schema` exits `3`; run `bootstrap-schema --reconcile` once. It only adds two tables.
- **★ An MCP server that exposes a syscall not registered with `read_only=True` refuses to start without `AINDY_MCP_SERVER_ALLOW_WRITES`** (DEC-128). The runtime declares its own reads. An app syscall you expose that only reads must declare it, in the same change as the upgrade (`read_only=` is new in this release).
- **A platform key calling the MCP server multi-tenant is held to its scopes** (DEC-126). stdio and single-identity SSE are unchanged.
- **FastAPI 0.141 → 0.162**: a literal `null` JSON body for a non-nullable `Body(...)` parameter is now 422 (#950 below).
- New, all off by default: `mcp-server --transport http` (streamable HTTP at `/mcp`), and OAuth for it (`AINDY_MCP_OAUTH=on`).

### Changed — an MCP call made with a platform key is held to the key's scopes (DEC-126, #951)

- **Read before upgrading if you run `mcp-server` multi-tenant** (`AINDY_MCP_SERVER_MULTI_TENANT=true`) and callers use
  `X-Platform-Key`. Each call's tool must now be one the key's scopes authorize, by the map `POST /platform/syscall`
  already used (`memory.read` with `memory.read` or `memory.write`; `memory.write` with `memory.write`; …).
  `platform.admin` authorizes everything, and a capability the map doesn't list needs it.
- **Why it was wrong:** the key's owner was resolved and its scopes ignored, so a key scoped for something else could
  call any exposed tool, and the same key got different answers from MCP and `/platform/syscall`.
- A refused call returns `failure_class: permission`. A key that worked before and is now refused needs the scope added,
  or a new key minted with it.
- Session JWTs and the single configured identity (stdio, or single-identity SSE) are unchanged.

### Added — `aindy-runtime mcp-server --transport http`: streamable HTTP at `/mcp` (FR-66 phase 1, #951)

- The transport ChatGPT and claude.ai connect to. It has the same identity modes and scope rule as SSE, and is stateless,
  so it needs no sticky sessions. Built on nodus-mcp 0.1.6's `streamable_http_app()` (DEC-125); the `[mcp]` extra now
  requires `nodus-mcp>=0.1.6`.
- **It checks `Host` and `Origin` and fails closed (DEC-127):**
  - It binds `127.0.0.1` by default, where only loopback names are accepted.
  - Any other bind refuses to start unless `AINDY_MCP_SERVER_ALLOWED_HOSTS` names the public host.
  - `AINDY_MCP_SERVER_ALLOWED_ORIGINS` lists browser origins.
- **ChatGPT and claude.ai still can't connect:** their connectors send no header, so they need OAuth, which is phase 2.
  A client that can send a header (Claude Code, the SDKs) can use it now.
- **CI fails instead of skipping when the MCP stack doesn't import.** `Runtime Contracts` sets `AINDY_REQUIRE_MCP=1`,
  and `test_mcp_stack_required.py` then fails if the stack is missing. Before this, eight MCP test files could skip
  together while the job stayed green.

### Changed — the MCP server refuses to expose a write unless `AINDY_MCP_SERVER_ALLOW_WRITES` is set (DEC-128, #951)

- **Read before upgrading if you set `AINDY_MCP_SERVER_TOOLS`.** An explicit tool list could include writes
  whatever `ALLOW_WRITES` said. Now the server refuses to start, naming each one.
- A syscall counts as a read only when it is registered with `read_only=True` (new on `register_syscall`, default
  `False`). The runtime declares its ten reads. **An app syscall you expose over MCP that only reads must now declare
  it**, or a launcher without `ALLOW_WRITES` refuses to start.

### Added — OAuth for the MCP endpoint, so ChatGPT and claude.ai can add the server (FR-66 phase 2, DEC-129, #952)

- **Schema step: Alembic `0022`** adds `mcp_oauth_clients` and `mcp_oauth_grants`. Schema contract `2026-11-09`.
  Nothing reads them until `AINDY_MCP_OAUTH` is on.
- With `AINDY_MCP_OAUTH=on` and `AINDY_MCP_PUBLIC_URL=https://…`, `mcp-server --transport http` is its own OAuth
  authorization server for `/mcp`:
  - discovery from a `401`, dynamic client registration, `/authorize` with PKCE S256, `/token`, `/revoke`;
  - a server-rendered sign-in and consent page at `/oauth/consent`, which never creates an account.
- **Tokens:**
  - An access token is a 1-hour JWT under its own derived key, never valid as a session token, and held to its scopes
    like a platform key (DEC-126).
  - A refresh token lasts 30 days and rotates on every use; replaying an old one ends the grant.
  - A password change, a disabled account, or ending the grant stops them.
  - Codes and refresh tokens are stored hashed; client secrets are stored sealed.
- **Users see and end their connected apps** at `GET` / `DELETE /auth/mcp-grants`, from a signed-in session.
- **Registration is open but capped** (`AINDY_MCP_OAUTH_MAX_CLIENTS`, `AINDY_MCP_OAUTH_REGISTRATIONS_PER_HOUR`).
  `AINDY_MCP_OAUTH_CLIENTS=closed` turns it off; then register clients with
  `aindy-runtime mcp-oauth register-client`.
- **With OAuth on, `/mcp` accepts only its own access tokens** (DEC-130). Header keys still work on SSE, or over HTTP
  with OAuth off.
- `key_scopes_authorize` takes `exact_capability=` (default off): an OAuth grant may name a tool's capability as its
  scope when no runtime scope covers it. Platform keys are unchanged.
- FR-66 stays open until a real claude.ai connector and a real ChatGPT connector each read a memory node (D7).

### Fixed — a bad memory path is refused as `invalid`, not `transient` (FR-66 side note, #947)

- A memory read, list, tree or search with a path outside `/memory` (`/`, say) was refused correctly, but the
  envelope said `failure_class: "transient"`, so an MCP client was told to retry a call that can never succeed.
  The dispatcher classified a handler's exception by its message, which matched nothing in the fallback table.
- The dispatcher now keeps a `failure_class` the exception declares, the convention the tool seam already
  followed (RETRY-CLASSIFY-1). `normalize_path` raises `InvalidMemoryPath`, a `ValueError` declaring `invalid`,
  so every existing `except ValueError` still catches it and `GET /platform/memory` still answers 400. An
  exception that declares nothing is classified as before.

### Fixed — `GET /watcher/signals` filters by the types `POST /watcher/signals` stores (FR-65, #947)

- The query service kept its own signal-type list, which had drifted: filtering by `focus_achieved`,
  `context_switch` or `heartbeat` answered 422, while `app_focus`, `app_switch` and `idle_detected`, which the
  ingest route refuses, were allowed. Both now read `AINDY.watcher.constants.VALID_SIGNAL_TYPES`.
- The rest of FR-65 (idle detection, `session_ended` on stop, the focused-seconds sum) is the `aindy-sdk`
  watcher's. Its first ask, sending a per-user key as `X-Platform-Key`, shipped in `aindy-sdk` 1.1.0.

### Changed — dependency batch of 2026-11-09 (#950)

- Runtime pins (`pyproject.toml` and `AINDY/requirements.txt`): `fastapi` 0.141.1 → 0.162.0, `pydantic` 2.14.2 → 2.14.3,
  `anyio` 4.15.1 → 4.16.0, `jiter` 0.17.0 → 0.19.0 (drops Python 3.10; this package requires >= 3.11),
  `pytest-asyncio` 1.4.0 → 1.4.1.post1 (test only).
- ★ **FastAPI 0.162 is 42 releases, several with breaking changes, and it reaches every app on this runtime.**
  - Unknown keyword arguments to `Query`, `Path`, `Header`, `Cookie`, `Body`, `Form`, `File` and `FastAPI()` now raise
    `TypeError` at import (0.145, 0.155). None in this repo or the app's.
  - A JSON body that is literally `null` for a non-nullable `Body(...)` parameter is now 422, not its default (0.151).
    Here that is `POST /client/error`, `POST /client/vitals` and `PUT /provider-keys/{provider}`, which all expect an
    object; an empty body still gets the default.
  - FastAPI's own OpenTelemetry exporter setup is opt-in (0.143). The runtime builds its own provider and exporter
    (`platform_layer/otel.py`), so nothing changes here; an app that relied on FastAPI reading `OTEL_*` must set
    `FASTAPI_OTEL_AUTO_CONFIGURE=true`.
  - `FastAPI(root_path=...)` is deprecated (0.146); validation errors for header models name the HTTP header (0.152);
    form fields changed how omitted booleans, empty strings and empty file inputs are read (0.147–0.150, 0.162).
- Native crate: `uuid` 1.29.1, `cc` 1.11.1. Platform UI: `vite` 8.3.6, `tailwindcss` and `@tailwindcss/postcss` 4.3.5,
  `@vitejs/plugin-react` 6.2.1 (dev).
- None is a security fix; no open Dependabot alerts at the time of the batch.

### Added — MCP grant audit events and a Connected Apps panel (FR-66) (#953)

- **Each MCP OAuth grant is now recorded when it is made and when it ends.** Before this, a grant left only log lines, so nothing durable showed who connected which app, or why a connection ended.
  - `mcp_grant.created` is written on consent.
  - `mcp_grant.revoked` is written when a grant ends, with a `reason`: `user`, `client`, `superseded`, `refresh_replay` or `account_changed`.
  - The payloads hold ids, the client, scopes and the reason. They never hold a code, a token or a secret.
- **The platform console has a Connected Apps panel** (`/platform/connected-apps`). It lists the signed-in user's connected MCP apps and can end one, which stops its tokens within seconds. Until now, a user could see or end a connection only by calling `/auth/mcp-grants` directly.


## 2.34.0 — 2026-11-08

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.34.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ Run `aindy-runtime events backfill-call-users` once (dry-run, then `--yes`).** Outbound-call events written before this release have no user, so a per-user trace graph drops them and every edge through them. It fills only traces that belong to one user.
- **`memory backfill-paths --yes` now works** (it failed on its first write in 2.31.6–2.33.0). If you couldn't run it, run it now.
- **A failing runtime syscall handler no longer rolls back the session its caller passed in** (DEC-124); it rolls back only its own work.
- **No migration.** Alembic head stays `0021`, schema contract `2026-11-08`.

### Fixed — `memory backfill-paths --yes` failed on its first write; a refused user key came out of `chat_completion` as a plain `LLMCallError` (FR-62, FR-63, #930)

- **FR-62: every database CLI command now loads the model registry first.** A fresh `aindy-runtime` process had not imported `users` or `system_events`, so the first flush of a memory node failed resolving its foreign keys (`could not find table 'users'`), and nothing was written. The dry run only counts, which is why it worked. The fix covers all seven commands that reach the database, not just the reported one; `bootstrap-schema` already loaded the registry. The test now runs the command in a new interpreter, which is the only way to see it.
- **FR-62: a writing backfill run reports `would_fill`** as what it found to do. It was set to 0 after writing, which read as "nothing was found".
- **FR-63: `ProviderKeyRejected` and `ProviderKeyRequired` pass through `chat_completion` and `chat_completion_deepseek` as themselves.** Both helpers unwrap any `LLMCallError` that has a cause, for older callers that catch the provider's own exception; that unwrapped the rejection into the inner call error and left the two causes pointing at each other. Other errors unwrap as before. A refused key is still never retried.

### Fixed — outbound-call events record whose call they were, and old ones can take their trace's user (FR-61, DEC-123, #931)

- **New `external.call.*` events name the caller.** Only the agent planner passed a user to `perform_external_call`, so the embedding job's model calls, and any call site that passed none, were written with no user. FR-60's per-user trace graph drops such events and every edge through them: on the app's largest trace, 583 edges unscoped became 291 scoped, because the embedding call was the hub. An event now takes the call site's `user_id`, else one attributed with `external_calls_attributed_to(...)`, else the current request's caller. The embedding job attributes its call to the node's owner, read before its pre-call commit so no transaction stays open through the call.
- **New one-time command: `aindy-runtime events backfill-call-users`** (dry-run unless `--yes`). It gives old outbound-call events their trace's user, **only in a trace whose other events all belong to one user**; a trace with no user or with two is left alone. FR-60's rule is unchanged.
- **`count_key_source(provider, source)`** is the public name for counting whose key paid when a call site resolves a key itself (`resolve_provider_key`). `_count_key_source` stays as an alias, because the app's FR-59 phase 3 imports it.

### Fixed — a flow node that runs out of retries fails the run with its last error, not only a count (FR-64, #932)

- A node that kept answering `RETRY` failed its run with `Node <name> failed after N retries` and nothing else, so a handler's message never reached the route. The app's Genesis node maps a syscall error to `RETRY`; a missing provider key's "Add it in Settings" became a generic 500. The run's `result.error` now ends with the node's last error: `Node <name> failed after N retries: <error>`. A `RETRY` with no error keeps the old message.
- FR-64's other report, the run "disappearing", does not happen on a real session: the runner commits the `FlowRun` when it starts, and a handler that rolls back the caller's session cannot remove it. It reproduces only where the app's and the test's sessions share one outer transaction, so the runner's commit is not a commit. Measured on PostgreSQL both ways.

### Fixed — a runtime syscall handler that fails no longer rolls back its caller's session (DEC-124, FR-64, #933)

- When a write handler (`memory.write`, `memory.link`, `memory.delete`, `event.emit`, `agent.ensure_initial_run`) ran on a session its caller passed in (`metadata["_db"]`, as flow nodes and the memory routes do) and failed, it rolled back the caller's whole session. That discarded whatever the caller had not committed yet, against the handler's own contract. Under a test fixture that holds the app's and the test's sessions in one outer transaction it also erased the caller's `FlowRun`, which is how FR-64 was found.
- Now the handler puts its work in a savepoint and rolls back only that. Success is unchanged.
- **Still rolls back everything:** an app handler that calls `rollback()` on the session itself, and `MemoryNodeDAO.save()` on a database error. A savepoint can't stop a session-level rollback.

## 2.33.0 — 2026-11-08

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.33.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **pgvector 0.4.2 → 0.5.1.** A stored embedding reads back as a `list`. Nothing else in the runtime depended on the old type, and numpy keeps its own pin.
- **No answer changes on upgrade.** Memory expansion's similar half is behind `AINDY_MEMORY_EXPAND_SIMILAR`, which is **off** (DEC-122); it is planned to default on in the next release.
- **No migration.** Alembic head stays `0021`, schema contract `2026-11-08`.

### Changed — pgvector 0.5.1; memory expansion's similar half can be switched on, and is off (MEM-EXPAND-DEAD-1, #927)

- **pgvector 0.4.2 → 0.5.1.** A stored embedding now reads back as a `list`, not a `numpy.ndarray`. That type is why the similar half of `MemoryNodeDAO.expand()` returned `[]` on every call it has ever made: its guard accepts only a `list`. numpy stays installed through its own pin.
- **`AINDY_MEMORY_EXPAND_SIMILAR` (default off, DEC-122)** gates that half, so taking the dependency changes no answer. When off, expansion's similar list is `[]` as before, and it no longer fetches each node to find that out. It is planned to default on in the next release. Affects `POST /memory/nodes/expand` and recall with `expand_results: true`.
- **`AINDY_MEMORY_EXPAND_MIN_SIMILARITY` (default 0.75):** with the half on and no floor, it also returned an unrelated node, measured on PostgreSQL. An unrelated pair scores 0.5 on that scale.
- **Cheaper:** `find_similar()` no longer runs two `count()` queries that fed only a debug line, so every recall with a query issues two fewer queries. With the half on, expansion costs 1 + n queries (it was 4n), held by `test_work_budget.py`.
- The Python fallback no longer truth-tests a stored embedding, which raised on an `ndarray`.

## 2.32.0 — 2026-11-08

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.32.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ Schema step: Alembic `0021` adds `user_provider_keys`** (contract `2026-11-08`). On an existing database `bootstrap-schema` exits 3 until run once with `--reconcile`, which adds the table and stamps `0021`, as CI observed upgrading from 2.31.6.
- **★ Users can store their own provider keys** (FR-59, DEC-121), encrypted and write-only. **Off by default:** with `AINDY_PROVIDER_KEYS` unset, every call still pays with the server's keys.
- `AINDY_PROVIDER_KEYS=per_user` needs a master key (`AINDY_SECRET_PROVIDER_KEY_ENCRYPTION_KEYS`), or startup refuses.

### Added — per-user provider keys, phase 1: the encrypted store, its routes and the resolver (FR-59, #922)

- **Schema step: Alembic `0021` adds `user_provider_keys`** (schema contract `2026-11-08`). An upgraded stack takes the bootstrap-schema exit-3 path once. On a blank database the migration skips the table and `create_all` builds it.
- **`GET`, `PUT` and `DELETE /auth/provider-keys/{provider}`:** a signed-in user sets, replaces, deletes and lists their own keys for `openai`, `anthropic`, `deepseek`, `azure_openai` and `perplexity`. A list shows the last four characters, never the key, and no route returns a stored key. Session only: an API key gets 403.
- **Encrypted with AES-GCM, bound to the user and the provider.** The master key is the secret `provider_key_encryption_keys` (`AINDY_SECRET_PROVIDER_KEY_ENCRYPTION_KEYS` in the env backend). It's a comma-separated list where the first key seals and every key opens; `aindy-runtime provider-keys rotate` re-seals stored keys with the first. It is never derived from `SECRET_KEY`.
- **Nothing pays with a stored key yet.** `AINDY_PROVIDER_KEYS` defaults to `server`, and no model call resolves through the store until phase 2. With `per_user` set and no master key, startup refuses.
- **Action for operators:** none for upgrading. To prepare for `per_user`, set a master key first. Without one, `PUT` answers 503 and stores nothing.

### Added — per-user provider keys, phase 2: a user's own key pays for the planner (FR-59, #923)

- **`get_llm_client_for_user(provider, user_id)`** returns the client whose key should pay. With the server's key it is exactly today's client. With a user's own key it is a separate client with **its own circuit breaker**, so a user's revoked key can't open the breaker everyone else shares. Clients are cached by key fingerprint, never the key, in a bounded cache.
- **The agent planner pays with the run's user's own key** in `per_user` mode. A non-operator without a key gets `ProviderKeyRequired`, and the run fails with that message instead of spending the operator's key. In `server` mode the planner is unchanged.
- **A key the provider refuses (401) raises `ProviderKeyRejected`**, a subclass of `LLMCallError`, naming the provider and the last four characters. It is never retried on the server's key.
- **Whose key paid:** a new counter, `aindy_llm_key_source_total{provider,key_source}`, plus `key_source` on the planner's `external.call.*` events. No existing metric's labels change.
- **Audit:** `provider_key.set` and `provider_key.deleted` system events carry the provider and hint, never the key, and are retained as audit.

## 2.31.6 — 2026-11-08

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.31.6.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ Run `aindy-runtime memory backfill-paths` once (dry-run, then `--yes`).** Older memory nodes have no stored path, so the path tools can't see them.
- **★ `GET /db/verify` now needs an operator.** A caller with only the shared `AINDY_API_KEY` gets 401.
- **New setting `AINDY_REGISTRATION`:** `closed` stops new accounts. The default is `open`.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.

### Fixed — memory nodes saved without a path can be found by path (#917)

- **Most memory nodes had no stored path, so `memory.tree`, a wildcard `memory.list` and `walk_path` could not find them.** Those filter on the stored column, while every reader was shown a path derived on the fly. On the app's stack 1,371 of 1,397 nodes were affected. `MemoryNodeDAO.save` now stores that same derived path, `/memory/{user}/_legacy/{memory_type}/{id}`, for an owned node written without one. Nothing a caller has seen changes, except that the path tools now find the node. A node with no owner still has no stored path.

### Added — `aindy-runtime memory backfill-paths` (#917)

- **Action for operators:** run `aindy-runtime memory backfill-paths` once after upgrading. Without `--yes` it only reports how many nodes would get a path. With `--yes` it stores the same derived path on older rows, committing per batch (`--batch-size`, default 500). Running it again finds nothing to do.

### Added — registration can be closed: `AINDY_REGISTRATION` (FR-57, #918)

- **`AINDY_REGISTRATION=closed`** stops `POST /auth/register` from creating accounts. It answers exactly as an open register does, with the same 202 and body after the same hashing cost, and creates and sends nothing, so it reveals nothing about which addresses have accounts. `open` is the default. Any other value counts as `closed`, and an empty value means the default. Existing accounts, login and password reset are unchanged. Invite-only registration isn't built.

### Changed — `GET /db/verify` needs an operator (FR-58, #918)

- **Action for operators:** the whole database schema used to be readable with only the shared `AINDY_API_KEY`. It now needs an admin session or a `platform.admin` key, and a shared-key-only caller gets 401. The check is on the router, so it also covers an app that mounts it at its root.

### Added — trace helpers can be scoped to one user (FR-60, #918)

- `build_trace_graph`, `detect_root_event`, `detect_terminal_events` and `calculate_trace_span` take an optional `user_id`. With it, they keep only that user's events and memory nodes, and the edges whose both ends remain. `/observability/execution_graph` passes the caller to every helper that accepts it, so the app's own helpers still work until they add the parameter. Nothing today puts two users' events in one trace, so this is defence in depth.

## 2.31.5 — 2026-11-07

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.31.5.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ A security release. nodus-lang 5.15.1** closes a path traversal a guest script could reach. Keep `NODUS_RUN_STATE_ROOT` set on every process that runs Nodus.
- **★ Someone else's agent run now answers 404, not 403.** A test asserting 403 there needs to expect 404.
- **Watch `aindy_effect_gate_outcomes_total{outcome="tenant_mismatch"}`.** It should always read 0.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.

### Fixed — nodus-lang 5.15.1, a security release (#913)

- **A guest script could read or delete a `.json` file outside Nodus's run-state directory.** `resume_workflow(id)` built the file path from the id without validating it, so an id like `../x` escaped the directory. Nodus's run-state code doesn't go through the guest's `allowed_paths`, and `resume_workflow` is in the always-allowed orchestration group, so any user who can run a Nodus script could reach it here. That's from reading Nodus's notes and our configuration; it wasn't reproduced. 5.15.1 validates every run-state id, and an invalid one reads as "not found".
- **Operators:** set `NODUS_RUN_STATE_ROOT` to a directory of its own, as `docker-compose.yml` does. Without it the state root is `.nodus` under the server's working directory, which puts other files within reach of any future bug like this one.
- Bumped at all three sites: `pyproject.toml`, `AINDY/requirements.txt`, and the CI `Install MCP extra` step. `nodus-mcp` is unchanged (`>=0.1.4`; 0.1.5 is current).

### Changed — someone else's agent run answers like a missing one (#912)

- `GET /coordination/runs/{id}/children` and the runtime's agent-run lookups (`get_agent_run_runtime`, `list_agent_run_steps_runtime`, `list_agent_run_events_runtime`) answered **403** for a run that exists but isn't yours and **404** for one that doesn't exist, so the difference revealed which run ids are real. Both now answer **404** with the same detail. An app route built on these, such as `GET /apps/agent/runs/{id}`, changes the same way.

### Fixed — the effect ledger checks a slot's tenant (#912)

- The ledger's key never included the tenant, so if two tenants' scopes ever collided, one would be handed the other's cached result. No such collision is known, because every scope has been owner-bound since 2.31.2. The ledger now refuses a slot recorded for another tenant, and the caller runs without the gate or refuses under `AT_MOST_ONCE`, as it does for any ledger failure. It's counted as `aindy_effect_gate_outcomes_total{outcome="tenant_mismatch"}`, which should always read 0. Rows with no recorded tenant behave as before.

## 2.31.4 — 2026-11-07

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.31.4.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ A security release. Upgrade promptly if more than one user can sign in.** A later advisory will carry the details.
- **★ A webhook subscription made with a non-admin key stops receiving other users' events, and events with no user.** Details below.
- **★ Replacing a script or workflow someone else registered now answers 403.** Something with no recorded owner can only be replaced by an operator.
- **★ Per-user watcher keys.** Don't install `AINDY_API_KEY` on a user's machine: it can act for any user.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.

### Changed — webhooks, shared script names and shared workflow names now have owners (#907)

- **Webhooks:** a subscription now receives only the events of the user who created it. An admin's subscription still receives every tenant's, and so does one with no creator, such as a manifest's. It was wrong that delivery looked at the event type alone. **Check after upgrading:** a subscription created through a non-admin key stops receiving other users' events, and events with no user.
- **`POST /platform/nodus/upload`:** `overwrite` now replaces only your own script, otherwise 403 `script_not_owned`. An operator can still replace any. A script found only on disk now counts as existing, where it used to read as free after a restart. It has no recorded uploader, so only an operator can replace it.
- **`POST /platform/nodus/flow`:** registering a name that someone else holds now answers 403 `workflow_not_owned`. It always replaced the workflow before. A workflow with no creator, such as a plugin's or one registered before this release, can only be replaced by an operator. New registrations record their creator, and that survives a restart.

### Fixed — `/client/error` and `/client/vitals` attribute a report to its session (#907)

- These routes accept reports with no authentication, and they used the `user_id` in the body as the event's owner. The owner now comes from a valid session, and a report without one has no owner. Reports with a missing or bad token are still accepted, so errors during login are still captured.

### Added — per-user watcher keys (#908)

- `POST /watcher/keys` lets a signed-in user mint a key with the new `watcher.signals` scope, and `GET` and `DELETE /watcher/keys` list and revoke their own. It takes a session, so one key can't mint another.
- `/watcher/signals` now accepts that key in `X-Platform-Key`. The signals belong to the key's owner, and naming another user answers 403 `TENANT_VIOLATION`.
- A key holding only `watcher.signals` works on the watcher routes and nowhere else, because it lives on a user's machine and any user can mint one. It is refused everywhere a platform key is resolved, including MCP.
- **Action for operators:** `X-API-Key` still works and can still name any user, so it stays a service credential. If a user's machine holds the deployment's `AINDY_API_KEY` for the watcher, give that user a key from `/watcher/keys` and rotate the shared one. The client needs the matching `aindy-sdk` release to send the new header.

## 2.31.3 — 2026-11-07

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.31.3.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ A security fix. Upgrade promptly if more than one user can sign in.** A later advisory will carry the details.
- **★ Five `/apps/coordination/agents*` routes now answer 403 to non-operators.** Details below.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- No scope, env-var, schema or dependency-pin change.

### Changed — the agent registry's routes now need an operator (DEC-114, #903)

- **Read before upgrading if anything calls `/apps/coordination/agents*` with a non-admin login.** `GET /agents`, `GET /agents/status`, `POST /agents/register`, `POST /agents/{id}/heartbeat` and `DELETE /agents/{id}` now answer 403 unless the caller is an admin session or holds a `platform.admin` key.
- The registry has no owner, so any signed-in user could read every agent's state, change any agent, or add one that delegation would rank.
- `GET /coordination/graph` stays open. A non-operator now sees only the agents in their own events.
- The other coordination routes are unchanged, and so are the runtime's own self-registration and delegation ranking.

## 2.31.2 — 2026-11-07

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.31.2.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ A security fix. Upgrade promptly if more than one user can sign in.** A later advisory will carry the details.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- No route, scope, env-var, schema or dependency-pin change.

### Fixed — identity now comes only from authentication at every step of a call (DEC-113, #900)

- **Upgrade promptly if more than one user can sign in.** A later advisory will carry the details.
- **Check your code if it calls `sys.v1.job.submit`, `sys.v1.flow.run`, `sys.v1.flow.execute_intent` or `sys.v1.nodus.execute`.** A `user_id` inside `payload`, `initial_state`, `intent_data` or `input_payload` that differs from the caller is now refused with `TENANT_VIOLATION`. Scripts are always refused. In-process callers follow `AINDY_PAYLOAD_IDENTITY_DISPATCH`, so `observe` makes them count-only.
- `call_tool` in a Nodus script now needs a capability token issued for that run and user. A token that has only expired still replays recorded steps, and `execute_tool` still refuses it before any tool runs.
- A flow node uses an `agent_run_id` from its state only if the caller owns that run. Otherwise it ignores it, with a warning.
- `require_execution_unit` no longer reuses another user's unit, and returns `None` instead. `POST /apps/memory/nodus/execute` units now have a per-user source id. Rows written before this release keep their old id, and a repeated task gets a new unit.
- A user id that isn't a valid UUID now reads nothing on owner-only memory reads, where it used to get no owner filter. Calls with no user at all are unchanged.

## 2.31.1 — 2026-11-06

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.31.1.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ On an MCP server with `AINDY_MCP_SERVER_ALLOW_WRITES`, `sys.v1.memory.delete` now really hard-deletes**
  (DEC-112). Every call used to be refused. Any syscall named in `AINDY_MCP_SERVER_TOOLS` also becomes callable,
  whatever its capability is called, so check that list. A read-only default server gains only three reads.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- **★ If you have more than one user: `memory.trace` could return another user's node** (`MEM-TRACE-SCOPE-1`).
  Fixed here. The entry below has a query that shows whether it could ever have fired on your stack.
- No route, scope, env-var, schema or dependency-pin change.

### Fixed — `causal_trace` could return another user's memory node (`MEM-TRACE-SCOPE-1`, #897)

- **Read before upgrading if your deployment has more than one user.** `sys.v1.memory.trace` and `GET /platform/memory/trace` scoped their first lookup to the caller, and every hop after it to nobody. A node whose `source_event_id` matched another user's `root_event_id` returned that user's node, content included. Each hop is now scoped the same way as the first.
- We reproduced this with seeded rows. We have not seen it happen, and found no way for a caller to set those ids through `sys.v1.memory.write`, but we have not audited every writer. To see whether it ever could have fired, run: `SELECT count(*) FROM memory_nodes a JOIN memory_nodes b ON a.source_event_id = b.root_event_id AND a.user_id <> b.user_id;`
- A chain now stops at the first event with no node of the caller's, so a trace may be shorter than before. Only chains that crossed users change.

### Fixed — MCP tools get the capability their syscall declares; three default tools were always refused (`MCP-GRANT-1`, DEC-112, #896)

- **Read before upgrading if you run `aindy-runtime mcp-server` with writes on or a custom allowlist.** With `AINDY_MCP_SERVER_ALLOW_WRITES`, `sys.v1.memory.delete` now really hard-deletes; until now it was refused on every call. Any other syscall named in `AINDY_MCP_SERVER_TOOLS` whose capability differs from its name also starts working, including app syscalls. Check that list. A server on the read-only default gains only the three reads below.
- `sys.v1.memory.search`, `.tree` and `.trace` were refused on every MCP call. The server inferred the grant from the name (`memory.search`), and they declare `memory.read`. They were in its own default list, and the test mocked the dispatcher, so it never reached the check.
- Each tool still holds exactly one capability, and the allowlist still decides what is exposed. Other callers of `dispatch_syscall` without `capability=` (the Nodus `sys()` seam, extension workers) still infer it from the name.
- `memory.tree` and wildcard `memory.list` work now but may return little: nodes written by memory capture have no stored path (`MEM-PATH-NULL-1`, open). `memory.read` with a query or tags does not need one.

## 2.31.0 — 2026-11-04

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.31.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ `sys.v1.agent.undo` now really reverses effects, which deletes memory nodes** (DEC-108, DEC-109).
  It was a no-op until now. It has no HTTP route, so this reaches you only if your own in-process code
  calls it, or you exposed it through `AINDY_MCP_SERVER_TOOLS`.
- **A failed verification changes nothing by default** (DEC-110). The Verifier lists what it could
  reverse. `AINDY_VERIFY_FAILED_AUTO_UNDO=1` makes it delete; leave it off (`SOAK_REGISTER.md` row 8).
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- No route, scope, schema or dependency-pin change. One new env var, default off.

### Fixed — `sys.v1.agent.undo` now finds and reverses real effects, so it can delete memory (#891)

It has been a no-op since it shipped. It now deletes the memory nodes a run wrote.

- Undo selected effects by `EffectRecord.execution_id`, and nothing wrote that column, so it returned an empty summary for every run and no compensator, first-party or consumer, ever ran. The tests seeded the column by hand. The ledger now links each effect to its execution unit (DEC-108). No schema change.
- Consumer `compensate=` hooks are now reachable. They run in a savepoint on undo's session, and `context` carries that session and the owner. A hook must flush, and never commit or roll back.
- `sys.v1.memory.write` now has a compensator. It deletes the node, and refuses if the node changed or has edit history, a link or a trace membership (DEC-109).
- Effects recorded before this release stay invisible to undo unless they re-run. Effects with no ledger row, including default Nodus guest memory writes, are not seen; an empty summary does not mean the run had no effects.
- Each effect the gate reserves costs one more query.

### Changed — the Verifier reports what it could reverse instead of claiming to roll back (#891)

- On `VERIFY_FAILED` the agent event now lists `reversible`, and nothing is changed. The rollback it described never did anything, and fixing undo would have made it delete memory automatically. `AINDY_VERIFY_FAILED_AUTO_UNDO=1` opts in (DEC-110).

### Fixed — `Upgrade Path Guard` failed on a PR pushed just after a release (#889)

- The guard reads the newest version from PyPI's JSON API and installs it through the simple index,
  which can lag for minutes after a publish. In that window it failed with `No matching distribution
  found` before any schema step, so a red guard said nothing about the upgrade path.
- It now retries the install up to 10 times, 30 s apart, and still fails if the version never resolves.


## 2.30.0 — 2026-11-04

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.30.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ A default changes: memory recall uses its own session** (DEC-106). Recall no longer sees the
  caller's uncommitted writes, and each recall takes a second pooled connection for the read. If you
  already set `AINDY_MEMORY_RECALL_OWN_SESSION=true`, nothing changes. To keep the old behaviour, set it
  to `false`. **A blank value used to mean off and now means on.**
- **One optional command**, if you ran an earlier release with the scheduler on:
  `aindy-runtime jobs settle-stale-units` (reports only), then `--yes`. It closes execution units the
  stale cleanup left `pending` before 2.29.2.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- No route, scope, schema or dependency-pin change. One new CLI group, `jobs`.

### Changed — memory recall uses its own session by default (#885)

- `AINDY_MEMORY_RECALL_OWN_SESSION` defaults ON (DEC-106). Recall ran on the caller's session, which
  left it inside a transaction that the flow runner then held across node execution. Recall now takes
  its own short-lived session.
- ★ **What changes:** recall no longer sees the caller's uncommitted writes, and each recall takes a
  second pooled connection for the length of the read. If your pool is tight, watch
  `aindy_db_pool_checkedout` and `aindy_memory_recall_failures_total` after upgrading.
- Only `0` / `false` / `no` / `off` disable it. A blank value used to mean off and now means on.
- The evidence is one stack's: the counter read 0 at every stage from 2026-10-02 to 10-09, over 405
  recalls, with no pool exhaustion. No agent ran in that window.

### Added — `aindy-runtime jobs settle-stale-units` closes units the stale cleanup stranded (#886)

- Before 2.29.2, the stale-log cleanup failed a job row and left its execution unit `pending` forever.
  One stack had 2,387. They hold no admission slot, but they skew unit counts by status.
- The command moves only a `job_log` unit still `pending` whose row is `failed` with the cleanup's own
  message, to `failed` (DEC-107). The job row is not changed. It reports only unless given `--yes`, and
  nothing runs on upgrade.

```bash
aindy-runtime jobs settle-stale-units        # reports only
aindy-runtime jobs settle-stale-units --yes  # settles
```


## 2.29.2 — 2026-11-03

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.29.2.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **Rebuild your image** to take `pydantic` 2.14.2, which fixes two medium validation bypasses. We
  found neither's conditions in our code or the app's; check your own models if you use
  `extra='allow'`.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- No route, scope, env var or schema change. Pins moved: pydantic, openai, pymongo, OpenTelemetry,
  pytest.

### Security — `pydantic` 2.14.2 fixes two validation bypasses; our code meets neither's conditions (#881)

- `pydantic` 2.14.1 → 2.14.2 fixes GHSA-qpmf-fgh3-ff25 (medium: extra-data keys unvalidated in JSON
  mode, for a model with `extra='allow'` and a key type on `__pydantic_extra__`) and
  GHSA-3r8g-cqwr-jr29 (medium: an aliased `TypedDict` or dataclass field overwritten by an unvalidated
  value, when extra data is allowed).
- **Exposure: none found in our code or the app's.** Neither repo has `extra='allow'`,
  `__pydantic_extra__`, `extra_items` or `pydantic.dataclasses`, and the runtime declares no alias
  and never calls `model_validate_json`. This searched our own source, not every third-party
  package that uses pydantic.
- 2.14.2 also changes JSON-mode validation: a key matching only an unused alias or field name is now
  extra data, so `extra='forbid'` refuses it. The runtime's `forbid` models declare no aliases and
  are not validated in JSON mode, so nothing changes here.

### Changed — dependency batch of 2026-11-02 (#881)

- Runtime pins (`pyproject.toml` and `AINDY/requirements.txt`): `openai` 2.46.0 → 2.54.0 (openai 3
  remains deferred under DEP-UPGRADE-DEFERRED-1; 2.52.0 honours `Retry-After` delays up to two
  minutes, so a rate-limited call can wait longer), `pymongo` 4.18.3 → 4.19.0 (drops Python 3.9/3.10;
  this package requires >= 3.11), `pytest` 9.1.1 → 9.2.0 (test only).
- OpenTelemetry: `opentelemetry-api`/`-sdk`/`-exporter-otlp-proto-grpc` 1.45.1 → 1.45.2,
  `opentelemetry-instrumentation-fastapi` 0.66b1 → 0.66b2, moved together. ★ The 1.45.2 SDK enforces
  a default cardinality limit of 2000 per metric instrument; attribute sets past it are folded into
  one `otel.metric.overflow` series. This reaches only the GenAI `gen_ai.client.*` MeterProvider
  (DEC-037); the `aindy_*` Prometheus metrics are a separate registry. It also caps an incoming
  `traceparent` header at 512 characters.
- Platform UI: `react-router-dom` 7.18.4 → 7.18.5, `postcss` 8.5.31 → 8.5.32 (dev).

### Fixed — the stale-log cleanup left the execution unit `pending` and the app's mirror behind (#882)

- `_cleanup_stale_logs` failed a job row that sat `pending` for an hour and did nothing else. Its
  execution unit stayed `pending` forever, for any job type, and `job_log.written` never fired, so
  an app mirroring `job_logs` kept showing the row as `pending`.
- Now (DEC-105) the unit goes `failed` in the same commit, and the event fires per row after it.
  Units stranded before this release are not changed.

### Changed — correction (2026-11-03) to 2.29.1's FR-56 entry (#882)

- The 2.29.1 entry says stranded embedding rows hold admission slots, citing 2,387 rows on one
  stack. It was wrong. Those rows were `pending` only in the app's mirror; in `job_logs` the stale
  cleanup had failed each one an hour or two after creation, so a row held a slot only for that
  window, and `memory settle-embedding-logs` found 0. The bug and its fix stand.
- `memory settle-embedding-logs` does not take `failed` rows (DEC-105).


## 2.29.1 — 2026-11-02

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.29.1.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ Run one command after upgrading** if any deployment ran an earlier release with the
  scheduler on: `aindy-runtime memory settle-embedding-logs` (reports only), then `--yes`.
  Embedding job rows stranded `pending` count against the async admission caps until settled.
  Keep `AINDY_ASYNC_MAX_CONCURRENT_PER_USER` / `_GLOBAL` unset until it has run.
- **Rebuild your image** to take setuptools ≥ 84.1.0 in the runtime's own `Dockerfile`. A
  plain or `[mcp]` install keeps the base image's setuptools; `[security]` takes the floor.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- No route, scope, schema, env var or dependency-pin change. One new CLI subcommand.

### Fixed — embedding jobs were recorded `pending` and never run, holding async admission slots (#871)

- A memory embedding job submitted while the scheduler ran was written to `job_logs` as
  `pending` and never executed. `enqueue_embedding` passed `execute_inline_in_test_mode=False`,
  and the submit path returned on that flag before the executor. The one-minute sweep embedded
  every node anyway, so memory was complete, but the rows never closed. One live stack had
  2,387 of them, the newest `success` two weeks old.
- Those rows count against `AINDY_ASYNC_MAX_CONCURRENT_PER_USER` and
  `AINDY_ASYNC_MAX_CONCURRENT_GLOBAL`. With either cap set below the stranded count, every async
  job for the affected user (or every user) is refused with a 429.
- Now (DEC-104, FR-56): on the instance running the scheduler the sweep owns embedding and no
  job row is written. Elsewhere the job is still submitted and closes its own row. The early
  return is gone, and the sweep closes any open row for a node it embeds.

**Operator action after upgrading:** rows already stranded stay `pending` until you settle them.

```bash
aindy-runtime memory settle-embedding-logs          # reports only
aindy-runtime memory settle-embedding-logs --yes    # settles them
```

It settles only a never-started `memory.generate_embedding` row whose node is already embedded,
as `success` with `result.superseded_by: memory.embedding_sweep`, in committed batches. Rows
whose node is still pending or deleted are left alone and counted. Leave the async caps unset
until it has run.

### Fixed — 2.29.0's notes said setuptools 84.1.0 reaches every install; it reaches only `[security]` (#869)

- **Correction to the published 2.29.0 entry (2026-10-29).** The operator note "`setuptools` 84.1.0
  clears two low-severity, Windows-only advisories" holds only for installs that take the
  `security` extra. `pyproject.toml` declares `setuptools>=84.1.0` there and nowhere else, and the
  exact `==84.1.0` in `AINDY/requirements.txt` is CI's lock file. A plain `aindy-runtime` install
  (the runtime's own `Dockerfile` included) keeps the base image's setuptools. The app's container
  showed 79.0.1, which also predates the CVE-2026-59890 floor. Install `aindy-runtime[security]`
  to take it. Runtime exposure is unchanged (none on Linux); only what an image scanner reports
  differs. `APP_HANDOFF_v2.29.0.md` §2 carries the same dated correction. Reported by the app
  while it prepared its adoption.

### Fixed — the runtime image kept the base image's setuptools 79.0.1 (#870)

- The `Dockerfile` installs plain `aindy-runtime`, and setuptools's floor lives only in the
  `security` extra. So the image carried whatever setuptools `python:3.11-slim` ships (79.0.1 today), below the
  CVE-2026-59890 floor (83.0.0) and GHSA-xmj3-9gf7-h52w's (84.1.0). There was no runtime exposure:
  the runtime never imports setuptools, and both bugs are in install-time code. It is what a
  scanner of the image reports.
- The runtime stage now runs `pip install --upgrade "setuptools>=84.1.0"` after copying the
  builder's packages in. Installing it in the builder instead does not work. Copying `/install` over
  `/usr/local` leaves `setuptools-79.0.1.dist-info` beside the new one, and `pip list` still reports
  79.0.1 (checked in a throwaway two-stage build). `aindy-runtime[security]` was declined because
  that extra also installs `pip-audit` into the production image.
- This takes effect from the next image build. The floor is duplicated from `pyproject.toml`'s
  `security` extra; keep them equal.


## 2.29.0 — 2026-10-29

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.29.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ Behaviour change: the dispatcher refuses a payload `user_id` that is not the caller's.**
  In-process code that dispatches a syscall with a non-empty payload `user_id` naming another
  user now gets `TENANT_VIOLATION` (`failure_class: permission`), and the handler does not run.
  Before upgrading, read `aindy_payload_identity_mismatch_total{syscall}` on your current
  release. Any non-zero label is a call site that 2.29.0 refuses. Fix it, or set
  `AINDY_PAYLOAD_IDENTITY_DISPATCH=observe` for the rollout and remove it once fixed.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- `setuptools` 84.1.0 clears two low-severity, Windows-only advisories; there is no runtime exposure.
- No route, scope or schema change. The new env var is opt-out only.

### Changed — the dispatcher refuses a payload `user_id` that names anyone but the caller (`PAYLOAD-IDENTITY-DISPATCH-1`, DEC-103, #866)

- **Operators: read before upgrading.** An in-process `dispatch()` whose payload carries a
  non-empty `user_id` different from the context's caller now returns `TENANT_VIOLATION` with
  `failure_class: permission`, and the handler does not run. Until now the dispatcher only counted
  it (DEC-100). The three transports with an outside writer (MCP, the Nodus `sys()` seam,
  `POST /platform/syscall`) already refused it (DEC-099). This closes the same hole for every
  other caller, including code nobody has written yet.
- **Why it was wrong:** handlers read `payload["user_id"]` to decide whose data to serve, and
  the dispatcher authenticated the caller without comparing the two. So any in-process code that
  built a payload from untrusted state could act as another user.
- **Evidence for the flip:** `aindy_payload_identity_mismatch_total` read 0 over 2,289 app
  dispatches across two windows, and the app checked all 93 of its in-process dispatch sites. One
  passes `user_id` as a *filter*: `watcher_signals_list_node`, operator-only. It would be refused
  under this release; the app fixed it before adopting (A.I.N.D.Y. #506).
- **Escape hatch:** `AINDY_PAYLOAD_IDENTITY_DISPATCH=observe` restores count-only. Only that exact
  value (case-insensitive) disables refusal; any other value refuses. The counter keeps counting
  in both modes, so its `{syscall}` label names the call site either way. If you need the escape
  hatch, read the counter, fix the caller, then remove the setting. A legitimate on-behalf call
  has no supported form yet (`INITIATOR-IDENTITY-1`).
- Absent, `None` or empty `user_id` keys are unaffected. So is a `user_id` equal to the caller's
  in any UUID spelling.

### Fixed — `setuptools` 84.0.0 → 84.1.0 for GHSA-xmj3-9gf7-h52w (#865)

- **Low severity, no runtime exposure.** On Windows, a crafted wheel's
  `.dist-info/namespace_packages.txt` could make setuptools' legacy wheel-install path create an
  `__init__.py` outside the target egg directory (the attacker picks the path, not the content).
  The runtime never takes that path, and its images are Linux. The pin was still a known-vulnerable
  version in the lock file.
- 84.1.0 also fixes **GHSA-grgh-hr87-3jpw** (found in its release notes at release time; no global
  advisory record yet). On Windows, `setuptools.archive_util` could extract an archive member with a
  backslash, drive or UNC name outside the target directory. The runtime never calls
  `archive_util`, so no exposure here either.
- The exact pin in `AINDY/requirements.txt`, the `[build-system]` requirement and the CVE floor in
  `pyproject.toml` all move to 84.1.0, so a later downgrade gets caught.
- **Why it was missed:** Dependabot opened alert #27 on 2026-10-27 07:26Z, about eight hours before
  2.28.2 was tagged. pip-audit stayed green, and the release checklist reads pip-audit and the
  release notes, not the Dependabot alert list. Reading the open alerts at the tag commit is now
  a `RELEASE_CHECKLIST.md` step.


## 2.28.2 — 2026-10-27

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.28.2.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ Security: rebuild your image.** Two advisories published 2026-10-27 hit 2.28.1's pins:
  `pymongo` 4.18.2 (CVE-2026-106435, BSON decoder out-of-bounds read) and `dnspython` 2.8.0
  (CVE-2026-114605, DNS name decompression CPU exhaustion). Both are high and availability-only.
  Runtime exposure to the first is nil in practice. The second matters only with a
  `mongodb+srv://` `MONGO_URL` whose DNS answers an attacker can influence. A pip-audit over a
  2.28.1 install flags both; this release clears them.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- `python-dateutil` moves to 3.0.0 (major). The runtime does not reach the changed `dateutil.tz`
  surface. If your own code uses `dateutil.tz`, read the handoff.
- No runtime behaviour, route, scope or default changed.

### Fixed — `pymongo` 4.18.2 → 4.18.3 for CVE-2026-106435 / GHSA-98qm-wvgf-w4cf (#862)

- The C extension's BSON decoder could read past the end of an `mmap` / array buffer on a
  truncated Regex element and kill the process with SIGSEGV (high, availability only). Published
  2026-10-27; it turned the required `pip-audit (OSV)` check red on every PR.
- **Runtime exposure: nil in practice.** Nothing in `AINDY/` calls `bson.decode*` or decodes from
  `mmap`, and the advisory states the driver's own transport is not affected. Taken anyway because
  a downstream pip-audit flags it on every install of 2.28.1. 4.18.3 is the patch release; the
  4.19.0 minor was deliberately not taken here.

### Changed — dependency batch of 2026-10-26 (#860)

- **★ `dnspython` 2.8.0 → 2.9.0 is a security fix: CVE-2026-114605 / GHSA-45c3-73f7-pv4m** (high).
  A crafted DNS message makes `dns.name.from_wire_parser()` burn excessive CPU during name
  decompression. The runtime does not import `dns` itself; it reaches it through `pymongo`, which
  resolves `mongodb+srv://` URLs over DNS. Exposed only when `MONGO_URL` is an SRV URL **and** an
  attacker can answer that lookup. The advisory was published 2026-10-27, after #860 merged, so
  #860's own notes called the batch "not a security fix". That was wrong.
- `python-dateutil` 2.9.0.post0 → 3.0.0 (major). Nothing in `AINDY/` imports `dateutil`; it arrives
  through `pendulum`, which uses only `dateutil.parser` as a parsing fallback. 3.0's breaking changes
  are all in `dateutil.tz` (a rewritten `tzfile`, PEP 495 offsets for nonexistent times, `TZPATHS`
  removed, relative `gettz` keys refused, `dateutil.zoneinfo` deprecated), which the runtime does not
  reach. It now depends on `tzdata`, which the runtime already pins.
- Runtime pins: `alembic` 1.20.0 → 1.20.1 (autogenerate fixes only). `ruff` 0.16.9 → 0.17.2 (lint
  only).
- Native crate (build-time only): `cc` 1.8.0 → 1.10.0, `uuid` 1.28.0 → 1.29.0.
- Platform UI (dev): `vite` 8.3.4 → 8.3.5, `postcss` 8.5.30 → 8.5.31.
- CI: `actions/setup-python` 7.0.0 → 7.1.0, `pypa/gh-action-pypi-publish` 1.14.2 → 1.14.3 (pinned
  SHAs only; no job renamed).
- `openai` 2.46.0 → 3.37.0 (#855) is NOT in this batch: openai 3 moved from `httpx` to `httpx2`, so
  `respx` stopped intercepting and the LLM contract tests reached the real API (401). Deferred
  under DEP-UPGRADE-DEFERRED-1.


## 2.28.1 — 2026-10-22

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.28.1.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **★ Security: rebuild your image.** `certifi` 2026.7.22 trusted CA roots whose intermediates have
  compromised keys (PYSEC-2026-4320). The fix is the dependency, so it reaches a deployment only
  when the image is rebuilt on this release.
- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`.
- **`certifi` is now a lower bound (`>=2026.10.19`)**, the one exception to exact pins (DEC-102). A
  constraint of yours on certifi no longer conflicts with the runtime's.
- No behaviour, route, scope or default changed.

### Fixed — `certifi` pinned to a bundle with compromised CA roots (PYSEC-2026-4320, FR-54, #846)

- `certifi==2026.7.22` bundled "emSign ECC Root CA - G3", whose eMudhra intermediates have
  compromised (revoked) keys, so every outbound HTTPS call trusted certificates anyone holding one
  could issue. Now `certifi>=2026.10.19`.
- **A lower bound, not a pin (DEC-102):** an exact pin meant a downstream constraint could not take
  a fixed CA bundle until the runtime released. Future certifi releases install without one.
- **Operators: rebuild your image.** The advisory asks for a rebuild of every image that vendors
  certifi; a container keeps the bundle it was built with.

### Changed — dependency batch of 2026-10-19 (#845)

- Runtime pins: `pydantic` 2.14.0 → 2.14.1, `alembic` 1.19.2 → 1.20.0, `pendulum` 3.2.0 → 3.3.0,
  `MarkupSafe` 3.0.3 → 3.0.4, `tzdata` 2026.3 → 2026.5 (`pyproject.toml` and `AINDY/requirements.txt`).
- Native crate (build-time only): `pyo3` 0.29.3 → 0.30.1, `cc` 1.7.0 → 1.8.0.
- Platform UI: `react` / `react-dom` 19.3.0 → 19.3.1, `postcss` 8.5.29 → 8.5.30 (dev).
- None of these is a security fix (that is #846 above).


## 2.28.0 — 2026-10-14

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.28.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **No migration.** Alembic head stays `0020` and the schema contract stays `2026-09-20`. Nothing
  under `AINDY/db/models/` changed, so the `Upgrade Path Guard` passes trivially on this release,
  and its negative control is the half that carries meaning.
- **★ A payload `user_id` written outside the runtime is now refused when it names anyone but the
  caller**: over MCP, from a Nodus script's `sys()`, and on `POST /platform/syscall` (FR-53,
  DEC-099). Before this, an outside AI over MCP, or a script, could read any user it named through
  a handler that reads `payload["user_id"]`. A caller that passes its own id, or none, is
  unaffected.
- **`aindy-runtime mcp-server` now loads plugins, and a plugin that fails to load stops it**
  (DEC-101). If you serve runtime tools only and an app plugin is broken, run the MCP process with
  `AINDY_BOOT_PROFILE=platform-only`.
- **New counter `aindy_payload_identity_mismatch_total{syscall}`**: in-process dispatch is observed,
  not refused (DEC-100). Please read it on your `/metrics/`.
- **OpenTelemetry 1.45.1 fixes quadratic-time parsing of the `tracestate` header.** The runtime
  always instruments FastAPI, so before this release any client could send that header, before
  authentication.
- No route started enforcing a new scope. No default changed.

### Fixed — a payload `user_id` written outside the runtime can no longer choose the user a syscall acts on; `mcp-server` serves app syscalls (#831)

- **Read before upgrading if you run `aindy-runtime mcp-server` or Nodus scripts that call `sys()`.**
- **Over MCP and from a Nodus script's `sys()`, a payload could name any user.** The dispatcher
  checked that the caller had an identity but never compared it with a `user_id` in the payload,
  and app handlers read the payload's. An outside AI over MCP (cross-tenant under multi-tenant SSE),
  or a Nodus script calling `sys()`, could therefore read whichever user it named. The Nodus seam's
  `setdefault` kept a script-supplied id on purpose. Now the MCP server, the Nodus `sys()` seam and
  `POST /platform/syscall` fill an absent `user_id` with the caller's and **refuse** a different one
  (`TENANT_VIOLATION`, `failure_class: permission`; 403 on the route). A script that passes its own
  run owner's id is unaffected (FR-53 (b), DEC-099). In-process dispatch is not yet checked
  (DEC-100).
- **`mcp-server` never loaded plugins**, so every app syscall in `AINDY_MCP_SERVER_TOOLS` was
  skipped as "not registered". It now loads the manifest selected as at boot (`AINDY_PLUGIN_MANIFEST`
  / `AINDY_BOOT_PROFILE`), with plugin output sent to stderr (stdout is the stdio channel). **A
  plugin that fails to load now stops the server** instead of serving fewer tools than you configured
  (FR-53 (a), DEC-101). Runtime-only selects an empty manifest, so nothing changes there.
  **If you serve only runtime tools and an app plugin is broken**, the server that started before
  this release will not start after it: set `AINDY_BOOT_PROFILE=platform-only` for the MCP process,
  or, with a legacy flat manifest, leave `AINDY_PLUGIN_MANIFEST` unset.
- `register_syscall`'s docstring now states that name-inferred grants (MCP, `sys()`) reach only a
  syscall whose declared capability matches its name (FR-53 (c)).

### Changed — dependency bumps: pydantic 2.14.0, uvicorn 0.54.0, OpenTelemetry 1.45.1, jiter 0.17.0 (#830)

- Runtime pins: `pydantic` 2.13.5 → 2.14.0, `uvicorn` 0.53.0 → 0.54.0, `jiter` 0.16.0 → 0.17.0;
  OpenTelemetry `api`/`sdk`/`exporter-otlp-proto-grpc` 1.45.0 → 1.45.1 and
  `instrumentation-fastapi` 0.66b0 → 0.66b1 (moved together).
- `release` extra: `build` 1.6.0 → 1.6.1.
- Platform UI (dev): `vite` 8.3.2 → 8.3.4, `@vitejs/plugin-react` 6.1.1 → 6.1.2, `postcss` 8.5.28 → 8.5.29.
- Native crate (build-time only): `cc` 1.5.1 → 1.7.0, `uuid` 1.27.0 → 1.28.0.

### Added — `aindy_payload_identity_mismatch_total`: the dispatcher counts a payload `user_id` that differs from the caller (#832)

- FR-53 (#831) made the transports with an outside writer (MCP, Nodus `sys()`, `POST /platform/syscall`)
  refuse a payload `user_id` that is not the caller's. In-process dispatch is still unchecked: refusing
  there could break an unaudited system-context call made on behalf of another user. The dispatcher
  now **observes** a mismatch as a WARNING and `aindy_payload_identity_mismatch_total{syscall}`, and
  the call proceeds unchanged. Zero across a window of real traffic is the evidence for refusing it
  (`PAYLOAD-IDENTITY-DISPATCH-1`, DEC-100). Non-zero names the syscall to look at.


## 2.27.0 — 2026-10-09

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.27.0.md`.
No ui-kit release; `@aindy/ui-kit` 2.1.1 stays current.

- **No migration.** Alembic head stays `0020` and the schema contract stays `2026-09-20`. Nothing
  under `AINDY/db/models/` changed, so the `Upgrade Path Guard` passes trivially on this release,
  and its negative control is the half that carries meaning.
- **python-jose, `ecdsa`, `rsa` and `pyasn1` are no longer installed** (replaced by
  `PyJWT[crypto]`; CVE-2026-85394). A plugin that imports any of them undeclared breaks. Issued
  tokens are byte-identical and keep verifying.
- **Every request with plugins loaded was ~3 s slower since 2.25.0** (FR-52); fixed.
- No route started enforcing a new scope. No default changed.

### Changed — the JWT library is PyJWT; python-jose, ecdsa, rsa and pyasn1 leave the install (#810)

**Operators: read before upgrading** if any plugin or extension in your deployment imports
`jose`, `ecdsa`, `rsa` or `pyasn1` without declaring it — the runtime no longer installs them.

- **Why.** `CVE-2026-85394` / `GHSA-3qf3-8w2g-rqmx` (critical, python-jose <= 3.5.0, no fix
  released): the algorithm-confusion guard accepts a DER-encoded public key as an HMAC secret.
  The runtime was not exploitable — every verifying decode pins `HS256`, every key is symmetric —
  but an advisory with no fix can only be accepted forever, and it is jose's second incomplete
  fix of the same guard. pip-audit (a required check) was red on every PR from the day it landed
  in OSV.
- **Tokens are unchanged on the wire.** Header, claim order and signature are byte-identical;
  sessions, verification links and reset links minted before the upgrade verify after it
  (pinned by jose-minted fixtures in `tests/unit/test_jwt_library_migration.py`).
- **`ecdsa`'s accepted finding (CVE-2024-23342) is gone with it** — jose was its only reason to
  be installed. `security-audit.yml` now carries no exemptions.
- **`pymongo` 4.18.1 → 4.18.2** in the same change: `CVE-2026-96747/96748/96749` (forced local
  socket via a `.sock` KMS endpoint, connection redirection via percent-encoded host delimiters,
  a heap out-of-bounds write in BSON encoding) landed in OSV after jose did, so either fix alone
  would still have left the required check red.

### Changed — Boot Smoke boots the checkout with the checkout's declared dependencies (#810, DEC-098)

- Boot Smoke runs the checkout's source (`PYTHONPATH: .`) over the published wheel, so the wheel
  supplied only its dependency set. A PR whose code needed a dependency the release lacked failed
  this required check, and only a release could clear it. #810 hit it first: replacing
  python-jose with PyJWT failed with `No module named 'jwt'`.
- A step now installs the checkout's `[project].dependencies` on top of the wheel and logs the
  `pip freeze` diff. At release the checkout is the tag, so nothing moves and the check proves
  what it proved before.

### Changed — dependency bumps: starlette 1.7.0, pyphen 0.18.1, regex, mako, charset-normalizer; ui-kit 2.1.1 (#811)

- Runtime pins: `starlette` 1.6.0 → 1.7.0, `pyphen` 0.17.2 → 0.18.1, `regex` 2026.7.19 →
  2026.9.29, `mako` 1.4.1 → 1.4.3, `charset-normalizer` 3.5.1 → 3.5.2.
- Platform UI: `@aindy/ui-kit` 2.1.0 → 2.1.1; `vite` 8.3.1 → 8.3.2 (dev); `source-map-js` 1.2.1 → 1.2.2 (transitive, #812).
- Native crate (build-time only): `pyo3` 0.29.2 → 0.29.3, `uuid` 1.26.1 → 1.27.0.

### Fixed — every request with plugins loaded paid ~3 s for a version check (`FR-52`, #814)

- DEBT-COMPAT-1's consumer check (2.25.0) ran at the end of every `load_plugins()` call, and the
  registry's getters call `load_plugins()` lazily, 26 times in one warm `GET /memory/nodes`. Each
  run read every installed distribution's metadata. The app measured p50 3,780 ms as shipped vs
  820 ms with the check stubbed out. It now runs once per plugin module set, so a different
  manifest or profile is still checked. `/api/version` reports the same records.
- Our own suites never saw it: runtime-only boot loads no plugins, so `load_plugins()` returned
  before the check. The regression test boots a plugin manifest and counts metadata scans across a
  warm request through the real route (26 before, 0 after).

### Changed — PyJWT is pinned with its `crypto` extra (#814)

- PyJWT's guard against asymmetric key material under an HMAC algorithm returns early when
  `cryptography` is absent. The runtime had `cryptography` through a separate pin; the pin is now
  `PyJWT[crypto]==2.15.1`, so the guard no longer depends on it, and a test asserts it is live.


## 2.26.0 — 2026-10-04

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.26.0.md`.
No ui-kit change; `@aindy/ui-kit` 2.1.1 stays current.

- **No migration.** Alembic head stays `0020` and the schema contract stays `2026-09-20`. Nothing
  under `AINDY/db/models/` changed, so the `Upgrade Path Guard` passes trivially on this release,
  and its negative control is the half that carries meaning.
- **Three defaults flip ON:** plan step references (`AINDY_PLAN_STEP_REFERENCES`, FR-46),
  run-scoped syscall quota (`AINDY_RUN_SCOPED_QUOTA`: a run's syscalls count against one
  `AINDY_QUOTA_MAX_SYSCALLS`, default 100), and concurrent fan-out (`AINDY_FLOW_FAN_OUT`: each
  running branch holds its own DB connection). Each is disabled by `0/false/no/off`.
- **An ambiguous effect is never re-run.** A replay of an `unknown` or `partial` effect returns the
  recorded outcome; an `unknown` is held until an operator resolves it
  (`POST /platform/effects/{action_id}/resolve`, admin only), and the TTL job never reaps it.
- **New admin routes:** `GET /platform/effects/unknown`, `POST /platform/effects/{action_id}/resolve`.
  No other route started enforcing a new scope.

### Changed — plan step references are ON by default (FR-46, DEC-084, #786)

- **Read before upgrading if your planner or plans could contain `{"$from_step": …}`.** With
  `AINDY_PLAN_STEP_REFERENCES` unset, three things now happen:
  - The planner's tool catalog carries one line teaching the reference form.
  - Every reference is checked at plan time. With a tool's `result_schema` (FR-48), the path must
    exist in it, or the plan is refused and run creation fails.
  - A reference that cannot be resolved at run time fails its step `invalid`. The tool is never
    called with the placeholder.

  A plan with no references is unaffected and pays nothing. Set `AINDY_PLAN_STEP_REFERENCES=0`
  (or `false` / `no` / `off`) to keep the old behaviour. **Why now:** the flip was held until FR-48
  shipped (DEC-079), so the planner sees each tool's result shape before it is invited to
  reference one. The app's evidence run stored an earlier step's result byte for byte, and its
  failed first attempt is now refused at plan time.

### Changed — an effect whose outcome is unknown or partial is held, never re-run (EFFECT-OUTCOME-UNKNOWN-1, DEC-085..087, DEC-090, #790)

- **Read before upgrading if you retry `EXACTLY_ONCE` syscalls or tools, or use a lenient
  fan-out join.** On a replay, an effect recorded `unknown` or `partial` now returns its recorded
  outcome, and the handler does not run again. Before, it was reclaimed and re-run: a retried
  lenient fan-out (FLOW-PARALLEL-1) re-ran every branch, including the ones that landed. The held
  envelope carries `status: "unknown"` / `"partial"`, the recorded `outcome` (units and detail),
  `outcome.held: true`, and for `unknown` also `reconcile_required: true` and
  `failure_class: "unknown"`. **Why:** re-running an effect whose outcome is unknown can perform
  it twice, and that duplicate is what the status exists to prevent.
- New `AINDY.kernel.syscall_outcome.EffectOutcomeUnknown`. Raise it from a syscall handler or a
  tool when the effect was dispatched but its outcome was not observed (a read timeout after a
  full write). It is recorded `unknown` on both seams, including from an isolated tool worker.
  **New outcome emitter:** the dispatcher turns a raised `EffectOutcomeUnknown` into the
  `_outcome: unknown` claim.
- New `failure_class: "unknown"`. No retry loop retries it (agent backends, `decide_retry`, the
  compiled `nodus_vm` loop).
- An `unknown` outcome skips output-schema validation. Before, a stable syscall recorded it
  `failed`, which made it reclaimable.
- The effect-record TTL job never reaps an `unknown` row. Watch the new gauge
  `aindy_effect_unknown_unresolved`; the cleanup scan logs a WARNING while it is nonzero. An
  operator settles them with `POST /platform/effects/{action_id}/resolve` (#793).

### Added — `AT_MOST_ONCE`: an effect that is never run twice, and refuses rather than degrade (EFFECT-OUTCOME-UNKNOWN-1, DEC-089, #791)

- **Read before upgrading if you call `register_tool` with an unusual `execution_guarantee`.**
  `register_tool` now validates it like `register_syscall`. It must be `AT_LEAST_ONCE`,
  `EXACTLY_ONCE` or `AT_MOST_ONCE` (case-insensitive; `None` still means the default), otherwise
  registration raises `ValueError`. **Why:** it accepted any string, so a typo like
  `"EXACTLY ONCE"` silently registered a tool with no effect gate.
- New guarantee `AT_MOST_ONCE` for syscalls and tools whose counterparty is not transactional. It
  uses the same effect gate as `EXACTLY_ONCE`, with three differences:
  - it engages even when `AINDY_SYSCALL_IDEMPOTENCY` / `AINDY_TOOL_IDEMPOTENCY` are off;
  - it always takes the strict lock;
  - where `EXACTLY_ONCE` degrades to at-least-once (another call holds the effect, the lock wait
    times out, or the gate fails), it **refuses** with `failure_class: "transient"`. Nothing was
    dispatched, so a retry is safe. Watch `aindy_effect_gate_outcomes_total{outcome="refused_at_most_once"}`.
- New counter `aindy_effect_contract_shortfall_total{guarantee, seam}`: an effect that ended
  `unknown` under `EXACTLY_ONCE`, a label that promised completion. Under `AT_MOST_ONCE` an
  `unknown` is a legitimate end and is not counted.

### Changed — the runtime now reports `unknown` where an effect's outcome cannot be observed (EFFECT-OUTCOME-UNKNOWN-1, DEC-088, #792)

- **Read before upgrading if you call `outbound_request` with POST or PATCH.** A request that may
  already have been processed (a read timeout or dropped connection after it was sent, or a
  500/502/503/504 response) is **no longer retried** for a non-idempotent method. It raises
  `EffectOutcomeUnknown`. **Why:** retrying a POST blindly is how one charge becomes two. Pass
  `idempotent=True` for a request that is safe to repeat (for example one carrying an idempotency
  key). Failures that never reached the server (connect errors, pool and write timeouts, 408, 429)
  are still retried for every method, and GET/HEAD/OPTIONS/TRACE/PUT/DELETE retry as before. New
  helper: `outbound_http.classify_transport_exception`.
- An isolated tool that declares `EXACTLY_ONCE` or `AT_MOST_ONCE` and whose worker is lost after
  starting (killed by its time budget or a cancel, crashed, or replied unreadably) is recorded
  `unknown` and held on retry. Before, it was `transient` and retried, so it could act twice. A
  worker that failed to start, or a tool with no declared guarantee, behaves as before.
- `AINDY_MCP_SERVERS` entries accept an optional `"guarantee"`. For a server with an effect
  guarantee, a call that times out after it was sent is recorded `unknown`. A timeout while
  connecting, or on a server without one, stays a retryable timeout.

### Changed — a run is the subject of the syscall cap by default (#796)

**Operators: read before upgrading.** `AINDY_RUN_SCOPED_QUOTA` now defaults ON. Only
`0/false/no/off` turn it off.

- **What changes.** A guest's `sys()` calls and every dispatch made during an agent run now count
  against that run's `AINDY_QUOTA_MAX_SYSCALLS` (default 100). This holds on both agent backends.
  Once a run is past the cap, its next dispatch is refused with `RESOURCE_LIMIT_EXCEEDED`.
- **Why.** Before, each of those dispatches created a one-call unit of its own, so the cap never
  applied to them (QUOTA-ACCRUAL-ORPHAN-1).
- **What to do.** If a legitimate run makes more than 100 syscalls, raise
  `AINDY_QUOTA_MAX_SYSCALLS`. To restore the old per-dispatch accounting, set
  `AINDY_RUN_SCOPED_QUOTA=0`.
- **Wall time is not summed per run (DEC-096).** The 300 s `AINDY_QUOTA_CPU_MS` cap is a sum of
  syscall durations, so applying it per run would refuse long LLM-heavy runs partway through. A run
  counts calls only.

### Fixed — a Nodus worker's syscalls now reach the run's budget (#796)

- On `nodus_vm`, an agent run's tool calls run in a worker process. That worker charged the Nodus
  execution's own unit and counted in its own memory, so none of the calls reached the run. A
  3-step run read 1 syscall on the run. Any guest `sys()` made in a worker had the same problem.
- Now the parent hands the worker the unit it is charging and its count so far. The worker checks
  against that running total, and the reply reports what it added (`quota_usage`), which the parent
  records. With a Redis backend the count is already shared, so the worker binds the same unit and
  reports nothing.

### Changed — fan-out branches run concurrently by default (#797)

**Operators: read before upgrading.** `AINDY_FLOW_FAN_OUT` now defaults ON. Only
`0/false/no/off` turn it off.

- **What changes.** The branches of a declared `FanOutEdgeGroup` run at the same time, up to
  `AINDY_FLOW_FAN_OUT_MAX_WIDTH` (default 4) across the whole process. Each running branch holds
  its own database connection.
- **What does not change.** Results: the flag affects timing only. Turned off, a group still runs
  its branches one at a time, in declaration order, and ends in the same state. A flow that
  declares no group is unaffected.
- **The evidence.** The flip rests on a real-Postgres soak (DEC-097), because no flow declares a
  group yet:
  - branches overlap on separate connections, and each branch's write commits;
  - an `any` join past a failed branch reads `partial` and names that branch;
  - four runs fanning out at once all complete within the width.

### Fixed — the flow runner no longer holds a transaction while its branches run (#797)

- The runner's session sat `idle in transaction` for a whole superstep. The branch pool is
  shared by the process, so that hold grew with every other run's queued branches.
- In the soak, one held connection was dropped and the run failed at the barrier with
  `PendingRollbackError`. The runner now commits before the branches start. It already commits
  after every node, so this commits the declaring node's work one step earlier.

### Added — the boot-time compatibility check names where it read a consumer's metadata, and warns when another copy shadows it (DEBT-COMPAT-1, #786)

- Each `compatibility.consumers` record on `GET /api/version` now carries `metadata_path` (the
  `*.dist-info` / `*.egg-info` it read) and `shadowed_metadata` (any other copies of that
  distribution's metadata on `sys.path`). More than one copy logs a WARNING, whatever the status.
  **Why:** the app's dev environment reported an outdated range that the reinstall did not fix.
  The cause was a stale `*.egg-info` in its repo root, which Python read first whenever it ran
  from that directory, and nothing said which copy had been read.

### Added — reconcile an effect whose outcome is unknown (#793)

- An `unknown` effect is held on replay and never reaped (#790), so until now nothing could ever move
  it: the only way out was a hand-written UPDATE against `effect_records`, with no record of who did
  it or why.
- `GET /platform/effects/unknown` lists the unresolved effects, oldest first, with the detail the
  emitter recorded. `POST /platform/effects/{action_id}/resolve {"status": "success"|"failed", "note"}`
  settles one: `success` means it landed, so later calls replay it as an ordinary success; `failed`
  means it did not, so the slot is freed and a retry runs. Any row that is not `unknown` is refused
  with 409. The note is required.
- Each resolution writes an `effect.reconciled` system event (who, to what, the note, the recorded
  detail) in the same transaction as the change; if the event cannot be written, nothing changes. It is
  kept under the audit retention class. `aindy_effect_unknown_unresolved` is recounted.
- Admin only: the `/platform` admin gate, plus the `platform.admin` scope for an API key.
- EFFECT-OUTCOME-UNKNOWN-1 is CLOSED. The optional agent-run park was not built.

### Fixed — a guest's declared filesystem roots and read-only mode are enforced (#794)

- `clamp_to_floor` narrowed the filesystem MODE but passed the declared ROOTS through untouched.
  A spec declaring `scoped` with roots `["/"]` would therefore have reached nodus as
  `allowed_paths=["/"]`, the whole filesystem, under a guest floor whose bound is a per-run scratch
  directory. Roots now narrow like every other field. Under the guest floor any declared root is
  dropped. Under a floor that names roots, only declared roots inside one of them are kept, and
  `..` cannot escape. A dropped root is reported as `visibility.filesystem_roots`. Nothing
  populates a guest's `env_spec` today, so this was latent.
- `readonly` was handled exactly like `scoped`, so a guest that declared read-only could write
  anywhere it could read. It now passes nodus an empty writable set.
- The isolated tool seam is covered by #795 below.

### Added — an isolated tool's declared filesystem scope is enforced in its worker (#795)

- Before this, a tool declaring `visibility.filesystem = scoped | readonly | none` got only a
  scratch working directory. `cwd` is a default location, not a boundary, so its worker could
  still open any path the OS allowed. The declaration was recorded and never applied.
- The parent now resolves the scope once and sends it to the worker. The worker installs it as a
  Python audit hook before the plugin stack loads, the same way egress works:
  - `scoped` reads and writes its roots and scratch root;
  - `readonly` reads them and writes nothing;
  - `none` reads no file;
  - the import path stays readable.
- The envelope carries `filesystem: {mode, mechanism}`, using the mechanism the worker reported
  (`audit_hook:worker`, or `none`).
- This is enforcement for the tool's own Python file I/O, not a kernel boundary. C extensions,
  `ctypes` and child processes bypass it, and the deployment's assurance does not change.
- An in-process tool cannot be scoped. `register_tool` now warns when a tool declares a
  filesystem scope without `isolation`.
- A `readonly` tool's worker now also starts in the scratch directory, not the server's
  working directory.
- It applies only to tools that declare a filesystem scope. No tool in the app declares one.

### Added — an on-demand latency floor (#798)

- **Why.** Nothing in the test suite bounded how long anything takes, so "soak, then flip" had no
  timing evidence to stand on (PERF-BASELINE-1).
- **What.** `tests/integration/test_latency_floor.py` measures, on the path the flags flip, the
  median time of one gated `EXACTLY_ONCE` effect and of one agent step on each backend. Each
  bound sits about 10x above the local measurement: 28.8 ms per effect; 212 ms per step on
  `agent_flow` and 352 ms on `nodus_vm`. Each bound has a control that injects a delay of its
  size and must trip it.
- **On demand only.** The tests skip unless `AINDY_LATENCY_FLOOR=1`. The new `Latency Floor`
  workflow runs only when started by hand and is not a required check. A per-PR wall-clock gate
  on shared CI is the flake this entry was written to avoid.


## 2.25.0 — 2026-10-01

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.25.0.md`.
No ui-kit change; `@aindy/ui-kit` 2.1.1 stays current.

- **No migration.** Alembic head stays `0020` and the schema contract stays `2026-09-20`. Nothing
  under `AINDY/db/models/` changed, so the `Upgrade Path Guard` passes trivially on this release,
  and its negative control is the half that carries meaning.
- **Two entries carry an operator-read marker:** authority negotiation is now **on by default**
  (a tool declaring `on_denial="wait"` now parks its run on a denial instead of failing it), and
  **`nltk` / `textstat` are no longer installed** with the runtime.
- No route started enforcing a new scope.

### Changed — authority negotiation is ON by default; a tool that declares `on_denial="wait"` now parks its run on a denial instead of failing it (AUTHORITY-NEGOTIATION-1, DEC-081, #771)

- **Read before upgrading if any of your tools declares `degraded_variant=` or
  `on_denial="wait"`.** With `AINDY_AUTHORITY_NEGOTIATION` unset, a capability denial on such a
  tool is now negotiated. The runtime makes one attempt at the declared fallback if the token
  already grants it. Otherwise the run PARKS on `agent.authority.decision` for an operator's
  `skip` or `abort`. Before, the step failed. Set `AINDY_AUTHORITY_NEGOTIATION=0` (or
  `false` / `no` / `off`) to keep the old behaviour. Any other value, blank included, is now on.
- Why now: the evidence the flip waited for exists on both backends. A real declared tool was
  denied, parked, resumed with `skip` from another process, and completed on `agent_flow` and on
  `nodus_vm`. Negotiation cannot grant authority: `execute_tool` re-checks whatever tool is
  attempted.
- A tool that declares neither a fallback nor a gate behaves exactly as before. On `nodus_vm` it is
  no longer pre-checked by the worker at all. Without that change, the flip would have run the
  capability check twice on every tool step. As a result, on `nodus_vm` an undeclared tool's
  denial is no longer counted as `aindy_authority_negotiation_total{outcome="no_variant"}`.

### Removed — `nltk` and `textstat` are no longer runtime dependencies (PACK-DEBT-6, #784)

- **Read before upgrading if your code imports `nltk` or `textstat`.** The runtime pinned
  `nltk==3.10.3` and `textstat==0.7.13` and imported neither. Installing `aindy-runtime` no longer
  installs them. Declare them in your own `pyproject.toml`. The deprecation was announced in 2.22.0
  for the first release on or after 2026-10-01, which is this one. **Why:** a consumer was
  depending on what the runtime *installs* rather than what it *declares*. The app's search
  service imported both undeclared, and it declares them itself since its #391.
- The four `pip-audit` exemptions that existed only for nltk (`PYSEC-2026-97`,
  `GHSA-rf74-v2fm-23pw`, `PYSEC-2026-597`, `PYSEC-2026-3740`) are removed. None had a released
  fix, so they close by the package's absence.

### Added — tools declare what they return; step-reference paths are checked at plan time (FR-48, DEC-077..079, #769)

- `register_tool(..., result_schema=)`, in the `args_schema` dialect and nested through
  `properties`, `items` and `additionalProperties`. The planner catalog renders it as `returns=…`.
  **Why:** the planner was shown every tool's arguments and no tool's result, so a
  `{"$from_step": N, "path"}` path was a guess. The app's first FR-46 evidence run referenced
  `results` on a tool returning `{raw_result}`. The path was well-formed, so planning accepted it,
  and the step failed only after the research before it had run and been paid for.
- With `AINDY_PLAN_STEP_REFERENCES` on, a reference's path is checked against the referenced
  tool's `result_schema` at plan time. A node that declares `properties` is closed unless it sets
  `additionalProperties`; a node that declares nothing is open; a tool with no schema is checked
  for form only, as before. Results are never validated at run time.
- A refused plan fails run creation, as before; the runtime does not re-plan (DEC-078).
- A malformed `result_schema` raises at registration, at any depth.
- `AINDY_PLAN_STEP_REFERENCES` (FR-46) is still off by default in this release. It was held for this change (DEC-079), so a planner can be shown result shapes before it relies on them.

### Added — the runtime warns at boot when a plugin's declared `aindy-runtime` range excludes it (DEBT-COMPAT-1, DEC-080, #770)

- `load_plugins` now finds the installed distribution that owns each plugin module and compares
  its declared `aindy-runtime` requirement with the running version. It logs a WARNING when the
  runtime is outside the range, when the distribution declares no dependency on the runtime, or
  when the range has no upper bound. **Why:** the runtime published its compatibility policy on
  `/api/version` and nothing read it. A consumer ran a major behind, under the advertised floor,
  and a dev environment ran five releases older than the app's own declared range while every
  suite passed.
- **Warns, never refuses**, and never raises. The runtime's own modules are skipped. Each warning
  prints `AINDY.__path__` beside the version.
- New additive field `compatibility.consumers` on `GET /api/version`, listing each distribution
  with its declared range and status.
- The check reads the metadata pip wrote at the last install, not `pyproject.toml`. A raised floor
  is seen after the next `pip install`.

### Changed — dependency bumps: OpenTelemetry 1.45.0 / 0.66b0, annotated-types, charset-normalizer, greenlet (#781)

- Runtime pins: `opentelemetry-api` / `-sdk` / `-exporter-otlp-proto-grpc` 1.44.0 → 1.45.0 and
  `opentelemetry-instrumentation-fastapi` 0.65b0 → 0.66b0, moved together because the family is
  version-locked. Also `annotated-types` 0.7.0 → 0.8.0, `charset-normalizer` 3.4.9 → 3.5.1 and
  `greenlet` 3.5.5 → 3.5.6. A consumer that pins any OpenTelemetry package itself must move it in
  step.
- Build and dev only: `cc` 1.5.1 (native crate), `vite` 8.3.1 (platform UI), `ruff` 0.16.9.

### Added — memory recall failures are counted by caller and stage (FR-49, DEC-083, #782)

- New counter `aindy_memory_recall_failures_total{site, stage}`. `stage="recall"` means the recall
  failed and returned an empty context. `stage="own_session"` means
  `AINDY_MEMORY_RECALL_OWN_SESSION` could not open its own session and fell back to the caller's
  (the recall still ran). `stage="setup"` means the request pipeline failed before the recall
  started. **Why:** a recall failure's only witness was a WARNING log line, and a container
  recreate loses it. That made the soak evidence for flipping `AINDY_MEMORY_RECALL_OWN_SESSION`
  unreadable after the fact.
- `MemoryOrchestrator.get_context()` takes an optional `site=` so an app's own call sites can label
  themselves; unlabelled calls count as `site="unspecified"`.
- The pipeline's pre-recall failure is logged at WARNING (it was DEBUG).

### Fixed — memory routes no longer fail when an optional field is left out (FR-50, #783)

- `POST /memory/recall` with only `query`, or with only `tags`, and `POST /memory/nodes` without
  `node_type` all answered **400** (`Input validation failed for 'sys.v1.memory.read' / '.write'`).
  **Why it was wrong:** since these routes moved onto the syscall dispatcher (2026-08-16), they
  forwarded their optional fields as `null`, and the syscalls' input schemas type those fields
  (`string` / `list`), so the call was refused before it ran. The routes now leave an unset
  field out. A recall with neither `query` nor `tags` is still a 400.


## 2.24.0 — 2026-09-26

**Operator notes — read before upgrading.** Handoff: `docs/upgrades/APP_HANDOFF_v2.24.0.md`.
Pairs with `@aindy/ui-kit` **2.1.1**.

- **No migration.** Alembic head stays `0020`, schema contract `2026-09-20`. **But
  `bootstrap-schema` can now see a column widening (FR-43):** a deployment built before 2.22.0
  whose `system_events.source` is still `varchar(32)` (2.22.0 stamped `0020` over it without
  widening) now gets **exit 3**. `bootstrap-schema --reconcile` widens it. Check first:
  `SELECT character_maximum_length FROM information_schema.columns WHERE
  table_name='system_events' AND column_name='source'`. 128 means nothing to do.
- **The agent resume route can answer `authority_gate.run_status: "waiting"`** (FR-44), with
  `reason: "no_local_waiter_woken"`, when nothing on the serving process was woken. It used to
  say `resuming` regardless. A client that branches on `run_status` must handle it.
- **The tool idempotency key is per plan step (IDEM-14, DEC-076).** Two steps of one run that call
  the same `EXACTLY_ONCE` tool with identical args are now two effects. `execute_tool` gains an
  optional `step_index` keyword, so a test stub of it with a fixed signature must accept it.
- **Plan step references ship default OFF** (`AINDY_PLAN_STEP_REFERENCES`, FR-46).
- `nodus-lang` 5.15.0 carries two guest-confinement fixes across a park/resume (below).

### Fixed — `bootstrap-schema` sees a column widening, reconciles it, and no longer stamps a head over a schema that does not match (FR-43, #761)

- **Why it was wrong:** the drift check compared type NAMES only. `VARCHAR(32)` and
  `VARCHAR(128)` were the same type to it. On a stack built before 2.22.0, the release's
  widening of `system_events.source` (Alembic 0020) was reported as
  `(no table changes)`. `bootstrap-schema` exited 0 and **stamped `0020` over a `varchar(32)`**,
  so the revision was recorded as applied although its DDL never ran. The 2.22.0 handoff's
  promise of exit 3 was not reachable for that change: even a detected type mismatch was an
  exit-4 offline migration.
- String length and `numeric` precision/scale are now compared. A **widening** (the packaged
  bound admits every existing value) is a new drift class, `additive_column_widen`:
  `bootstrap-schema` exits **3**, and `--reconcile` applies `ALTER COLUMN … TYPE`, which is
  metadata-only in PostgreSQL. A **narrowing**, or a `numeric` scale change, stays
  `column_type_mismatch` (exit 4). `Enum` and `Float` are not compared (their reflected bounds
  differ from the model's by construction), and neither is anything on SQLite.
- `(no table changes)` is printed only when the report is ok. The stamp line now names the
  revision it moved from (`stamped … from revision 0019 to 0020`).
- **Upgrade Path Guard:** the upgrade job now checks every bounded string column's width in
  `information_schema` against the models (89 columns), independently of the drift check. The
  negative control also injects a narrowed `system_events.source` and requires exit 3, no stamp,
  and 128 after `--reconcile`. Before this, the guard recorded column names only, and 2.22.0
  passed it.
- **Operators:** a deployment that remedied 2.22.0 out of band (as the app did) sees no change. A
  deployment that did not, and still has `system_events.source` at `varchar(32)`, now gets
  exit 3 on this release. `bootstrap-schema --reconcile` widens it. Check with `SELECT
  character_maximum_length FROM information_schema.columns WHERE table_name='system_events' AND
  column_name='source'`.

### Changed — `nodus-lang` 5.14.0 → 5.15.0 (`NODUS-UPGRADE-1`, #758)

- Bumped at **all three pin sites**: `pyproject.toml`, `AINDY/requirements.txt`, and the
  `Install MCP extra` CI step. That step installs directly, so a pin changed only in the first
  two would not reach it.
- **Our call site does not change. This was checked, not assumed.** We diffed the public surface
  we import between 5.14.0 and 5.15.0 in throwaway venvs: `NodusRuntime.__init__` and its public
  methods, `tokenize`, `Parser`, the `GoalDef`/`WorkflowDef` fields, and
  `memory_metering_available`. It is **identical**. `nodus check --staged` on
  `AINDY/nodus/stdlib/memory.nd` gives output identical to 5.14.0.
- **Why take it:** 5.15.0 fixes what a workflow loses when it parks at `workflow_wait` and
  resumes in another process. Two of the fixes are **confinement fixes on the guest side**:
  - A resume now inherits the caller's bounds (nodus #873). Before, a guest could escape its
    instruction budget and its deadline by parking.
  - A derived VM now inherits the host state it works for, and a module function's `agent_call`
    no longer reaches the process-global registry (nodus #868).

  The host resumes through `PersistentFlowRunner`, not `resume_workflow`, so the three behaviour
  changes the release lists (#870 checkpoint replay, #873's 200 ms `nodus run` default, #875
  `max_terminal_runs`) do not reach any runtime call path. We set none of them.
- `nodus-mcp` 0.1.5 is compatible and resolves under the existing `>=0.1.4` floor. It only fixes
  the version string that 0.1.4 reported. The floor is not raised, because nothing here reads
  that string.

### Fixed — the runtime's own envelope-bodied response adapters now set `X-AINDY-Envelope` (FR-45, #759)

- `raw_canonical_adapter`, `legacy_envelope_adapter`, `memory_execute_adapter` and the success
  path of `memory_completion_adapter` (`AINDY.platform_layer.response_adapters`) return an
  envelope as their body, but did not set the header. `adapt_response` stamps only its own
  default exit, and the registered-adapter branches returned before it.
- **Why it was wrong:** ui-kit ≥ 2.1.0 treats every unstamped body as bare once a session has
  seen one stamped response. An app that registered these adapters had its envelopes unwrapped
  before that point and not after it: the same page rendered or went blank depending on which
  page the session opened first. The app team found 26 of its 78 parameterless GETs affected.
- The rule is the one the client applies: a body is stamped exactly when it is a dict with a
  top-level `data` key. `raw_json_adapter` never stamps, and neither does the legacy adapter's
  passthrough of a payload without `data`. **An app's own adapter still decides for itself**
  (`UI_CONTRACT.md`).
- An app that already stamps these routes itself (the monolith's `apps/_shared/envelope.py`)
  sets the same value twice. That is harmless, and the app can remove its own stamping on this
  release.

### Fixed — an agent-run resume served by a process that did not park the run now wakes it, and never answers `resuming` for nothing (FR-44, #760)

- `POST …/agent/runs/{id}/resume` published the run's wait event and returned. A run's wait
  is registered in memory, by the process that parked it, and re-armed only at boot. So a
  resume served by any other process (a second api instance, a worker, an api that booted
  before the park) reached 0 waiters. For an authority-gate decision it still answered
  `run_status: "resuming"`, and the run stayed `waiting` until something restarted. The app
  observed exactly that: 200, `waiters_notified: 0`, three minutes `waiting`, then `completed`
  11 s after an api restart.
- The route now arms the run's wait on the serving process before publishing, if that process
  holds none. It reuses boot rehydration, scoped to the one run. If another process still holds
  the wait, the second registration is safe: the resume callback's `waiting → executing` claim is
  atomic, so exactly one re-drive runs. An `abort` arms nothing.
- **`authority_gate.run_status` is `"resuming"` only when a waiter on this process was woken.**
  Otherwise it is `"waiting"`, with `reason: "no_local_waiter_woken"`. The decision stays recorded
  on the step row and replays on the next re-drive. `waiters_notified` still counts local wakes
  only, as it always has.
- **Also fixed:** `rehydrate_waiting_agent_runs(db, run_ids=[…])` raised on string ids in the
  UUID column. Boot calls it unscoped, so the scoped form had never run.

### Changed — the tool seam's idempotency key is per plan STEP, not per run (IDEM-14, DEC-076, #763)

- **Why it was wrong:** `execute_tool` keyed an effect on `(tool, args, run_id)`. A plan whose
  steps 1 and 4 call the same `EXACTLY_ONCE` tool with identical args ran step 1 and **replayed**
  it as step 4. The second effect (a second reminder, the same message after a WAIT) never
  happened, and the run reported `success`.
- Both agent backends now pass the plan's step index, and the key's scope is
  `"<run_id>#step:<N>"`. A retry of one step is still one effect and still replays. Syscalls,
  MCP, extensions and a hand-written `call_tool(name, args)` have no step and keep the run scope.
  The strict lock (`AINDY_TOOL_IDEMPOTENCY_STRICT`) uses the same key and narrows with it.
- `execute_tool` gains an optional `step_index` keyword. An app that stubs `execute_tool` in its
  tests with a fixed signature must accept it.
- **Upgrade:** a step whose effect completed under the old key and that re-drives across the
  upgrade computes the new key and does not find that row. A `nodus_vm` continuation replays from
  `agent_steps` first, so only an effect whose step row was never recorded is exposed.

### Added — a plan step's argument may take an earlier step's result, behind `AINDY_PLAN_STEP_REFERENCES` (FR-46, DEC-073..075, #764)

- **Why:** a plan step's `args` were literals the planner wrote before any step ran, so "research
  X, then use it" always ran its second half blind. In the app's first real goal, `memory.write`
  stored the planner's pre-research sentence as its "findings", and every step said `success`.
  The next runs compounded it: recall ranked those placeholder notes first, and a planner invented
  a `strategy_id` because the recall's result could not reach the steps that needed it.
- **The form:** an argument value, at any depth, may be exactly
  `{"$from_step": N, "path": "a.b"}`. It is replaced whole by tool step N's result, or a field in
  it (dot path; list items by number, `results.0.id`). N counts tool steps only and must be
  earlier than the current step. A plan that breaks this is refused at plan time (on replay too).
- **Where:** resolved before `execute_tool` on both backends. On agent_flow that happens in the
  node; on nodus_vm it happens in the worker seam, from the `agent_steps` rows. That covers
  earlier segments and WAITs, which the guest's own state forgets. So `args_schema` (FR-33)
  validates the **value**, including under `enforce`; the idempotency key covers the value; and
  `agent_steps.tool_args` records what the tool was actually called with.
- **Failure:** a reference to a step that failed, was skipped at the authority gate, has no
  result, or lacks the path fails the step with `failure_class: "invalid"` (not retried). The
  tool is never called with the placeholder.
- **Default off.** With the flag on, the runtime's tool catalog tells the planner the form in one
  line, so an app's planner prompt does not need its own. **The runtime truncates no step result.**
  A reference carries exactly what the tool returned (the app's 2 KB research cut is its own
  `apps/search/syscalls.py`).
- The verifier's dot-path resolver moved to `AINDY/core/result_path.py` and is shared (no
  behaviour change).


### Fixed — `scripts/assemble_changelog.py` matched `## Unreleased` as a substring (#766)

- The 2.23.0 promotion left no `## Unreleased` heading, and the assembler's substring search found
  the phrase quoted in an old entry's prose instead. Cutting 2.24.0, it folded all six entries
  into the middle of that sentence, 4,600 lines down, and exited 0. It now matches the heading as
  a line, and with no such line it refuses without writing or deleting anything. Each release
  promotion leaves a fresh `## Unreleased` + `_Nothing yet._` above the new version.

## 2.23.0 — 2026-09-23

### Changed — dependency bumps, grouped (#749)

Seven dependabot PRs (#741–#747) taken as one, for the reason #485 and #669 recorded: `strict:
true` branch protection means each individual merge forces a rebase of the others, and dependabot
resolves each package independently, so the set was merged together and verified to resolve
together (`pip install --dry-run` of the five Python bumps in one plan).

| Package | From | To |
|---|---|---|
| `anyio` | 4.15.0 | 4.15.1 |
| `joblib` | 1.5.3 | 1.6.0 |
| `pymongo` | 4.18.0 | 4.18.1 |
| `urllib3` | 2.7.0 | 2.8.0 |
| `uvicorn` | 0.52.3 | 0.53.0 |
| `cc` (native crate) | 1.4.5 | 1.4.7 |
| `react-router-dom` (platform UI) | 7.18.3 | 7.18.4 |

- **★ `joblib` 1.6.0 adds a transitive dependency, `cloudpickle`**, that nothing in the tree
  named. Pinned at 3.1.2 in both pin files — the tree pins transitives, and an unpinned one is
  the shape `NODUS-UPGRADE-1`'s third site exists for.
- `uvicorn` 0.53.0 is the one bump with server surface; the health / version / boot / routing /
  middleware / worker-pool / async-job suites ran green under it locally, the full sweep in CI.

### Fixed — FR-42: a token minted for a non-agent run scope no longer trips a foreign key on its audit trail (#750; DEC-071)

- **Why it was wrong:** `mint_token` → `create_run_capability_mappings` inserted
  `agent_capability_mappings` rows FK'd to `agent_runs`; for a run scope that is not an `AgentRun`
  (a first-party consumer's session — found by `SUBSTRATE-WITNESS-1`'s first live run) the insert
  violated the FK, a broad `except` logged a WARNING, and the mint went on. The audit row was
  silently absent and reported as a failure.
- Now the run-scoped rows are written only for an `AgentRun`; any other scope gets the
  agent-type rows, an INFO line, and **`mapping_recorded: false` on the token** — informational,
  outside the HMAC, so tokens validate across runtimes with and without the key. The mint never
  fails on its audit trail. The FK stays: the row is owed per run (DEC-071).

### Fixed — FR-15: a follower api no longer loses a woken resume; the worker opens its scheduler (#751; DEC-072)

- **Why it was wrong (silent loss #5):** under `EXECUTION_MODE=distributed` the background lease
  is contended, and an api that is not the leader runs no scheduler heartbeat — `schedule()` is
  never called there. It still registers waits and still answers `POST /platform/flows/runs/{id}/resume`,
  whose `notify_event` enqueued the woken resume into the api's in-memory queue, which nothing
  drained. `woken: true`, the run `waiting` forever, every counter flat. Now a process with no
  local drainer forwards the woken resume straight to the dispatcher (the same call `schedule()`
  makes; the async hint routes it to the durable queue). New counter
  `aindy_scheduler_resume_forwarded_total`. A leader keeps its queue; thread mode is untouched.
- **Silent loss #6:** the worker never marked its scheduler's rehydration complete, so every bus
  event it received was buffered and, at 1000, dropped. The worker now rehydrates waiting flow
  runs and opens its scheduler at startup, as the api's lifespan does.
- **Evidence, first time:** a resume parked on the api was executed by the worker process over
  Redis with the DLQ flat — on the new dev-host evidence topology `docker-compose.fr15-evidence.yml`
  (DEC-072: it mounts the host's docker socket; an instrument, never a deployment profile).
- Recorded, not fixed: `AINDY_SCHEMA_RECONCILE=true` on a blank database fails on FK order
  (use `bootstrap-schema`); `LOG_LEVEL=DEBUG` on the worker coincided with the nodus warm worker
  hanging on a trivial guest — suspected frame-channel corruption, unproven.

### Added — `AINDY_TOOL_IDEMPOTENCY_STRICT`: strict at-most-once on the tool seam (#755; IDEM-13)

- **Why it was wrong:** `FR-27` built the advisory lock that makes `EXACTLY_ONCE` hold under
  concurrency and wired it into the SYSCALL dispatcher only. `execute_tool` — the path a
  consumer's `EXACTLY_ONCE` tool actually runs on — never acquired it, so under contention the
  gate deduplicated nothing: a `pending` row is not a claim, every loser was counted `degraded`
  and executed. Measured on a live channel: five concurrent sends of one key delivered **five**
  messages against one ledger row. Reproduced at 8-way contention: 8 of 8 callers ran the tool.
- **What changed:** with `AINDY_TOOL_IDEMPOTENCY_STRICT=1` (**default off**, PostgreSQL only) the
  tool path takes the same lock across `reserve → tool → complete`; losers block and then replay.
  Same contention: 1 run, 7 replays, `degraded 0`. Wait ceiling
  `AINDY_TOOL_IDEMPOTENCY_STRICT_WAIT_SECONDS` (default **60s**, lower than the syscall path's 300
  on purpose); a timeout counts `degraded_lock_timeout` and proceeds rather than blocking.
- **Operators:** nothing changes unless you set the flag. If you do, watch
  `aindy_effect_gate_outcomes_total` — on PostgreSQL with the flag on, a non-zero `degraded` means
  misconfiguration rather than contention, and `degraded_lock_timeout` means a tool is slower than
  the wait. A blocked loser holds one pooled connection while it waits; size the pool for your
  duplicate fan-in.
- Across-process-crash exactly-once remains explicitly out of scope (inherited from FR-27).


## 2.22.0 — 2026-09-20

**Operator notes — read before upgrading.**

- **★ Schema change.** `SCHEMA_CONTRACT_VERSION` → `2026-09-20`, Alembic head → **`0020`**
  (`system_events.source` widens 32 → 128, FR-41 #730). On an existing deployment a bare
  `aindy-runtime bootstrap-schema` exits **3** (additive-reconcile-required): run
  `bootstrap-schema --reconcile`, or branch on exit code 3 (FR-14's path). Widening only —
  no row is rewritten. `downgrade()` narrows with `left(source, 32)`, lossy for rows written
  with a longer name after the upgrade.
- **★ An over-width `source` is now a contract violation at pipeline entry** (#730). A
  route name longer than 128 used to fail its required `execution.started` on every request at
  WARNING and proceed unrecorded; now, under `ENFORCE_EXECUTION_CONTRACT` (the default), the
  request fails before the handler runs, and with it off the violation is logged at ERROR once
  per name. Never truncated.
- **The agent resume route takes a body** (FR-38, #734): `POST /api/agent/runs/{id}/resume`
  `{"decision": "skip" | "abort", "note": "…"}` for a run parked at the authority gate on
  `nodus_vm`. A resume of such a run **without** a decision is refused (409) and the run stays
  parked. An ordinary (plan-declared) wait resumes exactly as before. An app-owned resume
  surface must pass the body through to `resume_agent_run_runtime(payload=)`.
- **`COMPLETED.steps_completed` counts successes only** (#734): a step skipped at the gate no
  longer reads as completed; `steps_total` is added beside it. A `skipped` `agent_steps` row
  now replays on a continued run (it used to execute again).
- **Deprecation with a date** (#733): `nltk` and `textstat` leave the runtime's dependencies in
  the release after this one, not before 2026-10-01. A consumer that imports either declares it.
- **The `[mcp]` extra no longer caps `mcp<2`** (#727): `pip install aindy-runtime[mcp]` resolves
  the newest 2.x; `nodus-mcp` 0.1.4 serves both majors. `nodus-lang` 5.14.0.
- **Planner-context / tool providers receive `user_id` as a string** (FR-39, #729) — a provider
  that read it as a UUID, or expected `db` in the context, must change (there is no `db` by
  design; open your own session).
- **Platform UI:** `@aindy/ui-kit` 2.1.0 — the SPA resolves bodies from `X-AINDY-Envelope`
  (#735). Reaches the container with this release's Dockerfile pin.
- **Decisions accepted:** DEC-067 (FR-40), DEC-068..070 (FR-38). Entries closed since 2.21.0:
  `MCP-SDK-2X-1`; shipped: FR-38, FR-39, FR-40, FR-41; `PACK-DEBT-6` at step 2 of 3.

### Changed — ★ schema step: `system_events.source` widens 32 → 128; an over-width source is refused at pipeline entry (FR-41, #730)

- **Operators: this release changes the schema** — Alembic `0020`, contract `2026-09-20`. An existing
  deployment's bare `aindy-runtime bootstrap-schema` exits **3** (additive-reconcile-required):
  run `bootstrap-schema --reconcile` or branch on exit code 3 (FR-14's path). Widening only; no
  row is rewritten. `downgrade()` narrows with `left(source, 32)`, which is lossy for rows written
  with a longer name after the upgrade.
- **Why it was wrong:** the pipeline writes every request's route name as `source`. At 32, a 33+
  character name raised `StringDataRightTruncation` inside the REQUIRED `execution.started` emit
  on every request; the pipeline caught it, logged a WARNING, recorded the side effect `failed`,
  and the request proceeded with **no execution record at all**. The app that found it had 8 of
  230 route names over the width, unrecorded since 2026-09-10.
- **Fail once, not per request:** a `source` that cannot fit the column is now a contract violation
  checked at pipeline ENTRY, before the handler — under `ENFORCE_EXECUTION_CONTRACT` (the default)
  the request fails; otherwise it proceeds and the violation is logged at ERROR once per name.
  Never truncated: a shortened source would collide across routes. The width is documented on
  `execute_with_pipeline`'s `route_name` and readable via
  `system_event_service.system_event_source_max_length()`.

### Changed — `nodus-lang` 5.13.0 → 5.14.0, `nodus-mcp` floor → 0.1.4 (`NODUS-UPGRADE-1`, #727)

- Bumped across **all three pin sites** the entry names — `pyproject.toml`,
  `AINDY/requirements.txt`, and the `Install MCP extra` CI step, which installs directly and so
  re-resolves a constraint fixed only in the first two.
- **No change at our call site, verified rather than assumed.** `NodusRuntime.__init__` has no
  `**kwargs`, so a renamed confinement argument raises instead of silently unconfining the guest.
  The public surface was diffed between 5.13.0 and 5.14.0 in a throwaway venv: **identical** — the
  version string is the only line that differs. All five arguments `nodus_runtime_kwargs()` passes
  (`allowed_paths`, `allow_subprocess`, `allow_network`, `allow_env`, `max_memory_mb`) are present.
- **Read the notes, per `NODUS-UPGRADE-2`: 5.14.0 fixes paths this runtime does not walk.**
  `#862` (a step over budget hung a `nodus serve` request forever — a one-line denial of service)
  and `#857`/`#858` (`--time-limit`, double-run of a self-running program) are `nodus serve` / CLI
  paths with **zero references** in `AINDY/`; we embed `NodusRuntime` directly. `#856` (a coroutine
  spawned through a foreign closure was owned by the wrong VM and dropped) is `spawn`/`run_loop`
  across module VMs. `#855` builds the TLS trust store **once per process** instead of once per VM —
  every guest's first HTTP call had paid ~0.5 s for it, so that is the one change a guest here
  observes.
- **`nodus-mcp` 0.1.4 is the release `MCP-SDK-2X-1` was waiting for** — `NodusServer` now branches
  per `mcp` SDK major at import, and the client adapter reads 2.x's `input_schema` (under 0.1.3
  every tool discovered from a 2.x server arrived with an empty schema and no error). The floor is
  raised to `>=0.1.4` here; the `<2` cap is decided on a test run, not on the release note.

### Changed — the `[mcp]` extra no longer caps `mcp<2` (`MCP-SDK-2X-1` CLOSED, #727)

- **What a green check means changed:** the CI `Install MCP extra` step now resolves to the newest
  `mcp` 2.x, so `Runtime Contracts` exercises `nodus-mcp`'s 2.x branch (`add_request_handler`),
  and no longer its 1.x branch. `nodus-mcp`'s own suite drives both.
- The cap had been right since 2026-07-31: `nodus-mcp` 0.1.2/0.1.3 called `Server.list_tools()`,
  which `mcp 2.0.0` removed, so an uncapped extra was broken at server-construction time. It was
  also hiding a second defect — under 0.1.3 every tool discovered from a 2.x server arrived with an
  **empty schema and no error** (`inputSchema` → `input_schema`).
- Lifted **in both places** the entry names (`pyproject.toml`, the CI step) — a cap fixed in one is
  re-resolved by the other — and **verified by a run, not the release note**: a throwaway venv with
  the runtime's `[test,mcp]` extras forced to `mcp 2.2.0` ran the three MCP suites plus
  `test_quota_accrual_orphan.py`: **43 passed, 0 skipped**, the live SSE round-trip included.
- `tests/unit/test_mcp_sdk_pin.py` deleted, as its docstring instructed. Operators who installed
  `mcp` by hand beside the extra may now move to 2.x; nothing requires it.

### Fixed — FR-39: the planner-context and tools-for-run hook contexts crossed the extension boundary as a `uuid.UUID`, which the boundary redacts (#729)

- `shared.py` built both contexts with `"user_id": _db_user_id(user_id)` — a `uuid.UUID` — and
  `sanitize_extension_context` turned it into `{"_redacted_type": "UUID"}` (and dropped `db`, by
  design). #708 (FR-36) fixed and tested the completion-hook builder only; these two had the same
  bug. **On the app's stack the planner-context provider had returned the bare base prompt on
  every plan since 2026-05-20 — every plan was made without the context the provider exists to
  supply — and nothing raised.**
- One builder, `build_provider_hook_context()`, for both: `user_id` is a **string**, a missing
  tenant stays `None`. `PROVIDER_HOOK_PRIMITIVE_KEYS` is the documented key set.
- The boundary test now runs over **every** tenant-bearing hook context the runtime builds, with a
  real `uuid.UUID`; an AST census refuses any hook call site that hands the registry an inline dict
  (how FR-36 and FR-39 both got in).
- `register_planner_context_provider` / `register_run_tool_provider` now document the contract:
  one sanitized argument, `user_id` is a str, **no `db` — open your own session.**
- **App side:** a planner-context / tool provider that reads `user_id` as a UUID or expects `db`
  in the context must change; the app's `AGENT-PLANNER-CONTEXT-BOUNDARY-1` is that change.
- Intake: FR-37, FR-38, FR-40, FR-41 filed as open in `TECH_DEBT.md`; the ledger's next is FR-42.

### Fixed — FR-40: on `nodus_vm`, the declared-args validation tally now reaches the api (#731; DEC-067)

- **Why it was wrong:** `execute_tool` counted `aindy_tool_args_validation_total{tool, outcome, mode}`
  and logged FR-33's `warn` line in whichever process ran it. On the `nodus_vm` backend that is the
  pool worker — its registry never serves `/metrics` and the pool opens it with `stderr=DEVNULL` —
  so "every step validated clean" and "validation never ran" were indistinguishable from the api,
  and the 2.20.0 recipe (leave at `warn`, watch `invalid` read zero, then `enforce`) could not be
  followed on the backend the app runs.
- Same mechanism as FR-35: the tally rides the worker reply as `args_validation` (the fifth deferred
  collection) and is recorded in the api — counter samples under the api's registry, and one `warn`
  WARNING per tool naming the call count, the errors and the origin. Deferral replaces observation
  in the worker; nothing is counted twice. Errors carried per tool are capped by
  `AINDY_TOOL_ARGS_VALIDATION_LEDGER_MAX` (default 32); counts are never dropped.
- **App side:** the recipe now holds on `nodus_vm` — read `outcome="invalid"` on the api's
  `/metrics` before flipping `AINDY_TOOL_ARGS_VALIDATION=enforce`.

### Deprecated — `nltk` and `textstat` leave the runtime's dependencies in the release after this one (PACK-DEBT-6, #733)

- The runtime pins `nltk==3.10.3` and `textstat==0.7.13` and **imports neither**; they were kept
  because `aindy-apps-monolith`'s search service imported both without declaring them — a consumer
  depending on what the runtime *installs* rather than what it *declares*. The app now declares
  them itself (its #391, 2026-09-20).
- **Both pins are removed in the next release after this one, and not before 2026-10-01.** Nothing
  changes in this release. A consumer that imports either package must declare it in its own
  `pyproject.toml` before then; one that already does (the app) sees no change at all.
- With the pins go the four `pip-audit --ignore-vuln` acceptances that existed only for them
  (`PYSEC-2026-97`, `GHSA-rf74-v2fm-23pw`, `PYSEC-2026-597`, `PYSEC-2026-3740`) — an advisory
  with no fix released closes by absence, which is the only way it ever closes.

### Added — FR-38: the authority gate reaches the `nodus_vm` backend (#734; DEC-068..070)

- **Why it was wrong:** `AUTHORITY-NEGOTIATION-1`'s census missed a fifth denial site —
  `execute_tool`'s own `check_tool_capability`, which is where a `nodus_vm` step is refused, in the
  pool worker, before any adapter code. Phases 1–2 (the declared variant, the WAIT gate) were wired
  on `agent_flow` only; on the backend the app runs a denied step failed the run with
  `capability.denied` ×3 and `on_denial="wait"` was never consulted.
- **Now, under `AINDY_AUTHORITY_NEGOTIATION` (still default off):** in the worker a denial negotiates
  one downgrade to a declared variant the token grants; failing that, a tool declaring
  `on_denial="wait"` halts the guest at the call and the segment chain parks the AgentRun
  (`waiting`, `wait_state.authority_gate`) mid-segment. The operator decides through the agent
  resume route, which now takes a body: `POST /api/agent/runs/{id}/resume`
  `{"decision": "skip" | "abort", "note": "…"}`. `skip` records the step `skipped` and re-drives
  the segment as a continuation (finished steps replay, the skip replays, the rest run); `abort`
  fails the run with the reason. A resume of a gate-parked run **without** a decision is refused
  (409) and the run stays parked; an unknown decision is refused (422) and recorded on the gate.
- `AUTHORITY_NEGOTIATED` is recorded from the worker; `aindy_authority_negotiation_total` counts
  worker resolutions in the api (they ride the reply, like `llm_usage`).
- **Consumer-visible:** a `skipped` step now replays on a continued run (it used to execute
  again); `agent_finalize_run`'s `COMPLETED` payload `steps_completed` counts successes only
  (a skipped step read as `1/1`) and gains `steps_total`. **App side:** its live resume surface
  should pass the decision body through to `resume_agent_run_runtime(payload=)`.

### Changed — platform UI: `@aindy/ui-kit` 2.0.0 → 2.1.0 — `request()` reads `X-AINDY-Envelope` (FR-37, #735)

- The kit's `request()` now resolves a body from the header the runtime has stamped since 2.6.0:
  an execution envelope is unwrapped there, and once the backend has been seen stamping, a bare
  `{data: …}` row is never again mistaken for an envelope by shape (FR-19's client half). Against
  a runtime older than 2.6.0 nothing changes. `unwrapEnvelope()`'s signature is unchanged.
- Reaches a container only when a release is cut AND the Dockerfile pin bumped (the SPA ships
  prebuilt in the wheel). Lockfile resolved on Linux by the `Platform Lockfile` workflow.


## 2.21.0 — 2026-09-17

**Operator notes — read before upgrading.**

- **No schema change.** `SCHEMA_CONTRACT_VERSION` stays `2026-09-16`, Alembic head stays `0019`.
  `bootstrap-schema` needs no `--reconcile`; compose needs nothing.
- **★ A route handler that raises is now rolled back** (`EVENT-OUTBOX-1`, #721). Before, the
  pipeline's `execution.failed` emit committed the request session as a side effect, so a handler
  that wrote without committing and then raised — an `HTTPException` included — kept those writes.
  It no longer does; a handler that *returned* is never rolled back. If an app route relied on the
  accident, it now has to commit before raising. Recorded on the envelope as side effect
  `handler.rollback`. (For app-side test suites that share one session between app and test: the
  app's rollback under a shared outer transaction erases the test's own fixture rows — a route
  that answers 4xx/5xx must be tested on a private engine; the runtime ships the recipe as
  `tests/fixtures/db.py::build_private_engine`.)
- **★ `user.id` is gone from `syscall.*` OTel spans** (#723; announced with this date in 2.20.0).
  `enduser.id` carries the same value — move any dashboard or alert filtering on it before upgrading.
- **Guest surface:** `call_tool(name, args, step_index)` gains an optional third argument
  (`RECOVERY-GRANULARITY-1`, #722). Compiled agent plans pass it; hand-written scripts are unchanged.
  On a crash continuation a recorded step returns with `replayed: true` on `__step_N_result` /
  `result.steps` — the key is present only when true.
- **`AINDY_EGRESS_ENFORCEMENT` semantics when ON** (#718): a tool that declared `isolation=` is now
  actually enforced (it never was), and a tool whose `env_spec` declares `authority.network="none"`
  is deny-all on both branches. The flag stays default-off; off, nothing changes.
- **Authority ends with the run** (#720): a capability token presented for a run in a terminal
  status is refused (`failure_class="permission"`) at the tool seam and the dispatcher. New counter
  `aindy_authority_lifetime_refusals_total{status, surface}`.
- **Audit joins** (#719): `syscall.executed` gains `capability`, `guarantee`, `action_id`;
  `capability.allowed` gains `action_id`. Additive; nothing renamed.
- **Decisions accepted:** DEC-046 / DEC-047 (`HTTP-SCOPE-GAP-1`, `CLI-EXEC-SURFACE-1` closed), plus
  DEC-048..066 across the five entries below. Five entries closed since 2.20.0: `EGRESS-INPROC-1`,
  `AUDIT-CORRELATION-1`, `AUTHORITY-LIFETIME-1`, `EVENT-OUTBOX-1`, `RECOVERY-GRANULARITY-1`.

### Removed — `user.id` on `syscall.*` spans (#723; DEC-036, deprecated with a date in 2.20.0)

- The `syscall.*` OTel span no longer carries `user.id`. It was emitted beside the semconv key
  `enduser.id` for one release (2.20.0) as announced; `enduser.id` carries the same value. A
  dashboard or alert filtering on `user.id` for syscall spans must move to `enduser.id` before
  upgrading.

### Changed — `CLAUDE.md` trimmed to the 40 KB Claude Code limit; the CI-evidence catalogue is now a governance doc (#717)

- `CLAUDE.md` went from 152,649 to ~36,000 chars. Claude Code warns and degrades at 40,000, so the
  authoritative agent-instruction surface had been over the limit it is loaded under. Every rule
  survives as one line; the narrative moved to where it belongs — `TECH_DEBT.md` (the record),
  `docs/governance/DECISION_LOG.md`, and the new **`docs/governance/TRUSTING_A_GREEN_CHECK.md`**,
  which holds the 15-variant "green check" catalogue, the vendored-shim rule and the three standing
  rules verbatim as a *living* doc (it expects a sixteenth variant).
- The pre-trim file is archived verbatim at `docs/archive/CLAUDE_md_2026-09-16_pre_trim.md`
  (outside the frontmatter check by design), so nothing that was written is lost — it is citable,
  not maintained.
- **What CI enforces changed:** `tests/unit/test_debt_registry_accuracy.py` ratchets the per-entry
  registry caps 1144/833 → **500/400 UTF-8 bytes**, the new high-water marks (472/379). The ratchet
  was the test's own stated maintenance action; the caps are never raised to fit a new entry.

### Fixed — `EGRESS-INPROC-1`: an isolated tool ran with no egress enforcement; the decision is now made once and enforced where the tool runs (#718; DEC-048..051)

- **The defect:** `execute_tool` computed the capability-policy domain allowlist and entered
  `egress_scope` around the IN-PROCESS call only. The `isolation=` branch returned before it, so
  the one tool the runtime distrusts enough to move out of process was the one tool the socket
  guard never covered — with `AINDY_EGRESS_ENFORCEMENT` on or off. The allowlist was computed for
  it and dropped. (Same shape as `CANCEL-REACH-1` residual 2, on the egress axis.)
- **Now:** `EgressDecision(mode, domains)` is resolved once, BEFORE the branch, from the policy
  domains and the tool's effective `authority.network` — `none` and `scoped`-with-no-list are
  deny-all, fail-closed. The in-process branch scopes it as before; the worker receives it as an
  additive request key (`egress`) and installs the guard **process-globally**, which also closes
  the raw-`threading.Thread` contextvar bypass there (still open in-process, by the guard's own
  docstring). The worker never reads policy.
- **Reported, not assumed:** when enforcement is on, the tool envelope carries
  `egress: {mode, mechanism}` (`socket_guard` | `socket_guard:worker` | `none`) and the
  `execute_tool` span carries `aindy.egress.mode` / `aindy.egress.mechanism`. A provider that
  cannot enforce a declared mode reports rather than refuses.
- **Behaviour change to read before enabling the flag:** a tool whose `env_spec` declares
  `authority.network="none"` is now deny-all on both branches when the flag is on — the tool seam
  previously ignored that axis. `AINDY_EGRESS_ENFORCEMENT` stays default-off; flag off, nothing
  changes and envelopes are byte-identical.
- Worker protocol: request gains optional `egress`; every reply gains `egress_mechanism`.

### Added — `AUDIT-CORRELATION-1`: the audit trail can join an effect to the dispatch that produced it (#719; DEC-052..055)

- `syscall.executed` payload gains three additive keys: `capability` (the authority the dispatch
  required), `guarantee` (the entry's declared execution guarantee) and `action_id` (the effect
  ledger row's unique key — `null` unless the idempotency gate engaged, so a reader can tell "no
  effect record" from "key dropped"). Every emit site, success and error.
- The tool path's admission event `capability.allowed` gains `action_id`. The id is now computed
  before the event (a pure hash of tool, args and run scope); the ledger is consulted where it
  always was, so event order is unchanged.
- The join is a **documented convention** on `uq_effect_records_action_id` — no foreign key in
  either direction, no schema change — and it is **time-bounded on both sides** (`syscall.executed`
  stays `operational` retention; effect records keep their TTL). The queries and rules are in
  `docs/runtime/IDEMPOTENCY_CONTRACT.md` §"Reconstruction join".
- Consumers: the keys are additive; nothing is renamed or removed.

### Changed — `AUTHORITY-LIFETIME-1`: a capability token is valid while its run is live, not while the clock says so (#720; DEC-056..059)

- A token presented for a run in a **terminal** status (`completed | failed | verify_failed |
  cancelled | refused`) is now refused at the two effect chokepoints — `check_tool_capability`
  (before the HMAC check) and the syscall dispatcher's agent gate. Before, `TOKEN_TTL_HOURS = 24`
  was the only bound: a run that finished in 90 seconds could present its token all day.
- The read is `CANCEL-REACH-1`'s existing own-session, per-run-cached status read, widened to
  return the status (`cancellation.run_terminal_status`). **No new read on the hot path**; a
  terminal answer is sticky for the process lifetime, so a finished run costs zero queries after
  the first. Fails OPEN (an unreadable status reads as live); the token's expiry stays the outer
  bound. `is_run_cancelled` is unchanged in behaviour.
- Refusal shape: `failure_class="permission"`, error `run <id> is <status>; authority ended with
  the run`. A **cancelled** run keeps its existing envelope (`failure_class="cancelled"`,
  `cancelled=true`) — it is now observed one step earlier on the tool path, before the effect
  ledger reserves anything.
- **A `waiting` run keeps its authority** — a parked run resumes with the same token. The token
  itself stays stateless: callers without a run (the planner path) see no change.
- New counter `aindy_authority_lifetime_refusals_total{status, surface}`; a cancel still moves
  `aindy_run_cancel_observed_total` as before.

### Changed — `EVENT-OUTBOX-1`: inside a request, a queued system event rides the handler's transaction; a handler that raises is rolled back (#721; DEC-060..062)

- **Events:** `queue_system_event` inside a pipeline now adds the `system_events` row to the
  handler's own session and never commits it itself; it rides whatever the handler commits next
  (the FR-30 execution-unit finalize is the last commit on every request). Before, the event was
  a dict in memory, written after the handler on its own commit under a swallowing `try` — a crash
  between the handler's commit and that flush kept the work and lost the record of it. The id
  returned is the row's id (it always was a client-side uuid). The post-handler pass still runs the
  derived effects (internal handlers, feedback signals, memory capture, webhooks, scheduler wake)
  once per event. Non-request paths (scheduler, worker, callbacks) are unchanged — they already
  wrote on the caller's session.
- **★ Behaviour change to read before upgrading — a handler that RAISES is now rolled back.**
  The pipeline rolls the request session back before recording `execution.failed`. Previously the
  failure event's own commit landed the handler's pending, uncommitted writes as a side effect; a
  route that raised (an `HTTPException` included) after writing without committing would keep
  those writes. It no longer does. A handler that *returned* is never rolled back, whatever the
  post-handler machinery does. Recorded on the envelope as side effect `handler.rollback`.
- The request's execution-unit row is committed where it is created (it used to ride the next
  commit), so the finalize that follows a rollback still finds it.
- **Test-suite rule** (for app-side suites that reuse the shared-session fixture shape): the app's
  rollback under a shared outer transaction erases the test's own fixture rows — a route that
  answers 4xx/5xx must be tested on a private engine (`tests/fixtures/db.py::build_private_engine`).

### Changed — `RECOVERY-GRANULARITY-1`: an agent step is durable as it completes, and a crash continuation replays recorded steps instead of re-running the segment (#722; DEC-063..066)

- On the `nodus_vm` backend the `AgentStep` rows were written in a batch only when a segment's
  guest script returned, and crash continuation re-ran a partial segment from its first step —
  every LLM call in it re-issued. Now the `call_tool` host function writes each step's row as it
  completes (own session, committed, before the script returns), keyed on the plan's step index.
- **Replay:** on a crash continuation, a step with a recorded `success` row returns the recorded
  result with `replayed: true` and the tool does not run — no LLM call, no usage, nothing reaching
  the effect gate. A fresh run never replays; a failed step re-executes.
- **Guest surface:** `call_tool(name, args, step_index)` — an optional third argument (arity
  `(2, 3)`). Compiled agent plans pass it; hand-written scripts that call `call_tool(name, args)`
  are unchanged and unrecorded. Consumers reading `output_state["__step_N_result"]` may see a
  `replayed` key on a continued run.
- Row semantics: a retried step overwrites its own row (one row per step, never one per attempt);
  `steps_completed` keeps FR-34's meaning. No schema change. The parent's segment-end write is now
  an upsert and emits no step event for a replayed step.
- Residual by design: a crash between the tool returning and its row committing re-runs that one
  step (mediated effects still dedup under DUR-2).

### Changed — `HTTP-SCOPE-GAP-1` and `CLI-EXEC-SURFACE-1` closed by decision (#723; DEC-046, DEC-047 accepted)

- No code change. DEC-046: a scope answers the VERB and a row filter answers OWNERSHIP; no
  cross-owner read path and no `:any` scope variant is added. DEC-047: the operator half of the
  runtime (resume, flow list/get, queue + DLQ, trace, health) stays HTTP-only — not
  syscall-addressable, no CLI. Both were recorded provisional in #716 and accepted by the owner.


## 2.20.0 — 2026-09-17

**Operator notes — read before upgrading.**

- **★ This release changes the schema — one additive column.** Alembic **`0019`** adds
  `background_task_leases.fence` (`BIGINT NOT NULL DEFAULT 0`); `SCHEMA_CONTRACT_VERSION` moves
  `2026-09-10` → **`2026-09-16`**. Docker compose runs `alembic upgrade head` before the server
  and needs nothing else. **Any other deployment:** a bare `aindy-runtime bootstrap-schema` now
  exits **3** (additive-reconcile-required) against an existing database — run
  `bootstrap-schema --reconcile`, or branch on exit code 3 (`FR-14`). No data is backfilled; a
  lease row that predates the column reads `fence = 0` and moves to 1 on its next takeover.
- **★ Deprecation with a removal date: `user.id` on `syscall.*` OTel spans.** This release emits
  `enduser.id` beside it (#706, DEC-036). **`user.id` is removed in the release after this
  one** — repoint any dashboard filter or sampler now.
- **Behaviour changes a client can see:**
  - A cancelled run's tool, a tool call missing its capability token, and a crashed
    capability-enforcement check are attempted **once**, not three times (#703, `RETRY-CLASSIFY-1`).
    Every `execute_tool` refusal and every syscall **error** envelope now carries `failure_class`
    (additive key; error envelopes only).
  - A failed agent run's `steps_completed` is now lower than before — it counts steps that
    **succeeded**, on both backends (#708, FR-34). "N of M done" is honest.
  - Under a leadership split, the *old* leader's `recover_orphaned_approved_runs` and
    `deferred_async_job_retry` log a warning and do nothing instead of re-dispatching work the new
    leader also dispatches (#705). The single-instance profile holds no lease and is unaffected.
  - A verify-failed agent run's execution unit now finalises as `failed`; it used to stay
    `executing` forever (#713). **Units of past verify-failed runs are still `executing` in the
    table — not backfilled.**
  - On the `nodus_vm` agent backend, tool-step LLM spend now reaches `/metrics`, the tenant
    window and `score.computed.llm_tokens` for the first time (#712, FR-35). Expect those readings
    to rise where they read zero; the governor's tenant window now moves on this backend.
- **New settings, all at inert defaults:** `AINDY_SYSEVENT_RETENTION` (**unset** = no job;
  `report` before `prune`, #704), `AINDY_TOOL_ARGS_VALIDATION` (**`warn`**; `enforce` refuses a
  plan whose args violate a tool's declared `args_schema`, #709), `AINDY_NODUS_LLM_LEDGER_MAX`
  (256, #712). See `AINDY/.env.example` for each.
- **What a green check means changed:** `Upgrade Path Guard` (both jobs) is a required check on
  `main` (#710) — every merge now proves the previous release's database upgrades to this build.
- **For the app team (`aindy-apps-monolith`):** all five FRs filed against 2.19.0 shipped here
  (FR-32 option 2, FR-33, FR-34, FR-35, FR-36). Two asks in the handoff: declare `args_schema` on
  your tools and drop the `Args:` prose convention; and **observe the first authority denial** on
  `leadgen.act` (`on_denial="wait"`, your #378) with `AINDY_AUTHORITY_NEGOTIATION` live — that is
  the second half of `AUTHORITY-NEGOTIATION-1` phase 3's evidence.

### Changed — background lease fencing: a stale leader's maintenance write is refused (`LEASE-FENCE-1`, #705)

**★ Operators: this release changes the schema.** Alembic `0019` adds
`background_task_leases.fence BIGINT NOT NULL DEFAULT 0` (schema contract `2026-09-16`). It is
additive, so a bare `aindy-runtime bootstrap-schema` exits **3** (additive-reconcile-required) on
an existing deployment — run `bootstrap-schema --reconcile`, or branch on exit code 3 (`FR-14`).
Docker compose runs `alembic upgrade head` before the server and needs nothing else.

- The lease's expiry bounds how long two background leaders can coexist (a GC pause, a disk
  stall) and did nothing about what the stale one *wrote* in that window; a job already running
  when the lease was lost ran to completion as leader. The row now carries a monotonic `fence`
  — 1 on first claim, unchanged on renew, +1 on every takeover — and the two leader-only jobs
  whose re-run is not harmless (`recover_orphaned_approved_runs`, which re-dispatches
  `execute_run`; `deferred_async_job_retry`, which re-dispatches a handler) read it `FOR SHARE`
  inside their own transaction before writing. A takeover cannot commit under an open fenced
  job, and a takeover that already committed refuses the stale leader's write.
- **Behaviour change:** under a leadership split, a maintenance job on the *old* leader now
  logs a warning and does nothing instead of re-dispatching work the new leader also dispatches.
  The `single-instance` (in-process) profile holds no lease and is unaffected.
- New metric `aindy_lease_fence_refusals_total{job}` — the only evidence the fence ever fired.
- `leadership.claim_lease()` returns a `LeaseHold(owner_id, fence, expires_at)`;
  `try_acquire_lease()` keeps its boolean contract. `background_leader_fence()` and
  `assert_lease_fence()` are the API for any future leader-only job that is not idempotent.
- Decisions recorded: DEC-030 … DEC-033. Design: `docs/design/LEASE_FENCE_DESIGN.md`.

### Changed — a failure carries a class; retries are decided by it, not by substring matching (`RETRY-CLASSIFY-1`, #703)

- Every `execute_tool` refusal and every syscall **error** envelope now returns `failure_class`
  beside `error`: one of `transient | cancelled | permission | not_found | invalid | fatal`.
  Only `transient` is retried. The syscall envelope change is additive (error envelopes only;
  `docs/runtime/SYSCALL_SYSTEM.md`).
- **Behaviour change:** a cancelled run's tool, a tool call missing its capability token, and a
  crashed capability-enforcement check were re-attempted up to 3× — their error text matched
  none of the nine substrings, so the classifier read *retryable*. Each is now attempted once.
  Any *other* error text is classified exactly as before (the substring table survives as the
  fallback for un-classed strings; an unmatched string is still `transient`).
- Compiled agent plans now emit `is_retryable_error(__result_N)` — the whole `call_tool`
  result — instead of `is_retryable_error(__result_N["error"])`, so a class `execute_tool`
  declared reaches the guest loop and a model-shaped error message cannot decide its own retry.
  The Nodus host function accepts a dict or a string.
- New metric `aindy_retry_classifications_total{site, failure_class, classified_by, decision}`,
  one increment per retry decision. `classified_by="substring"` is the residue the fallback
  table still owns. `flow.node.*` / `agent.step.*` failure events carry the record under
  `payload.retry`.
- `execute_with_retry` / `_execute_with_retry` removed from `AINDY/core/retry_policy.py` —
  zero callers (DEC-024). `is_retryable_error` now takes the result dict or a string.
- Decisions recorded: DEC-024, DEC-025. Design: `docs/design/RETRY_CLASSIFICATION_AND_CONTEXT_DESIGN.md`.

### Added — `system_events` retention: a class per event type, pruning leaves only (`SYSEVENT-RETENTION-1`, #704)

- New leader-only scheduler job `system_event_retention`, **registered only when
  `AINDY_SYSEVENT_RETENTION` is `report` or `prune`** — unset (the default) registers nothing, so
  upgrading changes no behaviour. `report` runs the selection on the interval and logs per-type
  counts without deleting; read one before the first `prune`. Any other value is treated as unset.
- Retention is a class per event **type**: `audit` (never pruned by age — every failure-shaped
  event, `capability.*`, `auth.*`, `platform.*`, dead-letter and recovery events), `operational`
  (90 days — the execution ledger, traces, signals, `autonomy.decision`) and `keepalive` (7 days —
  `watchdog.scan.completed`, `health.liveness.completed`). Overrides:
  `AINDY_SYSEVENT_RETENTION_OPERATIONAL_DAYS`, `_KEEPALIVE_DAYS`, `_INTERVAL_HOURS` (24),
  `_BATCH` (1000). **A type with no class is kept forever**; apps declare theirs with
  `register_event_retention(event_type, class)` (exact names or globs).
- **The job prunes leaves only.** A row referenced by `parent_event_id`,
  `agent_events.system_event_id`, `memory_nodes.source_event_id`/`root_event_id`, or either end
  of an `event_edges` row is never eligible regardless of class — four of those constraints would
  make the delete fail; the fifth (`event_edges`, `CASCADE`) would silently remove the causal
  edge `build_trace_graph` reads, which is why it is checked in the predicate.
- Deletes in committed batches. New metrics: `aindy_system_events_pruned_total{type}` and
  `aindy_system_events_unclassified_rows` (rows kept only because their type has no class —
  growth there is the ask to classify).
- Decisions recorded: DEC-026 … DEC-029. Design: `docs/design/SYSEVENT_RETENTION_DESIGN.md`.

### Added — OpenTelemetry GenAI semantic-convention spans and metrics (`OTEL-GENAI-SEMCONV-1`, #706)

- Three new span kinds, emitted additively at seams that already existed: **`chat {model}`**
  around every provider call (`gen_ai.provider.name`, `gen_ai.request.model`,
  `gen_ai.usage.input_tokens` / `output_tokens`, `gen_ai.response.model`, finish reasons;
  `enduser.id` and `gen_ai.conversation.id` when an attribution scope is active),
  **`execute_tool {tool}`** around the actual invocation in `execute_tool` (a refusal gets no
  span — it is an error envelope the caller already sees), and **`invoke_agent {agent_type}`**
  with the attribution scope's lifetime in `execute_run`, under which the other two nest.
  Attribute keys are read from the pinned `opentelemetry-semantic-conventions` package, so the
  emitted key is the current `gen_ai.provider.name`, not the renamed-away `gen_ai.system`.
- **The token meter now lives inside the `chat` span.** Provider clients call
  `op.record(response)` inside `with llm_operation(...)`; that is the one call to
  `observe_llm_usage`, so the `aindy_llm_*` counters are unchanged and counted exactly once as
  before. A client that meters directly, or traces without recording, is refused by the
  derived census in `test_token_meter.py`.
- New OTel metrics `gen_ai.client.token.usage` and `gen_ai.client.operation.duration`, through
  a `MeterProvider` initialised beside the `TracerProvider` and exported over the same
  `OTEL_EXPORTER_OTLP_ENDPOINT`. They sit **beside** the Prometheus `aindy_llm_*` counters,
  never instead of them.
- **`syscall.*` spans now carry `enduser.id` beside `user.id`.** `user.id` is deprecated and
  will be **removed in the release after this one** — repoint any dashboard filter now.
- No prompt or completion content is placed on any span; a test refuses any `gen_ai.input*` /
  `gen_ai.output*` attribute. Auto-instrumentation packages are not used.
- Decisions recorded: DEC-034 … DEC-038. Design: `docs/design/OTEL_GENAI_SEMCONV_DESIGN.md`.

### Fixed — app intake: FR-36, FR-34, FR-32 (#708)

- **FR-36** — the agent-completion hook context carried `user_id` as a `uuid.UUID`, which the
  extension-boundary sanitizer redacts to `{"_redacted_type": "UUID"}`; every first-party
  completion hook (the app's Infinity loop after an agent run) had failed on it since the surface
  existed. `user_id` is now a string, like `run_id`; `build_completion_hook_context` is the one
  builder and a test runs it through the real sanitizer with a real UUID.
- **FR-34** — `AgentRun.steps_completed` counted steps *attempted*; a run failing on step 2 of 2
  recorded 2/2, and that pair is the `score.computed` progress dimension. It now counts steps
  that **succeeded** on both backends (`agent_flow` in `nodus_adapter.py`; `nodus_vm` in
  `nodus_execution_service.py` — four sites the filing did not name, and the backend its
  observed runs were on). `current_step` is still the cursor. **Consumer-visible:** a failed
  run's `steps_completed` is now lower than before; the "N of M done" the console shows is honest.
- **FR-32** (option 2) — `memory_execute_loop` is now a runtime **default** a plugin may
  replace: `register_default_flows()` runs after plugin flows on both the API and the worker, so
  a plugin that registers `memory_execute_loop` wins. Before, the API registered the runtime's
  graph first (the plugin could only overwrite it) and the worker registered plugins first — two
  processes, two graphs. An app that declares its own loop may now delete its placeholder
  `memory_execution_orchestrate` node. No change to `POST /memory/execute` or its response.

### Added — a tool declares its argument contract; the planner sees it; `execute_tool` checks it (FR-33, #709)

- `register_tool(..., args_schema={...})` — a JSON-Schema-shaped object in the dispatcher's
  own dialect (`required` + `properties[].type`; other keywords carried, not checked). A
  malformed schema, or a `required` name not declared under `properties`, is refused at
  registration. `None` (the default) declares nothing — every existing tool is unchanged.
- The runtime's default `get_tools_for_run` surfaces `args_schema` on each tool dict, and the
  planner catalog renders `args={…}` for a tool that declares one — read from the dict, or from
  the registry by name when an app's provider omits the key.
- `execute_tool` checks `args` against the schema **before** dispatch (before any capability
  event), under **`AINDY_TOOL_ARGS_VALIDATION`**: `warn` (**default** — log + count, dispatch
  anyway; nothing changes on upgrade), `enforce` (refuse the step with `failure_class:
  "invalid"`, which `RETRY-CLASSIFY-1` never re-attempts), `off` (count only). New metric
  `aindy_tool_args_validation_total{tool, outcome, mode}` — read the `invalid` count under
  `warn` before flipping to `enforce`.

### Changed — `Upgrade Path Guard` is now a required check on `main` (#710)

- Both jobs of `upgrade-path-guard.yml` — `Upgrade Path — previous release → this build` and
  `Negative control — the guard must detect drift` — are required for merge, alongside the ten
  checks required since 2026-08-14 (`strict: true` unchanged). **This changes what a green PR
  means:** every merge now proves the previous release's database upgrades to this build
  (`bootstrap-schema` succeeds or exits 3 and `--reconcile` resolves it, then `serve` boots), and
  that the guard can see synthetic drift — so a release with no schema change cannot pass the
  main job vacuously without the control also passing.
- Promoted on the evidence `FR-14`'s entry asked for: 100/100 runs since it was built (#455), and
  on #705 (Alembic 0019) its `--reconcile` step ran rather than being skipped. Merge latency
  gains one ~3–4 minute job that already ran on every PR; nothing else changes for contributors.
- Docs only otherwise: `CLAUDE.md`'s branch-protection table (ten → twelve), and two stale
  lines corrected — FR-6 is fully shipped since 2.0.0 (the registry line said items 2+3 were
  open) and the `/auth/register` enumeration oracle is closed (the standing-decisions bullet
  said "to be fixed").

### Fixed — on the `nodus_vm` backend, a tool step's LLM usage now reaches `/metrics`, the tenant window, and the run (FR-35, #712)

- A tool that calls an LLM inside the Nodus worker was metered in the **worker's** registry —
  never scraped — and attributed to nothing; the app measured 1,965 DeepSeek tokens spent and
  every API-side reading zero, so the cost governor saw planning only. The worker now appends
  each call to a ledger (`llm_usage`, a fourth deferred collection on the worker reply beside
  `memory_writes` / `emitted_events` / `simulated_effects`) and **counts nothing itself**; the
  API process records the ledger under the reply's explicit subject (`run_id` /
  `execution_unit_id` / `user_id`). `aindy_llm_tokens_total`, `aindy_llm_calls_total
  {attributed="run"}`, the tenant window and `score.computed.dimensions.llm_tokens` read the
  spend on this backend for the first time.
- The `chat {model}` span (#706) the worker could never export is replayed by the parent with
  the worker's timestamps, marked `aindy.deferred`, under the current span.
- The governor's *reserve* runs in the worker under the forwarded attribution scope; it is real
  only with a Redis-backed resource manager (in-memory: the worker's window is empty — stated).
  `LLMBudgetExceededError` now declares `failure_class: "transient"`.
- New `AINDY_NODUS_LLM_LEDGER_MAX` (default 256): per-call records carried; the rest aggregated
  per (provider, model).
- **Also fixed, found building this:** the worker seam had dropped `failure_class` and
  `cancelled` from every tool result, so on `nodus_vm` a cancelled / refused / budget-exceeded
  step was still substring-classified in the compiled plan's guard (`RETRY-CLASSIFY-1`).
- Decisions recorded: DEC-040 … DEC-045. Design: `docs/design/FR35_GUEST_LLM_USAGE_DESIGN.md`.

### Fixed — an agent run's execution unit is finalised once, and a verify-failed run's unit now finalises at all (`EU-DOUBLE-FINALIZE-1`, #713)

- Three sites mirrored a terminal `AgentRun` status onto its execution unit and only one guarded
  on the unit already being terminal, so every completed run on the `nodus_vm` backend logged
  `[EU] invalid transition completed→completed` at finalize. Cosmetic — the second write was
  refused.
- **Not cosmetic:** the chain passed the *run* status `verify_failed` straight through, which
  is not a unit status; that transition was refused every time, and a verify-failed run's unit
  stayed `executing` forever. `ExecutionUnitService.finalize_for_run_status` is now the one rule
  (run vocabulary → unit vocabulary; `verify_failed` / `cancelled` / `refused` → `failed`; silent
  when already terminal), called by all three sites. **Operators:** units of past verify-failed
  agent runs are still `executing` in the table; this release does not backfill them.

## 2.19.0 — 2026-09-16

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move (`2026-09-10`) — no `AINDY/db/models/` or
  `memory_persistence.py` change this release. `bootstrap-schema --reconcile` is not needed.
- **★ One syscall removed: `sys.v1.agent.list_recent_durations`** (#693, DEC-022). It was
  experimental, unlisted in the SDK and the cross-repo rename guard, and its only caller in any
  repo was the runtime's own snapshot, which never received an answer from it. A dispatch now
  returns the standard `Unknown syscall` error envelope. `sys.v1.agent.count_runs` is unchanged.
  `SYSCALL_REGISTRY_MIN_COUNT` is 23; `/health` readiness compares against it and moved with it.
- **★ The system-state snapshot now counts agent runs** (#692). `compute_current_state` — the
  reading behind `active_runs`, `avg_execution_time`, `system_load` and `health_status` — had
  excluded every agent run since 2.0.0 (its two agent inputs were refused by the dispatcher
  and read as zero). Expect `active_runs` to rise and `health_status` to read less calm on a
  deployment with agent traffic; that is the true reading, not a regression. Found by the app
  team's `SYSCALL-SILENT-ERRORS-1`.
- **New setting, unset by default: `AINDY_NODUS_MAX_MEMORY_MB`** (#697, `SYSMAX-3` guest
  half). A per-execution memory ceiling for the Nodus guest VM, enforced by nodus-lang 5.13's
  `max_memory_mb`. Nothing changes until it is set. When set: the VM kills a script whose
  process has **grown** past the budget (a `sandbox` error, run fails); it bounds growth over
  the run, polled — not a single large allocation, which only an OS-level cap prevents; it
  applies to the guest path only; and on a host where the VM cannot read RSS a declared
  ceiling **refuses** the run rather than running it unbounded.
- **Plugin hosts (`hostile-third-party` / strong sandbox): a failed post-launch check now kills
  the worker on every path** (#694). Before, a failed strong-sandbox live verification through
  `restart_plugin_host` or an `execute_plugin_host` restart left the unverified worker running
  with the host reporting `running`. After any failed post-launch check the snapshot reads
  `lifecycle_state: backoff`, `pid: null`, and the real failure kind — one attestation violation
  now counts as one failure with `last_failure_kind: contract_violation` (it used to count as
  two, relabelled `runtime_failure`, with a doubled backoff).
- **`sys.v1.agent.undo` is re-entrant** (#696, `IDEM-12`): a second undo on the same run never
  re-invokes a compensator; the response gains `already_reversed: [action_type…]` (additive).
  Latent until now — no compensator is registered at HEAD.
- **Docs and guards, no behaviour change:** the route execution contract is enforced at
  request time only and the unwired boot-time AST validator is deleted (#698, DEC-023); no
  `waiting → completed` edge on an execution unit, by decision (#693, DEC-021 — a consumer
  mapping a paused task onto `waiting` should leave the unit `executing` or call
  `resume_execution_unit()` before completing); the two tenant-path guards and the two admin
  guards each share one rule (#699).

### Fixed — the system-wide state snapshot never counted agent runs (`SYSTEM-STATE-TENANT-1`, #692)

- `compute_current_state` (`AINDY/platform_layer/system_state_service.py`) reported
  `active_runs` and `avg_execution_time` without any agent run, on every call since 2.0.0.
  Its two agent inputs were fetched through `sys.v1.agent.count_runs` /
  `sys.v1.agent.list_recent_durations` with `user_id=None`; the dispatcher refuses an empty
  tenant before the handler runs, and the service read the error envelope as `0` / `[]`.
  Both numbers feed `system_load` and `health_status`, so a deployment's health could read
  calmer than it was.
- Why the obvious fix was wrong: a supplied tenant would not have helped — both syscalls
  scope to ONE user by construction, and this snapshot is not per-user. `AgentRun` is now
  read directly across every tenant, the way `FlowRun` always was in the same function.
- Consumer-visible: the next snapshot after upgrade includes agent runs. Nothing else in the
  response shape changes. Both syscalls stay registered (`count_runs` has an app consumer;
  `list_recent_durations` now has none — kept, removal is a separate decision).
- Found by the app team's `SYSCALL-SILENT-ERRORS-1` (their #365) from
  `aindy_syscall_outcome_total`; not filed as an FR. Test drives the real function on a seeded
  session and pins that the snapshot dispatches no syscall at all.

### Removed — `sys.v1.agent.list_recent_durations` (DEC-022, #693)

- The syscall is gone from `SYSCALL_REGISTRY`; `SYSCALL_REGISTRY_MIN_COUNT` 24 → 23. Its only
  caller in any repo was the runtime's own system-state snapshot, which dispatched it with no
  tenant and never received an answer (#692 moved that read to a direct query). It was
  `stable=False`, absent from the SDK, the app, Claw, the MCP allowlist and the cross-repo
  rename guard — but reachable through `POST /platform/syscall` by any holder of `agent.read`,
  so this is a consumer-visible removal. A dispatch now returns the standard
  `Unknown syscall` error envelope. `sys.v1.agent.count_runs` is unchanged.
- Operator note: `GET /health`-style readiness reads `len(SYSCALL_REGISTRY) >= floor`; both
  moved together, nothing to reconcile.

### Changed — execution-unit transition table: `waiting → completed` declined (DEC-021)

- No code change; the decision is recorded and pinned by
  `tests/unit/test_eu_transitions_dec021.py`. A unit completes only from `executing`; a
  `waiting` unit exits by resuming (`resume_execution_unit()`) and then completing, or by
  `failed`. Consumers mapping a paused human task onto `waiting` (the app's
  `TASK-EU-NOT-PERSISTED-1`) should either leave the unit `executing` across the pause or
  call `resume_execution_unit()` before completing — stepping `waiting → executing` by hand
  works but skips the `resumed` audit state.

### Fixed — an unverified strong-sandbox worker could be left running after a restart (`SANDBOX-EVIDENCE-1`, #694)

- `_start_record` (`AINDY/platform_layer/plugin_host.py`) now has one failure path for every
  post-launch check: mark the host with the failure's kind, force-kill the worker, re-raise —
  for every caller. Before, a failed strong-sandbox live verification
  (`_verify_post_launch_state` ≠ passed) only raised; `start_plugin_host` caught and killed
  it, but `restart_plugin_host` and `execute_plugin_host`'s restart sites do not wrap the
  call, so through them the unverified worker stayed alive with the host reporting `running`.
- `start_plugin_host` no longer marks a launch failure a second time. One hostile-third-party
  attestation violation used to be recorded as two failures with `last_failure_kind`
  relabelled `runtime_failure`; it now reads `contract_violation` once, and the restart
  backoff is computed from one failure, not two.
- Behaviour visible to an operator: after a failed post-launch check on any path, the host
  snapshot reports `lifecycle_state: backoff`, `pid: null`, and the real failure kind. A
  quarantined host asked to start again is no longer counted as a fresh failure.
- Test: `tests/unit/test_plugin_host_attestation_kill.py` — the real strong runner over a
  fake process, one attestation field broken, the process asserted dead through both entry
  points; mutation-tested 5/5. Closes the contract's invariant-11 coverage gap.

### Fixed — a second `sys.v1.agent.undo` re-invoked every compensator (`IDEM-12`, #696)

- `undo_run_effects` (`AINDY/core/effect_compensation.py`) is now re-entrant: an effect that
  already carries a `reversed` row in `effect_reversals` is skipped and listed under a new
  `already_reversed` key in the summary, so a deliberate second undo — or a retry with the
  idempotency gate off — never runs a compensator twice and never writes a duplicate
  `reversed` audit row. Only `reversed` suppresses; `irreversible` and `failed` rows leave the
  effect eligible, so a transient compensator failure stays retryable.
- Latent until now: zero compensators are registered at HEAD, so no deployment has double-
  compensated, and with none registered the only visible change today is the new key. An
  effect with no compensator is still re-surfaced (and re-logged) as `irreversible` on every
  undo, by design — surfaced, not hidden.
- Consumer-visible: `sys.v1.agent.undo`'s response gains `already_reversed: [action_type…]`
  (additive; the required keys are unchanged). No schema change.

### Added — `AINDY_NODUS_MAX_MEMORY_MB`: a per-execution memory ceiling for the Nodus guest VM (`SYSMAX-3` guest half, #697)

- New operator setting, unset by default (no ceiling — nothing changes until it is set). When
  set, every guest execution inherits `resources.memory_bytes` on the guest floor, translated
  to nodus-lang 5.13's `max_memory_mb`: the VM reads the worker's RSS when the script starts
  and fails the run with a `sandbox` error (`Memory limit exceeded: …`) once the process has
  grown past the budget. A per-execution `env_spec` may narrow the ceiling, never widen it.
- What it is and is not: it bounds memory **growth over the run**, polled by the VM — not a
  single large allocation, which only an OS-level limit (ulimit / cgroup / container cap)
  prevents. It applies to the guest path only; agent runs and flow nodes in the API process
  remain unbounded, so `SYSMAX-3` stays open.
- Fails closed: on a host where the VM cannot read RSS, a declared ceiling makes the run
  fail with `declared memory ceiling cannot be enforced on this host …` rather than run
  unbounded. With nothing declared, such a host is unaffected.
- `enforced_resources(spec, guest=True)` now lists `memory_bytes`; the default path's list is
  unchanged (`GUEST_RESOURCES_ENFORCED` vs `RESOURCES_ENFORCED`).

### Changed — route execution contract: the claim is corrected, the unwired boot-time validator is deleted (`ROUTE-AST-UNWIRED-1`, DEC-023, #698)

- `AINDY/core/route_execution_guard.py::validate_registered_route_execution` — an AST walk that
  was documented as a "boot-time refusal" of routes bypassing the execution pipeline — is
  removed, with its call-graph machinery. It was never called by the application and, by its
  own test, rejected a working route (a module-level alias of `execute_with_pipeline`). No
  behaviour changes: the request-time wrapper installed by `enforce_registered_route_execution`
  was always the only enforcement, and still is.
- What is enforced, stated precisely for the first time in the module docstring and
  `EXECUTION_CONTRACT.md`: on each request, a router that declared `require_execution_context`
  and returned without entering the pipeline fails with `RouteExecutionViolation`; routers
  registered without the dependency (admin, user-owned agents, automation logs) are wrapped
  but not required.
- What CI now proves: every non-exempt route `register_routes` installs on the real app is
  wrapped — a derived census replacing a one-route check.

### Changed — the two tenant-path guards and the two admin guards each share one rule (#699)

- `TenantContext.validate_memory_path` and `memory_address_space.validate_tenant_path` now
  both call `kernel.tenant_context.tenant_owns_memory_path`. Visible differences: the exact
  tenant root `/memory/{tenant}` is inside the namespace for both (the kernel guard used to
  refuse it); paths are slash-normalised before comparison for both; an empty tenant owns no
  path for both (the kernel guard used to accept `/memory//…` on a raw prefix match). The
  kernel guard had no production caller, so no served behaviour changes; MAS's answers are
  unchanged for every well-formed path.
- `require_admin_principal` and `require_platform_admin_access` share `is_operator_principal`
  (a session is an operator iff `is_admin`; an API key iff it carries `platform.admin`).
  Behaviour unchanged. The tree gate's docstring now states, for the first time, that it
  admits any API key by design because every `/platform` route enforces its own scope —
  use `require_admin_principal` for an operator check. Closes `KEY-SCOPE-ESCALATION-1`.

## 2.18.0 — 2026-09-16

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move (`2026-09-10`) — no `AINDY/db/models/` or
  `memory_persistence.py` change this release. `bootstrap-schema --reconcile` is not needed.
- **★ Two restart / multi-instance correctness fixes, both pre-existing on every release:**
  - **A run parked before a restart now resumes on the first wake of the new process** (#689,
    the app team's FR-31). Before, a resume answered `resumed: true` and the run stayed `waiting`
    forever until some script had run in the process. The "run any script first" workaround is
    retired. This also makes an agent run parked by the 2.17.0 authority WAIT gate survive a
    restart — its flow name had never been registered anywhere.
  - **On a multi-instance deployment in thread mode (the default), a flow wait claimed from an
    instance that died is now actually resumed** (#686). Before, the claim moved only the
    execution unit — on a session that then rolled back — and logged `Cross-instance resume
    claimed run_id=…`; the run stayed `waiting`. Runs already stuck this way resume on the next
    boot's rehydration.
- **★ One consumer-visible change on `POST /platform/flows/runs/{id}/resume`:** each result now
  carries `woken: bool`, and **`resumed` means *woken*, not "payload stored"**. A resume with
  nothing registered to wake answers `200` with `payload_injected: true, woken: false,
  resumed: false` and a WARNING; the payload stays on the row and is delivered on the next wake
  after rehydration. A client that keyed on `resumed: true` to mean "stored" should read
  `payload_injected`. (The app's routers do not call this route — checked in their 2.17.0
  adoption.)
- **One removal (#688): `AINDY.runtime.nodus_builtins` and `nodus_worker.WorkerWaitSignal` are
  gone.** Nothing imported either (the app grepped: 0 hits). The guest wait they documented could
  never have worked — a host-function exception does not propagate out of the nodus guest on any
  version. The guest wait is now **`await_event(event_type, schema)`** (DEC-017): halts the
  script at the call on the first run, returns the payload on the resumed run; the three state
  keys remain the wire contract and still work if set directly.
- **Boot log changes (#685):** the `[rehydrate] Found N waiting EU(s)` / `WAIT rehydration
  registered N EU(s)` lines are gone with the step that emitted them (its callback never
  committed; the flow path already resumes the unit). The condition code
  `wait_eus_rehydration_failed` is retired — still listed, never emitted.
- **Fixed, latent:** a flow run that completed with no `user_id` or `workflow_type` on its row
  left its execution unit `executing` forever; the unit's `completed` transition is now
  unconditional (#685). Route-started flows always carried both, so live tables should not change.
- **CI now guards a defect class** (#686): a function that opens its own session and writes
  through it without committing fails the unit job (`test_own_session_commits.py`). Four such
  callbacks were found and fixed across #673, #679, #685 and #686.
- **Decisions have a register again** (#687, DEC-010): every decision made in conversation is
  recorded as `DEC-NNN` in `docs/governance/DECISION_LOG.md` in the PR that acts on it;
  `DEC-011..020` back-fill this week's. Docs-only; no runtime change.

### Removed — the boot-time EU-level WAIT rehydration; a flow's unit is finalised unconditionally (`EU-WAIT-SIGNAL-DEAD-1` follow-up, #685)

- `AINDY.core.wait_rehydration.rehydrate_waiting_eus` is gone, with its startup step. It
  re-registered every `execution_units` row in `waiting` with a scheduler callback that never
  committed, and every such unit belongs to a flow run whose own rehydration already resumes it
  (with a commit). Boot logs lose the `[rehydrate] Found N waiting EU(s)` / `WAIT rehydration
  registered N EU(s)` lines. Nothing an operator did depends on them.
- The condition code `wait_eus_rehydration_failed` is **retired**: still listed, never emitted.
  Dashboards filtering on it keep parsing; `flow_run_rehydration_failed` is the live one.
- **Fixed, latent:** a flow run that completed with no `user_id` or `workflow_type` on its row
  (a scheduler-resumed run can have neither) left its execution unit `executing` forever — the
  unit's `completed` transition lived inside a memory-capture hook that returned early. It is
  now unconditional. Route-started flows always carried both, so the app's live tables should
  show no change.

### Fixed — a flow wait claimed by another instance is now actually resumed (`SESSION-COMMIT-1`, #686)

- **Multi-instance deployments in thread mode (the default):** when the instance holding a
  parked flow run died and another instance claimed its wait from the Redis registry, the
  claim moved only the run's execution unit — on a session that then rolled it back — and never
  resumed the run. The run stayed `waiting` forever while the log said
  `Cross-instance resume claimed run_id=…`. The claimed callback now rebuilds the real resume
  (claim → unit → flow) from the registry entry and commits; when the run cannot be rebuilt on
  the claiming instance (its flow is not registered there, or the entry predates FR-15 and
  carries no run id) the unit is moved and committed and a WARNING names the run that was not
  resumed. Single-instance deployments and distributed mode are unaffected.
- **Runs already stuck by this** (`flow_runs.status='waiting'` with no scheduler entry on any
  live instance) resume on the next boot's rehydration, which re-registers every waiting run.
- **CI now guards the class** (`tests/unit/test_own_session_commits.py`): any function that opens
  its own session and writes through it without committing fails the unit job. Four such
  callbacks were found and fixed across #673, #679, #685 and this PR; this is what a green check
  means for that shape from now on.

### Added — `await_event(event_type, schema)` is the Nodus guest wait; `nodus_builtins.py` removed (DEC-017, #688)

- A guest script suspends its flow with **`let payload = await_event("event.name", <schema or nil>)`**:
  on the first run the call sets the wait and halts the script exactly there; on the resumed run
  the same call returns the payload delivered by `POST /platform/flows/runs/{id}/resume`. Pass a
  schema (syscall dialect) to make the wait typed — a non-matching resume is refused with 422 —
  or `nil` for untyped. The three state keys (`nodus_wait_requested`, `nodus_wait_event_type`,
  `nodus_wait_resume_schema`) remain the wire contract and still work if set directly.
- **Why not `wait`:** it is a reserved nodus built-in and cannot be registered over.
- **Removed:** `AINDY.runtime.nodus_builtins` (the documented-but-never-wired `event.wait()` /
  `memory.*` namespaces) and `nodus_worker.WorkerWaitSignal`. Nothing imported either; the
  design they implemented — a host exception propagating out of the guest — is impossible on
  every nodus version (host exceptions are swallowed into the script result).
- Everything before `await_event()` runs again on resume; the script starts with an empty
  namespace plus `nodus_received_events` (DEC-012). Guard phase-1 effects with the
  `if (get_state("nodus_received_events") == nil)` branch unless they are mediated.

### Fixed — a run parked across a restart resumes on the first wake of a fresh process (app FR-31, `RESUME-FLOW-UNREGISTERED-1`, #689)

- **A Nodus run parked before a restart could not be resumed until some script had run in the new
  process**, and the first attempt silently orphaned it (`resumed: true` on the wire, run `waiting`
  forever, one `not in FLOW_REGISTRY` WARNING). `nodus_execute` is now registered at boot — in the
  API and in the worker, which never registered the runtime-owned flows at all — and the resume
  path resolves it on a miss as well. Pre-existing on every release; found by the app team on the
  2.17.0 upgrade's own verification step. The "run any script first" workaround is no longer needed.
- **An agent run parked by the authority WAIT gate (2.17.0) now survives a restart.** Its flow
  name, `agent_execution`, was never registered anywhere. It is resolvable for **resume only** —
  deliberately not registered publicly, since a `FLOW_REGISTRY` entry is startable through
  `sys.v1.flow.run` and the agent flow checks tool capability only when an `execution_token` is
  present (DEC-020).
- **A wake whose flow this process genuinely does not hold re-arms the wait** instead of consuming
  it; the run is not claimed and the next wake (after the plugin loads, or on another instance)
  resumes it.
- **`POST /platform/flows/runs/{id}/resume` now reports `woken`** on each result and `resumed`
  means *woken*, not "payload stored". A resume with nothing registered to wake answers
  `payload_injected: true, woken: false, resumed: false` (200) and warns; the payload stays on the
  row and is delivered on the next wake after rehydration. Clients that keyed on `resumed: true`
  to mean "stored" should read `payload_injected`.


## 2.17.0 — 2026-09-15

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move (`2026-09-10`) — no `AINDY/db/models/` or
  `memory_persistence.py` change this release. `bootstrap-schema --reconcile` is not needed.
- **★ One removal (#679): `AINDY.core.execution_gate.ExecutionWaitSignal` is gone.** Nothing in
  any repo raised it; importing the name now fails. A request's `execution_units` row can no
  longer enter `waiting` by any path — it completes when its handler returns. Rows of a route
  type still `waiting` predate this and are unreachable: retire them with
  `UPDATE execution_units SET status='failed' WHERE status='waiting' AND source_type='route';`
  (the ~10 kept as FR-29 evidence included).
- **★ Three unflagged behaviour changes on paths you may already use:**
  - **`POST /platform/flows/runs/{id}/resume` no longer silently fails to wake the run when the
    payload carries a `correlation_id` key of your own** (#678). Before, the payload was injected
    and the wake vetoed — `resumed: true` on the wire, run parked forever. Runs stuck `waiting`
    with `state.event` already set are this; resume them again.
  - **The same route can now answer `422`** — only for a run whose waiting node declared a
    `resume_schema` (#677). No in-tree node declares one yet; a client that never sees 422 today
    will not start seeing it until a flow opts in.
  - **A cancelled agent run stops sooner** (#682): a syscall dispatched inside its execution
    span is refused before the handler runs, and an isolated tool's worker is terminated and
    killed instead of running to its 120 s budget. Cancelled runs may report more refused
    effects and fewer completed ones than before; that is the mechanism, measurable on
    `aindy_run_cancel_observed_total{surface}` (`syscall`, `tool_worker` are new labels).
- **New, opt-in, all default-off / declaration-gated:** named flow predicates
  (`{"target", "when": "<name>"}` + `@register_predicate`, #680); typed wait payloads
  (`resume_schema` on a WAIT / `nodus_wait_resume_schema` in a guest, #677); the authority WAIT
  gate (`register_tool(on_denial="wait")`, behind the existing `AINDY_AUTHORITY_NEGOTIATION`,
  #681). **Migration note for #680:** converting an existing edge from `condition` to `when`
  changes that flow's graph signature once, so runs suspended on it at upgrade time are
  quarantined — migrate flows with parked runs behind a drain. Every existing flow's digest is
  unchanged by this release.
- **New counters:** `aindy_flow_resume_payload_total{outcome}`,
  `aindy_authority_negotiation_total` gains `waiting | gate_skip | gate_abort`,
  `aindy_run_cancel_observed_total` gains `syscall | tool_worker`.

### Added — a resume payload is checked against what the waiting node declared (`WAIT-TYPED-CONTRACT-1` phase 1, #677)

- A flow node returning `WAIT` may declare **`resume_schema`** — in the syscall registry's own
  schema dialect (`required` + `properties[<name>].type`), validated by the same function
  `SyscallDispatcher.dispatch()` applies to syscall inputs. The runtime records it on the run
  (`state["__pending_request"] = {node, event, schema}`, only when declared) and
  **`POST /platform/flows/runs/{id}/resume` now answers `422`** — with the validator's errors
  under `detail.errors` — for a payload that does not satisfy it. Nothing is injected, nothing
  is woken; the run stays `waiting` and the caller may correct and retry.
- Nodus scripts declare it with a third state key beside the two wait keys:
  `set_state("nodus_wait_resume_schema", {...})`.
- New counter `aindy_flow_resume_payload_total{outcome="accepted|rejected|untyped"}`.
- **No behaviour change for any existing flow**: a wait that declares nothing is `untyped` and
  accepts any payload, exactly as before. Why it was worth adding: an untyped resume with an
  empty payload was *accepted*, the wait consumed, and Tutorial 2's script failed on its re-run
  — the malformed resume was not refused at the door, it destroyed the run one step later.
- Deliberately a state key, not a column — no schema step, no `bootstrap-schema --reconcile`
  owed. Consequence: the DUR-4 history fold does not reconstruct the record, so a run recovered
  from a torn snapshot resumes untyped (absent is never a mismatch).
- Recorded decision: a resumed Nodus script does **not** get its prior `nodus_output_state`
  seeded back — the two-phase run-from-the-top shape stays the contract.

### Fixed — one correlation rule for waking a wait, on every instance; a run-scoped wake is decisive (`WAIT-PAYLOAD-PATH-1`, #678)

- **`POST /platform/flows/runs/{id}/resume` no longer fails silently when the payload carries a
  `correlation_id` key.** The route read that key as the wake's correlation; if it differed from
  the run's trace (a client's own reference always does), the payload was injected and the wake
  was vetoed — `resumed: true` on the wire, run parked forever. A wake that names a run is now
  never vetoed by correlation. If you have runs stuck `waiting` with `state.event` already set,
  this is why; resume them again.
- The local scan and the cross-instance fallback applied different correlation rules — a wait
  registered without one resumed locally on any emit and never on another instance (it waited
  for the resume watchdog). One predicate now (`scheduler/common.py::correlation_admits`): veto
  only when both the wait and the emit carry a correlation and they differ.
- Decided and documented: the event bus never carries a payload. The payload's home is the run's
  row, committed before the wake — which is what makes a resume reconstructible from `run_id`
  alone. Any future payload path writes the row, then wakes by `run_id`.

### Removed — `ExecutionWaitSignal`; a request's execution unit can never enter `waiting` (`EU-WAIT-SIGNAL-DEAD-1`, #679)

- `AINDY.core.execution_gate.ExecutionWaitSignal` is gone, with the pipeline branches that
  honoured it. It promised that a route handler could park the *request's* execution unit to
  be resumed later — unfulfillable by construction (a route has already answered its client;
  nothing re-executes a request), raised by nothing in any repo, and its resume callback
  rolled back on session close, so a parked unit stayed `waiting` forever. Importing the name
  now fails; no consumer did.
- Behaviour: a request's `execution_units` row always reaches `completed`/`failed` when its
  handler returns, whatever shape the handler returned. The pipeline no longer emits
  `execution.waiting` or sets `metadata.eu_wait_for` (both were reachable only via the signal).
- **Operators:** any `execution_units` row of a route type still in `waiting` predates this
  and is unreachable by any path — including the ~10 the app kept as FR-29 evidence. The
  retire `UPDATE` offered in the 2.16.0 handoff applies to them.

### Added — named flow predicates; a named decision is part of the graph signature (`FLOW-PARALLEL-1` phase 3a, #680)

- A conditional edge may declare `{"target": …, "when": "<name>"}` naming a predicate registered
  with `@register_predicate("<name>")` (a pure function of state), beside the existing
  `{"target": …, "condition": <callable>}` form. `"default"` is built in and always matches — the
  named form of `lambda s: True`. An ordered list of `when` edges ending in `default` is a
  switch-case: first match wins, explicit default, and a non-terminal node with no match fails
  the run (as before).
- **A `when` naming an unregistered predicate fails the run** with the name in the reason — it
  never silently falls through. Rebinding a registered name to a different callable is refused.
- **The graph signature now includes the NAME of a named predicate.** Rename or reroute the
  decision gating a named edge and a run suspended under the old decision is quarantined on
  resume (`FLOW-GRAPH-SIGNATURE-1`'s documented blind spot, closed for named edges; callable
  predicates are still not hashed).
- **Migration note:** converting an existing edge from `condition` to `when` changes that flow's
  signature once, so runs suspended on it at upgrade time are quarantined. Migrate flows with
  parked runs behind a drain. The runtime's own flows (`AGENT_FLOW`, `NODUS_SCRIPT_FLOW`) are
  unchanged for exactly this reason; every existing flow's digest is byte-for-byte what it was.
- Recorded decision: `SwitchCaseEdgeGroup` (design §8 phase 3b) is not being added — the `when`
  list already has its semantics.

### Added — a refused agent step can park the run for an operator's decision (`AUTHORITY-NEGOTIATION-1` phase 2, #681)

- `register_tool(..., on_denial="wait")` (default `"fail"`, today's behaviour). When a tool is
  refused for lack of authority and no declared `degraded_variant` recovers it, the agent run
  now **parks** instead of failing: the `FlowRun` waits on `agent.authority.decision`, the
  `AgentRun` is `waiting` with a durable `wait_state`, and the accumulated steps survive.
- Resume with `POST /platform/flows/runs/{flow_run_id}/resume`,
  `{"event_type": "agent.authority.decision", "payload": {"decision": "skip"|"abort", "note": "…"}}`.
  `skip` records the step as `skipped` and continues; `abort` fails the run with your reason.
  There is no `grant` — the gate cannot widen authority; an unknown decision re-parks the run
  (recorded as `last_refused_decision`); a payload without `decision` is refused with `422`.
- Behind the existing `AINDY_AUTHORITY_NEGOTIATION` flag (default off). Counter labels added:
  `waiting`, `gate_skip`, `gate_abort` on `aindy_authority_negotiation_total`.
- **Fixed on the way, on the default `agent_flow` backend:** a failure that happened *after* a
  resume never reached the `AgentRun` (it stayed `waiting`/`executing`); the run is now marked
  `failed` and its execution unit synced, whichever thread finishes it.

### Fixed — a cancelled agent run is refused at the syscall dispatcher, and its isolated tool worker is killed (`CANCEL-REACH-1`, #682)

- **Second chokepoint:** a syscall dispatched inside a cancelled run's execution span is now
  refused before its handler runs (`aindy_run_cancel_observed_total{surface="syscall"}`). The
  run identity is read from the execution span (`llm_attribution_scope`), so nothing changes
  for routes that are not agent runs. If the syscall had reserved an `EXACTLY_ONCE` effect
  record, the refusal completes it `failed` rather than leaving it `pending`.
- **Isolated tools (`register_tool(isolation=…)`):** a cancelled run's isolated tool is no longer
  spawned at all — the isolated branch used to return before the cancel check — and one that
  is already running is **terminated and killed** when the run is cancelled (polled every 0.5 s;
  the predicate's 2 s TTL bounds database reads), reported as
  `{surface="tool_worker"}`. Before this the worker died only to its 120 s budget; the claim
  that the path was "hard-killable by its isolation class" described a mechanism nothing
  invoked.
- The cancel check on the in-process tool path now also finalizes a reserved idempotent effect
  record `failed` on refusal (it returned without doing so).
- Unchanged: cancellation is still cooperative for an in-process tool already executing, still
  fails open on an unreadable status, and still never queries per effect.


## 2.16.0 — 2026-09-15

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move (`2026-09-10`) — no `AINDY/db/models/` or
  `memory_persistence.py` change this release. `bootstrap-schema --reconcile` is not needed.
- **★ One unflagged behaviour change (#673, the app team's FR-30): a request's `execution_units`
  row now actually reaches `completed` / `failed`.** It never had — on every release since the
  table's first row the terminal status was flushed and rolled back on session close, so every
  route-sourced unit sat `executing` forever (900+ on the app's stack). Anything counting units
  by status will see `executing` drop to *in flight* from the first request after upgrade.
- **One-off cleanup, optional:** the rows already `executing` stay. To retire them:
  `UPDATE execution_units SET status='failed' WHERE status='executing' AND source_type='route'
  AND created_at < '<upgrade time>';` — leave non-`route` rows alone. (2.15.0's `waiting` cleanup
  still applies if not yet run.)
- **The `[rehydrate] waiting_flow_runs seed failed … ForeignKeyViolation` lines at boot stop.**
  They fired once per waiting execution unit on every boot, on every release — the seed used a
  unit id as a run id. Log noise only; nothing was lost.
- **Boot Smoke on the published wheel retries the PyPI install** (#672) — a CI-meaning change,
  no runtime change.

### Fixed — a request's execution unit now actually reaches `completed` / `failed` (`EU-FINALIZE-UNCOMMITTED-1`, app FR-30) (#673)

Filed by the app team on 2026-09-15 while verifying 2.15.0. **Every route-sourced
`execution_units` row on a live stack has sat `executing` forever, since the table's first row**
(900+ on theirs, 19 more per Tutorial 2 pass), with `execution.completed` on every trace and
nothing logged. `_safe_finalize_eu` wrote the terminal status through
`ExecutionUnitService.update_status`, which only **flushes**; it was the last write on the request
session, the `execution.completed` emit before it had already committed, and `get_db` closes
without committing — so the status was rolled back on every request. The finalize returned True
and the envelope recorded `execution_unit.finalize.completed: ok`; the row disagreed.

- **`_safe_finalize_eu` commits after a successful `update_status`.** Terminal route units now
  read `completed` or `failed`; an operator console's `executing` count means *in flight*.
- **Rows already `executing` are not touched.** Retire them by hand if you count by status:
  `UPDATE execution_units SET status='failed' WHERE status='executing' AND source_type='route'
  AND created_at < '<upgrade time>';`
- **★ The `waiting_flow_runs` rehydration seed skips an id that is not a flow run** (FR-29's
  addendum). `rehydrate_waiting_eus` seeds with `run_id=eu_id` for every waiting unit, and a
  unit id is never a flow-run id — on Postgres that seed raised `ForeignKeyViolation` for every
  waiting unit on every boot since it was written, logged `[rehydrate] … seed failed (non-fatal)`.
  The `flow_runs`-exists guard now lives in the shared seed (both callers). Ten such lines per
  boot on the app's stack, from the units FR-29 leaked; zero now.
- **Correction to the 2.15.0 entry above:** it said FR-29 was "almost certainly the 105
  `job|route` / `flow|route` units left stuck" by the 2026-09-13 tutorial run. Wrong — those
  were `executing`, which is this defect; FR-29 leaks `waiting` rows. Two defects, two statuses.
- **Why no existing test could see it:** the shared test fixtures put the app's request session
  and the test's reading session on one connection inside one outer transaction, where a flushed
  UPDATE reads exactly like a committed one — the FR-29 route tests asserted `completed` and
  passed on the broken code. The new suite reads through a separate connection with no shared
  transaction and runs a liveness control first (a flush-then-close must read as rolled back).
  Mutation-checked: commit removed → 3/3 route tests fail; seed guard removed → its test fails.
  **Not re-run live.**

### Changed — Boot Smoke retries the PyPI install instead of failing on index lag (#672)

On the `v2.15.0` tag, `publish.yml`'s Boot Smoke on the published wheel failed with
`No matching distribution found for aindy-runtime==2.15.0` seconds after the upload, and the
GitHub release was skipped; a `--failed` rerun passed. The smoke's gate probes PyPI's JSON API
at the origin (200 the moment the upload lands) while `pip install` resolves through the simple
index behind PyPI's CDN, which lagged by minutes — two caches, two answers. The install step in
`smoke-postgres.yml` now retries up to 10× at 30 s with `--no-cache-dir` and fails loudly if the
version never becomes resolvable. **What a green means is unchanged; what a red means is
narrower:** it is no longer "the CDN was slow". Nothing in the package changed.

## 2.15.0 — 2026-09-14

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move (`2026-09-10`) — no `AINDY/db/models/` or
  `memory_persistence.py` change this release. `bootstrap-schema --reconcile` is not needed.
- **★ One unflagged behaviour change (#670, the app team's FR-29):** a request that *reads* a
  waiting run, or *starts* a script that suspends, no longer has its own execution unit parked.
  Visible: the pipeline envelope of `POST /platform/nodus/run` (and any route returning a
  `WAITING` record) says `status: "success"` with `data.status: "WAITING"` where it said
  `status: "waiting"` + `metadata.eu_wait_for: "unknown"`; its trace carries
  `execution.completed`, not `execution.waiting`. Consumers reading `data.status` are unaffected.
  A consumer's `register_flow_result("flow_run_get", result_key=…)` can stay — it no longer
  arms anything.
- **One-off cleanup, optional:** every `GET …/runs/{id}` of a parked run on an app-profile
  server, and every `POST /platform/nodus/run` whose script suspended, left one
  `execution_units` row in `waiting` under `source_type='route'` on every release before this
  one. Nothing wakes them and nothing in this release touches them. If your dashboards count
  units by status: `UPDATE execution_units SET status='failed' WHERE status='waiting' AND
  source_type='route';` — the run-level rows (`source_type` ≠ `route`) are real waits, leave
  them.
- **Dependencies (#669):** `click` 8.5.0, `jiter` 0.16.0, `psycopg2` 2.9.13, `tqdm` 4.70.1;
  platform SPA `react` 19.3.0 / `vite` 8.3.0. No consumer-visible change expected.

### Fixed — reading a waiting run no longer parks the reader's execution unit (`WAIT-DETECT-SHAPE-1`, app FR-29) (#670)

Filed by the app team from their live 2.14.0 run of Tutorial 2. The execution pipeline treated
**any** handler result dict whose `status` upper-cased to `WAITING` as *the request itself*
waiting: it parked the request's `execution_units` row, registered a scheduler wait under that
row's id, and emitted `execution.waiting`. Two things return such a dict, and neither is the
request waiting:

- **A read.** `GET /platform/flows/runs/{id}` of a parked run, on a server where a consumer has
  registered a result key for `flow_run_get` (the app does), returns the bare run row — whose
  own `status: "waiting"` parked the *reader*. Eight reads, eight units in `waiting` forever,
  each with a `[Scheduler] waiting backup write failed … ForeignKeyViolation` WARNING because
  the scheduler was handed a unit id as a `waiting_flow_runs.run_id`. The platform-only server
  nests the row under `flow_run_get_result`, which is why the runtime's own live run never
  saw it.
- **A start.** `POST /platform/nodus/run` on a script that suspends returns an execution record
  with top-level `status: "WAITING"` and `waiting_for` nested under `data` — so the detector
  parked the request's unit on the literal event `"unknown"`, which nothing emits. This was
  the case the branch was written for, and it never resumed a unit: nothing re-executes a
  returned request. Pre-existing on every release; not a 2.14.0 regression. Almost certainly
  the 105 `job|route` / `flow|route` units left stuck by the 2026-09-13 tutorial run.

- **Only an explicit `ExecutionWaitSignal` (raised or returned) parks a request's unit now.**
  A request's unit describes the request: when the handler returns, it completes. The run it
  read or started carries its own wait on `flow_runs` and its own unit (#656). The handler's
  result is untouched — `data.status == "WAITING"` still reaches the caller.
- **The scheduler's `waiting_flow_runs` backup write skips an id that is not a flow run** (a
  DEBUG line, not a WARNING that reads like data loss). Still reachable by an
  `ExecutionWaitSignal` raised from a `flow.*` route.
- **Consumer-visible:** the pipeline envelope of `POST /platform/nodus/run` (and any route
  returning a WAITING record) now says `status: "success"` with `data.status: "WAITING"`,
  where it said `status: "waiting"` and `metadata.eu_wait_for: "unknown"`; its trace carries
  `execution.completed`, not `execution.waiting`. Tutorial 2's causal-graph listing and
  `EXECUTION_CONTRACT.md` are updated. Consumers that read `data.status` (the app's routers
  do) are unaffected. Dashboards counting `execution_units` by `status` stop inflating
  `waiting` by one row per such request.
- Unit tests call the routes through the booted app on both server shapes and read back the
  unit the envelope names; the suspending-script case drives a real Nodus script with the
  scheduler spied (exactly one `register_wait`, the run's). Mutation-checked 3/3 — the third
  survived a first draft whose signal control only *raised* the signal, which never reaches the
  detector. Not yet re-run against a live server; the app team's upgrade step is that run.

### Changed — dependency bumps, grouped (#669)

Eight dependabot PRs (#660–#667) taken as one, for the reason #485 recorded: `strict: true`
branch protection means each individual merge forces a rebase of the other seven, and
dependabot resolves each package independently, so the set was merged together and verified to
resolve together (`pip install --dry-run --no-cache-dir -r AINDY/requirements.txt`).

| Package | From | To |
|---|---|---|
| `click` | 8.4.2 | 8.5.0 |
| `jiter` | 0.11.1 | 0.16.0 |
| `psycopg2` | 2.9.12 | 2.9.13 |
| `tqdm` | 4.70.0 | 4.70.1 |
| `ruff` (dev) | 0.16.6 | 0.16.7 |
| `uuid` (Rust) | 1.26.0 | 1.26.1 |
| `react` / `react-dom` / `@types/react` / `@types/react-dom` (platform SPA) | 19.x | 19.3.0 |
| `vite` (platform SPA, dev) | 8.2.2 | 8.3.0 |

Every Python pin moved in **both** `pyproject.toml` and `AINDY/requirements.txt` (`ruff` lives
only in the latter). No consumer-visible behaviour change is expected from any of these; `jiter`
is the widest jump (five minors) and is a transitive of the LLM client SDKs, exercised by the
metered-seam and cassette tests. **Gotcha recorded:** a stale local pip HTTP cache reported
`click==8.5.0` as non-existent — `--no-cache-dir` before concluding a pin is wrong.

## 2.14.0 — 2026-09-13

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move (`2026-09-10`) — no `AINDY/db/models/` or
  `memory_persistence.py` change this release. `bootstrap-schema --reconcile` is not needed.
- **★ Four runtime defects found by running the tutorials live against 2.13.0 are fixed
  (#654–#657).** All four are behaviour changes in the WAIT/resume and job-retry paths; none is
  behind a flag. Each was verified by tests that drive the real runner (mutation-checked); none
  has yet been re-run against a live server — the app team's upgrade step is that run.
  - **A suspended Nodus script now receives the payload that resumed it** (#654). The flow
    runner merges a node's WAIT output patch into the run's state (it merged SUCCESS patches
    only, so `nodus_wait_event_type` never reached `flow_runs.state` and the bridge dropped the
    injected payload — guest WAIT/RESUME with a payload had never worked). Visible changes: a
    custom node's WAIT `output_patch` is now on the run's state; the execution record's
    `nodus_status` is `"waiting"` on a WAIT rather than `None`; a payload-less wake (the event
    bus) logs `Resumed WITHOUT a payload` at WARNING before the script re-parks. A second,
    latent defect fixed in the same change: `resume()` aliased the ORM `run.state` dict, so with
    `expire_on_commit=False` the snapshot never advanced.
  - **`POST /platform/flows/runs/{id}/resume` resumes that run only** (#655). It injected the
    payload into, and woke, every run parked on the event name, any tenant. **Wire change,
    additive:** the event-bus Redis message gains a `run_id` key; an instance that predates it
    ignores the key and fans out as before for the length of a rolling deploy.
  - **A waiting flow run no longer holds a tenant concurrency slot** (#656). Four parked waits
    used to 429 every route for the tenant. `get_tenant_active` / `aindy:quota:concurrent:*`
    no longer count parked runs; admission is decided once per acquisition (start and resume),
    no longer re-decided per node with the run's own slot in the count; the run's
    `ExecutionUnit` goes `waiting` while parked. `AINDY_QUOTA_MAX_CONCURRENT` is unchanged —
    this is not a cap raise.
  - **An async job whose handler is not registered fails once, terminally** (#657). It was
    re-dispatched in-process ~87×/s forever, uncounted. Rows still storming on a running 2.13.0
    stop on their first attempt after upgrade (boot recovery re-dispatches `pending` rows once;
    they now fail with `AsyncJobHandlerNotRegistered` in `error_message`). **Thread-mode retries
    now back off:** `AINDY_RETRY_BACKOFF_BASE_MS` (1000) / `AINDY_RETRY_BACKOFF_MAX_MS` (30000)
    apply to thread mode as they already did to the distributed queue; set the base to `0` for
    the old immediacy.
- **Packaging (#649):** the sdist now ships `docs/operations/` and `docs/governance/` beside
  `docs/runtime/`, and the package's `Documentation` URL points at `docs/`. `docs/` is split
  three ways (runtime contracts / operations / governance) with `docs/upgrades/` (per-release
  app handoffs, with an index), `docs/handoffs/` (outbound asks of sibling repos) and
  `docs/design/` (scope/design records with status) alongside. Bookmarks into the old
  `docs/platform/` and `docs/architecture/` paths are dead.
- **`examples/openclaw/` is removed (#653)** — it ran the guest VM in-process and unconfined,
  the bypass `GUEST-CONFINE-1` closed. `examples/README.md` points at the tutorials.
- **The tutorials work (#651, #652).** None of the three had ever run; all are rewritten
  against source and run live. Tutorial 2 documents, by version, where 2.13.0 stops and what
  this release changes.

### Added — `docs/runtime/SANDBOX_CONTRACT.md` (#643)

The sandbox contract the C2 audit recommended on 2026-05-24 and nobody wrote: sixteen numbered
invariants across the three seams where the runtime runs code it did not author (plugin host,
guest VM, tool worker), each naming its enforcement point and the test that pins it, a runner
matrix of what each runner actually delivers, and a §7 stating what is *not* guaranteed so it
cannot be inferred from silence. Two coverage gaps it surfaced are recorded in the document
rather than hidden and filed as `SANDBOX-EVIDENCE-1` / `-2`: the `hostile-third-party`
post-launch kill has no direct test, and the strong runner's launcher flags are verified only by
the live `/proc` probe, never in CI.

### Changed — `EXTENSION_TRUST_MODEL.md` regains its Assurance Reporting section

The 2026-05-31 docset reconciliation deleted the only prose definitions of *assurance class /
attestation / certification tier*; the terms stayed in the posture report and four live docs
with no definition. Restored against the current constants — five vocabularies now, including
the assurance ceiling and the `kernel-observable` verification method that post-date the
deleted text.

### Changed — five root documents archived, one deleted

`RTR.md`, `IDEMPOTENCY_AUDIT.md`, `ISOLATION_MODEL_PLAN.md` and `C2_SANDBOX_AUDIT.md` moved to
`docs/archive/`, each with a per-item verification in the archive README of why nothing
forward-looking remains. `sandbox_runner.py`'s operator-facing `ceiling_note` and two Alembic
docstrings now cite the archive paths; `effect_record.py`'s bare-name citation was left alone on
purpose (a docstring edit under `db/models/` costs a schema-version bump). The gitignored
`Idempotency convo.txt` transcript was deleted — it was the conversation that proposed
`EffectRecord`, and everything in it has shipped, been filed, or been declined.

### Added — `docs/upgrades/`: the per-release handoffs, and the index that did not exist (#644)

Fifteen `APP_HANDOFF_v*.md` files (v1.11.0 → v2.13.0) move from `docs/runtime/` (and one from
`docs/archive/`) into `docs/upgrades/`, with a `README.md` that indexes them: one row per release
with its Alembic head, schema-contract value, whether `bootstrap-schema --reconcile` is owed, and
the consumer-visible change. Until now an operator on 2.4.0 wanting 2.13.0 had nine files to
open in an order nothing stated, and no way to see which carried a schema step without reading
each. `Runtime Docs Validation` now checks the new folder with the same rules, so the move does
not take fifteen documents out of CI. `RELEASE_CHECKLIST.md` gains the step that keeps the index
maintained.

### Added — `docs/handoffs/`: outbound handoffs to sibling repos, with per-ask status (#645)

The three `NODUS_HANDOFF_*.md` files move out of `docs/runtime/` into their own folder with an
index that records what each asks of Nodus and where it stands: the 5.0.1 blocking ask is
resolved (`nodus-mcp 0.1.3`) but two of its §4 asks are verifiably still open; the `nodus-a2a`
name collision is unresolved as far as PyPI shows; the `migrate-store` truncation is open. They
are the opposite direction from `docs/upgrades/` and the index says so. `Runtime Docs Validation`
checks the new folder.

### Changed — five completed audit/plan documents archived out of `docs/runtime/` (#646)

`INFINITY_LOOP_AUDIT.md` (all five gaps closed 07-08), `MONETIZATION_AUDIT.md` (every finding a
self-contained `TECH_DEBT.md` entry), `LOCAL_AND_CLOUD_AUDIT.md`, and the 05-31
`RUNTIME_DOC_ALIGNMENT_AUDIT.md` + `HIGH_CONFLICT_DOC_RECONCILIATION_PLAN.md` pair (executed the
day they were written) move to `docs/archive/`. Six low-severity findings whose only record was
the local/cloud audit (`CLOUD-1..4`, `COMPAT-3`, `DATA-2`) were folded into `DEPLOY-TARGET-2`
first so nothing is lost. `RUNTIME_DOC_INDEX.md` loses a dangling entry for a file archived five
weeks ago and a "read these before editing" instruction for a reconciliation that was done in
May. `SANDBOX_ESCAPE_AUDIT.md` stays — it is a live log.

### Changed — `docs/design/`: the thirteen scope/design/program/proposal docs get their own folder and a status index (#647)

They were neither contracts (`docs/runtime/` says what the runtime guarantees now) nor dead
(`docs/archive/`) — source cites most of them by path as the reasoning behind live code. Four
had status headers wrong by one or more shipped phases (`EXECUTION_ENVIRONMENT_SPEC_DESIGN` said
phases 3–4 unbuilt; `TOOL_SEAM_ISOLATION_SCOPE` said "no code"; `FLOW_PARALLEL_DESIGN` was a
phase behind; `LLM_SEAM_ADOPTION_SCOPE` said the governor was not started), and three
`CLAUDE.md` key-file rows still said "awaiting approval" / "design only, no code". All corrected.
Path citations updated across `AINDY/`, `tests/`, `alembic/` and docs — except under
`AINDY/db/models/`, where a docstring edit costs a schema-version bump; `Runtime Docs Validation`
checks the new folder. `RUNTIME_DOC_INDEX.md` had never listed any of the thirteen.

### Changed — three completed trackers archived; `DECISION_LOG.md` corrected in place (#648)

`TEST_GAP_BACKLOG.md` / `TEST_GAP_WORK_ITEMS.md` (every one of ten gaps has a test today) and
`OPEN_QUESTIONS.md` (all eleven resolved by 2026-06-06; two named residuals were closed before
the review that listed them) move to `docs/archive/`. `DECISION_LOG.md` stays — its nine
decisions are live — but its "future decisions to record" list, all five resolved in June and
none added, now says where each landed and that decisions since August are recorded in
`TECH_DEBT.md` and `CLAUDE.md`. The governance doc and index now say where an open question
lives: with the contract it concerns, not in a standalone tracker.

### Changed — `docs/` is split by the question it answers; `docs/platform/governance/` is gone (#649)

`docs/runtime/` had been holding three kinds of document. It now holds only what the runtime
guarantees (42 files); `docs/operations/` (12) is how to run it; `docs/governance/` (19) is how
work is done on the repo — including the three governance docs that were buried at
`docs/platform/governance/`, the monolith's path copied verbatim in June and never chosen.
`docs/architecture/` and `docs/platform/` dissolve. `docs/README.md` is the new index and lists
every live file (the old one listed 32 of 70). Every path citation was rewritten — 41 files
across `AINDY/`, `tests/`, workflows, `CLAUDE.md`, `README.md`, `TECH_DEBT.md` and the docs
themselves — and 215 live markdown links were checked to resolve. **Operator-visible:** the
sdist now ships `docs/operations/` and `docs/governance/` beside `docs/runtime/`, and the
package's `Documentation` URL points at `docs/` rather than `docs/runtime/`. Three files
archived on the way: the pre-split monolith changelog (renamed so it no longer collides with
the real one), the finished `RUNTIME_DOCSET_BOUNDARY` plan, and the old index.

### Changed — `ARCHITECTURE_RISK.md` archived (#650)

The 2026-06-03 complexity/blast-radius risk map was measurements, and measurements decay:
re-measured today, `startup.py` had grown 25% and `config.py`'s importer count 37% since it was
written, while `CLAUDE.md` still cited it as the current reference. The two coupling findings
with consequences are tracked as `CLI-1` and the `runtime_only.py` import-hazard section; the
rest are the deferred `LAYER-*` class. The archive entry says how to get a risk map that cannot
go stale: generate it.

### Fixed — the three tutorials did not work, and had not since they were written (#651)

Every call in `docs/tutorials/` was checked against the SDK source, the syscall registry, the
routes and the installed Nodus 5.13 interpreter. Findings, all corrected: every tutorial's first
write used `/memory/demo/…`, which puts `demo` in the **tenant** slot of
`/memory/{tenant}/{namespace}/{type}/{id}` and raises `TENANT_VIOLATION`; every Nodus script
failed to parse (`if`/`while` need parentheses since nodus 5); `event.wait()`, `emit()` and
`sys.v1.event.wait` do not exist; `memory.tree` has no `flat` key; `flow.run` returns
`{"flow_result": …}` not the flow's keys; `POST /platform/flows` needs `platform.admin` and a
node registry that is empty on a bare runtime; the schedule route's fields were all wrong.
Tutorial 2's model was wrong at the root — a guest script re-runs from the top on resume, it
does not continue — and its approval event could not have woken the run.

### Fixed — `NODUS_DEVELOPER_GUIDE.md` examples and its WAIT section

Seven examples had unparenthesised conditions that no longer parse; the pin section said
4.2.0. §4 claimed the event bus delivers the payload into `nodus_received_events` — it does
not; only the resume route does. Rewritten to describe both paths.

### Added — `WAIT-PAYLOAD-PATH-1` filed; `docs/tutorials/` joins `Runtime Docs Validation`

The bus-resume path carries no payload and usually does not even match the wait (it keys on
the run's `trace_id`; the emit carries its own), and local vs cross-instance correlation rules
disagree. Filed as a design question with the minimum fix stated. The tutorials folder now has
frontmatter and is checked by CI; it was the one docs folder outside the check.

### Fixed — the tutorials, corrected against a live 2.13.0 server; four runtime defects filed (#652)

The three tutorials' complete scripts were run verbatim against a real server with the published
`aindy-sdk 1.0.0`. Tutorials 1 and 3 now complete end to end. What the run corrected in the docs:
the login and Nodus-run responses are pipeline envelopes (`data.access_token`,
`data.output_state`); the flow-run GET is `data.flow_run_get_result`; the execution graph is
`data.observability_rippletrace_result`; `nodus_status` is lowercase / `None` on a WAIT; webhook
subscriptions need `owner_class: first-party-app`; the schedule routes answer unwrapped and
`next_run_at` is `None` on the listing; the tenant helper must be inlined per script; the SDK's
`events.emit` and `upload_script` send the wrong keys and are routed around.

**Tutorial 2 cannot complete on 2.13.0 and now says so at the top.** Running it found that a
Nodus script can suspend a run but can never receive what resumed it — the WAIT patch carrying
`nodus_wait_event_type` is never merged into run state, so the resume bridge never fires
(`NODUS-RESUME-BRIDGE-1`, subsuming `WAIT-PAYLOAD-PATH-1`). Three more, all observed live:
`RESUME-FANOUT-UNSCOPED-1` (the resume route injects into every run waiting on that event, any
tenant), `ACTIVE-COUNT-WAIT-LEAK-1` (a waiting run holds a concurrency slot until restart; four
parked waits 429'd a GET), `ASYNC-JOB-UNREGISTERED-STORM-1` (an unregistered handler is
re-dispatched ~87×/s forever with no backoff). `NODUS_DEVELOPER_GUIDE` §4 and the SDK handoff
updated; the handoff is now the list of 1.0.0's four wire mismatches.

### Removed — `examples/openclaw/`; `examples/README.md` is now a pointer (#653)

The June 2026 OpenClaw spike ran in-process — a direct `dispatch_syscall` and a self-built
`NodusRuntime(allowed_paths=None)` — bypassing the plugin host, guest floor, tool registry and
`EffectRecord`: the boundary `GUEST-CONFINE-1` closed and `SANDBOX_CONTRACT.md` forbids. As an
example it taught the one pattern the runtime prevents. It targeted nodus 4.0.3, had no inbound
references, and its `schedule_reminder` left the job rows behind `ASYNC-JOB-UNREGISTERED-STORM-1`.
`examples/README.md` points at `docs/tutorials/` (live-verified) and at infinityclaw, states
`SUBSTRATE-WITNESS-1`'s caveat, and sets the bar an example here must meet. In git history if
needed.

### Fixed — a suspended Nodus script now receives the payload that resumed it (`NODUS-RESUME-BRIDGE-1`) (#654)

A guest script could suspend a flow run (`set_state("nodus_wait_requested", true)`) but could
never learn what resumed it — through any path, since the feature was written. The flow runner
merged **SUCCESS** node patches only, so the WAIT patch carrying `nodus_wait_event_type` was
recorded in `flow_history` and never reached `flow_runs.state`; on re-entry the `nodus.execute`
bridge found no pending wait type, discarded the payload `POST /platform/flows/runs/{id}/resume`
had injected, and the script re-parked. Observed live as `WAIT, WAIT, WAIT…` in a run's history.

- **The runner now merges WAIT patches** (`runner_steps._MERGED_STATUSES = {SUCCESS, WAIT}`).
  FAILURE and RETRY patches still do not land. The DUR-4 history fold applies the same rule and
  a test pins the two sets equal. A WAIT is refused inside a fan-out group before anything is
  written, so a WAIT patch never conflict-resolves against sibling branches.
- **Behaviour change for any custom node that returns `WAIT` with an `output_patch`:** that patch
  is now visible to the re-run and on the run's state. Census: `nodus.execute` is the only
  WAIT-with-patch node in the runtime; the app's one WAIT node (`genesis_track_message`) sends
  no patch. Nothing relied on the drop (the patch was recorded in history, never read back).
- `nodus.execute`'s WAIT patch also carries `nodus_output_state`, so what the script set before
  parking is readable on the waiting run (it is **not** seeded back into the re-run's
  namespace — the re-run still starts from the top with only `nodus_received_events`). The
  execution record's `nodus_status` is therefore `"waiting"` on a WAIT rather than `None`.
- A wake **without** a payload (the event bus, `sys.v1.event.emit`) now logs
  `[nodus.execute] Resumed WITHOUT a payload while waiting on '<type>'` at WARNING before the
  script re-parks — previously indistinguishable from a first wait. A re-run that completes
  clears the pending type so a later payload cannot bridge into a wait that no longer exists.
- **Second defect, found by the test and latent in production:** `PersistentFlowRunner.resume()`
  aliased the ORM `run.state` dict as its working state, so after in-place merges the later
  `run.state = _json_safe(state)` assigned a value equal to what SQLAlchemy recorded as the
  original and produced **no UPDATE**. Production sessions expire on commit, which broke the
  alias before the first write; a session with `expire_on_commit=False` lost the snapshot
  outright. The runner now works on a copy. Correctness no longer depends on session expiry.
- `tests/unit/test_nodus_resume_bridge.py` drives start → WAIT → inject → resume with the real
  guest interpreter and asserts the script's **second** run; mutation-checked 4/4.
  `docs/tutorials/02-event-driven-automation.md` Step 6 now completes on a runtime carrying
  this change (its "after the fix" output is from that test; 2.13.0 still stops where it says).

### Fixed — `POST /platform/flows/runs/{id}/resume` resumes that run only (`RESUME-FANOUT-UNSCOPED-1`) (#655)

The per-run resume route checked that the named run belonged to the caller and was waiting on
the event, then injected the payload into — and woke — **every** run parked on that event name,
any tenant (`route_event` peeked all waits by event type with no run or tenant filter). Observed
live as `results: [{run_id: <B>…}, {run_id: <A>…}]`. Event names are conventional strings
(`review.approved`), so collisions are the normal case. `platform.admin`-gated, so an isolation
defect an operator could trigger by using the route as documented, not an exploit.

- The wake is now scoped to the named run **end to end**: `route_event(run_id=)` injects into
  that run only; `publish_event` / `notify_event` take `run_id`, filter the local scan, carry it
  through the pre-rehydration buffer, put it on the Redis pub/sub message and pass it to the
  cross-instance fallback. `results` has exactly one entry.
- **Wire change, additive:** the event-bus message gains a `run_id` key. An instance that
  predates it ignores the key and fans out as before, for the length of a rolling deploy. No
  schema change.
- Scoped by **run id, not correlation**: a flow WAIT's correlation is the run's `trace_id`, and
  sibling runs started under one request share a trace, so correlation-only scoping would still
  fan out to them. A test pins that.
- Without `run_id`, `route_event` keeps its broadcast semantics. No runtime caller uses that
  form; a broadcast resume, if ever wanted, is a separate verb with its own scope.
- Internal: the scheduler's pre-rehydration buffer entries are now `(event_type,
  correlation_id, run_id)`.

### Fixed — a waiting flow run no longer holds a tenant concurrency slot (`ACTIVE-COUNT-WAIT-LEAK-1`) (#656)

`PersistentFlowRunner` took a tenant slot (`ResourceManager.mark_started`) when a run started and
returned it on success or failure — and **never on WAIT**. A run parked as a durable row kept one
of the tenant's `MAX_CONCURRENT_PER_TENANT` (default 5) slots for as long as it waited. Observed
live: after four parked waits, a read-only `GET /platform/flows/runs/{id}` returned 429. Under a
`hostile-third-party` profile this was a five-request self-DoS available to any tenant that can
start a flow.

- **A run now holds a slot exactly while it is executing.** The slot is acquired at node entry —
  `can_execute` then `mark_started`, once, for a fresh start and a resume alike — released by
  every WAIT (new `ResourceManager.mark_waiting`: same as `mark_completed`, including the
  `resource_available` capacity event, but the usage snapshot is kept because the run comes
  back), and released by completion/failure.
- **Admission is no longer re-decided per node with the run's own slot in the count.** At exactly
  the cap, the last-admitted run used to park itself on `resource_available` while still holding
  the slot it was being refused for. A refused run now parks holding nothing, and its node does
  not execute.
- The success-path release used to live inside the flow-completion memory-capture hook, which
  returns early when `user_id` or `workflow_type` is unset — a run with no workflow type took a
  slot and never returned it. The release is now unconditional on a terminal outcome.
- On WAIT the run's own ExecutionUnit is moved to `waiting` with its wait condition (previously it
  stayed `executing` while parked); a resumed runner recovers its EU and tenant from the run and
  moves a `waiting` EU through `resume_execution_unit` if the scheduler callback has not.
- **Behaviour change for operators reading `aindy:quota:concurrent:*` / `get_tenant_active`:** a
  parked run no longer counts. `AINDY_QUOTA_MAX_CONCURRENT` is unchanged — this is not a cap
  raise.
- Unit tests drive the real runner against a fresh `ResourceManager` with `is_testing` patched off
  (`can_execute` short-circuits under it); mutation-checked 4/4. Not yet re-run live.

### Fixed — an async job whose handler is not registered fails once instead of re-dispatching forever (`ASYNC-JOB-UNREGISTERED-STORM-1`) (#657)

A `JobLog` row naming a handler that no loaded process registered — a runtime booted without
its app, a renamed handler, a rolled-back deploy — was re-dispatched in a tight in-process
loop: **~87 attempts per second per job, uncounted, forever** (45,000 log lines in ten minutes
from two rows, observed live). Three faults stacked: the "not registered" `raise` came before
`attempt_count += 1`, so `max_attempts` (default 1) never bound it; the increment was only ever
committed as a side effect of the started-event emit, and the except branch's `rollback()`
discarded it otherwise; and the thread-mode retry was an immediate executor submit with no
delay — only the distributed queue path honoured a backoff.

- **An unregistered handler is terminal.** `_execute_job_inline` raises
  `AsyncJobHandlerNotRegistered` (a `RuntimeError` subclass — existing catches still hold) and
  the retry branch refuses it whatever `max_attempts` says. The row ends `failed` after exactly
  one attempt with `attempt_count=1` and the message in `error_message`.
- **Every attempt is counted.** The attempt is numbered before the handler lookup and restored
  after the except branch's rollback, so a registered handler that fails without a started event
  is no longer uncounted either.
- **Thread-mode retries back off.** A retryable failure with budget left is re-dispatched after
  the dispatcher's existing exponential delay (`AINDY_RETRY_BACKOFF_BASE_MS`, default 1000 ms,
  doubling per attempt, capped by `AINDY_RETRY_BACKOFF_MAX_MS`, default 30000 ms) via a daemon
  `Timer` — the same curve the distributed path already applied through `enqueue_delayed`.
  `AINDY_RETRY_BACKOFF_BASE_MS=0` restores the old immediacy.
- **Operator-visible:** a terminal failure logs one `failed TERMINALLY (not retried)` WARNING;
  a retry logs `rescheduling with backoff` and the delay. Rows already storming on a running
  2.13.0 stop on the first attempt after upgrade (boot recovery re-dispatches `pending` rows
  once; they now fail). `docs/runtime/RETRY_POLICY.md`'s async-job section is corrected — it
  described the pre-fix loop as if it already counted before the handler ran.
- Unit tests drive `_execute_job_inline` against a real `JobLog` on a private SQLite engine;
  mutation-checked 4/4. Not re-run live.


## 2.13.0 — 2026-09-13

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move — no `AINDY/db/models/` or `memory_persistence.py` change
  this release. `bootstrap-schema --reconcile` is not needed.
- **★ `sys.v1.flow.run` can now return `status: "partial"`** (#640) — the first emitter of the
  `EFFECT-PARTIAL-1` vocabulary that shipped latent in 2.9.0. It happens only for a flow that
  declares a fan-out group with `join="any"` or `join="quorum"` and has a branch fail; no
  existing flow declares one. The 2.9.0 handoff told consumers to branch `!= "success"`, never
  `== "error"` — a consumer still testing `== "error"` reads a partial run as a success. Check.
- **Three new opt-in ceilings/flags, all default OFF — nothing changes until you set them.**
  `AINDY_QUOTA_MAX_TOKENS` and `AINDY_QUOTA_MAX_TENANT_TOKENS` (#638, the LLM token governor:
  a call over budget is refused with `RESOURCE_LIMIT_EXCEEDED` before the provider is called;
  `POST /apps/agent/run` answers 429). Size a tenant window against the planner's `max_tokens`
  (4096 in the app → ~5k reserved per call), not against typical actuals. And
  `AINDY_RUN_SCOPED_QUOTA` (#639): on, the 100-syscall cap applies to a whole guest script and a
  whole agent run for the first time; read `aindy_syscall_unowned_unit_total` before flipping it.
- **New metrics** — `aindy_llm_calls_total{attributed}`, `aindy_llm_budget_outcomes_total`,
  `aindy_syscall_unowned_unit_total`, `aindy_resource_usage_evicted_total`. Alarm on
  `aindy_llm_budget_outcomes_total{outcome="refused"}` once a cap is set.
- **Route envelopes changed subtly (#632):** a syscall dispatched inside a request now carries the
  request's `trace_id` (equal to `X-Trace-ID`) and `execution_unit_id` rather than a per-call
  UUID, and the request's per-execution syscall/wall-time budget now bounds all of its dispatches
  as one unit. Memory-node provenance `execution_unit_id` names a real `ExecutionUnit`.
- **Fixed in production code (#633, #634):** `PersistentFlowRunner.start()` pinned a scheduler
  thread's `trace_id` for every later flow on that thread — unrelated runs shared a trace id;
  `_execute_job_inline` leaked trace/parent-event ContextVars on its early-return paths.

### Fixed — syscall usage accrued on units nothing reaped; the pipeline never named its unit to the dispatcher (`QUOTA-ACCRUAL-ORPHAN-1`, #632)

- **Every syscall dispatched with no `execution_unit_id` minted a fresh unit and leaked its
  `UsageSnapshot` for the life of the process.** `make_syscall_ctx_from_tool` and the
  dispatcher's root-call fill both mint a `uuid4()`; the dispatcher's step-4 accrual created the
  snapshot and nothing cleared it. Measured: 120 MCP-shaped calls → 120 snapshots retained,
  tenant `""`. (The entry as filed said the calls shared a bucket keyed `""` and locked out
  after 100 — neither happens; the quota was *vacuous* for such callers, not tripping.)
  A root dispatch now reaps the unit it minted when it returns, and counts it:
  **`aindy_syscall_unowned_unit_total{syscall}`** is the list of callers to which no
  per-execution budget applies (today: the nodus worker's `sys()` seam, agent tools,
  `extension_worker` with no run id).
- **Routes were not exempt.** `ExecutionPipeline` claims, admits and reaps an `ExecutionUnit`
  but never told `SyscallDispatcher` which — so a route's dispatches minted their own units
  (5 × `POST /platform/syscall` → 5 orphan snapshots; the request's unit read
  `syscall_count: 0`). The pipeline now binds its unit and trace into the dispatcher's
  ContextVars for the handler's duration, the same bridge the distributed worker already
  builds. **Observable consequences:** a syscall envelope returned from a route carries the
  request's `trace_id` (equal to `X-Trace-ID`) and `execution_unit_id`; usage accrues on the
  request unit, so `MAX_SYSCALLS_PER_EXECUTION` / `MAX_WALL_TIME_MS` now bound a request's
  syscalls as one unit; `memory.write` provenance names the real unit. Idempotency-gate
  engagement is unchanged (it still keys on the id the caller's context arrived with).
- **`check_quota` no longer re-decides tenant admission for a unit already admitted.** It
  called `can_execute(tenant)` with the running unit in the active count, refusing every
  syscall of the last unit admitted at exactly `MAX_CONCURRENT_PER_TENANT` (5/5). Latent only
  because no dispatch snapshot carried a tenant; the bridge above would have made it live.
- **The MCP server owns an execution unit per tool call** (`ResourceManager.owned_execution`):
  admitted against the identity's concurrency limit, started, reaped on return. A refusal is
  returned in the dispatcher's envelope shape (`status: "error"`, `RESOURCE_LIMIT_EXCEEDED`).
- **The in-memory usage store evicts unreaped snapshots after `EU_KEY_TTL_SECONDS` (1 h)** —
  parity with the Redis backend, which always had that TTL. Swept at most once a minute,
  **counted (`aindy_resource_usage_evicted_total`) and logged at WARNING**. A non-zero count is
  work that re-opened a unit after its owner returned (an async job inheriting the submitting
  request's ids, by design) or a caller that names a unit it never reaps.

### Changed/Fixed — the unit sweep now fails a test that leaks a runtime ContextVar; two production leaks it found are fixed (`TEST-ORDER-CONTEXTVAR-1`, `TEST-ORDER-REGISTRY-1`, #633)

Test/CI change that alters what a green `Runtime Contracts` means, plus two small runtime fixes the new check surfaced.

- **What green used to hide:** pytest runs every test in one `contextvars` context, and
  `tests/unit/test_contextvar_thread_propagation.py` set `pipeline_active=True`, a trace id and
  the dispatcher's `_EU_ID_CTX` without resetting them. Everything alphabetically after it —
  roughly 180 of 221 unit files — ran with the ExecutionContract gate vacuously satisfied and
  stale trace/unit ids. A second leaker (`test_mcp_server.py`, effect attribution left at
  `tenant-7`) surfaced the moment the guard existed.
- **What green means now:** `tests/unit/conftest.py` snapshots every ContextVar the runtime has
  imported (a derived census, asserted non-empty), and after each test restores what changed and
  fails the test that changed it, naming the vars. Victims stay clean; the error lands on the
  leaker. The guard's own liveness is proven by `tests/unit/test_contextvar_isolation_guard.py`
  (a real pytest subprocess against a generated leaker + victim; mutation-tested 3/3).
- **Two production leaks the guard found, fixed here (`Fixed`):** `_execute_job_inline` left
  the trace and parent-event ContextVars set on its early-return paths (harmless in production —
  each job runs in a `copy_context()`); `PersistentFlowRunner.start()` established a trace id via
  `ensure_trace_id` and never released it, so on a scheduler thread with no ambient trace the
  first flow pinned that thread's `trace_id` for every later flow — unrelated runs sharing a
  trace id. `start()` now takes a token for the trace it establishes and releases it.
- **`TEST-ORDER-REGISTRY-1` closed by measurement, not by a fix:** its reproduction passes 0/6
  at the commit that filed it, 0/13 across four orderings on `main`, and the registry-isolation
  fixture it prescribed has existed since the repo's first commit. Its symptom ("an EMPTY
  capability set") is `FLAKY-1`'s subprocess-provider signature, read as ordering from one sample.
- Not adopted, by decision: randomised test order. It detects without attributing, and would
  convert every latent order-dependence into an unattributed CI flake on day one.

### Changed — `trace_scope()`: establish a trace id for a block, never for the rest of the thread (#634)

- `AINDY.platform_layer.trace_context.trace_scope(trace_id=None)` — the token-holding form of
  `ensure_trace_id`: an ambient trace is reused untouched; an absent one is set for the block and
  reset on exit. `ensure_trace_id` is unchanged (app flow nodes call it where a trace is always
  already set) but now documents that its establish half is never released — on a scheduler
  thread that pins the thread's `trace_id` for every later unit of work, which is what
  `PersistentFlowRunner.start()` did until #633.
- `agents/runtime_api.py`'s two `ensure_trace_id` sites now use `trace_scope`. No observable
  change today — their only caller is the agent route, where the middleware already owns the
  trace — so this closes the latent shape, not a live bug.

### Added — LLM tokens become a resource dimension with a subject (`COST-GOVERNOR-1` phase 3, #635)

- `token_meter.observe_llm_usage` now also accrues each call's tokens into `ResourceManager`:
  onto the attributed **run**, else the **bound execution unit** (`UsageSnapshot.tokens`;
  Redis `aindy:rm:eu:{id}:tokens`), and onto a **per-tenant rolling window**
  (`record_tenant_tokens` / `get_tenant_tokens`; Redis `aindy:rm:tenant:{id}:tokens`,
  `TENANT_KEY_TTL_SECONDS`). `get_usage()` and `get_tenant_summary()` report them
  (`tokens`, `total_tokens`, `window_tokens`). **Nothing is enforced** — the ceiling is phase 4.
- New metric **`aindy_llm_calls_total{provider, attributed}`**, `attributed ∈ run|unit|tenant|none`.
  The `none` fraction is the set of call sites no budget could reach; unattributed calls are
  allowed and counted, never refused (`INITIATOR-IDENTITY-1`).
- `token_meter.llm_attribution_scope(tenant_id=, run_id=)` declares who a span's LLM calls
  belong to. The runtime sets it in `generate_plan` (tenant — planning runs before the
  `AgentRun` row exists, so a per-run budget cannot cover it) and in `execute_run` (tenant +
  run). An app-registered planner backend runs inside that span, so no app change is needed.
- An agent run's total tokens land on its `SCORE_COMPUTED` record as `dimensions.llm_tokens`.
- `ResourceManager.observed_unit(tenant, eu)` — a snapshot with a subject, purged on exit,
  **without** admission or `mark_started`: wrapping a run in the admitting scope would make it
  one 100-syscall unit by side effect, which is a separate decision (`EXEC-ENV-BIND-1` ph4).
- Known boundaries: a call made inside the nodus worker subprocess, or from a thread outside
  any span, lands as `attributed="none"` — that is the metric doing its job, not a bug.

### Added — the LLM token governor: reserve → call → reconcile, refusing on breach (`COST-GOVERNOR-1` phase 4, #638)

**Opt-in.** Two new ceilings, both default `0` = unlimited, so nothing changes until an operator sets them:

- `AINDY_QUOTA_MAX_TOKENS` — tokens per execution (the attributed agent run, else the bound execution unit).
- `AINDY_QUOTA_MAX_TENANT_TOKENS` — tokens per tenant window (the window is `TENANT_KEY_TTL_SECONDS`, 24 h rolling).
- `AINDY_LLM_BUDGET_DEFAULT_RESERVE` (2048) — completion tokens reserved when a call passes no `max_tokens`.

How it works: at the LLM seam (`CircuitBreakerLLMClient`, every `chat()`/`call_method()`), **outside the circuit breaker**, an estimate (`max_tokens` + a 4-chars-per-token prompt guess) is reserved atomically against the caller's budgets — INCRBY-then-compare on Redis, one critical section in memory — so N concurrent callers cannot all pass. The meter records the actual inside the call; the estimate is released after. A refusal raises `LLMBudgetExceededError` (an `LLMCallError`, message prefixed `RESOURCE_LIMIT_EXCEEDED`) **before** the provider is called, and never counts toward opening the circuit. Store failures follow the runtime's existing policy: admit in dev/test (counted), refuse in prod.

- New metric `aindy_llm_budget_outcomes_total{scope=execution|tenant, outcome=reserved|refused|degraded}`.
- `POST /apps/agent/run` (and any consumer of `create_agent_run_runtime`) answers a budget refusal with **429** and the reason, not a generic 500 — including when an app planner rewraps the seam's error (`find_budget_refusal` walks `__cause__`).
- Only token-spending calls are governed: `token_meter.METERED_METHODS` (`chat`, `messages_create`, `chat_completion_response`). Embeddings ride the same seam and are neither metered nor reserved.
- `ResourceManager.reserve_tokens` / `release_tokens` / `reserve_tenant_tokens` / `release_tenant_tokens`; `get_tenant_summary()["quota_limits"]` reports both ceilings.

Sizing note: the reservation is the caller's own `max_tokens`, so a window smaller than one reservation admits nothing. Set the tenant window against the planner's `max_tokens` (4096 in the app) times the calls you mean to allow, not against typical actuals.

### Added — declared resource ceilings are enforced; `resources.tokens`; `AINDY_RUN_SCOPED_QUOTA` (`EXEC-ENV-BIND-1` phase 4, #639)

- **`ExecutionEnvironmentSpec.resources.tokens`** — a per-execution LLM token ceiling on the descriptor, clamped narrow-only like the other three.
- **Declared ceilings now bind.** `require_execution_unit` hands a unit's effective (floor-clamped) resources to `ResourceManager`; `check_quota` enforces `min(global, declared)` for `wall_time_ms` and `syscalls`, and the token governor uses the declared `tokens` ceiling as its execution cap. A declaration can only narrow a global ceiling. Memory stays declared-only (recorded, not enforced). `env_applied` gains `resources_enforced`, the list of declared ceilings that actually bind for that row.
- Redis: `aindy:rm:eu:{id}:limits` (hash, EU TTL) so a worker in another process sees the same ceilings; `ResourceManager.declare_limits` / `declared_limits` / `effective_limit`; `get_usage()` reports `limits`.
- **`AINDY_RUN_SCOPED_QUOTA`** (default off): the run becomes the quota subject for a guest's `sys()` calls and an agent run's execution span — they accrue on the run's unit and are checked against its ceilings. **Behaviour change when on:** `MAX_SYSCALLS_PER_EXECUTION` (100) applies to a whole guest script and a whole agent run for the first time; the 101st is refused. Raise `AINDY_QUOTA_MAX_SYSCALLS` for a legitimate workload; read `aindy_syscall_unowned_unit_total` first — it names the callers this moves. Accounting only; the idempotency gate is unchanged.
- `syscall_dispatcher.bind_execution_unit(eu_id, trace_id)` — the per-request/per-job unit bridge as one reusable context manager.
- An agent run's declared token ceiling binds its LLM spend regardless of the flag (`execute_run` copies the EU row's ceilings onto the run's accounting key).

### Added — fan-out join policies; the runtime's first `partial` envelope (`FLOW-PARALLEL-1` phase 2, #640)

- `FanOutEdgeGroup(targets, join="all" | "any" | "quorum", quorum=k)`. `all` (the default) is phase 1 exactly, including its graph-signature digest, so runs suspended on a phase-1 group are unaffected by this upgrade. `any` and `quorum(k)` proceed once enough branches have succeeded. A non-default join is part of the graph signature — a run planned under `all` will not resume under `any` (`FLOW-GRAPH-SIGNATURE-1` quarantine, as designed).
- **★ Consumer-visible: `sys.v1.flow.run` can now return `status: "partial"`.** When a lenient join proceeds past a failed branch, the run completes but the envelope says `partial`, with `outcome.units` naming each failed branch (`superstep`, `join`, `branch`, `error`). The `EFFECT-PARTIAL-1` vocabulary shipped latent in 2.9.0 with the instruction to branch `!= "success"`, never `== "error"`; this is the first thing that emits it. A consumer still testing `== "error"` reads a partial run as a success.
- Also on the run's state under `_superstep_partials` (durable across a resume) and on the `execution.completed` event payload (`outcome: "partial"`, `partial_units`).
- Convergence is required of the branches that succeeded; a failed branch's patch does not land and its successor is not consulted. History is written for every branch whatever the join decides.
- `tests/unit/test_syscall_outcome.py`'s "no handler emits an outcome claim" guard is now an exact census of the two emitting files.


## 2.12.0 — 2026-09-12

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018` and
  `SCHEMA_CONTRACT_VERSION` did not move — no `AINDY/db/models/` or `memory_persistence.py` change
  this release. `bootstrap-schema --reconcile` is not needed.
- **`FR-27` adds a new opt-in flag, default OFF — nothing changes until you enable it.**
  `AINDY_SYSCALL_IDEMPOTENCY_STRICT=1` makes the `EXACTLY_ONCE` gate serialise concurrent
  duplicates on a Postgres advisory lock instead of degrading to at-least-once. If you turn it
  on, a blocked duplicate holds one pooled connection while it waits (default 300s), so size
  `DB_POOL_SIZE`/`DB_MAX_OVERFLOW` for your duplicate fan-in. PostgreSQL only.
- **`FR-23` deprecates two extension-ABI functions** — `platform_layer.register_syscall` and
  `register_agent_tool` now emit a `DeprecationWarning` (they were never reachable by dispatch).
  **Nothing is removed yet**; removal is no earlier than two minor releases out. An out-of-tree
  plugin calling either will start logging warnings.
- **`FR-26` changes one response field:** an enveloped `/apps/*` response's body `trace_id` now
  equals its `X-Trace-ID` header instead of a separate id. A client that relied on the two
  differing — none known — would notice.

### Fixed — a runtime failure now arrives where it can be read (FR-25 a + c) (#620)

Filed by the app team after two sessions lost to the same shape: the runtime had the message,
computed it, and put it somewhere nobody looks.

- **Every dispatcher error path now logs once, at `WARNING`, from the `_error_envelope` funnel**
  — `[SyscallDispatcher] <syscall> -> error (eu=… trace=…): <message>`, carrying the same
  string the envelope returns. Before this, 7 of the 13 error paths (unknown syscall, unknown
  version, **permission denied**, tenant violation, runtime-owned-call metadata, quota exceeded,
  input validation) said nothing anywhere; the message existed only
  inside a returned dict that a correctly defensive caller (`!= "success"` → return 0) discards.
  Since 2.9.0 `aindy_syscall_outcome_total{status="error"}` told an operator *that* a syscall
  failed; now the log says *why*. The six paths that already logged (with a traceback, or the
  reason a fail-closed quota check failed) are unchanged and do not double-log.
- **A plugin-load failure in `_ensure_tools_loaded` is now a `WARNING` that names the resolved
  manifest and the exception**, instead of `DEBUG`. In the Nodus worker subprocess this is the
  only plugin-load entry point; when it failed, the run silently continued on the runtime-only
  registry and the caller's first symptom was `Unknown syscall` for a name correctly registered
  in the parent. Logged once per distinct failure (the function is re-entered on every tool
  call; repeats stay at DEBUG). The worker's `Unknown syscall` error now appends the recorded
  load failure when there is one — only for that error, and cleared on the next successful load.
  The fallback behaviour itself is unchanged.

**Operator note:** a deployment with a chronic misconfiguration (a caller lacking a capability
it asks for every request, a worker that cannot import the app package) will start emitting
WARNING lines it never emitted before. That is the fix working; the lines name the syscall and
the cause.

FR-25 (b) — `parent_run_id: str` answering 500 rather than 422 on a malformed id — is filed and
not in this release (route contract change).

### Fixed — an enveloped response now carries ONE trace id, not two (FR-26) (#621)

- `ExecutionContext.from_request` now prefers the trace id `log_requests` already assigned to
  the request (`request.state.trace_id`) over the incoming `X-Trace-ID` / `X-Request-ID`
  headers, minting a fresh uuid only when neither exists. Before this, every request under the
  middleware got a second id here — a browser sends neither header — so the response's
  `X-Trace-ID` and its body `trace_id` disagreed and resolved to **two different event
  graphs**: the pipeline's `execution.started/completed` under the body's id, and everything
  the handler did (flow run, syscalls, memory writes — which read the contextvar) under the
  header's. The id most likely to be copied out of a client showed a route that ran and
  produced nothing. Filed by the app team as `TRACE-ID-DUAL-1` (found 2026-07-22).
- An explicit `execute_with_pipeline(metadata={"trace_id": …})` still wins; only the default
  changed.
- **Behaviour change worth knowing:** a *client-sent* `X-Trace-ID` no longer becomes the
  pipeline's id when the request passes through `log_requests` — the middleware never honoured
  it for the header, and the pipeline quietly did for the body, so a client could choose the id
  half its request was recorded under. Both halves now use the middleware's. The header
  fallbacks keep their old meaning for a Request that did not pass through the middleware (a
  mounted app, a test harness). Honouring a client-chosen id is a trust-boundary decision and
  is deliberately not made here.

### Fixed — `/platform/observability/system` no longer reports 0 syscalls and 0 tools on a live deployment (FR-23) (#622)

- `registry.syscall_count` now counts `kernel.syscall_registry.SYSCALL_REGISTRY` — the
  registry the dispatcher resolves against — instead of `platform_layer.registry._syscalls`,
  a dict **nothing dispatches from** (every app registers through the kernel path). On a full
  app boot it read **0** while ~90 were live.
- `registry.tool_count` now counts `agents.tool_registry.TOOL_REGISTRY` — what `execute_tool`
  resolves against — instead of the static `register_agent_tool` model, which no app uses. It
  read **0** while 16 tools were live.
- New field `registry.run_tool_provider_run_types` (list of run types with a registered tool
  provider), so the tool model apps actually use is visible on the surface. Additive; no
  existing key changed name or type.
- `platform_layer.register_syscall` now logs a **WARNING** naming the reachable path. It is a
  capability-gated in-process ABI entry that validates a handler and stores it where dispatch
  never looks — it accepted work silently. It is not removed here (that is an ABI decision,
  filed as FR-23's open half); it just stops being silent. Its handler contract is also
  single-parameter, unlike the kernel's `(payload, ctx)`, which is the tell that the two were
  never one registry.

**Operator note:** an app that registers through `platform_layer.register_syscall` will see
one WARNING per registration at boot. That app's syscalls have never been callable; the line
says where to register them.

### Fixed — a malformed id in a path is now a 422, not a 500 (FR-25 b) (#623)

- Six runtime routes answered **500** with the UUID parser's own message
  (`badly formed hexadecimal UUID string`) when the path id was not a UUID, because the
  parameter was declared `str` and the handler parsed it itself. They now answer **422** with
  the structured validation error, and the OpenAPI schema no longer advertises the parameter
  as free text:
  `POST /apps/coordination/agents/{agent_id}/heartbeat`, `DELETE /apps/coordination/agents/{agent_id}`,
  `GET /apps/coordination/runs/{parent_run_id}/children`, `GET|DELETE /platform/keys/{key_id}`,
  `POST /platform/admin/users/{user_id}/promote`.
- **The population was measured, not guessed:** every parameterised runtime-served route was
  called with a malformed id through the booted app, on SQLite and again on live Postgres. These
  six were the only 500s on either engine; the Postgres-only class (a raw string bound against a
  UUID column) turned out to be empty.
- New shared type `AINDY.routes.path_params.UUIDPath` — `Annotated[str, …]`, validated with the
  same `uuid.UUID(value)` call the handlers already made, so **no id a handler accepted before is
  rejected now** (the compact 32-hex form included) and handlers keep receiving a `str`.
- `POST /platform/admin/users/{user_id}/promote` also no longer 500s on a **well-formed unknown**
  id under SQLite (`ADMIN-PROMOTE-UUID-1`, flagged in ROUTE-GUARD-1): the handler now normalises
  the id before comparing it to the `UUID` column. Postgres behaviour is unchanged (404).

**Client note:** a client that matched on the 500 to detect a bad id (there is no evidence one
did) will now see 422. A well-formed id that matches nothing is still the route's own 404.

### Changed — the two dead extension-registration seams are deprecated (FR-23 ABI half) (#626)

`platform_layer.registry.register_syscall` and `register_agent_tool` are **deprecated** and will
be removed **no earlier than two minor releases after 2.11** (the stable-ABI minimum window).

- Both write to dicts nothing reads: `register_syscall` → `_syscalls`, which the dispatcher never
  resolves against (it uses `kernel.syscall_registry.SYSCALL_REGISTRY`); `register_agent_tool` →
  the static `_agent_tools` model, which `execute_tool` does not resolve against. A handler or
  tool registered through either has never been reachable. (FR-23's metric half, #622, stopped
  `/observability/system` from counting these dead dicts.)
- Both now emit a `DeprecationWarning` naming the replacement, and keep their existing
  operator-facing WARNING log. They still record what they are given, so an out-of-tree extension
  is not broken during the window.
- **Replacements:** register a syscall through `AINDY.kernel.syscall_registry.register_syscall`
  (note: the kernel handler contract is `(payload, ctx)`, while the deprecated seam validated a
  single-parameter handler — it is an adaptation, not a rename); register a tool through
  `register_run_tool_provider` (the provider model apps use) or `agents.tool_registry.register_tool`.
- The `INPROC_CAP_REGISTER_SYSCALL` / `INPROC_CAP_REGISTER_AGENT_TOOL` capabilities remain in the
  audited capability set until removal. `EXTENSION_ABI.md` gains a "Deprecated registration
  functions" section; removal will be announced in the changelog per the ABI deprecation policy.

### Added — strict at-most-once under contention for the idempotency gate (FR-27) (#627)

**Default-off, opt-in via `AINDY_SYSCALL_IDEMPOTENCY_STRICT=1`. PostgreSQL only.**

The `EXACTLY_ONCE` gate is a replay cache for *sequential* duplicates; under *concurrent*
duplicates it degraded every loser of the insert race to `AT_LEAST_ONCE` and ran the handler —
N barrier-released callers of one action ran the handler up to **N** times (a *pending* row does
not protect anything until it is `success`). This was measured and is the gap MEB-1a's docstring
named.

- Strict mode takes a session-scoped `pg_advisory_lock` keyed on the `action_id`, on a dedicated
  connection (never `_gate_db`, never the handler's session), held across `reserve → handler →
  complete`. A concurrent duplicate **blocks** until the winner finishes and then **replays**.
  Measured: handler runs exactly once across 2/4/8/16-way contention; a winner whose handler
  fails is one reclaim+retry, not N.
- New env vars (read at call time, no restart hazard): `AINDY_SYSCALL_IDEMPOTENCY_STRICT`
  (default off) and `AINDY_SYSCALL_IDEMPOTENCY_STRICT_WAIT_SECONDS` (default `300`, the syscall
  wall-clock ceiling). A loser that waits longer than the wait degrades honestly under a new
  `aindy_effect_gate_outcomes_total{outcome="degraded_lock_timeout"}` label — distinct from
  `degraded` (now: lock not attempted — non-PG or flag off) and `degraded_gate_error`.
- **Not a guarantee:** exactly-once across a winner *process* crash (a `pending` row whose lock
  dropped on disconnect still degrades until the stale threshold). Explicitly out of scope.
- Non-PostgreSQL backends return `unsupported` and behave exactly as before (degrade under
  contention). Nothing changes with the flag off.

**Operator note:** turning strict mode on, a blocked duplicate holds one pooled connection while
it waits — size `DB_POOL_SIZE`/`DB_MAX_OVERFLOW` for the expected duplicate fan-in. Design and
measured prototype: `docs/runtime/FR27_ADVISORY_LOCK_DESIGN.md`; contract: `IDEMPOTENCY_CONTRACT.md`.

### Fixed — acknowledge only a real message addressed to the acking agent (FR-28) (#628)

`POST /coordination/messages/{message_id}/acknowledge` emitted an `agent.message.acknowledged`
event **unconditionally** — `acknowledge_message` never checked the id. Two defects:

- **Phantom ack:** any id (including one that is not a message) answered `200 acknowledged: true`
  and recorded an acknowledgement of a message that never existed.
- **Cross-agent inbox suppression:** `get_inbox` builds its suppression set from every
  acknowledgement for the user, so one agent could acknowledge another agent's message by id and
  make it vanish from that agent's inbox.

`acknowledge_message` now **resolves** the message (by id, scoped to the user, and only
`agent.message.*` types), **authorises** the caller as its `recipient_agent_id` (case-insensitive,
matching `get_inbox`), and only then emits. It raises `MessageNotFoundError` (absent, malformed,
or not a message → **404**) and `MessageNotOwnedError` (addressed to another agent → **403**); the
route maps both. The `message_id` path param is now `UUIDPath`, so a malformed id is a **422** at
the boundary rather than reaching the handler. Acknowledging one's own message is unchanged (200).

The cross-agent suppression is closed at the source: an acknowledgement can now only be created by
the message's own recipient, so nothing another agent does can suppress your inbox.


## 2.11.0 — 2026-09-10

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No migration.** The Alembic head is unchanged at `0018`.
  **`SCHEMA_CONTRACT_VERSION` DID move (2026-09-02.1 → 2026-09-10) and the database did not** —
  the bump is the ORM content hash reacting to a *deleted constant*, with no DDL behind it. That
  pairing normally implies a schema change; here it does not, so **`bootstrap-schema --reconcile`
  is not needed.** *(2.8.0 needed a schema step and 2.9.0/2.10.0 did not — they alternate, so do
  not pattern-match; check, as here.)*
- **★ Guest Nodus workflow state becomes DURABLE in Docker for the first time.** It previously
  wrote to the worker's working directory (`/home/aindy`, no volume) and was lost on every
  container recreate. `docker-compose.yml` now declares `NODUS_RUN_STATE_ROOT` behind a new
  `nodus_state` named volume. **This directory grows and nothing prunes it** — see the entry
  below before deciding your retention.
- **Two new features ship DEFAULT-OFF and change nothing until you enable them:** authority
  negotiation (`AINDY_AUTHORITY_NEGOTIATION`) and flow fan-out (`AINDY_FLOW_FAN_OUT`). Both are
  phase 1 of multi-phase work and neither is exercised by any shipped flow or tool yet.
- **Eight spurious `Unknown event type` warnings per affected agent run disappear.** They were
  real emissions against an incomplete declaration, not a new behaviour.

### Changed — the runtime now declares the guest workflow store (#611)

**Operators: read this before upgrading if you run guest Nodus workflows.** Two of the three
changes below alter where guest run state is written and how long it survives.

Nodus's workflow framework keeps its own run records, created inside the guest VM. The runtime
reads none of them — it resumes through `PersistentFlowRunner` — but it had never *declared* the
substrate they live on, and at Nodus 6.0.0 the default store flips from `LocalWorkflowStore`
(file-backed JSON) to `SQLiteWorkflowStore`, which cannot read the other's records. An undeclared
host changes durability substrate on a schedule it does not set, so the runtime now states its
choice. See `docs/runtime/WORKFLOW_STORE_DECLARATION_PROPOSAL.md`.

- **The store backend is now `sqlite`.** `NODUS_WORKFLOW_STORE_BACKEND` is declared by the Nodus
  worker itself, so no configuration is required. One database file replaces one JSON file per
  run. **Existing JSON records are not migrated and are not read** — they have no consumer in
  this runtime, so nothing that mattered is lost. Do **not** run `nodus workflow migrate-store`
  expecting completeness: it enumerates only what `list_runs()` returns, which silently drops
  records whose file mtime is older than 30 days (measured: 432 of 629 carried, reported as a
  clean success). Details in `docs/runtime/NODUS_HANDOFF_workflow_store_migration.md`.
- **Nodus's background sweep thread is now off.** `NODUS_WORKFLOW_AUTOSWEEP=0`. Nodus auto-starts
  a 30-second sweep per long-lived process, which the default-on warm pool made real. It can
  terminally dead-letter a waiting guest record and — calling `expire_wait_timeouts()` without
  `release_schedules=True` — cannot resume anything. Leaving an unowned thread mutating a store
  the runtime now preserves durably would have been worse than the ephemeral status quo.
- **Guest run state is durable in Docker for the first time.** `docker-compose.yml` sets
  `NODUS_RUN_STATE_ROOT=/var/lib/aindy/nodus-state` on both `api` and `worker`, backed by a new
  `nodus_state` named volume. Previously the store rooted at the worker process's working
  directory — `/home/aindy`, with no volume — so guest run state was lost on every container
  recreate. **This grows over time and nothing prunes it**; Nodus's `terminal_max_age_days` bounds
  the *scan*, not the directory.

**Both declared values respect an operator who has already set them** — a non-blank existing value
is never overwritten, so `NODUS_WORKFLOW_STORE_BACKEND=local` remains a supported way to pin the
JSON store deliberately.

**Two things to get right if you set the root yourself:** use `NODUS_RUN_STATE_ROOT`, not the
legacy `NODUS_WORKFLOW_STORE_ROOT` (which relocates only the record half and leaves
`.nodus/graphs/` behind); and point it at local storage, because the SQLite store runs in WAL
mode, which is unsafe on NFS/CIFS.

The Docker image now creates `/var/lib/aindy/nodus-state` owned by `aindy` before the volume is
mounted over it — a named volume covering a path absent from the image is created `root:root`, and
the non-root runtime could not write to it.

Tracked as `ORCHESTRATOR-SPLIT-1` store 4. This declares the store's configuration; it does not
resolve the split, and the ownership contract is still owed.

### Added — one bounded downgrade attempt on a capability denial, default-off (#614)

`AUTHORITY-NEGOTIATION-1` phase 1. **Off by default**; set `AINDY_AUTHORITY_NEGOTIATION=1` to
enable. Phase 0 (#600) shipped `register_tool(..., degraded_variant=)` and deliberately consulted
it from nothing; this makes it consulted.

A denied capability terminates the step, and because approval is whole-plan, the only recovery was
a human approving an entirely new run — which discards the durable state the original accumulated.
A run that did nine steps of real work and was refused on the tenth started again from zero. With
the flag on, such a denial is offered **exactly one** downgrade to a fallback the *tool* declared
at registration, and only if the capability token already authorises it.

- **It cannot grant authority.** Negotiation decides only *which tool to attempt*; the fallback is
  then executed through `execute_tool`, which runs its own capability check. A negotiated tool
  passes exactly the gate an ordinary one passes — there is no new token, no amendment, and no
  widening path.
- **Bounded and downgrade-only.** One attempt per denial. A fallback may not declare its own
  fallback, so the bound is a property of the registry rather than a counter.
- **Recorded.** A new `AUTHORITY_NEGOTIATED` agent event carries the denied tool, the fallback and
  the outcome; the step result records `negotiated_from` so the history shows what was refused as
  well as what ran. New counter `aindy_authority_negotiation_total{outcome}` —
  `succeeded | no_variant | variant_denied | refused_not_granted | disabled | chain_refused`.
- **Arguments carry over unchanged.** Declaring `degraded_variant=X` is the tool author's promise
  that `X` accepts the original's arguments. There is no argument-mapping vocabulary, so a
  mismatched variant fails at execution rather than at declaration.

Only the tool-level denial site negotiates. The other `CAPABILITY_DENIED` emissions refuse a
missing token or the run-level `execute_flow` capability, where there is no tool and therefore no
`degraded_variant` to declare.

**Nothing changes with the flag off**, which is every existing deployment: the denial path is
byte-for-byte what it was, and the counter reports `disabled`.

### Fixed — the agent-event vocabulary is now one list, and pinned (#615)

The set of valid `AgentEvent.event_type` values existed in **two** places and neither described
reality. `AINDY/db/models/agent_event.py` held 9 names and had **zero importers**;
`agent_event_service.py` held 14 and was the one consulted; **22 were actually in use**. Eight
types — `AGENT_STEP_COMPLETED`, `AGENT_STEP_FAILED`, `COLLABORATION_STARTED`, `FAILED` and the
four `DELEGATION_*` — logged `Unknown event type` on every emission and were written anyway.

- **One canonical list**, `AINDY/agents/agent_event_types.py`, with all 22 names declared.
  `agent_event_service.AGENT_EVENT_TYPES` re-exports it, so existing imports are unaffected.
- **The stale copy under `AINDY/db/models/` is removed**, and a test prevents one returning there.
  That location is the *cause*: `scripts/check_schema_version.py` content-hashes every file under
  `db/models/`, so adding one string cost a `SCHEMA_CONTRACT_VERSION` bump, a baseline
  regeneration and two test-assertion edits — for a change with **no DDL**, since `event_type` is
  a plain `String(32)`. Every commit that added a type took the cheaper path, which was the
  rational choice each time. A vocabulary that costs a schema ceremony to correct stays wrong.
- **A contract test now pins it**, mirroring `SystemEventTypes`: a SHA-256 baseline
  (`tests/baselines/agent_event_contract.json`), an ORM column guard, and — the part a hash
  cannot do — a check that every type *emitted in source* is declared.

**Behaviour is unchanged.** `emit_event` still warns on an unknown type and still writes it:
losing an audit row is worse than recording one with an undeclared name. The guard is a test, as
it is for system events; it makes a new name intentional, while the warning makes it visible.

Operators will see **eight fewer spurious `Unknown event type` warnings** per affected run.
`SCHEMA_CONTRACT_VERSION` is `2026-09-10` (no migration — the ORM change is a deleted constant).

### Added — declared fan-out in the flow engine, default-off (#616)

`FLOW-PARALLEL-1` phase 1. **Off by default**; set `AINDY_FLOW_FAN_OUT=1` to run a declared
group's branches concurrently. Phase 0 (#603) widened the transaction — ordinals allocated per
superstep at a barrier, the merge moved out of per-node status handling — and both already took a
list of one. This is what lengthens it.

A flow can now declare `FanOutEdgeGroup(["b", "c", "d"])` as a node's successors. The group runs
as **one superstep**: branches execute in declaration order, each on **its own database session**,
their patches merge centrally on the runner's session, and the whole group gets one contiguous
block of `FlowHistory` ordinals allocated at the barrier.

- **The flag gates concurrency, not semantics.** With it off, a declared group runs its branches
  sequentially in declaration order — same patches, same merge, same ordinals, same history. Only
  the timing differs, so turning it off can never change what a flow computes.
- **Width is bounded process-wide**, not per flow run. Runners are created from request handlers,
  syscall dispatch, rehydration and scheduler recovery, so a per-run bound would allow
  *runs × width* concurrent sessions against a connection budget shared with request handling.
  One shared pool, defaulting to 4, overridable with `AINDY_FLOW_FAN_OUT_MAX_WIDTH`.
- **`WAIT` inside a group is refused**, loudly and by decision. Holding the other branches'
  patches across a suspension would need a durable partial-superstep record that does not exist.
- **Branches must converge on the same successor**, enforced rather than chosen. Declared join
  policies (`all`, `any`, `quorum(k)`) are phase 2; until then a failed branch fails the superstep.

**No existing flow changes.** A flow that declares no group resolves a frontier of one and takes
exactly the previous code path. **Graph signatures of existing flows are unchanged** — verified
against the live `AGENT_FLOW`, `NODUS_SCRIPT_FLOW` and `NODUS_COMPILE_AND_RUN_FLOW` digests, so no
suspended run quarantines on upgrade. Adding a group to a flow *does* change that flow's
signature, which is correct: it is a topology change, and a run planned against the sequential
shape must quarantine.

No schema change and no migration: a superstep is N existing `FlowHistory` rows, not a new table.


## 2.10.0 — 2026-09-09

**Operator notes — read before upgrading.**

- **This is a plain `pip install`. No schema step.** `SCHEMA_CONTRACT_VERSION` and the Alembic
  head are unchanged from 2.9.0, so `bootstrap-schema --reconcile` is not needed. *(2.8.0 did
  need one and 2.9.0 did not; they alternate, so do not pattern-match — check, as here.)*
- **`pydantic-core` is no longer pinned by this package.** If you were holding it to our number
  to make a resolution work, you can stop. See the entry below.
- **`nodus-lang` moves 5.9.0 → 5.13.0, which is a security release upstream — and this runtime
  was not exposed to the vulnerability.** nodus `#843` confined `nodus serve`'s filesystem by
  default; `RuntimeService` and `nodus serve` have zero references in `AINDY/`, because the
  runtime embeds `NodusRuntime` directly and passes `allowed_paths` explicitly. Stated plainly
  so nobody has to infer their exposure from a version number.

### Changed — `pydantic-core` is no longer pinned by this package (#591)

- **`pydantic_core==` is removed from `pyproject.toml` and `AINDY/requirements.txt`.** Consumers
  resolving against `aindy-runtime` no longer have to satisfy an exact `pydantic-core` version
  from us; pip derives it from `pydantic`, which fixes it with `==` of its own. Anyone who was
  holding `pydantic-core` to our number to keep a resolution working can stop.
- **Reproducibility is unchanged.** It never came from our line — it comes from `pydantic`'s own
  exact requirement. Ours was a second, unauthoritative copy of a value we do not choose, and a
  hand-maintained copy of a derived value can only drift from the thing deriving it. It drifted
  three times in a week: #575, #584 and #590 each failed with `ResolutionImpossible`.
- **Why grouping did not fix it, since #583 shipped claiming it would:** a dependabot group bumps
  whichever members have updates, *each to its own latest*. For an `==`-linked pair that is valid
  only in the coincidence where the newest `pydantic-core` is the exact one the newest `pydantic`
  pins — so it fails whether it moves one member or both. The group is kept only as a guard rail
  in case the pin is ever re-added.
- **The convention this makes an exception to:** `AINDY/requirements.txt` otherwise pins
  transitives exactly. The rule that survives is **pin what you choose, never what is derived** —
  a transitive whose version is fixed by an exact requirement upstream must not be pinned here.
- Recorded under `DEP-UPGRADE-DEFERRED-1`, including that
  `tests/unit/test_dependency_pin_agreement.py::test_no_installed_package_forbids_our_declared_pins`
  would have caught all three at a developer's desk and was not run on any of them.

### Fixed — the DeepSeek client did not meter token usage (`COST-GOVERNOR-1` phase 0, #597)

- `DeepSeekLLMClient.chat_completion_response` returned the provider response without calling
  `observe_llm_usage`, so `aindy_llm_tokens_total` recorded **nothing** for DeepSeek. Phase 0
  (#564, in v2.9.0) metered the raw response path for anthropic, openai and azure_openai and
  missed the fourth client. Nothing routes through it today, so no spend was lost from a bill —
  but any adoption of that provider would have measured zero, which is the precise failure
  phase 0 existed to prevent.
- **The guard that should have caught it existed and was not wrong — its census was.**
  `test_every_provider_client_meters_its_response` parsed the AST rather than matching strings
  (deliberately, per `CLAUDE.md`), but iterated **three file paths written by hand**. A test
  named *every* meant *these three*. The census is now derived from the source: any
  `AINDY/platform_layer/*_client.py` defining `messages_create` or `chat_completion_response`
  must meter exactly once, so a fifth provider is covered on arrival rather than on remembering.
- A liveness assertion pins the discovery at four or more clients and names `deepseek`
  explicitly, so a census that silently stops matching the layout fails instead of passing
  vacuously — the empty-set-satisfies-everything shape catalogued in `CLAUDE.md`.
- Mutation-verified 3/3: deleting the deepseek meter fails two guards, metering in `chat()` as
  well fails the exactly-once guard, and breaking discovery fails the liveness guard.
- `docs/runtime/LLM_SEAM_ADOPTION_SCOPE.md` §4 and §7 corrected — they described phase 0 as
  outstanding work when the same PR that wrote them (#564) had already done it, which made the
  seam look blocked when it was not.

### Added — a tool can declare a lower-authority fallback (`AUTHORITY-NEGOTIATION-1` phase 0, #600)

- `register_tool(..., degraded_variant="other_tool")` names a registered tool that may one day be
  attempted when this tool is refused for lack of authority. It sits beside `isolation` and
  `env_spec` on the same declaration surface rather than inventing a fourth vocabulary there.
- **★★ Phase 0 is INERT and that is the whole design.** Nothing consults the field: no denial
  path negotiates, and a tool declaring a variant behaves in every observable respect as it did
  before. This ships the vocabulary so it is reviewable, on the declare-then-enforce sequence that
  let `EXEC-ENV-BIND-1` land in pieces. **The entry stays open** — a declaration nothing reads is
  `ECOGAP-4`'s G4a, and this repo already carries one of those.
- **The tool declares it, never the plan and never the model.** Same rule that makes `env_spec`
  safe: the thing being constrained must not choose its own constraint, or a model that was just
  refused could nominate whatever it liked as its "lower authority" option.
- **Validation splits, of necessity.** Local checks (non-empty, not self-referential) happen in
  the decorator; the three cross-tool rules — target is registered, `caps(fallback)` is a
  **strict** subset of `caps(original)`, target declares no variant of its own — are swept at
  startup. A forward reference is legitimate, and a tool's capability set resolves against
  definitions supplied by plugin providers that load after the import pass, so "at registration"
  was not achievable for those three. The design doc said it was; it is corrected.
- **★ Unevaluable is reported separately from failed.** `_get_capabilities_for_tool` returns `[]`
  both when a tool requires nothing and when the lookup could not run. An empty set for the
  original makes a strict subset impossible, so a naive check would blame an operator's typo for
  an unloaded capability provider — green-check variant 10 in reverse. Chain detection runs first,
  so a structural error is still named correctly where capabilities do not resolve.
- The startup sweep **raises unconditionally**, unlike the syscall check beside it which warns
  outside prod: a malformed declaration is a deterministic coding error, not an environment
  difference. No tool declares a variant today, so the sweep examines nothing and cannot change
  any boot; the startup log prints the count so "none declared" and "never ran" stay distinct.
- Mutation-verified 5/5, including a mutation that simulates phase 1 arriving early — a stray read
  of the field on an execution path fails the inertness guard.
- **★★ The first version of this was not inert, and CI caught what the unit suite could not.**
  `validate_degraded_variants()` opened with `_ensure_tools_loaded()`, which runs
  `_ensure_runtime_agent_defaults()` — a trusted bootstrap registration. That took a platform-only
  boot from `bootstrap_registration_count: 0` to `1` and failed `tests/api/test_version_api.py`.
  The sweep no longer forces loading; it validates the tools registered when it runs, and the
  startup log says how many it examined so a vacuous sweep is visible rather than reassuring.
- **★ Why the unit suite was structurally blind to it:** every test in the new file patches
  `_ensure_tools_loaded` to a no-op so the registry stays isolated — correct for what it isolates,
  and it makes any assertion about *how that dependency is used* impossible. **A fixture that
  neutralises a dependency also neutralises any test of how that dependency is used.** A guard
  that asserts the call does not happen now exists, and re-adding the call fails it.

### Changed — flow history ordinals and state merge are now per-superstep (`FLOW-PARALLEL-1` phase 0, #603)

- **No behaviour change.** A superstep is one node today, so ordinals and merges resolve exactly
  as before. This widens the *transaction* so fan-out has a reviewed seam to arrive into; it does
  not add concurrency, and the runtime concurrency model is untouched.
- `FlowHistory.sequence_number` is allocated by `_allocate_sequence_numbers(run, count)` for a
  whole superstep **at the barrier**, in declaration order. The `max(sequence_number) + 1` it
  replaces carried a comment stating its own precondition — *"a run's nodes execute sequentially
  (no concurrent writers)"* — which is precisely what fan-out removes. With `count=1` the result
  is identical, pinned by a parametrised equality test.
- The state merge moved out of `_handle_node_status`'s SUCCESS branch into `_merge_superstep` on
  the runner. **Called per node, `merge_state` can only ever see one patch, and one patch at a
  time is completion order** — which defeats `last_write_wins`, the policy module's entire point.
  Only SUCCESS branches contribute, preserving exactly what the previous location did with a
  WAIT branch's patch (nothing).
- **★ The relocation nearly removed a guarantee.** The pre-existing seam test drove
  `_handle_node_status` — the function the runner calls — so it proved *wiring* for free. Driving
  `_merge_superstep` directly left the runner free to stop calling the seam with every merge test
  green. An AST wiring guard restores it. **When a test moves with its code, check whether the
  old location was carrying a property the new one does not.**
- Mutation-verified 4/4: per-branch ordinal allocation, per-branch merging, dropping the SUCCESS
  filter, and unwiring the seam each fail a specific guard.
- Design and impact analysis: `docs/runtime/FLOW_PARALLEL_DESIGN.md`. **Phase 1 introduces
  concurrency and needs its own approval** — branches cannot share the runner's DB session, and a
  fan-out width of N spends N connections from a budget shared with request handling.

### Changed — `nodus-lang` 5.9.0 → 5.13.0 (`NODUS-UPGRADE-1`, #606)

- Bumped across **all three pin sites** the entry names — `pyproject.toml`,
  `AINDY/requirements.txt`, and the `Install MCP extra` CI step, which installs directly and so
  re-resolves a constraint fixed only in the first two.
- **No breaking change at our call site, verified rather than assumed.** `NodusRuntime.__init__`
  has no `**kwargs`, so a renamed confinement argument raises instead of silently unconfining the
  guest. Signatures were diffed between 5.9.0 and 5.13.0 in a throwaway venv: **nothing removed**,
  two parameters added (`extensions`, `max_memory_mb`). All four arguments
  `nodus_runtime_kwargs()` passes — `allowed_paths`, `allow_subprocess`, `allow_network`,
  `allow_env` — are present in both.
- **`aindy-runtime[mcp]` stays installable** (`MCP-SDK-2X-1`): `nodus-mcp` 0.1.3 requires only
  `nodus-lang>=4.0.0`, so no cap blocks the major-line move, and a clean-venv plan resolves
  `nodus-lang 5.13.0` + `nodus-mcp 0.1.3` + `mcp 1.30.0` with the `<2` cap intact.
- **★ 5.13.0 carries a security fix we were not exposed to** — `nodus serve` confined the
  filesystem by default (`#843`); code posted to `POST /execute` could previously read and write
  anywhere the server process could. `RuntimeService` and `nodus serve` have **zero references**
  in `AINDY/`; we embed `NodusRuntime` directly and pass `allowed_paths` explicitly. Recorded
  because `NODUS-UPGRADE-2`'s rule is to read the intervening notes before assigning severity —
  a severity taken from version distance is not an assessment.
- New capability worth noting against open entries: **`max_memory_mb`** on the guest runtime is
  the per-execution memory ceiling `SYSMAX-3` records as "needs OS integration", now available on
  the nodus path. Not adopted here; this bump changes pins only.

### Fixed — the registry size guard measured characters while its constant said bytes

- `tests/unit/test_debt_registry_accuracy.py` capped registry entries with `len(line)` —
  **characters** — while the constant was named `_MAX_ENTRY_BYTES` and the failure message
  printed "B". Every measurement of `CLAUDE.md`'s growth in that file is in bytes, so the guard
  enforced a different quantity from the policy it implements.
- **It drifted in the loose direction for a specific reason:** these entries are dense with the
  multibyte characters this file uses most (`★`, `—`, `→`), so the effective byte budget ran
  systematically above the stated one. **Four entries sat over the documented cap with the guard
  green.** Those are trimmed, and the caps are ratcheted to the new high-water mark (1150→1144,
  850→833).
- Also corrects `FS-SCOPE-1`: `EXEC-ENV-BIND-1` phase 3 gave the tool seam a scoped `cwd`, which
  is a default *location*, not a boundary — `roots` is still unenforced there, and a bare
  subprocess can open any path the OS allows. The entry previously read as though the remaining
  work was only "the other seams".

### Fixed — a soak assertion could fail on a correct runtime (`IDEM-11`'s contention test)

- `test_the_gate_degrades_to_at_least_once_under_contention` asserted
  `1 <= len(runs) < WORKERS`. The upper bound is a **race outcome, not a guarantee**: the
  idempotency contract says a caller that loses the insert race to a live pending row degrades
  to `AT_LEAST_ONCE`, and with barrier-synchronised callers it is entirely legal for *all* of
  them to lose it. It failed CI with `8 < 8` and passed on an immediate re-run of the same
  commit — the signature of an assertion on timing rather than a regression.
- **Replaced rather than deleted, because it was reaching for something real** ("the gate must
  not be a no-op"). A **second wave** now dispatches the same action after the first completes:
  the record is committed and terminal, nothing is racing, so every caller must replay it. That
  is the guarantee the contract actually makes, and it holds regardless of scheduler timing.
- **Mutation-verified against live Postgres and Redis**, and the first mutation was not good
  enough: disabling the gate entirely was caught by the *pre-existing* degradation-counter
  assertion before the new one ran, which would have proved nothing about the new code. Killing
  only the completed-record replay reaches it, and it fires with its own message.


## 2.9.0 — 2026-09-04

### Changed — the response envelope can say "partly applied" and "outcome unobserved" (`EFFECT-PARTIAL-1`, `EFFECT-OUTCOME-UNKNOWN-1`)

**Operators and API consumers must read this before upgrading.**

- **`status` in the syscall response envelope may now be `partial` or `unknown`, not only
  `success` or `error`.** A batched effect where some units applied and some did not was
  previously forced through a binary envelope, making it either a **lie** (`success`, silently
  partial) or a **waste** (`error`, discarding the units that landed). Neither was recoverable
  afterwards, because nothing recorded which units applied.
- **The contract for consumers: treat any status that is not `success` as not-success and
  reconcile.** Do not branch on `== "error"`. Four in-runtime sites did, and at each of them a
  `partial` would have fallen through to the success path — they were fixed here, and a test now
  prevents a fifth.
- **Nothing emits the new values yet, so this release changes no response you receive.** A
  handler opts in explicitly via `AINDY.kernel.syscall_outcome`; a test asserts none does today.
  The widening ships first precisely so that consumers can be ready before the first emitter.
- **The envelope gains an `outcome` key** — `None` normally, and `{"units": [...], "detail": ...}`
  for a partial or unknown outcome. Present on every envelope including errors, so the key shape
  is stable.
- **`EffectRecord.status` is now written from the same resolution.** #560 added `partial` to the
  column and the dispatcher's ledger write passed a hardcoded `"success"`, so the value could be
  stored and no code path could ever store it. The record is what an operator reconciles from
  once the response is gone, which makes this the half that mattered most.
- **A `partial` that cannot name its units is refused**, returning an error envelope and
  recording `failed` — the entry's own reading of that situation. It is refused rather than
  raised, because the effect has already happened and raising would discard the handler's data.
- New metrics: `aindy_syscall_outcome_total{syscall,status}` and
  `aindy_syscall_outcome_refused_total{syscall,reason}`. A non-zero refusal count is a handler
  bug, not a workload property.

### Fixed — two registry entries described gaps their own PRs had already closed, and one closed gap was not closed

- `CANCEL-REACH-1` and `EXEC-ENV-BIND-1` were re-filed accurately after #566 and #567 shipped
  against them. Both registry lines still described the pre-fix state; anyone scanning for open
  work got a wrong answer and nothing said so. This is the third such correction in a week
  (#557, #565), which is why the *reason* is recorded here rather than only the fix: an entry is
  most likely to be stale in the hours right after its own PR merges.
- **`CANCEL-REACH-1` keeps two residuals that were previously unrecorded.** The syscall
  dispatcher chokepoint the entry proposed was never taken — `SyscallContext` carries no run
  identity, so it needs a new field rather than a hot-path lookup, and that is the same missing
  identity `INITIATOR-IDENTITY-1` and `COST-GOVERNOR-1` hit at their own seams.
- **An over-claim shipped with #566 and is corrected here.** The out-of-process tool worker
  passes `run_id=None`, documented as safe "because that path is hard-killable by its isolation
  class instead." That capability exists and **nothing invokes it on cancel** — the worker is
  killed by `subprocess.run(timeout=…)` and by nothing else, so a cancelled run's in-flight
  isolated tool still runs to completion. Source and test docstrings now say so. No behaviour
  changes in this PR; what changes is that the gap is visible.

### Added — designs for the three remaining P1 entries that are not code-shaped

- `docs/runtime/AUTHORITY_NEGOTIATION_DESIGN.md` (`AUTHORITY-NEGOTIATION-1`) — design only, no
  code. **It overturns the primitive the entry itself proposed:** `amend_token` is not needed for
  the downgrade path, because a fallback requiring capabilities the run's token *already grants*
  needs nothing minted, amended, or re-approved. The executable condition is
  `required(fallback) ⊆ token.allowed_capabilities` — not a subset of the *denied* capability,
  which is the tempting formulation and says nothing about whether the token grants it either.
- `docs/runtime/WITNESS_AND_BASELINE_SCOPE.md` (`SUBSTRATE-WITNESS-1`, `PERF-BASELINE-1`) — both
  re-measured rather than read from the registry. `PERF-BASELINE-1`'s blocking half is closed
  (metric readback 0→7 files, concurrency drivers 0→7, soak suites 0→4); what remains is one
  latency assertion, and the scope argues against closing it with wall-clock thresholds.
  `SUBSTRATE-WITNESS-1` is unchanged: `execute_tool` and `EffectRecord` still appear zero times
  in the flagship consumer's own source.
- No behaviour change. Documentation and registry accuracy only.

### Changed — cancelling a run now stops it at the next effect, not the next segment (`CANCEL-REACH-1`)

- `sys.v1.agent.cancel` commits a terminal status in a separate session, and the execution chain
  observed that only **between segments**. Every remaining tool in the current segment ran to
  completion. A cancelled run now refuses its **next tool call**, which narrows the window from
  segment granularity to effect granularity.
- **It is cooperative, and that is the contract, not a limitation to discover later.** A tool
  already executing is not interrupted; the next one is refused, and the result says so
  (`{"success": false, "cancelled": true}`). The runtime can hard-kill a Nodus worker and a
  sandboxed plugin and cannot hard-kill a tool it invoked in-process — that asymmetry is
  `TOOL-SEAM-ISOLATION-1`'s half of the same design, where terminate strength follows the
  isolation class.
- **It fails open, deliberately and unlike every other guard here.** An unreadable cancellation
  state means "not cancelled". Refusing an effect because a database blip made the answer
  unreadable would abort live work nobody cancelled — a missed cancel costs one more effect, a
  false cancel costs the run.
- **It does not query per effect.** A cancellation check on a hot tool path is exactly the shape
  that exhausted the connection pool once (`RT-MEMTXN-LEAK-1`) and produced an N+1 (`MEM-RECALL-N1-1`),
  so it uses its own short-lived session, at most once per run per two seconds, and caches a
  `cancelled` answer permanently because cancellation is terminal. It never touches the caller's
  session.
- **New metric `aindy_run_cancel_observed_total{surface}`** — without it, a run that stopped early
  and a run that ran three more tools look identical from outside, and the narrowing this change
  claims would be unmeasurable.

### Added — LLM token usage is now measured (`COST-GOVERNOR-1`, the meter half)

- Two new metrics: **`aindy_llm_tokens_total{provider, model, kind}`** (`kind` is `prompt` or
  `completion`) and **`aindy_llm_usage_unreadable_total{provider, model}`**. Recorded for the
  OpenAI, Azure OpenAI and Anthropic clients.
- **Why this was a gap and not merely an omission:** the runtime enforces a 300-second wall-clock
  ceiling and a 256 MiB memory ceiling on execution units whose dominant cost is **tokens**, which
  it did not measure at all. Four quota dimensions existed — wall time, memory, syscalls,
  concurrency — and none of them was the one that matters for an LLM runtime.
- **And the quantity was discarded, not just uncapped.** Every provider client returned
  `str(response.choices[0].message.content)`, so the usage object on the response lived for one
  stack frame and was dropped. Nothing downstream could have metered spend; there was nothing
  left to meter.
- **A response whose usage cannot be read is counted, not ignored.** Without that second counter,
  a flat token count would mean either "no calls happened" or "every call was made and none of
  its usage could be read" — states that demand opposite responses from an operator.
- **Metering can never fail a call that already succeeded.** The tokens are spent either way; an
  accounting problem must not become a user-visible error.
- **Labels stop at provider and model deliberately.** Tenant is the more useful partition for a
  governor and is omitted on purpose: a Prometheus label is a time series per distinct value, so
  a tenant label grows cardinality with the customer list. Per-tenant accounting belongs in the
  counter a governor checks — a cache, keyed and expiring — not in the observability surface.

**This is the meter, not the governor.** Nothing here refuses a call and no budget exists yet.
Admission control needs *reserve → call → reconcile*, and it needs this first: you cannot
reconcile against an actual you never recorded.

### Added — an isolated tool can declare what its worker may see (`EXEC-ENV-BIND-1` phase 3)

- `register_tool(..., env_spec={...})` lets a tool declare its execution environment. The
  worker subprocess is then spawned with that environment applied — an `env` allow-list, a scoped
  working directory, a shorter wall clock.
- **Why this was open:** `TOOL-SEAM-ISOLATION-1` moved a declared tool *out of the process* but
  did not narrow what that process can **see**. The worker was spawned with no `env=` and no
  `cwd=`, so it inherited the **entire server environment** — `SECRET_KEY`, `DATABASE_URL`, every
  provider API key — and the server's working directory, which holds `alembic/` in Docker and
  `AINDY/.env` in dev. Isolation was process-level and never visibility-level.
- **Nothing changes for a tool that declares nothing.** The tool floor is today's behaviour
  written down, and it produces no spawn arguments at all — same environment, same working
  directory, same timeout. This is deliberately not the guest floor: a tool is first-party code
  an operator registered, and clamping tools to the guest's floor would break every one that
  legitimately reads a credential for the service it calls.
- **A declaration can only ever narrow.** A tool cannot widen its own environment by declaring a
  permissive descriptor, and a declared wall clock can shorten the worker's leash but never
  lengthen it.
- **A malformed declaration is refused at registration**, not at first call — an operator sees it
  at startup rather than the first time someone happens to invoke that tool.
- **What this still cannot enforce:** `authority.network` and `authority.subprocess`. A bare
  subprocess shares the host's network namespace and can spawn children, and no spawn argument
  changes that — which is why this tier reports `insecure-dev` and why the container runner
  exists. The record says what was achieved, not what was asked for.

### Added — a flow can declare how two writers resolve one state cell (`FLOW-PARALLEL-1`)

- Flow definitions accept `state_policies: {cell: {...}}`, declaring per-cell conflict
  resolution: `last_write_wins`, `reduce` (with a commutative, associative operator), or
  `barrier` (every named writer must have written).
- **Why this lands before fan-out exists.** The engine merged node output with
  `state.update(patch)` — last-write-wins, harmless only because plan steps are strictly
  sequential and there is never a second writer. The moment fan-out is added that silently
  becomes a *completion-order* race: two branches writing one cell yield whichever finished
  last, varying between runs and unreproducible from the record. Adding the policy afterwards
  costs far more, because by then flows exist that depend on the accidental ordering and each
  has to be audited to find out which.
- **An undeclared double-write raises rather than resolving.** The runtime does not pick a
  default: last-write-wins is right for a "latest reading" cell and wrong for a counter, and a
  silently-wrong merge produces a plausible value nobody checks. Branches writing *different*
  cells need no declaration.
- **Determinism is the property, not merging.** `last_write_wins` resolves in declaration order,
  never completion order; `reduce` accepts only commutative, associative operators, so its result
  does not depend on order at all — a non-commutative operator is refused rather than supported.
- **No behaviour change today.** With a single writer the merge is exactly `state.update(patch)`.
  It is wired onto the live path rather than beside it so the first fan-out is written against
  the real seam.
- `state_policies` is deliberately **not** part of the flow graph signature: `FLOW-GRAPH-SIGNATURE-1`
  hashes topology, not semantics, so editing a policy does not quarantine in-flight runs.

### Fixed — the LLM path a structured caller actually uses was not metered (`COST-GOVERNOR-1`)

- `observe_llm_usage` was wired into `chat()` only. `chat()` returns **a string**, so a caller
  needing tool blocks or the raw response cannot use it — and the raw methods
  (`messages_create`, `chat_completion_response`) were unmetered. The meter therefore covered the
  path a real consumer cannot take.
- Metering now sits on the raw response path in each client, which `chat()` delegates to. The
  meter in `chat()` was **removed at the same time**: leaving both would double-count every chat
  call, and a number that is silently 2× is a fabricated measurement — worse than a gap, and the
  one failure this meter's design rejects outright. A governor reserving against a doubled meter
  would refuse calls that were within budget.
- Pinned two ways: a `chat()` call is asserted to record exactly its prompt tokens, and each
  client is asserted over its AST to hold exactly one metering call site — two means the
  double-count, zero means an unmetered provider.

### Added — scope for routing a real consumer through the LLM seam

`docs/runtime/LLM_SEAM_ADOPTION_SCOPE.md`. **Read it before building `COST-GOVERNOR-1`'s
governor half.** The seam has no consumer: nothing in the runtime outside `platform_layer` imports
an LLM client, and every real call in the ecosystem constructs its own SDK client directly. A
budget enforcer built there would refuse zero calls while passing every test written for it.

The scope records why the obvious integration does not work (the seam is text-shaped; its one real
candidate needs structured tool output), the path that does, the diagnosability regression it
trades for, and what the governor still needs beyond adoption.


## 2.8.0 — 2026-09-03

### Added — a suspended run can no longer resume into a changed flow (`FLOW-GRAPH-SIGNATURE-1`)

**★ This release changes the schema.** One additive, nullable column — `flow_runs.graph_signature`
(Alembic `0018`). Per `FR-14`, an additive runtime column makes a bare `bootstrap-schema` exit
**3**; under `set -e` with `restart: unless-stopped` that is a crash loop, not a warning. Existing
deployments must run `aindy-runtime bootstrap-schema --reconcile`, or branch on exit code 3.

- A `FlowRun` was restored against whatever definition `register_flows()` produced *that* boot.
  Nothing recorded what the run was planned against, so a node renamed or an edge rerouted
  between suspend and resume executed against a definition the run was never planned for —
  **silently, and reported as success.**
- A run now records a hash of its flow's **shape** at start; a resume compares it and
  **quarantines the run** (`status="dead_letter"`, with a reason) instead of executing it. The
  check runs before the claim, so a quarantined run is not left stranded in `executing`.
- **Why this matters more than when it was filed:** the recent `FR-15` work made a resume a
  durable queue message rather than an in-process closure, so one can now sit in a queue **across
  a deploy** and be picked up by a worker running different code.

**What the signature covers, because that is the whole design.** Node identities and edge
topology: the start node, the terminal set, every edge source, each source's targets *in order*
(the runtime takes the first matching edge, so order is meaning), and *whether* an edge is
predicate-gated.

**What it deliberately excludes:** node bodies, `node_configs`, and predicate implementations
*and their names*. A hash that moved on every deploy would quarantine every in-flight run and be
switched off within a week.

**The blind spot, stated rather than left to be discovered:** a changed predicate that reroutes
control flow is **not** caught. This detects a moved graph, not a changed decision.

**Nothing is quarantined on upgrade.** An absent signature means "cannot tell" and proceeds
exactly as before — runs created before this column, and flows no longer registered, are
unaffected. A conflict requires two known signatures that differ.

### Added — an effect record can now say "partly applied" and "outcome unobserved"

`EffectRecord.status` gains two values, and the set becomes enforced rather than conventional.
**No migration** — the column is a plain `String(32)` with no CHECK constraint.

- **`partial`** (`EFFECT-PARTIAL-1`) — some units of a batched effect applied and some did not.
  The syscall envelope is binary, so a five-unit effect with two failures forced through it was
  either a **lie** (`success`, silently partial) or a **waste** (`error`, discarding the three
  that landed), and neither was recoverable from afterwards because the record did not say which
  units applied. Write the per-unit outcome into `result_payload`: a `partial` with no such
  record is strictly worse than `failed`, since it reports that something went wrong and removes
  the ability to say what.
- **`unknown`** (`EFFECT-OUTCOME-UNKNOWN-1`) — dispatched, outcome unobserved. Narrowly: a read
  timeout after a full request write, which is the *only* genuinely ambiguous phase. A DNS
  failure, a refused connection or an incomplete write are knowably **not dispatched**; an
  acknowledgement is knowably **landed**. It is a claim about the world, not about the runtime's
  confidence — an unclassified exception is still `failed`.
- **`pending` is now refused as a completion status**, with an error that says why. It was the
  obvious thing to reach for when an outcome is unobserved and it is wrong twice over: the TTL
  cleanup job hard-excludes pending rows, so an honest ambiguity parked there would never be
  cleaned up, and the stale-handler warning would fire on it hourly as a malfunction.
- **`complete_effect_record` now validates.** It previously accepted any `str` against a column
  with no constraint, so the vocabulary was a docstring and a habit — a typo wrote a status
  nothing would query for, and the TTL reaper would silently treat it as terminal.

**Nothing emits the new values yet.** This is the vocabulary; the surfaces that would produce
them are separate changes. The envelope stays binary — widening it is a consumer-visible response
change and is deliberately not bundled here.

### Added — distributed deployments can now opt in to async scheduler dispatch (`FR-15`)

- `AINDY_ASYNC_SCHEDULER_DISPATCH` **is no longer refused under `EXECUTION_MODE=distributed`.**
  A resume crosses the queue as a reconstructible descriptor rather than a closure the transport
  would drop, so the reason for the refusal is gone.
- **It is opt-in there, and does not inherit the thread-mode default.** Set it explicitly to
  enable it. Nothing changes for any existing deployment.
- *Why opt-in rather than on:* the transport is proven — a real one-node flow now resumes end to
  end over live Redis with nothing stubbed, an unreconstructible resume is dead-lettered, and
  duplicate delivery executes once. What is **not** proven is a separate worker *process*, the
  scheduler actually routing there, and cross-process concurrency. Every defect found on this
  path so far has lived at a process boundary, including the last one — a worker whose flow
  registry was empty. Defaulting it on would assert evidence nobody has.
- **What to watch after enabling:** `aindy_execution_dispatch_total{mode="async"}` should move,
  and the dead-letter queue should not. A resume that cannot be rebuilt is dead-lettered by
  design, so a DLQ entry is a signal to read rather than a silent loss.
- Thread-mode deployments are unaffected — that half shipped in 2.7.0 and its default is unchanged.

### Changed — what CI proves about a distributed resume (`FR-15`)

- `tests/integration/test_soak_distributed_resume.py` drives the whole path on **live Redis and
  live PostgreSQL**: the real dispatcher enqueues a resume, the real `process_one_job` dequeues
  and rebuilds it, and the assertions are on what the far end received. It pins that an
  unreconstructible resume is **dead-lettered rather than acknowledged**, and that duplicate
  delivery of the same resume executes the work exactly once.
- **This was evidence, not a behaviour change.** When it landed,
  `AINDY_ASYNC_SCHEDULER_DISPATCH` still refused `EXECUTION_MODE=distributed`, so a green run
  could not be mistaken for production being fixed. **A later change in this same release lifted
  that refusal** — see *"distributed deployments can now opt in"* below for the state you
  actually get.

### Fixed — a soak that could not see the thing it tested

- **`get_queue()` returns an in-memory backend whenever `TESTING` or `TEST_MODE` is set, and
  checks that *before* `REDIS_URL`.** `pytest.integration.ini` sets both, so **no test in this
  repository could reach the Redis queue backend.** The first version of this soak passed 6/6
  while enqueueing and dequeueing inside one process, proving nothing about the transport it
  existed to exercise.
- The soak now constructs the Redis backend directly, on an isolated key namespace, and
  **asserts the backend is Redis and not degraded** before running anything — so the vacuum
  cannot recur silently. `QUEUE-DURABILITY-CLASS-1`'s in-memory fallback is the other way this
  same vacuum can appear, and the assertion covers both.
- Worth recording for the next person: this is the **second** instance of the shape in
  `FR-15`'s own path. `async_heavy_execution_enabled()` also returns False under those two
  variables before reading its flag. A test-mode short-circuit placed above the real decision
  makes the real path untestable while every test passes.

### Added — a scheduler resume can now cross a process boundary (`FR-15`, stage 2)

- A resume travels the distributed queue as **two identifiers** — the run id and its execution
  type — instead of a callback that cannot be serialised. The worker rebuilds it at the far end
  with the same call the restart-rehydration sweeps make on every boot.
- **No behaviour change from this entry.** It built the path and proved it, in the
  build-prove-flip order stage (a) used; `AINDY_ASYNC_SCHEDULER_DISPATCH` still refused
  `EXECUTION_MODE=distributed` at that point. **The flip is also in this release** — see
  *"distributed deployments can now opt in"* below.
- **An unreconstructible resume is dead-lettered, not acknowledged.** That is the whole point:
  a worker treats an unresolvable message as *finished* — warn, ack, report success — so the
  previous behaviour would have stranded a run in `waiting` forever with nothing to retry and
  no dead-letter entry. The resume branch is checked **before** the JobLog lookup for the same
  reason: a resume legitimately has no JobLog, and reaching that lookup means falling into the
  silent-loss path.
- A resume whose claim is lost to another instance is a **success**, not a failure. The rebuilt
  callback performs its own atomic claim, so duplicate delivery is a no-op by design; failing
  those would fill the dead-letter queue with correctly-deduplicated messages.
- The descriptor carries no state — only identifiers. A payload holding a segment index or a
  step list would be a snapshot, and a snapshot can be stale by the time it is read.

### Fixed — a resume callback no longer carries a database session to the scheduler thread (`FR-15`)

- Two wait registrations passed an inline closure that captured request-bound state:
  `runner_steps.py` registered `lambda: self.resume(run_id)`, holding the flow runner and its
  session, and `execution_pipeline/waits.py` registered a closure over the **request-scoped**
  session directly. Both now build the callback from identifiers and open their own session.
- **`AGENT_WORKING_RULES` §5** — never share a SQLAlchemy session across threads or requests —
  and these did both: the callback is handed to the scheduler and fires later, on a scheduler
  thread, after the request that owned the session has returned.
- *Why it had not bitten:* a closed SQLAlchemy session is not a dead one — it transparently
  checks out a new connection on next use — so the violation was latent rather than visible.
  That is the kind that stops being latent under concurrency, and the `FR-15 (a)` flip made
  scheduler resumes concurrent.
- **Every wait registration in the runtime is now reconstruction-primary**, so the live path and
  the restart-rehydration sweep build the *same* callback for a run rather than two different
  ones. A new guard walks the AST of `AINDY/` and fails if any `resume_callback=` argument is an
  inline lambda.

### Fixed — a queued resume was discarded before it could be rebuilt (`FR-15`, stage 2 follow-up)

- The worker's resume branch sat **below** its JobLog claim guard. That guard returns "not
  claimed" when a job row is *missing*, and a resume has no JobLog by construction — so every
  resume was reported missing, **acknowledged**, and recorded as successfully completed
  without ever running. This is the same silent loss stage 2 was written to remove, arriving
  through a different door, and it was live for exactly one release-less window.
- The branch now runs before that guard. A resume is not left unclaimed by the move: it is
  claimed by the rebuilt callback's own atomic `UPDATE … WHERE status='waiting'` on the run
  row, which is the correct guard for one. The JobLog claim protects a different thing.
- **No operator impact.** `AINDY_ASYNC_SCHEDULER_DISPATCH` still refused
  `EXECUTION_MODE=distributed` while this defect existed, so nothing enqueued a resume in the
  interim and no deployment was ever exposed to it.
- *Why the existing tests missed it:* they called the resume helper directly, which starts
  past the line that was eating the message. The new test drives `process_one_job` — the real
  per-message entry point — with `_try_claim_job` left unstubbed, since stubbing it would
  remove the very guard that was swallowing the work.

### Added — a resume can be rebuilt from its run id, not only carried as a closure (`FR-15`)

- New `AINDY/core/resume_reconstruction.py`: `build_resume_callback(run_id=…, eu_type=…, db=…)`
  returns the zero-argument call that resumes a run, or `None` when the run cannot be resumed
  from its identifier. `require_resume_callback(…)` is the raising variant, for a caller that
  has already discarded the live callback and cannot do anything sensible with `None`.
- **No schema change and no behaviour change in this entry.** Nothing routes through it yet;
  this is the primitive the distributed half of `FR-15` needs, landed on its own so it can be
  reviewed and reverted independently of the transport work that will use it.
- *Why this is smaller than it sounds:* the durable representation was never missing. The
  rehydration sweeps rebuild exactly this on every boot, because a restart destroys the live
  closure. This gives that an entry point for **one** run instead of only a whole sweep.
- `build_flow_resume_callback` is now module-level in `flow_run_rehydration.py` rather than
  nested inside the sweep, so the sweep and a by-id rebuild are one implementation. It mirrors
  `_build_agent_resume_callback`, which already had this shape and three callers — the agent
  half of the runtime was already reconstruction-primary and the flow half was not.

### Fixed — a flow resume in a worker process would have been acknowledged and lost (`FR-15`)

- **The worker never populated `FLOW_REGISTRY`.** `load_plugins()` only *collects* flow
  registrations; `register_flows()` invokes them, and only the invoke fills the registry. The
  API does both at startup; the worker entrypoint did only the first. Harmless while a worker
  ran jobs, and not harmless now that it also rebuilds flow resumes. The worker now registers
  flows.
- **And the rebuild now refuses a flow this process does not hold**, rather than returning a
  callable that does nothing. The built callback checks the registry itself and, finding
  nothing, logs a warning and returns *normally* — correct for the restart sweep, where a flow
  that is not ours is legitimately skipped, and catastrophic for a caller that has already
  given up the closure: it sees a clean return, acknowledges the message, and reports the
  resume completed while the run stays `waiting` forever.
- The refusal surfaces as a dead-lettered message instead. **Both fixes are needed** — the
  first makes resumes work, the second makes their failure visible if a deployment ever gets
  the first wrong again.
- Found while preparing to lift the distributed refusal, which is **not** taken in this entry.
  It would have been the wrong call: with an empty registry, flipping would have stranded every
  flow resume in production, silently, which is worse than the starvation it fixes.


## 2.7.0 — 2026-09-02

### Security — a second `nltk` advisory, accepted as not reachable (`PYSEC-2026-3740`)

- `CVE-2026-81726` / `GHSA-8mgp-746c-j5xp` was published against `nltk` 3.10.3 — the version this
  release bumps *to*, hours after the bump — and **has no fix released**. It is carried as a
  documented `--ignore-vuln` exemption alongside the four already there.
- **Not reachable, verified rather than assumed.** `import nltk` has zero hits across `AINDY/`,
  `tests/` and `scripts/`; nltk arrives solely as a transitive dependency of `textstat`; and
  `TransitionParser`, the named affected component, has zero references anywhere in `textstat`.
  Nothing here supplies a model path at all, let alone a caller-controlled one.
- **Do not resolve this by reverting the pin.** 3.10.3 remains strictly better than 3.10.0: the
  advisory it clears had a fix, and this one does not.
- While confirming that, an *existing* exemption's stated reason turned out to be imprecise and is
  corrected in place. `PYSEC-2026-597` was accepted on the grounds that *"this codebase never
  calls `nltk.data.load()/find()`"* — true of `AINDY/`, false of the dependency that pulls nltk
  in, since `textstat` calls `nltk.data.find("corpora/cmudict")`. The acceptance still holds, and
  for a better reason: that argument is a hardcoded literal, so no attacker-controlled resource
  name reaches `url2pathname()`. The accepted-on date is unchanged.

### Changed — the scheduler no longer runs drained work on its own heartbeat (`FR-15` (a), thread mode)

- **`AINDY_ASYNC_SCHEDULER_DISPATCH` now defaults to `true`.** A queued item is handed to the
  thread pool instead of being executed inside the 1-second scheduler tick, so one slow flow no
  longer blocks every other queued item — or wait expiry, or stale-wait cleanup, which share that
  tick. Set `AINDY_ASYNC_SCHEDULER_DISPATCH=0` to restore the previous behaviour.
- *Evidence:* `tests/integration/test_soak_scheduler_dispatch.py` on live PostgreSQL — the drainer
  is released while dispatched work is still running, nothing is lost or duplicated, and
  concurrent resumes each obtain their own database session.
- **★ This reaches thread-mode deployments only, and that is the honest scope rather than a
  caveat.** The setting has no effect under `EXECUTION_MODE=distributed`, which
  `docker-compose.prod.yml` sets, because the distributed transport cannot carry the scheduler's
  resume callback. **If you run the production overlay, nothing about your dispatch behaviour
  changes and the serialisation described in `FR-15` is still present.** Fixing it there requires
  reconstructing the resume from `run_id` rather than carrying a closure — a build, still open.
- `aindy_execution_dispatch_total{mode="async"}` is how you confirm which behaviour a deployment
  actually has; reading the environment variable cannot tell you, since distributed mode overrides it.

### Changed — `nodus-lang` 5.1.0 → 5.9.0 (all three pin sites)

Eight releases. Read this before upgrading a deployment that runs guest Nodus code: three of the
fixes in the gap are **security** fixes, and none of them was obvious from the version distance.

- **A capability policy could be bypassed by spelling a call differently** (upstream #616).
  `agent_call` is governed by the `agent.call` capability; `agent_call_async` carried no
  capability at all, so a `DenyList("agent.call")` refused one spelling and permitted the other on
  the same agent under the same policy. Seven builtins could also be shadowed by a host
  `register_function` — including `chr` — because the "cannot override a builtin" guard read a
  hand-maintained name set that had drifted from the VM's actual dispatch table by seven entries.
- **A relocated workflow store fell outside the guest filesystem floor.** `DEFAULT_FLOOR` decided
  what counted as the runtime's own state by matching a literal `.nodus` path segment, so the
  *supported* way to move the store also moved it out of the jail — a guest write of
  `../relocated/pwned.txt` landed in the live run store while the same write to the default
  location was denied.
- **A graph response could name another request's graph** (upstream #584) — id, status and full
  task map including step return values. A cross-request leak on any server handling more than one
  caller, not merely a wrong label.
- **The bytecode cache could run a stale program.** The cache key was `sha256(abspath + mtime_ns)`,
  so any edit landing inside the platform's mtime resolution was invisible and the previous program
  ran. Entries now carry a hash of the source bytes.
- Plus closure-across-module fixes (#691, #696) that made a module-exported factory function or a
  callback passed into a step body execute against the wrong chunk — with five different symptoms
  depending on what happened to sit at that address, including silently running nothing.

**No runtime code change was needed.** Verified rather than assumed: all eight host functions this
runtime registers are still accepted (the tightened builtin-shadowing guard refuses none of them),
`NodusRuntime.__init__` still takes no `**kwargs` so a renamed confinement flag would raise rather
than silently unconfine a guest, every confinement argument it is given still exists, and the
`[mcp]` extra still resolves (`nodus-mcp` 0.1.3 requires `nodus-lang>=4.0.0` unbounded).

One upstream change is a **breaking** change that does not affect this repo: a named import of a
builtin name (`import { sleep } from "./mod.nd"`) is now refused rather than silently ignored. No
`.nd` source here uses that form.

### Changed — bump `nltk` 3.10.0 → 3.10.3 (PYSEC-2026-3726, #542)

- `nltk` is pinned to `3.10.3` at both pin sites (`pyproject.toml`, `AINDY/requirements.txt`).
  Versions before 3.10.2 carry a symlink-based arbitrary file read in
  `IPIPANCorpusReader.{channels,domains,categories,fileids}()` — those methods bypass
  `nltk.pathsec` validation entirely, so a symlink planted in the corpus root reads any file the
  process can reach (CVE-2026-62383 / GHSA-3hhw-38pf-pxj6).
- **No operator action.** Nothing in `AINDY/` imports `nltk`; it is pinned directly only to
  control the version `textstat` resolves to, and no code path in this runtime reaches the
  affected reader. A plain upgrade picks the fixed version up.
- Unlike the four nltk findings already carried as `--ignore-vuln` exemptions in
  `security-audit.yml`, this one has a fix released, so it is a bump rather than a fifth
  exemption. `3.10.3` rather than the `3.10.2` named in the advisory: same patch series,
  `textstat` requires `nltk` unbounded, and taking the tip avoids an immediate follow-up bump.
- Worth recording for the next time `pip-audit (OSV)` goes red with no diff to explain it: this
  advisory turned a required check red on an **unchanged `main`** (`a2fe25c` passed on 08-24,
  failed on 08-31), which blocked four unrelated Dependabot PRs and left a stale green on seven
  others. A dependency check reports on the state of the world, not the state of the branch.

### Changed — `pip-audit (OSV)` now runs on pushes to `main`, not only on PRs (#543)

- `security-audit.yml` gains `push: branches: [main]`. It previously ran on `pull_request` and a
  weekly `schedule` only, so the audit gated every PR *into* `main` and never gated `main` itself.
- **Why that mattered:** on 2026-08-31 `PYSEC-2026-3726` was published against a pinned `nltk` and
  turned the check red on an *unchanged* branch — `a2fe25c` passed it on 08-24 and failed it on
  08-31. It was noticed only because Dependabot PRs happened to be open and inherited the failure.
  With an empty queue, `main` would have sat red on a dependency CVE until the following Monday.
- **What a green check now means:** a passing `pip-audit` against `main` is a live statement about
  `main`, not a claim inherited from whichever PR last merged. Expect one extra job per merge.
- The trigger is deliberately **not** `paths:`-filtered — a filtered required check never reports
  on unrelated PRs and blocks them forever. `push` is scoped to `main`, so PR branches do not
  double-run.
- Also filed as variant 11 in the trusting-a-green-check catalogue in `CLAUDE.md`: the first entry
  where the check was *correct when it ran*. A dependency audit asks a question about the outside
  world, so its answer decays with no commit to mark the moment — and `gh pr checks` prints a
  duration but never a date, which makes a week-old pass indistinguishable from a fresh one.

### Changed — dependency pins refreshed

Every pin that moved this cycle had its release notes read, per the release checklist. The two
carrying security fixes have their own entries above (`nltk`, `nodus-lang`); these four are the
remainder, recorded so an operator upgrading can see the whole set rather than only the loud half.

- **`starlette` 1.3.1 → 1.6.0.** No breaking changes and no advisories. Two hardening fixes worth
  knowing if you serve files through the runtime: `FileResponse` now rejects inverted single-byte
  ranges and caps a request at 100 ranges. Also adds a `max_body_size` parameter — not adopted
  here, noted because it is the first request-size control the ASGI layer has offered us.
- **`setuptools` 83.0.0 → 84.0.0.** A major bump whose changes are confined to the distutils
  compiler surface — `Compiler.spawn` deprecated for `Compiler.call`, relocated compiler exception
  types, changed `runtime_library_dir_option` return shape. **This runtime builds a pure-Python
  wheel plus a Maturin-built Rust crate and touches none of it**; the constraint in
  `pyproject.toml` remains `>=83.0.0`, so nothing is forced on a consumer.
- **`pymongo` 4.16.0 → 4.17.0.** No breaking changes, no advisories. `bson.son.SON`'s `has_key`,
  `iterkeys` and `itervalues` are deprecated for removal in PyMongo 5.0.
- **`python-json-logger` 4.1.0 → 4.2.0.** No breaking changes, no advisories. Fixes a real
  side-effect bug: **logging a `dict` no longer mutates it** — `exc_info` and `stack_info` were
  previously added to the caller's dictionary. If you log a dict and then reuse it, it stops
  acquiring keys it never had.

### Fixed — distributed dispatch no longer silently discards work it cannot reconstruct

- `dispatch()` now raises `UndistributableWorkError` when work is routed to the distributed
  queue with no `log_id` in its context, instead of enqueueing a payload keyed on an id no
  worker can resolve. The refusal happens **before** anything is pushed.
- *Why this mattered:* `dispatch()` takes a callback. Under `EXECUTION_MODE=distributed` that
  callback is never carried — the runtime sends a job payload and the worker rebuilds the work
  by resolving `log_id` against `JobLog`. Without one, the old code manufactured an id
  (`... or eu_id or uuid4()`) precisely when there was none to use, and a worker treats an
  unresolvable job as **finished**: it logs `JobLog not found`, acknowledges the message rather
  than dead-lettering it, and reports success. The work vanished with no dead-letter entry, no
  retry, and no failed status — every observable signal said it completed.
- **No operator action, and nothing that works today is refused.** All three live job-submission
  paths pass `log_id`; that was the entire guarantee, and it was an accident rather than a check.
  The guard makes it a rule so the next caller to omit one gets an error at the call site instead
  of a silent permanent loss.
- Found while scoping `FR-15 (a)`, which would have been the first caller to hit it. Filed and
  fixed separately because it is a property of `dispatch()`, not of the scheduler.

### Added — the scheduler's async dispatch is its own switch, and it is observable (`FR-15` (a))

- **New: `AINDY_ASYNC_SCHEDULER_DISPATCH`** (default `false`) — may the scheduler hand a drained
  item to the thread pool instead of running it on the 1-second heartbeat tick? This is the half
  of `FR-15` that fixes the actual defect: `schedule()` is the only queue drainer and runs each
  item synchronously, so one slow flow starves every other queued item along with wait expiry and
  stale-wait cleanup.
- **`AINDY_ASYNC_HEAVY_EXECUTION` is now route-facing only.** It still gates `POST /agents` and
  the nodus execute route, both of which answer `202` queued instead of a result when it is on.
  It no longer influences scheduler dispatch. **Nothing changes for anyone by default** — both
  flags remain off, and with the new one off the scheduler path is byte-identical to before.
- *Why split rather than flip:* one variable meant two unrelated things, so turning it on to fix a
  scheduler defect would also have changed two HTTP response shapes without anyone asking for it.
  Same repair as `EVENTBUS-PUBLISH-LATCH-1` and FR-17's `AINDY_ASYNC_JOB_LOOP_CLOSURE`.
- **New metric `aindy_execution_dispatch_total{mode, eu_type}`** — whether an execution ran inline
  or went to the pool. Nothing observed that decision before; an operator could only read an env
  var, which cannot distinguish "the async path is on" from "it is on and nothing uses it".

### Fixed — the scheduler can no longer be pointed at a transport that would discard its work

- `AINDY_ASYNC_SCHEDULER_DISPATCH` **has no effect under `EXECUTION_MODE=distributed`**, and
  refuses it before even an explicit opt-in. Setting it on a production overlay is a documented
  no-op, not an error.
- *Why an operator should care:* in distributed mode the async path does not submit to a thread
  pool — it serialises a job payload and **drops the callback**. The scheduler's work *is* a
  callback, and there is no `JobLog` row for a worker to recover it from, so the worker would log
  `JobLog not found`, **acknowledge the message, and report success** while the resume never ran.
  The flow would sit in `waiting` forever with no dead-letter entry and no retry. That is worse
  than the starvation being fixed, which at least eventually runs. `docker-compose.prod.yml` sets
  `EXECUTION_MODE: distributed`, so this is the default production shape.

### Changed — what CI proves about dispatch

- `tests/unit/test_scheduler_async_dispatch_gate.py` (25 tests) pins the gate precedence, the
  distributed refusal, and — for the first time — `_decide_mode`'s eight type×priority
  combinations. That decision, which the whole `FR-15` diagnosis rests on, previously had no test.
- `tests/integration/test_soak_scheduler_dispatch.py` proves the drainer is released while
  dispatched work is still running, that no item is lost or duplicated, and that concurrent
  resumes each obtain their own database session on live PostgreSQL. Both suites are
  mutation-tested 5/5.


## 2.6.0 — 2026-08-22

**Six app-team feature requests (FR-17 through FR-22), two idempotency-gate corrections, and a `nodus-lang` bump. No schema change and no migration — verified against `v2.5.0..2.6.0`: nothing under `AINDY/db/models/`, `alembic/versions/` or `memory_persistence.py` moved, so this one really is a `pip install` upgrade.** The two entries below that need an operator decision rather than an install come first, as the protocol requires.

### Fixed — a liveness probe no longer persists a full health snapshot (FR-18, #517)

**Operators: read this before upgrading — the fix stops the growth, it does not reclaim what
was already written.**

Every successful `GET /health` wrote a `health.liveness.completed` SystemEvent whose payload was
the **entire health response**: 26 top-level keys, including `trusted_python_execution` (~52 kB
uncompressed), the deployment contract, the sandbox attestation and the full plugin inventory.
The write rate is set by a container healthcheck — **a timer, not traffic**. The published image
probes `/health` every 30s on its own (2,880 rows/day); a deployment whose compose adds its own
`/health` probe writes more. Measured on a real stack: **~98 MB/day, ~3 GB/month**, unbounded,
with no retention.

The app team found it when a `pg_dump` would not finish. On a dev stack with four accounts and
no real traffic: `system_events` at **3653 MB / 183,604 rows** against a 3795 MB database, of
which `health.liveness.completed` was **120,444 rows / 3317 MB — 99.6% of the database**.
`n_dead_tup` was 0, so this was not bloat and not a missing autovacuum; it was live, intended
data. `pg_dump --exclude-table-data=system_events` produced **17 MB**.

**What changed.** `/health` now records a **digest** — status, degraded domains, warnings, a
fingerprint of the posture blobs, and the byte size of the snapshot it did not store — and only
when something changed, on the first probe after boot, or once an hour. The full snapshot is
still available on demand from `GET /health/detail`. The route's own response is unchanged.

| | Before | Now |
|---|---|---|
| Payload per row | the whole ~28 kB health response | a few hundred bytes |
| Rows/day at the image's 30s probe | 2,880 | 24 + one per posture change |

Each row carries `changed_keys` — which posture keys moved — so a change is legible without
the snapshot. **Expect two or three rows immediately after a restart:** some posture providers
populate lazily, so a cold process registers real changes before it settles.

**Reclaiming the existing rows is an operator action.** Nothing prunes `system_events`, so an
upgraded deployment keeps whatever it already wrote:

```sql
DELETE FROM system_events
 WHERE type = 'health.liveness.completed'
   AND timestamp < now() - interval '7 days';
```

A plain `DELETE` leaves the TOAST pages allocated — follow with `VACUUM FULL system_events`
(takes an exclusive lock) or `pg_repack` to return the space to the filesystem.

**New environment variables**, all read per call, so none needs a restart:

- `AINDY_HEALTH_LIVENESS_EVENTS` (default `true`) — `0` makes a liveness probe a pure read.
- `AINDY_HEALTH_LIVENESS_EVENT_PAYLOAD` (default `digest`) — `full` restores the old payload.
- `AINDY_HEALTH_LIVENESS_EVENT_INTERVAL_SECONDS` (default `3600`) — heartbeat floor for an
  unchanged posture; `0` records changes only.

**New metric:** `aindy_health_liveness_events_total{outcome}` —
`persisted_boot|persisted_changed|persisted_interval|persisted_full|suppressed|disabled|failed`.
If `suppressed` stays flat while probes flow, change-detection is being defeated by a volatile
health field and the write rate is bounded only by the digest size — that is the tell.

**Consumers:** none. The event type had no reader in either repo before this change, which is
why the payload shape could move.

### Fixed — the idempotency gate had a second, uncounted path to `AT_LEAST_ONCE`

**Operators running `AINDY_SYSCALL_IDEMPOTENCY` (on by default since 2.5.0): the degradation
counter under-reported.** `aindy_effect_gate_outcomes_total{outcome="degraded"}` counted only one
of the two ways a call gets downgraded.

| Path | Meaning | Before | Now |
|---|---|---|---|
| `effect_ledger` — lost the insert race to a **live pending row** | contention; expected | `degraded` | `degraded` |
| `SyscallDispatcher` — the **gate machinery itself raised** | the gate is broken | **counted nothing** | `degraded_gate_error` |

Both drop the caller to `AT_LEAST_ONCE`, so a dashboard watching only `degraded` would have shown
a clean gate while calls were silently losing at-most-once. They stay separate labels because the
remediations differ: one says *you have contention*, the other says *investigate the gate*.

**Found in CI by the contention soak**, which asserts that a second handler run is never silent.
It failed with the handler having run twice while `degraded` stayed flat — the downgrade had come
through the dispatcher branch. The soak now asserts across **both** labels, because the property
that matters is *"a downgrade was never silent"*, not *"the contention path fired"*. Pinning it to
one label made a correct runtime look broken and would have let a real silent downgrade through
the other path.

If it ever fires again, the assertion message now says what to look for: **a third path to
`AT_LEAST_ONCE` that nothing counts.**

### Changed — `nodus-lang` 5.0.4 → 5.1.0 (#513)

`nodus-lang==5.1.0` across all three pin sites (`pyproject.toml`, `AINDY/requirements.txt`, and
the `Install MCP extra` CI step). `nodus-mcp` is unchanged at `>=0.1.3`, and it caps `nodus-lang`
only at `>=4.0.0` — unbounded above — so this is a one-repo bump, not a two-repo release train.

**The one behaviour change worth an operator's minute, and it is upstream's, not ours.** Before
5.1.0, `run_source(source, filename=...)` ran the **file** named by `filename` whenever such a
file existed — discarding the `source` the caller passed and returning `ok=True` with the other
program's output. Present since nodus v0.4.0 (upstream #521). `filename` is now purely a label; a
real path still resolves relative imports against its directory, and `run_file` is unchanged.

**This runtime was never exposed, and that is now asserted rather than read.** Every `filename`
reaching `run_source` is built by `NodusRuntimeAdapter.run_script` as `<nodus:eu:{id}>`, with
`nodus_worker` falling back to the same angle-bracket form; `<...>` names no file under any
working directory. Our own `run_file` reads the script itself and passes the *source* through the
same path. Two guards in `tests/unit/test_nodus_upgrade_contract.py` keep it that way — one pins
the upstream guarantee, one calls the adapter and fails if it ever passes a resolvable path.

*Worth recording because of the shape:* this is the same failure mode as `GUEST-CONFINE-1`'s
residual — behaviour depending on a process CWD the runtime never sets. There the worker inherited
the server's directory (`/home/aindy` in Docker, which holds `alembic/`). We escaped this one by a
formatting convention, not by a decision.

**New in the guest workflow DSL** (available to `.nd` scripts; the runtime does not consume it
yet): a step can carry a guard (`step ship after review when reached("approved")`) and declare
which dependency outcomes satisfy it (`with { on: ["failed"] }`); a `state` cell can declare how
concurrent writes merge and whether it is durable; every task now reports a terminal status
(`completed`, `failed`, `upstream_failed`, `skipped`, `omitted`, `cancelled`, `abandoned`) where
anything that never got a turn was previously just absent from the result; and a failed step
drains the run instead of tearing the scheduler down, so a timed-out step still gets its `finally`
blocks and its siblings finish.

Those first two are worked references for open runtime entries — declared per-cell merge policy is
what `FLOW-PARALLEL-1` says any fan-out fix must have (the flow layer is `state.update(patch)`,
last-write-wins, today), and the status vocabulary is `EFFECT-PARTIAL-1`'s three-outcome problem
solved one layer down. Neither entry changes here; they now have an implementation to point at.

### Fixed — `nodus_worker_pool` module docstring contradicted its own function (#513)

The module docstring still described `AINDY_NODUS_WARM_POOL` as *"Opt-in (default off)"* and
credited that default with bounding the `nodus-lang <= 5.0.2` shared-guest-memory exposure, while
`warm_pool_enabled()` ~200 lines below has said **default ON** since 2026-08-19. One file, two
answers — the `ISOLATION-DOC-STATUS-1` shape.

Not cosmetic: that docstring's standing rule is *"before enabling the pool after any dependency
bump, re-run the guest-memory isolation guard."* With the pool already enabled, re-running it is a
precondition of **every** dependency bump, not of a flag flip that has already happened. It was
re-run for this bump.

### Fixed — the effect gate had a **third** silent path to `AT_LEAST_ONCE` (#516)

**Operators running `AINDY_SYSCALL_IDEMPOTENCY` (on by default since 2.5.0): duplicate handler
runs were under-reported again, and this time by the most common route, not the rarest.**

`resolve_effect_record` opens with a `SELECT`. A caller that finds an existing row gets there by
one of two routes, and which one is decided purely by whether its `SELECT` lands before or after
the winner's `COMMIT`:

| Route | What the caller sees | Before | Now |
|---|---|---|---|
| Lost the `INSERT` race | `IntegrityError` → re-query → live `pending` | `degraded` | `degraded` |
| **Read the committed row** | the opening `SELECT` already returned `pending` | **counted nothing** | `degraded` |
| **Read a `failed` row** | the opening `SELECT` returned `failed` | **counted nothing, and did not reclaim** | `reclaimed` |

Both of the bottom two run the handler a second time. Neither moved
`aindy_effect_gate_outcomes_total`, which is the only signal an operator has that `EXACTLY_ONCE`
did not hold.

**This is the larger half of the duplicates, not an edge case.** Under contention most losing
callers do not race the insert at all — they arrive slightly later and read the committed
`pending` row. So the counter was reporting the *rarer* route and silently dropping the common
one.

**Also fixed, on the same path:** reading a `failed` row skipped the reclaim, so the row kept the
previous attempt's attribution and `created_at` while a new attempt ran against it. That left its
staleness clock running from the *first* attempt, and left the slot marked `failed` during
re-execution — so a third caller arriving in that window also fell through uncounted. It is now
reclaimed exactly as the race path already did: `pending`, clock reset, re-attributed.

**Root cause worth recording: the decision existed in only one of the two places that reach it.**
It was written for the `IntegrityError` branch and never mirrored for the direct read, which then
fell through to a bare `return False, None`. It is now one `_resolve_existing_row` helper called
from both, so the two cannot diverge again.

**How it was found, and why it took three rounds.**
`test_the_gate_degrades_to_at_least_once_under_contention` fired the exact message it was written
to carry after the *second* fix (#511): *"look for a THIRD path to `AT_LEAST_ONCE` that nothing
counts."* It fired on a docs-only PR.

★ **The soak could only ever catch this by luck, and that is the more transferable lesson.** Its
degradation assertion is guarded by `if len(runs) > 1`, so a run where the threads happen not to
collide skips the assertion and reports green — `trusting-a-green-check` **variant 9**, *green
because there was nothing to catch*. A sibling PR containing the same commit passed the same job
for exactly that reason, which is why "re-run it until it goes green" would have laundered the
finding rather than fixed it.

The regression guard is therefore **deterministic and sequential**, in
`tests/integration/test_effect_ledger_gate_accounting.py` — no concurrency is needed to
demonstrate any of this, which is itself the point. Mutation-tested: reverting the fix fails the
two bug tests and correctly leaves the liveness control and the replay test passing.

### Fixed — async jobs now record that they started and finished (FR-17, #518)

`emit_system_event` refuses any `execution.*` event emitted with neither an execution pipeline
nor the async-execution context active. Two async-job sites tripped that guard, and because the
emitter catches and logs, the rows simply never existed:

- **Submission.** `submit_async_job` emits the job's root `execution.started`. Submissions that
  come from a route have a pipeline and were fine; submissions from a scheduler tick, the
  event-bus subscriber thread or an app `bootstrap.py` have none, and were dropped with
  `WARNING [AsyncJob] … ExecutionContract violation`. Reported by the app team on a live stack.
- **The worker thread.** `_execute_job_inline` activated that context only when
  `AINDY_ASYNC_JOB_LOOP_CLOSURE` was set — **off by default** — so with the default settings
  *every* async job's `execution.completed` / `execution.failed` was discarded. Async traces
  started and never ended.

Both now declare the async-execution boundary, via a new `async_execution_scope()` context
manager. The events were not renamed to a non-`execution.*` type the way `scheduler.queued` was:
`_ensure_root_execution_event_id` and `_has_existing_execution_started` locate an async job's
trace root by `type == execution.started`, so a rename would trade a missing row for a broken
trace root.

**Changed meaning of `AINDY_ASYNC_JOB_LOOP_CLOSURE`.** It no longer decides whether an async
job's execution events are recorded — only whether each job emits a `SCORE_COMPUTED` record and
joins the Infinity loop, which is what its name says. One flag was carrying both an operator
preference and a runtime latch; that is the shape `EVENTBUS-PUBLISH-LATCH-1` was split to avoid.

**What operators will see:** more rows in `system_events` for async jobs — one `execution.started`
per submission that previously produced none, and a terminal `execution.*` per job where the
default previously produced none. Memory capture follows persistence exactly as it already did
for route-driven submissions; `RUNTIME_INTERNAL_TASK_NAMES` still refuses to capture the
runtime's own maintenance jobs, so the RT-MEMTXN-LEAK-1 cycle stays cut.

### Fixed — a route's deliberate 4xx is no longer replaced by a 500 (FR-20, #520)

A route registered under the execution contract that raised `HTTPException` **before** entering
the pipeline had its status discarded: the guard converted every endpoint exception into a
`RouteExecutionViolation`, which surfaces as a 500. A stale link that should 404 returned 500, so
the user-visible symptom of an app contract slip was a wrong status code rather than a recorded
violation — and a client cannot tell "rejected" from "the server broke" by a 500.

The runtime already disagreed with itself here: an `HTTPException` raised by a **dependency**
passed through with its status (401 stayed 401), while the same exception from the endpoint body
became a 500. The two now agree.

**The violation is still recorded — it just stopped being recorded in the status code.** That was
the part worth getting right: before this, the 500 was the *only* evidence a violation occurred,
so preserving the status without somewhere else to put it would have traded a wrong status for a
silent one. New metric:

```
aindy_route_contract_violations_total{route, outcome}
  outcome=status_preserved   # a deliberate HTTPException, now passed through intact
  outcome=converted_500      # anything else — still a RouteExecutionViolation
```

plus an ERROR log naming the route and the outcome. Only a deliberate `HTTPException` is
preserved; an unexpected exception from a managed route is still a violation and still a 500.

Both halves of the path had to change together — the route guard and the contract middleware —
because the middleware re-raises independently. Reverting either one alone puts the 500 back,
which is now pinned by a test.

### Added — responses now say whether their body is the execution envelope (FR-19, #521)

Routes that pass through `ExecutionPipeline` return `{status, data, trace_id, duration_ms}`;
every other route returns a bare body. Both share the same URL space and **nothing on the wire
told them apart**, so every consumer had to carry per-route knowledge of whether that route
happened to enter a pipeline — knowledge obtainable only by trying it.

The app team reports this as the dominant defect class of their entire live-verification phase:
five defects on five surfaces, ~40 `safeMap prevented crash` lines inside `@aindy/ui-kit`, fixed
eleven times in client code. The failure signature is why it cost so much — an envelope where a
list was expected has no `.length`, so the empty-state branch does not fire either and the
surface renders **blank, with no error at all**.

Enveloped responses now carry:

```
X-AINDY-Envelope: v1
```

**Client rule:** unwrap `data` when the header is present, use the body as-is when it is not —
one helper instead of one decision per module. The header is deliberately **absent** on error
responses, handler-built `Response` objects, and routes with a registered response adapter,
because those bodies are not the envelope; absence means "not enveloped", never "unknown".

`X-Trace-ID` cannot serve this purpose — middleware sets it on every response.

**Also fixed, and it would have made the above useless: none of the runtime's response headers
were readable by a browser client on another origin.** `allow_headers` governs the *request*
direction, and a browser exposes only the CORS safelist unless the server names the rest. The
CORS middleware now sets `expose_headers` for `X-AINDY-Envelope`, `X-Trace-ID`, `X-Request-ID`,
`X-EU-ID`, `X-API-Version` and `X-Version-Warning`. `X-Trace-ID` has been documented as a
debugging aid all along while being unreadable from the browser doing the debugging.

Additive: no body shape changes, no existing consumer breaks. Contract documented in
`SDK_CONTRACT.md` and `UI_CONTRACT.md`.

**Not closed by this:** making every `/apps/*` route enter the pipeline is app-side work, and it
is their preferred end state. This settles the half only the runtime can — that a client can find
out which shape it received.

### Added — Webhooks and Dead-Letter Queue panels in the operator console (FR-21, #522)

The runtime serves an operator SPA at `/platform/`. The app team independently grew a second
one beside it and offered it back rather than keep maintaining two — this adopts the part that
belongs here.

**The gap was two panels, not five.** They named five as "clearly runtime"; the console already
shipped four of them (flow engine, agent registry, admin users, executions). The two it did not
expose were **webhooks** and the **dead-letter queue** — and their check of our served bundle
found zero occurrences of `webhook`, `dlq`, `dead-letter` or `drain`, so these were capabilities
with no operator surface rather than duplicated implementations.

Both drive runtime-owned routes:

| Panel | Routes | Actions |
|---|---|---|
| Webhooks (`/platform/webhooks` in the SPA) | `GET/POST /platform/webhooks`, `DELETE /platform/webhooks/{id}` | list, create, delete |
| Dead-Letter Queue (`/platform/dead-letters`) | `GET /platform/queue/health`, `GET /platform/queue/dead-letters`, `POST …/drain`, `POST …/{job_id}/replay`, `DELETE …/{job_id}` | inspect, replay, delete, drain |

Every destructive action is confirm-gated in place, and both panels are admin-gated client-side
to match the server-side scope (`webhook.manage` / `platform.admin`).

**Note the DLQ ambiguity, because two runtime records share the name:** this panel is the *async
job queue's* dead-letter queue, whose jobs can be replayed because their payload was preserved.
`GET /platform/observability/dead-letter` is a different record — dead-lettered **flow runs** —
and is not what this panel shows.

The SPA's paths for these routes live in `platform/src/api/_routes.js` as `RUNTIME_ROUTES`
rather than in `@aindy/ui-kit`'s `ROUTES`, so a panel does not wait on a ui-kit release. Fold
them in on the next one. `UI_CONTRACT.md` lists them as canonical either way.

**Operators: a UI change reaches no container until a release is cut and the Dockerfile pin is
bumped** — the SPA ships as package data inside the wheel. A running container shows the last
*released* console.

### Added — the runtime publishes its HTTP route inventory, and CI keeps it current (FR-22, #524)

`AINDY/route_inventory.json` lists every `(method, path)` the runtime serves in the
`runtime-only` boot profile, with OpenAPI tags. It ships inside the wheel, so a consumer reads
the surface for the version they installed without booting anything:

```python
import json
from importlib.resources import files

inventory = json.loads(files("AINDY").joinpath("route_inventory.json").read_text())
```

**Why this exists.** The app team's API reference documents ~51 runtime-owned routes, and their
guard is scoped to `/apps/*` — so the runtime half of their file was a curated inventory nothing
checked, accurate when written and free to drift afterwards. They deliberately did not extend
their guard over our routes: an app-side mechanism policing a runtime-owned surface makes the
app responsible for something it does not own. So the runtime guards its own.

`scripts/check_route_inventory.py` regenerates the file; `--check` fails when it is stale, and
`tests/unit/test_route_inventory.py` runs that comparison in `Runtime Contracts` — in **both**
directions, because a route silently leaving the published surface matters more to a pinned
consumer than one appearing.

**★ Correction worth acting on if you consume our routes: `/apps/*` is not an app-ownership
boundary.** 35 routes under that prefix — coordination, memory, agent — are served by the
runtime with no plugins loaded. A guard treating `/apps/*` as "the app's surface" is wrong about
a third of it. Subtracting this inventory from a booted app's surface gives the genuinely
app-owned set without curating one by hand.

Two things absence means precisely: the legacy alias surface
(`AINDY_ENABLE_LEGACY_SURFACE=true`) is excluded — the inventory publishes supported routes, not
compatibility shims; and there is no version field, because the file is committed and a stamped
version would make every release bump edit it. **A removal from this file is a breaking change
for anyone pinned to it.**


## 2.5.0 — 2026-08-20

**★ Read this before upgrading. Two things need an operator decision, not just a `pip install`.**

**1. This release changes the runtime-owned schema.** `execution_units` gains three additive
nullable columns (Alembic **`0017`**, schema contract **`2026-08-19`**). Per `FR-14`, a bare
`aindy-runtime bootstrap-schema` now exits **3** — and under `set -e` with
`restart: unless-stopped` that is a **crash loop, not a warning**. Existing deployments must run
`bootstrap-schema --reconcile`, or branch on exit code 3. A fresh database needs nothing.

**2. Three execution defaults moved from off to on.** Each has an off switch, and each is a
behaviour change on upgrade:

| Flag | Now | Off switch | What changes |
|---|---|---|---|
| `AINDY_CHILD_CONTEXT_CLAMP` | **on** | `=0` | a nested syscall context can no longer widen its capability grant |
| `AINDY_SYSCALL_IDEMPOTENCY` | **on** | `=0` | 8 `EXACTLY_ONCE` syscalls dedup within a run |
| `AINDY_NODUS_WARM_POOL` | **on** | `=0` | Nodus executions reuse warm workers instead of a fresh subprocess each time |

Every widening has been logged at WARNING since 2026-08-16 — `grep` your logs for
`child_context WIDENED authority` before upgrading to see whether the clamp will affect you.

**What this release is.** Two isolation programs reached working state. `EXEC-ENV-BIND-1` gave an
execution unit a way to *declare* the environment it needs and the Nodus guest a way to *ask* for
one; `TOOL-SEAM-ISOLATION-1` closed all four of its steps, so a tool that declares an isolation
class now runs **out of process**. Alongside them, the apparatus that had been missing all along:
a concurrency + metric-readback harness, which is what finally let three long-deferred flags be
flipped on evidence rather than argument.

**No dependency pins moved this release.** No route began enforcing a new scope, so no caller
loses access.

### Changed — a nested syscall context can no longer widen its capability grant (AUTHORITY-VALUE-1)

**Operators: this is a security default moving to ON.** `AINDY_CHILD_CONTEXT_CLAMP` now defaults
**true**. `child_context()` narrows the parent's capability grant and never widens it; a widening
request is dropped and logged at WARNING. Set `AINDY_CHILD_CONTEXT_CLAMP=0` to restore the
previous behaviour, in which the widening was granted and only warned about.

**What this changes for you.** If any of your syscall handlers dispatch a nested syscall using
`child_context(context, capabilities=[...])` with a capability the *parent* context does not
hold, that nested dispatch will now be denied — an error envelope, not an exception. Every such
widening has been logged at WARNING since 2026-08-16, so `grep` your logs for
`child_context WIDENED authority` to see whether you have any before upgrading.

#### Why the default moved, and why the previous reasoning was wrong in its conclusion only

The flag shipped opt-in on one claim: clamping intersects `aindy-apps-monolith`'s
`_dispatch_owner_syscall` pattern to the **empty set**, and therefore "denies a call that works
today." **The mechanic is real and is still pinned by test.** What was never measured is what the
empty set costs.

Measured against the monolith:

| | |
|---|---|
| Functions that widen via `_dispatch_owner_syscall` | **19** |
| Registered — reachable by the dispatcher | **1** |
| Unregistered — dead code a clamp cannot break | **18** |

The one live caller widens for an **optional** cached-suggestions lookup, wrapped in
`try/except` with a full recomputation beneath it. Denied, it logs a warning and recomputes.

**Count: 1 degradation, 0 outages.** This repository's own rule is to tighten a boundary on a
count rather than an argument, and the count supports the flip.

#### The transferable part

An **executable fact** — the intersection is empty — had an **inference** layered on it — therefore
an outage — and the inference was never re-measured for three months while the fact was cited as
though it carried the conclusion. The test keeps the fact and now explicitly refuses the
inference.

Three tests added, including the one the original reasoning never checked: a starved context makes
`dispatch` return an **error envelope** rather than raising, which is the entire reason a caller's
`try/except` degrades instead of failing.

### Added — `ExecutionEnvironmentSpec`: an execution unit can declare the environment it needs (EXEC-ENV-BIND-1, phase 1)

**★ Operators: this release changes the runtime-owned schema, and that has a deployment
consequence you must handle before upgrading.**

`execution_units` gains three additive, nullable columns (`env_spec`, `env_applied`,
`env_evidence_class`; Alembic **`0017`**, schema contract **`2026-08-19`**). Per `FR-14`, an
additive runtime column makes a bare `aindy-runtime bootstrap-schema` exit **3**
(additive-reconcile-required) — and under `set -e` with `restart: unless-stopped` that is a
**crash loop**, not a warning.

**Existing deployments must run `aindy-runtime bootstrap-schema --reconcile`, or branch on exit
code 3.** A fresh database needs nothing; `create_all` produces the columns. This is the first
release since the exit-code work landed where the condition actually fires, so it is also the
first time `Upgrade Path Guard`'s main job is doing real work rather than passing trivially.

#### What it is

The runtime owned a provider abstraction — `SandboxRunner`, three implementations, a
certification ladder — and no vocabulary in which an execution unit could *request* anything from
it. `ExecutionUnit` stored `wall_time_ms` / `memory_bytes` / `syscall_count`, but those are
**measured actuals**. Nothing recorded what an execution was supposed to be allowed to do, so
*"was this the containment you asked for?"* had no answer for any individual run.

`ExecutionEnvironmentSpec` (`AINDY/core/execution_environment.py`) is the request record. Three
orthogonal axes rather than a trust level or a bag of booleans:

| Axis | Fields |
|---|---|
| **visibility** — what it may see | `filesystem {mode, roots}`, `env {mode, allow}` |
| **authority** — what it may do | `network {mode, egress_scope}`, `processes {subprocess}` |
| **resources** — how much it may use | `wall_time_ms`, `memory_bytes`, `syscalls` |
| | `min_assurance`: `insecure-dev` \| `container-grade-sandbox` \| `strong-sandbox-tier` |

Pass `env_spec=` to `require_execution_unit`. The spec is clamped to the host floor, the host's
assurance class is resolved, and the unit is **refused** if the host cannot meet the declared
minimum — raising `ExecutionEnvironmentUnsatisfiable` *and* writing a terminal `refused`
ExecutionUnit row.

#### What it does NOT do

**It confines nothing.** Phase 1 is declare / refuse / record; each seam applies its own
environment in a later phase. **A populated `env_applied` is not evidence that an execution was
confined — `env_evidence_class` is the field that says whether it was**, and on the default dev
runner it reads `insecure-dev/no-isolation-guarantee`.

Nothing changes for existing callers. `env_spec` defaults to `None`, every pre-existing row is
`NULL`, and `NULL` is defined to behave exactly as before these columns existed.

#### Two properties worth knowing

- **A spec may only ever narrow.** The effective spec is the intersection of the declared spec
  and a host floor; a caller may ask for *more* confinement and never for less, because a
  caller-supplied value is attacker-influenced in exactly the way `AUTHORITY-VALUE-1` describes.
  Every widening attempt is logged at WARNING so the exposure is countable. **Unlike that entry's
  clamp this one is not behind a flag** — no caller supplies a spec today, so there is no
  compatibility argument for shipping a security default off.
- **Refusal deliberately breaks the non-fatal contract, and only here.**
  `require_execution_unit` returns `None` on failure and its callers are documented not to block
  on that, so `ExecutionEnvironmentError` gets an explicit re-raise guard placed *before* the
  broad handler — the same shape `SyscallContractViolation` needed in `SyscallDispatcher`. A
  refusal swallowed by a broad handler is worse than no refusal, because the row says `refused`
  while the work ran.

Design and phasing: `docs/runtime/EXECUTION_ENVIRONMENT_SPEC_DESIGN.md`. 32 tests across two
suites, mutation-tested **7/7** including a liveness control that fires if refusal is disabled
entirely.

### Changed — two execution defaults are now ON: the idempotency gate and the warm Nodus worker pool

**Operators: both change runtime behaviour on upgrade. Each has a documented off switch.**

| Flag | Was | Now | Off switch |
|---|---|---|---|
| `AINDY_SYSCALL_IDEMPOTENCY` | off | **on** | `AINDY_SYSCALL_IDEMPOTENCY=0` |
| `AINDY_NODUS_WARM_POOL` | off | **on** | `AINDY_NODUS_WARM_POOL=0` |

Both accept `0`, `false`, `no`, `off` (case-insensitive), each pinned by a parametrised test —
a security or execution default that cannot be turned off is a different kind of problem.

---

#### `AINDY_SYSCALL_IDEMPOTENCY` — what it does, and precisely what it does not guarantee

The gate dedups an `EXACTLY_ONCE` syscall on `(action_type, input, scope)` where the scope is the
**execution unit id**. So a retry *within one run* replays the cached result instead of
re-executing, and **two legitimate calls in different runs are untouched.** That scoping is what
makes this safe to default on.

Eight syscalls declare `EXACTLY_ONCE` and are affected: `memory.write`, `memory.link`,
`event.emit`, `flow.run`, `flow.execute_intent`, `nodus.execute`, `job.submit`, `agent.undo`.

**★ It is NOT exactly-once under contention.** When the gate loses the insert race against a live
pending row it degrades to `AT_LEAST_ONCE` for that call and logs a warning — strict at-most-once
needs advisory locking. Measured: **8 concurrent identical calls ran the handler twice.** Watch
`aindy_effect_gate_outcomes_total{outcome="degraded"}`; a deployment where that is a meaningful
fraction of `reserved` has a weaker guarantee than the name suggests.

**★ This does not close `IDEM-12`.** `undo_run_effects` selects effects by `status == "success"`
and never consults `effect_reversals`, so a deliberate second `sys.v1.agent.undo` still
re-invokes every compensator. The gate is defence-in-depth, not the fix — and making reversal
correctness depend on an env var is the shape `IDEM-10` already paid for.

#### `AINDY_NODUS_WARM_POOL` — soaked before flipping

Reuses a bounded pool of warm worker subprocesses so plugin cold-start is paid once rather than
per execution. **Any warm-path failure falls back to a fresh subprocess**, so enabling it cannot
make execution worse than the path it replaces — asserted at the adapter, where that claim lives.

**The prior evidence was not what it looked like.** CI had set this flag for months, but the
integration suite is *sequential*: it showed the pool serves requests, not that it serves
*concurrent* ones correctly. Every pool test ran against **fake** processes, and end-to-end was
deferred to "app-side PG-tier integration" — a consumer that does not exercise it.

`tests/unit/test_soak_warm_pool_contention.py` closes that with six concurrent callers against a
pool of two **real** worker subprocesses, mutation-tested 4/4.

#### ★ What flipping found

**The warm path had never been asserted to carry DUR-2b's durable-effects signal.** That signal
must survive the process boundary because a ContextVar cannot cross it — and the warm pool is now
the *default* path. A warm path that dropped it would have silently disabled at-most-once for
every continued run while every existing DUR-2b test stayed green. It does carry it; there is now
a test saying so.

**Eight existing tests asserted on the fresh-subprocess payload and went red on the flip,
correctly** — with the warm pool on, `subprocess.run` is never called and their capture reads an
empty dict. Each now pins `AINDY_NODUS_WARM_POOL=0` explicitly, because each is about that path
specifically; the payload itself is built once and shared by both paths.

That is the expected shape of a default flip: the tests that silently depended on the old default
announce themselves. Worth noting **CI found them and repeated local sweeps did not** — the local
runs kept stopping partway and never reached those files alphabetically, so "zero failures so far"
was measuring how far the run got, not whether the suite passed.

### Changed — the Nodus guest VM now asks for its environment instead of being hardcoded (EXEC-ENV-BIND-1 phase 2)

Phase 1 gave an execution unit a way to *declare* an environment. Phase 2 is the first place a
declared spec actually changes how something runs.

**The residual this closes was a wrong comment, not a missing line.** `nodus_worker.py` said
*"the VM already confines filesystem access: `allowed_paths` defaults to the cwd"*. True of
nodus — and false here, because **nothing sets the worker's cwd**. Neither
`nodus_worker_pool.WarmNodusWorker` nor `nodus_runtime_adapter`'s `subprocess.run` passes `cwd=`,
so the guest inherited the **server's** working directory: `/home/aindy` in Docker, which holds
`alembic/` — a guest could write migrations that run on next boot — and the repo root in dev,
which holds `AINDY/.env`. `GUEST-CONFINE-1` closed the *escape* in August; the **bound** stayed an
undeclared inherited default until now.

- Every confinement argument is now derived from an `ExecutionEnvironmentSpec` clamped to
  `GUEST_FLOOR`, rather than three hardcoded `False` literals at one construction site. The guest
  path has a *stated requirement* that can be recorded and audited.
- `allowed_paths` is passed **explicitly**, bounded to a per-execution temporary scratch root that
  is created before the VM and released after it. A warm worker no longer shares scratch between
  requests.
- With no declared spec the floor applies unchanged — byte-for-byte the confinement that shipped
  in August, plus the explicit bound.

#### Two behaviour changes for operators

- **`NODUS_ALLOWED_PATHS` no longer has any effect.** nodus reads that variable only on its
  unspecified-default branch, so passing `allowed_paths` explicitly makes it inert. If you were
  using it to widen the guest's filesystem bound, that is now closed — deliberately, and it is
  the safe direction. There is no replacement env var by design: a global flag re-opens the bound
  for every run at once, which is the shape `GUEST-CONFINE-1` refused.
- **A declared spec is clamped to the floor, never merged with it.** A guest cannot widen its own
  sandbox by arriving with a permissive descriptor; it can only ask for *more* confinement.

#### What it did not close

`ORCHESTRATOR-SPLIT-1` predicted the same missing `cwd=` closed both its store-4 data loss and
this residual. **It did not.** The residual was closed by bounding the VM's `allowed_paths` —
stronger than setting a cwd, but it leaves the **process** cwd untouched, so
`nodus_lang_workflow`'s `LocalWorkflowStore` still roots wherever the worker started. That entry
has been corrected rather than left to mislead the next reader.

Also: `nodus_worker.py` gained a module logger, which it had never had. That is not an oversight
anyone should fix casually — **its stdout is the JSON protocol channel**, so a stray `print()`
corrupts the frame the adapter parses. Logging defaults to stderr, which both spawn paths handle.

11 new tests against the real VM, mutation-tested **6/6**; the existing `GUEST-CONFINE-1` suite
re-run against the real VM and green.

### Changed — tools receive a revocable DB handle, not the live session (TOOL-SEAM-ISOLATION-1 step A)

`execute_tool` resolved the tool by **name** through `TOOL_REGISTRY` — handle-shaped and correct —
and then handed it a live SQLAlchemy `Session`: a direct object reference across a trust boundary
that could not be validated, revoked mid-call, or narrowed. Every authority check the function
performs (token, granted tools, capabilities, policy, rate limit, egress, secret scope) was
advisory with respect to what the tool did with that one argument.

The tool now receives a `RevocableToolSession` (`AINDY/agents/tool_session.py`), revoked in a
`finally` when the call returns. Using it afterwards raises `ToolSessionRevoked` naming the tool.

**Measured before changing it:** across all 18 tool functions that exist — 3 runtime-owned and 15
in `aindy-apps-monolith` — **18 take `db` in their signature and 0 reference `db.<anything>`.**
Pure ambient authority with zero utility, so the narrowing breaks nothing that exists. The
parameter name is unchanged, so no tool signature moves. Same evidence `GUEST-CONFINE-1` gathered
before denying its three capabilities.

**What it buys:** a tool can no longer stash the session and use it after the call. That is a
security narrowing *and* a bug class — using a request-shared session after its request has moved
on is `RT-MEMTXN-LEAK-1`'s neighbourhood. Any access at all is logged once per tool, so the
exposure stays countable against a measured baseline of zero.

**★ What it does NOT buy, and must not be read as:** the process is not bounded. A tool holding
this handle can still `import os`, spawn a thread, or open a socket. **`TOOL-SEAM-ISOLATION-1`
remains open.** Treating step A as closing it would be exactly the "gated path that does not
actually confine" failure the scope warns against.

**Known limitation, stated rather than discovered:** the handle is not a `Session` subclass, so
`isinstance(db, Session)` is `False` inside a tool. Deliberate — subclassing would let it be
passed anywhere a real session goes and defeat the point — and safe because no tool uses the
parameter. A tool that genuinely needs data should reach through a syscall, which is what every
app tool already does.

Unflagged, because no compatibility argument exists and a security default that ships off is a
pattern this repository keeps recording as a mistake. 14 tests, mutation-tested **7/7**.

### Added — a concurrency + metric-readback harness, and the first soak that uses it

**This is what eight "soak, then flip" items were waiting on, and it was never a product
consumer.** Measured 2026-08-19:

- **The integration suite was entirely sequential** — zero `ThreadPoolExecutor`, zero
  `asyncio.gather`, zero concurrent drivers under `tests/integration/`.
- **No test read a metric** — zero `get_sample_value`, zero `generate_latest`, zero `.collect()`,
  against **52** registered metrics. `PERF-BASELINE-1` is misnamed: the instrument existed,
  nothing consumed it.

Everything else was already here: live Postgres and Redis on every PR, crash simulation, and the
flags themselves. "Soak" had been standing in for an apparatus nobody built, and because the word
sounds like it needs production it got deferred to a consumer that does not exist.

#### What landed

- `tests/integration/soak_harness.py` — `drive_concurrently()` (barrier-synchronised, surfaces
  every worker exception), `metric_window()` / `read_metric()` (before/after readback that
  **raises on an unregistered name** rather than reading zero).
- `tests/integration/test_soak_idempotency_contention.py` — the first concurrent test in the
  repository. N callers race the same `(action_type, input, scope)` against the `EXACTLY_ONCE`
  gate on real Postgres, asserting the handler runs **once**, the ledger holds **one** row, and
  the pool is not exhausted.
- `tests/unit/test_soak_harness.py` — the harness guards itself, no database required.
- An **advisory** CI step running the whole integration suite with `AINDY_SYSCALL_IDEMPOTENCY`
  and `AINDY_TOOL_IDEMPOTENCY` **on**, answering the other question: does enabling them break
  anything that was passing.

#### Why the existing e2e test was not already this

`test_idempotency_gate_e2e.py` turns the gate on and dispatches the same syscall **twice,
sequentially**. Sequential dedup is the easy half — the first call has already committed its
`effect_records` row before the second one looks. Contention is the risk the flag carries, and
nothing had ever exercised it.

#### ★★ What it found on its first CI run

**`EXACTLY_ONCE` is not exactly-once under contention.** Eight concurrent identical calls ran the
handler **twice**. That is *by design* — `resolve_effect_record` degrades to `AT_LEAST_ONCE` when
it loses the insert race against a live pending row, because strict at-most-once needs advisory
locking, and it logs a warning. `IDEMPOTENCY_CONTRACT.md` documents it in its state table.

**The defect is the index, not the code.** `CLAUDE.md`'s `IDEM-11` line — the thing an
implementer reads before flipping `AINDY_SYSCALL_IDEMPOTENCY` — said *"at-most-once is built"*
with no concurrency caveat. The contract and the index disagreed, and the index is what gets read.
Corrected, and the soak now pins the documented behaviour: the gate dedups the large majority, one
`success` row per `action_id` holds, and any degradation must be accompanied by its warning so it
cannot be silent.

**Consequence for the flip:** anyone enabling this for a genuinely non-idempotent effect is buying
"exactly once unless another caller holds the slot." Until this test existed, nothing said so in a
form that could fail.

#### ★ Two things this does not claim

- **No metric observes the idempotency gate.** `aindy_durable_effects` and
  `aindy_effect_attribution` are ContextVars, not metrics. An operator cannot currently tell
  whether the gate is doing anything, so a counter on gate hit/replay is a prerequisite for a
  production soak — and it does not exist. The soak asserts on handler-run count and DB rows
  instead.
- **The advisory step is advisory on purpose.** A soak that red-lines unrelated PRs on its first
  flake gets disabled within a week, and a disabled check is worse than an advisory one because
  it still looks present. Promote it only after it has been green across a release window **and**
  has been made to go red deliberately.

#### Backlog corrections found while measuring

- **`AUTHORITY-VALUE-1` is not soak-gated.** `aindy-apps-monolith`'s
  `apps/automation/syscalls/syscall_handlers.py:45` calls `child_context(capabilities=[capability])`
  with the *nested* syscall's capability while the parent holds the *outer* one, so a clamp
  intersects to empty. That is a caller fix in one file, then flip — no evidence required.
- **`NODUS-WARMPOOL-1` is already soaking.** The integration job has set
  `AINDY_NODUS_WARM_POOL: "1"` for some time; it has been running flag-on against real
  infrastructure on every PR.

Harness mutation-tested **6/6**; the first two versions of its central concurrency assertion were
killed by that process — one was proving the thread pool had enough slots, the other measured a
stagger placed after the barrier.

### Added — the idempotency gate is now observable (`aindy_effect_gate_outcomes_total`)

**Until now nothing observed the gate at all.** `aindy_durable_effects` and
`aindy_effect_attribution` are ContextVars, not metrics — so with `AINDY_SYSCALL_IDEMPOTENCY`
enabled an operator had no way to tell whether the gate was firing, replaying, or **silently
degrading**. That absence was the real blocker on a production soak: there was nothing to read.

`aindy_effect_gate_outcomes_total{outcome=…}` counts every resolution:

| `outcome` | meaning |
|---|---|
| `reserved` | this caller won the slot and will execute the effect |
| `replayed` | a completed record was returned instead of executing |
| **`degraded`** | **lost the race to a live pending row — downgraded to `AT_LEAST_ONCE` for this call** |
| `reclaimed` | took over a stale or failed slot |

**`degraded` is the label the counter exists for.** `EXACTLY_ONCE` is not exactly-once under
contention: when the gate loses the insert race to a live pending row it downgrades for that
call. That is correct and documented in `IDEMPOTENCY_CONTRACT.md` — and it was **invisible**. A
deployment where `degraded` is a meaningful fraction of `reserved` is one where the guarantee the
operator believes they enabled is not the one they have.

**Metrics failures never change execution.** `_count_gate` is best-effort and import-local: the
ledger is the correctness path and the counter is observability, and inverting that would let a
Prometheus problem become a duplicate side effect — the exact class the gate exists to prevent.

The contention soak now asserts on this counter rather than on a log line. Three instruments were
tried: `caplog` could not see a warning emitted on a worker thread, a logger spy was thread-safe
but observed the wrong signal, and the counter is both thread-safe and what production reads.
Recorded as **variant 10** in the trusting-a-green-check catalogue — *the instrument cannot see
the thing* — because it generalises to every concurrent or cross-process test.

Using the harness for real also improved it: `read_metric` now distinguishes an **unknown metric
family** (still raises) from a **label combination not yet observed** (reads 0), because
prometheus_client does not materialise label combinations until `.labels()` is first called. The
guard was right to refuse; the rule was too coarse.

### Added — the warm Nodus worker pool is soaked under contention against real workers (NODUS-WARMPOOL-1)

`NODUS-WARMPOOL-1`'s remaining work was recorded as "soak, then flip." This is the soak, and it
exists because of a gap the existing suite named in its own docstring:

> *"…against fake processes/workers (no real subprocess) … End-to-end (a real warm worker serving
> a nodus script) is **app-side PG-tier integration**."*

**That deferral is the whole problem.** It handed the only end-to-end evidence to a consumer that
does not exercise it (`SUBSTRATE-WITNESS-1`), so the pool ran against fakes here and against
nothing there. Meanwhile CI has had `AINDY_NODUS_WARM_POOL=1` on every PR — real evidence, but
**functional and sequential**: it shows the pool serves requests, not that it serves *concurrent*
ones correctly.

`tests/unit/test_soak_warm_pool_contention.py` adds seven tests against **real worker
subprocesses**, six concurrent callers against a pool of two:

- **Response correlation** — every caller gets back the marker *it* sent. The pool speaks
  length-prefixed JSON over one worker's stdin/stdout, so if `_checkout`/`_checkin` exclusion is
  ever wrong, two callers interleave frames and one receives another's result — a silent
  cross-tenant wrong answer that fakes cannot detect and sequential tests cannot reach.
- **Worker reuse under load** — with a long acquire timeout, callers queue and a worker is handed
  from one to the next, which is where a stale frame in the pipe would surface.
- **Boundedness**, **backpressure as `PoolBusy`**, and **no cross-caller state bleed**.

#### ★ The layer mattered, and the first draft got it wrong

`pool.execute()` **raises `PoolBusy`**; the **adapter** is what spills to a fresh subprocess. The
first draft asserted the *pool* spills and produced three reds that looked like a product defect
but were entirely the test's fault. The claim *"enabling the pool can never make execution worse
than the default"* is about the adapter path, and it is now asserted there.

Mutation-tested **4/4** — including that removing the size bound in `_checkout` and swapping
`PoolBusy` for a bare `RuntimeError` both go red. An earlier run scored 2/4 and **both survivors
were defective mutations**, not weak tests: one edited `prewarm()`, which the fixture disables,
and one added an unused class while `PoolBusy` was still raised. A mutation that does not change
behaviour proves nothing.

#### ★ CI caught the soak doing the thing this suite exists to prevent

The backpressure assertion originally used a 200 ms acquire timeout and asserted that some caller
was refused. It passed locally 3/3 and **failed in CI**, where the runner was fast enough that
every caller finished inside the window and backpressure never fired.

**A soak that asserts a race outcome by racing is timing-dependent evidence** — which is the exact
failure mode the harness was built to avoid, and the reason its own concurrency assertion was
rewritten twice. Fixed by setting the acquire timeout to **zero**, so `remaining <= 0`
short-circuits before any wait: the barrier releases four callers at once against a pool of one,
exactly one wins, three are refused. Deterministic rather than probable, and the assertion now
pins the exact split.

#### ★ It also found a trap in the soak harness itself

`drive_concurrently` returned results in **completion order**, so a per-caller positional
assertion paired the wrong result with the wrong caller. It failed deterministically 3/3 and read
exactly like a cross-request state bleed *in the pool*.

An unordered result list is a trap in a concurrency harness specifically: the natural way to write
a per-caller assertion is positional, and the failure it produces **accuses the product**.
`drive_concurrently` now returns results in **worker-index order**, guarded by a test that inverts
completion order, with the partial-failure caveat documented.

### Added — a tool can declare the isolation it needs (TOOL-SEAM-ISOLATION-1 step B)

`register_tool(..., isolation=...)` takes an **assurance class** — `"insecure-dev"`,
`"container-grade-sandbox"` or `"strong-sandbox-tier"` — naming the minimum the host must provide
for that tool to run. `None` (the default, and every existing tool) declares nothing and behaves
exactly as before.

A tool declaring more than the host provides is **refused**, fail-closed, before the handler runs
and before it is handed anything.

#### ★ This declares; it does not confine

A tool that is *allowed* to run still runs **in-process with the process's ambient authority**.
It can still `import os`, spawn a thread, or open a socket. **`TOOL-SEAM-ISOLATION-1` remains
open** — step C is the process boundary and is not built.

Reading a satisfied declaration as confinement would be exactly the *"gated path that does not
actually confine"* failure the scope warns against, so it is stated in the parameter docstring,
the module, and a test that asserts an allowed tool runs in the **same process id**.

#### ★ An assurance class, not a mechanism

The entry originally proposed `isolation="in_process" | "subprocess" | "container" | "strong_vm"`.
That asks a caller to state a *mechanism* the runtime cannot verify — and `in_process` and
`subprocess` are indistinguishable as **assurance**, because a bare subprocess is not a sandbox
and both report `insecure-dev`.

Declaring against `EXEC-ENV-BIND-1`'s existing assurance vocabulary reuses what is already there
instead of growing a second one beside it — the same argument that keeps `FS-SCOPE-1` a field on
that descriptor rather than a peer of `egress_scope`. The runtime owns the *request* vocabulary;
mechanism stays behind the provider boundary.

#### Three properties worth knowing

- **A misspelled class raises at registration**, not at execution and not silently. That is the
  `register_syscall` lesson from `IDEM-11`, where an unforwarded parameter left every plugin
  syscall at the weakest setting with no way to opt in. Downgrading a typo would hand a tool a
  weaker boundary than it asked for — the one direction that must never be quiet.
- **A refusal is an envelope, not an exception.** `execute_tool`'s contract is
  `{success, result, error}` and every caller reads it that way; a refusal that raised would be
  caught by the seam's own broad handler and reported as a tool *failure*, which reads as "the
  tool broke" rather than "this host cannot run it" — the status-code confusion `ROUTE-GUARD-1`
  was. The error names both the requested and the provided class, so an operator can tell a
  misconfigured host from an over-strict declaration.
- **A host-resolution failure refuses.** `_host_assurance` reports the weakest class on any error,
  so a broken provider denies a strict declaration rather than admitting it.

12 tests, mutation-tested **6/6** — including that flipping `>=` to `>`, accepting an unknown
class, or returning success on refusal all go red.

### Added — tool returns are measured against the process-boundary contract (TOOL-SEAM-ISOLATION-1 step C1)

`aindy_tool_return_contract_violations_total{reason, declared_isolation}` counts tool returns that
would not survive a process boundary: `not_a_dict`, or `not_json_serializable`.

**It measures; it does not reject.** By the time a return is inspected the handler has already run
and its effect is real — failing the call there would **discard a real effect**, which is strictly
worse than passing an awkward value through. `SyscallDispatcher` made the same judgement on the
syscall path (*"a ledger failure must never turn that into a caller-visible error"*), and the two
boundaries must not disagree.

#### Why it exists: it is the gate on step C

A tool cannot run behind a process boundary unless its return marshals — a `UUID`, a session, or
any live object crosses no pipe. Every tool that exists returns a dict and every one is typed
`-> dict`, but **nothing enforced it**, so "they all comply" was an assumption rather than a
measurement. A non-zero count is now exactly the list of tools that cannot be confined yet.

`not_json_serializable` is the case a plain `isinstance(result, dict)` check would miss, and it is
the one that actually bit: on the syscall path a `UUID` return came back as an error envelope
**after the effect had already landed**. That was fixed there and never here.

#### Two details

- **A tool that declared an isolation class is logged at ERROR and labelled separately.** It has
  opted into a boundary its return cannot cross, so that is a defect in the tool rather than an
  observation about an in-process one — and the label keeps the remediation list readable.
- **A metrics failure never affects the call.** Observability does not sit on the effect path, the
  same rule as the effect-gate counter.

7 tests, mutation-tested **6/6** — including that a mutation which *rejects* instead of measuring
goes red, because preserving a landed effect is the design and not an accident.

### Added — a tool that declares isolation now runs out of process (TOOL-SEAM-ISOLATION-1 step C2)

Steps A and B narrowed one argument and let a tool *declare* a boundary. **This is the first thing
in this entry that applies one.**

A tool registered with `register_tool(..., isolation=<assurance class>)` executes in a one-shot
worker subprocess (`python -m AINDY.agents.tool_worker`) instead of in the runtime process.
**Opt-in per tool** — a tool that declares nothing is unaffected and keeps running in-process,
because a subprocess round-trip per call is real latency and must not be imposed on everything.

`AINDY_TOOL_ISOLATION=0` reverts to declare-and-refuse only: the declaration is still validated
and still refused when the host cannot meet it, but it is not applied.

#### ★ There is no fallback, and that is the design

A worker that **crashes, times out, or cannot be spawned means the tool does not run.**

This is deliberately the opposite of the Nodus adapter, which spills a warm-pool failure to a
fresh subprocess. There, both paths give the *same* guarantee and falling back is strictly better
than failing. Here they do not: falling back would execute a tool that asked to be confined
**unconfined** — precisely the *"gated path that does not actually confine"* failure this entry
exists to prevent. Mutation-tested: making a failed worker fall back goes red.

#### Three constraints worth knowing before declaring `isolation=`

- **`db` is `None` in the worker.** A session cannot cross a process boundary. This is safe by
  measurement rather than hope — all 18 tool functions take `db` and **none uses it** (step A). A
  tool that needs data reaches through a syscall, which is what every app tool already does.
- **A worker rebuilds `TOOL_REGISTRY` from the plugin stack.** A tool registered ad hoc in the
  parent is invisible there, and the worker says so specifically rather than failing generically —
  a registry mismatch is a deployment problem and a generic error would send an operator to the
  wrong place.
- **A non-marshalling return FAILS here**, where the in-process seam only counts it (step C1).
  In-process the effect has landed and rejecting would discard it; in a worker the value cannot
  cross the pipe, so there is nothing to carry back. That is exactly why C1's counter exists:
  check `aindy_tool_return_contract_violations_total` before declaring isolation on a tool.

#### Authority is not re-evaluated in the worker

The parent's `execute_tool` checks token, granted tools, capabilities, policy, rate limit, egress
and secret scope **before** delegating; the worker resolves the function and runs it. Re-checking
inside would put the authority decision in the very process the boundary distrusts — and calling
`execute_tool` there would recurse, since it routes declared tools to a worker.

12 tests, mutation-tested **7/7**, including a real `python -m AINDY.agents.tool_worker`
round-trip that proves the module is executable and that nothing else writes to stdout to corrupt
the response frame.

### Changed — CI now enforces the CLAUDE.md registry's size rule (#493)

**This changes what a green `Runtime Contracts` means**, which is why it is here rather than
filed as a docs-only change. `tests/unit/test_debt_registry_accuracy.py` gained three assertions:
no registry entry may exceed 1150 bytes (850 under a `### Closed` heading), the cap must stay
near the data it governs, and the registry must stay under 60% of `CLAUDE.md`. A PR that adds an
over-long entry to the registry now fails CI.

The caps are the current high-water mark, written into the test as a **ratchet against regrowth**
rather than an endorsement of that length. The registry had been trimmed twice and grown back
both times; the previous attempt reported −14,936 B while the file grew 96,913 → 115,234 B,
because the delta was measured over the entries touched rather than over the file. Mutation
tested 5/5, including a liveness control that fires if the cap ever drifts far above the data.

Same PR trimmed the registry 67,986 → 55,829 B with no entry deleted, after verifying that 79 of
91 entries already have a larger record in `TECH_DEBT.md`.

### Fixed — the documented lint command now matches the one CI runs (#494)

`CLAUDE.md`'s Commands section listed `ruff check AINDY/` and `ruff format AINDY/`. CI's
`Runtime Lint` runs neither of those literally — it runs
`ruff check AINDY tests --config AINDY/ruff.toml` — and **`ruff format --check` reports 457 of
559 files would be reformatted**, so the second command had never been true of this tree.
Following it as documented produces a ~450-file diff on top of whatever the agent was asked to
do. The section now states the enforced command and warns against running `format` casually;
filed as `LINT-FORMAT-1` with the measurements and the reason not to close it with a repo-wide
sweep.


## 2.4.1 — 2026-08-19

A patch release carrying one security-relevant dependency fix and the grouped dependency
bumps. **No runtime-owned model changed**, so the schema contract stays `2026-08-15.1`, the
Alembic head stays `0016`, and `bootstrap-schema` exits 0 against an existing database with
nothing to reconcile. No route began enforcing a new scope, so no caller loses access.

`2.4.0` shipped with `nodus-lang` at the affected `5.0.1` pin — the fix landed on `main` after
that tag, which is what this release exists to close.

### Changed — `nodus-lang` pinned to 5.0.4 (was 5.0.1) (#488)

**Operators: read this if you have enabled `AINDY_NODUS_WARM_POOL`.** It is off by default and
this is latent for every deployment that left it that way.

- Bumped `nodus-lang` `5.0.1` → `5.0.4` in `pyproject.toml` and `AINDY/requirements.txt`.
- **This is a security fix, not a routine bump.** `nodus-lang <= 5.0.2` bound its
  `GLOBAL_MEMORY_STORE` at **import**, so every `NodusRuntime` constructed in one process shared a
  single guest memory dict. `memory_put`/`memory_get` are guest builtins available to any `.nd`
  script, so one script could read another's stored values. Upstream 5.0.3 gives each runtime its
  own store; sharing is now opt-in.
- **Why it reached the runtime:** `AINDY/runtime/nodus_worker_pool.py` reuses worker processes
  across requests. Its docstring claimed a reused process "never leaks state between runs" on the
  strength of `run_one` rebuilding per-request state — but `run_one` cannot reset a module global
  inside a dependency. **With `AINDY_NODUS_WARM_POOL` enabled on an affected pin, two tenants'
  scripts served by the same warm worker could read each other's guest memory.** The pool is
  opt-in and off by default, so this was latent rather than live. The docstring has been corrected.
- Regression guard added:
  `tests/unit/test_nodus_upgrade_contract.py::test_two_runtimes_in_one_process_do_not_share_guest_memory`,
  mutation-tested against 5.0.1.
- `nodus-mcp` is unchanged at `>=0.1.3` and resolves against 5.0.4, so `aindy-runtime[mcp]`
  remains installable. This retires the second instance of `MCP-SDK-2X-1`, where a
  `nodus-lang<5.0.0` cap in `nodus-mcp` had blocked a nodus major.

### Changed — dependency bumps, grouped (#485)

Nine dependabot PRs taken as one, because `strict: true` branch protection means each
individual merge forces a rebase of the other eight, and because dependabot resolves each
package independently — grouping is necessary but not sufficient, so the set was hand-aligned
and verified to resolve together.

| Package | From | To |
|---|---|---|
| `SQLAlchemy` | 2.0.51 | 2.0.52 |
| `uvicorn` | 0.52.1 | 0.52.3 |
| `Mako` | 1.3.12 | 1.4.1 |
| `regex` | 2026.6.28 | 2026.7.19 |
| `prometheus-fastapi-instrumentator` | 8.0.2 | 8.1.0 |
| `cc` (Rust build-dep) | 1.4.1 | 1.4.3 |
| `uuid` (Rust) | 1.24.0 | 1.24.1 |

Every Python pin moved in **both** `pyproject.toml` and `AINDY/requirements.txt`. CI installs
the second and then `pip install -e . --no-deps`, so a bump applied to only the first is a bump
CI never exercises — which is exactly how `nodus-lang` was tested at 4.1.0 for four months while
the wheel required 4.2.0. `test_dependency_pin_agreement.py` now fails when they disagree.

The Rust bumps are lockfile-only — `Cargo.toml` declares caret ranges — and pull
`find-msvc-tools` 0.1.10 → 0.1.11 as a transitive of `cc`.

**★ The two GitHub Actions bumps were really a consistency defect, and in a workflow added this
release.** Dependabot proposed `actions/checkout` 4 → 7 and `actions/setup-python` 5 → 7. All 34
other usages across the workflows are **SHA-pinned with a version comment**; only
`upgrade-path-guard.yml` used floating `@v4` / `@v5` tags. Rather than bump a tag, both are now
pinned to the same commit SHAs the rest of the repo already uses, so a moved tag cannot change
what runs. No floating action tag remains in any workflow.

**Verified, not assumed:** the full declared set resolves (`pip install --dry-run -r
AINDY/requirements.txt`, and again with the separately-installed MCP extra); the Rust crate
builds `cargo build --locked --release`; and the native scorer was **loaded and exercised** with
`AINDY_REQUIRE_NATIVE_BRIDGE=1` rather than left to skip — a skip reads green, which is
`NATIVE-CI-1`.

**Release notes read for every pin that moved, at release time.** The rule this satisfies was
added in #490 *because* of `nodus-lang`; this is its first application, and it changed two
readings. `Mako` 1.4.0 is a **breaking** release — it raises its Python floor to 3.10 and its
`MarkupSafe` floor to 2.0 — which the version distance (`1.3.12 → 1.4.1`) does not show;
`requires-python = ">=3.11"` and `MarkupSafe==3.0.3` satisfy both, so the bump is safe here and
would not have been on an older floor. `SQLAlchemy` 2.0.52 carries two behaviour changes,
`aliased()` on select/union constructs and `Table.to_metadata()` copying rather than reusing
default objects; neither API appears anywhere under `AINDY/`, checked rather than assumed. The
rest are benign for this runtime: `uvicorn` 0.52.2/0.52.3 are `zttp` parser updates (bodyless
request receives, parsing performance), `regex` 2026.7.19 fixes two segfaults reachable only
through crafted recursion/fuzzy patterns and is a transitive dependency we never import, and
`prometheus-fastapi-instrumentator` 8.1.0's `root_path` and nested-app label changes cannot
reach us — **it is declared in both pin files and imported nowhere in the codebase.**


## 2.4.0 — 2026-08-17

### Fixed — `llms.txt` and the Rust source were missing from the distribution

`llms.txt` (12.5 KB) and `llms-full.txt` (22 KB) lived only at the repository root. Neither sits
under `AINDY/`, and `[tool.setuptools.package-data]` cannot match outside the package, so **they
shipped in neither the wheel nor the sdist**. They exist so a model reading the *installed*
package can orient itself; at the repo root they served a reader who had already found the repo,
which is the audience that needed them least.

Both are now at `AINDY/llms.txt` and `AINDY/llms-full.txt`, declared in package-data **and**
`MANIFEST.in` — the wheel takes the first, the sdist the second, and declaring only one is half
a fix. Verified by building and inspecting both artifacts.

**The Rust source now ships in the sdist; the compiled artifact deliberately does not.** The
backend produces a pure-Python `py3-none-any` wheel. A `.pyd`/`.so`/`.dylib` inside one installs
a **broken binary** for every user not on the exact OS, architecture and CPython it was built
with — worse than the current state, in which `native_bridge.py` falls back cleanly to the
Python scorer. `Cargo.toml`, `Cargo.lock`, `build.rs` and `src/*.rs` now travel so the
accelerator can be built locally, and the README says plainly that installed users run the
Python path.

**★ And one the audit did not look for: the sdist was carrying cargo build output.**
`recursive-include AINDY *.json` is path-based, so it matched **~200 fingerprint files** under
the crate's `target/` — measured in the 2.4.0 sdist — some embedding the building machine's
absolute rustup and toolchain paths. `prune` now excludes it.

**This never reached PyPI.** The published 2.3.0 wheel was downloaded and checked: zero
`target/` files, because CI builds in a checkout where `target/` is unpopulated. It is a
local-build hazard — precisely the kind that ships the day someone cuts a release from their own
machine.

*A correction worth recording, since it changes what the fix is doing:* the wheel also showed
100 such files during testing, and a clean rebuild without the new `exclude-package-data` showed
**zero**. Package-data globs only apply to directories setuptools treats as packages, and
`target/` is not one. The wheel's copies came from a stale `build/lib` carrying them across
builds. `prune` is the fix; `exclude-package-data` is belt-and-braces against that staleness.

Before benchmarking any move to per-platform wheels: no comparison of the native scorer against
the Python one exists in this repo, and that measurement should come first.


**`CONTRIBUTORS.md` now ships too.** It records contributions present in this repository and its
own text says it travels with the package — which was not true. A repo-root file cannot reach a
wheel through package-data (that matches only inside `AINDY/`), so it is declared twice:
`include CONTRIBUTORS.md` in `MANIFEST.in` for the sdist, and in `license-files` for the wheel,
where it lands as `dist-info/licenses/CONTRIBUTORS.md`. Verified in both artifacts.

### Changed — the last identity-only routes now check authority (`HTTP-SCOPE-GAP-1`, #464)

**Operators read this before upgrading.** Eighteen more routes now require a scope: all 13 under
`/coordination/*` and the 5 user-owned agent routes under `/platform/agents`. They previously
depended on `get_current_user` alone — agent registration, heartbeats, deregistration, the
inter-agent inbox and agent CRUD were reachable by anyone who could authenticate.

| Routes | Scope |
|---|---|
| `/coordination/agents`, `/agents/status`, `/agents/register`, `/agents/{id}/heartbeat`, `DELETE /agents/{id}`, `/graph`, `/messages/inbox`, `/messages/{id}/acknowledge` | `agent.run` |
| `/coordination/runs`, `/runs/{id}/children`, `/conflict/run` | `execution.read` |
| `/coordination/memory/shared`, `/conflict/memory` | `memory.read` **or** `memory.write` |
| `GET/POST/PATCH/DELETE /platform/agents`, `/platform/agents/{slug}/restore` | `agent.run` |

`platform.admin` continues to satisfy any gate.

**Interactive users lose nothing.** All four scopes are in the ordinary derived session set, and
a test drives the real routes to prove it. As with the memory router, the callers to check are
**platform API keys** issued without these scopes.

**Three gates rather than one, deliberately.** `/coordination/memory/shared` queries
`memory_nodes` directly and `/conflict/memory` inspects a memory path — gating them on
`agent.run` because they live in the agent router would make that router a second door onto
memory. Tests assert the split in both directions: an agent-scoped caller cannot read shared
memory, and a memory-scoped caller cannot register an agent.

**No `agent.read`/`agent.manage` was invented.** The agent surface is gated as one authority
because the vocabulary has no finer grain, and adding one would oblige every consumer to grant a
scope that answers no question they ask today. If that split is wanted later it should be a
deliberate vocabulary change, not a side effect of adding gates.

**★ `/platform/agents` never inherited the `/platform` admin gate** — it is mounted on the app
directly rather than through `platform_router`, by design (FR-12b exists so an ordinary user can
own an agent). That is also why it had no authority check at all. Owner scoping is unchanged and
still does the work a scope cannot: a scope answers *"may you touch agents"*, never *"may you
touch **this** agent"*.

**Both prefixes are covered.** The coordination handlers are registered at `/coordination/*` and
at `/apps/coordination/*`; the gate is on the endpoint, so it applies to either. The app's
`smoke_autonomy.py` calls the `/apps` form with a Bearer JWT and is unaffected.

**Census after this change** — 126 registered routes: **47 scope-gated, 56 admin-gated, 21
public, 2 identity-only.** The two are `POST /auth/logout` and `POST /auth/password/change`,
which act only on the caller's own account, where a scope is a permission nobody could be
denied. A test pins that set by equality, so both adding an ungated route and gating one of
those two fail in CI.

### Fixed — an API key could mint itself a wider API key (`KEY-SCOPE-ESCALATION-1`, #463)

**Security. Operators should read this and audit existing keys before upgrading.**

`POST /platform/keys` validated only that each requested scope *exists* (membership in
`Scopes.ALL`), never that the caller was entitled to grant it. Demonstrated end to end against
real PostgreSQL, starting from an API key holding the single scope `flow.read`:

1. `POST /platform/keys {"scopes": ["platform.admin","memory.delete","event.emit"]}` → **201**,
   key issued with exactly those scopes
2. `GET /platform/admin/users` with the new key → **200**, every user's email and admin flag
3. `POST /platform/admin/users/{own_id}/promote` → **200**, `is_admin: true`

Step 3 lands in the **user row**, so revoking the minted key does not undo the escalation, and
every subsequent JWT session for that account is an admin session.

Nothing upstream would have stopped it: `require_platform_admin_access` admits **any**
authenticated API key to the whole `/platform` tree, on the stated assumption that *"scope
enforcement happens per-endpoint or per-syscall"* — which `keys_router` did not do.

**The fix is a delegation rule: you cannot grant what you do not hold.** A new
`grantable_scopes(principal)` bounds key creation by the creator's own authority — an API key's
own scopes, or a session's derived scopes. A request naming any scope outside that set is
refused with **403 `scope_not_grantable`**, listing only the scopes that were not grantable. An
unknown scope still returns **422**, because *"that is not a scope"* and *"you may not grant that
scope"* are different failures.

A holder of `platform.admin` may still grant anything. That is deliberate, not a loophole:
`platform.admin` already satisfies every scope gate and reaches user promotion, and it preserves
the documented affordance that a key *can* carry `memory.delete`/`event.emit`, which no session
inherits.

**What this does not change:** no existing key loses any access it already had — the rule only
governs what a key can *grant*. **What it does not close:** `require_platform_admin_access`
admitting any API key to 56 `/platform/*` routes is the broader hole and is tracked separately;
this removes the escalation ladder, not the reach.

**Audit advice:** any key carrying `platform.admin`, `memory.delete` or `event.emit` that you did
not deliberately issue should be revoked, and `users.is_admin` reviewed for accounts you did not
promote yourself.

**★ Why no test caught this, and the trap for whoever tests it next:** `platform_api_keys.scopes`
is a PostgreSQL `ARRAY`. On SQLite the insert fails at the driver (`type 'list' is not
supported`) **after** the authorization gate has been passed, so the harness turns a 201 into a
500 and the finding reads as an unrelated bug.

### Changed — the memory router now enforces authority, not just identity (`HTTP-SCOPE-GAP-1` D, #462)

**Operators read this before upgrading.** All 22 routes under `/memory/*` now require a scope.
Previously they depended on `get_current_user` alone — `grep -c enforce_api_key_scope` in
`AINDY/routes/memory_router.py` was **0** while that file reached memory writes, graph edits and
Nodus script execution. Anyone who could authenticate could do all of it, and an API key issued
with, say, `flow.read` only could too.

**Scopes required:**

| Routes | Scope |
|---|---|
| all reads — `GET /nodes`, `/nodes/{id}`, `/history`, `/links`, `/traverse`, `/performance`, `/agents`, `/agents/{ns}/recall`, and `POST /nodes/search`, `/nodes/expand`, `/recall`, `/recall/v3`, `/federated/recall`, `/suggest` | `memory.read` **or** `memory.write` |
| `POST /nodes`, `PUT /nodes/{id}`, `POST /links`, `POST /nodes/{id}/share`, `POST /nodes/{id}/feedback` | `memory.write` |
| `POST /nodus/execute`, `POST /execute`, `POST /execute/complete` | `flow.execute` |

`platform.admin` continues to satisfy any gate.

**Interactive users lose nothing.** An ordinary JWT session derives `memory.read`, `memory.write`
and `flow.execute` from the user row (`derive_session_scopes`), so every gate here is satisfiable
without issuing anyone a grant. A test asserts exactly that against the real routes, so if it
ever stops being true it fails in CI rather than as scattered 403s that read as a frontend bug.

**API keys are where to look.** A platform key that calls `/memory/*` over HTTP and was issued
without these scopes will now get **403**. Grant the scope, or use `POST /platform/syscall`,
which was already gated. No first-party caller is affected: the SDK's `client.memory.*` goes
through the syscall route, not these HTTP routes.

**★ The read gate accepts `memory.write` as well**, matching `_DISPATCH_CAPABILITY_SCOPES`
exactly. Without that, one key would read fine through `POST /platform/syscall` and be refused
on `GET /memory/nodes` — two answers to one authority question from one credential.
`enforce_api_key_scope` gained any-of alternatives for this; existing single-scope call sites are
unchanged.

**★ Execution is not a memory scope.** `/memory/execute` and `/memory/nodus/execute` compile and
run caller-supplied workflow code. Filing them under `memory.write` would have made "may I
remember this" and "may I run this" the same permission, so they take `flow.execute`.

**Behaviour note:** `POST /memory/execute/complete` has returned **410 Gone** since completion
moved inside `POST /memory/execute`. A caller without `flow.execute` now gets **403** there
instead — authorization is checked before the deprecation notice.

Still open on `HTTP-SCOPE-GAP-1`: the other routers. This closes the router the entry named; it
does not close the entry.

### Changed — `nodus-lang` 4.2.0 → **5.0.1**, `nodus-mcp` → **0.1.3** (`NODUS-UPGRADE-1`)

A major bump, adopted with **no behavioural change to this runtime**.

**Both packages move together, across all three declaration sites** — `pyproject.toml`,
`AINDY/requirements.txt`, and the `Install MCP extra` step in `runtime-ci.yml`. CI installs the
second and a `--no-deps` editable install means the first is never applied there; the third
installs the MCP packages directly rather than through the extra, so a constraint fixed in only
the first two is silently re-resolved by it. Both of this week's dependency failures were one of
those sites being missed.

**`nodus-mcp 0.1.3` is what unblocked this.** 0.1.2 required `nodus-lang<5.0.0`, which made
`pip install aindy-runtime[mcp]` a flat `ResolutionImpossible` against a 5.x pin — not a CI
problem but an uninstallable published extra. 0.1.3 floats the requirement to
`nodus-lang>=4.0.0`, so the cap is gone rather than merely raised, and a future nodus major will
not stall the runtime the same way.

**Two breaking changes upstream, and neither reaches us:**

**1. `NodusRuntime` now denies capabilities by default** (embedding only; `nodus run` is
unaffected). A runtime can no longer spawn subprocesses, open sockets or read the process
environment unless the embedder grants it.

We had already done this by hand. `GUEST-CONFINE-1` (#438) found the same hole nodus's own audits
found — *"the capability chokepoint was built and unused, with the door propped open by
registering subprocess and http by default"* — and fixed it caller-side by passing
`allow_subprocess=False, allow_network=False, allow_env=False`. **The runtime has exactly one
construction site** (`nodus_worker.py:343`) and it already passed all three, so deny-by-default
is now belt-and-braces rather than the mechanism. The app monolith constructs `NodusRuntime`
**nowhere**, so nothing there needs granting either.

**2. A Nodus program can no longer write into `.nodus/`** — the workflow store and graph state,
which a program could previously use to forge run records. The only `.nodus/` this repo ships is
`AINDY/nodus/stdlib/.nodus/deps.json`, which is *read* at import by the module resolver and never
written by a guest, so this is a no-op here.

**Verified against the real VM, not inferred:**

- **All 31 gated builtins are still blocked** — 7 subprocess / 18 network / 6 env, identical to
  4.1.0. The guest surface did not widen or shrink across the major bump.
- The full nodus-touching suite passes: guest confinement, the `std:sys` fail-loud guard, the
  worker, agent plan compilation.

**Three test-side adjustments, all cosmetic breakage rather than regressions** — worth
distinguishing, because four confinement tests went red and "the sandbox is broken" was the
obvious first read:

- **Denial wording changed.** 5.0.0 rephrased `... allow_subprocess=False ...` to
  `Blocked: subprocess execution is not granted; pass allow_subprocess=True to NodusRuntime to
  allow it`. The tests asserted the old sentence while the guest was fully confined. They now
  assert the **flag name** appears — the part that carries meaning, since it says *which*
  boundary refused — instead of a phrasing that is not ours to depend on.
- **★ Gated-builtin discovery no longer scrapes source at all.** It read the names out of
  `nodus.builtins.registry` with a regex, and broke on two consecutive releases: 5.0.0 moved them
  from the `if` branch into the `else:` branch's tuple, and 5.0.1 replaced that with a
  `block_group(...)` call, at which point the pattern matched nothing.

  Both breakages were **loud** — the discovery assertion and the `>= 31` floor turned an empty
  sweep into a red test rather than a vacuous pass — which is the only reason scraping was
  tolerable. **5.0.1 adds `GATED_BUILTINS` as a public mapping** (`{flag: GatedBuiltinGroup}` with
  `names`, `arity`, `capability`, `description`), so the scraping is deleted. Still *derived*
  rather than hardcoded, which is the property that matters: a builtin nodus adds to a gate shows
  up automatically instead of silently widening the guest surface.
- **The defaults assertion is inverted, not deleted.** It asserted nodus shipped permissive
  defaults, and said in its own docstring that a flip would be *"a good failure to have to
  read"*. It flipped; the test now asserts deny-by-default, so a future revert to permissive is
  a red test rather than a discovery — which is how `GUEST-CONFINE-1` was found the first time.

`tests/unit/test_nodus_upgrade_contract.py` — added days before this bump — caught the defaults
change on its first run and confirmed every other coupling (`_get_active_vm`, `call_syscall`,
builtin-override refusal, keyword-only flags, no `**kwargs` catch-all) survived intact.

### Fixed — a narrow API key could reach the whole `/platform` tree, including signing-key rotation (`KEY-SCOPE-ESCALATION-1`, `HTTP-SCOPE-GAP-1`, #465)

**Security. Operators should read this and audit issued keys before upgrading.**

`require_platform_admin_access`, the dependency on the `/platform` parent router, returns **any**
authenticated API key unconditionally — its docstring justifies that with *"scope enforcement
happens per-endpoint or per-syscall"*. For **46 of 53** routes it did not. Demonstrated from a key
holding the single scope `flow.read`, owned by a non-admin user:

| Route | Before | After |
|---|---|---|
| `GET /platform/keys`, `/nodes`, `/webhooks`, `/nodus/*`, `/queue/*`, `/observability/*`, `/flows/runs` | **200** | 403 |
| `POST /platform/queue/dead-letters/drain` | **200** — drained the queue | 403 |
| `POST /platform/ops/rotate-secret-key` | **200 — rotated the platform signing key** | 403 |

**★ The rotation is worse than destructive.** The caller supplies the new key, so afterwards they
know the signing secret and can mint tokens that verify — every user impersonable, admin
included. `KEY-SCOPE-ESCALATION-1`'s delegation rule does not touch this: that rule bounds what a
key may *grant*, not what it may *do*.

**Scopes now required**, per endpoint:

| Routes | Scope |
|---|---|
| `/platform/keys` (4), `/queue/*` (5), `/nodes` (4), `/observability/*` (11), `/flows/runs*` + `/flows/registry` (5), `POST`+`DELETE /platform/flows` (2), `/ops/rotate-secret-key` | `platform.admin` |
| `/platform/webhooks` (4) | `webhook.manage` |
| `/platform/nodus/*` — run, upload, list, schedule, flow (7) | `flow.execute` |
| `/platform/tenants/{id}/usage` | `execution.read` |

**Interactive users are unaffected — not "mostly", at all.** The parent gate already required
`is_admin` for JWT callers, and an admin session derives both `platform.admin` and
`webhook.manage`. Only API keys are newly constrained, which is the entire point.

**★ One first-party consumer is affected, and it is ours.** `aindy-runtime nodus run` and
`aindy-runtime nodus upload` (`AINDY/cli.py`) post to `/platform/nodus/run` and
`/platform/nodus/upload`. A platform key (`aindy_…`) used with the CLI now needs **`flow.execute`**;
before, any key worked. A Bearer JWT for an admin is unaffected — admin sessions derive
`flow.execute`. Nothing else in this repo, the SDK, or the app monolith sends `X-Platform-Key`:
the SDK's `client.memory.*` is `MemoryAPI(self.syscalls)`, i.e. `POST /platform/syscall`, which is
one of the two routes deliberately left ungated below.

**Audit advice:** a platform API key issued with narrow scopes could, until now, do anything on
this tree. Review `users.is_admin` for accounts you did not promote, and rotate `SECRET_KEY`
yourself if you cannot account for every key that has existed.

**Why the router gate was not simply tightened.** `POST /platform/syscall` is the SDK's entire
surface and is used with narrow scopes like `memory.read`; requiring `platform.admin` there would
break every SDK caller. The fix is the per-endpoint enforcement the docstring already assumed.

**Two routes stay ungated at the route level, deliberately:** `POST /platform/syscall` and
`GET /platform/syscalls`. Their authority is resolved **per syscall** by
`_resolve_dispatch_capabilities`, which grants only the requested syscall's own capability and
scope-checks API-key callers there. A route-level scope would either have to be one every SDK key
holds — no constraint at all — or break the SDK. A test pins that set by equality so a 47th
ungated route fails CI rather than shipping.

**The safety guard was rewritten, and strengthened.**
`test_every_enforced_scope_is_held_by_an_ordinary_session` required every gate to be satisfiable
by an *ordinary* session. That was right when every gated route was one an ordinary user should
reach, and would now have been an argument for weakening `platform.admin`. It is replaced by
`test_no_route_enforces_a_scope_nobody_can_satisfy`, which is route-derived and allows two
branches: satisfiable by an ordinary session, **or** the route is admin-gated and the scope is one
an admin session derives. A gate failing both is a permission nobody can hold — a 403 the caller
cannot fix — and that is now what fails CI.

**Interaction with `KEY-SCOPE-ESCALATION-1`'s delegation rule.** `POST /platform/keys` now requires
`platform.admin`, and a `platform.admin` holder may grant any scope — so the delegation rule added
in #463 is currently **unreachable over HTTP**: no principal both passes the gate and is bounded
by the rule. It stays anyway, and its test now says so explicitly rather than pretending to be a
route test. The two controls answer different questions — the gate asks *"may you manage keys"*,
the rule asks *"may you grant **this**"* — and if the gate is ever loosened to let a narrower key
manage its own keys, the rule is the only thing standing between that and a `flow.read` key
minting `platform.admin` again.

**The invariant now pinned in CI**, rather than a route count that will drift: the runtime has two
admin dependencies that do different things — `require_admin_principal` demands `platform.admin`
on an API key, while `require_platform_admin_access` admits any key unconditionally — and **no
route may rely on the second one alone**. That distinction is how this survived review; a test
now asserts no route depends on the permissive guard by itself, with the two SDK routes as named
exceptions.

Census across 126 registered routes: **91 scope-gated, 12 admin-gated, 21 public, 2 identity-only**
(was 47 / 56 / 21 / 2).

### Added — `SANDBOX_ESCAPE_AUDIT.md` Entry 016 for the `v2.3.0` gate run (#457)

17 / 17 PASS on the `v2.3.0` tag (`python:3.11-alpine`, native Linux containers, commit
`c911312`). The certified boundary is untouched — `git diff v2.2.0..v2.3.0` over
`sandbox_runner.py`, `plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is empty.

**★ The entry names the one dependency change and why a green gate here does not cover it.**
`nodus-lang` 4.1.0 → 4.2.0 does not touch the Tier-2 OCI runner this suite certifies, but it
*does* touch the **guest** boundary `GUEST-CONFINE-1` closed, because confinement is expressed
as VM constructor arguments. Had one been renamed, the guest would run unconfined **while this
suite still reported 17/17** — the two boundaries are independent. That was verified against the
real VM before the bump landed, not inferred from this result.

### Fixed — capability providers ran on every tool check, and a slow one denied tool execution (`CAPABILITY-PROVIDER-TIMEOUT-1`, #466)

`_load_capability_definition_providers` is reached from `get_capability_definitions`,
`get_capability_definition`, `get_capabilities_for_tool` and `get_capabilities_for_agent`, and
therefore from `check_tool_capability` — **the tool-execution path**. Capability providers are
subprocess-isolated, so **every tool capability check spawned a process per provider** and waited
on a 30-second budget.

Under CPU contention that budget was exceeded, the exception was swallowed into a
`logger.warning`, and the capability set came back empty. The observable symptom was tool
execution refused with *"tool 'x' has no registered capability mapping"* — a message that names
the tool and nothing about the cause.

**It fails closed.** `check_tool_capability` refuses a tool whose mapping is missing, so this is
an **availability** problem, not a security one: a slow host stops tool execution rather than
letting anything through. (The guard is conditional — `if not required_capabilities and tool_name
in TOOL_REGISTRY` — so it is now pinned by a test rather than assumed.)

**Measured**, 10 `get_capabilities_for_tool` lookups on an idle machine:

| | subprocess invocations | wall time |
|---|---|---|
| before | **10** | 56.4s |
| after | **1** | 11.4s |

That is ~5.6 seconds of subprocess per tool capability check, paid on every tool call, and it
scaled linearly with the number of checks. The remaining 11.4s is the one cold call.

**Three changes:**

- Each provider's bundle is **cached**, so a provider runs once instead of per check. The bundle
  is still *applied* on every call, so clearing the definition dicts repopulates correctly.
- A **failure is never cached** — a transient timeout is retried on the next call instead of
  persisting for the life of the process.
- The failure logs at **ERROR**, naming what it costs, rather than a warning nobody reads.

**★ The cache lives on the provider object, not in a module global.** A
`_capability_providers_loaded` latch would have to be added by hand to two separate
registry-reset dictionaries, and forgetting either leaves a stale `True` that empties the
capability set permanently — this same bug, reintroduced by its own fix. The provider list is
already reset by both, so a cache attached to the objects inside it is invalidated for free.

**Not done, deliberately:** this surface was *not* added to
`_STATEFUL_IN_PROCESS_CALLBACK_SURFACES`. That set is for callbacks that read live in-process
state a subprocess cannot reconstruct; `runtime_capability_bundle` returns a literal dict and
does not qualify. Moving it there would weaken a documented isolation boundary for a performance
reason.

**Residual:** the first capability lookup in a process still spawns one subprocess per provider,
so a sufficiently contended host can still fail it once — now retried rather than permanent. If
it recurs, `AINDY_RUNTIME_CALLBACK_TIMEOUT_SECS` is the next lever.

### Fixed — `recall()` no longer issues three queries per candidate (`MEM-RECALL-N1-1`, #458)

Scoring ran `_get_model_by_id` (1 × `memory_nodes`) **plus** `get_graph_connectivity_score`
(2 × `memory_links` COUNT) **per candidate**, over up to `limit * 3` semantic *and* `limit * 3`
tag candidates.

- The re-fetch existed only to read four columns — `success_count`, `failure_count`,
  `usage_count`, `weight` — that the originating SELECT had already read and `_node_to_dict`
  then dropped. They are now carried, and the re-fetch is gone.
- Connectivity is now **two grouped queries for the whole candidate set** instead of two per
  candidate, via `get_graph_connectivity_scores()`. The per-node function is unchanged and
  still used elsewhere.

**Response shape:** `weight` is newly present on memory dicts.
`success_count` / `failure_count` / `usage_count` are **not** newly exposed — the scoring loop
already wrote them onto returned candidates — but they are now present *consistently*, including
when the old re-fetch would have missed (a row deleted between the two queries silently left the
counts unset).

Ranking is unchanged; equivalence with the per-node score is asserted, and a test counts real
SQL so a refactor that merely *looks* batched fails.

### Fixed — `ISOLATION_MODEL_PLAN.md` contradicted itself (`ISOLATION-DOC-STATUS-1`, #458)

Line 6 said *"Planning — no implementation has begun"* while line 148 of the same file said
*"Scope B1 complete"* — and the sandbox runners, plugin host, certification surface and
nine-file escape suite were all built, wired, and passing 17/17 on every release tag.

**Why it survived:** the file lives at the **repository root**, outside `docs/runtime/`, so the
`Runtime Docs Validation` frontmatter and `last_verified` checks that catch exactly this never
looked at it.

The status now says implemented, and — deliberately, so the correction does not over-reach in
the other direction — states what is **not**: Tier-2 is certified on Linux only (`C3` open), and
the provider is reachable from a single seam (`TOOL-SEAM-ISOLATION-1`, `EXEC-ENV-BIND-1`).

### Added — the nodus upgrade checklist is now executable (`NODUS-UPGRADE-1`, #467)

`nodus-lang` is pinned **exactly**, so an app cannot adopt a nodus release on its own and bumping
promptly is the runtime's obligation. What to re-verify before each bump lived as prose in
`CLAUDE.md`. It is now `tests/unit/test_nodus_upgrade_contract.py`, asserted against the
**installed nodus package** rather than a mock — the whole point being `GUEST-CONFINE-1`'s note
that *a renamed argument leaves the guest unconfined while every VM-mocking test still passes*.

What it pins:

- the three confinement flags (`allow_subprocess`, `allow_network`, `allow_env`) are still
  accepted, and still **keyword-only**;
- `NodusRuntime._get_active_vm` still exists — a *private* method `nodus_worker.py:409` depends
  on, referenced nowhere else in the repo and therefore carrying no compatibility promise;
- `nodus.services.syscall_runtime.call_syscall` is still where the `std:sys` fail-loud guard
  patches it (`NODUS-SYS-SURFACE-1`);
- the installed `nodus-lang` matches the pin in `pyproject.toml`.

**★ Two things this turned up.**

**`NodusRuntime.__init__` has no `**kwargs`.** That is good news worth pinning: a renamed
confinement flag raises `TypeError` at construction instead of being silently swallowed, so the
worker fails closed. Had there been a catch-all, `GUEST-CONFINE-1` could recur invisibly — which
is how it went unnoticed the first time. A test now asserts the absence of the catch-all, because
it is a property of someone else's code that our confinement depends on.

**"nodus forbids overriding a builtin" was only ever a docstring.** `NODUS-SYS-SURFACE-1`'s
fail-loud guard rests on that refusal — if a nodus release allowed overrides, a guest could
redefine `syscall` and bypass the guard, and every existing test would still pass because they
all *assume* the refusal rather than check it. Now asserted against the real VM for `print`,
`len` and `syscall`, so a failure distinguishes *"this builtin became overridable"* from *"the
refusal mechanism is gone"*.

### Fixed — CI had been testing `nodus-lang 4.1.0` while the wheel required 4.2.0

**★ The version check found this on its first CI run, and it is the reason the check exists.**

`Runtime Contracts` and `Integration Tests` both install with:

```
python -m pip install -r AINDY/requirements.txt
python -m pip install -e .[test] --no-deps --no-build-isolation
```

**`--no-deps` means `pyproject.toml`'s pins are never applied in CI.** The effective environment
is `AINDY/requirements.txt` — which still said `nodus-lang==4.1.0`. The pin moved to `4.2.0` in
#451 (FR-16, the app team's requested nodus upgrade) and that PR did not update the second file,
which had carried `4.1.0` since the initial repo extraction.

So since #451 every green run — **including the ones that signed off FR-16** — exercised the
version being upgraded *away from*, while the published wheel required the new one. The nodus
4.2.0 adoption was never actually tested.

`AINDY/requirements.txt` is corrected to `4.2.0`, and
`tests/unit/test_dependency_pin_agreement.py` now fails when the two sources disagree about any
shared package. Exactly one had drifted, so this was a missed edit rather than systemic rot —
which is what a guard is for, since the next bump can miss it identically.

**Adoption note for the next nodus release: bump both files.** The guard will say so if you
don't.

### Added — a pin that cannot be installed now fails at the developer's desk, naming the culprit

A pin can be written, committed and merged while being **impossible to install**, because another
package in the same environment caps it. pip then resolves *down* without complaint, and the only
symptom is that the installed version differs from the declared one — which says nothing about
who is responsible.

`test_no_installed_package_forbids_our_declared_pins` checks every exact pin in `pyproject.toml`
against the stated requirements of every installed distribution, and fails with the offender
named:

```
nodus-mcp requires nodus-lang<5.0.0,>=4.0.0 but we pin ==5.0.0
```

**Found by walking into it.** Bumping `nodus-lang` to 5.0.0 passed locally and failed CI with
`installed nodus-lang 4.2.0 != pinned 5.0.0`. The cause is `nodus-mcp 0.1.2`, which requires
`nodus-lang<5.0.0`; CI installs it *after* `requirements.txt`, so pip silently downgraded
nodus-lang to satisfy it. `pip install nodus-lang==5.0.0 nodus-mcp` is a flat
`ResolutionImpossible`.

Local had been green only because the environment was in a state pip would never produce —
`nodus-lang 5.0.0` force-installed alongside `nodus-mcp 0.1.2`. `pip check` flagged it; nothing
in the test suite did. This closes that gap.

Our own distribution is excluded from the scan: in an editable dev install its recorded metadata
is whatever it was at `pip install -e .` time and goes stale on every pin change, which would
fail for a reason that is not a conflict. `pyproject.toml` is the authority on our own
declaration, and the existing tests already compare it against `AINDY/requirements.txt`.

Same family as `MCP-SDK-2X-1`: an ecosystem package capping a dependency and blocking an upgrade
until it ships a compatible release.

### Added — `ROUTE-EFFECT-BYPASS-1` filed: four memory routes reach effects without the dispatcher (#459)

Split out of `HTTP-SCOPE-GAP-1` because the fix is different work — that entry is about scope
checks not reaching routes; this is about routes not reaching the chokepoint at all. **A scope
decorator on a route that skips the dispatcher still leaves the effect unmediated.**

Documentation only; no behaviour change.

**Measured smaller than the parent entry implied.** `HTTP-SCOPE-GAP-1` notes `memory_router.py`
has "zero `SyscallDispatcher` references", which reads as if all 22 routes bypass. **18 of 22 go
through `_mem_run_flow` → `run_flow` → the dispatcher.** Four do not: `POST /nodes` and
`POST /links` (writes), `POST /nodes/search` and `POST /recall` (reads) — and the file carries
**no scope checks either**, so those four have neither gate.

### Fixed — two memory routes now reach effects through the dispatcher (`ROUTE-EFFECT-BYPASS-1` A+B, #460)

`POST /memory/nodes` and `POST /memory/recall` called `MemoryNodeDAO` directly with the request's
own session, so the effect passed **no capability check, no tenant-isolation check, no quota
accounting and no effect ledger**. A scope decorator would not have helped — the effect never
reached the chokepoint that reads scopes.

Both now dispatch. `POST /nodes` goes through `sys.v1.memory.write`, which since the `IDEM-11`
audit declares **`EXACTLY_ONCE`**, so it gains at-most-once as well.

**★ `sys.v1.memory.write` now merges the caller's `extra` instead of replacing it.** It hard-set
`extra={"execution_unit_id": …}`, discarding anything the caller sent. The route passes
`extra=body.extra`, so rewiring without this fix would have been **silent data loss behind a
201** — not a failure. `execution_unit_id` still wins a key collision, so provenance stays
non-forgeable.

The dispatch helper hands the **request's own session** to the handler via `_db`, keeping the
write inside the caller's transaction; opening a second session per request is the shape
`RT-MEMTXN-LEAK-1` traced to pool exhaustion. A non-success envelope raises `HTTPException`
rather than returning 200 with an error body (`ROUTE-GUARD-1`).

**Two routes deliberately not rewired**, and a test pins which: `POST /links` has **no syscall
equivalent** (a build, not a rewire), and `POST /nodes/search` calls `dao.find_similar` with
`min_similarity`, which `sys.v1.memory.search` neither accepts nor uses — it calls `dao.recall`.
Rewiring that one would change search *semantics* under cover of a mediation fix.

### Added — `sys.v1.memory.link`, and `POST /memory/links` now dispatches (`ROUTE-EFFECT-BYPASS-1` C, #461)

`POST /memory/links` reached `MemoryNodeDAO.create_link` directly, so building the memory graph
passed **no capability check, no tenant-isolation check and no effect ledger**. Unlike items A+B
this was a build, not a rewire — no link syscall existed.

**★ It carries its own `memory.link` capability, which `memory.write` does not grant.** A syscall
that adds a mediation hop and no authority granularity would just relocate the same
undifferentiated power behind a longer call path. Writing a *node* and wiring the *graph between
nodes* are different powers; `memory.delete` already set the precedent of a memory capability
`memory.write` does not confer. A test drives the dispatcher with a `memory.write`-only context
and requires refusal, so the split is a boundary rather than a label.

Declared **`EXACTLY_ONCE`** (`IDEM-11`): `create_link` inserts a row, so a retry builds a *second*
edge between the same pair. Registry floor `SYSCALL_REGISTRY_MIN_COUNT` 23 → 24.

**Tenant scoping is the syscall's, not the route's.** Both endpoints resolve through a
tenant-scoped `get_by_id` before the write, and a node belonging to another tenant is reported
identically to one that does not exist — distinguishing them would make the route an existence
oracle for other tenants' ids, which is the `/auth/register` enumeration shape somewhere else.
The route keeps its status contract: **404** for an unresolvable node, **422** for a link the DAO
refuses, rather than collapsing both to 400.

**Deliberately off the `POST /platform/syscall` dispatch surface.** `memory.link` is absent from
`_DISPATCH_CAPABILITY_SCOPES`, so SDK callers get an empty grant and the dispatcher denies it;
the syscall is reachable only from the HTTP route that already had the caller. That is the
conservative order for a `stable=False` entry — publishing an experimental syscall to SDK callers
is the half that cannot be withdrawn. Two tests pin the omission as a decision. Adding it later
means a `Scopes.MEMORY_LINK` of its own; mapping it onto `MEMORY_WRITE` would undo at the scope
layer exactly the split the capability makes above.

Direct-DAO routes in `memory_router.py`: **2 → 1**. The last is `POST /nodes/search`, which calls
`dao.find_similar` with `min_similarity` — `sys.v1.memory.search` neither accepts nor uses it
(it calls `dao.recall`), so rewiring would change search *semantics* under cover of a mediation
fix. A test pins the count in both directions: a drop means the remaining work landed, a rise
means a new bypass was introduced.


## 2.3.0 — 2026-08-16

**Shape: MINOR — `2.3.0`.** No signature, route or response contract was removed or narrowed.
`recommended_runtime_requirement` derives from the major, so it stays `>=2.0,<3.0` and **no
consumer pin has to move**.

| | |
|---|---|
| Schema contract | `2026-08-15.1` — **unchanged** |
| Alembic head | `0016` — **unchanged**, no new revisions |
| Consumer pin | unchanged |

**No schema work on upgrade**, verified by diffing `AINDY/db/models/` and
`memory_persistence.py` against `v2.2.0` rather than assumed. The new `Upgrade Path Guard`
therefore passed **trivially** on this release — see its entry below for why that is stated
rather than presented as evidence.

### ★ One behaviour change to read before upgrading

### ★ Changed — a JWT session is no longer exempt from scope checks (`HTTP-SCOPE-GAP-1`, #449)

**Read before upgrading.** `enforce_api_key_scope` gated API-key callers only — its own
docstring read *"JWT users carry full trust and are never gated by this check"* — so **an
interactive browser session was strictly more privileged than any API key**. It no longer is.

- A JWT session now carries `session_scopes`, **derived from `User.is_admin` on every request**,
  not from a token claim. Nothing is baked into the token, so **no session is invalidated by this
  change** — unlike 2.0.0's `purpose` claim — and an admin grant or revocation takes effect on the
  next call rather than the next login.
- **Ordinary session:** `flow.read`, `flow.execute`, `memory.read`, `memory.write`, `agent.run`,
  `execution.read`. **Admin adds:** `webhook.manage`, `platform.admin`.
- **Neither set includes `memory.delete` or `event.emit`.** An API key can still be granted them
  explicitly; a browser session cannot inherit them by virtue of being logged in.
- Escape hatch: `AINDY_JWT_SCOPE_ENFORCEMENT=0` restores the old bypass. It is a hatch for an
  incident, not an opt-in.

**Why this ships enforcing rather than default-off**, unlike most boundary tightening here: the
blast radius is *countable*. Only **7 of 147** route decorators enforce a scope at all, and the
only three they require — `flow.read`, `flow.execute`, `memory.read` — are all in the ordinary
set. **Every signed-in user still passes every currently-enforcing route.** That enumeration is
pinned by a test that scans the source, so adding an enforcement an ordinary session cannot
satisfy fails in CI rather than as a 403 in someone's browser.

The scope surface comes from the app team's real call surface, not from our guess, and both of
their stated constraints are honoured: admin keys on the **existing user-row flag** (one source of
truth for "operator"), and nothing here tries to answer data ownership — `execution.read` still
says *may I read executions*, not *whose*.

`enforce_api_key_scope` keeps its name despite now covering both principal types: it appears at 7
call sites and in the app team's notes, and renaming a security-relevant surface for cosmetics is
churn.
### Changed — changelog entries are now files in `changelog.d/` (#452)

A PR still writes its own entry in the same PR — the protocol in `CLAUDE.md` is unchanged. It is
now a **new file** in `changelog.d/` rather than an edit to `CHANGELOG.md`'s `## Unreleased`.

Editing one shared section made every concurrent PR collide, three times in one afternoon
(#449/#450/#451). The failure mode was worse than the annoyance: the reflexive "keep mine"
resolution **silently reverted another PR's entry**, and a dropped changelog paragraph breaks no
build. A new file cannot conflict with another new file.

- Create `changelog.d/<PR>-<slug>.md`; prefix **`00-`** if an operator must read it before
  upgrading, which is how the protocol's "at the top, not buried" rule becomes mechanical.
- `python scripts/assemble_changelog.py` folds fragments in and deletes them; `--check` verifies
  none are stranded. **A release step, never a per-PR gate** — fragments are supposed to exist
  during development, so gating on their absence would invert the design.

This entry is itself a fragment.

### Fixed — scheduler jobs no longer starve each other (`SYSMAX-5`, #453)

The scheduler ran ~33 jobs (12 runtime + ~21 app-registered) against a **single pool of 10
workers**, with two unbounded holders: `scheduler_heartbeat_tick` occupies a worker for the whole
duration of an INLINE execution (~13 minutes in the `FR-15` incident), and DB-heavy jobs can
block for `DB_POOL_TIMEOUT` (60s) under connection-pool exhaustion.

The failure mode was a **maintenance brownout**: the pool saturates and the remaining jobs
silently stop running — including the recovery jobs whose purpose is cleaning up after the
condition that saturated it. Nothing raised.

**Three lanes, sized for isolation rather than capacity:**

| Lane | Workers | Holds |
|---|---|---|
| `default` | 10 | ordinary maintenance + every app-registered job |
| `recovery` | 2 | the six jobs whose value *peaks* when the scheduler is saturated |
| `waits` | 1 | time-wait firing (`FR-15` (b)) |

**★ Raising `default` would have been the wrong fix**, not merely a weaker one:
`DB_POOL_SIZE` (10) + `DB_MAX_OVERFLOW` (20) = **30 connections shared with request handling**.
Twenty concurrent scheduler jobs each holding a session would leave ten for the API — the
RT-MEMTXN-LEAK-1 shape, where a login took 42 seconds. A test asserts the lanes stay within half
the DB budget, so that trade cannot be made accidentally.

`queue_backend_reconnect` is the sharpest case: if the queue backend is down *and* the pool is
saturated, the job that would reconnect it could not run — a self-sustaining outage.

**New metric `aindy_scheduler_job_starved_total{job_id,reason}`.** APScheduler reports
saturation only as a per-job log line (*"maximum number of running instances reached"*) — which
is exactly what the `FR-15` incident printed once per starved second while nobody could see it
as a signal. `reason` separates `max_instances` (previous run still going) from `missed` (no
worker free); they have different causes and different fixes.

### Fixed — `remove_job` failures were swallowed under a misleading comment (#454)

Found by auditing the vendored `apscheduler` shim after the same gap appeared twice
(`FR-15` (b), `SYSMAX-5`).

`pytest.ini` sets `pythonpath = . AINDY`, so `import apscheduler` resolves to
`AINDY/apscheduler` — a hand-written shim — for **every test in this repo**. Anything the
runtime calls that the shim does not implement is untested by construction, and where the call
sits inside a `try/except` it fails *silently*.

- **`nodus_schedule_service._remove_from_scheduler` caught `Exception` and passed**, under a
  comment saying *"Job may already be gone"*. The shim had no `remove_job`, so under test the
  call raised `AttributeError` and was swallowed — **removal could have been a permanent no-op
  with every test green**, and a renamed scheduler API would have looked identical to a
  legitimately deleted job. Now only `JobLookupError` is silent; anything else warns.
- The shim gained `get_job`, `remove_job` and `jobstores.base.JobLookupError`, raising the same
  type production raises so a test exercises the same branch.
- **New guard, derived from source rather than a maintained list:** a test scans `AINDY/` for
  methods called on the scheduler and fails if the shim cannot express one. A hand-written list
  of expected methods would drift exactly as the shim did.

Also pinned: **`import nodus` must resolve to the installed package**, not `AINDY/nodus/`. That
directory shares the real package's name *and* `runtime/embedding.py` shares its exact module
path — the path `GUEST-CONFINE-1`'s tests import `NodusRuntime` from to assert 31 builtins are
refused. Today the collision is self-limiting (the file is a re-export, so shadowing would
self-import and fail loudly), but that depends on it staying a re-export.

### Added — CI now exercises the upgrade path against an existing database (`FR-8` / `FR-14`, #455)

The class of failure no other check could see. **Every existing job builds a fresh database**,
where `create_all` produces whatever columns the current build declares and there is nothing to
reconcile — which is why the app team's own `deploy-bootstrap-guard.yml` passed while their live
stack was crash-looping on 2.1.0. The failure only exists when a database **predates** the schema
change, which is true of every real deployment and no CI run.

`Upgrade Path Guard` builds that state deliberately: install the **previous released wheel from
PyPI**, `bootstrap-schema` against a fresh database, install **this build** over it, and
`bootstrap-schema` again. That last step is the one that took a stack down. It must either
succeed or exit **3** (`additive reconcile required` — the branchable code from `FR-14`), and
`--reconcile` must then resolve it and stay stable on re-run. It finishes by booting `serve`,
because `FR-14`'s actual symptom was a container that never reached it.

**★ Read this before treating a green run as proof.**

**This release contains no runtime schema change, so the guard passes trivially here.** There is
no drift to detect, and on such a release *a broken guard and a clean release look identical* —
which is precisely the "green because there was nothing to catch" trap this repo has catalogued
seven times.

That is why the workflow ships with a **`negative-control` job** that injects synthetic drift
(dropping `agents.updated_at`, reproducing `FR-13`'s shape) and **requires** the guard to report
exit 3. The control is the load-bearing half on any release without a schema change: if it ever
passes silently, the upgrade-path job is decorative and should not be trusted.

**Not yet a required check.** Promote it only after reading a real run — and read the
`negative-control` result, not just the overall green.

*Correction, recorded because it contradicts a note elsewhere in this repo:* **this workflow DID
run on the pull request that added it.** `CLAUDE.md`'s `NATIVE-CI-1` entry says a new workflow
file does not trigger on its own PR; that holds for `push`-triggered workflows, but a
`pull_request` trigger fires from the PR's merge ref and so does run. It failed on that first
run — for two setup reasons of its own (a missing `CREATE EXTENSION vector`, and a one-shot PyPI
lookup that hit a connection reset) — which is a better outcome than a first run that only
happens after merge.


### Changed — `nodus-lang` 4.1.0 → 4.2.0 (`FR-16`, #451)

`Requires-Dist: nodus-lang==4.1.0` is an **exact** pin, so an app cannot adopt a nodus release
on its own: `pip install nodus-lang==4.2.0` succeeds and leaves the environment inconsistent
with the runtime's declared requirement — worse than a clean refusal. Reproduced here, an
editable install of this repo **downgraded 4.2.0 back to 4.1.0**.

**The pin stays exact.** Hard-pinning a language runtime is defensible; what it creates is an
obligation to bump promptly, which this does.

Risk-probed before landing, and one check is new since the last bump:

- **`GUEST-CONFINE-1`'s confinement depends on VM constructor arguments.** `allow_subprocess`,
  `allow_network` and `allow_env` all survive with identical defaults, and **all 31 gated
  builtins are still refused under 4.2.0** — verified against the real VM, because a silently
  renamed argument would leave the guest unconfined while every test that mocks the VM passed.
- The three long-standing fragile couplings survive (`syscall_runtime.call_syscall`,
  `NodusRuntime._get_active_vm`, `register_function`), and `register_function` still refuses to
  override a builtin — which `NODUS-SYS-SURFACE-1`'s fail-loud guard depends on.
- **Its breaking change — "every error now reports the resolved absolute path" — does not affect
  this repo:** nodus errors are forwarded, never parsed. Nothing matches on error text.

No runtime code change. 4.2.0 fixes a resume path (`RESUME_TIMEOUT_MS`, store-lock scanning, and
a sweeper adopting runs it did not create) that the app team runs under
`AINDY_REASONING_NODUS_NATIVE`.

### Changed — `bootstrap-schema` exits with branchable codes (`FR-14`, #450)

Every not-ready state exited **1** — the same code as "DATABASE_URL is not set". A container
entrypoint running the command bare under `set -e` could not tell *"re-run me with --reconcile"*
from *"your config is broken"* from *"a human must migrate"*, so it exited, restarted, and left
the reason only in a log. That took a live stack down on 2.1.0.

**The refusal itself is unchanged.** No DDL is applied by default; that was never the ask.

| Exit | Meaning | Safe to automate? |
|---|---|---|
| `0` | success | — |
| `1` | configuration error (e.g. `DATABASE_URL` unset) | no — fix the environment |
| `2` | database layer could not be imported | no — packaging problem |
| **`3`** | **additive reconcile required** | **yes** — `--reconcile` adds, never drops |
| `4` | offline migration required | no — `--reconcile` will not help |
| `5` | manual repair required | no |

`1` and `2` deliberately keep their meanings: the value of 3/4/5 is that they are *not* `1`, or
an entrypoint would retry a broken environment forever. When a report indicates both, **`4` wins
over `3`** — reporting `3` there would invite an entrypoint to auto-reconcile a database that
needs a person.

`bootstrap-schema --help` now states that a bare invocation under `set -e` is a crash loop in a
container, and that the bare form is the right *interactive* shape.

**Still open, and it is the half that prevents recurrence:** the upgrade path is never exercised
against an *existing* database. CI builds a fresh one, where `create_all` produces the new columns
and there is nothing to reconcile — so no green check can see this class of failure. The same
blind spot hid `FR-8`.

### Added — `child_context` can no longer widen authority (`AUTHORITY-VALUE-1`, opt-in, #448)

`child_context()` granted whatever `capabilities=[...]` it was handed, **whether or not the
parent held them** — so it could *widen* authority, not merely inherit or narrow it.
`mint_token` already enforces the correct invariant for delegated runs (`capability_ceiling`);
this neighbouring path was left conventional.

- New `AINDY_CHILD_CONTEXT_CLAMP` (default **off**, resolved per call). When on, a child's
  capabilities are clamped to the parent's grant — narrowing always allowed, widening dropped.
- **A widening now logs a WARNING regardless of the flag.** That is the point: the real exposure
  has never been counted, and a boundary is better tightened on a measurement than an argument.

**Default-off is deliberate, and not conservatism.** Applying the clamp unconditionally **breaks
app automation syscalls today**: `aindy-apps-monolith`'s `_dispatch_owner_syscall` builds a child
granting the *nested* syscall's capability, while the parent context carries **exactly the outer
syscall's own capability** — so the intersection is empty and the nested dispatch is denied. Flip
the flag only after that caller is given a legitimate grant.

No behaviour change with the flag off, beyond the new warning.


## 2.2.0 — 2026-08-16

**Shape: MINOR — `2.2.0`.** No signature, route or response contract was removed or narrowed.
`recommended_runtime_requirement` derives from the major, so it stays `>=2.0,<3.0` and **no
consumer pin has to move**.

| | |
|---|---|
| Schema contract | `2026-08-15.1` — **unchanged** |
| Alembic head | `0016` — **unchanged**, no new revisions |
| Consumer pin | unchanged |

**No schema work on upgrade.** Nothing under `AINDY/db/models/` or `memory_persistence.py` was
touched and no migration was added, so this release does not exercise the `bootstrap-schema`
path that `FR-14` reports as broken for additive-column releases.

### ★ Two things to read before upgrading

**★ A guest Nodus script can no longer reach subprocess, network or host environment.**
This is a confinement fix, so it is a *narrowing*: any `.nd` / `.nodus`
script that called `subprocess_*`, `http_*` or `env_get` now fails with a `SandboxError`
instead of succeeding. **Measured before shipping: no first-party script in `aindy-runtime`
(8 scripts) or `aindy-apps-monolith` (2 scripts) uses any of them**, so this is expected to
break nothing — but a third-party script that relied on the old behaviour will stop working,
deliberately and loudly. Mediated egress (via `sys()` / `call_tool`) is unaffected.

**★ The scheduler now runs wait firing on its own job and its own thread**, and emits a new
`scheduler.queued` event per queued execution unit. Neither changes an API, but both change what
an operator sees: expect one additional event type in `system_events` at roughly the volume of
`execution.started`, and a second scheduler job in any dashboard that enumerates them. Turn the
event off with `AINDY_SCHEDULER_QUEUE_EVENTS=false` if the volume is unwelcome.

**Known-open and deliberately not in this release:** `FR-15` (a) — dispatch still runs INLINE by
default, so work still queues behind a single 1s tick. This release makes that wait *visible*
(`scheduler.queued`) and stops it starving timers and health checks (the wait-tick split), but
does not remove it. Flipping `AINDY_ASYNC_HEAVY_EXECUTION` is the remaining step and wants soak.

### Fixed — a slow execution no longer stops parked flows from waking (`FR-15` (b), #443)

Wait firing ran only as a prelude to dispatch, inside `schedule()`. Dispatch is INLINE by
default (see `FR-15`) and the driving APScheduler job is `max_instances=1`, so while one flow
executed the next tick was **skipped entirely and no time-based wait fired**.

**That is a correctness bug, not a latency one:** a flow parked on a timer stayed parked because
an *unrelated* flow was busy. It is also why `/health` went down for 13 minutes in the reported
incident — the same tick drove wait expiry and stale-wait cleanup.

- Wait maintenance moved to its own `scheduler_wait_tick` job (`tick_waits()` on the engine).
- **And its own executor.** Splitting the job is necessary but not sufficient: `max_instances`
  is per-job while the thread pool is shared, and this scheduler registers **16 jobs against
  APScheduler's default pool of 10**, several able to block for `DB_POOL_TIMEOUT` (60s) — the
  exact condition present during the incident. A dedicated single-thread executor makes the
  guarantee structural rather than probabilistic.
- `schedule()` gains `tick_waits: bool = True`. **The default preserves the historical
  behaviour** for any direct caller; the runtime's own tick passes `False`.

Safe by construction: `tick_time_waits` claims a due wait by removing it from `_waiting` under
the engine lock and fires it only after releasing, so the two paths cannot double-fire one wait.
Asserted with 8 concurrent tickers over 25 due waits, not assumed.

**Test-shim gap closed in passing.** `pytest.ini` sets `pythonpath = . AINDY`, so `import
apscheduler` resolves to the vendored shim in `AINDY/apscheduler` — which **silently dropped
`**kwargs`**, meaning no test could assert any job's `executor`, `max_instances` or `coalesce`,
despite `max_instances=1` being load-bearing here. The shim now records them and gained an
`executors.pool` module, without which the dedicated-executor branch would have shipped
**unexercised by any test**.

**No dispatch behaviour change.** `FR-15` (a) — flipping `AINDY_ASYNC_HEAVY_EXECUTION` — remains
open and still needs soak.

### Added — `scheduler.queued` event and a queue-wait histogram (`FR-15`, #442)

Between an item entering the scheduler queue and `execution.started` firing, **nothing was
emitted**. The app team measured a **177-second** window of that silence; inside it a queued
request and a hung process are externally indistinguishable, which is what turned a diagnosis
into a three-hour investigation.

- **`scheduler.queued`** SystemEvent at enqueue, carrying `queue_depth` — the number that
  separates *"queued behind 40 things"* from *"queued alone and the dispatcher is wedged"*.
  Those have the same external symptom and completely different causes. It lands in
  `system_events`, the table operators actually query after the fact.
- **`aindy_scheduler_queue_wait_seconds`** histogram observed at dispatch. Buckets run to
  **300s** on purpose: the observed pathological waits were 22s / 48s / 184s, so a histogram
  topping out near 10s would have put every interesting sample in `+Inf`. The depth gauge
  (`aindy_scheduler_queue_depth`) already existed and is already scraped — only the *duration*
  half was missing.
- Off switch `AINDY_SCHEDULER_QUEUE_EVENTS` (default on), resolved per call, no restart needed.

**The event is `scheduler.queued`, not the `execution.queued` that was requested, and the
difference is load-bearing.** The execution-contract gate raises for any `execution.*` event
emitted outside a pipeline, and the two hottest enqueue callers — the event-bus subscriber
thread and wait expiry — have no pipeline active. The requested name would raise in exactly the
paths that matter most. Same reason `recall.used` / `score.computed` are un-prefixed.

**Consumers reading the event stream see one new event type per enqueued execution unit** — the
same order of magnitude as the `execution.started` row that already exists per item.

**This does not change dispatch behaviour.** It makes the existing wait visible. The wait itself
is `FR-15` (b) *decouple dispatch from the 1s heartbeat* and (a) *flip
`AINDY_ASYNC_HEAVY_EXECUTION`*, both still open — see `TECH_DEBT.md` `FR-15` for why the
observability step deliberately shipped first.

### Changed — guest confinement is now verified across the whole gated surface (`GUEST-CONFINE-1`, #440)

`GUEST-CONFINE-1` shipped with three demonstrated blocks (`subprocess_shell`, `http_get`,
`env_get`). Re-verifying it against the merged code showed the guard covers **31** builtins, and
that all 31 are genuinely blocked on the real worker path — a stronger result than was claimed,
now asserted rather than assumed.

- `NODUS_DEVELOPER_GUIDE.md` §1.1 lists the real surface: **7 subprocess / 18 network / 6 env**.
  The previous table named only `env_get` and trailed off, which understated it — it omitted
  **`env_set`** and **`env_unset`** (host environment *writes*) and `subprocess_spawn`.
- Two new tests. One derives the gated names from nodus's own registry and asserts each is
  refused, so a future nodus builtin the flags fail to cover fails CI instead of silently
  widening the guest surface. The other is a floor check on the count of 31, because a doc claim
  carrying a number decays unless something asserts it (`DOCS-COVERAGE-CLAIM-1`).
- **Documented trap:** arity. A bare `http_get()` returns an *arity* error, not a `SandboxError`
  — which reads as "the guard is missing" when it is present. The tests probe arities 1–3 and
  accept only a sandbox error as proof.

Mutation-checked: removing `allow_network=False` fails 3 tests including the whole-surface one,
and the liveness control still passes.

### Fixed — the guest VM ran unconfined (`GUEST-CONFINE-1`, P0, #438)

`nodus_worker` builds the Nodus VM for **submitted script content**, not first-party code, but
passed none of the VM's confinement arguments. The VM defaults to `allow_subprocess=True,
allow_network=True, allow_env=True`, under which nodus registers the **real** `std:subprocess`
and `std:http` modules — so a guest script could reach subprocess, network and the host
environment **without touching the syscall dispatcher, capability token, effect ledger, egress
guard or tool registry**. Every authority check the runtime performs was bypassable by not
going through it.

This was **demonstrated, not inferred** (2026-08-15): driving `nodus_worker.run_one()`,
`env_get("PATH")` returned the real host PATH, `http_get` performed real DNS, and
`subprocess_shell` returned `exit_code: 0` and **created a file on the host filesystem**.

- The worker now constructs the VM with `allow_subprocess=False, allow_network=False,
  allow_env=False`. A denied call returns a structured `SandboxError` naming the flag, so a
  guest can tell *denied* from *the runtime broke*.
- **Deliberately not configurable by an env var.** A global flag would re-open the hole for
  every run at once. Per-execution variation is `EXEC-ENV-BIND-1` (the environment descriptor),
  which is the correct shape and is tracked separately.
- **Scope:** this closes the *guest boundary*. It was never an unauthenticated remote path —
  `POST /platform/nodus/run` requires `get_current_user` and is rate-limited.
- **Note on the filesystem half:** the VM already confined file access (`allowed_paths`
  defaults to the cwd). The demonstrated host-file write went through subprocess, which is not
  subject to that check at all — so `allow_subprocess=False` is what actually closed it.
- **Neither pre-execution validator could have caught this**, for two different reasons:
  `validate_nodus_source` only blocks Python-isms (`import`, `__import__`, `eval`, `exec`) plus
  a length cap. `validate_requested_operation_usage` *does* run on every authorized execution
  (via `authorize_nodus_execution`, called from `nodus_execution_service.py`) — but its
  vocabulary is `ALLOWED_OPERATION_CAPABILITIES`, which contains **8 memory operations and
  nothing else**; `subprocess_*`, `http_*` and `env_get` were never in it, so it never looked.
  Confinement was always the VM's job, and the VM was not asked.

Regression suite: `tests/unit/test_guest_confinement.py` (5 tests, `runtime_only`, so
`Runtime Contracts` selects it). It drives the real worker entry point rather than asserting on
the construction site's source text (`ROUTE-GUARD-1`), and carries an explicit **liveness
control** — every other assertion in the file is an assertion of *absence* and would pass
trivially against a VM that was simply broken (`EVENTBUS-COVERAGE-1`). **Mutation-tested: with
the three arguments removed, 4 of 5 fail and the liveness control still passes**, which is the
intended shape.

### Changed — `CLAUDE.md` trimmed from 154 KB to 66 KB (docs-only, #438)

No behaviour change; recorded because `CLAUDE.md` is the agent-instruction surface and its
*size* is load-bearing — it is loaded into every session.

- The `TECH_DEBT.md` prefix registry was **104 KB, 68% of the file**, and was a lossy duplicate
  of `TECH_DEBT.md`, whose entries are 2–5× longer. It is now a one-line-per-item index that
  says so. Verified: all 114 identifiers still resolve (96 named in `CLAUDE.md`, 18 in
  `TECH_DEBT.md`), **zero orphaned**.
- Its own header claimed "open items only" while carrying **25 fully-closed entries (32 KB)**.
  Closed entries whose *rule* still bites keep a line; inert history became a name.
- **Corrected a stale directive:** the release section still described 2.1.0 as unreleased and
  `main` as 45 commits ahead of 2.0.1, after the tag had shipped. Also dropped three completed
  directives (the cargo job, the cryptography 48→49 check, the UI major cluster).
- Removed a duplicated `admin_router.py` row; compressed justification prose while keeping every
  rule verbatim; the "trusting a green check" catalogue said "six" and listed seven — now eight,
  including `ROUTE-AST-UNWIRED-1`.

### Added — `register_syscall` can declare an execution guarantee (`IDEM-11`, #439)

`SyscallEntry` has always accepted `execution_guarantee`; **`register_syscall` never forwarded
it.** Every syscall registered through that function — i.e. **every app/plugin syscall** — got
`AT_LEAST_ONCE` with **no way to opt in**. The at-most-once gate was unreachable for plugin
syscalls *by construction*, not by configuration.

- `register_syscall(..., execution_guarantee="EXACTLY_ONCE")` now works, and is validated
  against the two accepted values. A typo'd `"EXACTLY ONCE"` **raises** rather than silently
  becoming `AT_LEAST_ONCE` — a silent downgrade is indistinguishable from never declaring it.
- No behaviour change for existing callers: the default is unchanged.

### Fixed — 6 non-idempotent syscalls were undeclared (`IDEM-11`, #439)

A per-syscall audit of all 23 built-ins. **Declared `EXACTLY_ONCE` went 1 → 7:** `event.emit`,
`flow.run`, `flow.execute_intent`, `nodus.execute`, `job.submit`, `agent.undo` join
`memory.write`. Each is a call where a retry produces a *second* effect — a duplicate event,
flow run, script execution or job.

**These declarations are inert** until `AINDY_SYSCALL_IDEMPOTENCY` is enabled (default off) or
the run is a durable continuation, so this change carries no behaviour change on its own. The
flag flip is deliberately separate and follows soak.

Reads and genuinely convergent writes were left `AT_LEAST_ONCE` on purpose — `agent.cancel`
(CAS to a terminal status), `agent.ensure_initial_run` (find-or-create), `agent.simulate`,
`memory.delete` (delete-by-id), `agent.execute` (guarded by its `approved` precondition).
Over-declaring is not free: it puts a ledger write on a hot path.

**Two filed measurements were wrong and are corrected in `TECH_DEBT.md`:** the registry holds
**23** entries, not 27; and the one pre-existing `EXACTLY_ONCE` was **`memory.write`**, not
`memory.delete`. That inverts the significance — the guarded call was the runtime's busiest
write path, not the syscall with zero callers.

### Fixed — an `EXACTLY_ONCE` result that isn't JSON-serializable no longer fails the call (`IDEM-11`, #439)

The gate caches the handler's return in a **JSONB** column. The **tool** path (MEB-0) has always
`json.dumps`-checked it and degraded to caching nothing with a warning. Its **syscall** twin
(MEB-1b) had no check and no `try`.

So a handler returning a `UUID` / `datetime` / ORM object raised inside the ledger commit,
unwound to `dispatch()`'s belt-and-suspenders handler, and came back as an **error envelope —
after the effect had already happened**. The caller is told a side-effecting syscall failed when
it succeeded. It surfaces only with the flag on, i.e. **exactly when someone flips it**, which is
why it mattered to fix before the flip rather than after.

Behaviour now matches the tool path: warn, cache nothing, let the call succeed. A ledger failure
also degrades to `AT_LEAST_ONCE` instead of failing a call whose effect is already real.

### Added — `IDEM-12`: `agent.undo` double-compensates on a second call (latent, #439)

Found while doing the audit above. `undo_run_effects` selects effects by
`status == "success"`, **never marks them reversed** and never consults `effect_reversals` — so
a second `sys.v1.agent.undo` re-invokes **every** compensator (a double refund, a second
reversing transfer) and duplicates audit rows.

**Not live: zero compensators are registered today**, so every effect reports `irreversible` and
the only present harm is duplicate audit rows. It goes live with the first compensator someone
registers. Filed, not fixed — `EXACTLY_ONCE` above is defense-in-depth only, since the gate is
default-off and keys on `(name, payload, scope)`.

### Fixed — the 2.1.0 entry's Dockerfile-pin line was false at publication (2026-08-15)

The `## 2.1.0` entry below says **"The Dockerfile builder-stage pin is still `2.0.1`."** It is
`2.1.0`, and has been since the release itself. That entry is left exactly as written — it is
the audit trail of what was believed then, not a claim to re-litigate — but the line should not
be trusted, and the *reason* it is wrong is worth more than the correction.

**It was not a line that went stale. It was false at the instant it was published.** The history:

- `42dc841` (#425) wrote it under `## Unreleased`, where it was **true and useful** — a standing
  reminder that the pin had not yet been bumped.
- `ea988d1` (#434) promoted `## Unreleased` to `## 2.1.0 — 2026-08-15` **and** bumped the pin
  `2.0.1` → `2.1.0` in the same commit, exactly as `PYPI-PUBLISH-1` requires.

So the single commit that published the sentence is the commit that falsified it. The promotion
carried it along verbatim.

**This is a structural trap between two protocols this repo already has, and it will recur on
every release.** `PYPI-PUBLISH-1` requires the pin bump and the CHANGELOG to land in one PR;
the CHANGELOG protocol requires entries to be authored while the work is in `Unreleased`. Any
*pin-status* sentence is therefore correct in `Unreleased` and self-invalidating on promotion —
the promotion PR is by definition the one that resolves it.

**Guard added:** `docs/runtime/RELEASE_CHECKLIST.md` now makes dropping unreleased-only status
notes an explicit sub-step of the promotion, rather than something the author has to remember.

A useful generalisation for anything written under `Unreleased`: state what a change *is*, not
what has *not yet been done about it*. The first survives promotion; the second cannot.

## 2.1.0 — 2026-08-15

**Shape: MINOR — `2.1.0`.** Everything below is additive. No signature, route or response
contract was removed or narrowed, and `recommended_runtime_requirement` stays `>=2.0,<3.0`, so
**no consumer pin has to move** — unlike the 2.0.0 cut.

| | |
|---|---|
| Schema contract | `2026-08-15.1` |
| Alembic head | **`0016`** (`0015_agents_metadata`, `0016_agents_owner_scoped_name`) |
| Consumer pin | unchanged |

**Two behaviour changes worth reading before upgrading**, both detailed below: `/health/deep`
now reports the event bus **degraded** while publishing is suspended, where it previously
reported it disabled; and several admin routes now return their real status codes (409/404)
where they had been returning **500**.

**The Dockerfile builder-stage pin is still `2.0.1`.** A container serves none of this until a
release is cut *and* that pin is bumped in the same PR.

---

### Added — user-owned agents (`APP-FR-*` FR-12b, #421)

- **`GET|POST /platform/agents`, `PATCH|DELETE /platform/agents/{slug}`,
  `POST /platform/agents/{slug}/restore`** — the authenticated, non-admin half of the agent
  registry. `agents.owner_user_id` has existed all along and, until now, was written by no path
  at all (`count(owner_user_id) = 0` on live deployments).

  This had been deferred as app-layer policy. It is not: ownership, per-owner name scoping and
  owner-scoped reads are properties of the *table*, so every app wanting user-owned agents would
  have rebuilt all three against a schema that fought them. What an app *does* with an agent
  remains app policy.

  Contract details callers need:

  - **`memory_namespace` is derived, not accepted** — `u:<user_id>:<slug>`. Callers supply a
    `slug` matching `^[a-z0-9][a-z0-9._-]{0,63}$`. A caller-chosen namespace would have to 409
    on a row the caller cannot see, which is a cross-tenant existence oracle; deriving makes a
    cross-user collision impossible rather than merely detected.
  - **`agent_type` is forced to `custom`** and is not caller-settable —
    `agent_capability_mappings` is keyed by it.
  - **`POST` is not idempotent** (unlike the admin route): a repeated slug is `409`. An
    idempotent update branch is exactly what silently rewrote platform rows before FR-12.
  - **Another user's agent is `404`, never `403`** — a 403 confirms someone else holds the slug.
  - A principal that does not resolve to a UUID user is `400`, never a silent
    `owner_user_id = NULL` (which would create a *shared* agent).
  - `slug`, and therefore `memory_namespace`, is immutable on `PATCH`: it is the tag already
    written onto the agent's memory nodes.

- **`POST /platform/admin/agents/{namespace}/restore`** — reactivates a deactivated agent
  without a restart, and for a reserved system namespace also restores `name` / `agent_type` /
  `description` from the platform spec.

  This closes a gap that FR-12 *created*: `POST /admin/agents/register` was the only surface
  whose update branch set `is_active = True`, so reserving the seven system namespaces
  (correctly) removed the last route back for exactly the rows that matter most.

### Added — `registry.register_agent(...)`, the agent **identity** hook (FR-12, #418)

- The registry already exposed eight `register_agent_*` hooks and every one registers
  *behaviour*; none registered the agent itself, so the roster was whatever
  `startup._bootstrap_system_agents` hardcoded.
- Declarative by design: it records a spec and touches no database, because plugin load happens
  long before a session exists. `startup._apply_registered_agents()` upserts by
  `memory_namespace` at boot, and *updates* an existing row so an app can change its display
  name or metadata between boots without a manual edit.
- The seven platform system namespaces are **reserved** and rejected, by both the hook and the
  admin route, from one shared `SYSTEM_AGENTS` set.

### Added — `agents.metadata` (JSONB) and `agents.updated_at` (FR-13, #417)

- Alembic **`0015_agents_metadata`**. An agent's durable identity is its *role*; the vendor
  client is swappable detail that previously had nowhere structured to live, so switching
  provider looked like a brand-new agent with no history.
- **The column is `metadata`; the ORM attribute is `Agent.agent_metadata`** — `metadata` is
  reserved on a SQLAlchemy declarative class (`Base.metadata`). Raw SQL sees `metadata`.
- **Purely additive, no backfill.** Both columns are nullable, so `NULL` already means "nothing
  recorded" and every pre-existing row is correct as-is — deliberately unlike FR-8, and a test
  asserts no `reconcile_backfill` marker was added so that reasoning survives an edit.

### Added — configurable runtime-callback budget (FR-11, #413)

- **`AINDY_RUNTIME_CALLBACK_TIMEOUT_SECS`**, default **30s**. `invoke_runtime_callback` had a
  hardcoded 10s budget that no call site could override and no env key exposed.
- **Resolved at call time**, so it needs no restart and stays visible to behavioural tests (the
  import-time env-read hazard). Non-positive or unparseable values warn and fall back.
- Sized on measurement: ~3.85s median cold start on the *lightest* profile is only ~2.6x
  headroom at 10s, while the sibling nodus subprocess budgets 15s for boot alone on top of a
  30s script clock.

### Added — event-bus publish recovery and visibility (#409)

- **`AINDY_EVENT_BUS_PUBLISH_RECOVERY_SECS`**, default 60.
- `get_status()` gains **`publish_suspended`**, **`publish_circuit_state`** and
  **`publish_retry_after_secs`**.

### Added — one loader for the native crate (#415)

- **`AINDY/memory/native_bridge.py`** — `load_bridge()` / `search_paths()`. The two crate
  consumers previously searched *different* directories; see the fix below.

---

### Changed — `agents.name` is unique per owner, not globally (#421)

- Alembic **`0016_agents_owner_scoped_name`**. The old global `UNIQUE (name)` meant the first
  user to register "Assistant" took that name from every other user in the deployment.
- Replaced by two **partial** unique indexes: `UNIQUE (name) WHERE owner_user_id IS NULL` and
  `UNIQUE (owner_user_id, name) WHERE owner_user_id IS NOT NULL`.
- **A plain `UNIQUE (owner_user_id, name)` would not be equivalent** — SQL treats NULLs as
  distinct, so every shared row (all system agents, every app-registered identity) would escape
  the constraint and two rows named "Runtime" would both be accepted.
- **Only widens what is accepted**, so there is nothing to backfill. `memory_namespace` is
  untouched and stays globally unique: it is the tag on every memory node the agent writes.
- Verified against real PostgreSQL on nine properties, including blank-database safety
  (`ALEMBIC-FRESH-DB-1`), idempotent re-run, and an idempotent downgrade that restores the old
  constraint.

### Changed — `/health/deep` reports the event bus **degraded** while publishing is suspended (#409)

- Previously it reported the bus *disabled* in that state, because one field meant two things.
  `_get_propagation_mode()` now returns `local-only` while the breaker is open **even if Redis
  pings OK** — events genuinely are not propagating.

### Changed — `TenantContext.capability_scope` is now a `tuple` (#411)

- The dataclass is `frozen=True` and documented "Immutable", but `frozen` does not deep-freeze:
  while the field was a `list`, `ctx.capability_scope.append("admin.everything")` succeeded and
  `assert_capability` then passed.
- Builders normalise any iterable. `in` / `len` / iteration / `has_capability` are unchanged —
  only mutation now raises `AttributeError`. No known exploit path existed; it was a weak
  invariant, not a live breach.

---

### Fixed — deliberate `HTTPException`s from unmanaged routes returned **500** (`ROUTE-GUARD-1`, #421)

- `enforce_registered_route_execution` wraps every registered route. Its **success** path always
  asked two questions — did this request enter the execution pipeline, and *was it required to*
  — while its **failure** path asked only the first. Routes registered deliberately outside the
  contract (`admin_router`, the new `agents_router`, `automation_router`, all plain DB-query
  handlers) therefore turned every `raise HTTPException` into a contract violation.

  | Call | Was | Now |
  |---|---|---|
  | `POST /platform/admin/agents/register` with a reserved namespace | **500** | `409` |
  | `DELETE /platform/admin/agents/{missing}` | **500** | `404` |

  The first is FR-12's reserved-namespace guard, which blocked the write correctly and then
  reported it as an internal error — and a client cannot tell "rejected" from "the server
  broke" by a 500.

### Fixed — reserved system namespaces on `POST /platform/admin/agents/register` (FR-12, #418)

- Registering with `memory_namespace: "runtime"` took the route's *idempotent-update* branch and
  silently rewrote the platform's own Runtime agent row — name, type and description — for
  anyone with admin, with no repair at the next boot.

### Fixed — `memory_agents_list_node` listed every active agent to every caller (#421)

- Harmless only while every row was un-owned; a cross-user leak of names, descriptions and
  metadata the moment users can own agents. Now scoped to `owner_user_id IS NULL OR = :caller`.

### Fixed — the platform agent roster is repaired at boot, not only seeded (#421)

- `_bootstrap_system_agents` claimed "idempotent upsert by memory_namespace" and was
  insert-only, so a drifted system row was never repaired. Boot now restores `name` /
  `agent_type` / `description` from the spec and logs when it does.
- **`is_active` is deliberately not repaired**: deactivating a system agent is a supported
  operator action, and silently re-enabling it on the next restart would undo that action
  without telling anyone. Boot logs a WARNING naming the restore endpoint instead.
- The roster itself is now a single `SYSTEM_AGENT_SPECS` declaration and the reserved-namespace
  set is derived from it, where the two were previously maintained separately.

### Fixed — a suspended event bus never recovered (`EVENTBUS-PUBLISH-LATCH-1`, #409)

- Three consecutive failed publishes set `self._enabled = False` and **nothing ever set it
  back**, so a *transient* Redis blip ended cross-instance WAIT/RESUME for the life of the
  process — only a restart cured it.
- Root cause was one field meaning two things: `_enabled` was both the operator kill switch and
  the runtime give-up latch. They are now separate — `_enabled` is config and is never mutated
  at runtime; a `CircuitBreaker` carries health (threshold 3, half-open single probe).
- **Suspension was kept on purpose**: dropping it would make every `notify_event()` pay a socket
  connect timeout against a dead Redis. The requirement was *suspend then recover*.

### Fixed — native and Python scorers disagreed for a negative `impact_score` (`NATIVE-PARITY-1`, #408)

- Rust clamped `(impact/5.0).clamp(0.0, 1.0)`; Python used `min(1.0, impact/5.0)` — top bound
  only. Measured +0.300 on a 0.420 score at `impact=-10`; now 0.0 across `-1e6 ... 25.0`.
- **Latent, not live**: `MemoryNodeDAO.save()` writes `max(0.0, ...)` at the universal write
  chokepoint, so no stored row could reach the divergent path. Fixed as defence in depth.

### Fixed — the two native-crate consumers searched different directories (`NATIVE-DISCOVERY-1`, #415)

- `native_scorer` looked in `target/release` + `target/debug`; `embedding_service.cosine_similarity`
  looked in **`target/debug` only** — so on any `--release` build the C++ cosine kernel was
  unreachable from the recall fallback while the scorer, in the same process, used it.
- A second defect found while reproducing it: `sys.path.insert(0, ...)` in *priority* order puts
  the lowest-priority path first, so the documented "release then debug" was inverted and a
  stale debug build silently shadowed a fresh release one.
- **Trip hazard now documented in the loader:** `cargo build` emits `libmemory_bridge_rs.so` /
  `memory_bridge_rs.dll`, and Python imports neither. CI renames; a local build needs it by hand.

### Fixed — `flatten_tree` dropped every intermediate node (`MAS-FLATTEN-1`, #416)

- The root set was "every path minus every path that is some node's parent", which removes the
  *parents*. A root is a node whose parent is not itself a node — the inverse. It now also
  guarantees every node appears exactly once. Zero callers under `AINDY/` today, but the address
  space doc presents it as usable, so it was fixed rather than deleted.

### Fixed — `AINDY/kernel/__init__.py` was a byte-identical copy of `tenant_context.py` (`KERNEL-INIT-DUPLICATE-1`, #411)

- Present since the initial extraction, so `from AINDY.kernel import TenantContext` and
  `from AINDY.kernel.tenant_context import TenantContext` returned **two different class
  objects** — `isinstance` silently `False` across them, for the class that *is* the tenant
  isolation boundary.
- Nothing had broken because nothing imported it: every call site here and in the app repo
  imports a submodule. It is now a real package init re-exporting from the single definition.
- All 337 `.py` files under `AINDY/` were hashed; no byte-identical duplicates remain.

### Fixed — two SDK-dispatched syscalls sat outside the rename guard (`SYSCALL-STABILITY-1`, #401)

- `sys.v1.memory.list` and `sys.v1.execution.get` could have been renamed with CI green,
  breaking the SDK. `SYSCALL_REFERENCE.md` also claimed `stable` for four syscalls registered
  `stable=False`.

### Fixed — a failed runtime callback said nothing about why (#423)

- A worker that died before replying wrote nothing to stdout; `json.loads(stdout or "{}")` made
  that `{}`, `{}.get("ok")` was falsy, and the handler raised its default string. So *"the
  subprocess never started"* and *"the callback returned `{ok: false}`"* produced **the same
  message** — no exit code, no stderr, no callback name.
- Empty stdout is now its own error naming the callback; every failure path reports
  `exit=<code>` plus stderr when present; the timeout path stays distinct.
- This is why `FLAKY-1` has resisted diagnosis: until now every failure of it produced the same
  contentless message regardless of cause. The fix is what will let the next occurrence say which
  cause it was. *(A traceback captured while chasing it appeared to contradict FLAKY-1's recorded
  mechanism; on further evidence — 11 consecutive clean runs — that reading was withdrawn, since
  the sample came from a machine that could not spawn processes. Corrected in `TECH_DEBT.md`
  before release rather than shipped as a wrong claim in these notes.)*

### Fixed — `AINDY_REDIS_URL` alias removed from the rate limiter (2026-08-14)

- **`AINDY/platform_layer/rate_limiter.py`**: resolved `REDIS_URL or AINDY_REDIS_URL`; now
  reads `REDIS_URL` only. This was **the last reader of that alias in the tree**.

  The alias was removed by `EVENTBUS-REDIS-URL-CONSOLIDATION-1` on 2026-06-06, but that change
  was scoped to `event_bus.py`, `config.py` and `.env.example` — this module was never in it,
  and had honoured the alias since the repo's first commit. It also never received the
  `DeprecationWarning` `event_bus.py` got in the preceding change.

  The 2026-06-06 entry's per-file list was accurate; only its summary — *"all components now
  read `REDIS_URL` exclusively"* — over-reached, by exactly one file. That entry is left as
  written: it is the audit trail of what was done then, not a claim to re-litigate now.

  **Low blast radius, and not the silent misconfiguration it first appeared to be.** An operator
  setting only `AINDY_REDIS_URL` in production or under `EXECUTION_MODE=distributed` already
  fails fast at queue init with a `RuntimeError` naming `REDIS_URL`. The narrow window was a
  non-prod thread-mode deployment, where a Redis-backed rate limiter could sit beside an
  in-memory queue, a local-only event bus and in-process concurrency counters.

- **`tests/unit/test_rate_limiter_redis_url.py`** (new): five tests pinning the resolution,
  including that the alias does **not** resolve. Verified by restoring the alias and confirming
  the guard fails. Also covers the empty-string case — Compose renders `${VAR:-}` as `""`, the
  same shape as FR-10.

### Removed — dead branch in the queue factory (2026-08-14)

- **`AINDY/core/distributed_queue.py`**: deleted an `if False:` block wrapping a bare tuple
  expression, left behind by a superseded log line (`# legacy log removed`). No behaviour change.

---

### Testing and CI

- **`CI-MARKER-1` closed (#420) — a green PR did not mean `tests/unit` passed.** `Runtime
  Contracts` runs `pytest tests -m runtime_only`, and nothing applied that marker
  automatically, so a new unit file defaulted to running in **no job**. 268 tests across 24
  files were in that state, including the regressions for FR-8/FR-9/FR-10, the defects that
  forced 2.0.1. Those files are now marked, **and `tests/unit/conftest.py` makes the marker the
  default** so it cannot recur. Collection went 1587 to 1855; coverage rose to 56.71%.
- **Coverage for four subsystems that had none (#406, #414)** — memory address space, native
  scorer, OS isolation layer and event bus, plus an end-to-end event-bus wire test against real
  Redis. Writing them found five of the defects fixed above.
- **`Runtime Docs Validation` now enforces `last_verified`** as a real date `>= 2026-05-17`
  (#400); it previously checked key *presence* only, which is how seven docs carried a
  `last_verified` earlier than the repository's first commit.
- **The deep-health wiring test no longer asserts a timing property (#422)** — it asserted the
  success-shaped keys *through* a 0.5s timeout, so it failed under load in a required check.
  Split into a wiring assertion, a direct check of the payload contract, and a forced-timeout
  test proving the endpoint degrades rather than hangs.
- All **ten** status checks are now required on `main` (was four), so a branch must also be up
  to date before merge.

### Dependencies (#404)

- `uvicorn` 0.52.1, `greenlet` 3.5.4, `pydantic-settings` 2.15.0, `alembic` 1.19.0,
  `pyo3` 0.29.2, `cc` 1.4.1, `vite` 8.2.1, `postcss` 8.5.26 — combined into one PR because
  `main` is `strict: true`.
- **`pgvector` 0.4.2 to 0.5.0 deliberately held** and filed as `MEM-EXPAND-DEAD-1`: it is green,
  but it would switch on `expand()`'s semantic-neighbour path, which returns `[]` on every call
  today, in the same code path that previously caused connection-pool exhaustion.

### Documentation

- A large verification pass over the runtime docset (#365-#403): 28 unresolvable citations
  repaired, nine unreferenced docs archived, and every doc read against source rather than
  trusted. The recurring finding was **plugin-layer routes documented as runtime-owned** —
  check `APP_ROUTERS` and the route ownership inventory, never file presence.

## 2.0.1 — 2026-08-05

**Patch. No breaking changes — this fixes the 2.0.0 upgrade path itself.**

Every defect below was found by the first team to deploy 2.0.0 to a live stack, and each one
is invisible from a source checkout *and* from CI. If you are on 2.0.0, you are exposed to
all three regardless of whether you have noticed yet.

### Correction to the 2.0.0 upgrade notes

The 2.0.0 table said *"Run migrations. Existing accounts are backfilled to verified, so nobody
is locked out."* **That was true only for a source checkout.** Alembic `0014` performs the
backfill, and the `alembic/` tree is not shipped in the wheel — so a wheel or Docker
deployment never ran it, and every pre-existing account came back **unverified**. Fixed below;
`--reconcile` now performs the backfill itself, on every install shape.

If you upgraded to 2.0.0 on a wheel install, check before enabling
`AINDY_REQUIRE_VERIFIED_LOGIN`:

```sql
SELECT is_verified, count(*) FROM users GROUP BY 1;
```

Upgrading to 2.0.1 does **not** retroactively repair an already-reconciled table — the
backfill runs when the column is first added. If those rows are already `false`, grandfather
them yourself before turning the flag on:

```sql
UPDATE users SET is_verified = true, verified_at = COALESCE(verified_at, created_at, now())
 WHERE is_verified = false AND created_at < '<the timestamp you upgraded to 2.0.0>';
```

### Fixed — the container could crash-loop on an empty environment variable (FR-10)

The idiomatic Compose default for an optional variable renders as an **empty string**, not an
absent one: `AINDY_REQUIRE_VERIFIED_LOGIN: "${AINDY_REQUIRE_VERIFIED_LOGIN:-}"`. To pydantic
that is an unparseable bool, and because `settings = Settings()` runs at **module import**,
the process died before serving — a restart loop, not a config warning. 27 restarts in the
reporting deployment.

`env_ignore_empty=True` now makes an empty value mean "unset", falling back to the field
default. **28 typed `bool` settings were exposed to this**, so it was a class of outage rather
than one unlucky variable; the regression test sweeps all of them.

### Fixed — `--reconcile` now grandfathers rows that predate a new column (FR-8)

`server_default` decides what a column holds for rows written *afterwards*; that is not always
right for rows that already exist. Columns may now declare
`info={"reconcile_backfill": "<sql expression>"}`, and `bootstrap-schema --reconcile` applies
it immediately after adding the column. `users.is_verified` and `users.verified_at` declare it,
so the grandfathering guarantee now holds on wheel installs, not just source checkouts.

### Fixed — an app `email` connector could silently swallow all auth mail (FR-9)

2.0.0 dispatched runtime transactional mail to the **`email`** connector type — the same type
apps register for user-authored automations — in a different, undocumented action shape.
Registering one silently opted an app into carrying password-reset and verification mail.
Combined with the deliberate no-SMTP-fallback rule, a shape mismatch meant `/auth/register`
returned `202` while **no account could complete signup**, with a single WARNING as the only
evidence.

Runtime mail now uses a reserved **`transactional_email`** type, so an app's `email` connector
cannot intercept it. The action shape is published in `docs/runtime/CONNECTOR_CONTRACT.md`
§5a, and a connector failure now logs at **ERROR** stating plainly that auth mail is not being
delivered.

**Action required only if you registered an `email` connector to handle runtime mail:**
re-register it as `transactional_email`. Otherwise runtime SMTP (`AINDY_SMTP_*`) carries it —
which is the FR-6 hybrid working as intended.

### Security

- **`cryptography` 49.0.0 → 50.0.0** — CVE-2026-69247 / GHSA-g6cj-pr64-35w5, a Bleichenbacher
  oracle in `pkcs7_decrypt_der/_pem/_smime`. **Not reachable in this codebase** (the only
  consumer is Ed25519 extension signing; there is no PKCS7 or S/MIME call, and JWT signing is
  HS256), but patched rather than exempted since a fix exists upstream.
- The `pip-audit` CI job could not name its own findings — a `bash -e` interaction killed the
  step before its reporting block ran, so every failure printed only `exit code 1`. Repaired.

### Platform UI

**This is the first release whose wheel ships the Tailwind 4 SPA.** vite 6→8, `@vitejs/plugin-react`
4→6 and tailwindcss 3→4 landed as one unit (plugin-react 6 peer-locks to vite ^8), plus
react-router 6→7 and `@aindy/ui-kit` 2.0.0. Verified in a browser, not only by a green build:
Tailwind 4 can compile cleanly while emitting the wrong rules.

### Other

- Node 20 → 24 across all CI workflows, plus a repo-root `.nvmrc`. **Node 20 reached
  end-of-life 2026-04-30**, so CI had been building on an unsupported runtime.
- New `Platform Lockfile` workflow resolves `platform/package-lock.json` on Linux — a
  Windows-generated lock cannot satisfy Linux `npm ci` for packages with native bindings.
- Dependency bumps: fastapi 0.141.1, uvicorn 0.52.0, pytest 9.1.1, certifi, tqdm.

### Schema

`SCHEMA_CONTRACT_VERSION` `2026-08-02` → **`2026-08-05`**. **No DDL changed** — the bump is
mechanical, because `orm_hash` is a content hash of every file under `AINDY/db/models/` and
FR-8 added a declaration to two columns. Alembic head remains `0014`. If you assert on the
contract version, update the expected value; if you diff schemas, expect no difference.

## 2.0.0 — 2026-08-02

**Major, and the breaking changes are concentrated in auth.** Every one is a deliberate
security tightening; none is a rename or a refactor. Read the upgrade notes below before
deploying.

### Upgrade notes — what breaks

| Change | Who it affects |
|---|---|
| `POST /auth/register` returns **202 with no token** | Any client that auto-logs-in from the register response. It must become a "check your email" flow. |
| Access tokens require a `purpose` claim | **All existing sessions end at upgrade.** Users log in again. |
| `POST /auth/register` enforces `MIN_PASSWORD_LENGTH` (8) | Registration flows and seeding/smoke scripts that used shorter passwords. Stored passwords are unaffected; login is unchanged. |
| `recommended_runtime_requirement` now reports `>=2.0,<3.0` | Consumers pinned `>=1.x,<2.0` will **not** pick this up. Move the pin deliberately. |
| Schema `2026-08-02`, Alembic `0014` | Run migrations. Existing accounts are backfilled to verified, so nobody is locked out. |
| `DB_IDLE_IN_TRANSACTION_TIMEOUT_MS` default `30000` → `60000` (from 1.11.0) | Only deployments that **pin** it — they keep the old value and therefore the bug. Raise above 45s. |

### Fixed — memory capture: four defects that made recall return the wrong things (FR-7)

Reported from a live 1,799-node corpus where recall returned four copies of one already-fixed
bug, two feedback counters, and two content-free labels — nothing a strategy could act on. All
four verified in source before fixing.

- **MEM-IMPACT-IGNORES-SIGNIFICANCE-1** — `get_relevant_memories` (the path feeding the
  Infinity loop) orders **purely by `impact_score DESC`**, and `impact_score` was purely
  graph-derived with no significance term, defaulting to `0.0` without a source event. A
  deliberate `decision` declared `significance: 1.0` scored 0.00 and was never recalled, while
  any captured failure started at 1.5. Impact is now **floored** by the declared policy
  significance — a floor rather than a sum, so a well-connected failure still outranks a
  declared decision but a bare one no longer does. No schema change: `significance` is not a
  column, so it is folded in at write time.
- **MEM-POLICY-KEY-1** — `validate_memory_policy` required `significance`/`base_score` while
  the engine read only `default_significance`, so a policy that *passed validation* had no
  effect and every declared significance fell back to 0.4. The engine now reads the validator's
  keys, with the old key kept as a fallback.
- **MEM-DEDUP-TRACEID-1** — dedup compared raw content, but messages embed the occurrence's
  trace id, so one recurring failure produced N rows and never deduplicated. Now compared on a
  normalised form (identifiers stripped, numbers deliberately kept) over a bounded window.
- **MEM-FORCE-UNGATED-1** — `force=True` skipped the significance gate entirely, so apps could
  not suppress the auto-captured system events at all. An **explicit** policy
  `min_significance` is now honoured for forced captures; a missing key still means force wins.


### Security — plaintext passwords were being written to the execution record ⚠️

`POST /auth/register` and `POST /auth/login` passed `body.model_dump()` as the pipeline's
`input_payload`, which is **persisted on the ExecutionUnit**. Both request bodies carry the
plaintext password, so every registration and every login wrote the user's raw password into
the execution record, where it was also exposed to anything reading trace data.

Both now pass only the non-secret fields. **Pre-existing, not introduced by this release** —
found while changing the register route for FR-6 Phase C. Operators who retain execution
records should consider them to contain plaintext credentials for any period before this
release, and purge or rotate accordingly.

### Changed — `POST /auth/register` returns 202 with no token ⚠️ breaking

FR-6 Phase C. Registration no longer authenticates the caller. It returns a neutral **202**
and sends a verification link; the access token is issued by the new
`POST /auth/verify-email` once the address is confirmed.

**This is what closes the account-enumeration oracle.** The previous 409-on-duplicate could
not be fixed while registration also returned a token, because a duplicate cannot be handed
one — some difference was unavoidable. Now a new address and an already-registered address
produce an **identical** 202: the new one gets a verification mail, the existing one gets a
*"someone tried to register with your address"* notice, and the caller cannot tell which was
sent. The duplicate path also performs equivalent work, so timing does not leak what the
response hides — including under a concurrent-registration race, which is caught and folded
into the same uniform response rather than surfacing as a 409.

**App-side change required:** any client that auto-logs-in from the register response must
switch to a "check your email" flow. There is no token to read anymore.

### Added — `POST /auth/verify-email`

Consumes an address-verification token and issues the access token. Idempotent — following
an already-used link succeeds rather than erroring. Verification tokens use their own
signing domain, distinct from both access and password-reset tokens, so none of the three is
redeemable as another.

### Added — `users.is_verified` / `users.verified_at` (schema `2026-08-02`, Alembic `0014`)

**Existing accounts are backfilled to verified.** They predate verification and were never
given a chance to confirm; leaving them unverified would retroactively mark the entire
current user base unverified and, with login gating enabled, lock all of them out.

### Added — `AINDY_REQUIRE_VERIFIED_LOGIN` (default off)

Refuses login for an unverified address. **Off by default deliberately** — the enumeration
fix does not depend on it, and enabling it is a lockout risk. The check runs *after* the
password so it cannot itself become an oracle. New settings: `AINDY_EMAIL_VERIFY_TTL_HOURS`
(48), `AINDY_EMAIL_VERIFY_URL_TEMPLATE`.

### Added — password recovery: `POST /auth/password/forgot` + `POST /auth/password/reset`

FR-6 items 2+3. A user who forgets their password now has a recovery path; previously the
only route back into an account was a direct `UPDATE users SET hashed_password` against
Postgres.

**Delivery is hybrid.** A registered `email` connector is used when one exists, otherwise
runtime-owned SMTP (`AINDY_SMTP_*`). Both go through the same `outbound.email` capability.

**`/forgot` always returns 200** for a well-formed request, whether or not the email is
registered — anything else is an account-enumeration oracle. The miss path performs
equivalent work so response *timing* does not leak the answer either.

**`/forgot` returns 503 when no email channel is configured.** That discloses a property of
the deployment, identical for every caller, and reveals nothing about any account — so the
uniform-response rule does not apply. A startup warning reports the same thing at boot.

**Rate limited 3/min per IP *and* per email.** Per-IP alone lets a distributed caller pound
one inbox; per-email alone lets one host sweep many addresses. Fails open, so a counter
outage cannot lock users out of recovery.

**Tokens are stateless and single-use by construction.** A reset token pins the user's
`token_version`; consuming it bumps that version, so a replay fails the comparison. No
table, no revocation list, no cleanup job — and any other version movement (logout, password
change, admin invalidation) burns outstanding tokens too.

**Reset tokens are signed with a domain-separated key** derived from the active signing key,
so a reset token cannot verify as an access token — it carries `sub` and `tv`, which would
otherwise make the emailed link a working session. The separation holds both directions and
survives signing-key rotation. New settings: `AINDY_PASSWORD_RESET_TTL_MINUTES` (30),
`AINDY_PASSWORD_RESET_URL_TEMPLATE`.

### Changed — access tokens now declare a `purpose`, and it is enforced ⚠️ invalidates existing sessions

`decode_access_token` previously asked exactly one question — does the signature verify
against a `KeyRing` secret — and examined nothing else. Any other token type signed with the
same key was therefore silently a **valid bearer access token**. This surfaced while scoping
FR-6: a password-reset token carrying `sub` and `tv` is everything the auth path needs, so an
emailed reset link would have *been* a session.

`create_access_token` now stamps `purpose: "access"`, and `decode_access_token` requires it.

**⚠️ Every token issued before this upgrade lacks the claim and will be rejected — all
existing sessions are invalidated and users must log in again.** Tokens expire after 24h
anyway; this brings that forward to the moment of upgrade. Nothing else about the token
format changes.

A wrong-purpose token returns the **same generic 401** as a bad signature, deliberately:
distinguishing them would confirm both that the token is genuine and which account it
belongs to.

This is defence in depth, not FR-6's primary control — non-access tokens will be signed with
a domain-separated derived key and cannot verify here at all. The claim makes "wrong token
type" an explicit failure rather than something every future token type must remember to
prevent on its own.

### Changed — `POST /auth/register` now enforces a minimum password length ⚠️

`register_user` rejects passwords under `MIN_PASSWORD_LENGTH` (8) with **400**. Previously the
floor guarded `POST /auth/password/change` only, which meant that of the paths able to set a
password, the one an *unauthenticated* caller reaches was the unguarded one. A floor applied to
one path is not a floor.

**This is a deliberate tightening on a published package, and it can break a caller.** What it
does **not** do:

- it does **not** invalidate any stored password — existing users are unaffected;
- it does **not** change `POST /auth/login` in any way.

The only affected caller is a registration flow that previously permitted passwords shorter
than 8 characters; those requests now return 400 instead of 201. If you drive registration
programmatically (seeding, fixtures, smoke tests), check the passwords those use.

The check runs before the duplicate-email lookup, so a request that is both short-password and
duplicate-email returns 400 rather than 409 — which also avoids confirming an email is
registered to a caller who supplied an invalid password.

`MIN_PASSWORD_LENGTH` is deliberately not configurable: a security floor an operator can switch
off is not a floor.

## 1.11.0 — 2026-08-01

Minor, not patch: `POST /auth/password/change` is a new public endpoint.

### Fixed — DB-NODUS-BUDGET-1: the DB idle cap now outlives the nodus execution ceiling

`DB_IDLE_IN_TRANSACTION_TIMEOUT_MS` default **30000 → 60000**. Verified against real
PostgreSQL that the flow runner's session is held `idle in transaction` for the *entire*
duration of node execution, while a nodus run may legitimately occupy 45s (30s script +
15s boot allowance). At the old 30s default, a slow-but-in-budget nodus run had its
connection terminated mid-flight — surfacing as `server closed the connection
unexpectedly` → `PendingRollbackError`.

**Operators who pin `DB_IDLE_IN_TRANSACTION_TIMEOUT_MS` explicitly should raise it above
45s**, or above their own `AINDY_NODUS_MAX_EXECUTION_MS` + `AINDY_NODUS_BOOT_ALLOWANCE_MS`
if those are customised. A unit test now derives the ceiling from those constants and
fails if the cap stops clearing it.

The root-cause fix — memory recall no longer opening a transaction on the caller's
session — ships opt-in behind `AINDY_MEMORY_RECALL_OWN_SESSION` (default off) pending
soak.

### Fixed — MCP SDK capped at `mcp<2`

`mcp 2.0.0` removed the 1.x low-level `Server.list_tools()` decorator that `nodus-mcp`
0.1.2 is built on, so `pip install "aindy-runtime[mcp]"` resolved to an SDK that raises
`AttributeError` at server construction. The `[mcp]` extra now specifies
`mcp>=1.0.0,<2`. Lifted when a `nodus-mcp` release targets the 2.x API.

### Added — `POST /auth/password/change` (FR-6 item 1)

Self-service password rotation for an authenticated user. Until now the entire auth surface
was `register` / `login` / `logout` / `admin/invalidate-sessions` — a signed-in user could not
change their own password, and the only way to set one was a direct `UPDATE users SET
hashed_password` against Postgres.

```http
POST /auth/password/change
Authorization: Bearer <jwt>

{"current_password": "…", "new_password": "…"}
```

Bearer-JWT only (a platform API key has no password to rotate). Verifies the current password,
enforces `MIN_PASSWORD_LENGTH` (8) and new-≠-current, then writes the new hash and **bumps
`token_version`**, invalidating every session. A freshly-versioned token is returned in the
same envelope shape as `/auth/login`, so the caller stays signed in while other sessions are
cut and a client can reuse its existing token-store path.

Neither password reaches `input_payload` or the emitted `auth.password.changed` event — both
are trace-logged surfaces.

The forgot/reset half of FR-6 is not included: it needs a token-delivery channel (email), which
is FR-1 connector/egress work.

### Added — `aindy-runtime memory prune-cascade-debris`

One-time cleanup for deployments that ran a version before the RT-MEMTXN-LEAK-1 fix (v1.10.2).
Those deployments accumulated memory nodes that record nothing but the runtime's own embedding
jobs starting — each capture spawning another job and another capture. They are inert once the
cycle is cut, but they pad every recall candidate set and leave a standing embedding backlog for
the sweep to grind through on each boot. On one real stack: **1,912 of 1,970 nodes**.

Scoped by `extra.event_payload.task_name` — the same predicate the fixed capture path uses to
decide what *not* to create — so no user- or app-authored memory can match. Content strings are
never matched on.

```bash
aindy-runtime memory prune-cascade-debris            # report only (default)
aindy-runtime memory prune-cascade-debris --yes      # delete
aindy-runtime memory prune-cascade-debris --yes --batch-size 200
```

Deletes in **committed batches** so a large backlog never becomes one long-running transaction
holding a pooled connection — the failure mode this whole item exists to prevent. Child rows
(history / traces / edges / links) are removed by `ON DELETE CASCADE`, matching the
`sys.v1.memory.delete` contract. PostgreSQL and SQLite; any other dialect is refused rather than
guessed at.

## 1.10.2 — 2026-07-19

Patch. No schema-contract change (stays `2026-07-12.4`). Closes RT-MEMTXN-LEAK-1.

### Fixed — RT-MEMTXN-LEAK-1 (part 3): the capture → job → capture cascade (root cause)

1.10.0 and 1.10.1 each fixed a real transaction-hold bug, but sign-in was still ~42s. A
`py-spy` stack dump against the live container showed why: an **unbounded synchronous
recursion**, not a slow call holding a transaction.

```
submit_async_job                  ← opens its own SessionLocal()
 └ emits EXECUTION_STARTED
    └ capture_system_event_as_memory
       └ MemoryNodeDAO.save       ← commit + refresh = the held SELECT
          └ _enqueue_embedding    ← every new node needs an embedding
             └ submit_async_job   ← recurses
```

Every memory node spawns an async job whose lifecycle event becomes another memory node. Each
level holds the session it opened until the descent below returns, so depth is capped only by
the connection pool — 60 connections each holding **one** `SELECT … FROM memory_nodes WHERE
id = <uuid>` (the `save()` refresh), then a full `pool_timeout` wait for everything after.

**Fixed on three axes:**

- **Cycle cut at the origin** — the runtime's own memory-maintenance jobs
  (`memory.generate_embedding`, `memory.embedding_sweep`) are no longer captured as memory.
- **Depth bound** — new `AINDY/core/memory_capture_guard.py`; `submit_async_job` runs inside
  `async_submit_scope()` and captures are suppressed at submission depth ≥ 2. The outermost
  submission still captures (loop-closure signal preserved); `_execute_job` resets the depth at
  the thread boundary so legitimately chained jobs are unaffected.
- **Dedup repaired** — `_is_duplicate` used `WHERE user_id = :uid`, never true for `NULL`, so
  the global nodes this cascade produced were never deduplicated despite identical content.

Verified end-to-end on a live stack: **login 43.6s → 0.3s, 60 held connections → 0**, with
`/auth/register` and `/auth/login` still returning 201/200.

> **Rule:** a memory capture must never be able to enqueue work whose own lifecycle events are
> capturable. Any capture → job → capture edge is a cycle.

## 1.10.1 — 2026-07-19

Patch. No schema-contract change (stays `2026-07-12.4`).

### Fixed — RT-MEMTXN-LEAK-1 (part 2): the embedding-job connection fan-out

1.10.0 fixed the *recall* read path, which stopped leaked connections from lingering after a
request — but app-side verification showed sign-in was still ~45s. A single `POST /auth/login`
still opened **30+ concurrent** connections that each ran **exactly one** `SELECT memory_nodes
…` and then sat `idle in transaction` (`xact_age_s == idle_s`), exhausting the pool.

Traced to `embedding_jobs.process_embedding_job`: `queue_system_event(… EMBEDDING_STARTED,
required=True)` commits, which **expires** `memory_node`, so reading `memory_node.content`
triggers a **refresh `SELECT memory_nodes`** that opens a *fresh* transaction — and
`generate_embedding()` (the slow embedding API call) then ran with it open. One job is
enqueued **per captured memory**, each on its own session, so one request fanned out to dozens
of concurrently-held connections.

**Fix:** capture the node content into a local, `commit()` to return the connection to the
pool, then embed; the write re-acquires a connection for its fast execution. (The job owns its
session — not request-shared — and the `EMBEDDING_STARTED` event should be durable regardless,
so committing there is correct as well as necessary.)

> **Gotcha worth remembering:** after a commit, touching an ORM attribute silently re-opens a
> transaction (`expire_on_commit`) — never let a slow external call follow such an access.

## 1.10.0 — 2026-07-19

Additive and backward-compatible; no schema-contract change (stays `2026-07-12.4`). Closes
NODUS-WARMPOOL-1 (the durable Nodus cold-start fix) and fixes a HIGH-severity connection-pool
bug that made browser sign-in unusable.

### Fixed — RT-MEMTXN-LEAK-1: memory recall pinned a DB connection during the embedding call

A browser login took ~40s and exceeded the web client's 30s timeout, so a real user could not
sign in. `MemoryNodeDAO.recall()` ran a DB query (`_count_complete_embeddings`, which
autobegins a transaction on the request-shared session) and then made the **synchronous
embedding API call** while that transaction was open — the connection sat `idle in
transaction` for the API's duration. Under the concurrent request fan-out a browser login
triggers, ~60–85 connections piled up and exhausted the pool.

**Fix (reorder, not rollback):** `recall()` now generates the query embedding **before** any DB
query in the method, so the session holds no pooled connection across the ~seconds API call;
the fast DB queries re-acquire one only for their execution. Note we deliberately do **not**
rollback the request-shared session to free its connection — `session.dirty` cannot see
Core-level `db.execute(UPDATE …)` or an outer transaction, so that would discard in-flight
request state.

### Added — NODUS-WARMPOOL-1 Option B: warm worker pool (CLOSES the item)

Nodus executions no longer pay the plugin-stack cold-start (~12s on heavy app profiles) on
every run. All opt-in behind `AINDY_NODUS_WARM_POOL` (default off), with a fresh-subprocess
fallback on any fault — enabling it can never make execution worse than the default.

- **Phase 1 — warm worker.** `nodus_worker.py` refactored so the one-shot entry and the new
  `serve_forever()` share `run_one(payload)`, which rebuilds **every** per-request object, so a
  reused process carries no cross-run state. Length-prefixed JSON framing; new
  `nodus_worker_pool.py` with respawn-on-crash + max-requests recycle
  (`AINDY_NODUS_WARM_MAX_REQUESTS`, default 500) and a cross-platform read timeout.
- **Phase 2 — bounded pool.** Up to `AINDY_NODUS_WARM_POOL_SIZE` (default 4) workers, each
  serving one request at a time, so N executions run concurrently. Saturation waits
  `AINDY_NODUS_WARM_ACQUIRE_TIMEOUT_MS` (default 2000) then spills to a fresh subprocess
  (bounded backpressure — the warm path never blocks unboundedly).
- **Phase 3 — observability + lifecycle.** `pool.stats()` + Prometheus
  (`aindy_nodus_warm_pool_events_total{event}`, `aindy_nodus_warm_pool_workers{state}`);
  `pool.drain(timeout_s)` (stop checkouts → spill, wait for in-flight, kill);
  `pool.prewarm()` pays the plugin load ahead of traffic via a worker `{"__warmup__": true}`
  control request (tool-less scripts still skip the load), kicked in a background thread on
  first use when `AINDY_NODUS_WARM_PREWARM` is on.

### Changed — docs

- `UI_CONTRACT.md` gains an authoritative canonical `/platform/*` route table and the
  runtime-vs-app route ownership line (a UI kit carries runtime/platform routes; app-domain
  paths belong in an app-owned route map).

## 1.9.0 — 2026-07-18

Additive and backward-compatible; no schema-contract change (stays `2026-07-12.4`).
Nodus-native execution reach (app handoff FR-5) plus a Nodus cold-start correctness fix.

### Added — FR-5: native Nodus workflows can reach app logic

A `.nd` run via `run_nodus_workflow` can now invoke app callables through **both** VM
surfaces (previously neither worked from the public entry point):

- **(a) `call_tool` + capability token.** `run_nodus_workflow` gains paired
  `capability_token` + `run_id` params, threaded into flow state as
  `execution_token` / `agent_run_id` (the keys the agent path already uses) so the
  `call_tool` seam is reachable and `execute_tool` enforces the token per tool. The token
  binds to `run_id` + `user_id`, so both are required together. `initial_state`
  (previously dropped) is now merged into flow state.
- **(b) `sys()` + app syscalls.** The worker's `sys()` seam now loads the app plugin
  stack (`dispatch_worker_syscall` → `_ensure_tools_loaded()`, lazy/idempotent) before
  dispatch, so app-registered syscalls resolve instead of returning `"Unknown syscall"`.
  Enforcement is unchanged — each app syscall keeps its declared capability. (Corrected
  diagnosis: apps already register into `SYSCALL_REGISTRY`; the gap was a subprocess
  plugin-load ordering issue, not dispatcher resolution.)

Contract: `NODUS_WORKFLOW_CONTRACT.md` §§8.1–8.2.

### Changed — NODUS-WARMPOOL-1 Option A: worker cold-start off the script budget

The worker's inner `run_source(timeout_ms=)` is now the authoritative *script* clock; the
outer `subprocess.run(timeout=)` is widened to `AINDY_NODUS_MAX_EXECUTION_MS` +
**`AINDY_NODUS_BOOT_ALLOWANCE_MS`** (default 15000). A script overrun trips the inner nodus
timer first (clean "script exceeded {max}ms"); the outer kill becomes a hard safety net for
boot + a hung worker. Fixes app-profile runs that died on the ~12s plugin cold-start rather
than script work. Set `AINDY_NODUS_BOOT_ALLOWANCE_MS=0` to restore the old shared budget.
(Per-run re-boot latency is unchanged — a warm-pool fix, NODUS-WARMPOOL-1 B/C, remains
deferred.)

## 1.8.0 — 2026-07-17

Additive and backward-compatible; all new enforcement/behavior is opt-in and inert by
default. No schema-contract change (stays `2026-07-12.4`). Resolves the four app-side
runtime feature requests (`APP-FR-1..4`); two were already satisfied by prior work.

### Added — FR-1: connector registration hook + capability-enforced outbound I/O

Apps register outbound connectors through a runtime hook instead of a hardcoded `if/elif`
ladder, and every outbound call flows through the same authorization stack `execute_tool`
applies to agent tools.

- **`register_connector(connector_type, handler, *, capability=…)`** in
  `platform_layer/registry.py` (+ `get_connector` / `iter_connectors`,
  `INPROC_CAP_REGISTER_CONNECTOR`, `validate_connector_handler`), symmetric to
  `register_job`. Dispatch via `connector_service.dispatch_connector` returning a normalized
  `{success, result, error[, denied]}` envelope; `ConnectorContext.call(...)` is the
  pre-bound authorized-call helper handed to each connector.
- **`authorized_external_call(...)` + `OutboundCallDenied`** (`external_call_service.py`)
  grow the observability-only `perform_external_call` into a real chokepoint: capability
  recipient/domain allowlist → rate limit → socket-level egress guard → JIT credential
  vaulting (`resolve_secret`) → observability. Denials raise before any network I/O.
- **`outbound_http.outbound_request(...)`** — shared HTTP client with exponential-backoff
  retry and a per-service circuit breaker, routed through the authorized boundary.
- Vacuous until a `CapabilityPolicy` / secret scope / `AINDY_EGRESS_ENFORCEMENT` is
  configured — registering a connector changes routing only. Contract:
  `docs/runtime/CONNECTOR_CONTRACT.md`.

### Added — FR-3: `NEXT_ACTION_DISPATCHED` dispatch-outcome contract

Completes the Deliverable C acting loop with an app-readable record of what the runtime
*did* with a chosen `trigger_execution` (the record-first `NEXT_ACTION_CHOSEN` only said
what it *chose*).

- New un-prefixed ledger event `SystemEventTypes.NEXT_ACTION_DISPATCHED` +
  `emit_next_action_dispatched` + the `DISPATCH_DISPOSITIONS` contract in `core/next_action.py`.
  Every app-sourced `trigger_execution` candidate (once acting is enabled) emits exactly one
  outcome — decision stage (`dispatched` / `declined_no_objective` / `declined_chain_depth`
  / `declined_admission` / `declined_enqueue_error` / `declined_error`) and resolution stage
  from the follow-up job (`followup_executed` / `followup_pending_approval` /
  `followup_create_failed`) — parented to its `NEXT_ACTION_CHOSEN` via `parent_event_id`.
- No schema change (`SystemEvent` already carries `parent_event_id` + JSON `payload`).

### Changed — FR-4 / DOCS-BUCKET-A-1: docs reconciliation + `ERROR_HANDLING_POLICY.md` split

- `ERROR_HANDLING_POLICY.md` split into a **runtime-only** doc (normative repo-agnostic
  Policy Rules + `AINDY/...` implementation, including the runtime's real model-failure story
  via `llm_client` fallback chain + `CircuitBreaker`); app-domain observations pointer to
  `aindy-apps-monolith`. Closes DOCS-BUCKET-A-1 (FR-2 and FR-4 were already satisfied by
  prior work — `register_nodus_workflow` / the Bucket A migration).

### Security

- Pin `setuptools>=83.0.0` (build-system + `[security]` extra) to clear CVE-2026-59890 /
  PYSEC-2026-3447 (packaging-time `FileList` MANIFEST.in glob matching; not runtime-reachable).

### Dependencies

- `nodus-lang` 4.0.5 → 4.1.0 (risk-probed: full nodus unit surface + the version-fragile
  internal couplings verified; no code changes, no new transitive deps). `nltk` 3.9.4 →
  3.10.0. Dev/tooling: `ruff` 0.15.20 → 0.15.22, `typescript` 6.0.3 → 7.0.2, `postcss`
  8.5.16 → 8.5.19.

## 1.7.0 — 2026-07-13

### Added — RTR-4 gap (c): delegation-token-scoped private memory

Backward-compatible and additive; inert unless `AINDY_DELEGATION_PRIVATE_MEMORY` is enabled
(default off). A delegated child run's memory is private to that run.

- **Schema-contract bump `2026-07-12` → `2026-07-12.4`**: a nullable, indexed `owner_run_id`
  UUID on `memory_nodes` (no FK, so it stays additive/startup-reconcilable; `memory_nodes` is
  `create_all`-managed, not alembic-tracked). NULL = tenant-shared (every existing node), so no
  backfill and no behavior change when the flag is off.
- **One boundary, two sides.** A delegate run binds `set_owner_run_id(run.id)` around its
  execution (`mint_token` now carries `parent_run_id` so the token is identifiable). The write
  path stamps `owner_run_id` at the universal `MemoryNodeDAO.save` chokepoint — covering the
  deferred capture path *and* the syscall handler — and the read path (the centralized
  `apply_memory_owner_scope` helper) scopes reads to the same run. A run-private node is visible
  only to reads from that run; tenant-shared (NULL) nodes stay visible to everyone.
- **Fail-open-to-shared** and a `visibility=shared` escape hatch (a delegate publishing upward is
  not private). Never a cross-run or cross-tenant leak (tenant isolation via `user_id` unchanged).
- Preceded by a pure, behavior-preserving refactor that collapsed ~13 duplicated owner/visibility
  filter blocks into the single `apply_memory_owner_scope` helper.

### Changed — NODUS-SYS-SURFACE-1: fail loud on the `std:sys` syscall path

- Idiomatic `import "std:sys"` routes to nodus's in-process 4-syscall stub, **not** the AINDY
  dispatcher; only the bare `sys(...)` builtin reaches `dispatch_syscall`. The stub could not be
  aliased (the VM resolves builtins before host fns), so `nodus_worker._install_std_sys_guard()`
  monkeypatches `syscall_runtime.call_syscall` to fail loud with a "use the bare `sys(...)`
  builtin" error rather than silently no-op. Documented in NODUS_DEVELOPER_GUIDE §3.4.

### Added — ECOGAP-5a: durable timer (scheduled-job registration + downtime misfire policy)

- Per-job **misfire policy + catch-up** for scheduled jobs, so a job whose fire time was missed
  during downtime is handled deterministically instead of silently dropped. Fixed a latent
  registration gap where the real scheduler never registered nodus jobs. Schema-contract bump to
  `2026-07-12.2`, Alembic `0013`.

### Added — ECOGAP-3: provider breadth — embedding SPOF + LLM breadth

- **Embedding provider abstraction** (removes the OpenAI single-point-of-failure for embeddings)
  with a configurable embedding dimension and a `memory reembed` maintenance command; schema-contract
  bump to `2026-07-12.1`. **LLM provider registry** widened (Anthropic / Azure). Note: `Vector(N)`
  dimension is frozen at import; Claude models reject a `temperature` parameter.

### Tests — ECOGAP-6: execution-path coverage

- 26 tests closing the biggest execution-path coverage gap (`worker_loop.py`, worker processes,
  real-Postgres crash-continuation). Test-only; no runtime change.

### Added — DUR-4: FlowHistory canonicalization + fold (Durable Execution; completes ECOGAP-1 Phase 3)

Backward-compatible and additive; the resume repair is opt-in (default off).

- **Schema-contract bump `2026-07-11` → `2026-07-12`** (Alembic `0012`, runtime head `0011` →
  `0012`): a nullable monotonic `sequence_number` on `flow_history` (per `flow_run`) + index
  `ix_flow_history_run_seq`, making the node event-log deterministically ordered and fold-able.
  Populated by the runner writer (`max()+1`; a run's nodes execute sequentially and it continues
  across a resume). Blank-DB-guarded migration; `downgrade` drops both.
- **Folder** (`core/flow_history_fold.py`): `reconstruct_flow_run_state(db, run_id)` rebuilds
  `FlowRun.state` from the ordered rows — the last row's full `input_state` checkpoint with its
  `output_patch` applied only on SUCCESS (shallow merge, parity with the engine).
- **Opt-in resume repair** (`AINDY_DURABLE_FOLD_REPAIR`, default off): on continuation, rebuild a
  lost/torn snapshot from the fold before resuming (the last history row commits before the snapshot
  advance, so it is at least as fresh for the last completed node).
- Verified on real Postgres: column + index materialize, the folder reconstructs across out-of-order
  rows honoring the WAIT-no-apply rule, and Alembic `0012` adds/drops cleanly.
- **This completes ECOGAP-1 Phase 3 (Durable Execution): DUR-1 → DUR-4 all shipped.**

### Added — DUR-3: transparent crash continuation without per-flow declaration (ECOGAP-1 headline)

Backward-compatible; default off preserves current behavior. The ECOGAP-1 Phase 3 headline.

- New opt-in flag **`AINDY_DURABLE_CONTINUATION_ALL`** (default off): when on alongside
  `AINDY_DURABLE_CONTINUATION`, crash continuation covers **all** flows/agents — the per-flow /
  per-agent continuation-safe *declaration* is no longer required, because DUR-1/2/2b/2c make a
  re-run's runtime-mediated effects (memory / syscalls / tools) at-most-once.
- **Opt-out deny-list** for the residual risk: `mark_flow_continuation_unsafe` /
  `mark_agent_type_continuation_unsafe` exclude a flow/agent whose nodes have raw un-mediated side
  effects (a direct external call / a write outside the effect boundary) the runtime cannot dedup.
- Default off keeps the exact current behavior (declaration required). Staged: ship opt-in, flip
  the default after soak.

### Added — DUR-2c: gate immediate in-subprocess memory writes (Durable Execution)

Backward-compatible; only active for an (opt-in `AINDY_DURABLE_CONTINUATION`) continued run or
under `AINDY_MEMORY_IDEMPOTENCY`. Closes the last effect-reach hole before DUR-3.

- `remember()`, `record_outcome()`, `share()` are `AINDYMemoryBridge` methods that write
  **immediately, in-subprocess, via a direct DAO** — they bypass the deferred list DUR-1 gates,
  so a continuation re-run would double-write them (a duplicate memory node for `remember()`).
- `AINDYMemoryBridge` gains a `run_scope` + a `_gate()` helper that dedups `remember` and
  `record_outcome` through the shared effect ledger, keyed content-independently on
  `(run_scope, per-action ordinal)` with **cached-result replay** — a re-run's `remember()`
  returns the *original* node id instead of creating a duplicate. `share` is left ungated
  (setting an existing node to `shared` is naturally idempotent).
- The per-(run, segment) scope is threaded into the subprocess payload (`effect_scope`).
- Verified on real Postgres: a re-run's `remember()` replays the same id (1 node, not 2); without
  the signal it does not dedup.
- **All runtime-mediated effects on a continued run are now at-most-once** (deferred + immediate
  memory, syscalls, tools, parent + subprocess); only raw un-mediated node side effects remain.

### Added — DUR-2b: subprocess propagation + stable per-segment scope (Durable Execution)

Backward-compatible; only active for an (opt-in `AINDY_DURABLE_CONTINUATION`) continued run.
Makes the agent / nodus-subprocess continuation path fully at-most-once — the prerequisite for
a safe DUR-3.

- **Subprocess propagation.** The DUR-2 per-run at-most-once signal is a contextvar and cannot
  cross the nodus worker subprocess. The parent now writes `durable_effects` into the worker
  payload and the worker re-establishes `durable_effects_scope()` around `run_source`, so
  in-subprocess `sys()`/`call_tool()` effect gates dedup declaration-free.
- **Stable per-segment memory scope** (also a correctness fix): all segments of a nodus_vm agent
  run share the run's `execution_unit_id` (`correlation_id`) and run through the one constant
  `nodus.execute` node, so the DUR-1 memory-dedup scope would **collide across segments** once the
  gate is on. `_run_agent_segment_flow` now threads a per-segment `__effect_scope`
  (`agent_plan_seg<N>`) that the node handler appends, keeping each segment's scope distinct and
  re-run-stable. (Latent — agent memory gating is only reachable behind `AINDY_DURABLE_CONTINUATION`
  + a continuation-safe agent type — but fixed before DUR-3 can enable it.)
- Verified on real Postgres: two segments writing at the same ordinal under the shared run eu no
  longer collide, and a segment re-run dedups.

### Added — DUR-2: per-run at-most-once signal (Durable Execution / ECOGAP-1 Phase 3)

Backward-compatible; the signal is only set by the (opt-in `AINDY_DURABLE_CONTINUATION`)
crash-continuation drivers. Makes a continued run's effects dedup **without** any per-tool or
per-syscall `EXACTLY_ONCE` declaration.

- **`kernel/effect_ledger.durable_effects_scope()` / `durable_effects_active()`** — a contextvar
  marking the current execution context as at-most-once.
- **All three effect-boundary chokepoints honor it** (memory `_apply_deferred_memory_writes`,
  the syscall dispatcher gate, and tool `execute_tool`): inside the scope they dedup regardless of
  the per-effect `execution_guarantee` or the per-effect master flag.
- **Both continuation drivers set the scope** around the re-drive (`flow_continuation` wraps
  `runner.resume`; `agent_continuation` wraps the resume callback).
- Verified on real Postgres: with `AINDY_MEMORY_IDEMPOTENCY` off, a re-applied write inside the
  scope dedups (1 node) and outside it does not (2 nodes).
- **Honest reach:** a contextvar covers parent-side + in-process effects, not a nodus worker
  subprocess; and the agent-segment path needs a stable per-segment scope. Both are DUR-2b. The
  flow continuation path (dominant parent-side memory writes) is fully covered.

### Added — DUR-1: memory-effect idempotency boundary (Durable Execution / ECOGAP-1 Phase 3)

Backward-compatible; inert unless `AINDY_MEMORY_IDEMPOTENCY` is enabled (default off). The
keystone of the reframed ECOGAP-1 Phase 3 (`docs/runtime/DURABLE_EXECUTION_PROGRAM.md`).

- **Deferred memory writes are now dedup-guarded** through the shared MEB `EffectRecord` ledger
  at `nodus_runtime_adapter._apply_deferred_memory_writes` (both `memory.write` and `remember`
  kinds). A continuation re-run of the same node no longer persists a duplicate memory node.
- **Keyed on position identity — (run, node/segment, ordinal) — never content**, so a re-run
  dedups even when content carries a fresh uuid/timestamp, and two distinct writes never collapse.
  The per-node discriminator (`effect_scope`, the flow node name threaded via
  `execute_nodus_runtime`) is required for correctness: flow nodes share the run's
  `execution_unit_id`, so without it two siblings would collide on ordinal 0.
- A ledger failure degrades to at-least-once; a failed write leaves the slot reclaimable.
- Standalone win: dedups deferred memory writes on *any* retry, not only crash continuation.
- Verified on real Postgres (re-run dedups; sibling node at same ordinal doesn't collide;
  distinct ordinals don't collapse).

### Added — MEB-2b hardening: raw IP-literal egress + fail-closed secrets

Backward-compatible; both surfaces opt-in / inert by default.

- **Raw IP-literal connects are now covered.** `platform_layer/egress_guard.py` also wraps
  `socket.socket.connect`/`connect_ex`: under an active egress allowlist, a connect to an IP
  the caller did not obtain from an *allowed* `getaddrinfo` (tracked per-context) is denied —
  closing the raw-`socket.connect((ip, port))` bypass that skips DNS. Inert outside a scoped
  tool call.
- **`resolve_secret` fail-closed option.** `AINDY_SECRET_FAIL_CLOSED=true` denies any secret
  with no registered scope (default off preserves the dev-convenience fail-open).
- Remaining honest limit (intentionally not closed in-process): a resolve/connect on a thread
  that doesn't inherit the contextvar still escapes the scope — the sandbox `--network none`
  path is the real fix.

### Added — MEB-1: memory.write EXACTLY_ONCE + gate scope relaxation

Backward-compatible; inert unless `AINDY_SYSCALL_IDEMPOTENCY` is enabled (default off).

- **`sys.v1.memory.write` now declares `execution_guarantee="EXACTLY_ONCE"`** — the first
  syscall to opt into the idempotency gate. A retried flow step re-writing the same node in
  the same run scope replays the cached node instead of persisting a duplicate. The handler's
  return dict is JSON-safe, so the gate caches it as JSONB for replay.
- **Gate scope predicate widened** (`_is_uuid` → `_gate_scope_engaged`): the gate now fires
  for a prefixed run id whose tail is a UUID (`run_<uuid>`, `flow:<uuid>`), not only a bare
  UUID. Safe because the scope is only hashed into the `action_id`, never cast to a DB UUID
  column (the EU-PK cast that motivated the original guard was removed in MEB-1b).
- Verified on real Postgres: two identical `memory.write` dispatches persist ONE node and the
  retry replays it (`test_memory_write_exactly_once_e2e`, Integration job).

### Added — MEB-3b: EffectRecord tenant/session attribution (Mediated Effect Boundary)

Completes the MEB program. Backward-compatible and additive; attribution/audit only.

- **Schema-contract bump `2026-07-08` → `2026-07-11`** (Alembic `0011`, runtime head
  `0010` → `0011`): two nullable columns on `effect_records`, `tenant_id` and `session_id`.
  Blank-DB-guarded and idempotent; `downgrade` drops both.
- **Attribution writer** (`kernel/effect_ledger.py`): `resolve_effect_record` takes optional
  `tenant_id`/`session_id` (persisted on the row, **never folded into the `action_id` dedup
  hash**) with a per-field fallback to an ambient `set_effect_attribution` contextvar. A
  replayed action keeps the FIRST writer's attribution.
- **Populated at both effect-boundary chokepoints:** the syscall dispatcher gate and the agent
  tool path attribute the tenant (`== user_id`); the multi-tenant MCP `auth_hook` additionally
  stashes the resolved identity + session id ambiently.
- PG-verified: columns materialize via `create_all`, the writer round-trips explicit + contextvar
  attribution, replay preserves the first writer, and Alembic `0011` adds/drops cleanly.

### Added — MEB-0: tool-path effect boundary (agent tool idempotency)

Backward-compatible; inert by default. The keystone of the Mediated Effect Boundary program —
the first place agent tool calls (which bypass the syscall dispatcher entirely) get an
at-most-once guard, resolving the real half of IDEM-10.

- Agent `execute_tool` now resolves an `EffectRecord` through the shared kernel effect ledger,
  keyed on position identity `(run, tool, ordinal)`, so a retried/continued tool call replays
  the cached result instead of re-executing the effect. No schema change; no syscall declares it.

### Added — `sys.v1.memory.delete` — hard, syscall-only, tenant-scoped delete (MEM-DELETE-1)

- New syscall with a **dedicated `memory.delete` capability scope** (NOT granted by
  `memory.write`): hard, node-id, tenant-scoped, idempotent delete with DB `ON DELETE CASCADE`
  across history / traces / edges / links. Bumped `SYSCALL_REGISTRY_MIN_COUNT` and the stable-syscall
  set. Verified on real Postgres (isolation + cascade + idempotency). `client.memory.delete` is the
  SDK consumer. REST route / audit event / bulk / soft-delete deferred.

### Added — `aindy-runtime bootstrap-schema` CLI (APP-DEPLOY-1)

- Builds the runtime-owned tables and stamps the Alembic head from the packaged
  `RUNTIME_ALEMBIC_HEAD_REVISION` constant (the `alembic/` scripts dir is not shipped in the
  wheel). `memory_nodes` is runtime-owned and create_all-managed. Note: JSONB is Postgres-only and
  pgvector requires `CREATE EXTENSION`.

---

## 1.6.2 — 2026-07-09

Backward-compatible, opt-in. Closes the last open Infinity loop item — the runtime can
now *act* on a post-execution Next-Action decision (previously record-only) — plus a
verified-scope docs correction for ECOGAP-4. No schema change; no new syscall or
SystemEventType; no breaking changes to any stable surface. Satisfies
`aindy-runtime>=1.5.3,<2.0`.

### Added — Deliverable C: act on NextAction (INFINITY-RUNTIME-1)

Gap 4 shipped record-first (emit `NEXT_ACTION_CHOSEN`, take no action). This adds the
bounded acting half, **opt-in behind `AINDY_NEXT_ACTION_ACTING` (default off)**.

- **Bounded follow-up dispatch** (`core/next_action_dispatch.py`): when an **app-sourced**
  completion-hook decision is `trigger_execution` with an objective, the runtime dispatches
  ONE follow-up run via the async job `agent.next_action_followup` → `create_run` → (if
  auto-approved) `execute_run`. Wired into `_emit_agent_next_action` after the record emit (#213).
- **Rails reused:** the approval gate is structurally preserved — a `pending_approval`
  follow-up is left for a human, never force-executed; capability preflight applies; admission
  is bounded by `count_active_executions`.
- **One net-new rail:** a chain-depth cap (`parent_run_id` hops, `AINDY_NEXT_ACTION_MAX_CHAIN`,
  default 3) so a hook that always returns `trigger_execution` cannot self-perpetuate.
- **Never acts on a runtime-default decision** (`trigger_execution` is never a runtime default,
  plus an explicit non-default `source` guard). Agent runs only — async/flow completion paths
  have no NextAction seam.

### Docs

- **ECOGAP-4 verified-scope correction** (#212): recorded the source-audited built-but-inert
  state of the G4a egress/secret-broker scaffolding and G4b's out-of-tree MCP/A2A adapters,
  with reopen triggers — no code change.

### Compatibility

- No breaking changes to stable surfaces; `aindy-sdk` / `aindy-ui-kit` window unchanged.
- **App follow-up (opt-in):** to let the runtime close the Infinity loop autonomously, set
  `AINDY_NEXT_ACTION_ACTING=true` after soak and have the completion hook return a
  `trigger_execution` decision carrying `{"args": {"objective": "..."}}`.

---

## 1.6.1 — 2026-07-09

Backward-compatible. A fix that restores a silently-dead behavior, plus the first
increments of event-sourced durable execution (all opt-in, default off). No schema
change; no breaking changes to any stable surface. Satisfies `aindy-runtime>=1.5.3,<2.0`.

### Fixed

- **First-party agent-completion hooks were unusable — post-completion enforcement
  silently dead (INFINITY-COMPLETION-HOOK-BOUNDARY-1).** `run_agent_completion_hooks`
  sanitized the hook context (dropping `db`, redacting the `run` ORM) and subprocess-isolated
  the hook, so a first-party `handle_agent_run_completed` received `db=None` + a run with no
  id and no-op'd — killing the app-side Infinity loop's post-agent-completion trigger. **Not
  a 1.6.0 regression:** the sanitizer has been present since v1.0.0; INFINITY-RUNTIME-1 Gap 4
  (1.6.0) merely started *consuming* the hook's return, making it visible. Fix
  (boundary-preserving): the completion-hook context now carries `run_id` (a string that
  survives the sanitizer) and `agent_completion_hook` runs in-process — a first-party hook
  re-fetches the run by id with its own session; the runtime still never leaks a db/session/ORM
  handle across the boundary (#209).

### Added — ECOGAP-1: transparent crash continuation (Phase 1 + 2 + 2a)

All opt-in behind `AINDY_DURABLE_CONTINUATION` (default off), startup-only,
idempotent-gated. On restart a run stranded mid-execution is re-driven from its last
committed checkpoint instead of failed.

- **Phase 1 — flow-level** (`core/flow_continuation.py`): re-drive a stranded non-waiting
  `running`/`executing` FlowRun from `current_node`/`state` via `PersistentFlowRunner.resume()`;
  per-flow `mark_flow_continuation_safe`; crash-loop dead-letter (#206).
- **Phase 2 — nodus_vm agent** (`core/agent_continuation.py`): re-drive a crashed agent run
  from its last completed segment; per-agent-type `mark_agent_type_continuation_safe` (#207).
- **Phase 2a — per-step granularity** (`AINDY_DURABLE_STEP_GRANULARITY`, default off): each
  agent tool step becomes its own segment so continuation resumes at step granularity (#208).

### Compatibility

- No breaking changes to stable surfaces; `aindy-sdk` / `aindy-ui-kit` window unchanged.
- **App follow-up:** `handle_agent_run_completed` should re-fetch the run by `run_id` with its
  own `SessionLocal` (it no longer receives a usable `run`/`db` — by design).

---

## 1.6.0 — 2026-07-08

Large, **fully backward-compatible** feature release: agent-framework security
hardening, the Infinity learning-loop closure, and seven runtime-roadmap items.
No breaking changes to any stable surface — all new enum values, syscalls, events,
and config flags are additive, and every behavior change ships **opt-in / default
off**. Satisfies the apps requirement `aindy-runtime>=1.5.3,<2.0`.

### Added — Agent framework hardening (AGENT-HARDEN-1..10)

- **Operator cancel / emergency stop** — `sys.v1.agent.cancel` + terminal
  `AgentRunStatus.CANCELLED`, cooperative check at VM segment boundaries (#165).
- **Keyed capability-token integrity** — `token_hash` is now HMAC-SHA256 keyed on
  the KeyRing secret (was unkeyed SHA-256); active+previous verify (#166).
- **Compensating-undo engine** — `SyscallEntry.compensate` hook + append-only
  `effect_reversals` table + `sys.v1.agent.undo` (Alembic 0008) (#168).
- **Effect simulation / dry-run** — shadow `call_tool` seam + `sys.v1.agent.simulate`
  + virtual-tool rehearsal environment (#170, #171, #172).
- **LLM provider fallback chain** — `FallbackLLMClient` + provider-chain resolution (#167).
- **Verifier stage** — per-step post-condition check; fail → `VERIFY_FAILED` + rollback (#169).
- **Per-capability policy** — recipient/domain allowlists + rate limits (#173, #185).
- **Secrets broker** — JIT capability-scoped secret resolution (Env/File/Vault/Chain) (#187, #188).
- **Signed plugin bundles + SBOM** — Ed25519 detached signatures + trust registry
  + profile enforcement (#189, #190).
- **Contract tests** — respx recorded cassettes for the OpenAI/DeepSeek boundaries (#186).

### Added — Infinity learning-loop closure (INFINITY-RUNTIME-1, all five gaps)

- Per-run `SCORE_COMPUTED` execution record (#194); recall→planning link +
  `RECALL_USED` (#195); async jobs join the loop, opt-in `AINDY_ASYNC_JOB_LOOP_CLOSURE` (#196);
  Next-Action engine + `NEXT_ACTION_CHOSEN`, record-first (#197); tenant-scoped
  aggregate syscall `sys.v1.observability.support_metrics` (#198).

### Added — Runtime roadmap (RTR)

- **RTR-1** — `register_nodus_workflow` VM-backed agent path; dropped the dead
  `NodusTraceEvent` trace path (Alembic 0009) (#192).
- **RTR-3** — AgentRun↔FlowRun status canonicalization: `FlowRunStatus` gains
  `EXECUTING`/`SUCCESS`, `AgentRunStatus` gains `WAITING`; single-source
  classification helpers; stuck-run no-op recovery gap closed across six
  reconcilers; `ix_agent_runs_flow_run_id` (Alembic 0010) (#199).
- **RTR-4** — per-delegate capability narrowing (least-privilege, active by
  default) + opt-in delegation handshake `AINDY_DELEGATION_HANDSHAKE`
  (`AWAITING_DELEGATION`, `respond_to_delegation`) (#200).
- **RTR-6** — first-class `reasoning.signal` at the memory-capture layer (#201).
- **RTR-7** — execution-graph endpoint falls back to the runtime
  `event_trace_service` when app `rippletrace_*` symbols are absent (#202).
- **RTR-2** — production defaults to `EXECUTION_MODE=distributed` (fail-fast, via
  `config.resolve_execution_mode()`); thread-mode orphaned-job recovery at startup (#203).
- **RTR-5** — runtime-driven autonomous execute-window `run_execute_window`
  (bounded trigger→plan→execute), opt-in `AINDY_AUTONOMOUS_EXECUTE_WINDOW`;
  new `agent.autonomous_window` job + `AUTONOMY_WINDOW` event (#204).

### Added — SDK surface

- `sys.v1.execution.get` execution-introspection syscall (#164).
- **SDK-SYSCALL-GRANT-1** — `/platform/syscall` now grants the requested
  syscall's own capability (least-privilege, one cap/dispatch); `flow.run`
  grantable via `flow.execute` scope; new `event.emit` scope (#193).

### Changed

- `SYSCALL_REGISTRY_MIN_COUNT` raised to 22 (new agent/observability syscalls).
- New `SystemEventTypes` (additive): `RECALL_USED`, `SCORE_COMPUTED`,
  `NEXT_ACTION_CHOSEN`, `REASONING_SIGNAL`, `AUTONOMY_WINDOW`.
- New opt-in config flags, all **default off**: `AINDY_PLANNER_MEMORY_INJECTION`,
  `AINDY_ASYNC_JOB_LOOP_CLOSURE`, `AINDY_DELEGATION_HANDSHAKE`,
  `AINDY_AUTONOMOUS_EXECUTE_WINDOW` (+ `AINDY_AUTONOMOUS_MAX_ITERATIONS` /
  `_MAX_ACTIVE_RUNS` / `_COOLDOWN_SECONDS`).
- Schema contract version `2026-07-05` → `2026-07-08` (additive: `effect_reversals`
  table, `agent_runs.flow_run_id` index; `nodus_trace_events` dropped). Alembic
  chain extended to `0010`.
- Dependency bumps (redis, click, ruff, tzlocal, charset-normalizer, and platform
  dev deps).

### Compatibility

- No breaking changes to stable surfaces. `aindy-sdk` / `aindy-ui-kit`
  compatibility window unchanged; recommended requirement remains `>=1.0,<2.0`.

---

## 1.5.3 — 2026-07-05

### Fixed

- **Idempotency gate cast a run-scoped `execution_unit_id` to UUID and poisoned the transaction (#157).**
  The syscall dispatcher's idempotency gate looked up `ExecutionUnit.id` (a UUID column) using the
  raw `execution_unit_id`. On the `nodus_vm` resume path that id is run-scoped (`run_<uuid>`, also
  carried as the agent trace/correlation id), so PostgreSQL rejected the cast with
  `InvalidTextRepresentation`. The error was caught and logged as "lookup skipped", but the psycopg2
  transaction was already aborted — the subsequent `INSERT INTO flow_runs` then failed with
  `InFailedSqlTransaction`, the segment chain aborted, and the run never reached a terminal state
  (exposed once #152 unmasked it in 1.5.2; the poisoned session also cascaded into downstream 401s).
  The gate now (1) only issues the ExecutionUnit lookup when `execution_unit_id` parses as a bare
  UUID — a non-UUID id can never match the UUID primary key, so it short-circuits to `AT_LEAST_ONCE`
  without querying — and (2) runs the lookup inside a `SAVEPOINT` with an explicit rollback so any
  failure is contained and never leaves an aborted transaction on the pooled connection. This aligns
  the gate with the `_coerce_uuid`-guarded lookups already used throughout `execution_unit_service`.
  Regressions: `test_gate_skips_lookup_for_run_scoped_non_uuid_eu_id`,
  `test_gate_opens_lookup_for_valid_uuid_eu_id`.

---

## 1.5.2 — 2026-07-05

### Fixed

- **RTR-1 `nodus_vm` resume still tripped the ExecutionContract guard — real fix (#152, reopened).**
  The 1.5.1 change activated the async-execution context around the resume callback, which
  covers the flow runner's own `execution.started`. But when a resumed segment runs a nested
  `ExecutionPipeline` (e.g. an app tool invoked via the `call_tool` seam), the pipeline emitted
  its **own** `execution.started` *before* marking itself active (`is_pipeline_active()` was set
  one line too late), so with no ambient pipeline/async context the ExecutionContract guard
  raised. `_safe_emit_event` swallowed the error, but on PostgreSQL the failed `INSERT` had
  already aborted the transaction, cascading into `InFailedSqlTransaction` on every later query
  (masked on SQLite, which does not poison the session the same way). `ExecutionPipeline.run()`
  now calls `_safe_set_pipeline_active()` **before** emitting its own `execution.started`, making
  every pipeline self-consistent — its first event passes the guard independent of ambient state.
  Regression: `test_pipeline_active_set_before_own_execution_started`.

---

## 1.5.1 — 2026-07-04

### Fixed

- **RTR-1 `nodus_vm` mid-plan resume ran outside an execution context (#152).** The
  scheduler-driven resume callback (event notify, resume watchdog, or cross-restart
  rehydration) ran the resumed segment with no `ExecutionPipeline` wrapper, so
  `is_pipeline_active()` was `False` for the whole segment and the flow runner's
  `execution.started` (and other `execution.*` events) tripped the ExecutionContract
  guard under `ENFORCE_EXECUTION_CONTRACT=True`, stranding the run at `executing`. The
  resume callback now activates the async-execution context — the same signal the flow
  runner uses for background execution — around the resumed chain, mirroring the context
  the initial run inherits from the request pipeline. Surfaced by live-Postgres
  execute-to-completion validation in `aindy-apps-monolith`.

---

## 1.5.0 — 2026-07-04

### Added

- **RTR-1: opt-in VM-backed agent execution (`nodus_vm` backend).** Set
  `AINDY_AGENT_EXECUTION_BACKEND=nodus_vm` to run agent plans by compiling them into
  native Nodus `workflow {}` constructs executed through the VM — tools called via a
  capability-enforced `call_tool` seam — instead of the static `AGENT_FLOW` Python
  DAG. The path reproduces AGENT_FLOW's execution model (per-step **retry** with
  risk-based attempt budgets and a non-transient short-circuit; **halt-on-first-failure**)
  and adds **durable mid-plan WAIT/RESUME**: a plan may carry
  `{"wait_for": "<event.type>"}` steps that park the run (new `AgentRun.status="waiting"`)
  until the event is published. Waiting runs are **durable** — they survive a process
  restart (re-registered at startup by `rehydrate_waiting_agent_runs`) and capability-token
  TTL expiry (refreshed on resume). Release a waiting run via `resume_agent_run_runtime`
  → `publish_event`. **Opt-in and non-default** — `AGENT_FLOW` remains the default until
  broader soak completes. Validated end-to-end on PostgreSQL: backend parity, retry/halt,
  wait→resume, real scheduler-driven resume, and cross-restart rehydration.
  (Phases 2a–2e + parity/soak; `docs/runtime/NODUS_WORKFLOW_CONTRACT.md`, `TECH_DEBT.md` RTR-1.)
- **`AINDY_AGENT_WAIT_BEFORE_HIGH_RISK`** setting (default `false`) — on the `nodus_vm`
  backend, inserts a human-approval WAIT step (`agent.approval.granted`) before the first
  high-risk step so the run pauses for approval before a risky action.
- **`runtime.selftest`** diagnostic tool — verifies the agent tool-execution path end to
  end; capability-wired and executable but excluded from the planner catalog.
- `register_nodus_workflow` surface + `nodus_workflows` source table with boot rehydration
  and run-by-name (RTR-1 Phase 1).

### Changed

- Schema contract version `2026-07-04`: new nullable `agent_runs.wait_state` JSONB column
  (Alembic revision `0007`) carrying the durable WAIT descriptor.
- `execute_tool` now ensures the runtime agent defaults on load, so runtime-native tools
  (`memory.read` / `memory.write`) resolve in **every** process that executes a tool —
  including the `nodus_worker` subprocess (previously "Tool not found" there).
- **Dependency updates:** `openai` 2.44.0, `uvicorn` 0.49.0, `fastapi` 0.138.1,
  `sqlalchemy` 2.0.51, native memory scorer migrated to `pyo3` 0.29 (Bound API), platform
  `typescript` 6, `vite` 6.4.3 + `react-router-dom` 6.30.4 (security, minimal), plus
  numerous minor/patch bumps; added npm/cargo Dependabot coverage and a documented
  `nltk` pip-audit exemption.

### Docs

- Evidence-backed Runtime Roadmap (`RTR-*`) backlog and RTR-1 design/contract docs.
- `DATA_MODEL_MAP.md` relocated as a runtime-scoped doc; Bucket-A runtime docs authored/
  corrected (`INVARIANTS`, `MEMORY_BRIDGE_CONTRACT`).

---

## 1.4.3 — 2026-06-27

### Fixed

- **Agent planner is no longer broken on Linux/Docker deployments (PLANNER-SUBPROC-1).**
  First-party-app run-tool providers and planner-context providers were routed
  through an isolated subprocess (`registry._maybe_wrap_runtime_callback`). Those
  handlers read live in-process registration state (the agent `TOOL_REGISTRY`, the
  planner context) populated during app bootstrap, which a bare subprocess cannot
  reconstruct: its cwd is the read-only site-packages dir, so `load_plugins()`
  finds no app manifest and returns zero tools. The planner then failed with
  `Runtime-local planner backend requires at least one registered tool`, so
  `POST /apps/agent/run` returned 500 on Linux. It was masked in local dev because
  Windows resolves the manifest. These two registry-state-dependent surfaces now
  run **in-process** (`_STATEFUL_IN_PROCESS_CALLBACK_SURFACES` in
  `AINDY/platform_layer/registry.py`); self-contained surfaces (startup hooks,
  capability providers, trigger evaluators) keep subprocess isolation. The same
  class of bug also affected app-provided trigger evaluators (silent defer);
  those remain isolated and are tracked for a follow-up if they grow in-process
  state dependencies. Verified against a Linux container reproduction
  (`python:3.11-slim`, non-editable site-packages install) before/after.

## 1.4.2 — 2026-06-27

### Fixed

- **Memory writes no longer default to a rejected `node_type` (MEM-NODETYPE-1).**
  Every `memory.write` path defaulted `node_type="execution"`, but
  `VALID_NODE_TYPES` (`{decision, outcome, insight, relationship}`) omits it, so the
  `before_insert`/`before_update` validator raised `ValueError` on every default
  write — blocking the execute half of the `runtime_local` planner loop (which
  almost always plans a memory write first). In the script paths the rejected save
  was swallowed (`logger.warning` + `continue` / `return None`), so the script
  reported completion while the node silently vanished. All eight write-path
  defaults now use `"insight"` (the scorer's fallback, so a defaulted write ranks
  identically to an untyped one): the syscall handler (`syscall_registry.py`),
  `NodusMemoryBuiltins.write`, `DeferredMemoryBuiltins.write` + `_remember_factory`
  (`nodus_worker.py`), `_apply_deferred_memory_writes` (`nodus_runtime_adapter.py`),
  `AINDYMemoryBridge.remember` (`nodus/runtime/memory_bridge.py`), and the extension
  memory ABI (`extension_runtime_api.py`, `extension_worker.py`). A tree-wide sweep
  confirms no `"execution"` node_type default remains. Verified execute-to-completion
  against real PostgreSQL (`tests/integration/test_planner_loop_execute_to_completion.py`).
  `memory_persistence.py` is untouched, so the schema contract version is unchanged.

## 1.4.1 — 2026-06-24

### Fixed

- **Background leadership is now enforced (LEASE-1).** The `distributed-api`,
  `distributed-worker`, and `hostile-third-party` profiles advertise
  `background_leadership_mode: "lease-elected"` but the runtime self-elected
  locally — every replica ran its own scheduler. Leadership is now decided by an
  atomic lease on `background_task_leases` (`AINDY/platform_layer/leadership.py`)
  with a `BackgroundLeadershipElector` that renews on a heartbeat, fails over to a
  standby within one TTL of leader death, and stands a demoted leader down to
  prevent split-brain. `single-instance` keeps its local-boolean `in-process`
  guard. New tunables: `AINDY_BACKGROUND_LEASE_TTL_SECONDS` (default 60),
  `AINDY_BACKGROUND_LEASE_HEARTBEAT_SECONDS` (default 20). The
  `task_is_background_leader` / `task_background_lease_name` observability symbols
  are now registered and reflect real lease state.

## 1.4.0 — 2026-06-20

### Added

- **Automation logs routes** (`AINDY/routes/automation_router.py`): `GET /automation/logs` and
  `POST /automation/logs` served; closes OPER-DEFER-002. Automation tab live in Platform UI.

- **Flow strategies route** (`AINDY/routes/platform_router.py`): `GET /platform/flows/strategies`
  served; closes OPER-DEFER-001. Strategies tab live in Platform UI.

- **Agent registration API and startup seed** (`AINDY/routes/agent_router.py`, `AINDY/startup.py`):
  Agent Registry screen now populates on first boot; empty-state placeholder shown when no agents
  registered.

- **System Observability view** (Platform UI): Execution console with connected apps, domain health,
  execution pipeline stats, and registry counts.

- **Inline approve/reject in agent plan detail panel** (Platform UI): Approve or reject a pending
  agent run directly from the detail panel without navigating to a separate screen.

### Fixed

- **starlette 1.0.1 → 1.3.1**: Resolves 4 CVEs (CVE-2026-48817, CVE-2026-48818, CVE-2026-54282,
  CVE-2026-54283).

- **pydantic-settings 2.11.0 → 2.14.2**: Resolves GHSA-4xgf-cpjx-pc3j (symlink traversal in
  `NestedSecretsSettingsSource`; not exercised by this codebase).

- **nodus-lang 4.0.3 → 4.0.5**: Picks up `identity.session_id()` child-VM propagation fix (4.0.4)
  and retry trace bleed suppression (4.0.4). No code changes required.

- **FastAPI 0.137 `_IncludedRouter` compatibility** (`AINDY/core/route_execution_guard.py`):
  `include_router()` now wraps sub-routers lazily; guard updated to walk `_iter_api_routes()` and
  handle `_IncludedRouter` in route enumeration and tests.

- **`register_syscall()` docstring** (`AINDY/kernel/syscall_registry.py`): Corrected misleading
  "overwrites" claim — same-handler re-registration is a no-op; different-handler raises
  `ValueError` by design.

- **Agent console 429 and detail panel shape mismatch** (Platform UI): Retry backoff on approve;
  response shape aligned with list endpoint.

- **`require_execution_context` bypass for admin routes**: Admin router exempted from execution
  contract to fix Users tab 500.

### Dependencies bumped

- fastapi 0.135.0 → 0.137.1
- idna 3.15 → 3.18
- click 8.3.0 → 8.4.1
- tqdm 4.67.1 → 4.68.2
- redis 5.0.4 → 8.0.0
- joblib 1.5.2 → 1.5.3
- pendulum 3.1.0 → 3.2.0

---

## 1.3.1 — 2026-06-13

### Fixed

- **`sys.v1.job.submit` syscall crash** (`AINDY/kernel/syscall_registry.py`):
  `_handle_job_submit` was passing `db=external_db` to `submit_async_job()`, which does
  not accept a `db` keyword argument. The stale variable and bad kwarg are removed.
  Surfaced during the first live-stack run via the OpenClaw schedule branch.

- **OpenClaw runner — live-stack bootstrap incompatibilities** (`examples/openclaw/`):
  Six issues found and fixed during the first end-to-end pass against a live Postgres stack:
  - `ingest_memory_node` was called but never existed; replaced with `MemoryNodeDAO.save_at_path()`.
  - `node_type` values `soul`/`identity`/`context` are not valid memory node types; all mapped to `insight`.
  - `'demo-user'` string fails the `memory_nodes.user_id` FK constraint; `_ensure_live_user()` now creates or reuses a real DB user (`openclaw-demo@aindy.local`).
  - `user_id=""` in `tool_recall_memory` returned zero results; `_current_user_id` module variable is now set at bootstrap time.
  - `dispatch_syscall` inferred capability `memory.search` but `sys.v1.memory.search` requires `memory.read`; explicit `capability="memory.read"` added to the recall call.
  - `node_type='conversation'` in `openclaw_agent.nd` is invalid; changed to `insight`.

---

## 1.3.0 — 2026-06-12

### Added

- **`aindy-runtime init`** — new CLI scaffold command. Writes four files to the target
  directory from a single command, closing the operator onboarding gap found during the
  1.2.0 live walkthrough:
  - `AINDY/.env` — generated 64-char hex `SECRET_KEY` + correct `DATABASE_URL` pointing
    at the compose `postgres` service name (not `localhost`)
  - `Dockerfile` — `FROM python:3.11-slim`, `pip install aindy-runtime==<version>` from
    PyPI, `CMD ["aindy-runtime", "serve"]`
  - `docker-compose.yml` — postgres (pgvector:pg16) + api (build: .) + redis
    (`--profile full`), with correct `AINDY/.env` volume mount and `env_file` wiring
  - `docker/init-pgvector.sql` — `CREATE EXTENSION IF NOT EXISTS vector`
  - Existing files are skipped unless `--force` is given (idempotent re-runs).
  - `--dir PATH` targets a different directory (default: CWD).

### Fixed

- **Platform UI — Agent Registry crash on empty state** (`platform/src/components/platform/AgentRegistry.jsx`):
  `useState` / `useCallback` / `useEffect` were called after a conditional
  `if (!isAdmin) return` early return, violating React's Rules of Hooks. When auth state
  loads asynchronously, `isAdmin` briefly differs between renders, causing React to throw
  _"Rendered more hooks than during the previous render."_ The empty-state UI for zero
  agents was already in the component — it never rendered because the crash happened first.
  Fix: all hooks moved above the `isAdmin` guard; `loadAgents()` gated inside `useEffect`
  with `if (isAdmin)`.

- **Platform UI — crashed screen poisoned subsequent navigation** (`platform/src/PlatformApp.tsx`):
  The outer `<ErrorBoundary>` wrapping all routes stayed in `hasError=true` after catching
  a crash, blocking every in-app navigation until a full page reload. Fix: routes extracted
  into `<PlatformRoutes>` which keys the boundary on `location.pathname` — resets
  automatically on every navigation.

- **OpenClaw example — `or` fallback syntax** (`examples/openclaw/openclaw_agent.nd`):
  `x or "fallback"` is not valid Nodus 4.0.3 — `or` is treated as a variable name at
  runtime. Fixed two occurrences with explicit nil-check pattern.

- **OpenClaw runner — `sys.v1.job.submit` missing `task_name` field**
  (`examples/openclaw/openclaw_runner.py`): Added `"task_name": "openclaw.reminder"` to
  the schedule reminder dispatch payload.

- **OpenClaw runner — state readback used wrong key** (`examples/openclaw/openclaw_runner.py`):
  CLI printout read from `result["extras"]["globals"]` but `set_state` writes to the
  runner-owned `agent_state` dict. Fixed to `result.get("agent_state")`.

### Docs

- **`docs/runtime/USER_WALKTHROUGH_LOG.md`** (new): live operator onboarding issue log
  (Issues 1–9) from the first real pip-install walkthrough of 1.2.0 against a live stack.
- **`docs/runtime/QUICKSTART.md`**, **`KERNEL_CAPABILITY_AUDIT.md`**,
  **`INFINITY_LOOP_AUDIT.md`** added to the doc index.

---

## 1.2.0 — 2026-06-11

### Added — REPLAY-1: Clock abstraction for deterministic replay

- **`AINDY/kernel/clock.py`** (new): ContextVar-backed `utcnow()` + `frozen_at(t)` context
  manager. Production code calls `utcnow()` instead of `datetime.now(timezone.utc)`; tests
  freeze time with `frozen_at(fixed_dt)`. Override is async-safe and thread-safe — each
  coroutine or thread has its own ContextVar slot.
- 12 call sites updated across the execution-critical path: `SyscallDispatcher` EffectRecord
  gate (3), `CircuitBreaker._now()`, `SchedulerEngine` time-wait tick, `ExecutionUnitService._now()`,
  `SystemEventService` event timestamp + 5 cutoff queries, `flow_engine` runner completion,
  runner failure, and `_default_wait_deadline`.
- **`tests/unit/test_clock.py`** (new): 12 tests covering core clock behaviour, nested freeze,
  thread isolation, and end-to-end verification of `CircuitBreaker`, `ExecutionUnitService`,
  `_default_wait_deadline`, `_complete_effect_record`, and `emit_system_event`.

### Changed — NODUS-UPGRADE-1: nodus-lang 3.0.2 → 4.0.3

- **`pyproject.toml`** + **`AINDY/requirements.txt`**: Pin updated to `nodus-lang==4.0.3`.
- **`AINDY/runtime/nodus_worker.py`**: `_runtime_emitted_events()` updated from deprecated
  `runtime.last_vm` (removed in v4) to `runtime._get_active_vm()`.
- **`docs/runtime/NODUS_DEVELOPER_GUIDE.md`** §8: Version table + v3→v4 breaking-change notes
  added. Key changes: `last_vm` → `_get_active_vm()`; `allowed_paths` default now `[os.getcwd()]`
  (was `None`).

### Changed — CI smoke: install from PyPI wheel

- **`.github/workflows/smoke-postgres.yml`**: Install step changed from `pip install -e .[test]`
  to `pip install aindy-runtime==$AINDY_VERSION` — validates the published PyPI wheel on every
  push rather than the local editable install. Cache key simplified to hash `pyproject.toml` only.

### Added — OpenClaw Infinite Weave spike

- **`examples/openclaw/`** (new): Demonstrates the aindy-runtime complement to OpenClaw's
  `pi-agent-core` loop. `openclaw_agent.nd` — Nodus 4.0.3 agent script (persona recall, skill
  routing, pgvector turn persistence). `openclaw_runner.py` — Python bootstrap, 4 host functions,
  NodusRuntime wiring. `README.md` — 8-dimension delta table and standalone + live-stack run
  instructions.

---

## 1.1.0 — 2026-06-08

### Added — CI-SMOKE-1: PostgreSQL boot smoke workflow + Quickstart (2026-06-08)

- **`.github/workflows/smoke-postgres.yml`** (new): Boots the runtime against
  `pgvector/pgvector:pg16` + Redis 7, waits up to 30 s for `/health/deep` to reach
  `{"status":"healthy"}`, asserts the `/api/version` boot surface, and records TTFA
  (time-to-first-answer) for `/health` and `/health/deep` as a `smoke-ttfa-py3.11` JSON
  artifact retained 90 days.
- **`docs/runtime/QUICKSTART.md`** (new): Five-minute boot guide covering Docker Compose
  quickstart and bare-metal install with the correct `/health/deep` response shape documented.
- Install step uses `pip install -e ".[test]"` (editable); a comment marks the line for
  switching to `pip install aindy-runtime` when PYPI-PUBLISH-1 closes.

### Fixed — Boot smoke CI: health + registry assertion bugs (2026-06-08)

- **`AINDY/routes/health_router.py`**: Scheduler check returns `{"status": "disabled"}` when
  `AINDY_ENABLE_BACKGROUND_TASKS=false`. `"disabled"` was not in the non-degrading status set
  (`{"ok", "not_configured", "not_applicable"}`), so `/health/deep` always reported `"degraded"`
  in the smoke environment and the workflow timed out after 30 s. Added `"disabled"` to the set.
- **`.github/workflows/smoke-postgres.yml`**: The `syscall_registry` assertion read
  `data.get("syscall_registry")` from the top-level response; the key lives at
  `data["checks"]["syscall_registry"]`. Fixed to `(data.get("checks") or {}).get("syscall_registry")`.
  `docs/runtime/QUICKSTART.md` example JSON updated to match the real response shape.

### Fixed — MEMORY-1 + EVENT-1: atomic ingest + explicit emission guard (2026-06-08)

- **`AINDY/memory/memory_ingest_service.py`** (MEMORY-1): `persist_memory_ingest_payload` now
  uses a single transaction (`commit=False` on all DAO calls, single `db.commit()` at end).
  Any failure rolls back the entire write atomically — eliminates the partial-write orphan window.
- **`AINDY/core/execution_pipeline/pipeline.py`** (EVENT-1): `_safe_emit_event` now sets an
  `_emission_failed` flag on `ctx.metadata` on first failure and short-circuits on re-entrant
  calls. The loop-prevention guard is now explicit rather than relying on exception swallowing.

### Added — C3 Phase 5: macOS sandbox escape CI certification workflow (2026-06-06)

- **`.github/workflows/macos-sandbox.yml`** (new): `workflow_dispatch` job targets `macos-14`
  (Apple Silicon). Installs Colima as the Linux-backend Docker provider, runs
  `pytest -m sandbox_escape -v` against the full 17-test escape suite, and uploads
  `sandbox_escape_results.json` as a workflow artifact.

### Fixed — Auth hardening: AUTH-V1, V4, V6 (2026-06-06)

- **AUTH-V1** (`AINDY/routes/__init__.py`): Removed duplicate `health_router` re-export that
  shadowed the module with an `APIRouter` object.
- **AUTH-V4** (`@aindy/ui-kit` `src/api/auth.js`): `logoutUser()` added. The platform SPA can
  now call logout without a manual `fetch()`.
- **AUTH-V6**: `require_admin_principal` now correctly gates `/platform/admin/*` routes to
  tokens carrying the `admin` scope; API keys without it receive 403.

### Fixed — EVENTBUS-REDIS-URL-CONSOLIDATION-1: AINDY_REDIS_URL alias removed (2026-06-06)

- **`AINDY/kernel/event_bus.py`**, **`AINDY/config.py`**, **`AINDY/.env.example`**:
  `AINDY_REDIS_URL` alias fully removed — all components now read `REDIS_URL` exclusively.
  `AINDY_SKIP_MONGO_PING` alias also removed; reads `SKIP_MONGO_PING` directly.

### Fixed — EXEC-EU-1 + OBS-1: EU lifecycle safety + observability (2026-06-06)

- **`AINDY/core/execution_pipeline/pipeline.py`** (EXEC-EU-1): `_safe_finalize_eu` moved into
  a `finally` block; `ctx.metadata["eu_finalized"]` guard prevents double-finalization; `finally`
  call gated by `eu_status != "waiting"` so suspending flows are not erroneously finalized.
- **`AINDY/core/execution_pipeline/resources.py`** (OBS-1): `_safe_require_eu`,
  `_safe_finalize_eu`, and `_safe_emit_event` failures promoted from `DEBUG` to `logger.warning`.

### Fixed — OPER-EXEC-001/002: distributed mode default + ContextVar propagation (2026-06-06)

- **OPER-EXEC-001**: Worker compose environment and `AINDY/.env.example` updated to enforce
  distributed execution mode in production; thread-mode carries an explicit dev-only warning.
- **OPER-EXEC-002**: `copy_context()` added at both `ThreadPoolExecutor.submit` call sites in
  the execution pipeline so ContextVar values (trace_id, pipeline_active, etc.) propagate
  correctly into worker threads. 3 regression tests added.

### Fixed — ROUTE-EXTRACT-001: agent/memory routers extracted to aindy-apps-monolith (2026-06-06)

- **`AINDY/routes/__init__.py`**: `agent_router`, `memory_metrics_router`, and
  `memory_trace_router` removed from runtime router registration. Now registered by
  `aindy-apps-monolith` via `register_router()` at bootstrap time (PR #37).

### Fixed — Agent approve orphaned-run watchdog (2026-06-06)

- **`AINDY/platform_layer/scheduler_service.py`**: `_recover_orphaned_approved_runs` scheduler
  job added — 5-minute sweep that finds `AgentRun` rows stuck in `approved` state without an
  `executing_since` timestamp for more than 2 minutes and re-dispatches them.
- **`tests/unit/test_agent_approve_watchdog.py`** (new): 4 tests — no-op, orphan re-dispatch,
  TTL threshold, exception isolation.

### Fixed — Routes audit: ROUTES-CONSUMER-SPLIT-1, API-MODULE-DRIFT-1, AGENT-API-001 (2026-06-06)

- **ROUTES-CONSUMER-SPLIT-1**: `@aindy/ui-kit` ROUTES table restored to universal shape.
  Runtime SPA gates features via `FEATURE_FLAGS` at NavLink/route level.
  `@aindy/ui-kit@1.0.5` verified safe to publish.
- **API-MODULE-DRIFT-1**: `rippletrace.js` (×16), `analytics.js` (×19), `platform.js` (×4)
  constants restored. `/trace` route gated on `FEATURE_FLAGS.RIPPLETRACE_VIEWER`.
- **AGENT-API-001**: `getAgents`, `recallFromAgent`, `getFederatedMemory` corrected to use
  `ROUTES.MEMORY.*` constants; recover/replay endpoints added.

### Fixed — AUTH-V2/V3: API key scope enforcement wired (2026-06-07)

- **`AINDY/services/auth_service.py`**: `enforce_api_key_scope(key, required_scope)` added.
  Wired as a FastAPI dependency to flows routes, memory routes, and `dispatch_syscall`.
  API keys without the required scope now return 403.

### Fixed — AUTH-V3/V5: dead auth path + SECRET_KEY export removed (2026-06-07)

- **AUTH-V3** (`AINDY/routes/api_key_auth.py`): `get_authenticated_principal`, `require_scope`,
  and `AuthPrincipal` removed — dead parallel auth path that duplicated the real auth with
  weaker guarantees.
- **AUTH-V5** (`AINDY/services/auth_service.py`): `SECRET_KEY` module-level export removed.
  `global` assignments in `rotate_signing_key` and `_reload_key_on_sighup` also removed.

### Fixed — TIER3-8 + TIER3-9: memory drop logging + flush scope (2026-06-07)

- **TIER3-8** (`AINDY/core/distributed_queue.py`): `enqueue()` drop paths now emit
  `logger.warning` — dropped items are visible in production logs.
- **TIER3-9** (`AINDY/core/execution_pipeline/pipeline.py`): `db.flush()` replaced with
  `db.flush([event])` to scope the flush to the new event row only, preventing in-flight ORM
  changes from the handler from being committed as a side effect.

### Fixed — SYSMAX-2: autonomous scheduler queue back-pressure (2026-06-07)

- **`AINDY/agents/autonomous_controller.py`**: `submit_autonomous_async_job` raises
  `QueueSaturatedError` when the scheduler is full; `evaluate_trigger()` maps this to a 60 s
  defer rather than swallowing it silently.

### Fixed — AGENT-RESLIMIT-001: wall_time_ms rename + migration 0005 (2026-06-07)

- **`AINDY/db/models/agent_run.py`** + **`alembic/versions/0005_wall_time_ms.py`**:
  `cpu_time_ms` field renamed to `wall_time_ms`. `MAX_CPU_TIME_MS` → `MAX_WALL_TIME_MS`.
  Name now accurately reflects that the limit measures monotonic wall-clock elapsed time.
  Migration 0005 handles the column rename idempotently.

### Added — Platform: admin user management, starter templates, dashboard UX (2026-06-07)

- Admin user management panel in the platform SPA — list users, promote/demote admin,
  search by email.
- Starter flow and agent templates available on first login for new operators.
- Dashboard UX improvements across `AgentConsole`, `FlowEngineConsole`, and
  `ObservabilityDashboard`.
- `docs/runtime/DEPLOYMENT_TARGETS.md` and `docs/runtime/MONETIZATION_AUDIT.md` added.

### Added — Kernel hardening tests + REPLAY-1 debt filing (2026-06-07)

- **`tests/unit/test_kernel_hardening.py`** (new, 3 tests): `SyscallDispatcher` contract
  edge cases filed as REPLAY-1 prerequisites.
- **`TECH_DEBT.md`**: REPLAY-1 filed — `Clock` injection required at ~12 `datetime.now()`
  call sites before deterministic replay is possible; deferred post-PyPI + OpenClaw spike.

### Added — C3 Phase 2: macOS Docker Desktop Linux backend detection + policy (2026-06-06)

- **`AINDY/platform_layer/sandbox_runner.py`**: Extended `_detect_wsl2()` to handle macOS.
  New `docker_macos_backend` field: detects Docker Desktop running a Linux container backend
  via Apple Virtualization Framework (macOS 12+) or HyperKit (older). `wsl2_kernel_available`
  is now True on macOS + Docker Desktop Linux containers mode.

- **Static platform matrix** (`sandbox_platform_capability_matrix()`): Updated `PLATFORM_WINDOWS`
  and `PLATFORM_MACOS` static entries to `linux_container_backend_available=True`. Docker Desktop
  on both platforms supports Linux containers. Both now correctly show `no_new_privileges`,
  `drop_all_capabilities`, and `pids_limit` as available hardening controls.

- **`docs/runtime/MACOS_CONTAINER_POLICY.md`** (new): Policy document recording what IS and is
  NOT claimed for macOS + Docker Desktop Linux containers. Assurance tier: `container-grade-sandbox`
  (same as Windows + Docker Desktop). Seccomp/AppArmor/SELinux not claimed — not tested. Strong
  sandbox VM still requires native Linux. Escape suite certification pending.

- **2 new unit tests** in `test_sandbox_runner.py` (64 total): `test_macos_with_linux_container_backend_is_docker_macos`,
  `test_macos_without_linux_container_backend_not_detected`. `test_result_has_required_keys` updated
  to check `docker_macos_backend` field.

### Added — C3 Phase 1: WSL2/Linux backend detection for OCI sandbox runner (2026-06-06)

- **`AINDY/platform_layer/sandbox_runner.py`**: Added `_detect_wsl2(container_runtime)`.
  Detects two cases: Python process running inside WSL2 (Linux host + `/proc/version` contains
  "microsoft"); or Windows host with Docker Desktop in Linux containers mode (via `docker info`
  `OSType=linux`). Returns `{is_inside_wsl2, docker_wsl2_backend, wsl2_kernel_available, ...}`.

- **`_supports_linux_container_kernel_controls()`** now accepts a `linux_container_backend`
  keyword argument. When `True`, the function returns `True` even on non-native-Linux hosts,
  enabling `no_new_privileges`, `drop_all_capabilities`, and `pids_limit` to be treated as
  available controls for OCI containers running on Docker Desktop Linux backends.

- **`inspect_container_kernel_controls()`** has a new `linux_container_backend: bool = False`
  parameter. Basic kernel controls (cap_drop, pids_limit, no_new_privileges) are now correctly
  reported as supported/active on Windows + Docker Desktop Linux containers mode.
  Profile-based controls (seccomp, AppArmor, SELinux) remain native-Linux-host-only — they
  were not tested in Phase 0 and are not claimed.

- **`ContainerizedOciSandboxRunner`** caches `_detect_linux_container_backend()` at
  construction time (`self._linux_container_backend`) and passes it to all
  `inspect_container_kernel_controls()` calls so runner metadata is accurate.

- **`sandbox_platform_capability_matrix()`** now includes a `current_wsl2_detection` field
  in its return dict, alongside the existing `current_container_backend_detection`.

- **Platform matrix hardening controls split**: `_platform_matrix_entry()` now correctly
  separates controls. When `linux_container_backend_available=True` on Windows: basic kernel
  controls added to available list; degraded modes updated to name seccomp/AppArmor/SELinux
  (not no_new_privileges/pids_limit) as requiring native Linux.

- **21 new unit tests** in `tests/unit/test_sandbox_runner.py` across four new classes:
  `TestDetectWsl2` (6), `TestInspectContainerKernelControlsLinuxBackend` (8),
  `TestPlatformMatrixHardeningControlsWithLinuxBackend` (6), `TestSandboxPlatformCapabilityMatrixWsl2Field` (1).

### Added — C3 Phases 3+4: threat model, posture API, release gate (2026-06-05)

- **`docs/runtime/SANDBOX_ESCAPE_AUDIT.md`** (new, append-only): Formal threat model mapping
  each of the 6 escape vector categories to the specific threat it blocks, the Docker/kernel
  control that prevents it, and the failure interpretation. Includes Entry 001 — the first
  live audit run (2026-06-05, Windows + Docker Desktop, 17/17 PASS).

- **`AINDY/platform_layer/sandbox_runner.py`**: Added `sandbox_escape_test_posture()` function.
  Reads `tests/sandbox/sandbox_escape_results.json` and returns a structured posture dict:
  `posture` (`"all_pass"` / `"has_failures"` / `"not_run"`), `last_run`, `host_platform`,
  `summary`, `coverage` (list of passing vectors), `gaps` (failing vectors), `operator_note`.
  Returns `"not_run"` gracefully when the artifact is absent (production install without tests/).
  Path is configurable via `SANDBOX_ESCAPE_RESULTS_PATH` env var.

- **`docs/runtime/RELEASE_CHECKLIST.md`**: Added Step 16 — Sandbox Escape Gate. Gate condition:
  `sandbox_escape_test_posture()["posture"] == "all_pass"`. Skips acceptable; FAILs block release.
  Includes audit trail instruction: append to `SANDBOX_ESCAPE_AUDIT.md` after each pre-release run.

### Added — C3 Phase 0: adversarial sandbox escape test suite (2026-06-04)

- **`tests/sandbox/`** (8 new files, 17 tests): Adversarial escape test suite that proves
  the existing Linux container-grade sandbox claim with real Docker invocations. No mocking.
  Each test documents exactly what attack vector is tested and why it matters.

  Test categories:
  - **Filesystem** (`test_filesystem_escape.py`, 3 tests): read-only rootfs blocks writes,
    plugin bind mount is read-only, tmpfs at `/tmp` is writable while `/etc` remains frozen.
  - **Network** (`test_network_escape.py`, 3 tests): `--network none` blocks outbound TCP
    and UDP; kernel-observable proof that only loopback interface is present.
  - **Process** (`test_process_escape.py`, 2 tests, Linux-only): `--pids-limit` enforcement
    via fork-bomb attempt; cgroup kernel evidence via `/sys/fs/cgroup/pids.max`.
  - **Privilege escalation** (`test_privilege_escalation.py`, 4 tests, Linux-only):
    `--cap-drop ALL` removes `CAP_NET_RAW` (raw socket blocked) and `CAP_CHOWN`;
    `--security-opt no-new-privileges` reflected in `/proc/self/status` (`NoNewPrivs: 1`);
    combined controls verified together.
  - **Host env leak** (`test_host_env_leak.py`, 2 tests): `SECRET_KEY`, `DATABASE_URL`,
    `OPENAI_API_KEY` and other production secrets absent from container; allowed key
    (`PYTHONIOENCODING`) present (confirms `--env` was transmitted).
  - **Path boundary** (`test_allowed_path_boundary.py`, 3 tests): unmounted host directory
    with canary file is inaccessible; plugin root is accessible at `/plugin-root`; path
    traversal (`/plugin-root/../../../etc/passwd`) resolves to container's own `/etc/passwd`.

- **`tests/sandbox/sandbox_escape_results.json`** (runtime artifact): written after each
  escape test session with schema_version, tested_at, host_platform, per-test results
  (status, evidence, docker_args, cmd), and pass/fail summary.

- **`pytest.ini`** + **`pytest.integration.ini`**: registered `sandbox_escape` marker.

  To run: `pytest -m sandbox_escape -v`
  Requires: Docker with Linux containers mode, internet access to pull `python:3.11-alpine`.
  Override image: `SANDBOX_ESCAPE_IMAGE=python:3.12-alpine pytest -m sandbox_escape -v`

### Fixed — PACK-DEBT-5: FastAPI/starlette CVE PYSEC-2026-161 (2026-06-05)

- Upgraded `fastapi` 0.121.0 → 0.135.0, `starlette` 0.49.1 → 1.0.1, and
  `prometheus-fastapi-instrumentator` 7.1.0 → 8.0.0 (8.x requires starlette ≥ 1.0).
  Resolves host-header injection CVE PYSEC-2026-161. `--ignore-vuln PYSEC-2026-161` removed
  from `security-audit.yml`; accepted-findings entry removed from `SECURITY_POLICY.md`.

### Added — CLI-SANDBOX-FORMAT-1: human-readable sandbox output (2026-06-05)

- **`AINDY/runtime_only.py`**: `aindy-runtime sandbox` now renders a ~25-line human-readable
  summary by default: platform, highest assurance tier, production-safe status, container
  backend detection, active runner/certification, verification method, escape test posture,
  trusted Python extension count, and degraded modes.
- **`aindy-runtime sandbox --json`**: new flag restores the full machine-readable JSON output
  (also includes `escape_test_posture` key alongside the original five fields). 9 tests pass
  in `test_runtime_cli.py`.

### Fixed — IDEM-6: advisory lock on blank-DB bootstrap (2026-06-05)

- **`AINDY/db/schema_contract.py`**: `reconcile_runtime_schema()` acquires
  `pg_advisory_lock(_BOOTSTRAP_ADVISORY_LOCK_KEY)` before the blank-DB `create_all` path.
  A second instance that wins the wait finds the DB already bootstrapped and skips `create_all`.
  Lock released in a `finally` block. SQLite paths unaffected. Lock key: `4149443900` (stable).
  3 new unit tests in `test_runtime_schema_contract.py`.

### Added — MONITORING-GRAFANA-1: Grafana monitoring profile (2026-06-05)

- **`monitoring/grafana/`** (new): Prometheus datasource provisioning, dashboard file provider,
  and `aindy-runtime.json` starter dashboard with 8 panels: health tier, active executions,
  execution rate, DB pool pressure, AI circuit breaker state, async queue depth, duration
  p50/p95/p99 timeseries, execution total by status.
- **`docker-compose.yml`**: `grafana` service added under the `monitoring` profile
  (`grafana/grafana:11.6.1`, port 3000, `grafana_data` volume, depends on Prometheus).
- Usage: `docker compose --profile monitoring up -d` → Grafana at `http://localhost:3000`.

### Added — COMPOSE-PROD-PORTS-1 + PROMETHEUS-PIN-1: Docker hardening (2026-06-05)

- **`docker-compose.prod.yml`** (new): Compose v2 override using `!reset []` to clear host
  port bindings on `postgres`, `redis`, and `mongo`. DB services remain reachable within
  the compose network; only `api` (8000) and `worker` (8001) publish to the host.
  Requires Docker Compose v2.24+.
- **`docker-compose.yml`**: `prom/prometheus:latest` pinned to `prom/prometheus:v3.4.1`.

### Added — Env-example tooling + LOCAL-1: upgrade path documented (2026-06-05)

- **`scripts/check_env_example_coverage.py`** (new): AST-parses all `AINDY/**/*.py` for
  `os.getenv()` / `os.environ.get()` calls and `Settings` field names; reports variables not
  in `AINDY/.env.example`. Run `--strict` to exit 1 on gaps. Added as advisory CI step in
  `runtime-ci.yml`.
- Root `.env.example` forwarding stub deleted; `AINDY/.env.example` is the sole canonical
  reference (docker-compose.yml's `env_file:` already pointed there).
- **`README.md`**: `## Upgrading` section added — `pip install --upgrade`, version verification,
  `AINDY_SCHEMA_RECONCILE=true` restart sequence for schema-bumping releases, Docker Compose
  pull-and-up flow, rollback guidance.

### Fixed — AGENT-APPROVE-001b: async approve dispatch (2026-06-04)

- **`AINDY/agents/agent_runtime/approvals.py`**: `approve_run()` now fires `execute_run`
  in a daemon background thread with its own `SessionLocal` session instead of blocking
  the request thread. The approve endpoint returns immediately with `status: APPROVED`;
  clients poll `GET /apps/agent/runs/{id}` for execution progress. Eliminates the
  client-side timeout on slow or multi-step tool execution.

- **`tests/unit/test_agent_approve_idempotency.py`**: All three shapes updated to use
  `threading.Event` for deterministic background-thread coordination, preventing the
  race condition between the background execute_run and the call-count assertion.

### Added — CLI artifact validation tests (2026-06-04)

- **`tests/unit/test_runtime_packaging.py`**: Added `test_installed_cli_help` and
  `test_installed_cli_help_without_database_url`. Both invoke the `main()` entrypoint in
  a subprocess with `--help`, asserting exit 0 and presence of the program name. The
  second test strips `DATABASE_URL` from the subprocess environment, validating that the
  lazy-import guard in `runtime_only.py` (CLI-1 mitigation) prevents database engine
  creation on help invocation. Covers RELEASE_CHECKLIST.md step 5 automatically.

### Added — Phase 3 hardening: cross-repo compatibility, release discipline, core debt (2026-06-04)

- **`tests/unit/test_cross_repo_compatibility.py`** (new, 7 tests): Regression suite for
  aindy-sdk and aindy-ui-kit compatibility assumptions. SDK tests (`-k sdk`): version
  envelope shape, stable syscall names present, watcher endpoint (`/watcher/signals`)
  registered in ROOT_ROUTERS. UI tests (`-k ui`): `boot_mode` field in
  `RuntimeSurfaceResponse`, `runtime_ui_surface_state()` returns non-empty `boot_mode`,
  all expected platform route prefixes served.

- **`tests/unit/test_runtime_readiness_contract.py`** (new, 7 tests): Covers IDEM-7
  (syscall registry floor), `_check_syscall_registry_status()` ok/incomplete paths,
  `/health/deep` includes `syscall_registry` check, and SCHED-001/002/003 (scheduler
  status graceful when tasks domain absent, stuck-run-watchdog fields always present).

- **`docs/runtime/SDK_CONTRACT.md`** (new): Defines what `aindy-sdk` can rely on from
  `aindy-runtime` — version envelope shape, auth contract, watcher endpoint paths, memory
  API, stable syscall table, health/readiness HTTP semantics, and known leakage risks.

- **`docs/runtime/UI_CONTRACT.md`** (new): Defines what the platform SPA
  (`@aindy/ui-kit` + `platform/src/`) can rely on — boot mode detection path
  (`/api/version → data.system.runtime.boot_mode`), auth flow fields, ROUTES table
  invariants, SPA asset 404 discrimination, operator endpoint availability, leakage risks.

- **`docs/runtime/CROSS_REPO_COMPATIBILITY.md`** (new): Policy document listing the
  5 obligations that must hold before any release touching stable surfaces, dependency
  tables for aindy-sdk and aindy-ui-kit, and the breaking-change policy.

- **`docs/runtime/RELEASE_CHECKLIST.md`** (new): 15-step operator verification checklist
  covering schema contract, unit tests, build artifacts, installed-artifact smoke, Docker
  compose stack, health endpoints, syscall registry count, watcher endpoint, platform SPA,
  and cross-repo compatibility assertions.

- **`AINDY_RUNTIME_90_DAY_CHECKLIST.md`**: Phase 3 complete — Runtime Core Debt
  Reduction, Verification Standards, Release Discipline, and Cross-Repo Boundary Proof
  items checked off. Final score: **77.5 / 100** (target was 76-80). Category deltas,
  blockers to 80+, and blockers to 85+ recorded in the Final 90-Day Review section.

### Fixed — IDEM-7: syscall registry completeness now visible in `/health/deep` (2026-06-04)

- **`AINDY/kernel/syscall_registry.py`**: Added `SYSCALL_REGISTRY_MIN_COUNT = 17` — the
  floor for expected static built-in syscalls. Serves as a canary: if Phase 8
  `_register_domain_handlers()` crashes, the count drops and `/health/deep` reports it.
- **`AINDY/routes/health_router.py`**: Added `_check_syscall_registry_status()` and wired
  it into `_build_deep_health_payload()`. The `checks.syscall_registry` field now appears
  in every `/health/deep` response with `status`, `count`, and `minimum_expected`.

### Fixed — SCHED-001/002/003: scheduler status no longer returns 500 in platform-only profile (2026-06-04)

- **`AINDY/routes/observability_router.py`**: Replaced the flow-engine-dependent
  `observability_scheduler_status_node` flow with a direct `_build_scheduler_status_payload(db)`
  helper. The new helper checks `get_symbol("task_is_background_leader")` and returns
  `tasks_domain_available: false` (not a 500) when the tasks domain plugin is absent.
  `FEATURE_FLAGS.OPERATOR_SCHEDULER_STATUS` in `platform/src/api/_routes.js` updated to
  `true` — the scheduler status NavLink is now enabled for all deployments.

### Fixed — PERMISSION-SECRET-CLEANUP-1: vestigial `PERMISSION_SECRET` scaffolding removed (2026-06-04)

- **`tests/conftest.py`**, **`alembic/env.py`**, **`scripts/check_schema_version.py`**:
  Removed `os.environ.setdefault("PERMISSION_SECRET", ...)` from all three sites. The
  field has `default=""` in `Settings` (no validator), so it requires no env var. Removing
  these defaults has no runtime effect but eliminates confusion about whether
  `PERMISSION_SECRET` is a required secret.

### Added — Phase 2 hardening: operability contracts and security isolation (2026-06-03)

- **`tests/unit/test_operability_contracts.py`** (new, 14 tests): Operability contract
  coverage for the three stable runtime surfaces (`GET /health`, `GET /ready`,
  `GET /api/version`). Covers `derive_public_status` tier mapping (critical →
  unhealthy, degraded database → unhealthy, non-critical degraded → 200),
  `_build_health_response` HTTP 503 path, `/ready` response body shape for
  `restore_pending` and `registry_restore_incomplete` 503 cases, and `/api/version`
  stable envelope fields.

- **`tests/unit/test_security_isolation.py`** (new, 25 tests): Security isolation
  regression coverage. Covers all 11 `_BLOCKED_ROOT_KEYS` stripped from extension
  context, `AINDY.*` object redaction in extension payloads, extension tenant mismatch
  rejection via `_validate_runtime_owned_call_metadata`, quota backend fail-open in
  dev/test and fail-closed in production.

- **`docs/runtime/SECURITY_MATRIX.md`** (new): Runtime security matrix mapping five
  dimensions (trusted internal execution, extension capability boundaries, tenant
  enforcement, deployment profile differences, degraded security posture) to their
  enforcement paths, test coverage, and known limitations. Includes explicit
  safe/unsafe/unsupported table for extension execution.

- **`AINDY_RUNTIME_90_DAY_CHECKLIST.md`**: Phase 2 complete — all Operability Review
  and Security Hardening items checked off; Phase 2 Exit Criteria met.

### Fixed — `watcher_router` and `db_verify_router` were never registered (2026-06-03)

- **`AINDY/routes/__init__.py`**: `watcher_router` added to `ROOT_ROUTERS` — `POST /watcher/signals`
  and `GET /watcher/signals` were returning 404 in all deployments. `db_verify_router` added to
  `PLATFORM_ROUTERS` — `GET /platform/db/verify` (live schema inspection) was also unreachable.
  Both routers existed and were correctly implemented but were never imported or mounted.

### Changed — Watcher client process extracted to aindy-sdk (2026-06-03)

- **`AINDY/watcher/`**: Client-process files (`classifier.py`, `window_detector.py`,
  `session_tracker.py`, `signal_emitter.py`, `config.py`, `watcher.py`) moved to
  `aindy_sdk/watcher/` in the `aindy-sdk` repo. Run the watcher client with
  `python -m aindy_sdk.watcher.watcher`. The server-side signal constants
  (`constants.py`) remain in `AINDY/watcher/` — `watcher_router.py` and
  `watcher_contract.py` continue to import from `AINDY.watcher.constants` unchanged.
- **`signal_emitter.py` (SDK)**: Rewritten to use stdlib `urllib.request` in place
  of `httpx` and the runtime-internal `perform_external_call` wrapper. The SDK
  watcher module has no runtime dependency and no new external dependencies.
- **`tests/unit/test_watcher_contract.py`**: Trimmed to constants-only assertions
  (signal types, activity types, timestamp parsing). Classifier and session-tracker
  tests migrated to `aindy-sdk/tests/test_watcher.py`.

### Changed — Default resource quota raised for real agent workloads (2026-06-03)

- **`AINDY/kernel/resource_manager.py`**: Default `AINDY_QUOTA_CPU_MS` raised from
  30 000 ms to 300 000 ms (5 minutes). A realistic single agent step — one
  `memory.recall` call with three OpenAI embedding round-trips — consumes ~34 s of
  wall-clock time (trace 4cc32073; see AGENT-RESLIMIT-001). The prior 30 s default
  caused `RESOURCE_LIMIT_EXCEEDED` on the very first approve of any non-trivial agent,
  a first-user experience cliff. The new 5-minute cap accommodates multi-step runs.
  **Note:** `cpu_time_ms` measures monotonic wall-clock elapsed time (including all
  network I/O wait), not actual CPU time. This is a known misnomer documented in
  `AINDY/.env.example` (Group 12) and tracked as AGENT-RESLIMIT-001 for post-GA fix.
  Configure via `AINDY_QUOTA_CPU_MS=<ms>`.
- **`AINDY/.env.example`**: New Group 12 "Resource quotas" documents all four
  `AINDY_QUOTA_*` variables with sizing guidance. The `AINDY_QUOTA_CPU_MS` entry
  carries an explicit warning that the field measures wall-clock time.
- **`tests/unit/test_resource_quota_defaults.py`**: New test pins the 300 000 ms
  default so it cannot silently drift.

### Added — PLATFORM-AUTH-ACQUISITION-1: platform SPA login + admin bootstrap (2026-05-28)

- **`platform/src/LoginPage.tsx`** (new): Login form calling `useAuth().login()`. On success,
  stores token via `AuthContext` and navigates within the router tree.
- **`platform/src/NotAdmin.tsx`** (new): Terminal "access denied" component with logout button.
  Rendered (not navigated to) when authenticated but `is_admin=false` — prevents redirect loop.
- **`platform/src/PlatformApp.tsx`**: Rewritten — `/login` lives outside `PlatformGuard`;
  guard uses `<Navigate to="/login" replace />` (React Router, respects `basename="/platform"`);
  `VITE_APP_BASE_URL` / `window.location.href` / `redirectToApp` dependency removed entirely.
- **`AINDY_BOOTSTRAP_ADMIN_EMAIL`**: New env var. Grant-only, idempotent. Processed in
  `startup.py` Phase 5.5 (after schema guard). Never revokes admin on var removal.
- **`aindy-runtime auth promote-admin <email>`**: New CLI subcommand. Grant-only, no restart
  needed. Exits 0 if already admin, exits 1 with guidance if user not found.
- **`AINDY/routing.py` — `_SPAStaticFiles`**: Falls back to `index.html` only for paths that
  do NOT start with `assets/`; `assets/` misses correctly return 404.

### Added — PLATFORM-UI-KIT-1: Docker self-contained build (2026-05-28)

- **`Dockerfile`**: `ui-builder` stage added — runs `npm ci` + `npm run build` from the
  registry-pinned `@aindy/ui-kit`. `docker compose build --no-cache` from a clean clone is
  now fully self-contained with no prior local UI build required.
- **`.dockerignore`**: `AINDY/platform/dist/` and `platform/node_modules/` excluded to prevent
  stale local state from leaking into the Docker build context.
- `@aindy/ui-kit@1.0.1` published — `loginUser`, `registerUser`, and `bootIdentity` all call
  `.then(unwrapEnvelope)`. Fixes the silent post-login redirect misfire in `PlatformHomeRedirect`.

### Fixed — Event bus now honors REDIS_URL (2026-05-27)

- **`AINDY/kernel/event_bus.py`**: Event bus now honors `REDIS_URL` as a
  fallback when `AINDY_REDIS_URL` is unset. Previously, setting only `REDIS_URL`
  produced a silently misconfigured event bus that connected to
  `redis://localhost:6379/0` regardless of the configured URL.
  `AINDY_REDIS_URL` is still honored and takes precedence when both variables
  are set, preserving deployments that intentionally route the event bus and
  cache to different Redis instances. `AINDY_REDIS_URL` is now deprecated;
  new deployments should use `REDIS_URL` only. The resolution logic is
  extracted into `resolve_event_bus_redis_url()` for testability.
  `get_redis_client()` (auxiliary wait-registry path) receives the same fix
  but does not fall through to the localhost default — it returns `None` when
  neither variable is set.
- **`AINDY/config.py`**: `AINDY_REDIS_URL` added as a `Settings` field with
  a deprecation comment, making it discoverable via settings introspection.

### Fixed — Docker compose infrastructure: blank-DB safety, pgvector, packaging, host binding (2026-05-27)

- **ALEMBIC-FRESH-DB-1**: Migrations 0002–0004 wrapped in
  `DO $$ BEGIN IF EXISTS (pg_catalog.pg_tables WHERE tablename=...) THEN ... END IF; END $$`
  blocks. On a blank database the blocks skip and Phase 5 `_enforce_schema_guard` bootstraps
  via `create_all`. On existing deployments the blocks run normally. `IF NOT EXISTS` on the
  index name alone is not sufficient — `CREATE INDEX ... ON missing_table` still raises
  `UndefinedTable` even with it.
- **COMPOSE-PGVECTOR-1**: Switched from `postgres:16-alpine` to `pgvector/pgvector:pg16`.
  Added `docker/init-pgvector.sql` (mounted to `/docker-entrypoint-initdb.d/`) running
  `CREATE EXTENSION IF NOT EXISTS vector`. Required for `memory_nodes` `VECTOR(1536)` column.
- **PACKAGING-DEP-1**: Added `"packaging>=24.0"` as an explicit dep in `pyproject.toml` and
  forced it into the Docker `/install` prefix. The multi-stage build was not propagating it
  from the builder stage, causing `import packaging` to fail at container startup.
- **COMPOSE-HOST-1**: Added `AINDY_HOST: "0.0.0.0"` to the compose `api` service environment.
  The runtime correctly defaults to `127.0.0.1` for bare installs; this override is required
  inside Docker for the published port to be reachable from the host.

---

## 1.0.0 — 2026-05-25

### Added — CLI subcommand structure (2026-05-26)

- **`aindy-runtime serve`**: New subcommand that starts the HTTP API server.
  Use this in place of the bare `aindy-runtime` invocation.
- **`aindy-runtime sandbox`**: Existing sandbox check promoted to a named subcommand.
- **`aindy-runtime --help`** and **`aindy-runtime --version`**: Now work without any
  environment configuration. Previously crashed on import if `DATABASE_URL` was absent.

### Fixed — CLI import crash without DATABASE_URL (2026-05-26)

- **`AINDY/config.py`**: `DATABASE_URL` now defaults to `""` instead of being required
  at import time. `Settings()` no longer raises `ValidationError` when `DATABASE_URL`
  is absent; validation defers to the point of actual server startup. `aindy-runtime serve`
  checks for a missing URL and exits with a human-readable error before attempting to
  start uvicorn.

### Removed — `aindy-runtime-api` entry point (2026-05-26)

- **`pyproject.toml`**: `aindy-runtime-api` console script removed. The underlying module
  (`AINDY.main`) is unchanged and remains importable. The boot-mode distinction that
  `aindy-runtime-api` encoded (`AINDY_BOOT_MODE`) is a monolith-internal concern not
  relevant for the extracted package. For advanced boot mode control, set
  `AINDY_BOOT_MODE=runtime-only` explicitly before calling `aindy-runtime serve`.

Initial PyPI release. Covers the full runtime stack: platform layer with
sandbox runner and OCI container detection, two-tier extension execution model,
idempotency gate (NF-1 through NF-5) with EffectRecord persistence and TTL
cleanup, Alembic migration chain (0001–0004), APScheduler job framework,
nodus-lang VM integration via `AINDYMemoryBridge`, platform UI (Vite + React
SPA bundled into the wheel), health and sandbox status HTTP surfaces, and a
weekly pip-audit CVE workflow. Extracted from aindy-apps-monolith; SDK
extracted as standalone `aindy-sdk`.

### Added — Auth dependency CVE monitoring and security policy (2026-05-25)

- **`pyproject.toml`**: New `security` optional-dependencies group — `pip-audit>=2.7.0`
  plus auth-adjacent floor pins (`bcrypt>=4.0.1`, `passlib>=1.7.4`,
  `python-jose>=3.5.0`). Install with `pip install -e .[security]`.
- **`.github/workflows/security-audit.yml`**: New workflow. pip-audit (OSV-backed)
  runs on every PR and weekly (Mondays 08:00 UTC). Fails on any detected CVE; prints
  advisory detail and SLA reminder. Exemptions documented in SECURITY_POLICY.md.
- **`.github/dependabot.yml`**: New file. Enables Dependabot for `pip` and
  `github-actions` ecosystems (weekly, Mondays). Secondary CVE signal for transitive
  deps pip-audit may miss against a stale lockfile.
- **`docs/runtime/SECURITY_POLICY.md`**: New file. Defines CVE response SLA
  (Critical: 7 days, High: 14 days, Medium: next minor, Low: next major), exemption
  procedure, and accepted-findings register. Closes PACK-DEBT-2.

### Changed — Integration CI now gates on failures (2026-05-25)

- **`.github/workflows/runtime-ci.yml`**: Removed `continue-on-error: true` from the
  `integration-postgres` job. Integration failures now block CI green. Closes PACK-DEBT-4.

### Decided — mypy not adopted (2026-05-25)

- **`TECH_DEBT.md`**: Closed PACK-DEBT-3. Decision: do not pursue mypy on
  `aindy-runtime` or `aindy-sdk`. Observed bug class is cross-module/cross-repo
  contract drift, which audit-arc and contract tests address directly. Reopen triggers
  documented (second engineer joins, or signature-drift bug missed by audit-arc).

### Added — Local+cloud distribution audit (2026-05-25)

- **`docs/runtime/LOCAL_AND_CLOUD_AUDIT.md`**: Full audit pass across seven areas
  surfacing gaps the local+cloud framing makes newly visible. Areas: multi-tenancy
  readiness (TENANT-1 through TENANT-4), cross-version compatibility beyond the SDK
  (COMPAT-2, COMPAT-3), operator "where am I running" clarity (CLOUD-1, CLOUD-2),
  data residency (DATA-1, DATA-2), self-update for local installs (LOCAL-1, LOCAL-2),
  cloud control plane placeholders (CLOUD-3, CLOUD-4), and open findings (G-1, G-2).
  Findings surface only — nothing fixed.
- **`TECH_DEBT.md`**: Four new entries from the audit: `TENANT-2` (quota group
  enforcement gap), `COMPAT-2` (no ABI deprecation policy), `DATA-1` (no data
  residency mechanism), `LOCAL-1` (no production upgrade path documented).

### Added — Local+cloud architecture framing documented (2026-05-25)

- **`docs/runtime/ARCHITECTURE.md`**: New top-level architecture document
  establishing the local+cloud distribution model as the explicit framing for
  the runtime. Covers the three layers (runtime data plane, SDK universal
  interface, cloud control plane not yet built), five concrete examples of how
  the framing shapes architectural decisions, what the framing does not commit
  to, and pointers to all related docs.
- **`docs/runtime/PUBLIC_API_CONTRACT.md`**: Added SDK Bridge Role section
  naming `aindy-sdk` as the universal interface targeting both local-install
  and cloud-hosted deployment contexts. Bumped `last_verified` to 2026-05-25.
- **`TECH_DEBT.md`**: Added `DEBT-COMPAT-1` — cross-version compatibility
  story between runtime and SDK. Deferred; trigger condition is when two
  runtime versions exist simultaneously in the wild.

### Fixed — DRIFT-1 + reordering guard: first-party bootstrap allowlist ratified, list_supported_sandbox_runners ordering frozen (2026-05-25)

**DRIFT-1 (docs-only, no runtime behavior change):**

- **`AINDY/platform_layer/extension_execution_model.py`** —
  `manifest-bootstrap:first-party-app` surface entry: `execution_path`
  updated from `"...restricted runtime-owned registration allowlist"` to
  `"...runtime-owned registration capability gate"`; `notes` updated from
  `"Registration-time capability checks use a narrower allowlist than
  runtime-built-in"` to `"...use the same allowlist as runtime-built-in —
  both are Tier 1 trusted kernel code under the isolation model."` This
  ratifies what the code has always done: `registry.py` lines 235–238
  explicitly assign `_FIRST_PARTY_ALLOWED_INPROC_EXTENSION_CAPABILITIES =
  _ALL_INPROC_EXTENSION_CAPABILITIES` with a three-line comment documenting
  the intent. `test_first_party_bootstrap_allows_all_registry_capabilities`
  in `tests/unit/test_extension_ownership.py` (unchanged) is the live
  evidence for this claim.
- **`AINDY/platform_layer/public_contract.py`** —
  `trusted_in_process_python.capability_boundary.first_party_bootstrap_default`
  updated from `"restricted-allowlist"` to `"full-runtime-owned-allowlist"`,
  matching `runtime_built_in_bootstrap_default`. Both fields now report the
  same value.
- **`docs/runtime/EXTENSION_TRUST_MODEL.md`** — Tier 1 first-party execution
  model bullet updated from "smaller default allowlist for `first-party-app`
  than for `runtime-built-in`" to the correct equivalence statement. Module-prefix
  restrictions (which modules may bootstrap, e.g. `AINDY.` vs `apps.`) are
  unchanged — those are distinct from capability allowlists. `last_verified`
  bumped to 2026-05-25.
- **`tests/unit/test_runtime_public_contract.py:354`** — updated assertion from
  `"restricted-allowlist"` to `"full-runtime-owned-allowlist"`.

**Reordering guard (preventative test, no code change):**

- **`TestListSupportedSandboxRunnersOperatorNote`**
  (`tests/unit/test_sandbox_runner.py`): 3 new tests asserting that each of
  the three `list_supported_sandbox_runners()` entries carries its explicit
  per-runner `operator_note`, not the posture-derived one from the
  `**sandbox_runner_assurance_posture(runner_type)` spread. Guards against a
  future dict-literal reordering that would silently place the spread after the
  explicit key, causing the posture note to override the per-runner one.

### Added — Sandbox status surfaces: HealthDashboard, /health/sandbox, CLI subcommand, platform_layer boundary (2026-05-25)

- **`platform/src/components/platform/HealthDashboard.jsx`**: Rewritten to
  render sandbox data the backend was already sending but the frontend was
  silently discarding. Added four new sections: Sandbox Posture (runner type,
  assurance class, requirement satisfaction, trust status, cert tier,
  platform/equivalence), Verification (method, kernel_observable, ceiling),
  Trusted Python (present flag, count, owner classes), and Runtime Conditions
  (conditional, shows code/classification/detail/component). Data paths:
  `health.plugin_sandbox_posture`, `health.sandbox_verification_posture`,
  `health.trusted_python_execution`, `health.runtime_conditions`.
- **`GET /health/sandbox`** (`AINDY/routes/health_router.py`): New dedicated
  endpoint (60/minute rate limit) returning 7 fields:
  `plugin_sandbox_posture`, `plugin_sandbox_platform`,
  `sandbox_verification_posture`, `trusted_python_execution`, `plugin_hosts`,
  `plugin_sandbox_attestation`, `runtime_conditions`. Integrators no longer
  need to parse the full `/health` blob. Test:
  `tests/api/test_version_api.py::test_health_sandbox_route_returns_posture`.
- **`aindy-runtime sandbox` CLI subcommand** (`AINDY/runtime_only.py`):
  `main()` now dispatches `sys.argv[1] == "sandbox"` to `_run_sandbox_check()`,
  which prints the full sandbox posture as JSON to stdout, exits 0 when
  requirements satisfied, 1 when not, 2 on unexpected error. 8 new tests in
  `tests/unit/test_runtime_cli.py` covering dispatch routing, exit codes, JSON
  validity, payload content, and error handling.
- **`AINDY/platform_layer/__init__.py` boundary enforcement**: `PUBLIC_MODULES`
  frozenset added as the machine-readable public surface. Enforced by
  `tests/unit/test_platform_layer_boundary.py` (3 tests: `PUBLIC_MODULES`
  matches `PUBLIC_API_CONTRACT.md`, `__all__` derives from `PUBLIC_MODULES`,
  every declared module has a `.py` file on disk). Prevents the three sources
  of truth — contract doc, `__init__.py`, and filesystem — from drifting
  independently.
- **`GET /health/sandbox` added to `docs/runtime/PUBLIC_RUNTIME_SURFACES.md`**
  under Experimental HTTP Surfaces.

### Changed — Non-breaking: `operator_note` field added to all `sandbox_runner_assurance_posture` branches (2026-05-25)

- **`AINDY/platform_layer/sandbox_runner.py` — `sandbox_runner_assurance_posture()`**: Added
  `operator_note` field to all four return branches. The note clarifies the relationship
  between `assurance_ceiling` (the highest tier the runner is structurally capable of
  reaching) and `verification_method` (the evidence method actually used), which are
  semantically distinct and easy to conflate when reading `/health/sandbox` or
  `/api/version` output.
  - `RUNNER_STRONG_SANDBOX_VM` kernel-observable branch: note states that both fields
    reflect achieved kernel-observable evidence.
  - `RUNNER_STRONG_SANDBOX_VM` worker-self-report branch: note states that both fields
    reflect live authenticated-RPC probe evidence.
  - `RUNNER_CONTAINERIZED_OCI`: note clarifies that `verification_method` is `"none"`
    because only `strong_sandbox_vm` runs post-launch probes; the ceiling reflects
    structural capability, not active probing.
  - `RUNNER_INSECURE_DEV_SUBPROCESS` (fallback): note states both fields reflect the
    absence of any sandbox boundary or isolation evidence.
- **`RUNNER_CONTAINERIZED_OCI` `ceiling_note` rewritten**: Previous text read
  `"Same limitation as strong_sandbox_vm."` — replaced with an accurate description:
  `"Container runner reaches worker-self-report-verified when probed; kernel-observable
  evidence is unavailable for shared-kernel container sandboxes."` No existing
  `assurance_ceiling` or `verification_method` values changed.
- **Non-breaking**: `operator_note` is an additive new field. No existing field values
  were modified (except `ceiling_note` on `RUNNER_CONTAINERIZED_OCI` which was
  corrected). Consumers reading only `assurance_ceiling` and `verification_method`
  are unaffected.

### Added — C2/NF-2, NF-8: Contract decision recorded and trust model matrix rewritten (2026-05-24)

- **`docs/runtime/EXTENSION_TRUST_MODEL.md` — Supported Platform Sandbox Matrix**
  (NF-8): Windows and macOS entries rewritten. Both now read
  `production-safe third-party plugin sandbox support: yes, when the configured
  container runtime is in Linux-containers mode`. Previous entries read `no`. New
  `container hardening` bullet for each platform describes that Linux kernel
  hardening controls (`no_new_privileges`, `drop_all_capabilities`, `pids_limit`,
  `seccomp`, `apparmor`, `selinux_label`) run inside the container's Linux kernel
  under the host virtualization layer and are not host-introspectable. New
  `degraded mode` entry for Windows describes Windows-containers mode fail-closed
  behavior. Linux and Other entries are unchanged.
- **`docs/runtime/EXTENSION_TRUST_MODEL.md` — Important Implications** (NF-8):
  Rewritten. "documented Linux containerized guarantees" → "documented Linux
  container guarantees, detected by querying `OSType`." Removed Linux-only
  framing for production-safe container support. Added explicit statement that
  non-Linux hosts can reach container-grade certification but not strong-sandbox
  or `hostile-third-party` certification. Added statement that `containerized_oci`
  on Windows and macOS in Linux-containers mode is production-safe for
  `single-instance`, `distributed-api`, and `distributed-worker` profiles.
- **`docs/runtime/EXTENSION_TRUST_MODEL.md` — Production-Safe Third-Party Plugin
  Sandbox Semantics** (NF-2): New subsection documenting the contract decision.
  Defines "production-safe third-party plugin sandbox" as a property of the
  container backend (`OSType=linux`), not the host OS. Documents the two
  detection conditions and their evaluation via `_detect_linux_container_backend`.
  Confirms strong-sandbox guarantees remain Linux-host-bound. Cross-references
  live verification evidence: `sandbox_certification_profile` returned
  `tier_status: certified` at `container-sandbox-certified` on Windows + Docker
  Desktop with all five hardening controls accepted by the container kernel.
- **`ISOLATION_MODEL_PLAN.md` Gap 4 and C2 reopen entries**: Annotated as
  CLOSED. Gap 4 retitled "PARTIALLY CLOSED — container-grade closed (C2,
  2026-05-24); strong-sandbox remains deferred (C3)." C2 reopen entry updated
  with closure evidence and C3 forward pointer.
- **`TECH_DEBT.md`**: Added closed C2 entry with live verification evidence.
  Added open C3 entry for cross-platform strong-sandbox as the appropriate
  follow-up gap, with its own reopen condition
  (`tier_status: certified` at `strong-sandbox-certified` on a non-Linux host).
- **This closes C2.** The C2 reopen condition — "a non-Linux host platform
  produces a sandbox runner type passing the shared worker policy certification
  suite with assurance class at or above `container-grade-sandbox`" — is met.
  C3 (strong-sandbox cross-platform parity) is now the tracked follow-up.

### Added — C2/NF-5: Certification suite proves container-sandbox-certified is platform-neutral (2026-05-24)

- **`TestContainerSandboxCertificationCrossPlatform`**
  (`tests/unit/test_plugin_sandbox_certification.py`): 11 new test cases proving
  `sandbox_certification_profile` reaches `tier_status: "certified"` at
  `container-sandbox-certified` on simulated Windows and macOS hosts (positive: Linux,
  Windows + Linux backend, macOS + Linux backend), and stays uncertified when conditions
  are not met (negative: Windows-containers mode, no runtime, no pinned digest,
  wall-clock-only limits). One parametrized diagnostic case (4 sub-cases) confirms each
  of the four `launch_attestation` verified fields — `backend_identity`, `runtime_identity`,
  `mount_mode`, `resource_limit_mode` — is independently required.
- **`sandbox_certification.py` required zero changes** — confirmed by audit: the function
  contains no `platform.system()` calls and reads `platform_matrix["current_environment"]`
  which is now a dynamic runtime-resolved dict produced by `_detect_linux_container_backend`.
  Tests inject both `runner_metadata` and `platform_matrix` as synthetic dicts so no
  subprocess calls or Docker invocations are made.

### Added — C2/NF-1, NF-4, NF-7: Non-Linux hosts with Docker Desktop in Linux mode become production-safe (2026-05-24)

- **`_platform_matrix_entry`** (`AINDY/platform_layer/sandbox_runner.py`): new
  `linux_container_backend_available: bool` parameter. The
  `production_safe_third_party_plugin_execution` field is now computed as
  `(linux AND runtime_available) OR (runtime_available AND linux_container_backend_available)`,
  allowing Windows and macOS hosts running Docker Desktop or Podman in Linux-container
  mode to receive `production_safe=True`. The Linux kernel-control reporting
  (`available_hardening_controls`) remains Linux-host-only (honesty principle: those
  controls are active inside the container VM but are not host-introspectable). New
  `degraded_modes` entries distinguish "Linux containers via host virtualization" from
  "container runtime present but not a Linux-container backend". `operator_note` updated.
- **`sandbox_platform_capability_matrix`**: calls `_detect_linux_container_backend` once
  and threads `linux_container_backend_available` into the `current_environment` entry;
  static platform entries (`supported_platforms`) pass `True` only for the Linux entry
  and `False` for all others (declared support model, not detection-dependent). New
  top-level key `current_container_backend_detection` surfaces the full detection result
  dict for operator visibility (e.g., `GET /api/version`). `support_contract` gains the
  new `production_safe_third_party_supported_host_platforms` key — the dynamically resolved
  list of platforms where the running runtime can deliver production-safe third-party plugin
  execution; starts as `["linux"]` and grows to include the current non-Linux platform when
  backend detection returns `linux_container_backend: True`. Existing
  `production_safe_container_supported_host_platforms` key is unchanged.
- **NF-6 auto-resolved**: `extension_execution_model_contract()` queries
  `production_safe_third_party_supported_host_platforms` from `support_contract` to
  populate `platform_support.production_safe_host_platforms` on the
  `dynamic-plugin-node:external-third-party` surface. That field now correctly reflects the
  active backend rather than silently resolving to `[]`.
- **`PRODUCTION_SAFE_CONTAINER_SUPPORTED_HOST_PLATFORMS`** constant is **unchanged** —
  it remains `(PLATFORM_LINUX,)` as the static declared support set.
- **Note**: `deployment_contract.py` validation paths continue to read the same
  `production_safe_third_party_plugin_execution` matrix field — they will benefit from this
  change automatically. NF-5 (certification suite tests on non-Linux platforms) is the next
  step to exercise that end-to-end path.
- **Unit tests** (`tests/unit/test_sandbox_runner.py`, `TestPlatformMatrixWithLinuxContainerBackend`):
  7 cases; plus 1 NF-6/NF-7 integration case confirming `extension_execution_model_contract()`
  populates `production_safe_host_platforms` on Windows with a Linux backend. Two existing
  platform-matrix tests updated to patch `subprocess.run` (determinism — `_detect_linux_container_backend`
  now shells out on non-Linux hosts).

### Added — C2/NF-3: Linux container backend detection helper (2026-05-24)

- **`_detect_linux_container_backend(container_runtime)`**
  (`AINDY/platform_layer/sandbox_runner.py`): new module-level helper that
  determines whether the configured container runtime is currently operating
  as a Linux-containers backend. Returns a structured result dict with
  `runtime`, `runtime_available`, `linux_container_backend`, `os_type`,
  `detection_method`, `detection_error`, and `operator_note` keys.
  Detection logic: on Linux hosts the binary presence alone is sufficient
  (`detection_method: "shutil_which_only"`); on non-Linux hosts the helper
  shells out to `{runtime} info --format '{{json .}}'` and inspects the
  `OSType` field (`detection_method: "docker_info_json"`). Fails closed on
  timeout, non-zero exit, `FileNotFoundError`, or JSON parse failure
  (`linux_container_backend: False`). Not yet wired into
  `_platform_matrix_entry` — that is NF-1 / NF-4.
- **Unit tests** (`tests/unit/test_sandbox_runner.py`,
  `TestDetectLinuxContainerBackend`): 9 cases covering Linux/Windows/macOS
  host paths, timeout, invalid JSON, non-zero exit, and unavailable runtime.

### Added — IDEM-9: EffectRecord TTL cleanup (2026-05-24)

- **Cleanup job** (`AINDY/platform_layer/scheduler_service.py`):
  `_cleanup_expired_effect_records()` registered as a 24-hour interval APScheduler job.
  Deletes finalized `effect_records` rows (status ≠ `pending`, `completed_at IS NOT NULL`)
  older than 90 days in batches of 10,000 rows per commit. Pending rows are never deleted.
  Stale pending rows (older than 1 hour) trigger a `WARNING` for operator visibility.
  Constants: `EFFECT_RECORD_TTL_DAYS=90`, `EFFECT_RECORD_CLEANUP_INTERVAL_HOURS=24`,
  `EFFECT_RECORD_DELETE_BATCH_SIZE=10_000`.
- **Migration 0004** (`alembic/versions/0004_effect_records_completed_at_index.py`):
  Adds `ix_effect_records_completed_at_status` — composite partial index on
  `(completed_at, status) WHERE completed_at IS NOT NULL` — to support the cleanup query
  at production volume. Idempotent (`IF NOT EXISTS`).
- **ORM model** (`AINDY/db/models/effect_record.py`): `ix_effect_records_completed_at_status`
  added to `EffectRecord.__table_args__`. `SCHEMA_CONTRACT_VERSION` bumped to "2026-05-24.1".
  `scripts/schema_version_baseline.json` regenerated.
- **Unit tests** (`tests/unit/test_effect_record_cleanup.py`): 6 tests — no-op path,
  finalized-row deletion, multi-batch loop, single-full-batch boundary, stale-pending
  warning, exception isolation.
- **Integration test** (`tests/integration/test_effect_record_cleanup_e2e.py`): 1 test —
  verifies expired row deleted, pending row preserved, recent row preserved against real
  Postgres. IDEM-9 closed in `TECH_DEBT.md`.

### Added — Idempotency layer: NF-1 through NF-5 (2026-05-24)

- **NF-1** (`AINDY/db/models/effect_record.py`, `alembic/versions/0003_effect_records.py`):
  New `EffectRecord` ORM model and Alembic migration 0003. Table stores per-syscall
  idempotency records keyed by `action_id` (SHA-256). `SCHEMA_CONTRACT_VERSION` bumped
  to "2026-05-24".
- **NF-2** (`AINDY/core/retry_policy.py`): `RetryPolicy` dataclass gains
  `execution_guarantee: str = "AT_LEAST_ONCE"` field. `AGENT_HIGH_RISK` constant sets
  `execution_guarantee="EXACTLY_ONCE"`. `_resolve_policy_for_eu()` in `execution_gate.py`
  serialises the field into `ExecutionUnit.extra["retry_policy"]`.
- **NF-3** (`AINDY/core/execution_gate.py`): `compute_action_id(action_type, input_payload, scope)`
  returns a deterministic SHA-256 hex digest used as the idempotency key.
- **NF-4** (`AINDY/runtime/nodus_adapter.py`, `AINDY/runtime/flow_engine/runner_steps.py`):
  `is_retryable_error()` wired into agent step and flow node retry loops. Non-transient
  errors (permission denied, 404, unauthorized, etc.) skip retry immediately.
- **NF-5** (`AINDY/kernel/syscall_dispatcher.py`): Idempotency gate inserted in
  `SyscallDispatcher._dispatch()` between Step 2e (deprecation check) and Step 3
  (handler execution). For `EXACTLY_ONCE` syscalls the gate checks `effect_records`
  before calling the handler; a cache hit returns the stored result without re-executing.
  AT_LEAST_ONCE syscalls are completely unaffected. Gate EU lookup is try/except wrapped
  (graceful skip if EU unavailable); EffectRecord write is a hard invariant.
  `_resolve_effect_record` and `_complete_effect_record` use `db.commit()` (not `flush()`)
  so pending and final EffectRecord states are durable across session close.
- **NF-1 fix** (`AINDY/db/models/effect_record.py`): `server_default` for the UUID primary
  key uses `text("gen_random_uuid()")` instead of a bare string literal, preventing
  SQLAlchemy from quoting it as a literal UUID value on Postgres.
- **Schema baseline** (`scripts/schema_version_baseline.json`): updated to reflect the
  corrected `effect_record.py` model hash at version "2026-05-24".

### Added — IDEMPOTENCY_CONTRACT.md (2026-05-24)

- `docs/runtime/IDEMPOTENCY_CONTRACT.md`: canonical contract for effect-level
  idempotency. Covers three enforcement layers (DB constraints, Alembic migration
  idempotency, NF-5 effect gate), 8 required invariants, EffectRecord state machine,
  action_id derivation contract, execution guarantee labels, interaction with
  EXECUTION_CONTRACT.md and RETRY_POLICY.md, exclusion scope, enforcement/verification
  matrix, and 5 open operational questions.

### Added — Platform UI sub-project (2026-05-24)

- `platform/` — standalone Vite + React 19 SPA (`@aindy/platform-ui`) that
  consumes `@aindy/ui-kit` for all shared surfaces. Replaces the previous
  arrangement where the monolith served platform components.
- 7 platform components copied and adapted: `AgentConsole`, `FlowEngineConsole`,
  `ObservabilityDashboard`, `HealthDashboard`, `AgentApprovalInbox`,
  `AgentRegistry`, `RippleTraceViewer`. `ExecutionConsole` replaced with a
  runtime-only stub (domain analytics panels are monolith-only).
- API modules (`agent.js`, `operator.js`, `platform.js`, `analytics.js`,
  `rippletrace.js`) present locally; `_core.js` and `_routes.js` re-export
  from `@aindy/ui-kit`.
- `ErrorBoundary.jsx` simplified for runtime: no `reportClientError` call.
- `AINDY/routing.py`: `StaticFiles(html=True)` mounted at `/platform` after
  `enforce_registered_route_execution` so platform API routes keep full
  priority. Mount is skipped gracefully if `platform/dist/` is absent.
- Build: `cd platform && npm install && npm run build` (must run before serving).

### Added — Alembic migration layer + idempotency fixes (2026-05-23)

- Added Alembic to `aindy-runtime` (`alembic==1.17.0` in deps). Runtime uses
  `alembic_version_runtime` table to avoid conflicts with monolith `alembic_version`.
- Migration `0001_runtime_baseline`: empty baseline — stamps existing schema-bootstrapped
  deployments at the Alembic split point.
- Migration `0002_idempotency_constraints`: closes IDEM-2, IDEM-3, IDEM-4, IDEM-5.
  Adds partial unique indexes on webhook_subscriptions, platform_api_keys, execution_units,
  dynamic_flows, dynamic_nodes. Includes deduplication step for existing data.
- `include_object` filter in `alembic/env.py` restricts autogenerate to runtime-owned tables.
- 3 new integration tests in `test_schema_contract.py` verify Alembic version table,
  head revision, and all idempotency indexes.

### Fixed — Idempotency audit findings (2026-05-23)

- **IDEM-1** (`AINDY/kernel/syscall_registry.py`): `VersionedSyscallRegistry.__setitem__`
  now raises `ValueError` on conflicting re-registration with a different handler.
- **IDEM-8** (`AINDY/apscheduler/schedulers/background.py`): Stub `BackgroundScheduler`
  now raises `ConflictingIdError` when `add_job()` is called with a duplicate id and
  `replace_existing=False`, matching real APScheduler behavior.

### Changed

- SDK extraction complete. `AINDY/sdk/` removed from `aindy-runtime`.
  `aindy-sdk` is now a standalone package at
  https://github.com/Masterplanner25/aindy-sdk-
  with its own CI, 47 passing tests, and independent release cycle.
  `aindy-runtime` no longer ships client code.

### Gap C1 Scope B1 - Kernel-Observable Post-Launch Verification On Linux (2026-05-23)

Gap C1 Scope B1 - Kernel-observable post-launch verification on Linux. Added
`AINDY/platform_layer/kernel_proc_reader.py` implementing unprivileged `/proc`
reads for seccomp status, cgroup membership, and namespace IDs.
`_verify_post_launch_state` now layers kernel evidence on top of the existing
RPC probe on Linux hosts. `verification_method` transitions to
`kernel-observable` and `assurance_ceiling` transitions to
`kernel-observable-verified` when evidence is available. Non-Linux hosts remain
at `worker-self-report-verified`. No new processes. No privilege escalation.

### Gap C1 Scope A - Machine-Readable Sandbox Verification Posture (2026-05-23)

Gap C1 Scope A - Sandbox verification posture now machine-readable. Added
`verification_method` (`worker-self-report`) and `assurance_ceiling`
(`worker-self-report-verified`) to `/api/version` sandbox capability metadata
and `/health` `sandbox_verification_posture`. Kernel-observable verification
(Scope B) remains deferred.

### Hygiene Pass — Dev Environment, CI Hardening, Subsystem Contract Tests (2026-05-23)

Four-item hygiene pass covering dev environment reliability, supply chain
security, and contract-level test coverage for three runtime subsystems.

**Item 1 — prometheus_client missing from dev install (no file change)**

`prometheus-fastapi-instrumentator>=6.1.0` was already in `pyproject.toml`
main `dependencies`. The dev environment had been set up with
`pip install -e .[test] --no-deps` (matching CI). Fix: run
`pip install -e .[test]` without `--no-deps` to pick up transitive deps.

**Item 2 — `.env.example` and `.gitignore`**

- `.env.example` created at repo root with five documented groups: required
  boot, boot mode, schema control, optional infrastructure, local smoke test.
- `.gitignore` updated to include `.env` (was missing).

**Item 3 — GitHub Actions SHA-pinning**

All floating action tags replaced with pinned commit SHAs across both
workflow files:

- `.github/workflows/runtime-ci.yml`: `actions/checkout@…# v4` (×4),
  `actions/setup-python@…# v5` (×4), `actions/cache@…# v4` (×1).
- `.github/workflows/release-staging.yml`: `actions/checkout@…# v4`,
  `actions/setup-python@…# v5`, `actions/upload-artifact@…# v4`.

**Item 4 — Subsystem contract tests**

Three new test files under `tests/unit/`, each marked `@pytest.mark.runtime_only`:

- `test_worker_contract.py` — 7 tests for `WorkerHealthServer`: construction,
  check registration, start/stop lifecycle (ephemeral port 0), HTTP 200/503/404
  response correctness, idempotent `start()`.
- `test_watcher_contract.py` — 13 tests for classifier (`classify()` covering
  idle/work/distraction/communication/unknown paths and browser title patterns),
  `VALID_SIGNAL_TYPES`, `VALID_ACTIVITY_TYPES`, `parse_timestamp()`, and
  `SessionTracker` state machine transitions through IDLE → CONFIRMING_WORK →
  WORKING with `session_started` event emission.
- `test_nodus_runtime_contract.py` — 5 tests for `AINDYMemoryBridge`
  (constructor, `_safe_node()` from dict, from object, null-tags default) and
  `AINDYNodusRuntime` subclass assertion (skipped if nodus-lang absent).

**SDK deferred:** `AINDY/sdk/` is a self-contained `aindy-sdk 1.0.0` package
(stdlib-only, own `pyproject.toml`, own `tests/`, own `examples/`). It does
not belong in this repo long-term. Documented in `TECH_DEBT.md`. SDK test
coverage intentionally omitted from this pass.

**Verification:** 245 passed, 1 skipped (up from 220/1). Non-zero coverage on
all three targeted subsystems.

---

### Contract Clarification — Tiered Isolation Model (2026-05-23)

Adopted the Tiered Isolation Contract vocabulary throughout runtime governance
docs. No code or test changes in this pass.

**What changed:**

- `docs/runtime/EXTENSION_TRUST_MODEL.md` — Introduced explicit Tier 1 /
  Tier 2 vocabulary. Renamed "Trusted Extension Classes" to "Tier 1 Trusted
  Kernel Code." Removed all "residual exception," "privileged exception," and
  "explicit privileged exception set" language. Added Tier 1 attestation
  exclusion paragraph to the Assurance Reporting section. Updated Operational
  Guidance to describe first-party manifest bootstrap as intentional Tier 1
  kernel code rather than a transitional exception.

- `docs/runtime/EXTENSION_CAPABILITIES.md` — Added "Tier Model Scope"
  subsection explicitly distinguishing Tier 1 registration gates from Tier 2
  execution confinement. Updated the manifest-bootstrap Enforcement entry to
  name Tier 1 kernel-resident execution.

- `docs/runtime/PUBLIC_RUNTIME_SURFACES.md` — Added Tier 1 / Tier 2 tier
  labels to the Extension Registration Surfaces section. Updated the Ownership
  model subsection to name each ownership class's tier. Removed the
  "extraction-era architecture" transitional framing from the experimental
  classification reason.

**What the tiered model says:**

- Tier 1 (trusted-operator kernel-resident): `runtime-built-in` and
  `first-party-app` bootstrap code, kernel-resident callables, and
  runtime-built-in plugin nodes run in the main interpreter by design.
  They are not exceptions to a more-isolated baseline.
- Tier 2 (third-party externalized): All `external-third-party` execution
  goes through the isolated plugin-host subprocess boundary. No exceptions.

**Deferred (documented in ISOLATION_MODEL_PLAN.md):**

- Strong-sandbox live verification (plan item C1)
- Cross-platform strong sandbox (plan item C2)

---

### Code Change — Two-Tier Execution Model Enforced in Contract and Tests (2026-05-23)

Removed the `capability-confined-in-process-exception` execution model class
and reclassified all Tier 1 surfaces. The published contract now exposes exactly
two execution model classes. The public contract test suite asserts the two-tier
model.

**What changed:**

- `AINDY/platform_layer/extension_execution_model.py` — Removed
  `EXECUTION_MODEL_CAPABILITY_CONFINED_IN_PROCESS_EXCEPTION` constant and the
  corresponding third entry from `execution_model_classes`. Reclassified
  `manifest-bootstrap:runtime-built-in` and `manifest-bootstrap:first-party-app`
  `execution_model_class` from the removed constant to `EXECUTION_MODEL_KERNEL_RESIDENT`.
  Updated `registration_boundary` for all Tier 1 surfaces
  (`manifest-bootstrap:*`, `registry-kernel-callable:*`,
  `runtime-callback-worker:*`, `dynamic-plugin-node:runtime-built-in`) from the
  removed constant to `"registration-capability-gate"`. Updated
  `attestation_scope.plugin_sandbox_attestation.notes` and `operator_note` to
  use Tier 1 / Tier 2 vocabulary.

- `tests/unit/test_runtime_public_contract.py` — Updated
  `test_runtime_public_contract_publishes_extension_execution_model_matrix` to
  assert exactly two execution model classes (`"kernel-resident"` and
  `"isolated-externalized"`), assert `"capability-confined-in-process-exception"`
  does not appear in the contract, assert `manifest-bootstrap:runtime-built-in`
  and `manifest-bootstrap:first-party-app` surfaces have
  `execution_model_class = "kernel-resident"`, and assert
  `registry-kernel-callable:first-party-app` has
  `registration_boundary = "registration-capability-gate"`.

**Verification:** 220 passed, 1 skipped across the full test suite.

---

### Production Hardening - Dependency Pins, Async Context Coverage, and Schema CI (2026-05-23)

Pinned the remaining loose observability dependencies, added import-contract
coverage for the async execution context helper, and enforced schema contract
version bumps in CI when runtime-owned ORM models change.

**What changed:**

- `pyproject.toml` and `AINDY/requirements.txt` - Replaced the six loose
  lower-bound observability constraints with exact pins matching the currently
  installed working versions: `opentelemetry-api==1.42.1`,
  `opentelemetry-sdk==1.42.1`,
  `opentelemetry-instrumentation-fastapi==0.63b1`,
  `opentelemetry-exporter-otlp-proto-grpc==1.42.1`,
  `prometheus-fastapi-instrumentator==7.1.0`, and
  `python-json-logger==4.1.0`.

- `tests/unit/test_async_execution_context.py` - Added runtime-only tests for
  `activate_async_execution_context`, `deactivate_async_execution_context`, and
  `is_async_execution_active`. The module now has explicit coverage for import,
  default inactive state, activation, and token-based restoration.

- `scripts/check_schema_version.py` and
  `scripts/schema_version_baseline.json` - Added a standalone schema contract
  checker that hashes the runtime-owned ORM model sources
  (`AINDY/db/models/*.py` plus `AINDY/memory/memory_persistence.py`), imports
  `SCHEMA_CONTRACT_VERSION`, and fails when ORM definitions change without a
  matching version bump. The initial committed baseline records the current hash
  and version.

- `.github/workflows/runtime-ci.yml` - Added
  `python scripts/check_schema_version.py` to the `runtime-contracts` job after
  dependency installation and before pytest.

**Verification:** `pip install -e .[test]` succeeded. `pytest --tb=short -q`
passed at 249 passed, 1 skipped after the new async context tests. The
runtime-only `/api/version` smoke check still reported `boot_profile =
platform-only` and `app_plugins_loaded = false`. The schema checker created its
baseline, failed with the expected contract message when a model-file hash was
temporarily changed without a version bump, and returned to a clean pass after
reverting the temporary change.
