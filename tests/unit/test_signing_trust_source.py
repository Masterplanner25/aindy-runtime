"""SIGNING-TRUST-SOURCE-1: plugin signing an operator can actually switch on.

Before: the trust registry was filled only by `register_trusted_key()`, which only tests call, so
no declared signature could verify. Signature enforcement read a deployment profile that the
artifact loader never passed, and its list of signature-required profiles named profiles that do
not exist.

Now:
- `AINDY_TRUSTED_SIGNING_KEYS` is the operator's trust source (base64 Ed25519 public keys).
- Provenance uses the active deployment profile when a caller passes none.
- The signature-required profiles are the deployment contract's production-safe ones.

The loader tests go through `register_external_node`, the real registration path, with only those
settings.
"""
from __future__ import annotations

import pytest

from tests.helpers_plugin_artifacts import build_plugin_artifact

pytestmark = pytest.mark.runtime_only


@pytest.fixture(autouse=True)
def _isolated_trust(monkeypatch):
    from AINDY.platform_layer import extension_signing

    extension_signing.clear_trusted_keys()
    monkeypatch.delenv("AINDY_TRUSTED_SIGNING_KEYS", raising=False)
    monkeypatch.delenv("AINDY_REQUIRE_SIGNED_PLUGINS", raising=False)
    monkeypatch.delenv("AINDY_DEPLOYMENT_PROFILE", raising=False)
    yield
    extension_signing.clear_trusted_keys()


# ── the trust source ─────────────────────────────────────────────────────────────────────────


def test_a_configured_key_is_trusted_by_fingerprint(monkeypatch):
    from AINDY.platform_layer.extension_signing import generate_keypair, is_trusted, key_fingerprint

    _priv, pub = generate_keypair()
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", pub)
    assert is_trusted(key_fingerprint(pub))


def test_several_keys_comma_or_space_separated(monkeypatch):
    from AINDY.platform_layer.extension_signing import describe_trust_source, generate_keypair, key_fingerprint

    pubs = [generate_keypair()[1] for _ in range(3)]
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", f"{pubs[0]}, {pubs[1]}\n{pubs[2]}")
    trust = describe_trust_source()
    assert trust["configured_fingerprints"] == sorted(key_fingerprint(p) for p in pubs)
    assert trust["rejected_entries"] == 0


def test_a_malformed_entry_is_rejected_never_trusted(monkeypatch):
    import base64

    from AINDY.platform_layer.extension_signing import describe_trust_source, generate_keypair, key_fingerprint

    good = generate_keypair()[1]
    short = base64.b64encode(b"x" * 16).decode()
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", f"not-base64!!, {short}, {good}")
    trust = describe_trust_source()
    assert trust["rejected_entries"] == 2
    assert trust["configured_fingerprints"] == [key_fingerprint(good)]


def test_the_variable_is_reread_when_it_changes(monkeypatch):
    from AINDY.platform_layer.extension_signing import generate_keypair, is_trusted, key_fingerprint

    pub = generate_keypair()[1]
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", pub)
    assert is_trusted(key_fingerprint(pub))
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", "")
    assert not is_trusted(key_fingerprint(pub))


def test_the_signature_required_profiles_are_the_real_production_safe_ones():
    from AINDY.platform_layer.extension_signing import signature_required

    for profile in ("distributed-api", "distributed-worker", "hostile-third-party"):
        assert signature_required(profile), profile
    for profile in ("single-instance", "", "strong-sandbox", "production", "distributed-api-worker"):
        assert not signature_required(profile), profile  # the last three never existed


# ── the real loader ──────────────────────────────────────────────────────────────────────────


@pytest.fixture
def clean_dynamic_runtime_state():
    from AINDY.platform_layer import event_service, node_registry
    from AINDY.platform_layer.plugin_host import reset_plugin_hosts
    from AINDY.runtime import flow_registry
    from AINDY.runtime.flow_engine import FLOW_REGISTRY, NODE_REGISTRY

    saved = (dict(NODE_REGISTRY), dict(FLOW_REGISTRY), dict(node_registry._DYNAMIC_NODE_META),
             dict(flow_registry._DYNAMIC_META), dict(event_service._SUBSCRIPTIONS))
    try:
        reset_plugin_hosts()
        node_registry._DYNAMIC_NODE_META.clear()
        yield
    finally:
        reset_plugin_hosts()
        for target, original in zip(
            (NODE_REGISTRY, FLOW_REGISTRY, node_registry._DYNAMIC_NODE_META,
             flow_registry._DYNAMIC_META, event_service._SUBSCRIPTIONS),
            saved,
        ):
            target.clear()
            target.update(original)


