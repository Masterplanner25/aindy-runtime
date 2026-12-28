from __future__ import annotations

import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from AINDY.config import normalize_database_url, settings
from AINDY.platform_layer.deployment_contract import (
    deployment_contract_summary,
    event_bus_required,
    get_api_runtime_conditions,
    get_api_runtime_state,
    hostile_third_party_attestation_requirements,
    hostile_third_party_attestation_violations,
    hostile_third_party_profile_required,
    plugin_sandbox_assurance_posture,
    queue_backend_required,
    redis_required,
    worker_required,
)
from AINDY.platform_layer.registry import get_degraded_domains
from AINDY.platform_layer.extension_runtime_inventory import (
    trusted_python_execution_inventory,
)
from AINDY.platform_layer.extension_execution_model import (
    extension_execution_model_contract,
)
from AINDY.platform_layer.extension_provenance_inventory import (
    extension_provenance_inventory,
)
from AINDY.platform_layer.plugin_host import plugin_host_inventory
from AINDY.platform_layer.sandbox_runner import (
    RUNNER_STRONG_SANDBOX_VM,
    sandbox_platform_capability_matrix,
    sandbox_runner_assurance_posture,
    strong_sandbox_kernel_observable_evidence_seen,
)
from AINDY.db.schema_contract import ensure_runtime_schema
from AINDY.db.schema_contract import runtime_schema_contract_metadata
from AINDY.platform_layer.registry import get_all_health_checks

logger = logging.getLogger(__name__)

HealthStatus = Literal["ok", "degraded", "unavailable"]


@dataclass
class DependencyStatus:
    name: str
    status: HealthStatus
    latency_ms: float | None = None
    detail: str | None = None
    critical: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SystemHealth:
    tier: Literal["healthy", "degraded", "critical"]
    http_status: int
    dependencies: list[DependencyStatus] = field(default_factory=list)
    plugin_hosts: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        domains = get_domain_health()
        degraded_domains = _merge_degraded_domains(domains)
        platform = build_platform_status(self.dependencies)
        runtime_conditions = get_api_runtime_conditions()
        host_inventory = self.plugin_hosts or plugin_host_inventory(probe=True)
        return {
            "status": derive_public_status(self.tier, platform, domains),
            "tier": self.tier,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": settings.VERSION,
            "degraded_domains": degraded_domains,
            "degraded_apps": degraded_domains,
            "platform": platform,
            "trusted_python_execution": trusted_python_execution_inventory(),
            "extension_execution_posture": extension_execution_model_contract(),
            "extension_provenance": extension_provenance_inventory(),
            "plugin_hosts": host_inventory,
            "plugin_sandbox_attestation": dict(host_inventory.get("sandbox_attestation") or {}),
            "plugin_sandbox_posture": plugin_sandbox_assurance_posture(
                get_api_runtime_state().get("deployment_profile")
            ),
            "plugin_sandbox_platform": sandbox_platform_capability_matrix(),
            "sandbox_verification_posture": sandbox_verification_posture(),
            "domains": domains,
            "memory_ingest_queue": get_memory_ingest_queue_status(),
            "deployment_contract": deployment_contract_summary(),
            "runtime_conditions": runtime_conditions,
            "dependencies": {
                dep.name: {
                    "status": dep.status,
                    "latency_ms": dep.latency_ms,
                    "detail": dep.detail,
                    **dep.metadata,
                }
                for dep in self.dependencies
            },
        }


_REDIS_HEALTH_TTL_SECONDS = 10.0
_HEALTH_CACHE_TTL = 10.0

_redis_health_lock = threading.Lock()
_redis_health_checked_at = 0.0
_redis_health_cached_result = False

_health_cache_lock = threading.Lock()
_health_cache: SystemHealth | None = None
_health_cache_checked_at = 0.0


