"""
ExecutionEnvironmentSpec — the *requesting* half of the isolation contract (EXEC-ENV-BIND-1).

Design: ``docs/design/EXECUTION_ENVIRONMENT_SPEC_DESIGN.md``. Read it before changing anything
here; the shape was settled deliberately and the reasoning does not survive in the code.

What this is
------------
The runtime owns a provider abstraction (``SandboxRunner``, three implementations, a certification
ladder) and — until this module — no vocabulary in which an execution unit could *request*
anything from it. ``ExecutionUnit`` stores ``wall_time_ms`` / ``memory_bytes`` / ``syscall_count``,
but those are **measured actuals**. Nothing said what the execution was supposed to be allowed to
do, so *"was this the containment you asked for?"* had no answer for any individual run.

This module is the request record. It does **not** confine anything.

Phase 1 scope — declare, refuse, record
---------------------------------------
============  ==========================================================================
Declare       a caller supplies a spec
Refuse        the unit does not run if the host cannot meet ``min_assurance``
Record        required vs applied vs evidence class, on the ExecutionUnit row
Apply         **NOT HERE.** Each seam applies its own (tool transform, nodus kwargs,
              runner selection). Phase 1 changes no execution path.
============  ==========================================================================

**Do not read a phase-1 row as evidence that an environment was enforced.**
``env_evidence_class`` is what says whether it was.

Three orthogonal axes, not a trust level
----------------------------------------
Adopted from the Linux composition model — namespaces (visibility) + cgroups (resources) +
seccomp/creds (authority) are independent, which is why a caller can express a combination nobody
shipped a preset for. A flat bag of booleans has 2^N states, most meaningless, and cannot say
*"may see a lot, may do very little."* **The decades-tested part is the orthogonality, not the
axis names.**

★ The clamp is the load-bearing safety property
-----------------------------------------------
A caller-supplied spec is attacker-influenced in exactly the way ``AUTHORITY-VALUE-1`` describes.
So the effective spec is the **intersection** of the declared spec and a host floor: a caller may
ask for *more* confinement than the floor and **never for less**.

That asymmetry is what makes phase 1 safe to ship: narrowing-only means this module cannot reduce
confinement below what the host already applies, so the worst failure mode is an over-strict
refusal — which is **loud** — rather than an under-confined run, which is **silent**.

Unlike ``AUTHORITY-VALUE-1``'s clamp, this one is **not behind a flag**. That one shipped opt-in
because a real caller would have been denied by it; no caller supplies a spec today, so there is no
compatibility argument, and a security default that ships off is a pattern this repo has already
paid for repeatedly.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field, replace
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ── Assurance ordering ────────────────────────────────────────────────────────
#
# Imported lazily in _host_assurance() so this module stays importable without dragging
# platform_layer (and its transitive imports) into every consumer. The names are duplicated as
# literals here ON PURPOSE and pinned by test: a rename upstream must fail loudly rather than
# silently reorder the ladder, which would turn a refusal into an acceptance.

ASSURANCE_INSECURE_DEV = "insecure-dev"
ASSURANCE_CONTAINER = "container-grade-sandbox"
ASSURANCE_STRONG = "strong-sandbox-tier"

#: Ordered weakest → strongest. Comparison is by index; an unknown class is treated as
#: weaker than everything known, so an unrecognised host NEVER satisfies a declared minimum.
ASSURANCE_ORDER: tuple[str, ...] = (
    ASSURANCE_INSECURE_DEV,
    ASSURANCE_CONTAINER,
    ASSURANCE_STRONG,
)


def assurance_rank(assurance_class: str | None) -> int:
    """Rank in :data:`ASSURANCE_ORDER`; ``-1`` for unknown/None (weaker than everything).

    ★ Unknown must rank LOW, not high. Ranking an unrecognised value high would make a
    typo satisfy every declared minimum — failing open on the one comparison that gates
    whether work runs at all.
    """
    try:
        return ASSURANCE_ORDER.index(str(assurance_class))
    except ValueError:
        return -1


# ── Axis vocabularies ─────────────────────────────────────────────────────────
#
# Each axis is ordered most-restrictive → least-restrictive, so "narrowing" is a min() over
# the shared order and needs no per-axis special casing.

FS_NONE, FS_READONLY, FS_SCOPED, FS_HOST = "none", "readonly", "scoped", "host"
FILESYSTEM_ORDER = (FS_NONE, FS_READONLY, FS_SCOPED, FS_HOST)

ENV_NONE, ENV_ALLOWLIST, ENV_INHERIT = "none", "allowlist", "inherit"
ENV_ORDER = (ENV_NONE, ENV_ALLOWLIST, ENV_INHERIT)

NET_NONE, NET_SCOPED, NET_OPEN = "none", "scoped", "open"
NETWORK_ORDER = (NET_NONE, NET_SCOPED, NET_OPEN)


class ExecutionEnvironmentError(Exception):
    """Base for environment-binding failures."""


class ExecutionEnvironmentInvalid(ExecutionEnvironmentError):
    """The declared spec is not well-formed. A caller bug, not a policy outcome."""


class ExecutionEnvironmentUnsatisfiable(ExecutionEnvironmentError):
    """The host cannot provide the declared environment, so the unit must not run.

    ★ This exception MUST propagate. ``require_execution_unit`` ends in a broad
    ``except Exception`` that returns ``None`` non-fatally, so an explicit re-raise guard is
    placed **before** it — the same shape ``SyscallContractViolation`` needed in
    ``SyscallDispatcher.dispatch()``.

    A refusal swallowed by a broad handler is **worse than no refusal**, because the recorded row
    says ``refused`` while the work ran.
    """

    def __init__(self, message: str, *, required: str, available: str) -> None:
        super().__init__(message)
        self.required = required
        self.available = available


# ── The spec ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Visibility:
    """What the execution may SEE."""

    filesystem: str = FS_HOST
    filesystem_roots: tuple[str, ...] = ()
    env: str = ENV_INHERIT
    env_allow: tuple[str, ...] = ()


@dataclass(frozen=True)
class Authority:
    """What the execution may DO."""

    network: str = NET_OPEN
    egress_scope: Optional[str] = None
    subprocess: bool = True


@dataclass(frozen=True)
class Resources:
    """How much the execution may USE. ``None`` means "no declared ceiling".

    These are DECLARED ceilings. ``ResourceManager`` owns enforcement and the ExecutionUnit row
    already carries the measured actuals, so declared and actual sit side by side.
    """

    wall_time_ms: Optional[int] = None
    memory_bytes: Optional[int] = None
    syscalls: Optional[int] = None
    # Phase 4 — the fourth axis the design doc said COST-GOVERNOR-1 would want here: a
    # per-execution LLM token ceiling, enforced by the governor (`llm_budget`) as the
    # execution cap in preference to the global AINDY_QUOTA_MAX_TOKENS (narrow-only).
    tokens: Optional[int] = None


@dataclass(frozen=True)
class ExecutionEnvironmentSpec:
    """A declarative environment request attached to an ExecutionUnit."""

    visibility: Visibility = field(default_factory=Visibility)
    authority: Authority = field(default_factory=Authority)
    resources: Resources = field(default_factory=Resources)
    min_assurance: str = ASSURANCE_INSECURE_DEV

    # ── serialisation ────────────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        return {
            "visibility": {
                "filesystem": self.visibility.filesystem,
                "filesystem_roots": list(self.visibility.filesystem_roots),
                "env": self.visibility.env,
                "env_allow": list(self.visibility.env_allow),
            },
            "authority": {
                "network": self.authority.network,
                "egress_scope": self.authority.egress_scope,
                "subprocess": self.authority.subprocess,
            },
            "resources": {
                "wall_time_ms": self.resources.wall_time_ms,
                "memory_bytes": self.resources.memory_bytes,
                "syscalls": self.resources.syscalls,
                "tokens": self.resources.tokens,
            },
            "min_assurance": self.min_assurance,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "ExecutionEnvironmentSpec":
        """Parse and validate. Raises :class:`ExecutionEnvironmentInvalid` on a malformed spec.

        Validation is strict rather than lenient: an unrecognised axis value is a caller bug, and
        coercing it to a default would silently grant a different environment than the one asked
        for — which is the failure this whole entry exists to make impossible.
        """
        if not isinstance(raw, dict):
            raise ExecutionEnvironmentInvalid(f"spec must be a dict, got {type(raw).__name__}")

        vis = raw.get("visibility") or {}
        auth = raw.get("authority") or {}
        res = raw.get("resources") or {}
        if not all(isinstance(section, dict) for section in (vis, auth, res)):
            raise ExecutionEnvironmentInvalid("visibility/authority/resources must be objects")

        def _enum(section: dict[str, Any], key: str, order: tuple[str, ...], default: str) -> str:
            value = section.get(key, default)
            if value not in order:
                raise ExecutionEnvironmentInvalid(
                    f"{key}={value!r} is not one of {', '.join(order)}"
                )
            return str(value)

        def _tuple(section: dict[str, Any], key: str) -> tuple[str, ...]:
            value = section.get(key) or []
            if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
                raise ExecutionEnvironmentInvalid(f"{key} must be a list of strings")
            return tuple(value)

        def _opt_int(section: dict[str, Any], key: str) -> Optional[int]:
            value = section.get(key)
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ExecutionEnvironmentInvalid(f"{key} must be a non-negative int or null")
            return value

        min_assurance = raw.get("min_assurance", ASSURANCE_INSECURE_DEV)
        if min_assurance not in ASSURANCE_ORDER:
            raise ExecutionEnvironmentInvalid(
                f"min_assurance={min_assurance!r} is not one of {', '.join(ASSURANCE_ORDER)}"
            )

        egress = auth.get("egress_scope")
        if egress is not None and not isinstance(egress, str):
            raise ExecutionEnvironmentInvalid("egress_scope must be a string or null")

        subprocess_allowed = auth.get("subprocess", True)
        if not isinstance(subprocess_allowed, bool):
            raise ExecutionEnvironmentInvalid("subprocess must be a bool")

        return cls(
            visibility=Visibility(
                filesystem=_enum(vis, "filesystem", FILESYSTEM_ORDER, FS_HOST),
                filesystem_roots=_tuple(vis, "filesystem_roots"),
                env=_enum(vis, "env", ENV_ORDER, ENV_INHERIT),
                env_allow=_tuple(vis, "env_allow"),
            ),
            authority=Authority(
                network=_enum(auth, "network", NETWORK_ORDER, NET_OPEN),
                egress_scope=egress,
                subprocess=subprocess_allowed,
            ),
            resources=Resources(
                wall_time_ms=_opt_int(res, "wall_time_ms"),
                memory_bytes=_opt_int(res, "memory_bytes"),
                syscalls=_opt_int(res, "syscalls"),
                tokens=_opt_int(res, "tokens"),
            ),
            min_assurance=str(min_assurance),
        )


#: The host floor. Permissive by default — the host imposes no additional ceiling, which is the
#: honest position for a runtime whose default runner reports ``no-isolation-guarantee``.
#:
#: ★ A permissive floor is NOT the clamp being off. The clamp always runs; with this floor it is
#: an identity for well-behaved callers. A deployment that narrows the floor gets refusal-free
#: clamping of any caller that tries to exceed it, and a WARNING for every such attempt.
DEFAULT_HOST_FLOOR = ExecutionEnvironmentSpec()


def host_floor() -> ExecutionEnvironmentSpec:
    """The host-level ceiling a declared spec is intersected against.

    Deliberately a function, not a module constant read at import: module-import-time environment
    reads are invisible to behavioural tests, which this repo has been bitten by three times
    (``FR-10``, ``ResourceManager._get_backend``, the ``AINDY_REDIS_URL`` alias).
    """
    return DEFAULT_HOST_FLOOR


#: ★ The guest floor — what a submitted `.nd` script may never exceed.
#:
#: This is ``GUEST-CONFINE-1`` restated as a DECLARATION rather than three literal ``False``
#: arguments at one construction site. The escape it closes was demonstrated, not inferred: a
#: guest script created a file on the host, read the real PATH, and performed real DNS.
#:
#: ★ Why the guest gets its own floor rather than the permissive default: the honest-posture
#: defence ("we never claimed OS isolation for Tier 1, so putting untrusted code there is the
#: operator's call") covers DEPLOYED CODE. It does not transfer to SUBMITTED CONTENT — a script
#: arriving through ``POST /platform/nodus/run`` is data from an authenticated session, not
#: something an operator placed in a Tier-1 slot.
#:
#: ``filesystem=scoped`` rather than ``none``: nodus resolves ``allowed_paths`` at construction
#: and the worker needs a writable scratch root. Scoped-to-a-per-execution-temp-dir is the
#: bound; ``host`` is what this floor exists to refuse.
GUEST_FLOOR = ExecutionEnvironmentSpec(
    visibility=Visibility(filesystem=FS_SCOPED, env=ENV_NONE),
    authority=Authority(network=NET_NONE, subprocess=False),
)


#: Operator-declared memory ceiling for EVERY guest execution, in megabytes. ``0`` / unset
#: means no ceiling — the default, so nothing changes until an operator sets it. Read at call
#: time, never at import (a module-level read is invisible to behavioural tests).
GUEST_MAX_MEMORY_MB_ENV = "AINDY_NODUS_MAX_MEMORY_MB"


def _guest_memory_floor_bytes() -> Optional[int]:
    raw = os.getenv(GUEST_MAX_MEMORY_MB_ENV, "").strip()
    if not raw:
        return None
    try:
        mb = float(raw)
    except ValueError:
        logger.warning("[ExecEnv] invalid %s=%r; ignoring (no guest memory ceiling)", GUEST_MAX_MEMORY_MB_ENV, raw)
        return None
    if mb <= 0:
        return None
    return int(mb * 1048576)


def guest_floor() -> ExecutionEnvironmentSpec:
    """Floor for the Nodus guest VM. See :data:`GUEST_FLOOR`.

    SYSMAX-3 (guest half): when ``AINDY_NODUS_MAX_MEMORY_MB`` is set, the floor carries a
    ``resources.memory_bytes`` ceiling that every guest execution inherits and a declared spec
    may only narrow. It is ENFORCED — by nodus's ``max_memory_mb``, an RSS-growth bound polled
    by the VM and checked again on every exit from guest code (nodus-lang >= 5.18.0; before it,
    a burst that ended inside one poll interval reported success) — on this path alone; see
    :data:`GUEST_RESOURCES_ENFORCED`.
    """
    memory = _guest_memory_floor_bytes()
    if memory is None:
        return GUEST_FLOOR
    return replace(GUEST_FLOOR, resources=replace(GUEST_FLOOR.resources, memory_bytes=memory))


#: ★ The tool floor — what an ISOLATED TOOL's worker subprocess may never exceed.
#:
#: **Permissive on purpose, and the reason matters.** A tool is first-party code an operator
#: registered, not submitted content: the honest-posture defence that does *not* transfer to a
#: `.nd` script arriving over HTTP does transfer here. Clamping tools to the guest floor would
#: break every isolated tool that legitimately reads a credential for the service it calls, and
#: a floor that breaks its subjects gets removed rather than obeyed.
#:
#: So this floor is today's behaviour written down, and its whole value is that a tool can now
#: **narrow** it — `visibility.env = allow` with an allow-list, a scoped filesystem, a shorter
#: wall clock. A spec may only ever narrow (§11.2), so nothing a tool declares can widen this.
#:
#: ★★ What this makes visible, which was invisible before: an isolated tool's worker inherits
#: the **entire server environment** — `SECRET_KEY`, `DATABASE_URL`, every provider API key — and
#: the server's working directory. `TOOL-SEAM-ISOLATION-1` moved the tool out of the process; it
#: did not narrow what that process can *see*. Isolation was process-level, never visibility-level,
#: and until a tool could declare otherwise there was no way to say so.
TOOL_FLOOR = ExecutionEnvironmentSpec()


def tool_floor() -> ExecutionEnvironmentSpec:
    """Floor for an isolated tool's worker subprocess. See :data:`TOOL_FLOOR`."""
    return TOOL_FLOOR


