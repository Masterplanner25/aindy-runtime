"""The two dependency sources must agree, because CI installs from the one that is not shipped.

`Runtime Contracts` and `Integration Tests` both do:

```yaml
python -m pip install -r AINDY/requirements.txt
python -m pip install -e .[test] --no-deps --no-build-isolation
```

**`--no-deps` means `pyproject.toml`'s pins are never applied in CI.** The tests run against
`AINDY/requirements.txt`; the wheel a user installs declares `pyproject.toml`. So a divergence
between them is not a tidiness problem — it is CI proving something about a dependency set that
nobody ships.

★ **This was live, and for four months.** `pyproject.toml` moved to `nodus-lang==4.2.0` in #451
(FR-16, the app team's requested nodus upgrade). `AINDY/requirements.txt` still said `4.1.0` — it
had said so since the initial repo extraction and the bump PR missed it. Every green run since,
including the ones that signed off FR-16, exercised **the version being upgraded away from**,
while the published wheel required the new one. Found by
`test_nodus_upgrade_contract.py::test_the_installed_version_matches_the_declared_pin` on its
first CI run.

Exactly one package had drifted, so this is a missed edit rather than systemic rot — which is
precisely the kind of thing a guard is for, because the next bump can miss it the same way.
"""
from __future__ import annotations

import pathlib
import re

import pytest

pytestmark = pytest.mark.runtime_only

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_REQUIREMENTS = _ROOT / "AINDY" / "requirements.txt"
_PYPROJECT = _ROOT / "pyproject.toml"

_REQUIREMENT_RE = re.compile(r"^([A-Za-z0-9_.\-]+)\s*((?:[=<>!~][^;]*)?)")