def sandbox_verification_posture() -> dict[str, Any]:
    posture = sandbox_runner_assurance_posture(RUNNER_STRONG_SANDBOX_VM)
    kernel_observable = strong_sandbox_kernel_observable_evidence_seen()
    return {
        "verification_method": posture["verification_method"],
        "kernel_observable": kernel_observable,
        "gap_reference": (
            "C1-scope-b1-complete"
            if kernel_observable
            else "C1"
        ),
        "assurance_ceiling": posture["assurance_ceiling"],
        "ceiling_note": posture["ceiling_note"],
    }


def _normalize_domain_health_result(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict):
        return {"status": "degraded", "reason": "health check returned a non-dict result"}
    status = str(result.get("status") or "").lower()
    if status == "ok":
        return {"status": "ok"}
    if status == "degraded":
        normalized = {"status": "degraded"}
        if result.get("reason"):
            normalized["reason"] = str(result["reason"])
        return normalized
    if status:
        return {
            "status": "degraded",
            "reason": str(result.get("reason") or f"invalid health status: {status}"),
        }
    return {"status": "degraded", "reason": "health check returned no status"}


def get_domain_health(timeout_seconds: float = 2.0) -> dict[str, dict[str, Any]]:
    checks = get_all_health_checks()
    if not checks:
        return {}

    executor = ThreadPoolExecutor(max_workers=max(1, len(checks)))
    futures = {
        executor.submit(check_fn): app_name
        for app_name, check_fn in checks.items()
    }
    results: dict[str, dict[str, Any]] = {}
    try:
        done, not_done = wait(tuple(futures.keys()), timeout=timeout_seconds)
        for future in done:
            app_name = futures[future]
            try:
                results[app_name] = _normalize_domain_health_result(future.result())
            except Exception as exc:
                results[app_name] = {"status": "degraded", "reason": str(exc)}
        for future in not_done:
            app_name = futures[future]
            future.cancel()
            results[app_name] = {"status": "degraded", "reason": "health check timed out"}
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return {
        app_name: results[app_name]
        for app_name in sorted(results)
    }


def _merge_degraded_domains(domains: dict[str, dict[str, Any]]) -> list[str]:
    _ = domains
    return list(get_degraded_domains())


def build_platform_status(dependencies: list[DependencyStatus]) -> dict[str, str]:
    dep_by_name = {dep.name: dep for dep in dependencies}
    postgres = dep_by_name.get("postgres")
    schema = dep_by_name.get("schema")
    queue = dep_by_name.get("queue")
    redis = dep_by_name.get("redis")
    mongo = dep_by_name.get("mongo")
    event_bus = dep_by_name.get("event_bus")

    database_ok = (
        postgres is not None
        and postgres.status == "ok"
        and (schema is None or schema.status == "ok" or not schema.critical)
    )

    execution_engine_ok = True
    if queue is not None and queue.critical:
        execution_engine_ok = queue.status == "ok"

    cache_ok = True
    if redis is not None:
        if redis.critical:
            cache_ok = redis.status == "ok"
        else:
            cache_ok = redis.status in {"ok", "degraded"}

    mongo_ok = True
    if mongo is not None:
        mongo_ok = mongo.status == "ok"

    event_bus_ok = True
    if event_bus is not None:
        if event_bus.critical:
            event_bus_ok = event_bus.status == "ok"
        else:
            event_bus_ok = event_bus.status in {"ok", "degraded"}

    scheduler_ok = True
    try:
        from AINDY.platform_layer import scheduler_service

        background_enabled = get_api_runtime_state().get("background_enabled", True)
        scheduler_role = get_api_runtime_state().get("scheduler_role", "disabled")
        if background_enabled and scheduler_role == "leader":
            scheduler = scheduler_service.get_scheduler()
            scheduler_ok = bool(getattr(scheduler, "running", False))
    except Exception:
        scheduler_ok = False

    return {
        "execution_engine": "ok" if execution_engine_ok else "degraded",
        "scheduler": "ok" if scheduler_ok else "degraded",
        "database": "ok" if database_ok else "degraded",
        "cache": "ok" if cache_ok else "degraded",
        "mongodb": "ok" if mongo_ok else "degraded",
        "event_bus": "ok" if event_bus_ok else "degraded",
    }


