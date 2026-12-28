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
