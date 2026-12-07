"""Generic agent tool registry and execution boundary."""

from __future__ import annotations

import json
import logging
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Optional

from AINDY.core.execution_signal_helper import queue_system_event
from AINDY.platform_layer.extension_boundary import sanitize_extension_context

logger = logging.getLogger(__name__)

TOOL_REGISTRY: dict[str, dict] = {}


# AUTHORITY-NEGOTIATION-1 phase 2 — the two things a tool may ask for when refused and not
# recovered by a variant. `fail` is every tool's behaviour today.
ON_DENIAL_FAIL = "fail"
ON_DENIAL_WAIT = "wait"
ON_DENIAL_KINDS = (ON_DENIAL_FAIL, ON_DENIAL_WAIT)
_SUGGESTION_PROVIDERS: list[Callable] = []
_LOADING_PLUGINS = False
# FR-25 (c) — the most recent plugin-load failure, or None when the last attempt succeeded.
# Kept so the point of use can say "the app plugin stack failed to load" instead of only
# "Unknown syscall" — see `last_plugin_load_failure()` and `nodus_worker.dispatch_worker_syscall`.
_LAST_PLUGIN_LOAD_FAILURE: str | None = None


def last_plugin_load_failure() -> str | None:
    """The message of the last failed `_ensure_tools_loaded` attempt, or None."""
    return _LAST_PLUGIN_LOAD_FAILURE


def _describe_plugin_load_target() -> str:
    """Name what `load_plugins()` was about to read, for the failure message.

    Best-effort: this runs inside an except handler, and the resolution itself can be what
    raised. A message that names nothing is still better than one that does not fire.
    """
    try:
        from AINDY.platform_layer.registry import _resolve_manifest_path

        path, source, owner = _resolve_manifest_path()
        return f"manifest={path} (source={source}, owner={owner})"
    except Exception as exc:  # pragma: no cover - defensive, see docstring
        return f"manifest=<unresolved: {exc}>"


def _ensure_tools_loaded() -> None:
    global _LOADING_PLUGINS, _LAST_PLUGIN_LOAD_FAILURE
    if _LOADING_PLUGINS:
        return
    _LOADING_PLUGINS = True
    try:
        from AINDY.platform_layer.registry import (
            _ensure_runtime_agent_defaults,
            load_plugins,
        )

        load_plugins()
        # Runtime-native tools (memory.read / memory.write) are registered by the
        # runtime agent defaults, NOT by load_plugins — the runtime manifest carries
        # no plugin modules. Ensure them here so tools resolve in EVERY process that
        # executes a tool, including the nodus_worker subprocess whose only tool-load
        # entry point is this function. Without it the nodus_vm call_tool seam returns
        # "Tool not found" for runtime tools (RTR-1 parity blocker). Idempotent.
        _ensure_runtime_agent_defaults()
        # ECOGAP-4 / G4b — register client-side MCP tools here for the same reason
        # (available wherever execute_tool runs). No-op unless AINDY_MCP_CLIENT_ENABLED;
        # memoized so the network discovery runs at most once per process. platform-only
        # must stay manifest-empty, so this is wired here rather than via a plugin entry.
        _ensure_mcp_client_tools()
        # ECOGAP-4 / G4a (MEB-2a) — register config-driven capability policies + secret
        # scopes here too, so the (dormant) enforce_capability_policy / resolve_secret gates
        # in execute_tool are active in EVERY process. No-op unless the config env is set.
        _ensure_capability_governance()
        _LAST_PLUGIN_LOAD_FAILURE = None
    except Exception as exc:
        # FR-25 (c) — this used to be `logger.debug(...)`. In the Nodus worker subprocess
        # this function is the ONLY plugin-load entry point, so when it fails the run
        # continues on a registry holding just the runtime's own syscalls, and the caller's
        # first symptom is "Unknown syscall" for something correctly registered in the
        # parent — three layers away from the cause (`ModuleNotFoundError: No module named
        # 'apps'`, in the case that cost the app team a session). The fallback is correct
        # and stays; only the level and the *what was being loaded* were missing.
        # ★ Once per distinct failure: `_ensure_tools_loaded` is re-entered on every tool
        # call and every `sys()` dispatch, so an unconditional WARNING here is a log flood
        # on a persistent misconfiguration. The repeat is kept at DEBUG.
        message = f"{type(exc).__name__}: {exc}"
        target = _describe_plugin_load_target()
        if message != _LAST_PLUGIN_LOAD_FAILURE:
            logger.warning(
                "agent tool plugin load FAILED — continuing on the runtime-only registry;"
                " app syscalls and tools will resolve as unknown in this process."
                " %s; %s",
                target, message,
            )
        else:
            logger.debug("agent tool plugin load still failing (%s): %s", target, message)
        _LAST_PLUGIN_LOAD_FAILURE = message
    finally:
        _LOADING_PLUGINS = False


_MCP_CLIENT_LOADED = False
_GOVERNANCE_LOADED = False


def _ensure_mcp_client_tools() -> None:
    """Bootstrap client-side MCP tools once per process (memoized, boot-safe)."""
    global _MCP_CLIENT_LOADED
    if _MCP_CLIENT_LOADED:
        return
    _MCP_CLIENT_LOADED = True
    from AINDY.platform_layer import mcp_client

    mcp_client.bootstrap()  # itself a no-op when disabled; never raises


def _ensure_capability_governance() -> None:
    """MEB-2a: register config-driven capability policies + secret scopes once per process
    (memoized). No-op unless AINDY_CAPABILITY_POLICIES / AINDY_SECRET_SCOPES are set; never
    raises (a config-load failure must not break tool execution)."""
    global _GOVERNANCE_LOADED
    if _GOVERNANCE_LOADED:
        return
    _GOVERNANCE_LOADED = True
    try:
        from AINDY.agents.capability_policy import load_capability_policies_from_env
        from AINDY.platform_layer.secret_broker import load_secret_scopes_from_env

        load_capability_policies_from_env()
        load_secret_scopes_from_env()
    except Exception as exc:
        logger.debug("capability governance load skipped: %s", exc)


