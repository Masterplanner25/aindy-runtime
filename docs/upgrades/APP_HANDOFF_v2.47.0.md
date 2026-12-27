---
title: "App Handoff — Runtime v2.47.0"
api_version: "1.0"
last_verified: "2026-12-27"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.47.0

This release changes one behaviour (DEC-155), removes one undocumented startup step, and makes five
modules you already import public (DEC-152). There's no schema step: Alembic stays at `0022` and the
schema contract at `2026-11-09`. No route started enforcing a scope, and no Python dependency moved.
No ui-kit or aindy-sdk release.

You are on **2.46.0**. Bump the `constraints.txt` pin to `==2.47.0` and release it as
`docs/operations/DEPLOYMENT.md` §7 says.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v; from AINDY.platform_layer.llm_client import LLMProviderNotConfiguredError; print(v.__version__, LLMProviderNotConfiguredError.failure_class)"
> # expect: 2.47.0 fatal
> ```

**Upgrade Path Guard:** this release has no runtime schema change, so the guard's main job passes
trivially. Its `negative-control` job, which injects drift and requires exit 3, is the half that
carries meaning here.

---

## 1. A provider with no API key is no longer called (DEC-155, #1188)

Before: when a provider had no key (`OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `AZURE_OPENAI_API_KEY` with its
endpoint, `ANTHROPIC_API_KEY`), the client used a placeholder key and sent the request anyway. The
request body went over the network and came back 401.

Now the call is refused locally with `LLMProviderNotConfiguredError`, a subclass of `LLMCallError`
with `failure_class = "fatal"`, and nothing is sent. It is not retried, does not open the circuit,
and reserves no budget. Where it is recorded, it is `external.call.rejected` (operational), not
`external.call.failed` + `error.external_call` (audit).

**What to check on your side:**
- **A provider chain with an unkeyed provider in it** now moves to the next provider at once, instead
  of after a 401. If you count `external.call.failed` per provider, the unkeyed one stops appearing
  there; look for `external.call.rejected` instead.
- **Code that catches `LLMCallError`** catches this too. Code that matches a 401 or "Incorrect API key"
  text will not see one any more.
- **Per-user provider keys (FR-59)** are unchanged: a user's own key is passed explicitly.
- **With every key set, nothing changes.**

## 2. The `ENV=dev` startup API-key step is removed (#1187)

When `ENV` was exactly `dev` (not `development`) and `AINDY_API_KEY` was set, startup created a
platform API key from `AINDY_API_KEY`. That step is gone. Nothing is deleted from the database.

**Asked:** if any of your servers ever ran with `ENV=dev`, check for a platform key named `dev-key`
and revoke it if you do not use it:

```sql
SELECT id, user_id, key_prefix, scopes, is_active, created_at FROM platform_api_keys WHERE name = 'dev-key';
```

Admin and keys come from the documented paths: `AINDY_BOOTSTRAP_ADMIN_EMAIL` or
`aindy-runtime auth promote-admin <email>` for admin, and `POST /platform/keys` for keys.

## 3. Five modules you import are now public (DEC-152, #1106)

`AINDY.agents.runtime_api`, `AINDY.platform_layer.connector_service`,
`AINDY.platform_layer.email_channel`, `AINDY.platform_layer.provider_keys` and
`AINDY.platform_layer.llm_client` are now on `PUBLIC_API_CONTRACT.md`'s public list. From this release,
a change to their importable names is announced in the changelog as an API change. The 19 other
runtime modules your code imports outside the contract are listed as transitional (12 from `apps/`,
7 from your tooling and `alembic/`). Nothing changes in your code.

## 4. Asks for your repo

1. **An import guard (API-CONTRACT-UNENFORCED-1).** Add a test that fails on any `AINDY.*` import in
   the app that is on neither of `PUBLIC_API_CONTRACT.md`'s lists (public or transitional). Nothing
   checks app → runtime imports today, which is how 24 undeclared ones built up. The two lists in
   that doc are the source; the runtime keeps them current.
2. **Heads-up, no action yet (ALEMBIC-TABLE-LIST-1).** Both repos hand-copy `_RUNTIME_TABLES`. The
   runtime's copy lacks 5 of its own tables, and yours lacks 6 plus `memory_nodes`. The runtime will
   first derive its own list and guard it. A later handoff will then ask you to import that list
   instead of copying it.

## 5. Your register

**Opens:** nothing. **Closes:** nothing. **Asked:** the pin bump, the deploy, the confirm line, the
`dev-key` check, and the import guard (ask 1).
