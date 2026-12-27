"""DEC-155: a provider with no API key configured is never called.

Every provider client used to build its SDK client with a placeholder key
(``missing-openai-api-key`` and so on) when none was set, so a call still went over the network,
request body included, and came back 401. On a server with no ``OPENAI_API_KEY``, each memory
write's embedding did that three times before the breaker opened. Now:

1. each client refuses with ``LLMProviderNotConfiguredError`` before touching its SDK client;
2. the breaker wrapper refuses first, so a missing key neither reserves budget nor opens the circuit;
3. the embedding provider makes no external call, so no ``external.call.*`` events are written,
   and the sweep stops on the first refusal;
4. on any other path, the refusal is recorded like a breaker refusal: ``external.call.rejected``,
   operational, never an audit failure.

Each refusal test has a control with a key set, where the SDK client IS called. That shows the
guard, not a broken fixture, is what stops the call.
"""
from __future__ import annotations

import sys
import types
import uuid
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.orm import sessionmaker

from tests.fixtures.db import build_private_engine

pytestmark = pytest.mark.runtime_only


def _sdk_double():
    """A stand-in SDK class: constructing it returns an instance whose calls are recorded."""
    instance = MagicMock(name="sdk_instance")
    return MagicMock(name="SDK", return_value=instance), instance


# ── 1. each client refuses before its SDK client is touched ─────────────────────────────────


def _openai(api_key):
    sdk, instance = _sdk_double()
    with patch("AINDY.platform_layer.openai_client.OpenAI", sdk):
        from AINDY.platform_layer.openai_client import OpenAILLMClient

        return OpenAILLMClient(api_key=api_key), instance


def _deepseek(api_key):
    sdk, instance = _sdk_double()
    with patch("AINDY.platform_layer.deepseek_client.OpenAI", sdk):
        from AINDY.platform_layer.deepseek_client import DeepSeekLLMClient

        return DeepSeekLLMClient(api_key=api_key), instance


def _azure(api_key):
    sdk, instance = _sdk_double()
    with patch("openai.AzureOpenAI", sdk):
        from AINDY.platform_layer.azure_openai_client import AzureOpenAILLMClient

        return AzureOpenAILLMClient(api_key=api_key, endpoint="https://example.openai.azure.com"), instance


def _anthropic(api_key):
    sdk, instance = _sdk_double()
    fake_module = types.SimpleNamespace(Anthropic=sdk)
    with patch.dict(sys.modules, {"anthropic": fake_module}):
        from AINDY.platform_layer.anthropic_client import AnthropicLLMClient

        return AnthropicLLMClient(api_key=api_key), instance


_CHAT = [
    ("openai", _openai, lambda c: c.chat_completion_response(model="m", messages=[]), "chat.completions.create"),
    ("deepseek", _deepseek, lambda c: c.chat_completion_response(model="m", messages=[]), "chat.completions.create"),
    ("azure", _azure, lambda c: c.chat_completion_response(model="m", messages=[]), "chat.completions.create"),
    ("anthropic", _anthropic, lambda c: c.messages_create(model="m", messages=[]), "messages.create"),
]


def _sdk_method(instance, dotted):
    obj = instance
    for part in dotted.split("."):
        obj = getattr(obj, part)
    return obj


@pytest.mark.parametrize("name,build,call,sdk_path", _CHAT, ids=[c[0] for c in _CHAT])
def test_a_client_with_no_key_refuses_before_the_sdk(name, build, call, sdk_path):
    from AINDY.platform_layer.llm_client import LLMProviderNotConfiguredError

    client, instance = build("")
    assert client.is_configured() is False
    with pytest.raises(LLMProviderNotConfiguredError):
        call(client)
    _sdk_method(instance, sdk_path).assert_not_called()


@pytest.mark.parametrize("name,build,call,sdk_path", _CHAT, ids=[c[0] for c in _CHAT])
def test_control_a_client_with_a_key_reaches_the_sdk(name, build, call, sdk_path):
    client, instance = build("sk-real")
    assert client.is_configured() is True
    try:
        call(client)
    except Exception:
        pass  # the double's return value may not parse; only the call matters here
    _sdk_method(instance, sdk_path).assert_called_once()