def _artifact(tmp_path, *, sign_with: str | None = None, key_id: str | None = None):
    from AINDY.platform_layer.extension_signing import sign_digest

    artifact = build_plugin_artifact(
        tmp_path,
        module_name="signed_node",
        extension_id="vendor.signed-node",
        source="""
def handler(state, context):
    return {"status": "SUCCESS"}
""",
    )
    provenance = dict(artifact["provenance"])
    if sign_with is not None:
        provenance["signature"] = {
            "algorithm": "ed25519",
            "value": sign_digest(sign_with, artifact["integrity"]),
            "key_id": key_id,
        }
    return artifact, provenance


def _register(artifact, provenance, name="signed-plugin"):
    from AINDY.platform_layer.node_registry import register_external_node

    return register_external_node(
        name, "plugin", artifact["handler"],
        artifact_path=str(artifact["artifact_root"]), provenance=provenance,
    )


def test_a_signed_artifact_verifies_with_only_the_env_trust_source(tmp_path, monkeypatch, clean_dynamic_runtime_state):
    from AINDY.platform_layer.extension_signing import generate_keypair, key_fingerprint

    priv, pub = generate_keypair()
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", pub)
    artifact, provenance = _artifact(tmp_path, sign_with=priv, key_id=key_fingerprint(pub))

    meta = _register(artifact, provenance)
    signing = meta["provenance"]["signing"]
    assert (signing["status"], signing["verified"], signing["key_id"]) == ("verified", True, key_fingerprint(pub))


def test_enforced_on_a_production_safe_profile_an_unsigned_artifact_is_refused(tmp_path, monkeypatch, clean_dynamic_runtime_state):
    monkeypatch.setenv("AINDY_REQUIRE_SIGNED_PLUGINS", "1")
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "hostile-third-party")
    artifact, provenance = _artifact(tmp_path)

    with pytest.raises(ValueError, match="must be signed"):
        _register(artifact, provenance)


def test_enforced_a_signature_by_an_untrusted_key_is_refused(tmp_path, monkeypatch, clean_dynamic_runtime_state):
    from AINDY.platform_layer.extension_signing import generate_keypair, key_fingerprint

    priv, pub = generate_keypair()
    trusted_other = generate_keypair()[1]
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", trusted_other)
    monkeypatch.setenv("AINDY_REQUIRE_SIGNED_PLUGINS", "1")
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "distributed-api")
    artifact, provenance = _artifact(tmp_path, sign_with=priv, key_id=key_fingerprint(pub))

    with pytest.raises(ValueError, match="not in the trust registry"):
        _register(artifact, provenance)


def test_enforced_a_trusted_signature_is_admitted(tmp_path, monkeypatch, clean_dynamic_runtime_state):
    from AINDY.platform_layer.extension_signing import generate_keypair, key_fingerprint

    priv, pub = generate_keypair()
    monkeypatch.setenv("AINDY_TRUSTED_SIGNING_KEYS", pub)
    monkeypatch.setenv("AINDY_REQUIRE_SIGNED_PLUGINS", "1")
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "hostile-third-party")
    artifact, provenance = _artifact(tmp_path, sign_with=priv, key_id=key_fingerprint(pub))

    meta = _register(artifact, provenance)
    assert meta["provenance"]["signing"]["verified"] is True


def test_control_unenforced_an_unsigned_artifact_still_loads_and_is_recorded_unsigned(tmp_path, monkeypatch, clean_dynamic_runtime_state):
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "hostile-third-party")
    artifact, provenance = _artifact(tmp_path)

    meta = _register(artifact, provenance)
    assert meta["provenance"]["signing"]["status"] == "unsigned"


def test_control_enforced_on_single_instance_an_unsigned_artifact_loads(tmp_path, monkeypatch, clean_dynamic_runtime_state):
    monkeypatch.setenv("AINDY_REQUIRE_SIGNED_PLUGINS", "1")
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "single-instance")
    artifact, provenance = _artifact(tmp_path)

    meta = _register(artifact, provenance)
    assert meta["provenance"]["signing"]["verified"] is False
