"""DEC-156: two readiness promises in DEGRADED_MODE_MATRIX.md, now kept (DEGRADED-MATRIX-UNMET-1).

(a) A syscall registry below SYSCALL_REGISTRY_MIN_COUNT blocks `/ready` (`syscall_registry`). It
    used to show only on `/health/deep`.
(b) Opt-in `AINDY_QUOTA_FAIL_CLOSED`: with a quota Redis configured and unreachable,
    `can_execute` refuses with QUOTA_BACKEND_UNAVAILABLE (the pipeline answers 503, not 429) and
    `/ready` reports `quota_backend`. Off, every environment still falls back to per-process
    counting, as before. With no `REDIS_URL`, per-process counting is the design and nothing changes.
"""
from __future__ import annotations

import pytest

from AINDY.platform_layer import health_service
from AINDY.platform_layer.deployment_contract import publish_api_runtime_state, reset_runtime_state

pytestmark = pytest.mark.runtime_only


@pytest.fixture(autouse=True)
def _reset():
    reset_runtime_state()
    yield
    reset_runtime_state()


def _ok(name: str, *, critical: bool = False) -> health_service.DependencyStatus:
    return health_service.DependencyStatus(name=name, status="ok", critical=critical)


@pytest.fixture
def ready_runtime(monkeypatch):
    """Every other readiness input is green, so only the check under test can block."""
    monkeypatch.setattr(health_service.settings, "TESTING", False)
    monkeypatch.setattr(health_service.settings, "TEST_MODE", False)
    monkeypatch.setattr(health_service.settings, "ENV", "development")
    for name, critical in [("postgres", True), ("redis", False), ("queue", False), ("event_bus", False),
                           ("mongo", False), ("schema", True), ("ai_providers", False)]:
        monkeypatch.setattr(health_service, f"check_{name}", lambda n=name, c=critical: _ok(n, critical=c))
    monkeypatch.setattr(health_service, "get_degraded_domains", lambda: [])
    publish_api_runtime_state(startup_complete=True, background_enabled=False, scheduler_role="disabled")


# ── (a) the syscall registry ─────────────────────────────────────────────────────────────────


def test_a_short_syscall_registry_blocks_readiness(ready_runtime, monkeypatch):
    import AINDY.kernel.syscall_registry as registry

    monkeypatch.setattr(registry, "SYSCALL_REGISTRY_MIN_COUNT", len(registry.SYSCALL_REGISTRY) + 1)
    status_code, payload = health_service.get_readiness_report()

    assert status_code == 503
    assert "syscall_registry" in payload["required_failures"]
    assert payload["checks"]["syscall_registry"] == "incomplete"


def test_control_a_full_registry_is_ready(ready_runtime):
    status_code, payload = health_service.get_readiness_report()

    assert payload["checks"]["syscall_registry"] == "ok"
    assert "syscall_registry" not in payload["required_failures"]
    assert status_code == 200, payload["required_failures"]


# ── (b) fail-closed quota, opt-in ────────────────────────────────────────────────────────────


@pytest.fixture
def real_admission(monkeypatch):
    """`can_execute` returns (True, None) under test mode; lift that, and point at a Redis URL."""
    from AINDY.config import Settings

    monkeypatch.setattr(Settings, "is_testing", property(lambda self: False))
    monkeypatch.setattr(health_service.settings, "REDIS_URL", "redis://quota.invalid:6379/0")


@pytest.fixture
def unreachable_redis(monkeypatch):
    from AINDY.kernel.resource_manager import ResourceManager

    monkeypatch.setattr(ResourceManager, "_get_redis", lambda self: None)


def _fresh_rm():
    from AINDY.kernel.resource_manager import ResourceManager

    return ResourceManager()


def test_fail_closed_refuses_admission_when_the_quota_redis_is_unreachable(real_admission, unreachable_redis, monkeypatch):
    from AINDY.kernel.resource_manager import QUOTA_BACKEND_UNAVAILABLE

    monkeypatch.setenv("AINDY_QUOTA_FAIL_CLOSED", "true")
    ok, reason = _fresh_rm().can_execute("tenant-a", "eu-1")
    assert ok is False
    assert reason.startswith(QUOTA_BACKEND_UNAVAILABLE)