def subprocess_confinement(
    spec: ExecutionEnvironmentSpec,
    *,
    scratch_root: str,
    default_timeout_s: float,
) -> dict[str, Any]:
    """Translate an effective spec into ``subprocess.run(**kwargs)`` for a worker.

    Returns only the keys a spec actually determines — ``env``, ``cwd``, ``timeout``. The caller
    merges them, so a key absent here keeps whatever the caller was already doing.

    ★★ ``env`` is the axis that was silently wide open. A worker spawned with no ``env=``
    inherits the parent's entire environment, so a tool that declared isolation still saw every
    secret the server holds. Declaring ``env=allow`` now produces a subprocess environment
    containing only the named variables plus the minimum an interpreter needs to start
    (``PATH``, ``PYTHONPATH``, ``SYSTEMROOT`` on Windows) — omit those and the worker cannot
    launch, which would turn a confinement declaration into a crash and get it switched off.

    ★ ``cwd`` matters for the same reason it did on the guest path: nothing set the worker's
    working directory, so it inherited the server's — ``/home/aindy`` in Docker, which holds
    ``alembic/``, and the repo root in dev, which holds ``AINDY/.env``. A scoped filesystem gets
    a per-execution scratch root; the caller owns that directory's lifetime.

    ★ This CANNOT enforce ``authority.network`` or ``authority.subprocess``. A bare subprocess
    shares the host's network namespace and can spawn children, and no argument here changes
    that — which is exactly why ``_host_assurance`` reports ``insecure-dev`` for this tier and
    why the container runner exists. Returning kwargs that silently ignore those axes while the
    record claimed they were applied is the failure this whole entry is about, so the caller
    records the assurance it *achieved*, not the one that was asked for.
    """
    kwargs: dict[str, Any] = {}

    if spec.visibility.env in (ENV_NONE, ENV_ALLOWLIST):
        allowed = set(spec.visibility.env_allow or ())
        # Without these the interpreter does not start, and a confinement that cannot launch is
        # a confinement nobody keeps.
        essential = ("PATH", "PYTHONPATH", "PYTHONHOME", "SYSTEMROOT", "TEMP", "TMP")
        env: dict[str, str] = {
            k: v for k, v in os.environ.items() if k in allowed or k in essential
        }
        kwargs["env"] = env

    if spec.visibility.filesystem in (FS_SCOPED, FS_READONLY, FS_NONE):
        kwargs["cwd"] = scratch_root

    wall_ms = spec.resources.wall_time_ms
    if wall_ms:
        # Narrow only: a declared budget may shorten the worker's leash, never lengthen it.
        kwargs["timeout"] = min(default_timeout_s, wall_ms / 1000.0)

    return kwargs