def register_tool(
    name: str,
    risk: str,
    description: str,
    capability: str,
    required_capability: str,
    category: str,
    egress_scope: str,
    execution_guarantee: str = "AT_LEAST_ONCE",
    isolation: Optional[str] = None,
    env_spec: Optional[dict] = None,
    degraded_variant: Optional[str] = None,
    on_denial: str = ON_DENIAL_FAIL,
    args_schema: Optional[dict] = None,
    result_schema: Optional[dict] = None,
    effect_syscall: Optional[str] = None,
):
    """Register an agent tool implementation with platform metadata.

    effect_syscall (DEC-108): the syscall whose ledger row records this tool's effect, for a tool
    that only wraps one. The tool's own row then stays unlinked, so undo sees one effect once.

    args_schema (FR-33): the tool's ARGUMENT CONTRACT — a JSON-Schema-shaped object
    (``{"type": "object", "properties": {...}, "required": [...]}``) in the dispatcher's own
    dialect (`syscall_versioning.validate_payload`: ``required`` + ``properties[].type``; other
    keywords are carried, not checked). Until 2026-09-16 a tool's arguments had exactly one
    channel — prose in its description, which nothing checked — so the planner sent
    ``{"topic": …}`` to a tool that takes ``file_path`` and the run failed inside a domain
    handler, after approval. Declared here, the schema is (1) surfaced on the tool dict
    `get_tools_for_run()` returns and rendered into the planner's catalog, and (2) checked
    against ``args`` by `execute_tool` BEFORE dispatch, under `AINDY_TOOL_ARGS_VALIDATION`
    (``warn`` by default: count + log; ``enforce``: refuse the step with `failure_class`
    ``invalid``; ``off``). ``None`` declares nothing and is every tool today.

    result_schema (FR-48, DEC-077): what the tool RETURNS, in the same dialect, nested through
    ``properties`` and ``items``. A planner contract only: rendered in the catalog as
    ``returns=…`` and, with FR-46's step references on, checked against every
    ``{"$from_step": N, "path"}`` that names this tool's step, at plan time. A node that declares
    ``properties`` is CLOSED (a key it does not list is refused) unless it sets
    ``additionalProperties``; a node that declares neither is open. The result itself is never
    validated at run time. ``None`` declares nothing, and a reference to such a tool is checked
    for form only, as before.

    execution_guarantee (MEB-0): "AT_LEAST_ONCE" (default) or "EXACTLY_ONCE". A tool that
    is non-idempotent (send_email, etc.) declares "EXACTLY_ONCE" to opt into the tool-path
    effect boundary — a retry with the same (run, tool, args) replays the cached result
    instead of re-executing. Only active when AINDY_TOOL_IDEMPOTENCY is also enabled.

    isolation (TOOL-SEAM-ISOLATION-1 step B): the **minimum assurance class** the host must
    provide for this tool to run — one of ``"insecure-dev"``, ``"container-grade-sandbox"``,
    ``"strong-sandbox-tier"``. ``None`` (the default) declares nothing and behaves exactly as
    before.

    ★ **This is a DECLARATION, not an application.** A tool declaring
    ``isolation="container-grade-sandbox"`` on a host that cannot provide it is **refused** —
    fail-closed. A tool that IS allowed to run still runs **in-process**; nothing here confines
    it. Step C is the process boundary, and reading this as confinement would be exactly the
    "gated path that does not actually confine" failure the scope warns about.

    ★ **Why an assurance class rather than a mechanism** (``"subprocess"`` / ``"container"`` /
    ``"strong_vm"``, as originally filed). The runtime owns the *request* vocabulary; the
    mechanism stays behind the provider boundary. ``in_process`` and ``subprocess`` are not
    distinguishable as *assurance* — both report ``insecure-dev``, because a bare subprocess is
    not a sandbox — so a mechanism-shaped field would ask callers to state something the
    runtime cannot honour or verify. It also reuses ``EXEC-ENV-BIND-1``'s existing vocabulary
    rather than inventing a second one beside it, which is the same argument that keeps
    ``FS-SCOPE-1`` a field on that descriptor.

    A misspelled class raises at REGISTRATION rather than being silently downgraded — the
    ``register_syscall`` lesson (``IDEM-11``), where an unforwarded parameter left every plugin
    syscall at the weakest setting with no way to opt in.

    degraded_variant (AUTHORITY-NEGOTIATION-1 phase 0): the name of a registered tool that may be
    attempted **once** when this tool is refused for lack of authority. ``None`` (the default)
    declares nothing and is the state of every tool today.

    ★★ **PHASE 0 IS INERT. Nothing consults this field yet** — no denial path negotiates, and a
    tool declaring a variant behaves in every respect as it did before. This ships the
    *vocabulary* so it is reviewable, on the declare-then-enforce sequence that let
    ``EXEC-ENV-BIND-1`` land in pieces. Reading it as working recovery would be exactly the
    "built and inert" failure ``ECOGAP-4``'s G4a already records.

    ★ **The TOOL declares it, never the plan and never the model** — the same rule that makes
    ``env_spec`` safe: the thing being constrained must not choose its own constraint. A model
    that was just refused must not get to nominate what counts as its lower-authority option.

    ★ Only *local* checks happen here (non-empty, not self-referential). The three cross-tool
    rules — the target is registered, its capabilities are a **strict** subset of this tool's,
    and it declares no variant of its own — are swept at STARTUP by
    ``validate_degraded_variants()``, because at decorator time the target may not be registered
    yet and the capability *definitions* the comparison needs are loaded later still, by plugin
    providers. Validating locally here and cross-tool there is the only order that works.
    """
    if isolation is not None:
        from AINDY.core.execution_environment import ASSURANCE_ORDER

        if isolation not in ASSURANCE_ORDER:
            raise ValueError(
                f"register_tool({name!r}): isolation={isolation!r} is not a known assurance "
                f"class. Expected one of {', '.join(ASSURANCE_ORDER)}. Declaring an unknown "
                f"class must fail loudly — silently downgrading it would hand the tool a weaker "
                f"boundary than it asked for."
            )

    # EXEC-ENV-BIND-1 phase 3 — validate a declared environment at REGISTRATION.
    #
    # ★ Fails at declare time, like `isolation` above, not at first call. A tool whose spec is
    # malformed should be a startup error an operator sees, not a runtime refusal the first time
    # someone happens to invoke it — the guest path can fall back to its floor because a payload
    # reaching the worker was already accepted by a gate, and there is no such gate here.
    if env_spec is not None:
        from AINDY.core.execution_environment import ExecutionEnvironmentSpec

        try:
            _declared_spec = ExecutionEnvironmentSpec.from_dict(env_spec)
        except Exception as exc:
            raise ValueError(
                f"register_tool({name!r}): env_spec is not a valid execution environment "
                f"declaration ({type(exc).__name__}: {exc})"
            ) from exc
        # FS-SCOPE-1: the filesystem scope is enforced in the isolated worker only. In-process,
        # the tool shares the server's process, so a declared scope would be recorded and never
        # applied. Said once, at declaration, rather than passing silently.
        if not isolation and _declared_spec.visibility.filesystem != "host":
            logger.warning(
                "[AgentTool] %s declares filesystem=%s but no isolation; the scope is enforced "
                "only in an isolated worker, so it does not apply to this tool",
                name, _declared_spec.visibility.filesystem,
            )

    # AUTHORITY-NEGOTIATION-1 phase 0 — LOCAL validation only; see validate_degraded_variants().
    if degraded_variant is not None:
        if not isinstance(degraded_variant, str) or not degraded_variant.strip():
            raise ValueError(
                f"register_tool({name!r}): degraded_variant must be a non-empty tool name, got "
                f"{degraded_variant!r}. Declaring nothing is spelled `degraded_variant=None`."
            )
        if degraded_variant.strip() == name:
            # ★ Caught here rather than in the sweep because it is self-evident from one
            # declaration and needs no registry: a tool that falls back to itself is a
            # one-element cycle, and the sweep's no-chains rule would report it as a chain,
            # which is a true statement that names the wrong mistake.
            raise ValueError(
                f"register_tool({name!r}): degraded_variant names the tool itself. A fallback "
                f"must be a DIFFERENT tool at strictly lower authority; falling back to the "
                f"same tool would retry the call that was just refused."
            )

    # AUTHORITY-NEGOTIATION-1 phase 2 — what happens when this tool is refused for lack of
    # authority AND no declared variant recovered it: fail the step (today, the default) or
    # PARK THE RUN on a durable wait for an operator's decision. Declared by the TOOL, like the
    # variant — the thing being constrained never chooses its own recovery. Composes with
    # `degraded_variant` in a fixed order and without a chain: variant first (one attempt), then
    # the gate; the gate is a park, not another downgrade.
    if on_denial not in ON_DENIAL_KINDS:
        raise ValueError(
            f"register_tool({name!r}): on_denial={on_denial!r} is not one of "
            f"{list(ON_DENIAL_KINDS)}. A misspelled kind must fail loudly — silently treating it "
            f"as 'fail' would strand a run the author meant to park."
        )
    from AINDY.kernel.syscall_registry import _VALID_EXECUTION_GUARANTEES

    if execution_guarantee is None:  # has always meant "the default"
        execution_guarantee = "AT_LEAST_ONCE"
    if str(execution_guarantee).upper() not in _VALID_EXECUTION_GUARANTEES:
        # DEC-089 — fail loud: a typo'd guarantee used to mean "no gate" silently.
        raise ValueError(
            f"register_tool({name!r}): execution_guarantee must be one of "
            f"{sorted(_VALID_EXECUTION_GUARANTEES)}, got {execution_guarantee!r}"
        )
    execution_guarantee = str(execution_guarantee).upper()
    if args_schema is not None:
        _check_args_schema_shape(name, args_schema)
    if result_schema is not None:
        _check_result_schema_shape(name, result_schema)

    def wrapper(fn: Callable) -> Callable:
        TOOL_REGISTRY[name] = {
            "fn": fn,
            "risk": risk,
            "description": description,
            "capability": capability,
            "required_capability": required_capability,
            "category": category,
            "egress_scope": egress_scope,
            "execution_guarantee": execution_guarantee,
            "isolation": isolation,
            "env_spec": env_spec,
            "degraded_variant": degraded_variant.strip() if degraded_variant else None,
            "on_denial": on_denial,
            "args_schema": dict(args_schema) if args_schema else None,
            "result_schema": dict(result_schema) if result_schema else None,
            "effect_syscall": effect_syscall,
        }
        return fn

    return wrapper


def validate_degraded_variants() -> list[str]:
    """AUTHORITY-NEGOTIATION-1 phase 0 — the cross-tool rules, swept over the whole registry.

    Returns a list of human-readable problems; empty means every declaration is well-formed.
    Callers decide what to do with them — ``startup._verify_degraded_variant_declarations``
    raises, because a malformed declaration is a coding error in a registration and is
    deterministic, not environment-dependent.

    ★ **Why a sweep and not a check inside the decorator.** Two things are unavailable at
    decorator time and neither can be worked around by ordering: the target tool may be
    registered *later* (a forward reference is legitimate), and a tool's capability SET comes
    from ``_get_capabilities_for_tool``, which resolves against capability *definitions*
    supplied by plugin providers that load after the module-import pass. Checking early would
    force declaration order to encode a dependency the registry does not otherwise have — the
    ordering coupling ``TEST-ORDER-REGISTRY-1`` is filed for.

    The three rules, from the design's section 3:

    1. the named fallback is a registered tool;
    2. ``caps(fallback)`` is a **STRICT** subset of ``caps(original)`` — strict, so a "fallback"
       cannot be a lateral move to different authority wearing the word *degraded*;
    3. the fallback declares no ``degraded_variant`` of its own (no chains, section 4).

    ★★ **Rule 2 reports UNEVALUABLE separately from FAILED, and that distinction is the point.**
    ``_get_capabilities_for_tool`` returns ``[]`` both when a tool genuinely requires nothing and
    when the capability lookup could not run — it catches its own exceptions and warns. An empty
    set for the ORIGINAL makes a strict subset impossible, so a naive check would refuse the
    declaration and blame the operator's typo for what may be an unloaded provider. That is
    green-check variant 10 in reverse: an instrument that cannot see the thing, reporting a
    confident answer. The message says which of the two it is.

    ★★ **This does NOT call ``_ensure_tools_loaded()``, and that omission is load-bearing.** The
    first version did, and it broke `test_version_api.py`: `_ensure_tools_loaded` runs
    ``_ensure_runtime_agent_defaults()``, which IS a trusted bootstrap registration, so forcing
    it took a platform-only boot from ``bootstrap_registration_count: 0`` to ``1``. **Phase 0 is
    supposed to be inert and that made it observable on an audit surface** — the exact thing the
    phase promises not to touch. Validating a registry is not a reason to populate one.

    ★ **The honest scope, stated rather than implied: this validates the tools registered AT THE
    MOMENT IT RUNS.** In an API boot ``load_plugins()`` has already run, so plugin-declared tools
    are covered. A tool registered later is not seen by that sweep. The startup log prints the
    number examined so a vacuous run is visible rather than silently reassuring.
    """
    from AINDY.agents.capability_service import _get_capabilities_for_tool

    problems: list[str] = []
    for tool_name, entry in sorted(TOOL_REGISTRY.items()):
        if not isinstance(entry, dict):
            continue
        variant = entry.get("degraded_variant")
        if not variant:
            continue

        # Rule 1 — the target exists.
        target = TOOL_REGISTRY.get(variant)
        if not isinstance(target, dict):
            problems.append(
                f"{tool_name}: degraded_variant={variant!r} is not a registered tool"
            )
            continue

        # Rule 3 — no chains. Checked before rule 2 because it needs no capability data, so a
        # chain is reported as a chain even in an environment where rule 2 is unevaluable.
        if target.get("degraded_variant"):
            problems.append(
                f"{tool_name}: degraded_variant={variant!r} itself declares "
                f"degraded_variant={target['degraded_variant']!r}. Chains are refused "
                f"structurally — an unbounded walk down the authority lattice, executed "
                f"automatically, at the moment the runtime has least reason to trust the plan."
            )
            continue

        # Rule 2 — strict subset, with unevaluable reported as such.
        original_caps = set(_get_capabilities_for_tool(tool_name))
        variant_caps = set(_get_capabilities_for_tool(variant))
        if not original_caps:
            problems.append(
                f"{tool_name}: cannot verify degraded_variant={variant!r} — no capabilities "
                f"resolved for {tool_name!r}, so a strict-subset check is unevaluable. This is "
                f"NOT proof the declaration is wrong: it is equally consistent with the "
                f"capability definitions not being loaded. Check the capability provider before "
                f"changing the declaration."
            )
            continue
        if not variant_caps < original_caps:
            problems.append(
                f"{tool_name}: degraded_variant={variant!r} requires {sorted(variant_caps)}, "
                f"which is not a STRICT subset of {sorted(original_caps)}. A fallback must ask "
                f"for strictly less authority; equal sets are a no-op and a disjoint set is a "
                f"lateral move to different authority wearing the word 'degraded'."
            )

    return problems


