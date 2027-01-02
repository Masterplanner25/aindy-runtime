"""
A.I.N.D.Y. Authentication Service

Provides:
- JWT token creation and verification (user auth)
- API key validation (service-to-service auth)
- Password hashing utilities
"""
import hashlib
import hmac
import os
import signal
import threading
from datetime import datetime, timedelta, timezone
import re
from typing import Optional, TYPE_CHECKING

import jwt
from jwt import PyJWTError
from passlib.context import CryptContext
from fastapi import HTTPException, Security, Depends
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
    APIKeyHeader,
)
from sqlalchemy.orm import Session
from starlette.requests import HTTPConnection

from AINDY.config import settings
from AINDY.db.database import get_db
from AINDY.platform_layer.user_ids import parse_user_id


class KeyRing:
    """
    Two-slot JWT key ring supporting live rotation.

    Signing always uses the active key.
    Verification tries active first, then previous (grace period).
    """

    def __init__(
        self,
        active: str,
        previous: Optional[str] = None,
        grace_hours: int = 24,
    ) -> None:
        self._lock = threading.RLock()
        self._active = active
        self._previous = previous
        self._previous_expires: Optional[datetime] = None
        self._grace_hours = grace_hours
        if previous:
            self._previous_expires = datetime.now(timezone.utc) + timedelta(hours=grace_hours)

    @property
    def active_key(self) -> str:
        with self._lock:
            return self._active

    def rotate(self, new_key: str) -> None:
        """Promote active → previous (with expiry), set new active key."""
        with self._lock:
            if new_key == self._active:
                return
            self._previous = self._active
            self._previous_expires = datetime.now(timezone.utc) + timedelta(
                hours=self._grace_hours
            )
            self._active = new_key

    def verify_keys(self) -> list[str]:
        """Return keys to try for verification, most recent first."""
        with self._lock:
            keys = [self._active]
            if self._previous and self._previous_expires:
                if datetime.now(timezone.utc) < self._previous_expires:
                    keys.append(self._previous)
                else:
                    self._previous = None
                    self._previous_expires = None
            return keys

    def reload_from_env(self) -> bool:
        """Reload active key from SECRET_KEY env var. Returns True if key changed."""
        new_key = os.getenv("SECRET_KEY", "")
        if not new_key or new_key == self._active:
            return False
        self.rotate(new_key)
        return True


# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT config
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours
_key_ring = KeyRing(active=settings.SECRET_KEY)

# API key config
API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)
_platform_key_header = APIKeyHeader(name="X-Platform-Key", auto_error=False)


def _get_signing_key() -> str:
    return _key_ring.active_key


def signing_key() -> str:
    """Active signing secret (mint side). Rotated via ``rotate_signing_key`` / SIGHUP.

    Shared by JWT signing and the agent capability-token HMAC (AGENT-HARDEN-2) so
    both ride the same rotation machinery.
    """
    return _key_ring.active_key


def verification_keys() -> list[str]:
    """Secrets to try when verifying a MAC/JWT: active first, then previous within
    the rotation grace window. Mirrors the JWT verify path.
    """
    return _key_ring.verify_keys()


def rotate_signing_key(new_key: str) -> bool:
    if new_key == _key_ring.active_key:
        return False
    _key_ring.rotate(new_key)
    return True


# ── Password utilities ──────────────────────────────────────────────────────

# The floor for every path that sets a password: `register_user` and
# `change_user_password`. Deliberately NOT configurable — a security floor an operator
# can switch off is not a floor. Raising it is a code change.
#
# Applied to registration 2026-08-01 (previously change-only). This rejects *new*
# registrations under the length; it does not invalidate any stored password, and login
# is unaffected. The blast radius is a downstream registration form that permitted
# shorter passwords, which now gets a 400.
MIN_PASSWORD_LENGTH = 8

