---
title: "Working Agent Experience — problems agents hit here, keyed by what they saw"
api_version: "1.0"
last_verified: "2026-12-26"
status: current
owner: "platform-team"
---

# Working agent experience

What coding agents (Claude Code, Codex, any other) have run into while working on this repo, how it
was diagnosed, and what fixed it. **It is experience, not policy.** `CLAUDE.md` says what an agent
must do; this file says what has happened. Nothing here binds until it is promoted (below).

**How to use it.** On an unfamiliar failure, **grep this file for the exact text you are looking at**
(an error message, a warning, a check name) before investigating. Each entry is headed by its symptom
for that reason. If one matches, read its **Applies when** line before acting on it.

**How to add one.** When you solve a failure another agent could plausibly hit again, add an entry in
the same PR. Rules:

- **Head it with the literal symptom**: the error string, the check name, the warning. Not a topic.
- **Cite evidence**: a PR, a commit, a test. An entry with no evidence is `Unverified`.
- **One home.** If the lesson is already in `TRUSTING_A_GREEN_CHECK.md` (green checks that were not),
  `TECH_DEBT.md` (a finding about the runtime itself) or `CLAUDE.md`, link it; don't restate it.
- **Status** is one of:
  - `Verified`: reproduced, and the resolution worked;
  - `Unverified`: seen once, cause not confirmed;
  - `Guarded`: a test or check now makes it fail loudly or impossible. Name the guard and keep the entry
    short; it explains the guard;
  - `Obsolete`: the cause is gone. Leave it one line with the date and why, so an old report still
    resolves.
- **Host-specific** entries (one machine, one OS) say so in **Scope**. This repo is public: nothing
  about an unfixed security issue goes here, ever.

**Promotion.** An entry becomes a rule in `CLAUDE.md` only when it has bitten more than once or the
cost of missing it is high, and it is `Verified`. Then the rule goes in `CLAUDE.md` and the entry
links to it. `CLAUDE.md` is held under 40 KB; this file is how it stays there.

> **Re-verified 2026-12-26.** Checked:
> - **Paths:** every file path an entry cites exists.
> - **Tests:** every test it names exists. One is in `aindy-sdk`, as its entry says.
> - **Guarded entries:** each one names a guard that exists.
>
> Corrected:
> - **EXP-037** had no index row.
> - **EXP-014** was marked `Guarded` but named no guard, and none exists; CI builds no Docker
>   image. It is now `Verified`.
> - **EXP-015** now names its guard.

---

## Index

