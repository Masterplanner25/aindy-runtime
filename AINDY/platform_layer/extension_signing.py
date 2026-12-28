"""
platform_layer/extension_signing.py - Signed plugin bundles + SBOM (AGENT-HARDEN-10).

Replaces the hardcoded ``signing: unsupported`` posture with a real cryptographic
signature: a bundle's content **digest** (SHA-256) is signed with an **Ed25519**
private key; the host verifies the detached signature against a **trust registry**
of public keys before load. Also emits a CycloneDX-lite **SBOM** for a bundle.

Enforcement policy: in a production deployment profile the host **refuses** an
unsigned or untrusted bundle; in dev/single-instance an unsigned bundle is allowed
but reported ``verified: False``. Fail-closed on any verification error.

Signing uses ``cryptography`` (already an install dependency). ``signing_available()``
reports availability; verification fails closed if the primitive is missing.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
import re
import threading
from typing import Any, Optional

logger = logging.getLogger(__name__)

SIGNING_ALGORITHM = "ed25519"

#: SIGNING-TRUST-SOURCE-1 — the operator's trust source: base64 raw Ed25519 public keys (32 bytes),
#: separated by commas or whitespace. Read per call, never cached at import.
TRUSTED_KEYS_ENV = "AINDY_TRUSTED_SIGNING_KEYS"


def _ed25519():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )

    return Ed25519PrivateKey, Ed25519PublicKey, serialization


def signing_available() -> bool:
    try:
        _ed25519()
        return True
    except Exception:
        return False


def generate_keypair() -> tuple[str, str]:
    """Return (private_key_b64, public_key_b64) — raw Ed25519 keys, base64-encoded."""
    Priv, _Pub, ser = _ed25519()
    priv = Priv.generate()
    priv_raw = priv.private_bytes(
        ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption()
    )
    pub_raw = priv.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    return base64.b64encode(priv_raw).decode(), base64.b64encode(pub_raw).decode()


def key_fingerprint(public_key_b64: str) -> str:
    """Stable key id: ``sha256:<hex>`` over the raw public key."""
    return "sha256:" + hashlib.sha256(base64.b64decode(public_key_b64)).hexdigest()


def sign_digest(private_key_b64: str, digest_hex: str) -> str:
    Priv, _Pub, _ser = _ed25519()
    priv = Priv.from_private_bytes(base64.b64decode(private_key_b64))
    return base64.b64encode(priv.sign(str(digest_hex).encode("utf-8"))).decode()


def verify_digest(public_key_b64: str, digest_hex: str, signature_b64: str) -> bool:
    """Constant-time-ish Ed25519 verify. Any error → False (fail-closed)."""
    try:
        _Priv, Pub, _ser = _ed25519()
        pub = Pub.from_public_bytes(base64.b64decode(public_key_b64))
        pub.verify(base64.b64decode(signature_b64), str(digest_hex).encode("utf-8"))
        return True
    except Exception:
        return False


# ── Trust registry: fingerprint → public key ──────────────────────────────────
_TRUSTED: dict[str, str] = {}
_TRUST_LOCK = threading.Lock()


def register_trusted_key(public_key_b64: str) -> str:
    fp = key_fingerprint(public_key_b64)
    with _TRUST_LOCK:
        _TRUSTED[fp] = public_key_b64
    return fp


_ENV_KEYS_CACHE: tuple[str, dict[str, str], list[str]] | None = None


def _parse_env_trusted_keys(raw: str) -> tuple[dict[str, str], list[str]]:
    """Parse ``AINDY_TRUSTED_SIGNING_KEYS``. Returns ({fingerprint: key}, [rejected entries]).

    A malformed entry is rejected, never trusted: it is reported, and no signature can verify
    against it, so an enforced load stays refused (fail closed).
    """
    keys: dict[str, str] = {}
    rejected: list[str] = []
    for entry in (token for token in re.split(r"[\s,]+", raw or "") if token):
        try:
            raw_key = base64.b64decode(entry, validate=True)
            if len(raw_key) != 32:
                raise ValueError(f"{len(raw_key)} bytes, expected 32")
            _Priv, Pub, _ser = _ed25519()
            Pub.from_public_bytes(raw_key)
        except Exception as exc:  # noqa: BLE001 — any bad key is rejected, never trusted
            rejected.append(f"{entry[:12]}…: {exc}")
            continue
        keys[key_fingerprint(entry)] = entry
    return keys, rejected


def env_trusted_keys() -> tuple[dict[str, str], list[str]]:
    """The operator's configured trusted keys, re-read whenever the variable changes."""
    global _ENV_KEYS_CACHE
    raw = os.environ.get(TRUSTED_KEYS_ENV, "")
    cached = _ENV_KEYS_CACHE
    if cached is not None and cached[0] == raw:
        return cached[1], cached[2]
    keys, rejected = _parse_env_trusted_keys(raw)
    _ENV_KEYS_CACHE = (raw, keys, rejected)
    return keys, rejected