# bcrypt reads at most 72 bytes of a password. Up to bcrypt 4.x the rest was dropped
# silently; bcrypt 5 raises ``ValueError`` instead. Two rules follow, and both matter:
#
# * A password being SET (register, change, reset) over 72 UTF-8 bytes is refused with a
#   400, because bytes past 72 would never be checked. Measured in bytes, not characters: a
#   non-ASCII password reaches the limit in fewer characters.
# * Hashing and verifying feed bcrypt the first 72 UTF-8 bytes, exactly what bcrypt 4 did.
#   That keeps every stored hash valid: an account registered before the limit with a longer
#   password holds a hash of its first 72 bytes and still logs in with the full password.
#   Refusing a long password at LOGIN would lock that user out, and on bcrypt 5 an
#   untruncated verify would answer them with a 500. ``hash_password`` must never raise
#   either: registration hashes the raw submitted password for timing equalisation before
#   any validation runs.
MAX_PASSWORD_BYTES = 72


def _bcrypt_secret(password: str) -> bytes:
    """The bytes bcrypt actually reads: the first 72 of the UTF-8 encoding."""
    return password.encode("utf-8")[:MAX_PASSWORD_BYTES]


def check_new_password(password: str, *, subject: str = "Password") -> None:
    """Raise 400 if a password being SET is outside the policy. Never call on login."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"{subject} must be at least {MIN_PASSWORD_LENGTH} characters",
        )
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{subject} must be at most {MAX_PASSWORD_BYTES} bytes "
                "(UTF-8; non-ASCII characters take 2-4 bytes each)"
            ),
        )


def hash_password(password: str) -> str:
    return pwd_context.hash(_bcrypt_secret(password))


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(_bcrypt_secret(plain), hashed)


# ── JWT utilities ───────────────────────────────────────────────────────────

# Every token this service mints declares what it is for, and every token it accepts
# is checked against that. Before this existed, `decode_access_token` accepted ANY
# HS256 token verifying against a KeyRing secret and examined nothing else — so any
# other token type signed with the same key (a password-reset token carrying `sub`
# and `tv`, say) was silently a valid bearer access token for that user.
#
# FR-6 keeps the primary control at a lower level — non-access tokens are signed with
# a domain-separated derived key, so they cannot verify here at all. This claim is
# defence in depth: it makes the "wrong token type" failure explicit rather than
# relying on every future token type remembering to derive its own key.
ACCESS_TOKEN_PURPOSE = "access"


def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
    token_version: int = 0,
) -> str:
    to_encode = data.copy()
    to_encode["tv"] = token_version
    to_encode["purpose"] = ACCESS_TOKEN_PURPOSE
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, _get_signing_key(), algorithm=ALGORITHM)


# ── Email-verification tokens (FR-6 Phase C) ─────────────────────────

#: Separate domain from the reset token, not just a different purpose claim. Reusing the
#: reset domain would make a verification link redeemable as a password reset and vice
#: versa — two flows with different authority, one credential.
EMAIL_VERIFY_DOMAIN = b"aindy-email-verify-v1"
EMAIL_VERIFY_PURPOSE = "email_verify"


def _verify_signing_key() -> str:
    return _derive_domain_key(signing_key(), EMAIL_VERIFY_DOMAIN)


def _verify_verification_keys() -> list[str]:
    return [_derive_domain_key(k, EMAIL_VERIFY_DOMAIN) for k in verification_keys()]


def create_email_verification_token(user, *, ttl_hours: int | None = None) -> str:
    """Mint an address-verification token.

    Deliberately does NOT pin ``token_version``: unlike a reset token, this one must
    survive ordinary account activity between registering and clicking the link. Logging in
    elsewhere, or an admin invalidating sessions, should not silently void a verification
    email. Single-use comes from ``is_verified`` instead — a consumed token finds the
    account already verified.
    """
    ttl = int(
        ttl_hours
        if ttl_hours is not None
        else getattr(settings, "AINDY_EMAIL_VERIFY_TTL_HOURS", 48)
    )
    payload = {
        "sub": str(user.id),
        "purpose": EMAIL_VERIFY_PURPOSE,
        "exp": datetime.now(timezone.utc) + timedelta(hours=ttl),
    }
    return jwt.encode(payload, _verify_signing_key(), algorithm=ALGORITHM)


def verify_email_token(token: str) -> dict:
    """Return the claims of a valid verification token, or raise a generic 400."""
    generic = HTTPException(status_code=400, detail="Invalid or expired verification token")
    for key in _verify_verification_keys():
        try:
            payload = jwt.decode(token, key, algorithms=[ALGORITHM])
        except PyJWTError:
            continue
        if payload.get("purpose") != EMAIL_VERIFY_PURPOSE:
            raise generic
        return payload
    raise generic


def confirm_email_verification(*, token: str, db: Session):
    """Consume a verification token and mark the address confirmed. Returns the user.

    Idempotent on an already-verified account: re-following a link the user already used
    succeeds rather than erroring, because the user-visible outcome is identical and an
    error would only be confusing.
    """
    from AINDY.db.models.user import User

    claims = verify_email_token(token)
    user_uuid = parse_user_id(claims.get("sub"))
    user = db.query(User).filter(User.id == user_uuid).first() if user_uuid else None
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    if not user.is_verified:
        user.is_verified = True
        user.verified_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
    return user


# ── Password-reset tokens (FR-6 Phase B) ────────────────────────────────────

#: Domain string mixed into the signing key for password-reset tokens.
#:
#: This is the PRIMARY control against token confusion, not the ``purpose`` claim.
#: ``decode_access_token`` verifies against the raw KeyRing secret, so a reset token
#: signed with that secret would be a structurally valid access token — it carries
#: ``sub`` and ``tv``, which is everything ``_resolve_authenticated_jwt_user`` needs.
#: Deriving a separate key means a reset token cannot verify there at all, regardless of
#: what any future code does or forgets to check.
#:
#: Versioned so the derivation can be changed without silently accepting old tokens.
PASSWORD_RESET_DOMAIN = b"aindy-password-reset-v1"
PASSWORD_RESET_PURPOSE = "password_reset"


def _derive_domain_key(secret: str, domain: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), domain, hashlib.sha256).hexdigest()


def _reset_signing_key() -> str:
    return _derive_domain_key(signing_key(), PASSWORD_RESET_DOMAIN)


def _reset_verification_keys() -> list[str]:
    """Derived from every key the access path would accept, so reset tokens survive a
    signing-key rotation exactly as long as access tokens do — no separate grace window
    to reason about."""
    return [_derive_domain_key(k, PASSWORD_RESET_DOMAIN) for k in verification_keys()]


def create_password_reset_token(user, *, ttl_minutes: int | None = None) -> str:
    """Mint a single-use, time-boxed password-reset token.

    Single-use is structural rather than bookkept: the token pins ``tv`` to the user's
    current ``token_version``, and consuming it bumps that version. A replay then fails the
    version comparison. No table, no revocation list, no cleanup job.
    """
    ttl = int(
        ttl_minutes
        if ttl_minutes is not None
        else getattr(settings, "AINDY_PASSWORD_RESET_TTL_MINUTES", 30)
    )
    payload = {
        "sub": str(user.id),
        "tv": int(getattr(user, "token_version", 0)),
        "purpose": PASSWORD_RESET_PURPOSE,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ttl),
    }
    return jwt.encode(payload, _reset_signing_key(), algorithm=ALGORITHM)


def verify_password_reset_token(token: str) -> dict:
    """Return the claims of a valid reset token, or raise 400.

    Every rejection — bad signature, wrong purpose, expired, already used — returns the
    same message. A caller holding a token should not learn *why* it failed, since
    "expired" versus "already used" versus "not a reset token" all disclose account state.
    """
    generic = HTTPException(status_code=400, detail="Invalid or expired reset token")
    for key in _reset_verification_keys():
        try:
            payload = jwt.decode(token, key, algorithms=[ALGORITHM])
        except PyJWTError:
            continue
        if payload.get("purpose") != PASSWORD_RESET_PURPOSE:
            raise generic
        return payload
    raise generic


def reset_password_with_token(*, token: str, new_password: str, db: Session):
    """Consume a reset token and set the new password. Returns the user.

    Applies the same floor as every other password-setting path, and bumps
    ``token_version`` — which both invalidates every existing session and burns this token.
    """
    from AINDY.db.models.user import User

    claims = verify_password_reset_token(token)

    check_new_password(new_password)

    user_uuid = parse_user_id(claims.get("sub"))
    user = db.query(User).filter(User.id == user_uuid).first() if user_uuid else None
    if not user:
        # Same generic error: a token naming a deleted user must not be distinguishable
        # from a forged one.
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    if int(claims.get("tv", -1)) != int(getattr(user, "token_version", 0)):
        # The version moved since the token was minted: it has already been used, or the
        # user logged out / changed their password / was force-invalidated meanwhile.
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user.hashed_password = hash_password(new_password)
    bump_token_version(user)
    db.commit()
    db.refresh(user)
    return user


def _normalize_username_candidate(value: str | None) -> str:
    raw = (value or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9._-]+", "_", raw).strip("._-")
    return normalized or "user"


def _resolve_username(*, email: str, username: str | None, db: Session) -> str:
    from AINDY.db.models.user import User

    base = _normalize_username_candidate(username or email.split("@", 1)[0])
    candidate = base
    suffix = 1
    while db.query(User).filter(User.username == candidate).first():
        suffix += 1
        candidate = f"{base}_{suffix}"
    return candidate


def decode_access_token(token: str) -> dict:
    """Decode and validate an **access** token.

    Rejects a structurally valid, correctly-signed token that was minted for some other
    purpose. Without this the only question asked was "does the signature verify?", which
    made every token type sharing the signing key interchangeable with a session.

    Note the deliberate response shape: a wrong-purpose token gets the *same* generic 401
    as a bad signature. Telling a caller "this is a valid password-reset token, just not
    usable here" would confirm both that the token is genuine and which account it belongs
    to.
    """
    last_exc = None
    for key in _key_ring.verify_keys():
        try:
            payload = jwt.decode(token, key, algorithms=[ALGORITHM])
        except PyJWTError as exc:
            last_exc = exc
            continue
        if payload.get("purpose") != ACCESS_TOKEN_PURPOSE:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return payload
    raise HTTPException(
        status_code=401,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    ) from last_exc


def _resolve_authenticated_jwt_user(payload: dict, db: Session | None) -> dict:
    from AINDY.db.models.user import User

    user_uuid = parse_user_id(payload.get("sub"))
    if user_uuid is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid authenticated user id",
            headers={"WWW-Authenticate": "Bearer"},
        )
    resolved = dict(payload)
    resolved["sub"] = str(user_uuid)
    resolved["user_id"] = str(user_uuid)
    # HTTP-SCOPE-GAP-1 — seed the ordinary (non-admin) grant here, before the degraded
    # return paths below. Two of them (no usable Session; a DB error under TEST_MODE) return
    # `resolved` without ever reading the user row, and a principal with no `session_scopes`
    # is now denied every scope — so seeding is what keeps those paths working at all.
    # Non-admin is the safe seed: the admin extras are added only once the row confirms them.
    from AINDY.auth.api_key_auth import derive_session_scopes

    resolved["session_scopes"] = derive_session_scopes(is_admin=False)

    if db is None:
        raise HTTPException(
            status_code=503,
            detail="Authentication backend unavailable",
        )
    if not isinstance(db, Session):
        return resolved

    try:
        user = db.query(User).filter(User.id == user_uuid).first()
    except Exception:
        if settings.TEST_MODE:
            return resolved
        raise
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_tv = int(getattr(user, "token_version", 0))
    token_tv = int(payload.get("tv", 0))
    if token_tv != user_tv:
        raise HTTPException(
            status_code=401,
            detail="Token has been invalidated. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    resolved["sub"] = str(user.id)
    resolved["user_id"] = str(user.id)
    resolved["email"] = user.email
    resolved["username"] = user.username
    resolved["is_admin"] = bool(getattr(user, "is_admin", False))
    # Re-derive now that the row is known — this is the authoritative grant. Derived per
    # request rather than read from a token claim, so an admin grant or revocation takes
    # effect on the next call instead of at the next login, and no session has to be
    # invalidated to change authority.
    resolved["session_scopes"] = derive_session_scopes(is_admin=resolved["is_admin"])
    return resolved


# ── FastAPI dependencies ────────────────────────────────────────────────────

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
    platform_key: str | None = Security(_platform_key_header),
    db: Session = Depends(get_db),
    connection: HTTPConnection = None,  # type: ignore[assignment]  # FastAPI injects it
) -> dict:
    """
    FastAPI dependency for JWT-protected routes.
    Usage: current_user: dict = Depends(get_current_user)
    Returns the decoded token payload (user info).

    Also accepts X-Platform-Key header as an alternative to Bearer JWT.
    """
    # Platform API key path — look up key by hash and return user dict
    if platform_key:
        principal = _resolve_platform_key_as_user(platform_key, db)
        # DEC-161 — a script this request starts is held to the key's scopes.
        from AINDY.auth.caller_limit import record_on_request

        record_on_request(connection, principal)
        return principal

    if settings.TEST_MODE:
        if credentials is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return _resolve_authenticated_jwt_user(
            decode_access_token(credentials.credentials),
            db,
        )
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _resolve_authenticated_jwt_user(
        decode_access_token(credentials.credentials),
        db,
    )


def is_api_key_principal(current_user: dict) -> bool:
    """Is this resolved principal an API key (as opposed to a JWT session)?"""
    return current_user.get("auth_type") == "api_key"


def is_operator_principal(current_user: dict) -> bool:
    """THE one answer to "is this principal an operator" (KEY-SCOPE-ESCALATION-1 item 3).

    * a JWT session is an operator iff its user row is ``is_admin``;
    * an API key is an operator iff it carries the ``platform.admin`` scope.

    Both admin guards below ask this function. They used to each carry their own
    ``auth_type == "api_key"`` branch, which is how "what is an API key" came to have two
    answers on one tree.
    """
    if is_api_key_principal(current_user):
        return "platform.admin" in set(current_user.get("api_key_scopes") or [])
    return bool(current_user.get("is_admin", False))


def _admin_required() -> HTTPException:
    return HTTPException(status_code=403, detail="Admin privileges required for this endpoint.")


def require_platform_admin_access(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """The `/platform` TREE gate — not an operator check for API keys, and named before that
    distinction was drawn (SCOPE-NAMING-1's shape; not renamed: three router-level sites,
    a dozen comments, and tests that match the name as a string).

    * a JWT session must be an operator (`is_operator_principal`);
    * an API key is ADMITTED whatever its scopes — deliberately. Every route on the tree
      then enforces its own scope via `enforce_api_key_scope` (HTTP-SCOPE-GAP-1 /
      KEY-SCOPE-ESCALATION-1 item 2, #465; `POST /platform/syscall` and `GET /syscalls` are
      per-syscall by decision), so a `flow.read` key reaches `/platform/flows` and nothing
      else. This is what makes key scopes mean anything on the tree.

    For "is this principal an operator, whatever it is" use `require_admin_principal`.
    """
    if is_api_key_principal(current_user):
        return current_user
    if not is_operator_principal(current_user):
        raise _admin_required()
    return current_user


def require_admin_principal(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Require an OPERATOR, whatever the auth method: an admin session, or an API key
    carrying `platform.admin`. The one operator check; `is_operator_principal` is its rule.

    Use this on endpoints that are admin-only regardless of auth method, such as session
    invalidation and user management operations.
    """
    if not is_operator_principal(current_user):
        raise _admin_required()
    return current_user


