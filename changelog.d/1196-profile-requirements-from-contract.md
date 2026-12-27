### Fixed — a deployment profile requires what its contract declares (HOSTILE-PROFILE-REQUIRES-1, #1196)

- `redis_required()`, `worker_required()`, `event_bus_required()` and `queue_backend_required()`
  checked only for `distributed-api`. `hostile-third-party`, which declares all four as required,
  got no startup worker-presence check, Redis was not critical on `/ready`, and the
  deployment-contract `requires` block reported all four false. They now read the active profile's
  `required_dependencies`.
- `single-instance` and `distributed-api` behave exactly as before. `hostile-third-party` cannot
  be satisfied yet (no strong-sandbox launcher, SANDBOX-LAUNCHER-1), so no running deployment
  changes.