def derive_public_status(
    tier: Literal["healthy", "degraded", "critical"],
    platform: dict[str, str],
    domains: dict[str, dict[str, Any]],
) -> Literal["ok", "degraded", "unhealthy"]:
    if tier == "critical":
        return "unhealthy"
    if platform.get("database") == "degraded" or platform.get("execution_engine") == "degraded":
        return "unhealthy"
    if any(value == "degraded" for value in platform.values()):
        return "degraded"
    if any(result.get("status") != "ok" for result in domains.values()):
        return "degraded"
    return "ok"


def get_memory_ingest_queue_status() -> dict[str, Any]:
    try:
        from AINDY.memory.memory_ingest_service import configure_memory_ingest_queue

        snapshot = configure_memory_ingest_queue().snapshot()
        return {
            "depth": int(snapshot.get("depth", 0)),
            "capacity": int(snapshot.get("capacity", settings.AINDY_MEMORY_INGEST_QUEUE_MAX)),
            "dropped_total": int(snapshot.get("dropped_total", 0)),
            "worker_running": bool(snapshot.get("worker_running", False)),
        }
    except Exception as exc:
        return {
            "depth": 0,
            "capacity": int(settings.AINDY_MEMORY_INGEST_QUEUE_MAX),
            "dropped_total": 0,
            "worker_running": False,
            "detail": str(exc),
        }


def check_db_connectivity(db: Session) -> bool:
    db.execute(text("SELECT 1"))
    return True


def check_db_ready(db: Session) -> bool:
    db.execute(text("SELECT 1"))
    return True


def invalidate_redis_health_cache() -> None:
    global _redis_health_checked_at

    with _redis_health_lock:
        _redis_health_checked_at = 0.0


def _postgres_probe_engine(timeout: float):
    url = make_url(settings.DATABASE_URL)
    connect_args: dict[str, object] = {}
    if url.get_backend_name().startswith("postgres"):
        connect_args["connect_timeout"] = max(1, int(timeout))
    return create_engine(
        normalize_database_url(settings.DATABASE_URL),
        connect_args=connect_args,
        pool_pre_ping=True,
    )


def check_postgres(timeout: float = 2.0) -> DependencyStatus:
    start = time.monotonic()
    engine = None
    try:
        engine = _postgres_probe_engine(timeout)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        latency = round((time.monotonic() - start) * 1000, 2)
        return DependencyStatus(
            name="postgres",
            status="ok",
            latency_ms=latency,
            critical=True,
        )
    except Exception as exc:
        latency = round((time.monotonic() - start) * 1000, 2)
        return DependencyStatus(
            name="postgres",
            status="unavailable",
            latency_ms=latency,
            detail=str(exc),
            critical=True,
        )
    finally:
        if engine is not None:
            try:
                engine.dispose()
            except Exception:
                pass


