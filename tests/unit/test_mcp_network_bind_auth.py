"""DEC-159 — an MCP server bound beyond loopback needs every call to carry a credential.

With the single configured identity, whoever reaches the port acts as that user, so that mode is
served on loopback (or stdio) only. Each refusal is paired with a control that does start, so a
server that never starts cannot pass.
"""
from __future__ import annotations

import sys

import pytest

pytest.importorskip("nodus_mcp_aindy")
uvicorn = pytest.importorskip("uvicorn")

from AINDY.platform_layer import mcp_server  # noqa: E402

pytestmark = pytest.mark.runtime_only

USER = "00000000-0000-0000-0000-00000000a11c"
#: "" binds every interface; "127.0.0.1.example" only looks like loopback.
NETWORK_HOSTS = ["0.0.0.0", "::", "", "192.168.1.10", "mcp.example.test", "127.0.0.1.example"]


@pytest.fixture
def single_identity(monkeypatch):
    for name in ("AINDY_MCP_SERVER_MULTI_TENANT", "AINDY_MCP_OAUTH", "AINDY_MCP_SERVER_ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AINDY_MCP_SERVER_USER_ID", USER)
    monkeypatch.setenv("AINDY_MCP_SERVER_TOOLS", "sys.v1.memory.list")
    # Listed, so the Host check (DEC-127) is satisfied and cannot be what refuses.
    monkeypatch.setenv("AINDY_MCP_SERVER_ALLOWED_HOSTS", "mcp.example.test")


@pytest.fixture
def served(monkeypatch):
    """Record what would be served, instead of blocking."""
    calls: list[tuple] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, *, host, port: calls.append((app, host, port)))
    return calls


SERVE = {"sse": mcp_server.serve_sse, "http": mcp_server.serve_http}


@pytest.mark.parametrize("transport", ["sse", "http"])
@pytest.mark.parametrize("host", NETWORK_HOSTS)
def test_a_single_identity_server_refuses_a_network_bind(single_identity, served, transport, host):
    with pytest.raises(RuntimeError, match="DEC-159"):
        SERVE[transport](host=host)
    assert served == []


@pytest.mark.parametrize("transport", ["sse", "http"])
@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_a_single_identity_server_still_serves_loopback(single_identity, served, transport, host):
    SERVE[transport](host=host)
    assert [(h, p) for _app, h, p in served] == [(host, 8080)]


@pytest.mark.parametrize("transport", ["sse", "http"])
def test_per_session_identity_may_bind_the_network(single_identity, served, monkeypatch, transport):
    monkeypatch.setenv("AINDY_MCP_SERVER_MULTI_TENANT", "true")
    SERVE[transport](host="0.0.0.0")
    assert [h for _app, h, _p in served] == ["0.0.0.0"]


def test_oauth_may_bind_the_network_over_http(single_identity, served, monkeypatch):
    monkeypatch.setenv("AINDY_MCP_OAUTH", "on")
    monkeypatch.setenv("AINDY_MCP_PUBLIC_URL", "https://mcp.example.test")
    mcp_server.serve_http(host="0.0.0.0")
    assert [h for _app, h, _p in served] == ["0.0.0.0"]


@pytest.mark.parametrize("transport", ["sse", "http"])
def test_the_cli_serves_loopback_when_no_host_is_given(single_identity, served, monkeypatch, transport):
    import AINDY.runtime_only  # noqa: F401

    with pytest.raises(SystemExit) as exit_info:
        sys.modules["AINDY.runtime_only"]._run_mcp_server(transport)
    assert exit_info.value.code == 0
    assert [h for _app, h, _p in served] == ["127.0.0.1"]


@pytest.mark.parametrize("transport", ["sse", "http"])
def test_the_cli_reports_the_refusal(single_identity, served, capsys, transport):
    import AINDY.runtime_only  # noqa: F401

    with pytest.raises(SystemExit) as exit_info:
        sys.modules["AINDY.runtime_only"]._run_mcp_server(transport, host="0.0.0.0")
    assert exit_info.value.code == 1
    assert "AINDY_MCP_SERVER_MULTI_TENANT=true" in capsys.readouterr().err
    assert served == []
