---
title: "Extension Provenance"
last_verified: "2026-12-25"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Extension Provenance

This document defines the runtime-owned provenance and integrity contract for
deployable extensions. Source: `AINDY/platform_layer/extension_provenance.py`
(policy version `2026-05-20`) and `extension_signing.py`.

> **Verified against source 2026-12-25.** The old text said the runtime "does not implement
> artifact signing"; it has since 2026-07-06 (AGENT-HARDEN-10, Ed25519). It also listed three
> verification classes where the code has four. Corrected below. **Signing cannot be enabled on
> a real deployment:** nothing outside the unit tests can add a key to the trust registry
> (`SIGNING-TRUST-SOURCE-1`).
>
> *Updated 2026-12-27 (SIGNING-TRUST-SOURCE-1, #1201; ships in the release after 2.48.0):* an operator sets trusted keys in `AINDY_TRUSTED_SIGNING_KEYS` (base64 raw Ed25519 public keys, comma- or space-separated), which are logged at boot by fingerprint. Signature enforcement uses the process's active deployment profile, and the profiles that require a signature are the deployment contract's production-safe ones: `distributed-api`, `distributed-worker` and `hostile-third-party`.

## What The Runtime Records

Each provenance record (`_finalize_provenance`) carries `owner_class`, `surface`,
`extension_id`, `version`, `source_type`, `source_ref`, `publisher`, `verification`,
`trust_policy`, an `integrity` block (`algorithm`, `observed` sha256, `status`:
`verified` / `derived-local` / `not-applicable`) and a `signing` block.

Verification classes:

- `declared-and-verified`
  The operator supplied provenance including `integrity.sha256`, and the runtime
  matched it against local source bytes, the plugin artifact, or the canonical
  registration payload. A mismatch, a missing `integrity`, or an algorithm other
  than `sha256` is refused.
- `runtime-derived`
  No declaration; the runtime derived provenance itself (allowed for
  `runtime-built-in` and `first-party-app`, and for third-party surfaces that do
  not require it).
- `declared-no-local-bytes`
  A Python extension declared provenance but the runtime had no source file to
  hash, so **the declared integrity is not checked**. *Corrected 2026-12-27 (#1203):* this class is
  for first-party extensions only. An `external-third-party` extension with no local bytes is now
  **refused**, because it can't be verified. No current registration path reached that case.
- `legacy-restore-unverified`
  A persisted external registration was restored without stored provenance. It is
  identified but was not admitted through the current gate.

~~The health summary counts only `declared-and-verified` as verified; it counts
**every other class, including the two unverified ones, as `derived_count`**.~~
*Corrected 2026-12-27 (#1203):* the summary has four counts:
- `verified_count`: `declared-and-verified`;
- `derived_count`: `runtime-derived` only;
- `unverified_count`: `declared-no-local-bytes` and `legacy-restore-unverified`;
- `missing_count`: entries with no class.

`by_verification` gives the count per class.

## Current Policy

| Owner class | Trust policy | Typical `source_type` |
|---|---|---|
| `runtime-built-in` | `runtime-owned-derived` | `runtime-package` (version = runtime version) |
| `first-party-app` | `first-party-derived` | `first-party-source-tree` |
| `external-third-party` | `operator-declared-and-runtime-verified` | `external-source-tree`, `external-plugin-artifact` |

Other source types: `webhook-integration`, `data-registration`, `operator-manual`.

`external-third-party` registrations **must** declare provenance (or the call raises) on four
surfaces: `dynamic-plugin-node`, `webhook-node`, `webhook-subscription`, `dynamic-flow`.

## Signing (AGENT-HARDEN-10)

- A plugin artifact's provenance may carry `signature: {algorithm: "ed25519", value, key_id}`,
  a detached Ed25519 signature over the artifact's sha256 digest. `key_id` is a
  `sha256:<hex>` fingerprint of the public key.
- `derive_plugin_artifact_provenance` verifies a declared signature against the in-process
  trust registry (`extension_signing.register_trusted_key` / `is_trusted`) and records
  `signing.status`: `verified`, `unverified` (with `error`) or `unsigned`. Only plugin
  artifacts are checked; Python-module, webhook and flow surfaces always record `unsigned`.
- **Enforcement is opt-in:** with `AINDY_REQUIRE_SIGNED_PLUGINS=1`, on a production profile,
  an `external-third-party` artifact that is unsigned, untrusted or badly signed is
  **refused**. Otherwise the result is recorded and never blocks the load.
- ~~★ **The trust registry is empty on every real deployment.** It is an in-memory dict; the only
  callers of `register_trusted_key` are unit tests. No setting, file or CLI loads a key.
  So every signature records `unverified` ("not in the trust registry"), and turning on
  `AINDY_REQUIRE_SIGNED_PLUGINS` on a production profile refuses **every** external plugin
  artifact (`SIGNING-TRUST-SOURCE-1`).~~
- **The trust source** *(corrected 2026-12-27, #1201)*: keys come from `AINDY_TRUSTED_SIGNING_KEYS`,
  re-read when it changes, plus any `register_trusted_key` call. A malformed entry is rejected and
  logged, never trusted. With enforcement on, a production-safe profile (`distributed-api`,
  `distributed-worker`, `hostile-third-party`, from the deployment contract) refuses an unsigned or
  untrusted external plugin artifact, and admits one signed by a configured key. The process's
  active deployment profile is used. `tests/unit/test_signing_trust_source.py` drives this through
  `register_external_node`.

There is no remote package registry or publisher identity service; `publisher` is a declared
string, not verified.

## Operator Surfaces

Extension provenance is visible through:

- `GET /api/version`
  Runtime summary plus the public provenance policy
  (`public_contract.extensions.provenance_policy`, `version_router.py`).
- `GET /health`, `GET /ready`
  The live inventory summary (`extension_provenance`: counts by owner class and surface,
  verified / derived / missing, and every entry).
- the deployment contract (`deployment_contract.py`)
- runtime registration/list APIs
  Per-extension metadata includes the normalized `provenance` object.

## Integrity Sources

- trusted Python modules
  `sha256` of the loaded source file (none when there is no file: `declared-no-local-bytes`)
- external plugin artifacts
  `sha256` of the plugin artifact, verified before admission
- webhook nodes and webhook subscriptions
  `sha256` of the canonical registration payload (sorted-key compact JSON)
- dynamic flows
  `sha256` of the canonical flow registration payload

## What Is Not Claimed

- No usable signing on a real deployment until a trust source exists (above).
- No remote package registry or publisher identity service.
- Provenance visibility does not imply sandboxing.