def test_fail_closed_refuses_when_a_redis_read_raises(real_admission, monkeypatch):
    from AINDY.kernel.resource_manager import QUOTA_BACKEND_UNAVAILABLE, ResourceManager

    class _Broken:
        def get(self, key):
            raise ConnectionError("connection reset")

    monkeypatch.setattr(ResourceManager, "_get_redis", lambda self: _Broken())
    monkeypatch.setenv("AINDY_QUOTA_FAIL_CLOSED", "1")
    ok, reason = _fresh_rm().can_execute("tenant-a", "eu-1")
    assert (ok, reason.split(":")[0]) == (False, QUOTA_BACKEND_UNAVAILABLE)


def test_control_off_by_default_the_same_outage_falls_back_and_admits(real_admission, unreachable_redis, monkeypatch):
    monkeypatch.delenv("AINDY_QUOTA_FAIL_CLOSED", raising=False)
    assert _fresh_rm().can_execute("tenant-a", "eu-1") == (True, None)


def test_with_no_redis_configured_fail_closed_changes_nothing(monkeypatch, unreachable_redis):
    from AINDY.config import Settings

    monkeypatch.setattr(Settings, "is_testing", property(lambda self: False))
    monkeypatch.setattr(health_service.settings, "REDIS_URL", "")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setenv("AINDY_QUOTA_FAIL_CLOSED", "true")
    assert _fresh_rm().can_execute("tenant-a", "eu-1") == (True, None)


def test_fail_closed_blocks_readiness_when_the_quota_redis_is_down(ready_runtime, real_admission, monkeypatch):
    from AINDY.kernel import resource_manager as rm_mod

    class _RM:
        def is_redis_mode(self):
            return False

    monkeypatch.setattr(rm_mod, "get_resource_manager", lambda: _RM())
    monkeypatch.setenv("AINDY_QUOTA_FAIL_CLOSED", "true")
    status_code, payload = health_service.get_readiness_report()

    assert status_code == 503
    assert "quota_backend" in payload["required_failures"]


def test_control_readiness_ignores_the_quota_backend_unless_opted_in(ready_runtime, real_admission, monkeypatch):
    monkeypatch.delenv("AINDY_QUOTA_FAIL_CLOSED", raising=False)
    status_code, payload = health_service.get_readiness_report()
    assert payload["checks"]["quota_backend"] == "not_required"
    assert "quota_backend" not in payload["required_failures"]


def test_the_pipeline_answers_a_backend_refusal_with_503_not_429(monkeypatch):
    """Drive the real pipeline with a refusing resource manager; only the reason differs."""
    import asyncio

    from AINDY.core.execution_pipeline.pipeline import ExecutionPipeline
    from AINDY.kernel import resource_manager as rm_mod

    def run(reason):
        class _RM:
            def can_execute(self, tenant_id, eu_id):
                return False, reason

        monkeypatch.setattr(rm_mod, "get_resource_manager", lambda: _RM())
        pipe = ExecutionPipeline()
        ctx_meta = {}

        async def go():
            from AINDY.core.execution_pipeline.context import ExecutionContext

            ctx = ExecutionContext(request_id="r1", route_name="dec156.test", user_id="u1")
            ctx.metadata["eu_id"] = "eu-1"
            ctx_meta["ctx"] = ctx
            return await pipe.run(ctx, lambda c: {"ok": True})

        return asyncio.run(go())

    backend = run(f"{rm_mod.QUOTA_BACKEND_UNAVAILABLE}: quota Redis unreachable")
    limit = run(f"{rm_mod.RESOURCE_LIMIT_EXCEEDED}: tenant at concurrent limit")
    assert backend.success is False and backend.metadata["status_code"] == 503
    assert limit.success is False and limit.metadata["status_code"] == 429