| ID | Symptom | Category | Status |
|---|---|---|---|
| EXP-001 | `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x97` in `assemble_changelog.py` | Tooling | Verified |
| EXP-002 | Every MCP test **skipped** locally | Testing · Windows host | Verified |
| EXP-003 | `test_dependency_pin_agreement`: "our declared pins cannot be installed alongside packages already in this environment" | Testing · local env | Verified |
| EXP-004 | `warning: in the working copy of '…', LF will be replaced by CRLF` after a scripted edit | Tooling | Verified |
| EXP-005 | A stacked PR turns CONFLICTING after its base squash-merges | Git | Verified |
| EXP-006 | Boot Smoke: "is on PyPI (JSON API 200) but pip cannot resolve it yet (attempt 1/10)" | Release | Guarded |
| EXP-007 | Stale `dependabot/*` branches on origin with no open PR | Repo hygiene | Verified |
| EXP-008 | CI red on a test stub or exact-dict assert after a signature or shape change that passed locally | Testing | Verified |
| EXP-009 | A census test fails in CI on a syscall or type no source file declares | Testing | Verified |
| EXP-010 | `test_every_enum_event_type_has_a_seed_class` red after adding an event type | Testing | Guarded |
| EXP-011 | A consumer's loop "sends nothing" after a library release, with no error | Cross-repo | Verified |
| EXP-012 | An audit event write undoes the change it records | Runtime | Verified |
| EXP-013 | MCP handler sees the wrong user under `mcp` 1.x stateful HTTP | Runtime · MCP | Verified |
| EXP-014 | `ModuleNotFoundError` in the Docker runtime stage for a package pip "installed" | Docker | Verified |
| EXP-015 | Code walking `app.routes` for `APIRoute` finds zero routes | FastAPI | Guarded |
| EXP-016 | A version or path printed from Python is not the one deployed | Diagnosis | Verified |
| EXP-017 | A green check on a PR that is not the commit you are about to merge | CI | Verified |
| EXP-018 | `git commit -m` from PowerShell 5.1 mangles quotes or splits the message | Tooling · Windows host | Verified |
| EXP-019 | SPA: agent run `status` is `PENDING_APPROVAL` in one response, `pending_approval` in another | Platform UI | Verified |
| EXP-020 | A guest `import` fails with `[Errno 13] Permission denied: …/AINDY/nodus/stdlib/.nodus/cache` | Runtime · Nodus | Guarded |
| EXP-021 | A test that starts a background thread fails now and then: a row it just wrote is gone (`404 … not found`) | Testing | Verified |
| EXP-022 | A command sent over SSH from PowerShell hangs, and on the server a loop keeps running after you stop it | Tooling · Windows host | Verified |
| EXP-023 | A long `python - <<'PY'` heredoc in the agent's Bash tool fails to parse, or corrupts a YAML file | Tooling | Verified |
| EXP-024 | The agent's own shell dies when stopping a local server by command-line pattern | Tooling · Windows host | Verified |
| EXP-025 | A `gh` command or a CI read gives an empty, truncated or misleading answer | Tooling · CI | Verified |
| EXP-026 | A commit after `git mv` + a scripted edit contains the rename but not the edit | Git | Verified |
| EXP-027 | A refusal a test expects never happens in a worker subprocess | Testing | Verified |
| EXP-028 | A soak or leak test that counts database connections flakes in the full suite | Testing | Verified |
| EXP-029 | A test plugin under `apps.*` loads the real monolith's code | Testing · this host | Verified |
| EXP-030 | A guest `print` is missing from the worker's captured stdout | Testing · Nodus | Verified |
| EXP-031 | A small route test file takes ~90 s | Testing | Unverified |
| EXP-032 | An `integration` test skips locally because there is no Postgres | Testing | Verified |
| EXP-033 | Trying a new dependency version breaks the dev environment | Tooling | Verified |
| EXP-034 | `Runtime Docs Validation` fails in CI and there is no local command for it | CI | Verified |
| EXP-035 | A bug appears only in the installed wheel or the container, not in a checkout | Diagnosis · Docker | Verified |
| EXP-036 | Unsure whether a route is live on the app: `/platform/...` answers 200 for anything | Diagnosis | Verified |
| EXP-037 | `strong sandbox post-launch verification failed: isolation_state.import_guard_active, …` on an unrelated PR | CI · Flaky test | Verified |
| EXP-038 | A flow step fails with `<name>() missing 1 required positional argument` (or `got an unexpected keyword argument`) while every unit test of the node is green | Testing · Runtime | Guarded |

---

## EXP-001 — `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x97` in `assemble_changelog.py`

**Status:** Verified · **Category:** Tooling · **Scope:** Windows hosts

- **Symptom:** the release step `python scripts/assemble_changelog.py` crashes reading a `changelog.d/` fragment.
- **Cause:** the fragment was written as cp1252. On Windows, Python's `open(p, "w")` uses the ANSI code page unless told
  otherwise; an em dash became byte `0x97`. Per-PR CI never reads fragments as UTF-8, so it merged green.
- **Resolution:** re-encode it (`bytes.decode("cp1252").encode("utf-8")`), then fold. Write every tracked file with
  `encoding="utf-8"`.
- **Evidence:** #959's fragment, fixed in the release PR #960.
- **The read side bites too:** `exec(open(p).read())` decodes the script as cp1252, which silently breaks every
  non-ASCII string match in it. Run a helper script as a file (`python p`) instead.
- **Applies when:** a script on Windows reads, writes or rewrites a tracked text file.

## EXP-002 — every MCP test skipped locally

**Status:** Verified · **Category:** Testing · **Scope:** one Windows host with Smart App Control

- **Symptom:** `test_mcp_*` pass with many `s`; `-rs` shows `importorskip` reasons.
- **Cause:** Windows Application Control blocked pydantic-core 2.50.4's DLL in a fresh venv, so `mcp` failed to import
  and the MCP test files skipped.
