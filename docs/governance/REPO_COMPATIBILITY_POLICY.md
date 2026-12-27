---
title: "Repo Compatibility Policy"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Repo Compatibility Policy


> **Re-verified 2026-12-26** against `platform_layer/runtime_compatibility.py` and the actual
> declarations in the sibling repos. The plugin-load check (DEBT-COMPAT-1) is described
> accurately. The corrections, marked inline:
> - **Example range:** the recommended range was the 1.x example.
> - **Consumers:** the consumer list omitted the two runtime consumers that run in production.
> - **`/api/version`:** "nothing downstream fetches `/api/version`" was too strong.
> - **Release step:** the staged-release step claimed a downstream confirmation that does not
>   happen.
> - **Current Declarations:** a table of what each consumer actually declares is added.

This document defines the high-level compatibility policy across the current
repo split:

- `aindy-runtime`
- `aindy-sdk`
- `aindy-ui-kit`
- *added 2026-12-26:* the runtime's consumers that run it in production: `aindy-apps-monolith`
  (the app), which installs it as its server, and Claw, which installs it as a library

## Policy

Compatibility is expressed through two layers:

- normal Python package dependency constraints on `aindy-runtime`
- the runtime HTTP/API contract version exposed through `GET /api/version`

The runtime does not attempt active negotiation with downstream repos.
Downstream consumers declare which runtime versions they support through package
constraints and by consuming only documented stable runtime contracts.

## Required Downstream Declaration

Downstream Python repos such as `aindy-sdk` should declare `aindy-runtime`
using a PEP 440 range with an explicit upper bound before the next MAJOR
release.

Recommended pattern:

```toml
dependencies = [
  "aindy-runtime>=2.0,<3.0",
]
```

*Corrected 2026-12-26:* this showed `>=1.0,<2.0`, the 1.x example. The runtime advertises the
range for its current major as `compatibility.apps_repo_contract.recommended_runtime_requirement`
(`>=MAJOR.0,<MAJOR+1.0`). Raise the lower bound to the first release whose features you use.

Rules:

- use an explicit upper bound at the next runtime MAJOR version
- widening the supported range is a downstream release decision
- do not depend on unbounded `>=` requirements for runtime

### Current Declarations (*added 2026-12-26*)

| Consumer | Declares | Within policy |
|---|---|---|
| `aindy-apps-monolith` | `aindy-runtime[mcp,security]>=2.46.0,<3.0`, plus `constraints.txt` pin `==2.46.0` | yes |
| Claw | `aindy-runtime>=2.46.0,<3.0` | yes |
| `aindy-sdk` 1.2.1 | nothing (`dependencies = []`; a stdlib-only HTTP client). `aindy-runtime>=2.22.0` appears only in its **`test` extra** | n/a |
| `aindy-ui-kit` | none (npm package; it is coupled by HTTP routes, not a Python dependency) | n/a |

*Corrected 2026-12-26 (same day):* an earlier version of this table called the SDK's
`>=2.22.0` a policy violation. It is not. Like the ui-kit, the SDK is coupled to the runtime by
HTTP, not by a Python dependency, and states its minimum runtime in its README (for example "the
watcher key needs runtime 2.31.4 or later"). The test extra is unbounded **on purpose**: the SDK's
`tests/test_wire_contract.py` installs the latest runtime and validates every payload against
its schemas, so a 3.0 runtime shows up first as a red SDK contract test.

## Runtime Compatibility Boundary

The runtime publishes compatibility metadata through `GET /api/version`:

- runtime package identity and version
- runtime/API contract version information
- compatibility metadata intended for downstream consumers

Older `apps_repo_contract.*` naming in the metadata should be treated as a
legacy shape until the compatibility payload is fully realigned to the current
repo split.

This metadata is descriptive, not a handshake protocol. It tells operators and
tooling what compatibility shape downstream repos should declare and consume.

## Runtime-side check at plugin load (DEBT-COMPAT-1, DEC-080)

No downstream *package* checks `/api/version` at runtime, so the runtime checks the declaration
itself. *(Corrected 2026-12-26: "nothing downstream fetches `/api/version`" was too strong. The
app's deploy and inventory scripts read it, for `runtime.boot_mode` and as a smoke call. The SDK
never calls it, and the platform SPA does not read it (UI-BOOT-MODE-UNWIRED-1).)* When
`load_plugins` loads a manifest's plugin modules, it finds the installed distribution that owns
each module's top-level package and compares that distribution's declared `aindy-runtime`
requirement with the running version. It logs a WARNING for:

- `unsatisfied`: the running runtime is outside the declared range;
- `undeclared`: the distribution declares no `aindy-runtime` dependency at all (a requirement
  that applies only under an extra does not count);
- `satisfied` with no upper bound: the next MAJOR would install without complaint.

A module no installed distribution owns is `not_installed` (INFO). The runtime's own modules are
skipped. **It warns and never refuses**, and it never raises. Every warning prints the runtime's
`AINDY.__path__` beside the version, because version readings are cwd-sensitive. The results are
served as `compatibility.consumers` on `GET /api/version`.

The check reads the metadata pip wrote at the last install, not `pyproject.toml`. A range raised
in source without a reinstall is not seen until the next `pip install`.

Each record names the metadata directory it read (`metadata_path`) and any other copies of the same
distribution's metadata on `sys.path` (`shadowed_metadata`). More than one copy logs a WARNING
whatever the status, because Python reads the first copy it finds. The case that prompted this was
a stale `*.egg-info` left in a repo root by an old setuptools install. It shadowed the correct
installed `dist-info` whenever Python ran from that directory, and the check reported its outdated
`>=2.9.0` as if it were the installed range.

## Version Meaning

- runtime package version:
  the installable `aindy-runtime` package version from packaging metadata
- API version:
  the runtime HTTP/API contract version exposed at `/api/version`

Compatibility expectations:

- runtime package MAJOR changes may break downstream dependency contracts
- API MAJOR changes may break SDK/UI HTTP assumptions
- MINOR and PATCH changes are expected to remain compatible within the same
  MAJOR series unless explicitly documented otherwise

## Compatibility Layers

This repo policy should be interpreted together with the layered model in
`CROSS_REPO_COMPATIBILITY.md`:

- package compatibility
- API compatibility
- behavioral/status compatibility
- stable-vs-incidental downstream dependence

This file does not replace that model. It gives the high-level policy shape.

## Operational Guidance

When the runtime repo releases a new version:

1. downstream repos update their `aindy-runtime` dependency within the
   supported range where needed
2. downstream repos verify stable runtime contract compatibility against that
   runtime version
3. if a downstream repo needs newly introduced runtime features, it widens or
   bumps its lower bound deliberately

During staged release preparation before publication:

1. the runtime repo builds artifacts and runs `twine check`
2. the runtime repo verifies `/api/version` compatibility metadata for the new version
3. *Corrected 2026-12-26:* there is no downstream confirmation before publishing. A MINOR or
   PATCH release falls inside every bounded range, so it publishes, and then each consumer
   adopts it from `docs/upgrades/APP_HANDOFF_v<version>.md`. Only a MAJOR bump needs
   coordinating first (see `RELEASE_STAGING.md`).

When the runtime crosses a MAJOR version boundary:

- the runtime must document the breaking change
- downstream repos must update dependency ranges explicitly
- compatibility should be treated as opt-in, not assumed

## Reading Rule

If this file and `CROSS_REPO_COMPATIBILITY.md` differ in claim strength or
detail, prefer `CROSS_REPO_COMPATIBILITY.md`.