def _tool_isolation_enforced() -> bool:
    """Whether a declared tool actually runs out of process (step C2). Default ON.

    ``AINDY_TOOL_ISOLATION=0`` reverts to declare-and-refuse only (step B): the declaration is
    still validated and still refused when the host cannot meet it, but a satisfied declaration
    runs in-process as it did before C2.

    ★ The off switch exists because C2 costs a subprocess round-trip per call. It does NOT make
    the boundary optional per-call — a deployment either enforces declarations or it does not,
    and which one it chose is visible in one place rather than inferred from behaviour.
    """
    return os.getenv("AINDY_TOOL_ISOLATION", "").strip().lower() not in {"0", "false", "no", "off"}


_TOOL_WORKER_TIMEOUT_S = 120.0


def _worker_confinement(tool_name: str):
    """``(subprocess.run kwargs, scratch dir or None)`` for this tool's worker.

    EXEC-ENV-BIND-1 phase 3 — the tool seam asks instead of inheriting.

    ★★ **An undeclared tool gets ``({}, None)`` and nothing about its execution changes.**
    ``tool_floor()`` is today's behaviour written down, and `subprocess_confinement` returns only
    the keys a spec actually determines — so with nothing declared there is no `env=`, no `cwd=`,
    and the same timeout as before. That is what makes this safe to land on a live tool set.

    ★ A declared spec is **clamped** to the floor and can only ever narrow it. A tool cannot
    widen its own environment by declaring a permissive descriptor — the same property that made
    it safe to accept a spec from the guest path.

    ★ A malformed spec falls back to the floor rather than raising, *and that is a different
    judgement from the guest path's*. There, the payload had already passed a gate, so failing
    late would move a validation error to the wrong boundary. Here `register_tool` validates at
    declaration, so a spec that is still unusable at call time means something changed underneath
    us — the safe direction is the most restrictive option available, which is the floor.
    """
    import tempfile

    from AINDY.core.execution_environment import (
        ExecutionEnvironmentSpec,
        clamp_to_floor,
        subprocess_confinement,
        tool_floor,
    )

    entry = TOOL_REGISTRY.get(tool_name) or {}
    raw = entry.get("env_spec")
    if not raw:
        return {}, None

    try:
        effective, _widened = clamp_to_floor(
            ExecutionEnvironmentSpec.from_dict(raw), tool_floor()
        )
    except Exception as exc:  # noqa: BLE001 — fall back to the floor, never widen
        logger.warning(
            "[AgentTool] %s declared env_spec unusable, falling back to the tool floor: %s",
            tool_name, exc,
        )
        return {}, None

    scratch = tempfile.TemporaryDirectory(prefix="aindy-tool-")
    kwargs = subprocess_confinement(
        effective, scratch_root=scratch.name, default_timeout_s=_TOOL_WORKER_TIMEOUT_S
    )
    if not kwargs:
        scratch.cleanup()
        return {}, None
    return kwargs, scratch


def _filesystem_decision(tool_name: str, scratch_root: Optional[str]):
    """FS-SCOPE-1 phase 2: the tool's filesystem decision, or ``None`` when it bounds nothing.

    The same clamp `_worker_confinement` applies, read for the axis `cwd` alone cannot enforce.
    An undeclared tool, a `host` declaration, or an unusable spec gets ``None``: the tool floor
    bounds nothing, and an unusable spec falls back to the floor.
    """
    from AINDY.core.execution_environment import (
        ExecutionEnvironmentSpec,
        clamp_to_floor,
        tool_floor,
    )
    from AINDY.platform_layer.fs_guard import resolve_filesystem_decision

    raw = (TOOL_REGISTRY.get(tool_name) or {}).get("env_spec")
    if not raw:
        return None
    try:
        effective, _ = clamp_to_floor(ExecutionEnvironmentSpec.from_dict(raw), tool_floor())
    except Exception:  # noqa: BLE001 — the floor, never a widening
        return None
    return resolve_filesystem_decision(effective, scratch_root)


def _tool_network_mode(entry: dict) -> str:
    """The tool's EFFECTIVE `authority.network` — declared spec clamped to the tool floor, which
    is `open`; so an undeclared or unusable spec is `open` and a declaration can only narrow.
    The same clamp `_worker_confinement` applies, read for the one axis it cannot enforce."""
    from AINDY.core.execution_environment import (
        NET_OPEN,
        ExecutionEnvironmentSpec,
        clamp_to_floor,
        tool_floor,
    )

    raw = (entry or {}).get("env_spec")
    if not raw:
        return NET_OPEN
    try:
        effective, _ = clamp_to_floor(ExecutionEnvironmentSpec.from_dict(raw), tool_floor())
    except Exception:  # noqa: BLE001 — the floor, never a widening
        return NET_OPEN
    return effective.authority.network


#: How often the parent looks at the cancel predicate while an isolated worker runs. The
#: predicate's own TTL bounds the DB reads (one per run per 2 s); this only bounds latency.
_WORKER_CANCEL_POLL_S = 0.5
#: After `terminate()`, how long a worker gets to exit before `kill()`.
_WORKER_KILL_GRACE_S = 2.0


def _run_worker_or_kill_on_cancel(
    cmd: list, *, payload: str, tool_name: str, run_id: Optional[str], spawn_kwargs: dict
):
    """Run the worker to completion, its timeout, or the run's cancellation — whichever first.

    Returns a `CompletedProcess`-shaped object on completion, ``None`` when the worker was
    killed because its run was cancelled, and raises `subprocess.TimeoutExpired` on the budget.
    ``communicate(timeout=)`` is retried across polls — the stdlib guarantees no output is lost
    on a caught `TimeoutExpired`.
    """
    import subprocess
    import time as _time

    from AINDY.kernel.cancellation import is_run_cancelled, note_effect_refused

    proc = subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        **spawn_kwargs,
    )
    deadline = _time.monotonic() + _TOOL_WORKER_TIMEOUT_S
    pending_input = payload
    try:
        while True:
            remaining = deadline - _time.monotonic()
            if remaining <= 0:
                _kill(proc)
                raise subprocess.TimeoutExpired(cmd, _TOOL_WORKER_TIMEOUT_S)
            try:
                out, err = proc.communicate(input=pending_input, timeout=min(_WORKER_CANCEL_POLL_S, remaining))
                return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
            except subprocess.TimeoutExpired:
                pending_input = None  # stdin was written on the first call; do not resend
            if run_id and is_run_cancelled(run_id):
                _kill(proc)
                note_effect_refused(surface="tool_worker")
                logger.info(
                    "[AgentTool] %s isolated worker killed — run %s is cancelled", tool_name, run_id
                )
                return None
    except BaseException:
        if proc.poll() is None:
            _kill(proc)
        raise


def _kill(proc) -> None:
    """`terminate()` → grace → `kill()`, the same ladder the sandbox runner uses."""
    import subprocess

    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=_WORKER_KILL_GRACE_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=_WORKER_KILL_GRACE_S)
        except subprocess.TimeoutExpired:  # pragma: no cover
            pass
    except Exception:  # pragma: no cover
        pass


def _mid_call_outcome(envelope: dict, effectful: bool) -> dict:
    """DEC-088 — the worker was started and then lost (killed by the budget or a cancel, crashed,
    or replied unreadably): it may have acted. For a tool that declared an effect guarantee that is
    an `unknown`, never retried and never re-run. A tool that declared none keeps its class: its
    author said a repeat is acceptable."""
    if not effectful:
        return envelope
    envelope["failure_class"] = "unknown"
    envelope["outcome_unknown"] = True
    envelope["error"] = (
        f"{envelope.get('error')}; the worker had started, so its effect may or may not have "
        f"landed (outcome unknown)"
    )
    return envelope


