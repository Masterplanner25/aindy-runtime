"""FR-72 (DEC-151): an open provider circuit turned an outage's length into permanent rows.

On the app's server the OpenAI account ran out of credits and the breaker opened. The embedding
sweep still tried 25 nodes a minute; the breaker refused every call, and each refusal wrote
``external.call.failed`` + ``error.external_call``, both audit class (never pruned): ~3,000 rows
an hour. Now:

1. the sweep stops at the first circuit refusal (the next run's first call is the probe);
2. a refusal is ``external.call.rejected``, operational class, with no ``error.*`` event;
3. a ``429`` that says the account has no credits is not retried.

The sweep test drives the real chain: provider → ``perform_external_call`` → ``create_embedding``
→ the process-wide OpenAI breaker, forced open. Nothing below the breaker is faked.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.orm import sessionmaker

from tests.fixtures.db import build_private_engine

pytestmark = pytest.mark.runtime_only


@pytest.fixture
def maker(tmp_path, monkeypatch):
    engine = build_private_engine(tmp_path / "fr72.db")
    maker = sessionmaker(bind=engine, expire_on_commit=False)
    # perform_external_call opens its own session when none is passed (the embedding path).
    monkeypatch.setattr("AINDY.db.database.SessionLocal", maker)
    try:
        yield maker
    finally:
        engine.dispose()


@pytest.fixture
def openai_breaker():
    from AINDY.platform_layer.openai_client import get_openai_circuit_breaker

    breaker = get_openai_circuit_breaker()
    breaker.reset()
    try:
        yield breaker
    finally:
        breaker.reset()


def _open(breaker) -> None:
    from AINDY.kernel.circuit_breaker import CircuitState

    with breaker._lock:
        breaker._transition_to(CircuitState.OPEN, now=breaker._now())


def _types(maker) -> list[str]:
    from AINDY.db.models.system_event import SystemEvent

    with maker() as s:
        return sorted(row[0] for row in s.query(SystemEvent.type).all())


def _node(maker) -> str:
    from AINDY.memory.memory_persistence import MemoryNodeModel

    with maker() as s:
        node = MemoryNodeModel(
            id=uuid.uuid4(),
            content="remember this",
            node_type="insight",
            embedding_pending=True,
            embedding_status="pending",
        )
        s.add(node)
        s.commit()
        return str(node.id)


# ── 2. a refused call is not an audit event ───────────────────────────────────────────────


def _call(maker, exc):
    from AINDY.platform_layer.external_call_service import perform_external_call

    def boom():
        raise exc

    with maker() as s:
        with pytest.raises(type(exc)):
            perform_external_call(service_name="openai", operation=boom, db=s)


def test_control_a_real_failure_is_still_audited(maker):
    _call(maker, RuntimeError("429 - You have no credits remaining"))
    assert _types(maker) == ["error.external_call", "external.call.failed", "external.call.started"]


def test_a_circuit_refusal_is_rejected_not_failed(maker):
    from AINDY.kernel.circuit_breaker import CircuitOpenError

    _call(maker, CircuitOpenError("Circuit 'openai' is open; rejecting call"))
    assert _types(maker) == ["external.call.rejected", "external.call.started"]


def test_a_rewrapped_refusal_is_still_rejected(maker):
    from AINDY.kernel.circuit_breaker import CircuitOpenError

    try:
        raise CircuitOpenError("open")
    except CircuitOpenError as inner:
        try:
            raise RuntimeError("embedding failed") from inner
        except RuntimeError as outer:
            wrapped = outer
    _call(maker, wrapped)
    assert _types(maker) == ["external.call.rejected", "external.call.started"]


def test_rejected_is_operational_and_failed_stays_audit():
    from AINDY.core.system_event_retention import (
        RETENTION_AUDIT,
        RETENTION_OPERATIONAL,
        retention_class_for,
    )

    assert retention_class_for("external.call.rejected") == RETENTION_OPERATIONAL
    assert retention_class_for("external.call.failed") == RETENTION_AUDIT  # control
    assert retention_class_for("error.external_call") == RETENTION_AUDIT  # control


# ── 1. the sweep stops on an open circuit ─────────────────────────────────────────────────


@pytest.fixture
def real_openai_provider(monkeypatch):
    """The real OpenAI provider, with a client the breaker never lets it reach."""
    from AINDY.memory import embedding_service
    from AINDY.memory.embedding_providers import OpenAIEmbeddingProvider

    class _Unreachable:
        class embeddings:  # noqa: N801
            @staticmethod
            def create(**kwargs):
                raise AssertionError("the open breaker let a call through")

    provider = OpenAIEmbeddingProvider()
    provider._client = _Unreachable()
    monkeypatch.setattr(embedding_service, "_provider", provider)
    yield provider
    embedding_service.reset_embedding_provider()


def test_the_sweep_stops_at_the_first_refusal(maker, openai_breaker, real_openai_provider):
    from AINDY.memory.embedding_jobs import process_pending_embeddings

    nodes = [_node(maker) for _ in range(3)]
    _open(openai_breaker)

    with maker() as s:
        result = process_pending_embeddings(db=s)

    assert result["stopped"] == "circuit_open"
    assert result["processed"] == 1, "the sweep kept calling into an open circuit"
    types = _types(maker)
    assert types.count("external.call.rejected") == 1
    assert "external.call.failed" not in types
    assert not any(t.startswith("error.") for t in types)
    assert len(nodes) == 3


def test_control_an_ordinary_failure_does_not_stop_the_sweep(maker, monkeypatch):
    from AINDY.memory import embedding_jobs

    for _ in range(3):
        _node(maker)

    def fail(text):
        raise RuntimeError("provider timed out")

    monkeypatch.setattr(embedding_jobs, "generate_embedding", fail)
    with maker() as s:
        result = embedding_jobs.process_pending_embeddings(db=s)

    assert result["processed"] == 3
    assert result["deferred"] == 3
    assert result["stopped"] is None


# ── 3. a 429 with no credits is not retried ───────────────────────────────────────────────


class RateLimitError(Exception):  # named like the SDK's: _is_retryable matches by type name
    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


def test_quota_exhausted_is_recognised():
    from AINDY.platform_layer.llm_client import is_quota_exhausted

    assert is_quota_exhausted(RateLimitError("429", code="insufficient_quota"))
    assert is_quota_exhausted(RateLimitError("Error code: 429 - You have no credits remaining"))
    try:
        raise RateLimitError("429", code="insufficient_quota")
    except RateLimitError as inner:
        try:
            raise RuntimeError("openai embedding request failed") from inner
        except RuntimeError as outer:
            assert is_quota_exhausted(outer)
    assert not is_quota_exhausted(RateLimitError("Rate limit reached", code="rate_limit_exceeded"))
    assert not is_quota_exhausted(None)


@pytest.mark.parametrize("module", ["openai_client", "deepseek_client"])
def test_no_credits_is_not_retryable_but_a_rate_limit_is(module):
    import importlib

    is_retryable = importlib.import_module(f"AINDY.platform_layer.{module}")._is_retryable
    assert is_retryable(RateLimitError("Rate limit reached", code="rate_limit_exceeded"))  # control
    assert not is_retryable(RateLimitError("429", code="insufficient_quota"))


def test_embedding_service_does_not_retry_no_credits(monkeypatch):
    from AINDY.config import settings
    from AINDY.memory import embedding_service

    calls = []

    class _Provider:
        name = "fake"
        dimensions = 4

        def __init__(self, exc):
            self.exc = exc

        def testing_short_circuit(self):
            return False

        def embed_one(self, text):
            calls.append(text)
            raise self.exc

    monkeypatch.setattr(settings, "OPENAI_MAX_RETRIES", 3)
    monkeypatch.setattr(settings, "OPENAI_RETRY_BACKOFF_BASE_SECONDS", 0)

    monkeypatch.setattr(embedding_service, "_provider", _Provider(RuntimeError("timeout")))
    with pytest.raises(embedding_service.EmbeddingFailedError):
        embedding_service.generate_embedding("x")
    assert len(calls) == 3  # control: an ordinary failure is retried

    calls.clear()
    monkeypatch.setattr(
        embedding_service, "_provider", _Provider(RateLimitError("429", code="insufficient_quota"))
    )
    with pytest.raises(embedding_service.EmbeddingFailedError):
        embedding_service.generate_embedding("x")
    assert len(calls) == 1