def _normalise(name: str) -> str:
    """PEP 503 name normalisation — `nodus_lang` and `nodus-lang` are the same package."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _pyproject_pins() -> dict[str, str]:
    text = _PYPROJECT.read_text(encoding="utf-8")
    block = re.search(r"^dependencies\s*=\s*\[(.*?)^\]", text, re.S | re.M)
    assert block, "could not find the [project] dependencies array in pyproject.toml"

    pins: dict[str, str] = {}
    for raw in re.findall(r'"([^"]+)"', block.group(1)):
        # Drop environment markers and extras: `foo[bar]>=1 ; python_version<'3.12'`
        spec = raw.split(";")[0].strip()
        spec = re.sub(r"\[[^\]]*\]", "", spec)
        match = _REQUIREMENT_RE.match(spec)
        if match:
            pins[_normalise(match.group(1))] = match.group(2).replace(" ", "")
    return pins


def _requirements_pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in _REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if not line or line.startswith("-"):
            continue
        spec = re.sub(r"\[[^\]]*\]", "", line.split(";")[0].strip())
        match = _REQUIREMENT_RE.match(spec)
        if match:
            pins[_normalise(match.group(1))] = match.group(2).replace(" ", "")
    return pins


# --------------------------------------------------------------------------------------
# ★ The guard
# --------------------------------------------------------------------------------------


def test_shared_dependencies_pin_the_same_versions():
    """★ Where both files name a package, they must agree.

    Deliberately scoped to the intersection: `requirements.txt` legitimately carries transitive
    and ops-only packages `pyproject.toml` does not declare, and requiring set equality would
    fail for reasons that are not defects. What is never legitimate is the two files asking for
    *different versions of the same thing*, because CI believes one and users get the other.
    """
    declared = _pyproject_pins()
    installed = _requirements_pins()

    conflicts = [
        f"{name}: pyproject={declared[name] or '(unpinned)'} "
        f"requirements={installed[name] or '(unpinned)'}"
        for name in sorted(set(declared) & set(installed))
        if declared[name] != installed[name]
    ]

    assert not conflicts, (
        "these packages are pinned differently in pyproject.toml and AINDY/requirements.txt. "
        "CI installs requirements.txt and then `pip install -e . --no-deps`, so it tests the "
        f"requirements version while users get the pyproject one: {conflicts}"
    )


def test_the_comparison_is_actually_comparing_something():
    """Liveness. An empty intersection would satisfy the test above trivially.

    Both parsers have to survive real formatting — extras, environment markers, comments — and a
    silent parse failure looks exactly like agreement.
    """
    shared = set(_pyproject_pins()) & set(_requirements_pins())

    assert len(shared) >= 10, (
        f"only {len(shared)} packages are declared in both files; one of the parsers has "
        f"probably stopped matching the file format"
    )


def test_nodus_lang_is_pinned_exactly_in_both():
    """The specific pin this guard exists for.

    `nodus-lang` is pinned with `==` deliberately (`NODUS-UPGRADE-1`): an app must not be able to
    adopt a nodus release on its own. That only holds if **both** sources say so — a loose spec
    in `requirements.txt` would let CI drift onto a different nodus without anything failing.
    """
    declared = _pyproject_pins()
    installed = _requirements_pins()

    assert declared.get("nodus-lang", "").startswith("=="), (
        "nodus-lang is no longer pinned exactly in pyproject.toml"
    )
    assert installed.get("nodus-lang", "").startswith("=="), (
        "nodus-lang is no longer pinned exactly in AINDY/requirements.txt — CI would be free to "
        "resolve a different nodus than the one the wheel requires"
    )

# --------------------------------------------------------------------------------------
# ★ The workflow steps that install packages directly
# --------------------------------------------------------------------------------------
#
# Two `runtime-ci.yml` steps (Runtime Contracts' `Install MCP extra`, and Integration Tests'
# install step since FR-66 phase 2) run `pip install "nodus-lang==X" "nodus-mcp>=Y" ...`
# directly, not through the extra. A spec there that differs from `pyproject.toml` is
# re-resolved over what the files above declare, so CI tests a set nobody ships (#468: a
# nodus bump resolved back down by a cap installed at that site). Until 2026-12-07 these
# were checked by hand; the docs said "three sites" while there were four.

_WORKFLOWS = _ROOT / ".github" / "workflows"
# A quoted requirement on a `pip install` line: "name==1.2", "name>=1.0", "name[extra]~=2".
_QUOTED_SPEC_RE = re.compile(r"""["']([A-Za-z0-9][A-Za-z0-9_.\-]*(?:\[[^\]]*\])?\s*[=<>!~][^"']*)["']""")


def _pyproject_declared_specs() -> dict[str, set[str]]:
    """Every spec `pyproject.toml` declares for a package, across dependencies and extras.

    A package can appear twice (starlette is pinned in dependencies and floored in `[mcp]`),
    so a workflow spec matches if it equals any one of them.
    """
    import tomllib

    project = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))["project"]
    groups = [project.get("dependencies", [])] + list(project.get("optional-dependencies", {}).values())
    specs: dict[str, set[str]] = {}
    for group in groups:
        for raw in group:
            spec = re.sub(r"\[[^\]]*\]", "", raw.split(";")[0].strip())
            match = _REQUIREMENT_RE.match(spec)
            if match:
                specs.setdefault(_normalise(match.group(1)), set()).add(match.group(2).replace(" ", ""))
    return specs


def _workflow_install_specs() -> list[tuple[str, int, str, str]]:
    """(file, line, package, spec) for each quoted requirement on a workflow `pip install` line."""
    found: list[tuple[str, int, str, str]] = []
    for path in sorted(_WORKFLOWS.glob("*.y*ml")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if "pip install" not in line or line.lstrip().startswith("#"):
                continue
            for quoted in _QUOTED_SPEC_RE.findall(line):
                if "${" in quoted:
                    continue  # a version supplied at run time (`aindy-runtime==${VERSION}`)
                spec = re.sub(r"\[[^\]]*\]", "", quoted)
                match = _REQUIREMENT_RE.match(spec)
                if match:
                    found.append(
                        (path.name, lineno, _normalise(match.group(1)), match.group(2).replace(" ", ""))
                    )
    return found


def test_workflow_install_steps_pin_what_pyproject_declares():
    """★ A package a workflow installs by name must carry a spec `pyproject.toml` declares.

    Scoped to packages `pyproject.toml` names: a workflow may install tools the project does
    not depend on (pytest plugins, pip-audit), and those are not pins of ours.
    """
    declared = _pyproject_declared_specs()
    mismatches = [
        f"{name}{spec} at {file}:{line} (pyproject.toml declares {sorted(declared[name])})"
        for file, line, name, spec in _workflow_install_specs()
        if name in declared and spec not in declared[name]
    ]
    assert not mismatches, (
        "a workflow installs a package with a different spec than pyproject.toml declares, so "
        "CI re-resolves it over the declared pin and tests a set nobody ships (bump every site "
        f"together, NODUS-UPGRADE-1): {mismatches}"
    )


def test_the_workflow_census_finds_the_nodus_install_sites():
    """Liveness. The census is derived from the workflow files; if the regex stopped matching,
    the test above would pass with nothing compared.

    At least two sites must install each of nodus-lang and nodus-mcp: today they are the two
    `runtime-ci.yml` steps. Fewer means a site was removed (update this floor and the release
    checklist together) or the parser broke.
    """
    sites = _workflow_install_specs()
    for package in ("nodus-lang", "nodus-mcp"):
        found = [(file, line) for file, line, name, _ in sites if name == package]
        assert len(found) >= 2, f"expected >= 2 workflow install sites for {package}, found {found}"


def test_lint_steps_read_the_ruff_pin_instead_of_repeating_it():
    """ruff is not in `pyproject.toml`, so the census above skips it, and both lint jobs sat on a
    literal 0.15.6 while Dependabot moved `requirements.txt` to 0.17.7: no bump was ever linted with.
    """
    assert re.fullmatch(r"==[0-9.]+", _requirements_pins().get("ruff", "")), "ruff must be pinned exactly"
    readers = []
    for path in sorted(_WORKFLOWS.glob("*.y*ml")):
        code = "\n".join(
            line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")
        )
        assert not re.search(r"ruff\s*[=<>~!]=?\s*[0-9]", code), f"{path.name} repeats a ruff version"
        if "ruff check" in code:
            assert "grep -E '^ruff==' AINDY/requirements.txt" in code, f"{path.name} lints without reading the pin"
            readers.append(path.name)
    assert {"runtime-ci.yml", "publish.yml"} <= set(readers), f"lint jobs not found: {readers}"


# --------------------------------------------------------------------------------------
# ★ Is the pin actually installable alongside everything else we install?
# --------------------------------------------------------------------------------------


def test_no_installed_package_forbids_our_declared_pins():
    """★ Turns "installed != pinned" into "X caps it", which is the actionable half.

    A pin can be written, committed and merged while being **impossible to install**, because
    another package in the same environment caps it. pip then quietly resolves *down*, and the
    only symptom is that the installed version does not match the declared one — which says
    nothing about who is responsible.

    This is not hypothetical. Bumping `nodus-lang` to 5.0.0 passed locally and failed CI with
    `installed nodus-lang 4.2.0 != pinned 5.0.0`. The cause was `nodus-mcp 0.1.2`, which requires
    `nodus-lang<5.0.0,>=4.0.0`; CI installs it *after* `requirements.txt`, so pip downgraded
    nodus-lang to satisfy it. `pip install nodus-lang==5.0.0 nodus-mcp` is a flat
    `ResolutionImpossible`.

    Local was green only because the environment had been forced into a state pip would never
    produce — `pip check` flagged it, nothing else did. This asserts the declared pin against
    every installed distribution's stated requirements, so the conflict surfaces at the developer's
    desk and names the package responsible.

    `MCP-SDK-2X-1` is the same family: an ecosystem package capping a dependency and blocking an
    upgrade until it ships a compatible release.
    """
    from importlib.metadata import distributions

    from packaging.requirements import Requirement
    from packaging.version import Version

    declared = _pyproject_pins()
    exact = {
        name: spec[2:]
        for name, spec in declared.items()
        if spec.startswith("==") and "," not in spec
    }
    assert exact, "no exact pins found to check — the parser has probably stopped matching"

    conflicts: list[str] = []
    for dist in distributions():
        dist_name = _normalise(dist.metadata["Name"] or "")
        # Our own distribution is excluded: in an editable dev install its recorded metadata is
        # whatever it was at `pip install -e .` time and goes stale on every pin change, which
        # would make this fail for a reason that is not a conflict. `pyproject.toml` is the
        # authority on our own declaration, and the tests above already compare it.
        if dist_name == "aindy-runtime":
            continue
        for raw in dist.requires or []:
            try:
                requirement = Requirement(raw)
            except Exception:
                continue
            target = _normalise(requirement.name)
            if target not in exact or not requirement.specifier:
                continue
            if requirement.marker is not None and not requirement.marker.evaluate():
                continue  # an extra/platform-conditional requirement that does not apply here
            if not requirement.specifier.contains(Version(exact[target]), prereleases=True):
                conflicts.append(
                    f"{dist_name} requires {target}{requirement.specifier} "
                    f"but we pin =={exact[target]}"
                )

    assert not conflicts, (
        "our declared pins cannot be installed alongside packages already in this environment, "
        "so pip will silently resolve to a different version than the one shipped: "
        f"{sorted(set(conflicts))}"
    )