def _run_tool_out_of_process(
    tool_name: str, args: dict, user_id: str, *, run_id: Optional[str] = None, egress=None,
    effectful: bool = False,
) -> dict:
    """Execute a tool in a one-shot worker subprocess (step C2). Returns an execute_tool envelope.

    ★ ``egress`` is the resolved `EgressDecision` (EGRESS-INPROC-1) or ``None`` when enforcement
    is off. It rides the request payload as an additive key; the worker installs it
    process-globally and reports back the mechanism it applied, which lands on the envelope as
    ``egress.mechanism``. Before this, the decision was computed and this branch returned
    without it — the ISOLATED tool was the only one the guard never covered.

    ★ **`run_id` is the PARENT's knowledge and never crosses into the worker** (`CANCEL-REACH-1`
    residual 2, closed 2026-09-15). While the worker runs, this side polls `is_run_cancelled`
    (own session, one read per TTL, never per poll) and on a cancel terminates → kills the
    worker and returns a `cancelled` envelope. That is "terminate strength is a function of the
    isolation class" made real for this class: an in-process tool can only be refused before it
    starts; a subprocess can be killed while it runs. Before this, the claim "hard-killable by
    its isolation class" described a capability nothing invoked — the worker died only to its
    timeout.

    ★ **This NEVER falls back to in-process, and that is the single most important line here.**
    The Nodus adapter deliberately does fall back — a warm-pool failure spills to a fresh
    subprocess — because there both paths provide the *same* guarantee and the fallback is
    strictly better than failing. Here they do not: falling back would run a tool that asked to
    be confined **unconfined**, which is exactly the "gated path that does not actually confine"
    failure this entry exists to prevent. A worker that crashes, times out, or cannot be spawned
    means the tool does not run.

    ★ Authority is evaluated by the caller before this is reached; the worker only executes.
    Re-checking inside would put the decision in the process the boundary distrusts, and calling
    ``execute_tool`` there would recurse.
    """
    import subprocess

    request: dict = {"tool_name": tool_name, "args": args or {}, "user_id": user_id}
    if egress is not None:
        request["egress"] = egress.to_payload()
    cmd = [sys.executable, "-m", "AINDY.agents.tool_worker"]

    # ── EXEC-ENV-BIND-1 phase 3: the tool seam ASKS ──────────────────────────────
    # TOOL-SEAM-ISOLATION-1 moved a declared tool out of the process. It did not narrow what
    # that process can SEE: with no `env=`, the worker inherits the entire server environment —
    # SECRET_KEY, DATABASE_URL, every provider key — and with no `cwd=`, the server's working
    # directory. Isolation was process-level and never visibility-level.
    #
    # ★ A tool declares; the declaration is CLAMPED to `tool_floor()` and can only narrow.
    # ★ The floor is today's behaviour, so an undeclared tool produces NO kwargs and nothing
    #   about its execution changes — the safety of this change rests on that.
    # ★ The scratch directory is held for the subprocess's lifetime and released in the `finally`
    # below — the same shape the guest path uses, and for the same reason: dropping it early
    # would remove the only directory the worker is permitted to treat as its own, mid-run.
    spawn_kwargs, _scratch = _worker_confinement(tool_name)
    # FS-SCOPE-1 phase 2: `cwd` is a location, not a boundary. The decision rides the request
    # and the worker installs it before anything loads (see `fs_guard`).
    fs_decision = _filesystem_decision(tool_name, _scratch.name if _scratch is not None else None)
    if fs_decision is not None:
        request["filesystem"] = fs_decision.to_payload()
    payload = json.dumps(request)
    try:
        proc = _run_worker_or_kill_on_cancel(
            cmd, payload=payload, tool_name=tool_name, run_id=run_id, spawn_kwargs=spawn_kwargs
        )
        if proc is None:
            return _mid_call_outcome({
                "success": False,
                "result": None,
                "error": f"run {run_id} was cancelled; isolated tool {tool_name!r} was killed",
                "failure_class": "cancelled",
                "cancelled": True,
            }, effectful)
    except subprocess.TimeoutExpired:
        logger.error("[AgentTool] %s worker exceeded %ss", tool_name, _TOOL_WORKER_TIMEOUT_S)
        return _mid_call_outcome({
            "success": False,
            "result": None,
            "error": (
                f"tool {tool_name!r} exceeded its {_TOOL_WORKER_TIMEOUT_S}s isolated-execution "
                f"budget. It was NOT retried in-process — it declared isolation."
            ),
            "failure_class": "transient",
        }, effectful)
    except Exception as exc:  # noqa: BLE001 — spawn failure is a refusal, not a fallback
        logger.error("[AgentTool] %s worker could not be started: %s", tool_name, exc)
        return {
            "success": False,
            "result": None,
            "error": (
                f"tool {tool_name!r} declares isolation and its worker could not be started "
                f"({type(exc).__name__}: {exc}). Running it in-process would defeat the "
                f"declaration, so it was refused."
            ),
            "failure_class": "transient",
        }

    finally:
        if _scratch is not None:
            _scratch.cleanup()

    if proc.returncode != 0 or not (proc.stdout or "").strip():
        logger.error(
            "[AgentTool] %s worker exited %s; stderr=%s",
            tool_name,
            proc.returncode,
            (proc.stderr or "")[-400:],
        )
        return _mid_call_outcome({
            "success": False,
            "result": None,
            "error": f"tool {tool_name!r} isolated worker failed (exit {proc.returncode})",
            "failure_class": "transient",
        }, effectful)

    try:
        response = json.loads(proc.stdout)
    except (TypeError, ValueError) as exc:
        return _mid_call_outcome({
            "success": False,
            "result": None,
            "error": f"tool {tool_name!r} worker returned an unreadable response: {exc}",
            "failure_class": "transient",
        }, effectful)

    if not response.get("ok"):
        envelope = {
            "success": False,
            "result": None,
            "error": str(response.get("error") or "failed"),
            "failure_class": _declared_failure_class(response),
        }
    else:
        envelope = {"success": True, "result": response.get("result"), "error": None}
    if egress is not None:
        # The WORKER says what it enforced (DEC-050). A reply with no mechanism is a worker
        # that never saw the decision — reported as `none`, so the gap is on the envelope.
        from AINDY.platform_layer.egress_guard import MECHANISM_NONE

        envelope["egress"] = {
            "mode": egress.mode,
            "mechanism": str(response.get("egress_mechanism") or MECHANISM_NONE),
        }
    if fs_decision is not None:
        # The WORKER says what it enforced; a reply without it is reported `none`.
        envelope["filesystem"] = {
            "mode": fs_decision.mode,
            "mechanism": str(response.get("filesystem_mechanism") or "none"),
        }
    return envelope


def _check_tool_return(tool_name: str, entry: dict, result: Any) -> None:
    """Record whether a tool's return would survive a process boundary (step C1).

    ★ **This measures; it does not reject.** By the time the return is inspected the handler has
    already run and its effect is real. Failing the call here would discard that effect, which is
    strictly worse than passing an awkward value through — the same judgement
    ``SyscallDispatcher`` made on the syscall path ("a ledger failure must never turn that into a
    caller-visible error"), and the two boundaries must not disagree about it.

    ★ **Why it exists at all: it is the gate on step C.** A tool cannot run behind a process
    boundary unless its return marshals — you cannot hand a ``UUID``, a session, or a live object
    across a pipe. All 18 tools that exist already return a dict, and every one is typed
    ``-> dict``, but **nothing enforced it**, so "they all comply" was an assumption. This turns
    it into ``aindy_tool_return_contract_violations_total``: a non-zero count is exactly the list
    of tools that cannot be moved behind that boundary yet.

    ★ A tool that DECLARED an isolation class is logged at ERROR rather than WARNING. It has
    opted into a boundary its return cannot cross, so the mismatch is a defect in that tool
    rather than an observation about an in-process one.
    """
    declared = entry.get("isolation")
    reason = None

    if not isinstance(result, dict):
        reason = "not_a_dict"
    else:
        try:
            json.dumps(result)
        except (TypeError, ValueError):
            reason = "not_json_serializable"

    if reason is None:
        return

    try:
        from AINDY.platform_layer.metrics import tool_return_contract_violations_total

        tool_return_contract_violations_total.labels(
            reason=reason, declared_isolation=str(declared or "none")
        ).inc()
    except Exception:  # pragma: no cover - observability must never affect the effect path
        pass

    log = logger.error if declared else logger.warning
    log(
        "[AgentTool] %s return violates the tool contract (%s, type=%s)%s. The call SUCCEEDED and "
        "its effect stands; this is recorded because such a return cannot cross a process "
        "boundary (TOOL-SEAM-ISOLATION-1 step C).",
        tool_name,
        reason,
        type(result).__name__,
        f" — and this tool declares isolation={declared!r}, so it cannot be confined until fixed"
        if declared
        else "",
    )


def _isolation_refusal(tool_name: str, entry: dict) -> Optional[dict]:
    """Refuse a tool whose declared isolation this host cannot provide (fail-closed).

    Returns an error envelope to return to the caller, or ``None`` to proceed.

    ★ An envelope, not an exception: ``execute_tool``'s contract is ``{success, result, error}``
    and every caller reads it that way. A refusal that raised would be caught by the seam's own
    broad handler and reported as a tool *failure*, which reads to a caller as "the tool broke"
    rather than "this host cannot run it" — the same status-code confusion ``ROUTE-GUARD-1`` was.

    ★ Resolution failure refuses. ``_host_assurance`` reports the weakest class on any error, so
    a broken provider denies a strict declaration rather than admitting it. Failing toward
    refusal is the only safe direction for a boundary check.
    """
    declared = entry.get("isolation")
    if not declared:
        return None

    from AINDY.core.execution_environment import _host_assurance, assurance_rank

    host_class, evidence = _host_assurance()
    if assurance_rank(host_class) >= assurance_rank(declared):
        return None

    logger.warning(
        "[AgentTool] %s REFUSED: declares isolation=%s, host provides %s (%s)",
        tool_name,
        declared,
        host_class,
        evidence,
    )
    return {
        "success": False,
        "result": None,
        "error": (
            f"tool {tool_name!r} requires isolation {declared!r}; this host provides "
            f"{host_class!r}. The tool was not executed."
        ),
        "failure_class": "fatal",
    }


def _tool_idempotency_enabled() -> bool:
    return os.getenv("AINDY_TOOL_IDEMPOTENCY", "").strip().lower() in {"1", "true", "yes"}