def _jwt_scope_enforcement_enabled() -> bool:
    """HTTP-SCOPE-GAP-1 escape hatch. ON by default — this is a hatch, not an opt-in.

    Default-on is deliberate and rests on an enumeration, not on optimism: only **7 of 147**
    route decorators enforce a scope at all, and the only three scopes any of them require
    (`flow.read`, `flow.execute`, `memory.read`) are in the ordinary session set. So every
    signed-in user still passes every currently-enforcing route. The blast radius is countable
    rather than hoped-for, which is why this does not ship default-off the way a genuinely
    unmeasurable tightening would.

    Resolved per call, never cached at import — the standing rule.
    """
    return os.getenv("AINDY_JWT_SCOPE_ENFORCEMENT", "1").strip().lower() not in {"0", "false", "no"}


def enforce_api_key_scope(scope: str, *alternatives: str):
    """FastAPI dependency factory: enforce a scope for the caller, whoever they are.

    Uses the already-resolved current_user dict so no second DB lookup occurs.

    **HTTP-SCOPE-GAP-1 — JWT sessions are no longer exempt.** This check previously gated
    API-key callers only; its own docstring read *"JWT users carry full trust and are never
    gated by this check"*, which made an interactive browser session **strictly more
    privileged than any API key**. A session now presents `session_scopes`, derived from the
    user row (see `derive_session_scopes`).

    The name is now narrower than the behaviour. It is kept because it appears at many call
    sites and in the app team's own notes, and renaming it would churn a security-relevant
    surface for cosmetics; `SCOPE-NAMING-1` tracks the rename if it is ever worth doing.

    **`alternatives` are ANY-of, not all-of.** Holding *any* listed scope satisfies the check.
    This exists so a route gate can express the same implication the governed dispatch surface
    already encodes — `_DISPATCH_CAPABILITY_SCOPES` authorizes `memory.read` with **either**
    `memory.read` or `memory.write`, so a write-scoped key can read. Without any-of, that same
    key would be allowed to read through `POST /platform/syscall` and refused on
    `GET /memory/nodes/{id}`: two answers to one authority question, from one credential.

    Usage:
        @router.get("/platform/flows")
        def list_flows(
            current_user: dict = Depends(get_current_user),
            _: None = Depends(enforce_api_key_scope(Scopes.FLOW_READ)),
        ): ...

        # any-of: a write grant implies read
        _: None = Depends(enforce_api_key_scope(Scopes.MEMORY_READ, Scopes.MEMORY_WRITE))
    """
    accepted = (scope, *alternatives)

    def _check(current_user: dict = Depends(get_current_user)) -> None:
        from AINDY.auth.api_key_auth import Scopes

        if current_user.get("auth_type") == "api_key":
            scopes = set(current_user.get("api_key_scopes") or [])
            principal = "API key"
        elif _jwt_scope_enforcement_enabled():
            scopes = set(current_user.get("session_scopes") or [])
            principal = "Session"
        else:
            return

        if not scopes.intersection(accepted) and Scopes.PLATFORM_ADMIN not in scopes:
            required = (
                f"'{scope}'"
                if not alternatives
                else "one of " + str(sorted(accepted))
            )
            raise HTTPException(
                status_code=403,
                detail=f"{principal} scope {required} required. Granted: {sorted(scopes) or ['(none)']}",
            )
    _check.__name__ = "enforce_scope_" + "_or_".join(s.replace(".", "_") for s in accepted)
    return _check