def check_redis(timeout: float = 1.0, *, use_cache: bool = True) -> DependencyStatus:
    global _redis_health_checked_at, _redis_health_cached_result

    start = time.monotonic()
    now = time.monotonic()
    if use_cache and (now - _redis_health_checked_at) < _REDIS_HEALTH_TTL_SECONDS:
        latency = round((time.monotonic() - start) * 1000, 2)
        return DependencyStatus(
            name="redis",
            status="ok" if _redis_health_cached_result else "unavailable",
            latency_ms=latency if settings.REDIS_URL else None,
            detail=None if (_redis_health_cached_result or settings.REDIS_URL) else "REDIS_URL not configured (single-instance mode)",
            critical=redis_required(),
        ) if settings.REDIS_URL else DependencyStatus(
            name="redis",
            status="degraded",
            detail="REDIS_URL not configured (single-instance mode)",
            critical=redis_required(),
        )

    with _redis_health_lock:
        now = time.monotonic()
        if use_cache and (now - _redis_health_checked_at) < _REDIS_HEALTH_TTL_SECONDS:
            latency = round((time.monotonic() - start) * 1000, 2)
            return DependencyStatus(
                name="redis",
                status="ok" if _redis_health_cached_result else "unavailable",
                latency_ms=latency if settings.REDIS_URL else None,
                detail=None if (_redis_health_cached_result or settings.REDIS_URL) else "REDIS_URL not configured (single-instance mode)",
                critical=redis_required(),
            ) if settings.REDIS_URL else DependencyStatus(
                name="redis",
                status="degraded",
                detail="REDIS_URL not configured (single-instance mode)",
                critical=redis_required(),
            )

        if not settings.REDIS_URL:
            status = DependencyStatus(
                name="redis",
                status="degraded",
                detail="REDIS_URL not configured (single-instance mode)",
                critical=redis_required(),
            )
            _redis_health_cached_result = False
            _redis_health_checked_at = now
            return status

        try:
            import redis as _redis_sync

            client = _redis_sync.from_url(
                settings.REDIS_URL,
                socket_connect_timeout=timeout,
                socket_timeout=timeout,
            )
            client.ping()
            _redis_health_cached_result = True
            latency = round((time.monotonic() - start) * 1000, 2)
            status = DependencyStatus(
                name="redis",
                status="ok",
                latency_ms=latency,
                critical=redis_required(),
            )
        except Exception as exc:
            logger.warning("[health] Redis ping failed: %s", exc)
            _redis_health_cached_result = False
            latency = round((time.monotonic() - start) * 1000, 2)
            status = DependencyStatus(
                name="redis",
                status="unavailable",
                latency_ms=latency,
                detail=str(exc),
                critical=redis_required(),
            )

        _redis_health_checked_at = now
        return status


def check_redis_available(*, use_cache: bool = True) -> bool:
    return check_redis(use_cache=use_cache).status == "ok"


def check_queue() -> DependencyStatus:
    try:
        from AINDY.core.distributed_queue import get_queue_health_snapshot

        snapshot = get_queue_health_snapshot()
        status: HealthStatus = "degraded" if snapshot["degraded"] else "ok"
        detail = snapshot.get("reason")
        return DependencyStatus(
            name="queue",
            status=status,
            detail=detail,
            critical=queue_backend_required(),
            metadata={
                "backend": snapshot["backend"],
                "degraded": snapshot["degraded"],
                "redis_available": snapshot["redis_available"],
            },
        )
    except Exception as exc:
        return DependencyStatus(
            name="queue",
            status="unavailable",
            detail=str(exc),
            critical=queue_backend_required(),
            metadata={
                "backend": "unknown",
                "degraded": True,
                "redis_available": False,
            },
        )


def check_event_bus() -> DependencyStatus:
    try:
        from AINDY.kernel.event_bus import get_event_bus

        status = get_event_bus().get_status()
        mode = status.get("mode", "unknown")
        if mode == "cross-instance":
            return DependencyStatus(
                name="event_bus",
                status="ok",
                critical=event_bus_required(),
                metadata=status,
            )
        if mode == "local-only":
            return DependencyStatus(
                name="event_bus",
                status="unavailable" if event_bus_required() else "degraded",
                detail="WAIT/RESUME propagation is local-only",
                critical=event_bus_required(),
                metadata=status,
            )
        if mode == "disabled":
            return DependencyStatus(
                name="event_bus",
                status="unavailable" if event_bus_required() else "degraded",
                detail="Event bus is disabled",
                critical=event_bus_required(),
                metadata=status,
            )
        return DependencyStatus(
            name="event_bus",
            status="unavailable" if event_bus_required() else "degraded",
            detail=f"Event bus mode is {mode}",
            critical=event_bus_required(),
            metadata=status,
        )
    except Exception as exc:
        return DependencyStatus(
            name="event_bus",
            status="unavailable" if event_bus_required() else "degraded",
            detail=str(exc),
            critical=event_bus_required(),
        )


