"""SANDBOX-EVIDENCE-2 — hostile third-party admission enforces the live mount/network evidence it publishes.

`hostile_third_party_attestation_requirements()` has always listed three live probe results as
required (artifact writes blocked, host paths blocked, outbound denied by default), but
`hostile_third_party_attestation_violations()` never checked them: the only mount evidence it read
was the strong runner's launch attestation, which said `verified: True` because its own argv held
`--mount-readonly`. The runner now reports that as `requested_in_argv`, and admission requires the
live results instead.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.runtime_only

_LIVE = (
    "post_launch_verification.mount_network_state.artifact_write_blocked",
    "post_launch_verification.mount_network_state.host_path_access_blocked",
    "post_launch_verification.mount_network_state.network_policy.deny_by_default_outbound",
)


def _attestation(*, live: bool, requested: bool = True) -> dict:
    ok = {"verified": live}
    return {
        "launch_attestation": {
            "mount_mode": {"requested_in_argv": requested, "verified": False},
            "resource_limit_mode": {"requested_in_argv": requested, "verified": False},
        },
        "mount_isolation": {"artifact_mount": {"requested_in_argv": requested, "verified": False}},
        "post_launch_verification": {
            "mount_network_state": {
                "artifact_write_blocked": ok,
                "host_path_access_blocked": ok,
                "network_policy": {"deny_by_default_outbound": ok},
            }
        },
    }


def _violations(attestation):
    from AINDY.platform_layer.deployment_contract import hostile_third_party_attestation_violations

    return hostile_third_party_attestation_violations(attestation)


def test_every_published_live_requirement_is_enforced():
    from AINDY.platform_layer.deployment_contract import hostile_third_party_attestation_requirements

    published = set(hostile_third_party_attestation_requirements()["required_verified_fields"])
    assert set(_LIVE) <= published, "the test must track what the contract publishes"
    missing = _violations(_attestation(live=False))
    for field in _LIVE:
        assert field in missing, f"{field} is published as required but not enforced"


def test_live_evidence_satisfies_them():
    """Control: with the live results present, none of the three is reported."""
    present = _violations(_attestation(live=True))
    assert not set(_LIVE) & set(present), present


def test_a_mount_requested_in_argv_counts_as_requested_not_missing():
    assert "mount_isolation.artifact_mount" not in _violations(_attestation(live=True))
    assert "launch_attestation.resource_limit_mode" not in _violations(_attestation(live=True))
    unrequested = _violations(_attestation(live=True, requested=False))
    assert "mount_isolation.artifact_mount" in unrequested
    assert "launch_attestation.resource_limit_mode" in unrequested