def _resolve_platform_key_as_user(
    raw_key: str, db: Session, *, allow_watcher_only: bool = False
) -> dict:
    """Validate a platform API key and return a user dict compatible with get_current_user.

    A key holding only `watcher.signals` is refused here unless the caller opts in, so every
    route and transport that resolves a key is covered without knowing about it (DEC-117).
    """
    import hashlib
    import json as _json
    from sqlalchemy import text as _text
    from AINDY.db.models.api_key import PlatformAPIKey

    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    record = db.query(PlatformAPIKey).filter(PlatformAPIKey.key_hash == key_hash).first()

    if record is None or not record.is_valid():
        raise HTTPException(
            status_code=401,
            detail="Invalid or revoked API key",
        )

    # Read scopes via raw SQL to avoid SQLAlchemy ARRAY type result-processor
    # mishandling SQLite's JSON representation of the column.
    # PostgreSQL returns a list (psycopg2 converts ARRAY automatically).
    # SQLite returns a JSON-encoded string.
    row = db.execute(
        _text("SELECT scopes FROM platform_api_keys WHERE key_hash = :kh"),
        {"kh": key_hash},
    ).fetchone()
    raw_scopes_val = row[0] if row else None
    if isinstance(raw_scopes_val, list):
        scopes = raw_scopes_val
    elif isinstance(raw_scopes_val, str):
        try:
            scopes = _json.loads(raw_scopes_val)
        except Exception:
            scopes = []
    else:
        scopes = []

    if not allow_watcher_only:
        from AINDY.auth.api_key_auth import is_watcher_only

        if is_watcher_only(scopes):
            raise HTTPException(
                status_code=403,
                detail="This key only works on the watcher routes",
            )

    return {
        "sub": str(record.user_id),
        "user_id": str(record.user_id),
        "auth_type": "api_key",
        "api_key_id": str(record.id),
        "api_key_scopes": list(scopes),
    }