def describe_trust_source() -> dict[str, Any]:
    """For startup logging and /health: which keys are trusted, by fingerprint only."""
    env_keys, rejected = env_trusted_keys()
    with _TRUST_LOCK:
        registered = sorted(_TRUSTED)
    return {
        "env_var": TRUSTED_KEYS_ENV,
        "configured_fingerprints": sorted(env_keys),
        "registered_fingerprints": registered,
        "rejected_entries": len(rejected),
    }


def is_trusted(fingerprint: str) -> bool:
    return trusted_public_key(fingerprint) is not None


def trusted_public_key(fingerprint: str) -> Optional[str]:
    """A trusted key: registered in-process, or configured in ``AINDY_TRUSTED_SIGNING_KEYS``."""
    with _TRUST_LOCK:
        registered = _TRUSTED.get(fingerprint)
    if registered is not None:
        return registered
    return env_trusted_keys()[0].get(fingerprint)


def clear_trusted_keys() -> None:
    """Test helper."""
    with _TRUST_LOCK:
        _TRUSTED.clear()


def verify_bundle_signature(
    *, digest_hex: str, signature: Optional[str], key_id: Optional[str]
) -> dict[str, Any]:
    """Verify a bundle's detached signature against a trusted key. Fail-closed.

    Returns ``{"ok": True, "key_id"}`` or ``{"ok": False, "error"}``.
    """
    if not signature or not key_id:
        return {"ok": False, "error": "bundle is unsigned"}
    pub = trusted_public_key(key_id)
    if pub is None:
        return {"ok": False, "error": f"signing key {key_id!r} is not in the trust registry"}
    if not verify_digest(pub, digest_hex, signature):
        return {"ok": False, "error": "signature verification failed"}
    return {"ok": True, "key_id": key_id}


def signature_required(profile: str) -> bool:
    """A trusted signature is mandatory (when enforcement is on) on the production-safe profiles.

    Derived from the deployment contract: `distributed-api`, `distributed-worker` and
    `hostile-third-party`. The list here used to be hand-written and named profiles that do not
    exist, while omitting `distributed-worker` and `hostile-third-party`.
    """
    from AINDY.platform_layer.deployment_contract import production_safe_plugin_sandbox_required

    return production_safe_plugin_sandbox_required(str(profile or "").strip().lower())


def require_signed_plugins() -> bool:
    """Operator opt-in: enforce signature verification on plugin load.

    Default OFF so existing unsigned first-party/dev plugins keep loading; set
    ``AINDY_REQUIRE_SIGNED_PLUGINS=1`` to make production profiles **refuse** an
    unsigned/untrusted bundle. Signature *verification* of a declared signature
    always runs regardless — this flag only gates the hard refusal.
    """
    import os

    return os.environ.get("AINDY_REQUIRE_SIGNED_PLUGINS", "").strip().lower() in {
        "1", "true", "yes", "on",
    }


def enforce_bundle_signature(
    *,
    profile: str,
    digest_hex: str,
    signature: Optional[str] = None,
    key_id: Optional[str] = None,
) -> dict[str, Any]:
    """Gate a bundle by profile: production requires a valid, trusted signature.

    Returns ``{"allowed", "verified", ...}``. In a production profile an
    unsigned/untrusted/invalid bundle is refused (``allowed=False``); in
    dev/single-instance it is allowed but ``verified=False``.
    """
    result = verify_bundle_signature(digest_hex=digest_hex, signature=signature, key_id=key_id)
    if result["ok"]:
        return {"allowed": True, "verified": True, "key_id": key_id}
    if signature_required(profile):
        return {
            "allowed": False,
            "verified": False,
            "error": result["error"],
            "profile": profile,
        }
    return {"allowed": True, "verified": False, "reason": result["error"]}


def generate_sbom(
    *,
    name: str,
    version: str,
    components: list[dict[str, Any]],
    timestamp: Optional[str] = None,
) -> dict[str, Any]:
    """Emit a CycloneDX-lite SBOM for a bundle.

    ``components`` items: ``{name, version?, digest?, type?}`` — ``digest`` is a
    SHA-256 hex recorded as a component hash.
    """
    comps: list[dict[str, Any]] = []
    for component in components or []:
        comp: dict[str, Any] = {
            "type": component.get("type", "library"),
            "name": component.get("name"),
        }
        if component.get("version"):
            comp["version"] = component["version"]
        if component.get("digest"):
            comp["hashes"] = [{"alg": "SHA-256", "content": component["digest"]}]
        comps.append(comp)
    metadata: dict[str, Any] = {
        "component": {"type": "application", "name": name, "version": version},
    }
    if timestamp:
        metadata["timestamp"] = timestamp
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": metadata,
        "components": comps,
    }
