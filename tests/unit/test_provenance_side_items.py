"""SIGNING-TRUST-SOURCE-1's two side items.

1. `summarize_extension_provenance` counted every non-verified class as "derived", so `/health`
   showed `legacy-restore-unverified` and `declared-no-local-bytes`, which are unchecked, as
   runtime-derived. They are now `unverified_count`, and `by_verification` lists every class.
2. `derive_python_extension_provenance` accepted an external third-party extension's declared
   integrity with no local bytes to check it against (`declared-no-local-bytes`). It now refuses.
   First-party extensions keep the informational class. No current registration path reaches the
   refused case (manifest bootstrap refuses external owners; external plugin nodes go through the
   artifact path); this closes it in the function itself.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.runtime_only

_DECLARED = {
    "extension_id": "vendor.ext",
    "version": "1.0.0",
    "source_type": "external-source",
    "source_ref": "vendor.ext",
    "integrity": {"algorithm": "sha256", "value": "a" * 64},
}


def _entries(*classes: str) -> list[dict]:
    return [{"owner_class": "first-party-app", "surface": "dynamic-plugin-node", "verification": v} for v in classes]


def test_unchecked_classes_are_not_counted_as_derived():
    from AINDY.platform_layer.extension_provenance import summarize_extension_provenance

    summary = summarize_extension_provenance(_entries(
        "declared-and-verified", "runtime-derived", "runtime-derived",
        "legacy-restore-unverified", "declared-no-local-bytes", "",
    ))
    assert summary["verified_count"] == 1
    assert summary["derived_count"] == 2
    assert summary["unverified_count"] == 2
    assert summary["missing_count"] == 1
    assert summary["by_verification"] == {
        "declared-and-verified": 1, "runtime-derived": 2,
        "legacy-restore-unverified": 1, "declared-no-local-bytes": 1,
    }


def test_an_external_extension_with_no_local_bytes_is_refused():
    from AINDY.platform_layer.extension_provenance import derive_python_extension_provenance

    with pytest.raises(ValueError, match="no local source bytes"):
        derive_python_extension_provenance(
            owner_class="external-third-party", surface="dynamic-plugin-node",
            extension_name="vendor.ext", module_name="vendor_ext", source_path=None, declared=_DECLARED,
        )


def test_control_a_first_party_extension_with_no_local_bytes_keeps_the_informational_class():
    from AINDY.platform_layer.extension_provenance import derive_python_extension_provenance

    result = derive_python_extension_provenance(
        owner_class="first-party-app", surface="dynamic-plugin-node",
        extension_name="app.ext", module_name="app_ext", source_path=None,
        declared={**_DECLARED, "source_type": "first-party-source"},
    )
    assert result["verification"] == "declared-no-local-bytes"


def test_control_an_external_extension_with_bytes_is_still_verified(tmp_path):
    import hashlib

    from AINDY.platform_layer.extension_provenance import derive_python_extension_provenance

    src = tmp_path / "vendor_ext.py"
    src.write_text("x = 1\n", encoding="utf-8")
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    result = derive_python_extension_provenance(
        owner_class="external-third-party", surface="dynamic-plugin-node",
        extension_name="vendor.ext", module_name="vendor_ext", source_path=str(src),
        declared={**_DECLARED, "integrity": {"algorithm": "sha256", "value": digest}},
    )
    assert result["verification"] == "declared-and-verified"
