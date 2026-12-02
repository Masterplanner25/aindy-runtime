"""bcrypt reads 72 bytes of a password; bcrypt 5 raises past that instead of truncating.

Two rules, each driven through the real route (the status code is the contract):

* A password being SET (register, change, reset) over 72 UTF-8 bytes is a 400. A 72-byte
  password is accepted beside each refusal, as the liveness control.
* Hashing and verifying feed bcrypt the first 72 bytes, as bcrypt 4 did. An account
  registered with a longer password under bcrypt 4 holds a hash of its first 72 bytes; it
  must still log in with the full password. Without the truncation, bcrypt 5 answers that
  login with a 500, and so does the closed-registration path, which hashes the raw input
  for timing equalisation before any validation.

The login and closed-registration tests only bite on bcrypt >= 5, which is what the
runtime pins. ``test_installed_bcrypt_refuses_long_input`` asserts that, so a downgrade
cannot quietly turn them into tests of nothing.
"""
from __future__ import annotations

import uuid

import bcrypt
import pytest
from fastapi.testclient import TestClient

from AINDY.services.auth_service import (
    MAX_PASSWORD_BYTES,
    create_password_reset_token,
    get_current_user,
    hash_password,
    verify_password,
)

pytestmark = pytest.mark.runtime_only

_AT_LIMIT = "p" * MAX_PASSWORD_BYTES  # 72 bytes
_OVER = "p" * (MAX_PASSWORD_BYTES + 28)  # 100 bytes
# 3 bytes per character: 24 characters is exactly 72 bytes, 25 is 75.
_CJK_AT_LIMIT = "密" * 24
_CJK_OVER = "密" * 25


def _client(app):
    return TestClient(app, raise_server_exceptions=False)


def _user(mock_db, *, hashed_password):
    from AINDY.db.models.user import User

    suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"bcrypt72-{suffix}@example.test",
        username=f"bcrypt72_{suffix}",
        hashed_password=hashed_password,
        is_active=True,
        is_admin=False,
        token_version=0,
    )
    mock_db.add(user)
    mock_db.commit()
    mock_db.refresh(user)
    return user


@pytest.fixture
def no_email(monkeypatch):
    monkeypatch.setattr(
        "AINDY.platform_layer.email_channel.send_email",
        lambda *a, **k: {"success": True},
    )


# -- the premise -------------------------------------------------------------------------


def test_installed_bcrypt_refuses_long_input():
    """The hazard this file guards. If this fails, bcrypt was downgraded below 5 and the
    login / closed-registration tests below pass whether or not the truncation exists."""
    with pytest.raises(ValueError):
        bcrypt.hashpw(_OVER.encode(), bcrypt.gensalt(4))


# -- setting a password: over 72 bytes is a 400 -----------------------------------------


def _register(client, password):
    return client.post(
        "/auth/register",
        json={"email": f"r-{uuid.uuid4().hex[:8]}@example.test", "password": password,
              "username": None},
    )


@pytest.mark.parametrize("password", [_OVER, _CJK_OVER], ids=["ascii_100", "cjk_75_bytes"])
def test_register_refuses_a_password_over_72_bytes(runtime_only_app, mock_db, no_email, password):
    with _client(runtime_only_app) as client:
        control = _register(client, _CJK_AT_LIMIT if "密" in password else _AT_LIMIT)
        resp = _register(client, password)
    assert control.status_code == 202, control.text
    assert resp.status_code == 400, resp.text
    assert "72 bytes" in resp.text


def test_register_measures_bytes_not_characters(runtime_only_app, mock_db, no_email):
    """25 CJK characters is short by character count and over the limit by bytes."""
    assert len(_CJK_OVER) < MAX_PASSWORD_BYTES < len(_CJK_OVER.encode("utf-8"))
    with _client(runtime_only_app) as client:
        assert _register(client, _CJK_OVER).status_code == 400


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: {
        "sub": str(user.id), "user_id": str(user.id), "email": user.email,
        "is_admin": False, "auth_type": "jwt",
    }
    return _client(app)