def nodus_runtime_kwargs(spec: ExecutionEnvironmentSpec, *, scratch_root: str) -> dict[str, Any]:
    """Translate an effective spec into ``NodusRuntime(**kwargs)``.

    ★ ``allowed_paths`` is passed EXPLICITLY and that is the point of this function.
    ``NodusRuntime`` defaults it to ``[os.getcwd()]`` *at construction time*, and no spawn path
    sets the worker's cwd — so the guest inherits the server's working directory: ``/home/aindy``
    in Docker, which holds ``alembic/`` (a guest could rewrite migrations that run on next boot),
    and the repo root in dev, which holds ``AINDY/.env``. The escape was closed by
    ``GUEST-CONFINE-1``; the *bound* was an undeclared inherited default until this function.

    ★ Passing it explicitly also makes ``NODUS_ALLOWED_PATHS`` inert. That env var is read only
    on nodus's unspecified-default branch, so an operator can no longer widen the guest's
    filesystem bound out-of-band. That is a deliberate behaviour change, and the safe direction.

    ★ The three deny flags are derived, not hardcoded. They were literals at one construction
    site; deriving them means the guest path has a *stated requirement* that can be recorded and
    audited, which is the whole point of EXEC-ENV-BIND-1.
    """
    if spec.visibility.filesystem == FS_NONE:
        allowed_paths: list[str] = []
    elif spec.visibility.filesystem == FS_HOST:
        # Unreachable for the guest: the floor clamps `host` down. Kept explicit so a future
        # caller that removes the floor gets unrestricted access only by writing it out.
        allowed_paths = None  # type: ignore[assignment]
    else:
        declared_roots = [r for r in spec.visibility.filesystem_roots if r]
        allowed_paths = declared_roots or [scratch_root]

    kwargs: dict[str, Any] = {
        "allowed_paths": allowed_paths,
        "allow_subprocess": spec.authority.subprocess,
        "allow_network": spec.authority.network != NET_NONE,
        "allow_env": spec.visibility.env != ENV_NONE,
    }
    # SYSMAX-3 (guest half) — a declared memory ceiling becomes nodus's `max_memory_mb`: the
    # VM reads the worker's RSS at run start and kills the script once the process has grown
    # by more than this. It bounds GROWTH over the run (polled, and checked again on every exit
    # from guest code since nodus-lang 5.18.0), not a single allocation — an
    # OS-level cap is the only thing that does that — and nodus REFUSES the kwarg at
    # construction on a host whose RSS it cannot read, which the worker turns into a refused
    # execution rather than a silently unbounded one.
    memory_bytes = spec.resources.memory_bytes
    if memory_bytes is not None and memory_bytes > 0:
        kwargs["max_memory_mb"] = memory_bytes / 1048576.0
    # FS-SCOPE-1: `readonly` was treated as `scoped` here, so a guest that declared read-only
    # could write anywhere it could read. nodus (>= 5.3.0) takes the writable subset separately;
    # an empty list means nothing is writable. `scoped` passes nothing, so every readable path
    # stays writable, as before.
    if spec.visibility.filesystem == FS_READONLY:
        kwargs["writable_paths"] = []
    return kwargs