def _resolve_activity_key(raw_key: str, db: Session) -> dict:
    """A user's own key on a route that takes the user's activity (DEC-117, DEC-133).

    A watcher-only key is admitted here, so the key must hold `watcher.signals` (or
    `platform.admin`). Any other key is refused, even one `get_current_user` would take: an
    activity route is narrower than a session, not wider.
    """
    from AINDY.auth.api_key_auth import Scopes

    principal = _resolve_platform_key_as_user(raw_key, db, allow_watcher_only=True)
    scopes = set(principal.get("api_key_scopes") or [])
    if not scopes.intersection({Scopes.WATCHER_SIGNALS, Scopes.PLATFORM_ADMIN}):
        raise HTTPException(
            status_code=403,
            detail=f"API key scope '{Scopes.WATCHER_SIGNALS}' required.",
        )
    return principal


def get_activity_caller(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
    platform_key: str | None = Security(_platform_key_header),
    db: Session = Depends(get_db),
) -> dict:
    """FastAPI dependency for a route that ingests the caller's OWN activity (FR-70, DEC-133).

    Takes a signed-in session, or a platform key in `X-Platform-Key` holding `watcher.signals`
    (or `platform.admin`), including the watcher-only key a user mints at `POST /watcher/keys`.
    That key is refused everywhere else (DEC-117); a route opts in by using this dependency, so
    the key's reach grows by exactly the routes that name it. It never takes the shared
    `X-API-Key`: the caller is always a user, and the principal has the same shape as
    `get_current_user`'s (`sub` is the user id).

    Use it in place of `get_current_user`, never beside it, or beside a dependency built on it
    (`enforce_api_key_scope`): that one refuses a watcher-only key and the route would too.
    """
    if platform_key:
        return _resolve_activity_key(platform_key, db)
    return get_current_user(credentials=credentials, platform_key=None, db=db)


