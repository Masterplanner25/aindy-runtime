---
title: "App Handoff — Runtime v2.45.1"
api_version: "1.0"
last_verified: "2026-12-22"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.45.1

A patch release for dependencies. No schema step: Alembic stays at `0022` and the schema contract at `2026-11-09`.
No route started enforcing a scope, and no runtime code changed. No ui-kit or aindy-sdk release.

You are on **2.45.0**. Bump the `constraints.txt` pin to `==2.45.1` and release it as `docs/operations/DEPLOYMENT.md`
§7 says.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('pymongo'), m.version('cryptography'))"
> # expect: 2.45.1 4.20.3 51.0.1
> ```

---

## 1. pymongo 4.19.0 → 4.20.3: upstream security fixes (#1093)

pymongo 4.20.1 and 4.20.2 fix four CVEs. One is an over-read in the BSON C extension; the others harden OCSP
stapling, sanitise parse errors and improve credential validation. Reaching the decoder bug needs a hostile or
impersonated Mongo server. Your social layer talks only to the Mongo you configure in `MONGO_URL`.

**Your code is unaffected by the 4.20 removals.** We read your `main`: `apps/social` imports only `pymongo.errors`
and `pymongo.database.Database`. 4.20 removed the beta `*PREVIEW` encryption query types and `TextOpts`, and GridFS
by-name methods now refuse a non-string filename. You use none of them.

## 2. cryptography 50.0.1 → 51.0.1 (#1080)

A major version. The runtime's Fernet (stored MCP OAuth client secrets), AES-GCM (per-user provider keys) and
Ed25519 (extension signing) data made under 50 was checked to open and verify under 51, so nothing needs
re-encrypting. If your own code uses cryptography: DSA is deprecated and X.509 parsing is stricter.

## 3. Other dependency changes (#1080, #1093)

- **OpenTelemetry 1.46.2.** A `grpcs://` or `tls://` value in `OTEL_EXPORTER_OTLP_ENDPOINT` now really uses TLS; it
  connected in plaintext before. A missing certificate file turns tracing off with a warning, and the API keeps
  running. Your compose files set no OTLP endpoint.
- **uvicorn 0.56.0.** Access logs show the request path as the client sent it (`/one%2Ftwo`, previously `/one/two`).
  A log filter that matches decoded paths needs a look.
- **httpx2 / httpcore2 2.18.1**, under the OpenAI and DeepSeek clients: a streamed line over 1,048,576 characters is
  refused, and `Proxy-Authorization` is dropped on cross-origin redirects.
- click 8.5.1, charset-normalizer 3.5.3, setuptools 84.2.1, ruff, and platform UI bumps (the runtime's own
  `/platform` UI, not yours).

## 4. Your register

Nothing opens or closes with this release. **Asked:** the pin bump, the deploy and the confirm line.
