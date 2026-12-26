### Changed — five modules the app already imports are now public import targets (DEC-152, #1106)

- `AINDY.agents.runtime_api`, `AINDY.platform_layer.connector_service`, `AINDY.platform_layer.email_channel`,
  `AINDY.platform_layer.provider_keys` and `AINDY.platform_layer.llm_client` move into
  `PUBLIC_API_CONTRACT.md`'s public list; the four `platform_layer` ones join `platform_layer.__all__`. They were
  built for the app to call, but the contract never listed them, so a change to them was never announced as an
  API change. From now on it is.
- The 19 other runtime modules the app imports outside the contract are listed transitional (12 from `apps/`, 7
  from the app's tooling). Measured 2026-12-25 against the app on 2.46.0; nothing yet checks app → runtime imports
  (`API-CONTRACT-UNENFORCED-1`).