def check_mongo(timeout: float = 2.0) -> DependencyStatus:
    start = time.monotonic()
    try:
        if not getattr(settings, "MONGO_URL", None):
            return DependencyStatus(
                name="mongo",
                status="degraded",
                detail="MONGO_URL not configured (embeddings disabled)",
                critical=False,
            )
        if settings.SKIP_MONGO_PING:
            return DependencyStatus(
                name="mongo",
                status="degraded",
                detail="Mongo health ping skipped by configuration",
                critical=False,
            )

        from AINDY.db.mongo_setup import ensure_mongo_ready, ping_mongo

        ensure_mongo_ready(required=False)
        ping = ping_mongo()
        if ping.get("status") != "ok":
            latency = round((time.monotonic() - start) * 1000, 2)
            return DependencyStatus(
                name="mongo",
                status="unavailable",
                latency_ms=latency,
                detail=str(ping.get("reason") or "MongoDB ping failed"),
                critical=False,
            )

        latency = round((time.monotonic() - start) * 1000, 2)
        return DependencyStatus(
            name="mongo",
            status="ok",
            latency_ms=latency,
            critical=False,
        )
    except Exception as exc:
        latency = round((time.monotonic() - start) * 1000, 2)
        return DependencyStatus(
            name="mongo",
            status="unavailable",
            latency_ms=latency,
            detail=str(exc),
            critical=False,
        )


def check_schema() -> DependencyStatus:
    engine = None
    try:
        engine = create_engine(normalize_database_url(settings.DATABASE_URL))
        report = ensure_runtime_schema(engine, allow_bootstrap=False)
        metadata = {
            "schema_state": report.state,
            "reconcile_supported": report.reconcile_supported,
            "operator_action": report.operator_action,
            "bootstrapped": report.bootstrapped,
            "reconciled": report.reconciled,
            "drift_classes": list(report.drift_classes),
            "remediation_categories": list(report.remediation_categories),
            "offline_migration_required": report.offline_migration_required,
            "startup_reconcile_permitted": report.startup_reconcile_permitted,
            "inspection": report.operator_workflow()["inspection"],
            "offline_migration": report.operator_workflow()["offline_migration"],
            "schema_contract": runtime_schema_contract_metadata(),
        }
        if report.ok:
            return DependencyStatus(
                name="schema",
                status="ok",
                critical=True,
                metadata=metadata,
            )

        return DependencyStatus(
            name="schema",
            status="unavailable",
            detail=report.summary(),
            critical=True,
            metadata=metadata,
        )
    except Exception as exc:
        return DependencyStatus(
            name="schema",
            status="degraded",
            detail=f"Runtime schema check unavailable: {exc}",
            critical=False,
        )
    finally:
        if engine is not None:
            try:
                engine.dispose()
            except Exception:
                pass


def check_ai_providers() -> DependencyStatus:
    from AINDY.kernel.circuit_breaker import CircuitState
    from AINDY.platform_layer.deepseek_client import get_deepseek_circuit_breaker
    from AINDY.platform_layer.openai_client import get_openai_circuit_breaker

    def _summarize(cb) -> dict[str, Any]:
        state = cb.state
        result: dict[str, Any] = {
            "circuit": state.value,
            "failure_count": cb.failure_count,
        }
        if state != CircuitState.CLOSED:
            opened = cb.opened_at
            result["opened_at"] = opened.isoformat() if opened else None
        return result

    openai = _summarize(get_openai_circuit_breaker())
    deepseek = _summarize(get_deepseek_circuit_breaker())
    any_open = any(provider["circuit"] == "open" for provider in (openai, deepseek))
    return DependencyStatus(
        name="ai_providers",
        status="degraded" if any_open else "ok",
        critical=False,
        metadata={
            "openai": openai,
            "deepseek": deepseek,
        },
    )