def _tool_idempotency_strict_enabled() -> bool:
    """IDEM-13 strict at-most-once on the TOOL seam. **Default ON since 2026-12-07 (DEC-148)** —
    set ``AINDY_TOOL_IDEMPOTENCY_STRICT=0`` (or false/no/off) to opt out.

    On, a concurrent-duplicate loser BLOCKS on the advisory lock until the winner finishes, then
    replays its result — instead of degrading to AT_LEAST_ONCE and running the tool a second time.
    No effect unless the base tool gate is engaged (``AINDY_TOOL_IDEMPOTENCY`` on, an
    ``EXACTLY_ONCE`` tool, PG backend); on SQLite the lock is unsupported and the gate behaves as
    before.

    ★ Why the default moved: a real consumer ran it. Claw on the app server, strict on, 2026-11-30
    → 12-07: every send one `success` ledger row, no `pending` row left behind, the gate counter
    `reserved` only (matching the rows exactly), no ``degraded*``. The contention half was measured
    on the same server 2026-11-29 (IDEM-15, #1017): 25 concurrent sends of one key, one delivery.
    Opt-out stays because a strict loser now WAITS (up to
    ``AINDY_TOOL_IDEMPOTENCY_STRICT_WAIT_SECONDS``) where it used to run immediately.

    ★ Why this exists separately from ``AINDY_SYSCALL_IDEMPOTENCY_STRICT``: FR-27 built the lock
    and wired it into ``syscall_dispatcher`` only, so the path that carries the real effects —
    ``execute_tool``, which is where a first-party consumer's ``EXACTLY_ONCE`` tool lands — had no
    strict mode at all. Measured on a real channel 2026-09-23 (IDEM-13): 5 concurrent sends of one
    key delivered 5 messages against 1 ledger row, `degraded` ×20 over the run.

    Read at call time, never at import — an import-time env read is invisible to behavioural
    tests (the standing rule).
    """
    return os.getenv("AINDY_TOOL_IDEMPOTENCY_STRICT", "").strip().lower() not in {"0", "false", "no", "off"}


def _tool_idempotency_strict_wait_seconds() -> float:
    """How long a loser waits before it gives up and degrades (counted ``degraded_lock_timeout``).

    Default 60s — deliberately LOWER than the syscall path's 300s: a tool call is a single
    external effect with its own timeouts, and a caller blocked behind a wedged winner is worse
    here than an extra delivery. Tune with ``AINDY_TOOL_IDEMPOTENCY_STRICT_WAIT_SECONDS``.
    """
    raw = os.getenv("AINDY_TOOL_IDEMPOTENCY_STRICT_WAIT_SECONDS", "").strip()
    if not raw:
        return 60.0
    try:
        value = float(raw)
    except ValueError:
        return 60.0
    return value if value >= 0 else 60.0


def _count_tool_contract_shortfall() -> None:
    """DEC-089 — an EXACTLY_ONCE tool's effect ended `unknown`."""
    try:
        from AINDY.platform_layer.metrics import effect_contract_shortfall_total

        effect_contract_shortfall_total.labels(guarantee="EXACTLY_ONCE", seam="tool").inc()
    except Exception:  # noqa: BLE001
        pass


def _finalize_tool_effect(db, action_id: str, status: str, result, tool_name: str) -> None:
    """Finalize an EffectRecord best-effort — a ledger failure must never mask the tool
    outcome. On success, cache a JSON-safe result for replay; on failure, cache nothing
    (a ``failed``/left-``pending`` row does not block a later retry)."""
    from AINDY.kernel.effect_ledger import complete_effect_record

    payload = None
    if status == "unknown":
        # DEC-085 — store the outcome so a held replay can return it.
        from AINDY.kernel.syscall_outcome import held_record_payload, unknown as _unknown

        detail = result if isinstance(result, str) else None
        payload = held_record_payload({"result": None}, _unknown(detail=detail))
    elif status == "success":
        try:
            import json as _json

            _json.dumps(result)
            payload = {"result": result}
        except (TypeError, ValueError):
            logger.warning(
                "[AgentTool] %s EXACTLY_ONCE result is not JSON-serializable; "
                "caching empty (replay will return None)",
                tool_name,
            )
            payload = {"result": None}
    try:
        complete_effect_record(db, action_id, status, payload)
    except Exception as exc:
        logger.warning("[AgentTool] %s effect finalize (%s) failed: %s", tool_name, status, exc)


def register_tool_suggestion_provider(provider: Callable) -> Callable:
    """Register a callable that can suggest tools for an optional context snapshot."""
    if provider not in _SUGGESTION_PROVIDERS:
        _SUGGESTION_PROVIDERS.append(provider)
    return provider


from AINDY.kernel.cancellation import is_run_cancelled, note_effect_refused


ARGS_VALIDATION_ENV = "AINDY_TOOL_ARGS_VALIDATION"
ARGS_VALIDATION_MODES = ("off", "warn", "enforce")


def _check_args_schema_shape(name: str, schema: Any) -> None:
    """Refuse a malformed `args_schema` at REGISTRATION (the `on_denial` / `isolation` rule)."""
    if not isinstance(schema, dict):
        raise ValueError(f"register_tool({name!r}): args_schema must be a dict, got {type(schema).__name__}")
    props = schema.get("properties")
    if props is not None and not isinstance(props, dict):
        raise ValueError(f"register_tool({name!r}): args_schema['properties'] must be a dict")
    req = schema.get("required")
    if req is not None and not (isinstance(req, list) and all(isinstance(r, str) for r in req)):
        raise ValueError(f"register_tool({name!r}): args_schema['required'] must be a list of field names")
    if isinstance(props, dict) and isinstance(req, list):
        undeclared = [r for r in req if r not in props]
        if undeclared:
            raise ValueError(
                f"register_tool({name!r}): args_schema requires {undeclared} but does not declare "
                f"them under 'properties' — a required argument the planner is never told about"
            )


def _check_result_schema_shape(name: str, schema: Any, where: str = "result_schema") -> None:
    """Refuse a malformed `result_schema` at REGISTRATION, at every depth the path check walks.

    A malformed nested node would otherwise be read as "declares nothing", i.e. open, and a
    path check the author meant to have would silently never happen.
    """
    if not isinstance(schema, dict):
        raise ValueError(f"register_tool({name!r}): {where} must be a dict, got {type(schema).__name__}")
    props = schema.get("properties")
    if props is not None:
        if not isinstance(props, dict):
            raise ValueError(f"register_tool({name!r}): {where}['properties'] must be a dict")
        for key, sub in props.items():
            _check_result_schema_shape(name, sub, f"{where}.properties.{key}")
    req = schema.get("required")
    if req is not None and not (isinstance(req, list) and all(isinstance(r, str) for r in req)):
        raise ValueError(f"register_tool({name!r}): {where}['required'] must be a list of field names")
    items = schema.get("items")
    if items is not None:
        _check_result_schema_shape(name, items, f"{where}.items")
    extra = schema.get("additionalProperties")
    if extra is not None and not isinstance(extra, (bool, dict)):
        raise ValueError(f"register_tool({name!r}): {where}['additionalProperties'] must be a bool or a schema")
    if isinstance(extra, dict):
        _check_result_schema_shape(name, extra, f"{where}.additionalProperties")


def tool_result_schema(tool_name: str) -> Optional[dict]:
    """The declared result contract of a registered tool, or None (FR-48)."""
    entry = TOOL_REGISTRY.get(tool_name)
    schema = entry.get("result_schema") if isinstance(entry, dict) else None
    return dict(schema) if isinstance(schema, dict) else None


def tool_args_schema(tool_name: str) -> Optional[dict]:
    """The declared argument contract of a registered tool, or None (FR-33)."""
    entry = TOOL_REGISTRY.get(tool_name)
    schema = entry.get("args_schema") if isinstance(entry, dict) else None
    return dict(schema) if isinstance(schema, dict) else None


def args_validation_mode() -> str:
    """``off`` | ``warn`` (default) | ``enforce``; an unrecognised value is ``warn``."""
    raw = (os.getenv(ARGS_VALIDATION_ENV) or "warn").strip().lower()
    return raw if raw in ARGS_VALIDATION_MODES else "warn"


def validate_tool_args(tool_name: str, args: Any) -> list[str]:
    """Errors from checking ``args`` against the tool's declared schema; empty = valid / undeclared."""
    schema = tool_args_schema(tool_name)
    if not schema:
        return []
    from AINDY.kernel.syscall_versioning import validate_payload

    payload = args if isinstance(args, dict) else {}
    errors = validate_payload(schema, payload)
    if not isinstance(args, dict) and args is not None:
        errors = [f"args must be an object, got {type(args).__name__}"] + errors
    return errors


def _count_args_validation(tool_name: str, outcome: str, mode: str, count: int = 1) -> None:
    try:
        from AINDY.platform_layer.metrics import tool_args_validation_total

        tool_args_validation_total.labels(tool=tool_name, outcome=outcome, mode=mode).inc(count)
    except Exception:  # noqa: BLE001 — observability never decides
        pass


_ARGS_VALIDATION_WARN_MESSAGE = (
    "[AgentTool] %s args do not match its declared schema (mode=warn, dispatching anyway): %s"
)

#: FR-40 — the errors the ledger keeps per tool. Past the cap only the COUNT grows; the
#: parent's WARNING says how many were dropped. Same shape as DEC-045's LLM ledger cap.
ARGS_VALIDATION_LEDGER_MAX_ENV = "AINDY_TOOL_ARGS_VALIDATION_LEDGER_MAX"
_ARGS_VALIDATION_LEDGER_MAX_DEFAULT = 32


def args_validation_ledger_max() -> int:
    raw = os.getenv(ARGS_VALIDATION_LEDGER_MAX_ENV, "").strip()
    if raw.isdigit() and int(raw) >= 0:
        return int(raw)
    return _ARGS_VALIDATION_LEDGER_MAX_DEFAULT