- **Resolution:** run with `-rs` and require zero skips. Locally, use a venv with pydantic 2.14.2 + pydantic-core 2.50.2
  (one patch behind the pin). CI is the judge: it sets `AINDY_REQUIRE_MCP=1`, under which
  `tests/unit/test_mcp_stack_required.py` fails instead of skipping.
- **Evidence:** reported 2026-11-09; guard added with FR-66 phase 1 (#951).
- **Also blocked:** psycopg2's DLL, which any import of `nodus_adapter` loads. A local check that only needs code
  should not import a database driver.
- **Applies when:** running MCP tests anywhere but CI.

## EXP-003 — `test_dependency_pin_agreement`: "our declared pins cannot be installed alongside packages already in this environment"

**Status:** Verified · **Category:** Testing · **Scope:** a local environment that has drifted

- **Symptom:** locally, the test lists OpenTelemetry packages at 1.44.x against a pin of 1.45.2.
- **Cause:** the local interpreter has older installed packages. The test reads the environment, not the change.
- **Resolution:** not a regression. Deselect it locally, or `pip install` the pins. CI runs it on a fresh install.
- **Evidence:** 2026-11-11, while testing #959.
- **Applies when:** that test fails locally on packages your change didn't touch.

## EXP-004 — `LF will be replaced by CRLF` after a scripted edit

**Status:** Verified · **Category:** Tooling

- **Symptom:** git warns after an edit, or a diff shows every line changed.
- **Cause:** tracked files are CRLF. `sed -i` rewrote a whole file as LF (`runtime_only.py`, 2026-11-11), and inserting
  `"\n"` lines into a CRLF file left it mixed (`TECH_DEBT.md`, #962).
- **Resolution:** edit as bytes in Python, insert `"\r\n"`, then count: `t.count(b"\r\n")` vs bare `\n`. Normalize a
  mixed file before committing.
- **`git stash` + `stash pop` can flip a file's endings too:** it turned `CHANGELOG.md` from LF to CRLF, and a script
  matching `"\n\n## Unreleased"` then found nothing. Check endings after a pop.
- **Applies when:** editing tracked files outside the Edit tool, or after a stash.

## EXP-005 — a stacked PR turns CONFLICTING after its base squash-merges

**Status:** Verified · **Category:** Git

- **Symptom:** PR B was branched from PR A's branch. A is squash-merged; B now conflicts on A's own lines.
- **Cause:** the squash commit has a different id from A's commits, so B still carries A's originals.
- **Resolution:** `git fetch && git rebase --onto origin/main <A's branch> <B's branch>`, then
  `git push --force-with-lease`. If B was cut before several earlier rebases, `--onto` replays dead commits: rebuild
  it as `origin/main` plus a cherry-pick of B's own commit.
- **Related:** `git branch -d` refuses a squash-merged branch as "not fully merged". Confirm the PR merged, then `-D`.
- **Evidence:** #199–#202 (2026-07-08); #957 after #956 (2026-11-11).
- **Applies when:** any PR stacked on another.

## EXP-006 — Boot Smoke: "is on PyPI (JSON API 200) but pip cannot resolve it yet (attempt 1/10)"

**Status:** Guarded · **Category:** Release

- **Symptom:** that warning in the publish run's Boot Smoke, then `installed … on attempt 2`.
- **Cause:** PyPI's simple index lags its JSON API by a minute or two after upload.
- **Resolution:** none needed. `smoke-postgres.yml` retries 10 times, 30 s apart. Record the attempt number in the gate
  entry. Worry only if all ten fail.
- **Evidence:** 2.36.0 (attempt 2), 2.33.0, 2.32.0.

## EXP-007 — stale `dependabot/*` branches on origin with no open PR

**Status:** Verified · **Category:** Repo hygiene

- **Cause:** `delete_branch_on_merge` fires on merge only. A Dependabot PR closed unmerged, because a batch PR
  superseded it, keeps its branch.
- **Resolution:** at the end of each Dependabot batch, check each branch's PR is CLOSED
  (`gh pr list --state all --head <branch>`), then `git push origin --delete <branches>`. Owner-approved routine.
  `Closes #N` lines in a batch PR's body closed only some of the Dependabot PRs; check every one and close the rest
  by hand.
- **Evidence:** 10 deleted 2026-11-11 (#849–#945).

## EXP-008 — CI red on a test stub or exact-dict assert after a change that passed locally

**Status:** Verified · **Category:** Testing

- **Symptom:** Runtime Contracts fails in a file you never opened.
- **Cause:** a local sweep picked test files by name, or searched `tests/unit` only. Missed:
  - a fixed-signature stub written as a class `__call__` (#763);
  - `tests/api/test_version_api.py` pinning an exact response dict (#770);
  - an integration file pinning an old return value (#791).
- **Resolution:** `grep -rln <symbol> tests | xargs pytest`, over ALL of `tests/`. For a changed return value or
  shape, grep the old value too. Re-run the integration files from the previous phase.

## EXP-009 — a census test fails in CI on a syscall or type no source file declares

**Status:** Verified · **Category:** Testing

- **Cause:** an earlier test registered probes into a global registry (`SYSCALL_REGISTRY`) and didn't remove them; a
  census later in alphabetical order read them (#791).
- **Resolution:** a test that registers into a global registry pops what it added (an autouse fixture: snapshot the
  keys, pop the difference). Never clear and refill; the registry refuses duplicate writes.

## EXP-010 — `test_every_enum_event_type_has_a_seed_class` red after adding an event type

**Status:** Guarded · **Category:** Testing

- **Cause:** a new `SystemEventTypes` value needs a retention class in `AINDY/core/system_event_retention.py`, besides
  the contract baseline (`tests/baselines/system_event_contract.json`).
- **Resolution:** add both. Before pushing a new event type, route or model, run the census tests by name:
  `test_system_event_*`, `test_route_inventory*`, `test_coordination_agent_scopes`, `test_runtime_schema_contract`.
- **Evidence:** #953 went red on it; the guard is `tests/unit/test_system_event_retention.py`.

## EXP-011 — a consumer's loop "sends nothing" after a library release, with no error

**Status:** Verified · **Category:** Cross-repo

- **Cause:** aindy-sdk 1.2.0 changed how its watcher loop called `classifier.classify`. The app's launcher
  monkeypatches exactly that, so every sample raised `TypeError`, which the loop's catch-all logged and swallowed.
- **Resolution:** before changing a call shape a consumer may patch, read the consumer's code. A loop that logs and
  continues turns a crash into silence; test the consumer's replacement against the new loop.
- **Evidence:** fixed in aindy-sdk 1.2.1 (#20), guard `test_a_one_argument_classify_replacement_keeps_working`.

## EXP-012 — an audit event write undoes the change it records

**Status:** Verified · **Category:** Runtime

- **Cause:** `emit_system_event` (`AINDY/core/system_event_service.py`) rolls the session back when it fails. Emitting
  the audit row on your own session before the change commits means a failed audit undoes, say, a revocation.
- **Resolution:** commit the change first, then emit. Inside a pipeline, `queue_system_event` adds the row to the
  handler's session without rolling back.
- **Evidence:** FR-66 grant audit events (#953).

## EXP-013 — MCP handler sees the wrong user under `mcp` 1.x stateful HTTP

**Status:** Verified · **Category:** Runtime · MCP

- **Cause:** a contextvar set per request is stale in `mcp` 1.x stateful mode: the session task outlives the request.
- **Resolution:** take identity from the request's `context["user"]` / `context["auth"]`, never a contextvar.
- **Evidence:** FR-66 phase 2 (#952).

## EXP-014 — `ModuleNotFoundError` in the Docker runtime stage for a package pip "installed"

**Status:** Verified · **Category:** Docker *(was `Guarded` until 2026-12-26. No test or CI job builds the image, so
nothing fails loudly. The `Dockerfile` carries the `--ignore-installed "packaging>=24.0"` fix, and only a manual
`docker compose build` would catch a new case.)*

- **Cause:** `pip install --prefix=/install` skips packages the builder already has in its system site-packages
  (`packaging`, `setuptools`), so `COPY --from=builder /install` leaves them out.
- **Resolution:** declare it in `pyproject.toml` and force it in the builder:
  `pip install --prefix=/install --ignore-installed "<pkg>"`.
- **Evidence:** `TECH_DEBT.md` PACKAGING-DEP-1 (`packaging` via `slowapi` → `limits`); Docker setuptools in 2.29.1.

## EXP-015 — code walking `app.routes` for `APIRoute` finds zero routes

**Status:** Guarded · **Category:** FastAPI

- **Cause:** since FastAPI 0.137, `include_router()` stores lazy `_IncludedRouter` wrappers.
- **Resolution:** the rule is in `CLAUDE.md` (Import hazards): use `_iter_api_routes`. `_IncludedRouter` isn't hashable;
  key de-duplication on `id()`.
- **Guard:** `tests/unit/test_route_execution_guard.py::test_every_registered_non_exempt_route_is_wrapped_for_execution_enforcement` walks the real app through `_iter_api_routes` and asserts more than 50 routes
  (`AINDY/core/route_execution_guard.py`), so walking `app.routes` directly and finding zero fails it.

## EXP-016 — a version or path printed from Python is not the one deployed

**Status:** Verified · **Category:** Diagnosis

- **Cause:** an interpreter's imports depend on its working directory, and `pythonpath = . AINDY` makes the checkout
  shadow an installed package. A version read on the host isn't the container's.
- **Resolution:** print `AINDY.__path__` beside the version, inside the container
  (`docker exec <api> python -c "import AINDY, AINDY._version as v; print(v.__version__, list(AINDY.__path__))"`).
  Every app handoff carries this check.

## EXP-017 — a green check on a PR that is not the commit you are about to merge

**Status:** Verified · **Category:** CI

- **Cause:** checks read a minute after a push belong to the previous commit.
- **Resolution:** compare `gh pr view --json headRefOid` with `git rev-parse HEAD` before calling it green. For a
  release, wait for every `main` workflow on the merge commit before tagging. See also `TRUSTING_A_GREEN_CHECK.md`.

## EXP-018 — `git commit -m` from PowerShell 5.1 mangles quotes or splits the message

**Status:** Verified · **Category:** Tooling · **Scope:** Windows hosts

- **Resolution:** commit from bash with the message on stdin: `git commit -F - <<'EOF' … EOF`. Same for
  `gh pr create --body-file -`.

## EXP-019 — SPA: agent run `status` is `PENDING_APPROVAL` in one response, `pending_approval` in another

**Status:** Verified · **Category:** Platform UI

- **Cause:** two serializers. `POST /apps/agent/run` returns `to_execution_response` (uppercase status, no top-level
  `run_id`, result under `result.plan`); `GET /apps/agent/runs` returns `run_to_dict` (lowercase, flat).
- **Resolution:** after create, approve or reject, reload from the list endpoint and use that object for UI state.

## EXP-020 — a guest `import` fails with `[Errno 13] Permission denied: …/AINDY/nodus/stdlib/.nodus/cache`

**Status:** Guarded · **Category:** Runtime · Nodus

- **Cause:** nodus writes its bytecode cache under the guest's `project_root` on every module import. Before #995 that
  root was the installed stdlib directory, read-only for a non-root container user (NODUS-STDLIB-ROOT-1).
- **Resolution:** upgrade past 2.40.0; the root is now a per-process temp directory (DEC-139). If you see it again, find
  what passes `project_root` to `NodusRuntime`. A guest with no import working while an importing one fails is the tell.

## EXP-021 — a test that starts a background thread fails now and then: a row it just wrote is gone

**Status:** Verified · **Category:** Testing · **Scope:** the shared `db_session` / `runtime_only_app` fixture

- **Symptom:** an intermittent failure where a row the test or route just committed is missing, e.g. `retry approve
  should return run state: 404 {'message': 'Run not found or not approvable'}` in
  `test_agent_approve_idempotency.py::test_repro_cancel_retry_executes_once`. It passes on re-run and locally.
- **Cause:** under `StaticPool` every session is one connection in one transaction, and closing ANY other session
  rolls it back. Code that opens its own `SessionLocal()` in a thread (here `approve_run`'s `_bg_execute`) closes it
  after the work the test waits on (`execute_event.set()`), so the rollback lands at a moment the test does not control.
- **Resolution:** run the test on `tests/fixtures/db.py::build_private_engine` (this file's `private_session_factory`).
  Waiting longer only moves the window. An assertion that something is ABSENT, or that an `UPDATE` matched 0 rows, can
  pass vacuously on the same race; give it a liveness read first.
- **Evidence:** CI run 46222457070 (#1011, docs only); fixed in the PR that adds this entry. #885 had moved shape 1 of
  the same file for the same reason and left shapes 2 and 3.
- **Applies when:** a test on the shared fixture drives code that opens its own session, on any thread.

## EXP-022 — a command sent over SSH from PowerShell hangs, and on the server a loop keeps running after you stop it

**Status:** Verified · **Category:** Tooling · Windows · **Scope:** reaching the app server (`aindy@<tailnet address>`)

- **Symptom:** a `... | ssh host "... while read -r l || [ -n \"$l\" ]; do ...; done"` from the PowerShell tool never
  returns; after `TaskStop` the remote file it appends to keeps growing (41,000 blank lines in two minutes).
- **Cause:** PowerShell rewrote the backtick-escaped quotes, so the server ran `[ -n $l ]` — with `$l` empty that is
  `[ -n ]`, always true — an infinite loop. Stopping the local `ssh` does not stop the remote `bash`.
- **Resolution:** pipe a script FILE to `bash -s` instead of quoting a one-liner, from Git Bash with Windows'
  `C:/Windows/System32/OpenSSH/ssh.exe` (Git Bash's own `ssh` has no access to the Windows agent key; the Windows one
  does, and Bash pipes bytes without rewriting them). After any interrupted remote command, `ps -u <user> -o pid,cmd` on
  the server and kill what is left.
- **★ Correction (2026-11-30):** `bash -s` reads the script from stdin, and so does any command in it that reads
  stdin: a `docker compose run` in the script consumed the rest of the script and nothing after it ran. Copy the
  file over and run it with stdin closed: `C:/Windows/System32/OpenSSH/scp.exe -q f.sh aindy@<host>:/tmp/f.sh`, then
  `C:/Windows/System32/OpenSSH/ssh.exe aindy@<host> 'bash /tmp/f.sh' < /dev/null`. Used for every server step since
  (Claw redeploys and soak readouts, 2026-11-30 to 2026-12-07).
- **Applies when:** any multi-line or quote-heavy remote command; any remote command you had to interrupt.

## EXP-023 — a long `python - <<'PY'` heredoc in the agent's Bash tool fails to parse, or an edit made through one corrupts a YAML file

**Status:** Verified · **Category:** Tooling · **Scope:** Claude Code's Bash tool (Git Bash on Windows)

- **Symptom:** an inline heredoc script that contains backticks and apostrophes (Markdown text, shell snippets) is
  rejected before it runs; or a `\n` inside a Python string in the heredoc reaches the file as a real line break,
  which split a `run:` line in a workflow and broke the YAML (infinityclaw #15, 2026-12-07).
- **Cause:** the tool's command parsing and the shell's quoting both act on the heredoc body before Python sees it.
- **Resolution:** write the script to the scratchpad with the file-writing tool and run it as a file
  (`python path/to/script.py`); edit YAML with the exact-replace edit tool, never through a shell-quoted script.
  After any scripted edit of a workflow, parse it (`python -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" f.yml`).
- **Applies when:** a script longer than a few lines, or any text with backticks, apostrophes or escapes.

## EXP-024 — the agent's own shell dies when stopping a local server by command-line pattern

**Status:** Verified · **Category:** Tooling · **Scope:** Windows hosts

- **Symptom:** `Stop-Process` over processes whose command line matches `aindy-runtime` also kills the PowerShell
  session that ran it.
- **Cause:** that session's own command line contains the pattern.
- **Resolution:** stop the process that owns the port (`Get-NetTCPConnection -LocalPort <p>` → `OwningProcess`).
- **Evidence:** session notes, 2026-09-13.

## EXP-025 — a `gh` command or a CI read gives an empty, truncated or misleading answer

**Status:** Verified · **Category:** Tooling · CI · **Scope:** `gh` from Git Bash on Windows

- `gh run view --log-failed` truncates, and is empty while the run is still going. Read the job log whole:
  `gh api repos/<owner>/<repo>/actions/jobs/<id>/logs`.
- `gh run list --json conclusion` gives `""` (not null) for a running run, so `.conclusion // .status` never falls
  back. Test `.status`.
- `gh pr checks --watch` straight after a push reports "no checks reported" and exits; `gh run watch` can exit 1
  while the run is still going. Wait until checks exist, then watch.
- `main` has no runs for a few seconds after a merge: an empty list is not a pass.
- No standalone `jq` is installed: use `gh --jq`, which rejects `\.` (write `[.]`).
- Git Bash rewrites `gh api /repos/...` into a Windows path: drop the leading slash.
- `gh pr merge` can fail on a connection error after the merge happened. Read the PR state before retrying.
- **Evidence:** session notes, 2026-09-22 to 2026-11-04; the watch case again on 2026-12-10.

## EXP-026 — a commit after `git mv` + a scripted edit contains the rename but not the edit

**Status:** Verified · **Category:** Git

- **Cause:** `git mv` stages the file as it was; a later `sed` edit is unstaged, and `git commit -m` takes the index.
- **Resolution:** `git add` the file again after editing, and read `git diff --cached` before committing.
- **Evidence:** #811's changelog fragment reached `main` named `(#BATCH)`.

## EXP-027 — a refusal a test expects never happens in a worker subprocess

**Status:** Verified · **Category:** Testing

- **Symptom:** a test that patches `Settings.is_testing` to reach a real decision (e.g. `check_quota` refusing on the
  `nodus_vm` path) still sees the test-mode short-circuit.
- **Cause:** the patch lives in the parent process. The worker subprocess reads `TESTING`, `TEST_MODE` and `ENV` from
  its environment and is in test mode again. This is the standing rule about test-mode short-circuits (`CLAUDE.md`),
  one process further down.
- **Resolution:** clear those variables in the environment the worker inherits, as well as patching the property.
- **Evidence:** session notes, 2026-10-03.

## EXP-028 — a soak or leak test that counts database connections flakes in the full suite

**Status:** Verified · **Category:** Testing

- **Cause:** it counted every connection in the database, so other tests' connections moved the number.
- **Resolution:** record the pid of the connection under test and watch only that one.
- **Evidence:** #797's soak, fixed in #798.

## EXP-029 — a test plugin under `apps.*` loads the real monolith's code

**Status:** Verified · **Category:** Testing · **Scope:** a host with the monolith installed editable

- **Cause:** `apps` resolves through an editable install of `aindy-apps-monolith`.
- **Resolution:** a first-party test plugin needs a temporary `apps` package placed in `sys.modules`. Note also that a
  module-scoped fixture tears down before a conftest autouse fixture does.
- **Evidence:** session notes, 2026-09-26 to 10-02; the editable install was still present on 2026-12-11.

## EXP-030 — a guest `print` is missing from the worker's captured stdout

**Status:** Verified · **Category:** Testing · Nodus

- **Cause:** guest `print` writes to nodus-lang's own result buffer, not the worker process's stdout.
- **Resolution:** assert on state the guest sets (`set_state(...)`), never on printed text.
- **Evidence:** session notes, 2026-09-16; seen again proving GUEST-CONFINE-2 (2026-12-07).

## EXP-031 — a small route test file takes ~90 s

**Status:** Unverified · **Category:** Testing

- **Symptom:** a 9-test route file through `runtime_only_app` took about 90 s.
- **Suspected cause:** each emitted event waits on a Redis timeout, about 2 s each. Not re-measured since.
- **Resolution:** run such files in the background with output to a file; measure before optimising.
- **Evidence:** session notes, 2026-09-17.

## EXP-032 — an `integration` test skips locally because there is no Postgres

**Status:** Verified · **Category:** Testing

- **Cause:** `pytest.mark.integration` skips the whole test without live Postgres (see `CLAUDE.md`).
- **Resolution:** for a multi-instance test that does not need Postgres semantics, copy the file into `tests/unit/`
  with the marker removed, run it, then delete the copy. CI is still the judge.
- **Evidence:** session notes, 2026-09-15.

## EXP-033 — trying a new dependency version breaks the dev environment

**Status:** Verified · **Category:** Tooling

- **Resolution:** don't upgrade in place. Either `pip install --target <scratch> <pkg>==<v>` and put only the new
  packages on `PYTHONPATH` (the whole target shadows pydantic and others), or `pip download --no-deps`, unzip the
  wheel, and run `python -I` with that folder first on `sys.path`.
- **Evidence:** session notes, 2026-11-17 and 2026-12-07 (nodus-lang upgrades).

## EXP-034 — `Runtime Docs Validation` fails in CI and there is no local command for it

**Status:** Verified · **Category:** CI

- **Resolution:** the check is inline Python in the docs job of `.github/workflows/runtime-ci.yml`. Copy it to a file
  and run it from the repo root.
- **Evidence:** session notes, 2026-11-17.

## EXP-035 — a bug appears only in the installed wheel or the container, not in a checkout

**Status:** Verified · **Category:** Diagnosis · Docker

- **Cause:** a wheel install is read-only and runs as the non-root `aindy` user; a checkout is neither (see EXP-020).
- **Resolution:** `docker build` the Dockerfile (it installs the pinned PyPI release) and run the probe mounted
  read-only with a dummy `DATABASE_URL` and `SECRET_KEY`; the worker imports without a database. To test a branch
  wheel, install it as root into a container from that image, `docker commit`, then run as `aindy`. For a hand probe
  through `run_one`, set `NODUS_RUN_STATE_ROOT` to a temp dir and `NODUS_WORKFLOW_STORE_BACKEND=sqlite`.
- **Evidence:** session notes, 2026-11-22 to 11-29.

## EXP-036 — unsure whether a route is live on the app: `/platform/...` answers 200 for anything

**Status:** Verified · **Category:** Diagnosis

- **Resolution:** probe from inside the app's API container without a token:
  `docker exec <api> sh -c "curl -s -o /dev/null -w %{http_code} http://127.0.0.1:8000<path>"`. 401 means the route is
  served; 404 means it is not. Never probe a path under `/platform/`: the SPA fallback answers 200 there.
- **Evidence:** session notes, 2026-11-29 and 2026-12-07.

## EXP-037 — `strong sandbox post-launch verification failed: isolation_state.import_guard_active, …` on an unrelated PR

**Status:** Verified · **Category:** CI · Flaky test

- **Cause:** a test's fake plugin-host process reports a made-up PID (`4242`). On a Linux runner,
  `plugin_host._verify_post_launch_state` reads the real `/proc/<pid>`. If an unrelated process holds that PID, it
  counts as "kernel observable" with no seccomp and shared namespaces, and the three guard fields read False. The
  test then fails or passes depending on the runner's process table. Windows and macOS never see it.
- **Resolution:** stub `AINDY.platform_layer.plugin_host.read_all_kernel_evidence` to `{"kernel_observable": False}` in
  any test that drives a fake strong-runner process (autouse fixture in `test_sandbox_runner.py` and
  `test_plugin_host_attestation_kill.py`). A rerun is not a fix. For a new fake process, add the same stub.
- **Evidence:** #1148's Runtime Contracts, 2026-12-26 (`main` green on the same code). Reproduced by having the stub
  return the unrelated-process evidence.

## EXP-038 — A flow step fails with `<name>() missing 1 required positional argument` (or `got an unexpected keyword argument`) while every unit test of the node is green

**Status:** Guarded · **Category:** Testing · Runtime

- **Applies when:** you recently added a function near a node registered with `@register_node("…")` (or any
  registering decorator: `@router.get`, `register_syscall`, …), and the error names a function that is not the node.
- **Cause:** a decorator applies to the **next** `def`. Code inserted between `@register_node("nodus.execute")` and
  `def nodus_execute_node(...)` registers the inserted function as the node. The flow engine resolves nodes by name
  through `NODE_REGISTRY`, so every flow calls the wrong function with the node's `(state, context)` arguments. Tests
  that import and call the node function directly never go through the registry, so they stay green. Only a path
  that resolves the node by name fails, such as the Postgres integration suite or a real flow.
- **Resolution:** move the helper above the decorator. Before inserting code above a `def`, look at the line above the
  insertion point. When a node or route matters, assert the registry rather than the function:
  `assert NODE_REGISTRY["nodus.execute"] is nodus_execute_node`.
- **Guard:** `tests/unit/test_nodus_result_counters.py::test_the_nodus_execute_node_is_still_the_registered_node`
  (fails, naming the inserted function, against the broken commit).
- **Evidence:** #1193's second commit inserted `_effect_count` under `@register_node("nodus.execute")`. Integration
  Tests failed with `_effect_count() missing 1 required positional argument: 'list_attr'` while
  `test_identity_binding` (direct calls) passed. Fixed in #1193's third commit.

