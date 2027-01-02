"""DEC-159, DEC-160 — who can reach an MCP server: the bind rule and the SSE Host check.

With the single configured identity, whoever reaches the port acts as that user, so that mode is
served on loopback (or stdio) only. Each refusal is paired with a control that does start, so a
server that never starts cannot pass.
"""
from __future__ import annotations

import asyncio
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


# -- SSE's Host/Origin check (DEC-160) ---------------------------------------------------------


def _sse_status(app, method: str, path: str, host: str, origin: str | None = None) -> int:
    """The status ``app`` answers, driven as ASGI. An accepted SSE stream never ends by itself, so
    the request is cancelled as soon as the response starts."""
    statuses: list[int] = []

    headers = [(b"host", host.encode()), (b"content-type", b"application/json")]
    if origin:
        headers.append((b"origin", origin.encode()))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
        "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": headers,
        "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8080),
    }

    async def _drive():
        started = asyncio.Event()
        bodies = [{"type": "http.request", "body": b"", "more_body": False}]

        async def _receive():
            if bodies:
                return bodies.pop()
            await asyncio.Event().wait()  # a client that stays connected

        async def _send(message):
            if message["type"] == "http.response.start":
                statuses.append(message["status"])
                started.set()

        request = asyncio.ensure_future(app(scope, _receive, _send))
        try:
            await asyncio.wait_for(started.wait(), 10)
        finally:
            request.cancel()
            await asyncio.gather(request, return_exceptions=True)

    asyncio.run(_drive())
    return statuses[0]


#: (method, path, what an accepted request answers): /messages/ without a session id is a 400.
SSE_ENDPOINTS = [("GET", "/sse", 200), ("POST", "/messages/", 400)]


@pytest.mark.parametrize("method, path, accepted", SSE_ENDPOINTS)
def test_loopback_sse_accepts_loopback_names_only(single_identity, served, monkeypatch, method, path, accepted):
    monkeypatch.delenv("AINDY_MCP_SERVER_ALLOWED_HOSTS")
    mcp_server.serve_sse()
    app = served[0][0]

    assert _sse_status(app, method, path, "127.0.0.1:8080") == accepted  # control
    assert _sse_status(app, method, path, "localhost:8080", "http://localhost:3000") == accepted  # control
    assert _sse_status(app, method, path, "foreign.example") == 421
    assert _sse_status(app, method, path, "127.0.0.1:8080", "https://foreign.example") == 403


def test_network_sse_checks_the_listed_hosts(single_identity, served, monkeypatch):
    monkeypatch.setenv("AINDY_MCP_SERVER_MULTI_TENANT", "true")
    mcp_server.serve_sse(host="0.0.0.0")
    app = served[0][0]

    assert _sse_status(app, "GET", "/sse", "mcp.example.test") == 200  # control
    assert _sse_status(app, "GET", "/sse", "foreign.example") == 421


def test_network_sse_starts_with_no_listed_hosts(single_identity, served, monkeypatch):
    """Its callers carry credentials (DEC-159), so the list stays optional there."""
    monkeypatch.setenv("AINDY_MCP_SERVER_MULTI_TENANT", "true")
    monkeypatch.delenv("AINDY_MCP_SERVER_ALLOWED_HOSTS")
    mcp_server.serve_sse(host="0.0.0.0")

    assert _sse_status(served[0][0], "GET", "/sse", "anything.example") == 200


def test_a_real_client_still_works_over_loopback_sse(single_identity, served, monkeypatch):
    """Both endpoints through the check, with the SDK's own client: connect, initialize, list."""
    import socket
    import threading
    import time

    from mcp import ClientSession
    from mcp.client.sse import sse_client

    monkeypatch.delenv("AINDY_MCP_SERVER_ALLOWED_HOSTS")
    mcp_server.serve_sse()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(served[0][0], host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    async def _list():
        async with sse_client(f"http://127.0.0.1:{port}/sse") as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                return [tool.name for tool in (await session.list_tools()).tools]

    try:
        deadline = time.monotonic() + 15
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        assert asyncio.run(asyncio.wait_for(_list(), 30)) == ["nodus_memory_list"]
    finally:
        server.should_exit = True
        server.force_exit = True
        thread.join(10)