class ArgsValidationLedger:
    """FR-40 — what `execute_tool` observed about declared-args validation, per tool, in a
    process whose counters and log never reach the api (the nodus_vm pool worker).

    The worker's `/metrics` is not the api's, and the pool opens it with `stderr=DEVNULL`, so
    under `warn` the recipe "watch `outcome=invalid` read zero, then `enforce`" had no witness
    on that backend. The ledger rides the worker reply as `args_validation` (the fifth deferred
    collection, beside `llm_usage`) and the parent records it: counter samples under the api's
    registry and the `warn` WARNING re-emitted there. Deferral REPLACES observation in the
    worker (DEC-041): nothing is counted twice.
    """

    def __init__(self, max_errors: Optional[int] = None) -> None:
        self.max_errors = args_validation_ledger_max() if max_errors is None else int(max_errors)
        self.tools: dict[str, dict[str, Any]] = {}

    def record(self, tool_name: str, outcome: str, mode: str, errors: Optional[list[str]] = None) -> None:
        row = self.tools.setdefault(
            tool_name, {"valid": 0, "invalid": 0, "mode": mode, "errors": [], "dropped_errors": 0}
        )
        row["mode"] = mode
        row[outcome] = int(row.get(outcome, 0)) + 1
        for err in errors or []:
            if len(row["errors"]) < self.max_errors:
                row["errors"].append(str(err))
            else:
                row["dropped_errors"] += 1

    def as_dict(self) -> dict[str, Any]:
        return {"tools": {name: dict(row, errors=list(row["errors"])) for name, row in self.tools.items()}}


_DEFERRED_ARGS_VALIDATION: ContextVar[Optional[ArgsValidationLedger]] = ContextVar(
    "aindy_tool_args_validation_deferral", default=None
)


@contextmanager
def args_validation_deferral_scope(max_errors: Optional[int] = None) -> Iterator[ArgsValidationLedger]:
    """Defer every validation observation inside the block into a ledger the caller ships."""
    ledger = ArgsValidationLedger(max_errors=max_errors)
    token = _DEFERRED_ARGS_VALIDATION.set(ledger)
    try:
        yield ledger
    finally:
        _DEFERRED_ARGS_VALIDATION.reset(token)


def _observe_args_validation(
    tool_name: str, outcome: str, mode: str, errors: Optional[list[str]] = None
) -> None:
    """Count (and under `warn`, log) a validation outcome — HERE, or into the deferral ledger
    when one is active, never both (FR-40, DEC-041)."""
    ledger = _DEFERRED_ARGS_VALIDATION.get()
    if ledger is not None:
        ledger.record(tool_name, outcome, mode, errors)
        return
    _count_args_validation(tool_name, outcome, mode)
    if outcome == "invalid" and mode == "warn":
        logger.warning(_ARGS_VALIDATION_WARN_MESSAGE, tool_name, "; ".join(errors or []))


def apply_deferred_args_validation(ledger: Any, *, origin: str = "worker") -> int:
    """Record a shipped ledger in THIS process: counter samples plus the `warn` WARNING the
    worker could not deliver. Returns the number of tools recorded. Never raises."""
    if not isinstance(ledger, dict):
        return 0
    count = 0
    try:
        for tool_name, row in dict(ledger.get("tools") or {}).items():
            if not isinstance(row, dict):
                continue
            mode = str(row.get("mode") or "off")
            valid = int(row.get("valid") or 0)
            invalid = int(row.get("invalid") or 0)
            if valid:
                _count_args_validation(str(tool_name), "valid", mode, valid)
            if invalid:
                _count_args_validation(str(tool_name), "invalid", mode, invalid)
                if mode == "warn":
                    errors = [str(e) for e in (row.get("errors") or [])]
                    dropped = int(row.get("dropped_errors") or 0)
                    if dropped:
                        errors.append(f"(+{dropped} more not carried)")
                    logger.warning(
                        _ARGS_VALIDATION_WARN_MESSAGE + " [%d call(s), observed in the %s]",
                        tool_name, "; ".join(errors), invalid, origin,
                    )
            count += 1
    except Exception as exc:  # noqa: BLE001 — accounting must not fail an execution that produced a result
        logger.debug("[AgentTool] deferred args validation not applied: %s", exc)
    return count


def _declared_failure_class(source: Any) -> Optional[str]:
    """RETRY-CLASSIFY-1 — the class a tool or its worker DECLARED for its own failure, if any.

    A worker response is a dict that may carry ``failure_class``; an exception may carry one as
    an attribute. ``None`` means the site did not decide and the fallback table will — the key
    is still present so the census can see this return was considered, not forgotten.
    """
    from AINDY.core.retry_policy import FAILURE_CLASSES

    if isinstance(source, dict):
        value = source.get("failure_class")
    else:
        value = getattr(source, "failure_class", None)
    return value if isinstance(value, str) and value in FAILURE_CLASSES else None


def tool_effect_scope(run_id, step_index: int | None = None) -> str:
    """The idempotency scope of one tool call: the run, narrowed to the step when it is known.

    IDEM-14 / DEC-076. Scoped to the run alone, two steps of one plan that call the same
    `EXACTLY_ONCE` tool with identical args shared an `action_id`, so the second step REPLAYED the
    first and its effect never happened. A retry of one step (same run, same step, same args) still
    maps to one key and still replays; that is the at-most-once the gate exists for.
    """
    if step_index is None:
        return str(run_id)
    return f"{run_id}#step:{int(step_index)}"


def execute_tool(
    tool_name: str,
    args: dict,
    user_id: str,
    db,
    run_id: str = None,
    execution_token: dict = None,
    step_index: int | None = None,
) -> dict:
    """Execute a registered tool by name and return a normalized result.

    ``step_index`` is the plan's tool-step index when the caller is an agent backend. It scopes
    the idempotency key to ONE step of the run (IDEM-14, DEC-076). Callers with no step (syscalls,
    MCP, extensions, direct calls) omit it and keep the run scope.

    Effects written while the tool runs are attributed to ``run_id`` (DEC-108), which is what lets
    ``sys.v1.agent.undo`` find them.
    """
    from AINDY.kernel.effect_ledger import effect_run_scope

    with effect_run_scope(run_id):
        return _execute_tool_for_run(
            tool_name, args, user_id, db,
            run_id=run_id, execution_token=execution_token, step_index=step_index,
        )


