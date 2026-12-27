---
title: "Release Staging"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Release Staging

> **Re-verified 2026-12-26** against `.github/workflows/release-staging.yml`, `publish.yml`,
> `AINDY/_version.py` and `runtime_compatibility.py`. This doc was written for the 1.0.0 dry
> run. Releases now go through `publish.yml` and
> [`RELEASE_CHECKLIST.md`](./RELEASE_CHECKLIST.md); staging is an optional manual dry run that
> was last run on 2026-05-27. The 1.x version and range below are replaced with how they are
> derived, the steps now match how a release is actually done, and the workflow description
> now includes the platform UI build.

This document stages the `aindy-runtime` release flow without publishing a real
external release.

## How A Real Release Ships (*added 2026-12-26*)

[`RELEASE_CHECKLIST.md`](./RELEASE_CHECKLIST.md) is the release procedure. A `v*` tag runs
`publish.yml`:

1. validate that the tag matches `AINDY/_version.py`
2. lint and build the platform UI
3. build the sdist and wheel, then smoke-test the installed wheel
4. publish to TestPyPI
5. publish to PyPI, which waits for approval on the `production` environment
6. boot the published wheel against real Postgres (the `smoke-postgres.yml` Boot Smoke)
7. create the GitHub release

The tag also starts `sandbox-escape-linux.yml`, but publishing does not wait for it
(SANDBOX-GATE-ORDER-1). The release PR bumps `_version.py`, the `Dockerfile` pin and the
changelog together, before the tag. After it publishes, write
`docs/upgrades/APP_HANDOFF_v<version>.md`.

The staging workflow below covers the build and metadata part of that flow and publishes
nothing. Use it to check a release candidate's artifacts without cutting a tag.

## Version Source

The runtime package version comes from:

- `AINDY/_version.py`

`pyproject.toml` reads that value dynamically through setuptools. `/api/version`
and the runtime compatibility metadata also derive from the same version source.

Current version: read `AINDY/_version.py`. *Corrected 2026-12-26:* this doc used to say
`1.0.0`. Release-state facts are not copied into docs because they go stale.

## Staged Release Contract

Before publishing a new runtime release:

1. bump `AINDY/_version.py` and fold `changelog.d/` with `scripts/assemble_changelog.py`
2. confirm `/api/version` compatibility metadata reflects the new MAJOR series
3. run the runtime contract suite
4. build wheel and sdist artifacts
5. run `twine check` on the built artifacts
6. *Corrected 2026-12-26:* the apps repo does not confirm support before a release. It pins a
   range (`>=MAJOR.0,<MAJOR+1.0`), and a minor or patch release stays inside that range. The
   runtime publishes first; then the app adopts from the `APP_HANDOFF_v<version>.md` handoff.
   Only a MAJOR bump moves outside the app's range, and that needs coordinating first
   (see [`CROSS_REPO_COMPATIBILITY.md`](./CROSS_REPO_COMPATIBILITY.md)).

## GitHub Workflow

`.github/workflows/release-staging.yml` is the staged release workflow.

It runs only when started manually (`workflow_dispatch`) and does not publish to PyPI.
It only:

- builds the platform UI (`npm ci && npm run build`) and checks that
  `AINDY/platform/dist/index.html` and `assets/` exist, because the wheel ships the SPA
  (*added 2026-12-26*)
- installs the `release` tooling extra (`build`, `twine`)
- verifies runtime version and compatibility metadata
- builds the wheel and sdist
- runs `twine check`
- uploads the artifacts to the workflow run

## Local Staging Commands

*Checked 2026-12-26:* all six test files exist, and the command below passed (28 tests). The
`tests/api/` file declares `pytestmark = pytest.mark.runtime_only` itself, because only
`tests/unit/` is marked automatically. `python -m build` needs `platform/dist` built first
(`cd platform && npm ci && npm run build`); without it the wheel ships no SPA.

```bash
python -m pip install -e .[release] --no-deps --no-build-isolation
python -m pytest \
  tests/unit/test_runtime_only_test_fixtures.py \
  tests/unit/test_platform_only_startup.py \
  tests/unit/test_runtime_packaging.py \
  tests/unit/test_runtime_boundary.py \
  tests/unit/test_runtime_compatibility_metadata.py \
  tests/api/test_version_api.py \
  -m runtime_only -q
python -m build
python -m twine check dist/*
```

## Compatibility Policy

The runtime publishes the recommended apps dependency range through
`/api/version`:

- `compatibility.runtime_package.name`
- `compatibility.runtime_package.version`
- `compatibility.apps_repo_contract.recommended_runtime_requirement`

The recommended requirement is derived from the major version
(`_major_series(RUNTIME_PACKAGE_VERSION)`): it is `>=MAJOR.0,<MAJOR+1.0`, so `>=2.0,<3.0` for
every 2.x release. *Corrected 2026-12-26:* this used to read `>=1.0,<2.0` for 1.0.0.

Both the staging workflow and Runtime Contracts' version smoke assert the literal `>=2.0,<3.0`.
A 3.0 release must update both assertions.

This flow is staged and internally coherent, but it is not a real published
release by itself.
