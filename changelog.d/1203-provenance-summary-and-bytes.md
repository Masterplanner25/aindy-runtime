### Changed — the extension provenance summary separates unverified entries (#1203)

- The `extension_provenance` summary in the health payloads counted every entry that was not
  `declared-and-verified` as `derived_count`, including the two classes whose integrity was never
  checked. `derived_count` now means `runtime-derived` only. A new `unverified_count` covers
  `legacy-restore-unverified` and `declared-no-local-bytes`, and `by_verification` gives the count
  per class.
- An `external-third-party` Python extension that declares provenance with no local source bytes
  is refused, because there is nothing to verify the declaration against. No current registration
  path reaches this; first-party extensions keep `declared-no-local-bytes`.
