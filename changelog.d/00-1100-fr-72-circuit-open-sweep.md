### Fixed — an open provider circuit no longer turns an outage into permanent audit rows (#1100)

- **Operators: read before upgrading.** A call the circuit breaker refuses is now recorded as `external.call.rejected`
  (operational class), not `external.call.failed` + `error.external_call` (audit, never pruned). A dashboard or alert
  that counts `external.call.failed` or `error.*` to see a provider outage now sees only the real failures, the
  breaker's probes; count `external.call.rejected` for refusals.
- The embedding sweep tried all 25 pending nodes every minute while the circuit was open. It now stops at the first
  refusal. On the app's server, with the OpenAI account out of credits, the old behaviour wrote ~3,000 audit rows an
  hour (FR-72, DEC-151).
- A `429` whose code is `insufficient_quota` (no credits) is no longer retried by the OpenAI and DeepSeek clients or
  the embedding service. Retrying it was why the breaker's probe reported "circuit open" instead of the real `429`.
- Rows written before this release stay. Operational rows are pruned only when `AINDY_SYSEVENT_RETENTION=prune`.