# One request per test, with the control as its own test: on the shared test connection a
# request after a 4xx (whose rollback erases the test's own row) or after a commit does not
# reliably see the user again (CLAUDE.md, "Tests — hazards that bite").


def _change(app, user, current, new):
    try:
        with _as(app, user) as client:
            return client.post(
                "/auth/password/change",
                json={"current_password": current, "new_password": new},
            )
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_change_accepts_a_new_password_at_72_bytes(runtime_only_app, mock_db):
    """Control for the refusal below."""
    user = _user(mock_db, hashed_password=hash_password("current-password"))
    resp = _change(runtime_only_app, user, "current-password", _AT_LIMIT)
    assert resp.status_code == 200, resp.text


def test_change_refuses_a_new_password_over_72_bytes(runtime_only_app, mock_db):
    user = _user(mock_db, hashed_password=hash_password("current-password"))
    resp = _change(runtime_only_app, user, "current-password", _OVER)
    assert resp.status_code == 400, resp.text
    assert "72 bytes" in resp.text


def test_reset_accepts_a_new_password_at_72_bytes(runtime_only_app, mock_db):
    """Control for the refusal below: the same request at exactly 72 bytes succeeds."""
    user = _user(mock_db, hashed_password=hash_password("old-password"))
    with _client(runtime_only_app) as client:
        resp = client.post(
            "/auth/password/reset",
            json={"token": create_password_reset_token(user), "new_password": _AT_LIMIT},
        )
    assert resp.status_code == 200, resp.text


def test_reset_refuses_a_new_password_over_72_bytes(runtime_only_app, mock_db):
    user = _user(mock_db, hashed_password=hash_password("old-password"))
    with _client(runtime_only_app) as client:
        resp = client.post(
            "/auth/password/reset",
            json={"token": create_password_reset_token(user), "new_password": _OVER},
        )
    assert resp.status_code == 400, resp.text
    assert "72 bytes" in resp.text


# -- verifying: an account from the bcrypt 4 era keeps working ---------------------------


def test_legacy_long_password_still_logs_in(runtime_only_app, mock_db):
    """Registered under bcrypt 4 with a 100-byte password: the stored hash covers the
    first 72 bytes. The user types the full 100 bytes, as they always have."""
    legacy_hash = bcrypt.hashpw(_OVER.encode()[:MAX_PASSWORD_BYTES], bcrypt.gensalt(4)).decode()
    user = _user(mock_db, hashed_password=legacy_hash)
    with _client(runtime_only_app) as client:
        resp = client.post("/auth/login", json={"email": user.email, "password": _OVER})
        wrong = client.post("/auth/login", json={"email": user.email, "password": "q" * 100})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["access_token"]
    assert wrong.status_code == 401, wrong.text


def test_legacy_long_password_can_change_password(runtime_only_app, mock_db):
    """The current-password check is a verify too; it must not 500 on the legacy input."""
    legacy_hash = bcrypt.hashpw(_OVER.encode()[:MAX_PASSWORD_BYTES], bcrypt.gensalt(4)).decode()
    user = _user(mock_db, hashed_password=legacy_hash)
    resp = _change(runtime_only_app, user, _OVER, "a-new-password")
    assert resp.status_code == 200, resp.text


def test_closed_registration_with_a_long_password_answers_202(runtime_only_app, mock_db, monkeypatch):
    """The closed branch hashes the raw submitted password (timing equalisation) before
    any validation. It must answer as it always does, not 500."""
    from AINDY.config import settings

    monkeypatch.setattr(settings, "AINDY_REGISTRATION", "closed", raising=False)
    with _client(runtime_only_app) as client:
        resp = _register(client, _OVER)
    assert resp.status_code == 202, resp.text


def test_hash_and_verify_read_the_first_72_bytes():
    """Byte-exact with bcrypt 4: a multi-byte character split at byte 72 is not decoded."""
    split = "p" * 71 + "密"  # 74 bytes; byte 72 is inside the character
    stored = hash_password(split)
    assert verify_password(split, stored)
    assert bcrypt.checkpw(split.encode()[:MAX_PASSWORD_BYTES], stored.encode())