def test_an_openai_embedding_with_no_key_is_not_sent():
    from AINDY.platform_layer.llm_client import LLMProviderNotConfiguredError

    client, instance = _openai("")
    with pytest.raises(LLMProviderNotConfiguredError):
        client.create_embedding_response(input="secret text")
    instance.embeddings.create.assert_not_called()


def test_an_injected_client_counts_as_configured():
    """Tests and per-user keys (FR-59) inject a client; that must keep working without a key."""
    from AINDY.platform_layer.openai_client import OpenAILLMClient

    injected = MagicMock()
    client = OpenAILLMClient(api_key="", client=injected)
    assert client.is_configured() is True
    client.create_embedding_response(input="x")
    injected.embeddings.create.assert_called_once()


# ── 2. the breaker wrapper refuses first ────────────────────────────────────────────────────


def test_a_missing_key_never_opens_the_circuit():
    from AINDY.kernel.circuit_breaker import CircuitBreaker, CircuitState
    from AINDY.platform_layer.llm_client import CircuitBreakerLLMClient, LLMProviderNotConfiguredError

    client, instance = _openai("")
    breaker = CircuitBreaker(name="dec155-test", failure_threshold=2, recovery_timeout_secs=60)
    wrapped = CircuitBreakerLLMClient(client, provider="openai", breaker=breaker)
    for _ in range(5):
        with pytest.raises(LLMProviderNotConfiguredError):
            wrapped.call_method("create_embedding_response", input="x")
    assert breaker.state == CircuitState.CLOSED
    assert wrapped.is_configured() is False
    instance.embeddings.create.assert_not_called()


def test_the_refusal_is_not_retryable():
    from AINDY.platform_layer.llm_client import LLMProviderNotConfiguredError, is_provider_unconfigured
    from AINDY.platform_layer.openai_client import _is_retryable

    exc = LLMProviderNotConfiguredError("openai has no API key configured")
    assert _is_retryable(exc) is False
    assert is_provider_unconfigured(exc) is True
    try:
        raise RuntimeError("wrapped") from exc
    except RuntimeError as outer:
        assert is_provider_unconfigured(outer) is True
    assert is_provider_unconfigured(RuntimeError("401")) is False  # control


# ── 3 and 4. no external call, operational record, sweep stops ──────────────────────────────


@pytest.fixture
def maker(tmp_path, monkeypatch):
    engine = build_private_engine(tmp_path / "dec155.db")
    maker = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr("AINDY.db.database.SessionLocal", maker)
    try:
        yield maker
    finally:
        engine.dispose()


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


def test_a_refusal_on_another_path_is_rejected_not_failed(maker):
    from AINDY.platform_layer.external_call_service import perform_external_call
    from AINDY.platform_layer.llm_client import LLMProviderNotConfiguredError

    def refuse():
        raise LLMProviderNotConfiguredError("deepseek has no API key configured")

    with maker() as s:
        with pytest.raises(LLMProviderNotConfiguredError):
            perform_external_call(service_name="deepseek", operation=refuse, db=s)
    assert _types(maker) == ["external.call.rejected", "external.call.started"]


@pytest.fixture
def unconfigured_openai_provider(monkeypatch):
    """The real OpenAI embedding provider, wired to a breaker-wrapped client with no key."""
    from AINDY.kernel.circuit_breaker import CircuitBreaker
    from AINDY.memory import embedding_service
    from AINDY.memory.embedding_providers import OpenAIEmbeddingProvider
    from AINDY.platform_layer.llm_client import CircuitBreakerLLMClient

    client, instance = _openai("")
    provider = OpenAIEmbeddingProvider()
    provider._client = CircuitBreakerLLMClient(
        client, provider="openai", breaker=CircuitBreaker(name="dec155-sweep", failure_threshold=5)
    )
    monkeypatch.setattr(embedding_service, "_provider", provider)
    yield instance
    embedding_service.reset_embedding_provider()


def test_the_sweep_stops_and_sends_nothing(maker, unconfigured_openai_provider):
    from AINDY.memory.embedding_jobs import process_pending_embeddings

    for _ in range(3):
        _node(maker)
    with maker() as s:
        result = process_pending_embeddings(db=s)

    assert result["stopped"] == "provider_unconfigured"
    assert result["processed"] == 1
    unconfigured_openai_provider.embeddings.create.assert_not_called()
    assert not any(t.startswith("external.call.") for t in _types(maker)), (
        "a call that was never made recorded external-call events"
    )
