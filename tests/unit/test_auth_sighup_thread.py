"""AUTH-SIGNAL-THREAD-1 — `auth_service` installed its SIGHUP handler at import, so a FIRST import
off the main thread failed (`signal only works in main thread`), the KeyRing never loaded, and
capability tokens were MAC'd with the `SECRET_KEY` fallback. Found 2026-11-29 from Claw, whose
capability calls run in worker threads.

Each case runs in a fresh interpreter: the bug is about the FIRST import, which an in-process test
cannot see once anything has imported the module. Windows has no SIGHUP; the main-thread rule is
the same for every signal, so there the probe stands SIGTERM in for it.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.runtime_only

ROOT = Path(__file__).resolve().parents[2]

_PRELUDE = """
import json, signal, threading
if not hasattr(signal, "SIGHUP"):
    signal.SIGHUP = signal.SIGTERM  # Windows: same main-thread rule, different signal
out = {}
"""


def _run(body: str) -> tuple[dict, str]:
    env = dict(os.environ)
    env.update({
        "SECRET_KEY": "test-secret-key-for-sighup-probe-0123456789",
        "DATABASE_URL": env.get("DATABASE_URL", "") if env.get("DATABASE_URL", "").startswith("postgresql")
        else "postgresql://u:p@localhost:5432/db",  # never connected: the import builds no session
        "AINDY_ENV": "test",
        "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "AINDY")]),
    })
    proc = subprocess.run(
        [sys.executable, "-c", _PRELUDE + body + "\nprint('RESULT ' + json.dumps(out))"],
        capture_output=True, text=True, timeout=180, cwd=str(ROOT), env=env,
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")]
    assert lines, f"probe produced no result (rc={proc.returncode}):\n{proc.stderr[-1500:]}"
    return json.loads(lines[-1][len("RESULT "):]), proc.stdout + proc.stderr


def test_a_first_import_off_the_main_thread_succeeds_and_the_keyring_loads():
    out, log = _run("""
def t():
    try:
        import AINDY.services.auth_service as a
        out["imported"] = True
        out["keyring"] = a._key_ring is not None
        out["handler_installed"] = signal.getsignal(signal.SIGHUP) is a._reload_key_on_sighup
    except Exception as exc:
        out["import_error"] = repr(exc)
    from AINDY.agents.capability_service import _signing_keys
    out["keys"] = len(_signing_keys(for_verify=False))
th = threading.Thread(target=t); th.start(); th.join()
""")
    assert out.get("imported") is True, out.get("import_error")
    assert out["keyring"] is True
    assert out["keys"] >= 1
    assert out["handler_installed"] is False, "off the main thread the handler cannot be installed"
    assert "KeyRing unavailable for token MAC" not in log, "token MACs must come from the KeyRing"


def test_a_main_thread_import_still_installs_the_handler():
    """Liveness for the guard: the app's api imports on the main thread and keeps rotation."""
    out, _log = _run("""
import AINDY.services.auth_service as a
out["installed"] = signal.getsignal(signal.SIGHUP) is a._reload_key_on_sighup
""")
    assert out["installed"] is True


def test_an_embedder_can_install_it_from_the_main_thread_afterwards():
    out, _log = _run("""
def t():
    import AINDY.services.auth_service  # noqa: F401
th = threading.Thread(target=t); th.start(); th.join()
import AINDY.services.auth_service as a
out["before"] = signal.getsignal(signal.SIGHUP) is a._reload_key_on_sighup
out["returned"] = a.install_sighup_handler()
out["after"] = signal.getsignal(signal.SIGHUP) is a._reload_key_on_sighup
out["again"] = a.install_sighup_handler()  # idempotent
""")
    assert out == {"before": False, "returned": True, "after": True, "again": True}
