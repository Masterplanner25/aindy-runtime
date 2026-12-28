"""HOSTILE-PROFILE-REQUIRES-1: what a profile requires is what its contract declares.

`redis_required()`, `worker_required()`, `event_bus_required()` and `queue_backend_required()`
decide the startup worker-presence check, whether Redis is critical on `/ready`, and the
`requires` block of the deployment-contract payload. They tested
`profile_name == distributed-api`, so `hostile-third-party`, whose contract declares all four as
required, got none of them. They now read the active profile's `required_dependencies`.

Each API profile is selected the way an operator selects it, with `AINDY_DEPLOYMENT_PROFILE`.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.runtime_only

_API_PROFILES = ["single-instance", "distributed-api", "hostile-third-party"]
_CHECKS = {
    "redis": "redis_required",
    "event_bus": "event_bus_required",
    "queue_backend": "queue_backend_required",
    "worker_process": "worker_required",
}


@pytest.fixture
def not_testing(monkeypatch):
    """`worker_required()` is False under test mode by design; lift that to see the contract."""
    from AINDY.config import Settings

    monkeypatch.setattr(Settings, "is_testing", property(lambda self: False))


@pytest.mark.parametrize("profile", _API_PROFILES)
def test_each_requirement_follows_the_profiles_contract(profile, monkeypatch, not_testing):
    from AINDY.platform_layer import deployment_contract as dc

    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", profile)
    declared = dc.get_deployment_profile_contract(profile)["required_dependencies"]
    for dependency, check in _CHECKS.items():
        assert getattr(dc, check)() is bool(declared[dependency]), (profile, dependency)


def test_the_hostile_profile_requires_what_it_declares(monkeypatch, not_testing):
    from AINDY.platform_layer import deployment_contract as dc

    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "hostile-third-party")
    assert dc.redis_required() and dc.event_bus_required() and dc.queue_backend_required() and dc.worker_required()


def test_control_the_two_existing_profiles_are_unchanged(monkeypatch, not_testing):
    from AINDY.platform_layer import deployment_contract as dc

    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "distributed-api")
    assert all(getattr(dc, c)() for c in _CHECKS.values())
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "single-instance")
    assert not any(getattr(dc, c)() for c in _CHECKS.values())


def test_test_mode_still_never_requires_a_worker(monkeypatch):
    from AINDY.platform_layer import deployment_contract as dc

    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "hostile-third-party")
    assert dc.worker_required() is False
    assert dc.redis_required() is True  # control: the profile is read


def test_an_unresolvable_profile_falls_back_to_the_redis_setting(monkeypatch):
    from AINDY.config import settings
    from AINDY.platform_layer import deployment_contract as dc

    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "distributed-worker")  # not valid for the API
    expected = settings.requires_redis
    assert dc.redis_required() is expected
    assert dc.event_bus_required() is expected
    assert dc.queue_backend_required() is expected
