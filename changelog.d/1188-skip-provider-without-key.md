### Fixed — a provider with no API key configured is no longer called (DEC-155, #1188)

- With no key set (`OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `AZURE_OPENAI_API_KEY` with its endpoint,
  or `ANTHROPIC_API_KEY`), the client used a placeholder key and sent the request anyway, request
  body included, and got a 401. On a server without `OPENAI_API_KEY`, every memory write's
  embedding request went to the provider three times before the circuit breaker opened. Now the
  call is refused locally with `LLMProviderNotConfiguredError` and nothing is sent.
- The refusal is not retried, does not open the circuit, and reserves no budget. The embedding
  sweep stops on it. Nodes stay pending and are embedded once a key is configured. Where it is
  recorded, it is `external.call.rejected` (operational), not `external.call.failed`.
- No change when a key is set, or for per-user provider keys (FR-59).