def get_optional_user(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
) -> Optional[dict]:
    """
    Optional auth — returns user if token present, None if not.
    Use for endpoints that work with or without auth.
    """
    if credentials is None:
        return None
    try:
        return decode_access_token(credentials.credentials)
    except HTTPException:
        return None


# ── DB-backed user operations ────────────────────────────────────────────────

def register_user(email: str, password: str, username: str | None, db: Session):
    """Create a new user in the database.

    Raises 400 if the password is under ``MIN_PASSWORD_LENGTH``, 409 if the email is
    already registered.

    The length check runs **before** the email lookup: it needs no database round-trip,
    and rejecting on the cheaper check first avoids doing a query for a request that
    cannot succeed either way.
    """
    from AINDY.db.models.user import User

    check_new_password(password)

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    resolved_username = _resolve_username(email=email, username=username, db=db)
    user = User(
        email=email,
        username=resolved_username,
        hashed_password=hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(email: str, password: str, db: Session):
    """Verify credentials and return user. Raises 401 on invalid credentials."""
    from AINDY.db.models.user import User
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")
    if getattr(settings, "AINDY_REQUIRE_VERIFIED_LOGIN", False) and not getattr(
        user, "is_verified", True
    ):
        # Opt-in (FR-6 Phase C). Checked AFTER the password so it cannot be used to
        # discover which addresses exist or are verified without valid credentials.
        raise HTTPException(
            status_code=403,
            detail="Email address not verified. Check your inbox for the verification link.",
        )
    return user


def bump_token_version(user) -> int:
    """Invalidate every outstanding JWT for ``user`` by advancing its token version.

    Wraps at 32767 because ``User.token_version`` is a SMALLINT. Callers commit.
    """
    user.token_version = (int(getattr(user, "token_version", 0)) + 1) % 32767
    return user.token_version


def change_user_password(
    *,
    user_id,
    current_password: str,
    new_password: str,
    db: Session,
):
    """Rotate an authenticated user's own password (FR-6 item 1).

    Verifies the current password, applies the minimum-length policy, writes the new
    hash, and bumps ``token_version`` so every existing session — including the one
    that made this call — is invalidated. Returns the user.

    Raises 404 (no such user), 403 (disabled), 401 (wrong current password),
    400 (too short, or unchanged).
    """
    from AINDY.db.models.user import User

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")
    if not verify_password(current_password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    check_new_password(new_password, subject="New password")
    if verify_password(new_password, user.hashed_password):
        raise HTTPException(
            status_code=400,
            detail="New password must differ from the current password",
        )

    user.hashed_password = hash_password(new_password)
    bump_token_version(user)
    db.commit()
    db.refresh(user)
    return user


def verify_api_key(
    api_key: str = Security(api_key_header),
) -> str:
    """
    FastAPI dependency for API-key-protected routes.
    Usage: key: str = Depends(verify_api_key)
    Used for service-to-service calls (bridge, internal).
    """
    valid_keys = set(
        filter(
            None,
            [
                settings.AINDY_API_KEY,
                getattr(settings, "AINDY_SERVICE_KEY", None),
                "test-api-key-for-pytest-only" if settings.TEST_MODE else None,
            ],
        )
    )
    if settings.TEST_MODE:
        if api_key not in valid_keys:
            raise HTTPException(
                status_code=401,
                detail="Invalid API key",
            )
        return api_key
    if not valid_keys:
        raise HTTPException(
            status_code=503,
            detail="API key authentication not configured — set AINDY_API_KEY in .env",
        )
    if api_key not in valid_keys:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )
    return api_key


def _reload_key_on_sighup(signum, frame) -> None:
    import logging as _log

    logger = _log.getLogger(__name__)
    changed = _key_ring.reload_from_env()
    if changed:
        logger.warning(
            "[auth_service] SECRET_KEY rotated via SIGHUP. "
            "Previous key retained for %d-hour grace period.",
            _key_ring._grace_hours,
        )
    else:
        logger.info("[auth_service] SIGHUP received; SECRET_KEY unchanged.")


def install_sighup_handler() -> bool:
    """Install the SIGHUP key-rotation handler. Returns True when it is installed.

    ★ AUTH-SIGNAL-THREAD-1. This used to run unconditionally at import, and ``signal.signal``
    raises ``ValueError`` off the main thread — so a FIRST import from a worker thread failed
    outright. An embedded consumer whose capability calls run in threads (Claw's seam runs
    ``mint_token`` / ``execute_tool`` via ``asyncio.to_thread``) never loaded this module: the
    KeyRing was never built, token MACs fell back to ``SECRET_KEY`` ("KeyRing unavailable for
    token MAC"), and later imports saw a half-initialised package.

    Now the import always succeeds; the handler is installed only from the main thread. The
    app's api imports this module on the main thread at startup, so nothing changes there. An
    embedder that first imports it in a thread and wants SIGHUP rotation calls this function from
    its own main thread. Idempotent.
    """
    import logging as _log

    if not hasattr(signal, "SIGHUP"):
        return False  # Windows: no SIGHUP, nothing to install
    if threading.current_thread() is not threading.main_thread():
        _log.getLogger(__name__).info(
            "[auth_service] imported off the main thread; SIGHUP key rotation not installed "
            "(call install_sighup_handler() from the main thread to enable it)"
        )
        return False
    try:
        signal.signal(signal.SIGHUP, _reload_key_on_sighup)
    except ValueError:  # e.g. the main thread of a sub-interpreter
        return False
    return True


install_sighup_handler()
