---
title: "Extension Capabilities"
last_verified: "2026-12-25"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Extension Capabilities

This document defines the runtime-owned capability model for extension
execution surfaces. Source: `AINDY/platform_layer/extension_capabilities.py`
(policy version `2026-05-20`) and the plugin worker, `extension_worker.py`.

> **Verified against source 2026-12-25.** Corrected: first-party plugin nodes are confined too,
> not only third-party ones; the policy lists eight capabilities, not six; and the plugin host's
> guards are Python-level, with a writable per-call temp directory the published policy does not
> mention (`EXT-CAP-POLICY-DRIFT-1`).

## Scope

Capability confinement applies to **dynamic plugin nodes**, whoever owns them, and to third-party
webhook and flow registrations (contract-driven):

| Owner class | Surface | Authority model |
|---|---|---|
| `runtime-built-in` | any | `trusted-internal-ambient-authority` |
| `first-party-app` | `dynamic-plugin-node` | `isolated-explicit-capabilities` (runs in the plugin host) |
| `first-party-app` | any other | `trusted-internal-ambient-authority` |
| `external-third-party` | `dynamic-plugin-node` | `isolated-explicit-capabilities` |
| `external-third-party` | `webhook-node`, `webhook-subscription`, `dynamic-flow` | `contract-driven-surface` |
| — | `manifest-bootstrap` | `trusted-internal-ambient-authority` |

(`extension_authority_model()`; the old text said first-party code is never confined, but
`node_registry.py` runs first-party plugin nodes through the isolated host too.)

### Tier Model Scope

- **Tier 1 — trusted internal code** (`runtime-built-in`, `first-party-app` outside plugin
  nodes, manifest bootstrap). Registration-time capability checks are registration gates: they
  control what may be registered, not how it executes. After registration it runs in-process
  with no capability mediation.
- **Tier 2 — plugin nodes behind the isolated plugin host.** This is where the capability
  model below applies.

## Capability Set

`extension_capability_policy()["capabilities"]` lists eight: `memory.read`, `memory.write`,
`memory.delete`, `flow.run`, `event.emit`, `tool.invoke`, `outbound.http`, `outbound.mcp`.

What a surface may actually request is narrower:

| Surface | Supported | Default |
|---|---|---|
| `dynamic-plugin-node` | `memory.read`, `memory.write`, `flow.run`, `event.emit`, `tool.invoke`, `outbound.http` | none |
| `webhook-node`, `webhook-subscription` | `outbound.http` | `outbound.http` |
| `dynamic-flow` | none | none (data-only) |
| `manifest-bootstrap` | none | none |

`memory.delete` and `outbound.mcp` are in the list but **no extension surface supports them**
(they are syscall / agent-tool capabilities). Requesting an unsupported capability raises at
registration.

Never exposed to extensions: `secret.read`, `config.read`.

## Enforcement in the plugin host

A plugin node runs in a worker subprocess (`extension_worker.py`). Inside it, before the plugin
loads:

- **capabilities:** default none; each runtime-API call checks the granted set, and calls go
  through the syscall dispatcher or `execute_tool` on the host side;
- **no live objects:** no DB session or runtime object crosses into plugin code;
- **imports:** `AINDY.*` imports are refused except `AINDY`, `AINDY.platform_layer` and
  `AINDY.platform_layer.extension_runtime_api` (hook on `builtins.__import__`);
- **network:** `socket.create_connection`, `socket.connect` and `connect_ex` are refused unless
  `outbound.http` is granted; when granted, loopback and literal private/non-routable targets are
  still refused unless `AINDY_ALLOW_PRIVATE_EXTENSION_TARGETS=true`. A hostname is not checked
  against every address it resolves to;
- **files:** standard file APIs (`open`, `io.open`, `os.open`, `listdir`, `scandir`, and
  `pathlib` write/move/delete methods) may read only the plugin root and the Python runtime.
  **Writes are allowed into one per-invocation temp directory (`aindy-sandbox-*`), deleted after
  the call**; everywhere else they are refused. The published policy says `writes: deny`;
- **environment:** allowlist only: `PATH`, `PATHEXT`, `SYSTEMROOT`, `TEMP`, `TMP`, `WINDIR`; no
  secrets are injected.

★ **These are Python-level guards inside the worker process, not an OS sandbox**, and the
policy says so ("This is not a full OS sandbox"). `SECURITY_POSTURE.md` is explicit that the
runtime is not a zero-trust plugin host. Treat them as containment for trusted or reviewed
plugins, not a boundary against hostile code. The OS-level tier is the separate containerized
sandbox runner (`sandbox_runner.py`, `SANDBOX_ESCAPE_AUDIT.md`).

Webhook nodes and subscriptions are outbound HTTP integrations only. Dynamic flows are
data-only registrations.

## Operator Visibility

- `GET /api/version` publishes the machine-readable capability model under
  `public_contract.extensions.capability_model`
- dynamic node and webhook metadata publish:
  - `authority_model`
  - `granted_capabilities`
  - `resource_access`
