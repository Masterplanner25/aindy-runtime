---
title: "App Handoff — Runtime v2.44.0"
api_version: "1.0"
last_verified: "2026-12-07"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.44.0

**★ Security release: adopt promptly.** No schema step: Alembic stays at `0022` and the schema contract at
`2026-11-09`. Dependency and platform UI changes. No ui-kit or aindy-sdk release.

You are on **2.43.0**. Bump the `constraints.txt` pin to `==2.44.0` (your contract test moves the floor with it) and
release it as `docs/operations/DEPLOYMENT.md` §7 says: CI publishes `ghcr.io/masterplanner25/aindy-api:<sha>`, and
`deploy_stack.py <sha>` on the server recreates `api` and `mcp`.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> # expect: 2.44.0 6.4.0
> ```

---

## 1. nodus-lang 6.4.0, a security upgrade (#1046)

nodus-lang 6.1.0 → 6.4.0. Upstream 6.2.0 and 6.3.0 are security releases: **GHSA-q4rf-c4xg-8hf5 (critical)**,
GHSA-6qxw-vwfr-mxqv and GHSA-23q4-82vg-4x2v. Every earlier runtime release, 2.43.0 included, carries an affected
nodus-lang. **Upgrade promptly.** Your container gets the fixed nodus-lang from the runtime's pin. Your
`constraints.txt` must not hold nodus-lang below 6.4.0.

If your own code uses nodus directly (outside the runtime), three upstream changes are not additive:
- An import that resolves outside the project root fails.
- Code run through nodus's `nodus_execute` tool now runs with only its caller's authority.
- `syscall(...)` with a `nil` or list payload returns an error; pass `{}`.

Read nodus's 6.2.0–6.4.0 notes. Your `nodus_execute` and `memory.nodus.execute` flows are the runtime's syscalls,
not nodus's tool, and are unaffected.

## 2. Passwords over 72 bytes are refused when set (#1044, DEC-147)

Register, password change and password reset answer **400** for a new password over 72 UTF-8 bytes. Login is
unchanged: an account that registered with a longer password keeps logging in with it, and no stored hash is
invalidated. If your UI allows longer passwords, show the 400's reason, or cap the field at 72 bytes (not
characters: a non-ASCII character takes 2–4 bytes).

Alongside: **bcrypt 4.0.1 → 5.1.0** (no macOS Intel wheels; pip builds it from source there and needs Rust; Docker,
Linux, Windows and Apple Silicon are unaffected). **passlib 1.9.5 is the libpass fork** under the old name
(DEC-146); existing hashes verify, and rolling back is safe.

## 3. Tool-seam strict idempotency is the default (#1045, DEC-148)

`AINDY_TOOL_IDEMPOTENCY_STRICT` now defaults **on**: where the tool gate is engaged on PostgreSQL, a concurrent
duplicate of an `EXACTLY_ONCE` tool call waits for the first and replays its result. `0`/`false`/`no`/`off` opt out.
**This changes nothing for you today**: you declare no `EXACTLY_ONCE` tool, and `AINDY_TOOL_IDEMPOTENCY` (the gate
itself) stays off by default.

## 4. Smaller changes

- **`sys.v1.memory.similar`** (#1027, DEC-142), experimental, `memory.read`. `POST /memory/nodes/search` now
  dispatches it; its request, response and results are unchanged. Registry 24 syscalls; floor 24.
- **Trace Graph page** (#1030, DEC-144): the operator console's RippleTrace page now reads
  `/platform/observability/execution_graph/{trace_id}` and shows your registered graph when there is one. Your own
  RippleTrace viewer is unchanged.
- **Strong-sandbox attestation** (#1028, DEC-143): argv-derived fields read `requested_in_argv`, not `verified`.
  No deployment can select the strong runner today.
- **nodus-lang 6.0.2** (#1026): a raising guest workflow is recorded `failed`, not left `running`.
- **Dependency batch** (#1043): fastapi 0.165.0, httpx 0.29.0, cloudpickle 3.1.3, python-dotenv 1.2.4; platform UI
  bumps.

## 5. Your register

Nothing is open. **Asked in this release:** the pin and a prompt deploy (§1), the confirm line, and a look at your
password fields (§2).