def get_system_health(*, force: bool = False) -> SystemHealth:
    global _health_cache, _health_cache_checked_at

    now = time.monotonic()
    if not force:
        with _health_cache_lock:
            if _health_cache is not None and (now - _health_cache_checked_at) < _HEALTH_CACHE_TTL:
                return _health_cache

    deps = [
        check_postgres(),
        check_redis(),
        check_queue(),
        check_event_bus(),
        check_mongo(),
        check_schema(),
        check_ai_providers(),
    ]
    plugin_hosts = plugin_host_inventory(probe=True)

    degraded_domains = get_degraded_domains()
    runtime_conditions = get_api_runtime_conditions()
    unsafe_conditions = [
        condition
        for condition in runtime_conditions
        if condition.get("classification") in {"unsafe_degraded", "startup_fatal"}
    ]
    critical_down = any(dep.status == "unavailable" and dep.critical for dep in deps)
    any_degraded = bool(runtime_conditions) or bool(degraded_domains) or any(
        dep.status in ("unavailable", "degraded") for dep in deps
    )

    if critical_down or unsafe_conditions:
        tier = "critical"
        http_status = 503
    elif any_degraded:
        tier = "degraded"
        http_status = 200
    else:
        tier = "healthy"
        http_status = 200

    if plugin_hosts["overall_status"] != "ok" and tier == "healthy":
        tier = "degraded"

    try:
        from AINDY.platform_layer.metrics import system_health_tier

        system_health_tier.set({"healthy": 0, "degraded": 1, "critical": 2}[tier])
    except Exception:
        pass

    result = SystemHealth(
        tier=tier,
        http_status=http_status,
        dependencies=deps,
        plugin_hosts=plugin_hosts,
    )
    with _health_cache_lock:
        _health_cache = result
        _health_cache_checked_at = now
    return result


