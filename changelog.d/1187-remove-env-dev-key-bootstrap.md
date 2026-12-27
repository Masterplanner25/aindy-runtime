### Removed — the undocumented `ENV=dev` startup API-key step (#1187)

- When `ENV` was exactly `dev` and `AINDY_API_KEY` was set, startup created a platform API key
  from `AINDY_API_KEY`. The step was undocumented and untested, and it duplicated the documented
  paths. It is gone; no other `ENV` value ever ran it.
- To get an admin, use `AINDY_BOOTSTRAP_ADMIN_EMAIL` or `aindy-runtime auth promote-admin <email>`.
  To get a key, use `POST /platform/keys`. Nothing is deleted from your database: if a server ran
  with `ENV=dev`, a key named `dev-key` may exist, so revoke it if you do not use it.
- A new census test pins every place that can grant admin: the bootstrap email, the
  `promote-admin` CLI and the admin promote route (`tests/unit/test_admin_grant_sites.py`).