def _execute_tool_for_run(
    tool_name: str,
    args: dict,
    user_id: str,
    db,
    run_id: str = None,
    execution_token: dict = None,
    step_index: int | None = None,
) -> dict:
    """The body of ``execute_tool``, inside the run's effect attribution."""
    _ensure_tools_loaded()
    entry = TOOL_REGISTRY.get(tool_name)
    if not entry:
        return {
            "success": False,
            "result": None,
            "error": f"Tool '{tool_name}' not found in registry",
            "failure_class": "not_found",
        }
    if run_id and execution_token is None:
        return {
            "success": False,
            "result": None,
            "error": "capability token is required for agent run tool execution",
            "failure_class": "permission",
        }
    # AGENT-HARDEN-9 — capabilities the tool may resolve secrets under (from the token).
    _scoped_caps: list = []
    _egress_domains: set = set()  # MEB-2b — socket-level allowlist for this tool's caps
    if execution_token is not None:
        if not run_id:
            return {
                "success": False,
                "result": None,
                "error": "run_id is required when execution_token is supplied",
                "failure_class": "invalid",
            }
    # FR-33 — the declared argument contract, checked BEFORE dispatch (and before any
    # capability event is emitted for a call that was malformed to begin with). A bad plan
    # fails here as `invalid`, not inside a domain handler with a domain message, after approval.
    _args_errors = validate_tool_args(tool_name, args)
    if _args_errors:
        _mode = args_validation_mode()
        # FR-40 — counted and (under `warn`) logged here, OR deferred onto the worker reply when
        # this process is a nodus_vm pool worker whose counters and log never reach the api.
        _observe_args_validation(tool_name, "invalid", _mode, _args_errors)
        if _mode == "enforce":
            return {
                "success": False,
                "result": None,
                "error": f"tool {tool_name!r} args do not match its declared schema: " + "; ".join(_args_errors),
                "failure_class": "invalid",
            }
    elif tool_args_schema(tool_name):
        _observe_args_validation(tool_name, "valid", args_validation_mode())
    # AUDIT-CORRELATION-1 (DEC-052) — decide whether the effect ledger will engage, and what its
    # key is, BEFORE the admission event below, so `capability.allowed` can name the ledger row.
    # `compute_action_id` is pure (a hash of tool, args, run scope); the ledger itself is still
    # consulted where it always was, after the checks. Hoisting the value keeps the event order
    # unchanged — moving the event below the gate would have silenced admission on a replay.
    from AINDY.kernel.effect_ledger import durable_effects_active

    _durable = durable_effects_active()
    _guarantee = str(entry.get("execution_guarantee", "AT_LEAST_ONCE")).upper()
    # DEC-089 — AT_MOST_ONCE engages the gate whatever AINDY_TOOL_IDEMPOTENCY says, and never
    # degrades: it always takes the strict lock and refuses rather than running a second time.
    from AINDY.kernel.syscall_registry import AT_MOST_ONCE, GATED_GUARANTEES

    _at_most_once = _guarantee == AT_MOST_ONCE
    _idempotent = (
        (_guarantee in GATED_GUARANTEES or _durable)
        and bool(run_id)
        and (_tool_idempotency_enabled() or _durable or _at_most_once)
    )
    _action_id = None
    if _idempotent:
        from AINDY.core.execution_gate import compute_action_id

        _action_id = compute_action_id(
            action_type=tool_name, input_payload=args or {}, scope=tool_effect_scope(run_id, step_index)
        )
    if execution_token is not None:
        try:
            from AINDY.agents.capability_service import check_tool_capability

            capability_check = check_tool_capability(
                token=execution_token,
                run_id=run_id,
                user_id=user_id,
                tool_name=tool_name,
            )
            if not capability_check["ok"]:
                queue_system_event(
                    db=db,
                    event_type="capability.denied",
                    user_id=user_id,
                    trace_id=str(run_id),
                    payload={
                        "run_id": str(run_id),
                        "tool_name": tool_name,
                        "error": capability_check["error"],
                        "allowed_capabilities": capability_check.get("allowed_capabilities", []),
                        "granted_tools": capability_check.get("granted_tools", []),
                    },
                    required=True,
                )
                _refused = {
                    "success": False,
                    "result": None,
                    "error": capability_check["error"],
                    # AUTHORITY-LIFETIME-1 — a terminal run's refusal carries its own class
                    # (`cancelled` keeps CANCEL-REACH-1's envelope); everything else is permission.
                    "failure_class": capability_check.get("failure_class") or "permission",
                }
                if capability_check.get("cancelled"):
                    _refused["cancelled"] = True
                return _refused
            queue_system_event(
                db=db,
                event_type="capability.allowed",
                user_id=user_id,
                trace_id=str(run_id),
                payload={
                    "run_id": str(run_id),
                    "tool_name": tool_name,
                    "allowed_capabilities": capability_check.get("allowed_capabilities", []),
                    "granted_tools": capability_check.get("granted_tools", []),
                    # AUDIT-CORRELATION-1 — the ledger row this admission leads to (None when
                    # the gate will not engage); the mirror of `syscall.executed.action_id`.
                    "action_id": _action_id,
                },
                required=True,
            )
            _scoped_caps = list(capability_check.get("allowed_capabilities", []) or [])

            # AGENT-HARDEN-8 — declarative per-capability policy (recipient / domain
            # egress allowlists). Vacuous unless a policy is registered for one of the
            # tool's required capabilities, so no behavior change until opted in.
            from AINDY.agents.capability_policy import (
                enforce_capability_policy,
                enforce_capability_rate,
                get_capability_policy,
                has_capability_policies,
            )

            if has_capability_policies():
                from AINDY.agents.capability_service import _get_capabilities_for_tool

                _tool_caps = _get_capabilities_for_tool(tool_name)
                # MEB-2b — collect the domain allowlist for socket-level egress enforcement
                # (applied around the fn call below when AINDY_EGRESS_ENFORCEMENT is on).
                for _c in _tool_caps:
                    _pol = get_capability_policy(_c)
                    if _pol is not None and _pol.domains:
                        _egress_domains.update(_pol.domains)

                def _deny_policy(result):
                    queue_system_event(
                        db=db,
                        event_type="capability.policy_denied",
                        user_id=user_id,
                        trace_id=str(run_id),
                        payload={
                            "run_id": str(run_id),
                            "tool_name": tool_name,
                            "violations": result["violations"],
                        },
                        required=True,
                    )

                policy_result = enforce_capability_policy(_tool_caps, args)
                if not policy_result["allowed"]:
                    _deny_policy(policy_result)
                    first = policy_result["violations"][0]
                    return {
                        "success": False,
                        "result": None,
                        "error": (
                            f"capability policy violation: {first['kind']} "
                            f"{first['value']!r} not allowed by capability "
                            f"'{first['capability']}'"
                        ),
                        "failure_class": "permission",
                    }

                # Rate limits are checked last (they increment a counter, so only
                # otherwise-permitted calls count toward the window).
                rate_result = enforce_capability_rate(_tool_caps, scope=str(user_id))
                if not rate_result["allowed"]:
                    _deny_policy(rate_result)
                    first = rate_result["violations"][0]
                    return {
                        "success": False,
                        "result": None,
                        "error": (
                            f"capability rate limit exceeded: '{first['capability']}' "
                            f"over {first['limit']}/{first['window_secs']}s"
                        ),
                        "failure_class": "transient",
                    }
        except Exception as exc:
            logger.warning("[AgentTool] %s capability check failed: %s", tool_name, exc)
            return {
                "success": False,
                "result": None,
                "error": "capability enforcement failed",
                "failure_class": "fatal",
            }
    # MEB-0 — tool-path effect boundary (idempotency). Doubly-gated and opt-in: the global
    # AINDY_TOOL_IDEMPOTENCY flag AND a per-tool execution_guarantee of EXACTLY_ONCE, with a
    # stable run scope. Default AT_LEAST_ONCE = current behavior (no dedup). Keys only on
    # EffectRecord.action_id (text) — never the ExecutionUnit UUID — so it sidesteps the
    # #157 lookup path. See docs/design/MEDIATED_EFFECT_BOUNDARY_PROGRAM.md (MEB-0).
    # DUR-2 — a continued run's per-run at-most-once signal engages the gate for ANY tool
    # (declaration-free), independent of the tool's guarantee + AINDY_TOOL_IDEMPOTENCY.
    # IDEM-13 — strict at-most-once on the tool seam. The lock is taken BEFORE the reserve and
    # held across reserve -> tool -> complete, so a loser blocks until the winner's row is
    # `success` and then replays it. Without it, `_resolve_existing_row` sees a live `pending`
    # row and returns "go ahead" (counted `degraded`) — which is every concurrent caller
    # executing, measured as C deliveries for C callers on a real channel.
    _effect_lock = None
    if _idempotent and (_tool_idempotency_strict_enabled() or _at_most_once):
        from AINDY.kernel.effect_ledger import acquire_effect_lock, count_gate_outcome

        try:
            _lock_state, _effect_lock = acquire_effect_lock(
                db, _action_id, wait_seconds=_tool_idempotency_strict_wait_seconds(),
            )
        except Exception as _lock_exc:  # noqa: BLE001 — a lock failure degrades, never blocks
            logger.warning("[AgentTool] %s strict lock failed (%s); proceeding AT_LEAST_ONCE",
                           tool_name, _lock_exc)
            _lock_state, _effect_lock = "error", None
            # IDEM-15 — a lock that could not be taken is the gate's machinery failing: count it
            # ONCE as `degraded_gate_error` and run without the ledger, exactly as the syscall
            # dispatcher does on the same failure (and as this function already does when the
            # ledger read fails). Before, the caller went on to meet the winner's `pending` row and
            # was counted `degraded` — the label for ordinary contention — so a starved pool read
            # as traffic; and it wrote ledger rows on that starved pool, where a success finalize
            # could fail and strand the row `pending`.
            if not _at_most_once:
                count_gate_outcome("degraded_gate_error")
                _idempotent = False
        if _at_most_once and _lock_state in ("timeout", "error"):
            # DEC-089 — never degrade: refuse. Nothing was dispatched, so a retry is safe.
            count_gate_outcome("refused_at_most_once")
            return {
                "success": False, "result": None,
                "error": (f"AT_MOST_ONCE tool {tool_name!r} refused: its effect lock could not be "
                          f"taken ({_lock_state}); it was not dispatched"),
                "failure_class": "transient",
            }
        if _lock_state == "timeout":
            # An honest degrade, and a DIFFERENT signal from contention: the winner is slower
            # than the wait ceiling.
            count_gate_outcome("degraded_lock_timeout")
            logger.warning(
                "[AgentTool] %s strict idempotency lock timed out after %ss; proceeding "
                "AT_LEAST_ONCE", tool_name, _tool_idempotency_strict_wait_seconds(),
            )
    if _idempotent:
        import contextlib

        from AINDY.kernel.effect_ledger import resolve_effect_record, unlinked_effect_scope

        # DEC-108 — a tool that wraps a syscall records its effect on the syscall's row.
        _link_scope = unlinked_effect_scope() if entry.get("effect_syscall") else contextlib.nullcontext()
        try:
            with _link_scope:
                _already, _cached = resolve_effect_record(
                    db, _action_id, tool_name, args or {},
                    # MEB-3b — attribute the effect to the caller (tenant_id == user_id).
                    tenant_id=str(user_id) if user_id else None,
                )
        except Exception as exc:
            if _at_most_once:
                # DEC-089 — an unguarded run could be the second one: refuse instead.
                if _effect_lock is not None:
                    _effect_lock.release()
                logger.warning("[AgentTool] %s AT_MOST_ONCE gate failed; refusing: %s", tool_name, exc)
                return {
                    "success": False, "result": None,
                    "error": f"AT_MOST_ONCE tool {tool_name!r} refused: the effect gate failed; not dispatched",
                    "failure_class": "transient",
                }
            # A ledger failure must not block the tool — degrade to AT_LEAST_ONCE.
            logger.warning("[AgentTool] %s effect resolve failed; running unguarded: %s", tool_name, exc)
            _already, _cached, _idempotent = False, None, False
        else:
            from AINDY.kernel.effect_ledger import DEGRADED as _DEGRADED

            if not _already and _cached is _DEGRADED and _at_most_once:
                # DEC-089 — a live concurrent call holds the slot: refuse, do not run alongside it.
                if _effect_lock is not None:
                    _effect_lock.release()
                return {
                    "success": False, "result": None,
                    "error": (f"AT_MOST_ONCE tool {tool_name!r} refused: a concurrent call is "
                              f"dispatching this effect; not dispatched again"),
                    "failure_class": "transient",
                }
            if _already:
                # the winner already completed: replay, and drop the lock on the way out (this
                # return is BEFORE the try/finally below, so it must release for itself)
                if _effect_lock is not None:
                    _effect_lock.release()
                from AINDY.kernel.syscall_outcome import HeldOutcome

                if isinstance(_cached, HeldOutcome):
                    # DEC-085 / DEC-086 — held, not replayed as a success and not re-run.
                    return {
                        "success": False,
                        "result": None,
                        "error": (
                            f"tool {tool_name!r}: this effect's earlier outcome is "
                            f"{_cached.status}; it is held, not re-run"
                            + (" (reconciliation required)" if _cached.reconcile_required else "")
                        ),
                        "failure_class": "unknown" if _cached.status == "unknown" else "fatal",
                        "idempotent_replay": True,
                        "outcome": _cached.envelope_outcome(),
                    }
                return {
                    "success": True,
                    "result": (_cached or {}).get("result") if isinstance(_cached, dict) else None,
                    "error": None,
                    "idempotent_replay": True,
                }
    # MEB-2b — socket-level egress chokepoint. When AINDY_EGRESS_ENFORCEMENT is on, enforce the
    # allowlist at DNS resolution for the duration of the tool call — catching runtime-built
    # URLs that MEB-2a's static arg-string inspection misses. Inert otherwise.
    #
    # ★ EGRESS-INPROC-1 (DEC-048): the decision `(mode, domains)` is resolved ONCE, HERE, from
    # the capability policies' domains and the tool's effective `authority.network` — and it is
    # resolved BEFORE the isolation branch below. It used to be a context manager entered
    # around the in-process call only; the isolated branch returned above that `with`, so the
    # tool the runtime distrusted enough to move out of process was the one tool the guard
    # never covered. Now the in-process branch scopes it and the worker installs it
    # process-globally from its payload; each reports the mechanism it applied.
    _egress_decision = None
    _egress_mechanism = None
    from AINDY.platform_layer.egress_guard import egress_enforcement_enabled

    if egress_enforcement_enabled():
        from AINDY.platform_layer.egress_guard import MECHANISM_NONE, MECHANISM_SOCKET_GUARD, resolve_egress_decision

        _egress_decision = resolve_egress_decision(_tool_network_mode(entry), _egress_domains)
        _egress_mechanism = MECHANISM_SOCKET_GUARD if _egress_decision.enforces else MECHANISM_NONE
    try:
        # AGENT-HARDEN-9 — a tool that calls resolve_secret(name) during execution is
        # gated by the run's granted capabilities via this ambient scope; the secret
        # is consumed inside the tool and never returned to the script.
        from AINDY.platform_layer.secret_broker import capability_scope
        from AINDY.agents.tool_session import RevocableToolSession

        # TOOL-SEAM-ISOLATION-1 step A — hand the tool a REVOCABLE HANDLE, not the live session.
        #
        # The Linux fd model: pass an opaque handle across a trust boundary, resolved through a
        # table you can validate and revoke — never a direct pointer. `execute_tool` already
        # resolves the tool by NAME through TOOL_REGISTRY (handle-shaped, correct) and then
        # handed over a live SQLAlchemy Session, which cannot be validated, revoked mid-call or
        # narrowed. Every authority check above was advisory with respect to that one argument.
        #
        # ★ Measured before changing it: of the 18 tool functions that exist (3 here, 15 in
        # aindy-apps-monolith), 18 take `db` and 0 reference `db.<anything>`. Pure ambient
        # authority with zero utility — so this narrowing breaks nothing that exists. Same
        # evidence GUEST-CONFINE-1 gathered before denying its three capabilities.
        #
        # ★ The runtime keeps the REAL session: _finalize_tool_effect runs after the tool
        # returns and needs it, and revoke() deliberately does not close it — closing a
        # request-shared session out from under its owner is RT-MEMTXN-LEAK-1.
        #
        # ★ This narrows ONE ARGUMENT. It does not bound the process: a tool can still import
        # os, spawn a thread, or open a socket. Do not read this as the entry being closed.
        # TOOL-SEAM-ISOLATION-1 step C2 — a tool that declared isolation runs OUT OF PROCESS.
        # Placed after the refusal below? No: refusal must come first, because a tool whose class
        # the host cannot meet must not be spawned at all. See the ordering immediately below.
        # TOOL-SEAM-ISOLATION-1 step B — refuse before doing anything, if the tool declared an
        # isolation class this host cannot provide. Placed here, after the authority checks and
        # before the handle is minted, so a refused tool touches nothing at all.
        _refusal = _isolation_refusal(tool_name, entry)
        if _refusal is not None:
            if _idempotent:
                _finalize_tool_effect(db, _action_id, "failed", None, tool_name)
            return _refusal

        # ── CANCEL-REACH-1: observe cancellation BEFORE the effect, not after ────
        # `sys.v1.agent.cancel` commits a terminal status in a separate session, and the Nodus
        # chain only checked it between SEGMENTS — so every remaining tool in the current
        # segment ran to completion. Checking here narrows that to effect granularity.
        #
        # ★ Cooperative for an in-process tool: one already running is not interrupted, the NEXT
        # one is refused. For an ISOLATED tool the parent also polls while the worker runs and
        # kills it (`_run_worker_or_kill_on_cancel`) — terminate strength is a function of the
        # isolation class, and this is the class where it can be more than a refusal.
        #
        # ★ Placed after the effect-ledger reservation, so a refusal cannot leave a reserved
        # effect that never resolves — and BEFORE the isolated branch, which used to return
        # above this check, so a cancelled run's isolated tool was spawned regardless
        # (`CANCEL-REACH-1` residual 2; closed 2026-09-15).
        if is_run_cancelled(run_id):
            note_effect_refused(surface="tool")
            logger.info(
                "[AgentTool] %s refused — run %s is cancelled", tool_name, run_id
            )
            if _idempotent:
                _finalize_tool_effect(db, _action_id, "failed", None, tool_name)
            return {
                "success": False,
                "result": None,
                "error": f"run {run_id} was cancelled; tool {tool_name!r} not executed",
                "failure_class": "cancelled",
                "cancelled": True,
            }

        # ★ After the refusal, before the in-process handle: a declared tool never reaches the
        # in-process path at all. The result still goes through the effect ledger and the return
        # contract check below, so a confined tool is accounted for exactly like a local one.
        # OTEL-GENAI-SEMCONV-1 — `execute_tool {tool}` brackets the actual invocation on BOTH
        # branches; a refusal above is an error envelope the caller already sees (and the
        # `syscall.*` span records refusals at the dispatcher), so it gets no span of its own.
        from AINDY.platform_layer.genai_telemetry import tool_operation

        with tool_operation(tool_name=tool_name, run_id=run_id) as _tool_span:
            if _egress_decision is not None:
                _tool_span.set_attribute("aindy.egress.mode", _egress_decision.mode)
            if entry.get("isolation") and _tool_isolation_enforced():
                _isolated = _run_tool_out_of_process(
                    tool_name, args or {}, user_id, run_id=run_id, egress=_egress_decision,
                    effectful=_guarantee in GATED_GUARANTEES,  # DEC-088
                )
                if _egress_decision is not None:
                    _tool_span.set_attribute(
                        "aindy.egress.mechanism", (_isolated.get("egress") or {}).get("mechanism")
                    )
                if _idempotent:
                    _iso_unknown = (not _isolated.get("success")
                                    and _isolated.get("failure_class") == "unknown")
                    _finalize_tool_effect(
                        db,
                        _action_id,
                        "success" if _isolated.get("success") else "unknown" if _iso_unknown else "failed",
                        # an unknown records its reason as the detail; a success caches its result
                        _isolated.get("error") if _iso_unknown else _isolated.get("result"),
                        tool_name,
                    )
                    if _iso_unknown and _guarantee == "EXACTLY_ONCE":
                        _count_tool_contract_shortfall()
                if _isolated.get("success"):
                    _check_tool_return(tool_name, entry, _isolated.get("result"))
                _tool_span.outcome(_isolated)
                return _isolated
            _tool_db = RevocableToolSession(db, tool_name=tool_name)
            from AINDY.platform_layer.egress_guard import egress_decision_scope

            try:
                with egress_decision_scope(_egress_decision), capability_scope(_scoped_caps):
                    result = entry["fn"](args=args, user_id=user_id, db=_tool_db)
            finally:
                _tool_db.revoke()
            _check_tool_return(tool_name, entry, result)
            if _idempotent:
                _finalize_tool_effect(db, _action_id, "success", result, tool_name)
            _outcome = {"success": True, "result": result, "error": None}
            if _egress_decision is not None:
                _outcome["egress"] = {"mode": _egress_decision.mode, "mechanism": _egress_mechanism}
                _tool_span.set_attribute("aindy.egress.mechanism", _egress_mechanism)
            _tool_span.outcome(_outcome)
            return _outcome
    except Exception as exc:
        logger.warning("[AgentTool] %s failed: %s", tool_name, exc)
        _class = _declared_failure_class(exc)
        if _idempotent:
            # DEC-085 — a tool that raised EffectOutcomeUnknown dispatched an effect it did not
            # observe. `failed` would make the slot reclaimable and a retry would re-run it.
            if _class == "unknown":
                _finalize_tool_effect(db, _action_id, "unknown", str(exc), tool_name)
                if _guarantee == "EXACTLY_ONCE":
                    _count_tool_contract_shortfall()
            else:
                _finalize_tool_effect(db, _action_id, "failed", None, tool_name)
        return {"success": False, "result": None, "error": str(exc), "failure_class": _class}
    finally:
        # IDEM-13 — released after the ledger row reached a terminal status on EVERY exit, so a
        # waiting loser wakes to `success` (replay) rather than to the `pending` row it would
        # have degraded past. release() is idempotent and closes its own connection.
        if _effect_lock is not None:
            _effect_lock.release()


