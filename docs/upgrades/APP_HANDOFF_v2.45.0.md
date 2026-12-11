---
title: "App Handoff — Runtime v2.45.0"
api_version: "1.0"
last_verified: "2026-12-11"
status: current
owner: "platform-team"
---

# App handoff: runtime v2.45.0

No schema step: Alembic stays at `0022` and the schema contract at `2026-11-09`. No route started enforcing a scope.
Dependency and platform UI changes. No ui-kit or aindy-sdk release.

You are on **2.44.0**. Bump the `constraints.txt` pin to `==2.45.0` and release it as `docs/operations/DEPLOYMENT.md`
§7 says.

> ## ★ After the deploy: confirm what you are running
>
> ```bash
> docker exec <api-container> python -c "import AINDY._version as v, importlib.metadata as m; print(v.__version__, m.version('nodus-lang'))"
> # expect: 2.45.0 6.7.0
> ```

---

## 1. A failed workflow step now fails the run (#1064, DEC-149)

A registered `flow-graph` workflow whose step threw was recorded as a success, because nodus reports the failure only
in a return value the runtime discarded. The run now ends `FAILED` and its error names the step.

**Your workflows keep behaving the same.** We read them on your `main`: every caller already requires each step's
stored envelope to be `success`, and falls back to Python otherwise. None passes `error_policy="retry"`, which would
now re-run a failed workflow from its first step. What you will see:
- A failed run's `FlowRun` row is `failed`, so failure counts and `feedback.repeated_failure` may rise.
- On a failure, `out["data"]` is `{"error", "failed_node"}`: `nodus_status` and `nodus_output_state` are not in it.
  Your `_outcome` functions read that as "not a success", which is right. `out["data"]["error"]` is now a better
  `reason` for `record_nodus_fallback` than "the VM run did not report success".
- `resolution_check_v1` is a `script`, so it is unchanged.

## 2. FR-71: `GET /platform/observability/requests` (#1066)

Fixed, both of your options. The flow returns `created_at` as ISO text, and the event writer now stores any payload
value, so no flow's output can fail its own `execution.completed` event.

## 3. A failed Nodus run says why (#1065)

`POST /platform/nodus/run` (`error`), `POST /platform/nodus/flow` (`run_result.error`) and the scheduled-job log
returned a null error on a failed run. They now carry the reason.

## 4. nodus-lang 6.4.0 → 6.7.0 (#1063)

- **6.7.0 is a security release** (GHSA-v7q6-mggc-hf2m, medium): programs running at once on several threads of one
  process could receive each other's output. The runtime runs each guest in a worker process, one at a time, and we
  found no exposure in it. We found no direct use of nodus in your code either.
- **6.6.0 fixes workflows that lost steps.** A failed coroutine inside a step used to stop the later steps silently.
- `constraints.txt` must not hold nodus-lang below 6.7.0.

## 5. Dependency batch (#1061)

starlette 1.10.0, OpenTelemetry 1.46.1 / 0.67b1, passlib 1.9.6, annotated-doc 0.0.7, pyphen 0.19.0; platform UI bumps.
No security fix among them. If your code uses them: `QueryParams` / `FormData` equality now respects the order of
repeated values, and the OpenTelemetry SDK caps a metric at 2,000 attribute combinations.

## 6. Your register

**FR-71** closes when you adopt this. **Asked in this release:** the pin and deploy, the confirm line, and one look at
the Execution Console's request panel.
