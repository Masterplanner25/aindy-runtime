### Added — `/ready` checks the syscall registry; an opt-in fail-closed quota mode (DEC-156, #1197)

- **`/ready` fails with `syscall_registry`** when fewer syscalls are registered than
  `SYSCALL_REGISTRY_MIN_COUNT`, so domain registration did not finish. It used to answer 200, and only
  `/health/deep` showed the gap. A healthy boot is unaffected.
- **New, opt-in: `AINDY_QUOTA_FAIL_CLOSED`** (default off). With it on and `REDIS_URL` set, an
  unreachable quota Redis refuses admission (`QUOTA_BACKEND_UNAVAILABLE`, **HTTP 503**, not the
  limit's 429), and `/ready` fails with `quota_backend`. Off, an outage still falls back to
  per-process counting, which lets a tenant exceed `AINDY_QUOTA_MAX_CONCURRENT` across processes.
- Two new `ReadinessBlockerCode` values: `syscall_registry` and `quota_backend`.