def get_tool_risk(tool_name: str) -> str:
    """Return risk level of a registered tool, or 'high' if unknown."""
    _ensure_tools_loaded()
    entry = TOOL_REGISTRY.get(tool_name)
    return entry["risk"] if entry else "high"


def suggest_tools(
    suggestion_context: dict | None = None,
    user_id: str = None,
    db=None,
    **legacy_kwargs,
) -> list:
    """Return tool suggestions from registered providers.

    The runtime treats the suggestion context as opaque. App-owned providers may
    interpret it however they choose, or may derive their own context from
    plugin-owned jobs and services when it is absent.
    """
    _ensure_tools_loaded()
    if suggestion_context is None and "kpi_snapshot" in legacy_kwargs:
        suggestion_context = legacy_kwargs["kpi_snapshot"]
    sanitized_context = sanitize_extension_context(suggestion_context or {})
    for provider in tuple(_SUGGESTION_PROVIDERS):
        try:
            suggestions = provider(
                suggestion_context=sanitized_context,
                user_id=user_id,
            )
        except TypeError:
            suggestions = provider(kpi_snapshot=sanitized_context, user_id=user_id)
        except Exception as exc:
            logger.warning("[AgentTools] suggestion provider failed: %s", exc)
            continue
        if suggestions:
            return suggestions[:3]
    return []
