---
title: "App Handoff — Runtime v2.41.1"
api_version: "1.0"
last_verified: "2026-11-29"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.41.1

**Security patch.** **No schema step**: Alembic stays at `0022` and the schema contract at `2026-11-09`. No ui-kit or
aindy-sdk release. **nodus-lang 5.17.0 → 5.21.0** (§1, §2) and a dependency batch (§3).

**You are exposed to the fix in §1**: `docker-compose.prod.yml` sets `AINDY_NODUS_MAX_MEMORY_MB=256`. Please adopt
this one promptly.

Bump the `constraints.txt` pin to `==2.41.1` (your contract test moves the floor with it). You don't pin `nodus-lang`
yourselves, so the runtime's `==5.21.0` decides it. Then release it the way `docs/operations/DEPLOYMENT.md` §7 says:
CI publishes `ghcr.io/masterplanner25/aindy-api:<sha>`, and `deploy_stack.py <sha>` on the server recreates `api` and
`mcp`.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> # expect: 2.41.1 5.21.0
> ```

---

## 1. The guest memory ceiling holds when a script ends quickly (#1009)

Through nodus-lang 5.17.0, nodus read a guest's memory every 256 instructions and nowhere else. A guest that grew past
`AINDY_NODUS_MAX_MEMORY_MB` in a few instructions and then ended was never checked, and its run reported `success`
with the oversized result (nodus measured 200 MB through a 50 MB ceiling). nodus 5.18.0 checks once more on every exit
from guest code. Pinned here by a test that fails on 5.17.0: a 96 MB string under a 16 MB ceiling.

**What bounded you meanwhile:** your `mem_limit: 1536m` on the api container. Your compose comment already says why it
is there (the ceiling cannot stop one large allocation), and that stays true: the check still runs after an
allocation, not before it. Keep both.

**What you may see:** a guest that bursts past 256 MB now fails with `Memory limit exceeded` where it used to succeed.
The rest of the message changed: it now reads like "this run grew the process by N MB, past its 256 MB limit". If
anything matches on the old wording ("past its … MB ceiling"), it needs the new one; the prefix is unchanged.

**Your scripts:** we read the six `.nd` files under `apps/analytics/nodus/`, `apps/masterplan/nodus/` and
`apps/rippletrace/nodus/`. None builds a large value, so none should reach the ceiling.

## 2. The rest of nodus 5.18–5.21

- **Hot guest functions now run as generated Python by default.** nodus's contract is the same results, errors,
  instruction counts and limits as interpreted code, only faster. `NODUS_COMPILE_FUNCTIONS=0` in the api's
  environment turns it off. If a script gives a different answer with it on, that is a nodus bug; tell us.
- **`std:strings.repeat` and `join` are linear.** `join` with a non-string separator names `str_join` in its error;
  a map of two or more entries is now a type error.
- **A guest module that calls `run_loop()` prints a warning**, and at nodus 6.0.0 it is an error (use `wait(task)`).
- **`register_function` refuses `__settle` and `str_join`.** If app code registers a host function under either
  name, rename it.
- Your six scripts import no module and use none of these, so only the first bullet reaches them.

## 3. Dependency batch (#1008)

`pydantic` 2.14.4, `typing-inspection` 0.4.5, `tzdata` 2026.6, `tenacity` 9.2.1, and `pytest-mock` 3.17.0 (test only;
drops Python 3.9). None is a security fix.

## 4. Coming next: nodus-lang 6.0.0

nodus 6.0.0 was released on 2026-11-28 and is not in this release. It turns seven staged warnings into refusals and
removes four old surfaces. The runtime will adopt it in its own release, with its own handoff naming what reaches
your scripts. Two of the changes are about `.nd` source: an unknown type name in an annotation becomes a syntax error,
and records compare by value. Your scripts declare no annotations today.

## 5. Your register

Everything we asked is closed: FR-55 (your ported Resolution Check, app #641), the scoped-trace re-read (584 / 583)
and FR-6. **Nothing is asked in this release** beyond the pin, the deploy and the confirm line.
