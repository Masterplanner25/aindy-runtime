"""The limit a scoped credential puts on the scripts it starts (DEC-161).

An API key or an MCP grant is held to its scopes on the routes it calls. A Nodus script it starts
makes its own calls, from another process, so the scopes have to travel with the work:

* the door sets the limit: ``get_current_user`` records it on the request and the request pipeline
  binds it for the handler; the MCP server binds it per call;
* ``NodusRuntimeAdapter`` puts it in the worker payload, and the worker binds it again, so a script
  started by a script is held to it too;
* the worker's host functions check it: ``sys()``, the memory functions and native events;
* a flow run, a background job and a schedule each record it in their ``caller_limit`` column, and
  whatever picks the record up later binds what it says (`bind_recorded_limit`).

No limit (``None``) means the work was not started by a scoped credential: a signed-in session, the
single configured MCP identity, or trusted in-process code. Those are unchanged.

It is never read from flow state or from a payload the caller writes.
"""
from __future__ import annotations

import contextlib
import contextvars
import logging
import os
from dataclasses import dataclass
from typing import Any, Iterator, Optional

from AINDY.auth.api_key_auth import key_scopes_authorize

logger = logging.getLogger(__name__)

_REQUEST_ATTR = "caller_limit"


@dataclass(frozen=True)
class CallerLimit:
    scopes: frozenset[str]
    #: An MCP OAuth grant: a scope naming the capability exactly also authorizes it (DEC-130).
    exact_capability: bool = False

    def allows(self, capability: str | None) -> bool:
        return key_scopes_authorize(capability, self.scopes, exact_capability=self.exact_capability)

    def to_payload(self) -> dict[str, Any]:
        return {"scopes": sorted(self.scopes), "exact_capability": self.exact_capability}


def caller_limit_enabled() -> bool:
    """``AINDY_SCRIPT_CALLER_LIMIT``: on unless set to ``0/false/no/off``."""
    return os.getenv("AINDY_SCRIPT_CALLER_LIMIT", "").strip().lower() not in {"0", "false", "no", "off"}


def limit_from_payload(raw: Any) -> Optional[CallerLimit]:
    """Rebuild a limit that crossed a process boundary. Anything present but unreadable allows
    nothing: only an absent limit means "not limited"."""
    if raw is None:
        return None
    try:
        return CallerLimit(frozenset(str(s) for s in raw["scopes"]), bool(raw.get("exact_capability")))
    except Exception:
        logger.error("[caller_limit] unreadable limit; allowing nothing")
        return CallerLimit(frozenset())


_current: contextvars.ContextVar[Optional[CallerLimit]] = contextvars.ContextVar(
    "aindy_caller_limit", default=None
)


def current_caller_limit() -> Optional[CallerLimit]:
    return _current.get()


@contextlib.contextmanager
def caller_limit_scope(limit: Optional[CallerLimit]) -> Iterator[None]:
    """Bind ``limit`` for the block. ``None`` leaves an enclosing limit in force."""
    if limit is None:
        yield
        return
    token = _current.set(limit)
    try:
        yield
    finally:
        _current.reset(token)


def limit_to_record() -> Optional[dict[str, Any]]:
    """What a new flow run, job or schedule stores: the limit in force, or None."""
    limit = _current.get()
    return limit.to_payload() if limit is not None else None


def bind_recorded_limit(raw: Any) -> contextvars.Token:
    """Bind exactly what a record says, **including no limit**. Pair with `reset_caller_limit`.

    Unlike `caller_limit_scope`, None replaces an enclosing limit: whoever wakes a parked run (an
    event sent with a scoped key) must not lend it their limit, any more than their authority.
    """
    return _current.set(limit_from_payload(raw) if caller_limit_enabled() else None)


def reset_caller_limit(token: contextvars.Token) -> None:
    _current.reset(token)


def record_on_request(connection: Any, principal: dict) -> None:
    """Remember an API key's scopes on its request, for the pipeline to bind.

    On the request, not in a contextvar: FastAPI runs a sync dependency in a copied context.
    """
    if connection is None or principal.get("auth_type") != "api_key" or not caller_limit_enabled():
        return
    setattr(
        connection.state, _REQUEST_ATTR, CallerLimit(frozenset(principal.get("api_key_scopes") or ()))
    )


def limit_of_request(connection: Any) -> Optional[CallerLimit]:
    limit = getattr(getattr(connection, "state", None), _REQUEST_ATTR, None)
    return limit if isinstance(limit, CallerLimit) else None


def require_capability(capability: str, operation: str) -> None:
    """Raise when the current limit does not allow ``capability``. For a worker host function with
    no result envelope to refuse in; raising ends the script with this message."""
    limit = _current.get()
    if limit is not None and not limit.allows(capability):
        raise PermissionError(refusal_message(capability, operation, limit))


def refusal_message(capability: str | None, operation: str, limit: CallerLimit) -> str:
    return (
        f"Permission denied: {operation} needs '{capability}', which the scopes of the credential "
        f"that started this script do not authorize (it holds {sorted(limit.scopes) or ['(none)']})"
    )
