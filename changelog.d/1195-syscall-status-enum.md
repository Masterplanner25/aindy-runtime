### Fixed — `SyscallResponseStatus` names every envelope status (SYSCALL-STATUS-ENUM-1, #1195)

- `AINDY.kernel.condition_codes.SyscallResponseStatus` named only `success` and `error`, but a syscall
  envelope's `status` can also be `partial` (EFFECT-PARTIAL-1) or `unknown` (EFFECT-OUTCOME-UNKNOWN-1).
  It now has `PARTIAL` and `UNKNOWN`, and `kernel/syscall_outcome.py` builds `ENVELOPE_STATUSES` from the
  enum, so there is one vocabulary. Values were only added, so nothing that compares against the old
  two changes. Still treat any status you do not recognise as not-success.
