"""SYSCALL-STATUS-ENUM-1: one vocabulary for a syscall envelope's `status`.

`SyscallResponseStatus` (`kernel/condition_codes.py`) is the enum `CONDITION_CODES.md` tells
consumers to import. It named only `success` and `error`, while EFFECT-PARTIAL-1 and
EFFECT-OUTCOME-UNKNOWN-1 had added `partial` and `unknown` to the dispatcher's envelope, defined
separately in `kernel/syscall_outcome.py`. A consumer switching on the enum had no name for half
of what it could receive.

`syscall_outcome` now builds its constants and `ENVELOPE_STATUSES` from the enum.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.runtime_only


def test_the_enum_and_the_envelope_vocabulary_are_one_set():
    from AINDY.kernel.condition_codes import SyscallResponseStatus
    from AINDY.kernel.syscall_outcome import ENVELOPE_STATUSES

    enum_values = {member.value for member in SyscallResponseStatus}
    assert enum_values == set(ENVELOPE_STATUSES) == {"success", "partial", "unknown", "error"}


def test_the_outcome_constants_are_the_enum_values_as_plain_strings():
    from AINDY.kernel import syscall_outcome as so
    from AINDY.kernel.condition_codes import SyscallResponseStatus as S

    pairs = [
        (so.ENVELOPE_STATUS_SUCCESS, S.SUCCESS),
        (so.ENVELOPE_STATUS_PARTIAL, S.PARTIAL),
        (so.ENVELOPE_STATUS_UNKNOWN, S.UNKNOWN),
        (so.ENVELOPE_STATUS_ERROR, S.ERROR),
    ]
    for constant, member in pairs:
        assert constant == member.value
        assert type(constant) is str  # serialised into JSON envelopes; never an Enum instance


def test_every_status_a_handler_can_claim_is_named_by_the_enum():
    from AINDY.kernel import syscall_outcome as so
    from AINDY.kernel.condition_codes import SyscallResponseStatus

    named = {member.value for member in SyscallResponseStatus}
    claimed = {so.partial(["u1"])["status"], so.unknown(detail="timed out")["status"]}
    assert claimed == {"partial", "unknown"}
    assert claimed <= named