def get_readiness_report() -> tuple[int, dict[str, Any]]:
    if settings.is_testing:
        inventory = trusted_python_execution_inventory()
        hosts = plugin_host_inventory(probe=True)
        return 200, {
            "status": "ready",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "checks": {
                "testing_mode": True,
                "trusted_python_execution": inventory,
                "extension_execution_posture": extension_execution_model_contract(),
                "extension_provenance": extension_provenance_inventory(),
                "plugin_hosts": hosts,
                "plugin_sandbox_attestation": dict(hosts.get("sandbox_attestation") or {}),
                "plugin_sandbox_posture": plugin_sandbox_assurance_posture(),
                "plugin_sandbox_platform": sandbox_platform_capability_matrix(),
            },
            "required_failures": [],
            "deployment_contract": deployment_contract_summary(),
            "readiness_scope": (
                "Testing-mode readiness bypasses runtime dependency enforcement and "
                "must not be used as an operator health signal."
            ),
        }

    health = get_system_health(force=True)
    api_state = get_api_runtime_state()
    dependency_by_name = {dep.name: dep for dep in health.dependencies}
    plugin_hosts = health.plugin_hosts or plugin_host_inventory(probe=True)

    checks: dict[str, Any] = {
        "process_role": api_state.get("process_role", "api"),
        "deployment_profile": api_state.get("deployment_profile", "unknown"),
        "deployment_profile_source": api_state.get(
            "deployment_profile_source",
            "unknown",
        ),
        "startup_complete": bool(api_state.get("startup_complete")),
        "scheduler_role": api_state.get("scheduler_role", "disabled"),
        "background_leadership_mode": api_state.get(
            "background_leadership_mode",
            "unknown",
        ),
        "background_enabled": bool(api_state.get("background_enabled")),
        "event_bus_ready": bool(api_state.get("event_bus_ready")),
        "external_python_override_active": bool(
            api_state.get("external_python_override_active")
        ),
        "external_python_override_execution_model": str(
            api_state.get(
                "external_python_override_execution_model",
                "external-python-blocked",
            )
        ),
        "degraded_domains": get_degraded_domains(),
        "runtime_conditions": get_api_runtime_conditions(),
        "trusted_python_execution": trusted_python_execution_inventory(),
        "extension_execution_posture": extension_execution_model_contract(),
        "extension_provenance": extension_provenance_inventory(),
        "plugin_hosts": plugin_hosts,
        "plugin_sandbox_attestation": dict(plugin_hosts.get("sandbox_attestation") or {}),
        "plugin_sandbox_posture": plugin_sandbox_assurance_posture(
            api_state.get("deployment_profile")
        ),
        "plugin_sandbox_platform": sandbox_platform_capability_matrix(),
    }
    if hostile_third_party_profile_required(str(checks["deployment_profile"] or "")):
        requirements = hostile_third_party_attestation_requirements()
        host_violations = {
            str(host.get("name") or "<unknown>"): hostile_third_party_attestation_violations(
                dict(host.get("sandbox_attestation") or {})
            )
            for host in list(plugin_hosts.get("hosts") or [])
        }
        checks["plugin_sandbox_attestation_policy"] = {
            "profile": requirements["profile"],
            "required_runner_type": requirements["required_runner_type"],
            "required_assurance_class": requirements["required_assurance_class"],
            "required_active_policies": dict(
                requirements["required_active_policies"]
            ),
            "required_verified_fields": list(
                requirements["required_verified_fields"]
            ),
            "host_violations": {
                name: violations
                for name, violations in host_violations.items()
                if violations
            },
        }

    failures: list[str] = []
    if not checks["startup_complete"]:
        failures.append("startup_incomplete")

    postgres = dependency_by_name.get("postgres")
    if postgres is not None:
        checks["postgres"] = postgres.status
        if postgres.status != "ok":
            failures.append("postgres")

    schema = dependency_by_name.get("schema")
    if schema is not None:
        checks["schema"] = schema.status
        if schema.metadata.get("schema_state"):
            checks["schema_state"] = schema.metadata["schema_state"]
        if schema.metadata.get("operator_action"):
            checks["schema_operator_action"] = schema.metadata["operator_action"]
        if schema.metadata.get("drift_classes"):
            checks["schema_drift_classes"] = schema.metadata["drift_classes"]
        if schema.metadata.get("remediation_categories"):
            checks["schema_remediation_categories"] = schema.metadata["remediation_categories"]
        if "offline_migration_required" in schema.metadata:
            checks["schema_offline_migration_required"] = bool(
                schema.metadata["offline_migration_required"]
            )
        if schema.metadata.get("inspection"):
            checks["schema_inspection"] = schema.metadata["inspection"]
        if schema.metadata.get("schema_contract"):
            checks["schema_contract"] = schema.metadata["schema_contract"]
        if schema.critical and schema.status != "ok":
            failures.append("schema")

    redis = dependency_by_name.get("redis")
    if redis is not None:
        checks["redis"] = redis.status
        if redis_required() and redis.status != "ok":
            failures.append("redis")

    queue = dependency_by_name.get("queue")
    if queue is not None:
        checks["queue"] = queue.status
        checks["queue_backend"] = queue.metadata.get("backend")
        if queue_backend_required() and queue.status != "ok":
            failures.append("queue")

    event_bus = dependency_by_name.get("event_bus")
    if event_bus is not None:
        checks["event_bus"] = event_bus.status
        if event_bus.detail:
            checks["event_bus_detail"] = event_bus.detail
        if event_bus_required() and event_bus.status != "ok":
            failures.append("event_bus")

    if checks["background_enabled"] and checks["scheduler_role"] == "leader":
        try:
            from AINDY.platform_layer import scheduler_service

            scheduler = scheduler_service.get_scheduler()
            checks["scheduler"] = "ok" if getattr(scheduler, "running", False) else "not_running"
        except Exception as exc:
            checks["scheduler"] = "not_running"
            checks["scheduler_detail"] = str(exc)
        if checks["scheduler"] != "ok":
            failures.append("scheduler")
    else:
        checks["scheduler"] = checks["scheduler_role"]

    if worker_required():
        worker = _check_worker_heartbeat()
        checks["worker"] = worker["status"]
        if worker.get("detail"):
            checks["worker_detail"] = worker["detail"]
        if worker["status"] != "ok":
            failures.append("worker")
    else:
        checks["worker"] = "not_required"

    # DEC-156 (a) — a runtime whose syscall registration stopped part-way (Phase 8) used to answer
    # 200 here; only /health/deep showed it.
    try:
        from AINDY.kernel.syscall_registry import SYSCALL_REGISTRY, SYSCALL_REGISTRY_MIN_COUNT

        registered = len(SYSCALL_REGISTRY)
        checks["syscall_registry_count"] = registered
        checks["syscall_registry"] = "ok" if registered >= SYSCALL_REGISTRY_MIN_COUNT else "incomplete"
    except Exception as exc:  # pragma: no cover - the registry is a plain dict
        checks["syscall_registry"] = "incomplete"
        checks["syscall_registry_detail"] = str(exc)
    if checks["syscall_registry"] != "ok":
        failures.append("syscall_registry")

    # DEC-156 (b) — only when an operator opted into refusing admission: then a runtime that would
    # refuse every execution must not report ready.
    from AINDY.kernel.resource_manager import quota_fail_closed_enabled, quota_redis_configured

    if quota_fail_closed_enabled() and quota_redis_configured():
        try:
            from AINDY.kernel.resource_manager import get_resource_manager

            quota_ok = get_resource_manager().is_redis_mode()
        except Exception:
            quota_ok = False
        checks["quota_backend"] = "ok" if quota_ok else "unavailable"
        if not quota_ok:
            failures.append("quota_backend")
    else:
        checks["quota_backend"] = "not_required"

    checks["plugin_hosts_overall_status"] = plugin_hosts.get("overall_status", "ok")
    if plugin_hosts.get("present") and plugin_hosts.get("overall_status") != "ok":
        failures.append("plugin_hosts")
    if (
        hostile_third_party_profile_required(str(checks["deployment_profile"] or ""))
        and (checks.get("plugin_sandbox_attestation_policy") or {}).get("host_violations")
    ):
        failures.append("plugin_sandbox_attestation")

    for condition in checks["runtime_conditions"]:
        if condition.get("classification") in {"unsafe_degraded", "startup_fatal"}:
            failures.append(str(condition.get("code")))

    failures = list(dict.fromkeys(failures))
    status_code = 200 if not failures else 503
    return status_code, {
        "status": "ready" if not failures else "not_ready",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "plugin_hosts": plugin_hosts,
        "plugin_sandbox_attestation": dict(plugin_hosts.get("sandbox_attestation") or {}),
        "plugin_sandbox_posture": plugin_sandbox_assurance_posture(
            checks.get("deployment_profile")
        ),
        "plugin_sandbox_platform": sandbox_platform_capability_matrix(),
        "required_failures": failures,
        "deployment_contract": deployment_contract_summary(),
        "readiness_scope": (
            "Ready means the runtime currently satisfies dependency and unsafe-condition "
            "checks for the active deployment profile. Assurance class, attestation, and "
            "certification are reported separately and must not be conflated. Ready does "
            "not imply stronger sandbox guarantees than the runtime explicitly reports."
        ),
    }


def _check_worker_heartbeat() -> dict[str, str]:
    if not settings.REDIS_URL:
        return {"status": "missing", "detail": "REDIS_URL not configured"}
    try:
        import redis as _redis

        client = _redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
        val = client.get("aindy:worker:heartbeat")
        if val is None:
            return {"status": "missing", "detail": "No worker heartbeat in Redis"}
        return {"status": "ok", "detail": f"last_beat={val.decode()}"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}
