---
title: "Extension ABI"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Extension ABI

This document defines the runtime-owned extension ABI policy.

> **Re-verified 2026-12-26** against `AINDY/platform_layer/extension_abi.py` (`_SURFACE_POLICY`,
> policy `schema_version` `2026-05-20`) and `public_contract.py`. The surface list and the
> manifest rules held. Three corrections are inline:
> - Two experimental markers are never validated.
> - `deprecated_versions` is not emitted today.
> - The deprecated functions' removal window opened at 2.14 and they are still present (`EXT-ABI-REMOVAL-1`).

## Policy

- stable surface:
  - manifest ABI `aindy.extension.manifest/v1`
- experimental surfaces:
  - dynamic node registration ABI `aindy.extension.node-registration/v1alpha1`
  - webhook subscription ABI `aindy.extension.webhook-registration/v1alpha1`
  - dynamic flow registration ABI `aindy.extension.flow-registration/v1alpha1`
  - agent tool registration ABI `aindy.extension.agent-tool-registration/v1alpha1`
  - planner backend registration ABI `aindy.extension.planner-backend-registration/v1alpha1`

The machine-readable policy is exposed in `GET /api/version` under
`public_contract.extensions.abi`. That object holds `schema_version` and `surfaces`. Each surface
carries `stability`, `supported_versions`, `default_version`, `legacy_accepted` and `notes`.

**Where each version is checked** (`validate_extension_abi_version`):

| Surface | Checked at |
|---|---|
| manifest | `load_plugins` → `validate_extension_manifest_document`. An absent `abi_version` is accepted as `legacy-unversioned`. |
| dynamic-node-registration | the `POST /platform/nodes/register` request schema (`NodeRegistration`) and the declarative manifest entry |
| webhook-registration | the `POST /platform/webhooks` request schema (`WebhookSubscription`) and the declarative manifest entry |
| flow-registration | the `POST /platform/flows` request schema (`FlowDefinition`) and the declarative manifest entry |
| agent-tool-registration | **nowhere.** `agents.tool_registry.register_tool` takes no `abi_version`. |
| planner-backend-registration | **nowhere.** `registry.register_agent_planner_backend` takes no `abi_version`. |

The in-process Python entrypoints (`register_external_node`, `subscribe_webhook`,
`register_dynamic_flow`) do not take a version. They stamp the surface's default version on what
they record.

*Corrected 2026-12-26:* the last two markers are published in the policy and listed beside their
entrypoints in `public_contract.extensions`. No caller can send a version to them, so "rejected at
request validation time" below holds only for the node, webhook and flow surfaces.

## Compatibility Rules

- manifest ABI `v1` is the stable manifest contract
- legacy unversioned manifests are still accepted for backward compatibility
- unsupported manifest ABI versions are rejected at load time
- manifest profiles may carry:
  - trusted `plugins` bootstrap entries for runtime-built-in or first-party code
  - declarative `extensions` entries for external onboarding without bootstrap execution
- unsupported dynamic registration ABI versions are rejected at request validation time (node,
  webhook and flow surfaces; the agent-tool and planner-backend markers are labels only, see above)
- experimental ABI versions are explicit compatibility markers, not stability claims

## Operator Meaning

- a versioned manifest means the runtime can validate the manifest shape before trusted bootstrap
  or declarative extension onboarding
- a versioned registration payload means the runtime can reject incompatible clients clearly
- experimental ABI markers do not imply long-term compatibility across minor releases

## Deprecation and Forward-Compatibility Policy

**Stable ABI versions** (currently: `aindy.extension.manifest/v1`) follow a minimum two-minor-release
support window:

1. When a new stable ABI version ships (e.g. `manifest/v2`), the previous stable version
   (`manifest/v1`) enters the deprecation window but continues to be accepted.
2. The deprecated version is flagged in `GET /api/version` under
   `public_contract.extensions.abi.deprecated_versions` from that release onward. *(As of
   2026-12-26 no such key exists, because nothing has been deprecated. `extension_abi_policy()`
   must gain it in the release that first deprecates a version.)*
3. The deprecated version is removed no earlier than two minor runtime releases after the
   newer stable version shipped (e.g. if `v2` ships in `1.4.0`, `v1` is not removed before `1.6.0`).
4. Removal is announced in the runtime changelog and the `EXTENSION_ABI.md` policy doc is
   updated to reflect the new `supported_versions` set (`_SURFACE_POLICY` in
   `extension_abi.py`) before the release that removes it. *(This line said `ABI_VERSIONS`.
   That constant is the **syscall** ABI set in `kernel/syscall_versioning.py`, not the
   extension one.)*

### Deprecated registration functions

Two in-process registration functions are **deprecated (FR-23, 2026-09-12)** and will be removed
**no earlier than two minor releases after 2.11** (the same minimum window as a stable ABI
version).

*Re-verified 2026-12-26:* the deprecation shipped in **v2.12.0** (`#626`), so the window closed
at 2.14. The runtime is now on 2.46, and both functions are still present and still warn. Neither
the app nor Claw calls either one. Removal is not scheduled anywhere; it is tracked as
`EXT-ABI-REMOVAL-1`. Removing them is an API change, so it needs a changelog entry, which point 4
above already requires. Both remain callable through the window and still record what they are given, so an
out-of-tree extension is not broken mid-window; both now emit a `DeprecationWarning` and an
operator-facing WARNING log on every call.

| Deprecated | Why it is dead | Register through instead |
|---|---|---|
| `platform_layer.registry.register_syscall` | Writes to `_syscalls`, which `SyscallDispatcher` never reads — the handler is not callable as a syscall. | `AINDY.kernel.syscall_registry.register_syscall` (note the different handler contract: the kernel takes `(payload, ctx)`, this seam validated a single-parameter handler — it is an adaptation, not a rename). |
| `platform_layer.registry.register_agent_tool` | Writes to the static `_agent_tools` model, which `execute_tool` does not resolve against. | `register_run_tool_provider` (the provider model apps use), or `agents.tool_registry.register_tool` (the executable `TOOL_REGISTRY`). |

Their `INPROC_CAP_REGISTER_SYSCALL` / `INPROC_CAP_REGISTER_AGENT_TOOL` capabilities stay in the
audited capability set until removal (a plugin declaring them is still honoured). Removal will be
announced in the changelog and this section updated, per the policy above.

**Experimental ABI versions** (all `v1alpha*` surfaces) carry no support window. They may be
changed or removed in any minor or patch release without a deprecation period. Plugin authors
must not depend on experimental surfaces in production extensions.

**Trigger for this policy:** before any ABI version other than `manifest/v1` is promoted to
stable or before any experimental surface is promoted to stable.