# ── Clamp ─────────────────────────────────────────────────────────────────────


def _narrower(order: tuple[str, ...], declared: str, floor: str) -> tuple[str, bool]:
    """Return (effective, was_widening) — the more restrictive of the two."""
    d, f = order.index(declared), order.index(floor)
    return (order[min(d, f)], d > f)


def _narrower_int(declared: Optional[int], floor: Optional[int]) -> tuple[Optional[int], bool]:
    """Lower ceiling wins. ``None`` means "no ceiling declared", so it never narrows."""
    if declared is None:
        return floor, False
    if floor is None:
        return declared, False
    return (min(declared, floor), declared > floor)


def _canonical_path(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _path_within(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # different drives on Windows
        return False


def _clamp_roots(
    declared_mode: str,
    declared_roots: tuple[str, ...],
    floor: ExecutionEnvironmentSpec,
) -> tuple[tuple[str, ...], bool]:
    """FS-SCOPE-1: narrow the declared roots to what the floor allows. Returns (roots, widened).

    ★ The mode was clamped and the roots passed through untouched, so a spec that declared
    ``scoped`` with roots ``["/"]`` got the whole filesystem under the guest floor. Roots are
    part of the bound, so they narrow like every other axis:

    * a ``host`` floor bounds nothing, so the declared roots stand (the tool floor);
    * a bounded floor with no roots means "the per-execution scratch root only", so ANY declared
      root widens it and is dropped;
    * a bounded floor with roots keeps the declared roots that sit inside one of them.

    A root the floor does not allow is dropped, never shortened to the nearest allowed parent:
    the caller asked for a specific tree, and handing it a different one is not narrowing.
    """
    roots = tuple(r for r in declared_roots if r)
    if declared_mode in (FS_NONE, FS_HOST) or not roots:
        # `none` sees nothing and `host` sees everything; neither reads its roots.
        return roots, False
    if floor.visibility.filesystem == FS_HOST:
        return roots, False
    floor_roots = [_canonical_path(r) for r in floor.visibility.filesystem_roots if r]
    kept = tuple(r for r in roots if any(_path_within(_canonical_path(r), f) for f in floor_roots))
    return kept, len(kept) != len(roots)


def clamp_to_floor(
    declared: ExecutionEnvironmentSpec,
    floor: Optional[ExecutionEnvironmentSpec] = None,
) -> tuple[ExecutionEnvironmentSpec, tuple[str, ...]]:
    """Intersect ``declared`` with the host floor. Returns (effective, widened_field_names).

    ★ A caller may ask for MORE confinement than the floor and never for less. Every field where
    the caller tried to widen is reported so the exposure is countable — silently clamping would
    leave the caller's stated requirement and the applied one differing with nothing recording the
    gap, which is the problem this module exists to fix.
    """
    floor = floor if floor is not None else host_floor()
    widened: list[str] = []

    fs, w = _narrower(FILESYSTEM_ORDER, declared.visibility.filesystem, floor.visibility.filesystem)
    if w:
        widened.append("visibility.filesystem")
    fs_roots, w = _clamp_roots(fs, declared.visibility.filesystem_roots, floor)
    if w:
        widened.append("visibility.filesystem_roots")
    env_mode, w = _narrower(ENV_ORDER, declared.visibility.env, floor.visibility.env)
    if w:
        widened.append("visibility.env")
    net, w = _narrower(NETWORK_ORDER, declared.authority.network, floor.authority.network)
    if w:
        widened.append("authority.network")

    subprocess_allowed = declared.authority.subprocess and floor.authority.subprocess
    if declared.authority.subprocess and not floor.authority.subprocess:
        widened.append("authority.subprocess")

    wall, w = _narrower_int(declared.resources.wall_time_ms, floor.resources.wall_time_ms)
    if w:
        widened.append("resources.wall_time_ms")
    mem, w = _narrower_int(declared.resources.memory_bytes, floor.resources.memory_bytes)
    if w:
        widened.append("resources.memory_bytes")
    sysc, w = _narrower_int(declared.resources.syscalls, floor.resources.syscalls)
    if w:
        widened.append("resources.syscalls")
    toks, w = _narrower_int(declared.resources.tokens, floor.resources.tokens)
    if w:
        widened.append("resources.tokens")

    # min_assurance narrows UPWARD: a higher floor demands more, so the effective minimum is the
    # stronger of the two. This is the one axis where "more restrictive" means a larger value.
    if assurance_rank(floor.min_assurance) > assurance_rank(declared.min_assurance):
        effective_assurance = floor.min_assurance
    else:
        effective_assurance = declared.min_assurance

    effective = replace(
        declared,
        visibility=replace(declared.visibility, filesystem=fs, filesystem_roots=fs_roots, env=env_mode),
        authority=replace(declared.authority, network=net, subprocess=subprocess_allowed),
        resources=Resources(wall_time_ms=wall, memory_bytes=mem, syscalls=sysc, tokens=toks),
        min_assurance=effective_assurance,
    )
    return effective, tuple(widened)


# ── Host resolution ───────────────────────────────────────────────────────────


def _host_assurance() -> tuple[str, str]:
    """(assurance_class, evidence_class) for the runner this host would select.

    ★ Imports inside the function: ``AINDY/core`` must not pull ``platform_layer`` at import time,
    and ``runtime_only.py``'s CLI path depends on chains like this staying lazy.

    On any failure this reports the WEAKEST class, so a resolution error cannot make a strict
    ``min_assurance`` pass. Failing toward refusal is the only safe direction here.
    """
    try:
        from AINDY.platform_layer.sandbox_runner import (
            list_supported_sandbox_runners,
            resolve_sandbox_runner_type,
            sandbox_runner_assurance_posture,
        )

        runner_type = resolve_sandbox_runner_type()
        assurance_class = next(
            (
                str(item.get("assurance_class"))
                for item in list_supported_sandbox_runners()
                if item.get("runner_type") == runner_type
            ),
            ASSURANCE_INSECURE_DEV,
        )
        ceiling = str(sandbox_runner_assurance_posture(runner_type).get("assurance_ceiling", ""))
        return assurance_class, f"{assurance_class}/{ceiling}"
    except Exception as exc:  # pragma: no cover - defensive; exercised via monkeypatch in tests
        logger.warning(
            "[ExecEnv] host assurance resolution failed; reporting weakest class: %s", exc
        )
        return ASSURANCE_INSECURE_DEV, f"{ASSURANCE_INSECURE_DEV}/resolution-failed"


#: The resources dimensions the runtime ENFORCES from a declared spec (phase 4). Memory is
#: deliberately absent: it is declared and recorded, and `SYSMAX-3` says why it is not enforced
#: on this path (no OS integration; the value the runtime tracks is an estimate, not RSS). A
#: row's `env_applied.resources_enforced` lists exactly these, filtered to what was declared, so
#: "was this ceiling enforced?" is answerable per dimension from the row.
RESOURCES_ENFORCED: tuple[str, ...] = ("wall_time_ms", "syscalls", "tokens")

#: The GUEST path enforces one more: `memory_bytes`, via nodus's `max_memory_mb` (2026-09-16,
#: `SYSMAX-3` guest half). Only there — the VM meters its own worker's RSS; an agent run or a
#: flow node in the API process is still unbounded, which is why `SYSMAX-3` stays open.
GUEST_RESOURCES_ENFORCED: tuple[str, ...] = RESOURCES_ENFORCED + ("memory_bytes",)


def enforced_resources(spec: ExecutionEnvironmentSpec, *, guest: bool = False) -> list[str]:
    """The declared resource ceilings on `spec` that the runtime will actually enforce.

    ``guest=True`` answers for the Nodus guest path, where a memory ceiling is real.
    """
    dimensions = GUEST_RESOURCES_ENFORCED if guest else RESOURCES_ENFORCED
    return [
        name for name in dimensions
        if getattr(spec.resources, name, None) is not None
    ]


@dataclass(frozen=True)
class EnvironmentResolution:
    """The outcome of binding a declared spec to this host."""

    declared: ExecutionEnvironmentSpec
    effective: ExecutionEnvironmentSpec
    evidence_class: str
    host_assurance: str
    widened_fields: tuple[str, ...] = ()


def resolve_environment(
    declared: ExecutionEnvironmentSpec,
    *,
    floor: Optional[ExecutionEnvironmentSpec] = None,
) -> EnvironmentResolution:
    """Clamp, then check the host can meet the effective minimum.

    Raises :class:`ExecutionEnvironmentUnsatisfiable` if it cannot. **The unit must not run.**
    """
    effective, widened = clamp_to_floor(declared, floor)
    if widened:
        logger.warning(
            "[ExecEnv] declared spec attempted to widen beyond the host floor; clamped. "
            "fields=%s",
            ", ".join(widened),
        )

    host_class, evidence_class = _host_assurance()
    if assurance_rank(host_class) < assurance_rank(effective.min_assurance):
        raise ExecutionEnvironmentUnsatisfiable(
            f"host provides assurance {host_class!r}; execution requires at least "
            f"{effective.min_assurance!r}",
            required=effective.min_assurance,
            available=host_class,
        )

    return EnvironmentResolution(
        declared=declared,
        effective=effective,
        evidence_class=evidence_class,
        host_assurance=host_class,
        widened_fields=widened,
    )
