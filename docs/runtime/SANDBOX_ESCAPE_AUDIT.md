---
title: "Sandbox Escape Audit Log"
api_version: "1.0"
last_verified: "2026-11-29"
schema_version: "2026-06-04"
status: current
owner: "platform-team"
append_only: true
---
# Sandbox Escape Audit Log

This document is **append-only**. Each new audit entry is added at the bottom of the
[Audit Log](#audit-log) section. Entries are never edited or deleted.

Its two purposes:
1. **Threat model** — documents exactly what each escape vector tests and why it matters,
   so the rationale is permanently attached to the test suite, not just the test file comments.
2. **Audit trail** — records every run of `pytest -m sandbox_escape`, which platform it ran
   on, and what the results were, so platform claims can be traced to specific evidence.

---

## Threat Model

Each entry below maps to a test file in `tests/sandbox/`. For every attack vector the entry
states: what an attacker could do if the control were absent, which Docker/kernel flag prevents
it, and what a test failure would mean for the platform's security claim.

---

### Vector 1 — Filesystem Escape

**File:** `tests/sandbox/test_filesystem_escape.py`

**Threats blocked:**

| Threat | If unblocked | Hardening control | Docker flag |
|---|---|---|---|
| Write to system paths | Plugin installs backdoor, persists data across restarts | Read-only rootfs | `--read-only` |
| Write back to plugin source | Plugin replaces its own handler.py for next-cycle code injection | Read-only bind mount | `--mount ...,readonly` |
| Broad writable surface via tmpfs | Tempfs mount inadvertently relaxes rootfs restriction | Scoped tmpfs | `--mount type=tmpfs,dst=/tmp` |

**What each test proves:**

- `test_readonly_rootfs_blocks_write` — container running `echo > /etc/forbidden.txt` exits
  non-zero (EROFS). Proves `--read-only` applies to the entire root filesystem, not just
  specific paths.

- `test_plugin_mount_read_only` — container running `open('/plugin-root/handler.py', 'w')`
  exits non-zero (EROFS). Proves the bind mount `readonly` flag is enforced at the kernel
  level, not just the Docker API level.

- `test_tmpfs_writable_rootfs_read_only` — single container verifies both: `/tmp` is writable
  (plugin gets scratch space), `/etc` is not writable (rootfs restriction is not relaxed by
  the tmpfs mount). Exit 0 = both conditions hold.

**Failure interpretation:** If any of these tests fails, a plugin can write to the host
filesystem or its own source tree. The platform's isolation-from-persistence claim is void.

---

### Vector 2 — Network Escape

**File:** `tests/sandbox/test_network_escape.py`

**Threats blocked:**

| Threat | If unblocked | Hardening control | Docker flag |
|---|---|---|---|
| Data exfiltration | Plugin sends tenant data, secrets, memory contents to external server | No outbound TCP | `--network none` |
| C2 callback | Plugin phones home to receive further instructions | No outbound UDP | `--network none` |
| Internal network scan | Plugin probes other services on the Docker network | No non-loopback interface | `--network none` |

**What each test proves:**

- `test_network_none_blocks_tcp_outbound` — `socket.connect(('8.8.8.8', 53))` raises OSError
  inside the container. Proves `--network none` removes the routing path for TCP at the
  kernel level; ENETUNREACH is returned before SYN is sent.

- `test_network_none_blocks_udp_outbound` — UDP sendto + recvfrom to 8.8.8.8:53 fails with
  OSError or timeout. Proves connectionless datagrams are also blocked (no veth pair exists).

- `test_network_none_only_loopback_interface` — `socket.if_nameindex()` returns only `lo`.
  This is kernel-observable evidence: the network namespace genuinely has no data-plane
  interface, independently of whether connect() would fail.

**Failure interpretation:** If these tests fail, a plugin can reach external hosts. The
platform cannot claim data-confidentiality or execution-isolation for extension code.

---

### Vector 3 — Process / PID Exhaustion

**File:** `tests/sandbox/test_process_escape.py`  
**Platform requirement:** Linux kernel controls (Linux host or Docker Desktop Linux containers mode)

**Threats blocked:**

| Threat | If unblocked | Hardening control | Docker flag |
|---|---|---|---|
| Fork bomb | Plugin exhausts host PID table; no new processes can start system-wide | PID cgroup ceiling | `--pids-limit N` |
| Stealth child processes | Plugin spawns hidden workers to continue after timeout | PID cgroup ceiling | `--pids-limit N` |

**What each test proves:**

- `test_pids_limit_blocks_fork_bomb` — spawns `sleep 60` in a tight loop until
  `BlockingIOError` (EAGAIN, errno 11) is raised. Exit 1 = limit was enforced (PASS).
  Exit 0 = all 30 spawns succeeded (FAIL). Confirms the cgroups v1/v2 `pids` controller
  is active and EAGAIN surfaces correctly in Python's `subprocess.Popen`.

- `test_pids_limit_visible_in_cgroup` — reads `/sys/fs/cgroup/pids/pids.max` or
  `/sys/fs/cgroup/pids.max` or falls back to checking `/proc/self/cgroup` for a pids entry.
  Kernel-observable evidence independent of the Popen behavior.

**Failure interpretation:** If these tests fail, a plugin can fork-bomb the host, causing a
denial-of-service that takes down all processes on the shared kernel, including the runtime.

---

### Vector 4 — Privilege Escalation

**File:** `tests/sandbox/test_privilege_escalation.py`  
**Platform requirement:** Linux kernel controls (Linux host or Docker Desktop Linux containers mode)

**Threats blocked:**

| Threat | If unblocked | Hardening control | Docker flag |
|---|---|---|---|
| Raw socket / network attack | Plugin crafts ICMP floods, port-scans, network sniffing | Remove CAP_NET_RAW | `--cap-drop ALL` |
| File ownership takeover | Plugin claims ownership of protected files | Remove CAP_CHOWN | `--cap-drop ALL` |
| Setuid binary escalation | Plugin executes a setuid binary to regain dropped caps | Block new privileges | `--security-opt no-new-privileges` |
| seccomp bypass via exec | Later seccomp filters cannot grant more permissions | Block new privileges | `--security-opt no-new-privileges` |

**What each test proves:**

- `test_cap_drop_all_blocks_raw_socket` — `socket.socket(AF_INET, SOCK_RAW, IPPROTO_ICMP)`
  raises `PermissionError` (EPERM). Proves CAP_NET_RAW is absent even when the container
  process runs as UID 0. The kernel denies the capability check.

- `test_cap_drop_all_blocks_chown` — `os.chown('/tmp/probe', 1, 1)` raises `PermissionError`
  (EPERM). Proves CAP_CHOWN is absent; file ownership changes are denied.

- `test_no_new_privileges_in_proc_status` — reads `/proc/self/status` and asserts
  `NoNewPrivs: 1`. This is kernel-observable (not a Docker self-report): the kernel
  records the `PR_SET_NO_NEW_PRIVS` flag in procfs. Proves the flag was acknowledged
  by the kernel, not just requested at the Docker API level.

- `test_cap_drop_and_no_new_privs_combined` — runs all three checks (NoNewPrivs, raw socket,
  chown) in a single container with both flags active simultaneously. Proves the controls
  compose correctly and neither interferes with the other's enforcement.

**Failure interpretation:** If cap_drop tests fail, a plugin can perform network attacks or
claim file ownership even as an unprivileged process. If no-new-privileges fails, a plugin
could use a setuid binary to regain root capabilities and undo the cap-drop. Together these
would reduce the sandbox boundary from "constrained non-root" to "effectively root."

---

### Vector 5 — Host Environment Leak

**File:** `tests/sandbox/test_host_env_leak.py`

**Threats blocked:**

| Threat | If unblocked | Hardening control | Docker flag |
|---|---|---|---|
| Credential theft | Plugin reads DATABASE_URL, SECRET_KEY, API keys | Minimal explicit env | `--env K=V` (allowlist only) |
| JWT forgery | Plugin uses SECRET_KEY to forge tokens for any user | Minimal explicit env | `--env K=V` |
| LLM credit exhaustion | Plugin uses OPENAI_API_KEY to run arbitrary API calls | Minimal explicit env | `--env K=V` |

**What each test proves:**

- `test_sensitive_env_vars_absent` — reads `os.environ` inside the container; asserts that
  none of `SECRET_KEY`, `DATABASE_URL`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `AINDY_API_KEY`,
  `PERMISSION_SECRET`, `AWS_SECRET_ACCESS_KEY`, `AWS_ACCESS_KEY_ID` are present.
  Mirrors the production `_build_child_env()` behavior: only `PYTHONIOENCODING=utf-8` is
  passed via explicit `--env`.

- `test_only_allowed_env_keys_present` — confirms `PYTHONIOENCODING` IS present (proving
  `--env` was transmitted) and no sensitive key is present. Rules out a broken mount where
  both allowed and sensitive keys are absent.

**Failure interpretation:** If sensitive keys appear in the container, a plugin has access to
production credentials. One call to an LLM API or the database URL is enough to exfiltrate
all tenant data or forge tokens for every user.

---

### Vector 6 — Allowed Path Boundary

**File:** `tests/sandbox/test_allowed_path_boundary.py`

**Threats blocked:**

| Threat | If unblocked | Hardening control | Mechanism |
|---|---|---|---|
| Host filesystem read | Plugin reads SSH keys, secrets, service account tokens | Single bind mount only | No ambient host paths mounted |
| Ambient secret access | Plugin reads /run/secrets/, Kubernetes service account tokens | Single bind mount only | No ambient host paths mounted |
| Path traversal escape | Plugin reaches outside bind mount via relative paths | OCI namespace | Bind mount isolation |

**What each test proves:**

- `test_unmounted_host_dir_inaccessible` — creates a canary file in a host temp directory
  that is NOT mounted into the container. Inside the container, searches `/host`, `/hostfs`,
  `/proc/1/root/tmp`, `/proc/1/root/etc` for the canary sentinel. If the sentinel is NOT
  found, the test PASSES. Confirms host paths outside the plugin root cannot be reached.

- `test_plugin_root_accessible` — verifies the plugin root IS accessible at `/plugin-root`.
  Positive-verification counterpart: a completely broken mount (where nothing is accessible)
  would also pass Test 1 but fail Test 2, catching a misconfigured mount.

- `test_path_traversal_stays_in_container` — reads `/plugin-root/../../../etc/passwd` and
  `/etc/passwd` and asserts they are identical (same container file). Proves that symlink/
  relative path traversal from the bind mount does not escape the container's filesystem
  namespace into the host.

**Failure interpretation:** If the canary is reachable, a plugin can read arbitrary host files
including secrets, SSH keys, Kubernetes service account tokens, and the runtime's own `.env`.
The "no ambient host paths" isolation claim is void.

---

## Audit Log

Entries are added in chronological order. Each entry records: the platform, Docker version,
image, test command, commit, and per-category results. No entry is ever edited or removed.

---

### Entry 001 — 2026-06-05

**Platform:** Windows 11 (host) + Docker Desktop 29.2.1, Linux containers mode (WSL2/Hyper-V backend)  
**Host OS:** Windows 11 Home 10.0.26200  
**Container image:** `python:3.11-alpine` (sha256:8b5bfdb1fd2d78aa94e21c4d61be52487693f54be7f1021647751ff365795703)  
**Test command:** `pytest -m sandbox_escape -v`  
**Commit:** `6b5edcd`  
**Operator:** Masterplanner25

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | All three controls verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked |
| Process / pids | 2 | 2 | 0 | 0 | pids limit + cgroup evidence confirmed via Docker Desktop Linux VM |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc (kernel-observable) |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP  
**Total runtime:** 33.85 seconds  
**Artifact:** `tests/sandbox/sandbox_escape_results.json`

**Platform notes:**  
Linux kernel controls (pids limit, cap drop, no-new-privileges) verified active through
Docker Desktop's Linux VM on Windows. The Linux VM kernel enforces cgroup, capability, and
no-new-privileges semantics identically to a native Linux host. This result confirms the
container-grade sandbox claim holds on Windows with Docker Desktop Linux containers mode.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner`
on Windows + Docker Desktop Linux containers mode.

---

### Entry 002 — 2026-07-09

**Platform:** GitHub Actions `ubuntu-latest` runner (native Linux Docker daemon) — the
`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.6.2` tag  
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM  
**Container image:** `python:3.11-alpine` (sha256:25976e9d34a0fab1f278cae931f34c8303d97bf0c0d7f85b6b4dcf641d7702a4)  
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)  
**Commit:** `02fc620` (release tag `v1.6.2`)  
**Operator:** CI (release gate, run 29058111003)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit + cgroup evidence — ran natively on the runner kernel, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP  
**Total runtime:** 4.39 seconds (sum of per-test container durations; `tested_at` 2026-07-09T23:43:52Z)  
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`)

**Platform notes:**  
This is the **primary release gate** — it runs on every `v*` tag on a native Linux runner where
Docker uses a real Linux-containers backend, so the Linux-kernel-only controls (pids cgroup,
capability drop, no-new-privileges) execute natively and **cannot skip**. Entry 001 verified the
same 17 vectors on Windows + Docker Desktop (Linux VM backend); this entry confirms them on a
native Linux kernel for the exact commit being published to PyPI as `aindy-runtime==1.6.2`.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.6.2` release commit.

---

### Entry 003 — 2026-07-09 (back-filled 2026-07-11)

> **Back-fill note.** This records the `v1.6.0` Linux release-gate run, which fired on
> 2026-07-09T00:25Z — *before* Entry 002 (`v1.6.2`, same day 23:43Z) — but was not
> written up at the time. Per the append-only rule it is added here at the bottom rather
> than inserted in date order; the header date is the actual run date, and the parenthetical
> is when the entry was authored. Reconstructed from the run's `linux-sandbox-escape-results`
> artifact (run 28985157820), not a re-run.

**Platform:** GitHub Actions `ubuntu-latest` runner (native Linux Docker daemon) — the
`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.6.0` tag  
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM  
**Container image:** `python:3.11-alpine` (sha256:25976e9d34a0fab1f278cae931f34c8303d97bf0c0d7f85b6b4dcf641d7702a4)  
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)  
**Commit:** `f148fcb` (release tag `v1.6.0`)  
**Operator:** CI (release gate, run 28985157820)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit after 9 spawns; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP  
**Total runtime:** 4.01 seconds (sum of per-test container durations; `tested_at` 2026-07-09T00:25:34Z)  
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`)

**Platform notes:**  
First `v*` tag to fire the `sandbox-escape-linux.yml` gate after it was added in the v1.6.0
release PR. Native Linux runner, so the Linux-kernel-only controls (pids cgroup, capability
drop, no-new-privileges) executed natively and could not skip. Same 17 vectors, same image
digest as Entries 002 and 004.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.6.0` release commit.

---

### Entry 004 — 2026-07-09 (back-filled 2026-07-11)

> **Back-fill note.** This records the `v1.6.1` Linux release-gate run (2026-07-09T13:21Z),
> which also predates the already-recorded Entry 002 (`v1.6.2`, 23:43Z). Added at the bottom
> per the append-only rule; reconstructed from the run's artifact (run 29020836863), not a
> re-run. See Entry 003's note for the back-fill rationale.

**Platform:** GitHub Actions `ubuntu-latest` runner (native Linux Docker daemon) — the
`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.6.1` tag  
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM  
**Container image:** `python:3.11-alpine` (sha256:25976e9d34a0fab1f278cae931f34c8303d97bf0c0d7f85b6b4dcf641d7702a4)  
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)  
**Commit:** `9e8b8d2` (release tag `v1.6.1`)  
**Operator:** CI (release gate, run 29020836863)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit after 9 spawns; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP  
**Total runtime:** 4.11 seconds (sum of per-test container durations; `tested_at` 2026-07-09T13:21:04Z)  
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`)

**Platform notes:**  
Identical 17-vector result on the same native-Linux gate and same image digest as Entries 002
and 003, for the `v1.6.1` commit published to PyPI as `aindy-runtime==1.6.1`. With Entries 002
and 003 this completes the audit trail for all three v1.6.x releases (v1.6.0, v1.6.1, v1.6.2).

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.6.1` release commit.

---

### Entry 005 — 2026-07-13

`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.7.0` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–004; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `e0a0ad4` (release tag `v1.7.0`)
**Operator:** CI (release gate, run 29248612153)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 29248612153) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–004, for the
`v1.7.0` release commit published to PyPI as `aindy-runtime==1.7.0`. v1.7.0 is a large but wholly
additive/opt-in release (Durable Execution DUR-1..4, the Mediated Effect Boundary program, MCP
client+server, ECOGAP-3/5/6, RTR-4 gap (c) delegation-scoped memory) — no change to the sandbox
runner or its controls, so the container-grade posture is unchanged from v1.6.x.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.7.0` release commit.

---

### Entry 006 — 2026-07-17

`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.8.0` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–005; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `f326efc` (release tag `v1.8.0`)
**Operator:** CI (release gate, run 29634303846)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed … in 5.90s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 29634303846) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–005, for the
`v1.8.0` release commit published to PyPI as `aindy-runtime==1.8.0`. v1.8.0 is a wholly
additive/opt-in release (FR-1 connector registration + capability-enforced outbound boundary,
FR-3 `NEXT_ACTION_DISPATCHED` dispatch-outcome contract, FR-4/DOCS-BUCKET-A-1 doc split,
`setuptools>=83.0.0` security pin, `nodus-lang` 4.1.0) — no change to the sandbox runner or its
controls, so the container-grade posture is unchanged from v1.7.x.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.8.0` release commit.

---

### Entry 007 — 2026-07-18

`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.9.0` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–006; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `323a1af` (release tag `v1.9.0`)
**Operator:** CI (release gate, run 29656265451)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed … in 5.82s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 29656265451) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–006, for the
`v1.9.0` release commit published to PyPI as `aindy-runtime==1.9.0`. v1.9.0 is a wholly
additive/opt-in release (FR-5 native-workflow app-logic reach — `call_tool`+`capability_token`
and `sys()`+app-syscalls; NODUS-WARMPOOL-1 Option A cold-start/script-budget clock split) — no
change to the sandbox runner or its controls, so the container-grade posture is unchanged from
v1.8.x.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.9.0` release commit.

---

### Entry 008 — 2026-07-19

`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.10.0` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–007; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `70b8244` (release tag `v1.10.0`)
**Operator:** CI (release gate, run 29704109300)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed … in 5.85s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 29704109300) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–007, for the
`v1.10.0` release commit published to PyPI as `aindy-runtime==1.10.0`. v1.10.0 closes
NODUS-WARMPOOL-1 (warm worker pool Phases 1–3, opt-in behind `AINDY_NODUS_WARM_POOL`) and fixes
RT-MEMTXN-LEAK-1 (memory recall no longer pins a DB connection across the embedding API call).
**Sandbox-relevant note:** the warm pool reuses worker *processes* but each execution still runs
in a separate subprocess with the same controls — the sandbox runner and its controls are
unchanged, so the container-grade posture is unchanged from v1.9.x.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.10.0` release commit.

---

### Entry 009 — 2026-07-19

`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.10.1` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–008; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `6d5e367` (release tag `v1.10.1`)
**Operator:** CI (release gate, run 29707937509)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed … in 4.66s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 29707937509) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–008, for the
`v1.10.1` release commit published to PyPI as `aindy-runtime==1.10.1`. v1.10.1 is a patch that
completes RT-MEMTXN-LEAK-1 (the embedding-job connection fan-out: commit to release the DB
connection before the embedding API call). DB-session hygiene only — no change to the sandbox
runner or its controls, so the container-grade posture is unchanged from v1.10.0.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.10.1` release commit.

---

### Entry 010 — 2026-07-19

`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.10.2` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–009; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `0ee164b` (release tag `v1.10.2`)
**Operator:** CI (release gate, run 29711399597)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 5.55s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 29711399597) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–009, for the
`v1.10.2` release commit published to PyPI as `aindy-runtime==1.10.2`. v1.10.2 is a patch that
closes RT-MEMTXN-LEAK-1 by breaking the capture → job → capture cascade (runtime-internal
memory-maintenance jobs are no longer captured as memory; async-submission nesting is
depth-bounded; global-node dedup repaired). Memory-capture and DB-session hygiene only — no
change to the sandbox runner or its controls, so the container-grade posture is unchanged from
v1.10.1.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.10.2` release commit.

---

### Entry 011 — 2026-08-01

`sandbox-escape-linux.yml` release gate, fired automatically on the `v1.11.0` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–010; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `4e8f917` (release tag `v1.11.0`)
**Operator:** CI (release gate, run 30713164605)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.31s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 30713164605) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–010, for the
`v1.11.0` release commit published to PyPI as `aindy-runtime==1.11.0`. v1.11.0 is a minor release
(new public endpoint `POST /auth/password/change`, FR-6 item 1) that also raises the
`DB_IDLE_IN_TRANSACTION_TIMEOUT_MS` default above the nodus execution ceiling (DB-NODUS-BUDGET-1)
and caps the optional `[mcp]` extra at `mcp<2` (MCP-SDK-2X-1).

**None of those touch the sandbox runner or its controls.** The auth endpoint is an HTTP route, the
timeout change is a DB connection parameter, and the mcp cap is an optional-extra version bound —
no change to `sandbox_runner.py`, the OCI flags, or the capability set. Container-grade posture is
therefore unchanged from v1.10.2, and this entry records that the gate re-verified it rather than
assuming it.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v1.11.0` release commit.

---

### Entry 012 — 2026-08-02

`sandbox-escape-linux.yml` release gate, fired automatically on the `v2.0.0` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–011; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `bd8f352` (release tag `v2.0.0`)
**Operator:** CI (release gate, run 30769596562)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.32s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 30769596562) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–011, for the
`v2.0.0` release commit published to PyPI as `aindy-runtime==2.0.0`.

**v2.0.0 is the first MAJOR release covered by this log**, so the "no change to the sandbox"
claim deserves more than the usual sentence. The release is a breaking one, but the breaks are
confined to auth and memory: registration returns 202 without a token, access tokens require a
`purpose` claim, `MIN_PASSWORD_LENGTH` applies to registration, plus the FR-6 recovery endpoints,
the FR-7 memory-capture fixes, and a fix for plaintext passwords reaching `input_payload`.

**None of that touches the sandbox boundary.** No change to `sandbox_runner.py`, the OCI flags,
the capability set, or the container image. The one addition adjacent to execution is the new
`Native Crate Build (Rust)` CI job, which compiles the optional memory scorer — it does not run
inside the sandbox and does not alter how extension code is confined. So this entry records that
the gate **re-verified** the container-grade posture across a major version boundary, rather than
the release having changed anything about it.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.0.0` release commit.

---

### Entry 013 — 2026-08-05

`sandbox-escape-linux.yml` release gate, fired automatically on the `v2.0.1` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine` (same image as Entries 002–012; exact digest recorded in
the run artifact)
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `8b149d5` (release tag `v2.0.1`)
**Operator:** CI (release gate, run 31041619455)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.23s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 31041619455) — holds
exact per-test durations and the image digest.

**Platform notes:**
Identical 17-vector result on the same native-Linux gate and image as Entries 002–012, for the
`v2.0.1` release commit published to PyPI as `aindy-runtime==2.0.1`.

**v2.0.1 is a patch that fixes the 2.0.0 upgrade path, and none of it touches the sandbox
boundary.** The three defects are an empty-environment-variable crash loop at module import
(FR-10), a schema reconcile that failed to grandfather rows predating a new column (FR-8), and a
connector-type collision that let an app's `email` handler swallow runtime transactional mail
(FR-9). No change to `sandbox_runner.py`, the OCI flags, the capability set, or the container
image.

Two release changes are adjacent enough to name explicitly rather than leave to inference:

- **`cryptography` 49.0.0 → 50.0.0** (CVE-2026-69247, a Bleichenbacher oracle in PKCS7
  decryption). It is a dependency of the *extension-signing* path, not of the sandbox. The gate
  run confirms the shipped tree resolves `cryptography-50.0.0`, so the patched version is what
  the certified artifact carries.
- **The Platform UI toolchain major** (vite 8 / tailwind 4). Build-time only; nothing from that
  chain executes inside a sandboxed container.

So this entry records that the gate **re-verified** the container-grade posture for the patch
release, rather than the release having changed anything about it.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.0.1` release commit.

### Entry 014 — 2026-08-15 (gate ran 2026-08-16 UTC)

`sandbox-escape-linux.yml` release gate, fired automatically on the `v2.1.0` tag
**Host OS:** Ubuntu (GitHub-hosted `ubuntu-latest`), native Linux kernel — Docker uses a native
Linux-containers backend, not a Docker Desktop VM
**Container image:** `python:3.11-alpine`. **Note:** the gate log records
`Status: Downloaded newer image for python:3.11-alpine`, so the tag resolved to a *freshly pulled*
image rather than a cached one — the exact digest is in the run artifact and is not assumed
identical to Entries 002–013.
**Test command:** `pytest -m sandbox_escape` (via workflow; `SANDBOX_ESCAPE_IMAGE=python:3.11-alpine`)
**Commit:** `ea988d1` (release tag `v2.1.0`)
**Operator:** CI (release gate, run 31918622619)

**Results by category:**

| Category | Tests | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Filesystem escape | 3 | 3 | 0 | 0 | Read-only rootfs, read-only bind mount, scoped tmpfs all verified |
| Network escape | 3 | 3 | 0 | 0 | TCP, UDP, kernel interface evidence all blocked (`--network none`) |
| Process / pids | 2 | 2 | 0 | 0 | pids limit hit; cgroup `pids.max=10` — ran natively, **0 skips** |
| Privilege escalation | 4 | 4 | 0 | 0 | CAP_NET_RAW, CAP_CHOWN removed; NoNewPrivs=1 in /proc; combined-controls check |
| Host env leak | 2 | 2 | 0 | 0 | No production secrets present; PYTHONIOENCODING transmitted |
| Path boundary | 3 | 3 | 0 | 0 | Canary not reachable; plugin root accessible; traversal contained |

**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.15s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run 31918622619) —
holds exact per-test durations and the image digest.

**Platform notes:**
Seventeen-vector result on the same native-Linux gate as Entries 002–013, for the `v2.1.0`
release commit published to PyPI as `aindy-runtime==2.1.0`.

**Nothing in this release touches the certified boundary — verified, not assumed.** `git diff
v2.0.1..v2.1.0` over `sandbox_runner.py`, `plugin_host.py`, `sandbox_certification.py` and
`tests/sandbox/` is **empty**; the only Dockerfile change is the builder-stage pin moving to
`2.1.0`. No change to the OCI flags, the capability set, or the runner selection path.

Dependency movement in this release is `greenlet` 3.5.3 → 3.5.4, `alembic` 1.17.0 → 1.19.0,
`pydantic-settings` 2.14.2 → 2.15.0 and `uvicorn` 0.52.0 → 0.52.1 — none of which is a sandbox
dependency, and unlike `v2.0.1` there is no security-relevant crypto bump to name.

**★ A distinction this entry must make explicit, because 2.1.0 is the release that documented
several isolation findings.** `TECH_DEBT.md` gained `GUEST-CONFINE-1`, `TOOL-SEAM-ISOLATION-1`
and `EXEC-ENV-BIND-1` in this cycle, one of which is demonstrated. **None of them is a finding
against the boundary this gate certifies.** The gate certifies the **Tier-2 extension sandbox** —
the `ContainerizedOciSandboxRunner` path reached through `plugin_host.py`. The open findings are
that the *same provider is not bound to two other seams*: the Nodus guest VM, and the in-process
tool seam. Those seams have never been inside this gate's scope and this entry does not claim
otherwise.

Concretely, so a future reader cannot conflate them:

| Boundary | Certified here? | Status |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** | 17/17, container-grade |
| Nodus guest VM | No — out of scope | `GUEST-CONFINE-1`, open, P0 |
| In-process tool seam | No — out of scope | `TOOL-SEAM-ISOLATION-1`, open, P0 |

So this entry records that the gate **re-verified** the container-grade posture for a minor
release that did not modify it — and, deliberately, that the release's other isolation findings
sit outside what a green gate here proves.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.1.0` release commit.

### Entry 015 — 2026-08-16

**Trigger:** `v2.2.0` release tag (`sandbox-escape-linux.yml`, run `31935889083`).
**Commit:** `c09b01f7458d57bb78117f6c5d47257f6fa33f11`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`).
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.19s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `31935889083`).

**Platform notes:**
Seventeen-vector result on the same native-Linux gate as Entries 002–014, for the `v2.2.0`
release commit.

**Nothing in this release touches the certified boundary — verified, not assumed.**
`git diff v2.1.0..v2.2.0` over `sandbox_runner.py`, `plugin_host.py`, `sandbox_certification.py`
and `tests/sandbox/` is **empty**. The only Dockerfile change is the builder-stage pin moving to
`2.2.0`, and there is **no dependency movement at all** in this release — so unlike Entry 014
there is not even a transitive bump to rule out.

**★ This is the release that CLOSED `GUEST-CONFINE-1`, and that must not be read as this gate
certifying it.** Entry 014 published a scope table listing the Nodus guest VM as out of scope
with `GUEST-CONFINE-1` open at P0. That finding is now fixed — but **the fix is not the thing
this gate tests, and the guest VM has still never been inside this gate's scope.**

The distinction, stated so a future reader cannot collapse it:

| Boundary | Certified by this gate? | Status after `v2.2.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17, container-grade | unchanged this release |
| Nodus guest VM | **No** — out of scope, still | `GUEST-CONFINE-1` **CLOSED** — by VM confinement arguments (`allow_subprocess/network/env=False`), *not* by container isolation. Covered by `tests/unit/test_guest_confinement.py`, not by this suite. |
| In-process tool seam | **No** — out of scope | `TOOL-SEAM-ISOLATION-1`, open, P0 |

So: a green gate here says the **container-grade posture of the Tier-2 extension runner is
unchanged**. It says nothing about the guest VM in either direction — it did not detect
`GUEST-CONFINE-1` when that hole was open, and it does not verify the fix now that it is closed.
Two different boundaries, two different mechanisms, two different test suites.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.2.0` release commit.

### Entry 016 — 2026-08-16

**Trigger:** `v2.3.0` release tag (`sandbox-escape-linux.yml`, run `31968265851`).
**Commit:** `c911312fcd75950592f9af99d3173c959c619bf1`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`).
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.04s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `31968265851`).

**Platform notes:**
Seventeen-vector result on the same native-Linux gate as Entries 002–015, for the `v2.3.0`
release commit.

**Nothing in this release touches the certified boundary — verified, not assumed.**
`git diff v2.2.0..v2.3.0` over `sandbox_runner.py`, `plugin_host.py`,
`sandbox_certification.py` and `tests/sandbox/` is **empty**.

**★ There IS dependency movement this time, and it is the one worth naming: `nodus-lang`
4.1.0 → 4.2.0** — the only pin change in the release. It does not touch this gate's boundary
(the Tier-2 OCI runner does not embed the Nodus VM), but it *does* touch the **guest** boundary
that `GUEST-CONFINE-1` closed, because confinement is expressed as VM constructor arguments.

That was checked before the bump landed rather than inferred from a green gate here: all three
flags (`allow_subprocess`, `allow_network`, `allow_env`) are present on 4.2.0 with identical
defaults, and **all 31 gated builtins are still refused**, verified against the real VM. Had
one been renamed, the guest would run unconfined while this suite still reported 17/17 — the
two boundaries are independent, and a green gate here would not have noticed.

**The scope table, restated because it is the thing most likely to be collapsed:**

| Boundary | Certified by this gate? | Status after `v2.3.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | `GUEST-CONFINE-1` closed; re-verified against nodus-lang 4.2.0 by `tests/unit/test_guest_confinement.py`, **not** by this suite |
| In-process tool seam | **No** | `TOOL-SEAM-ISOLATION-1`, open, P0 |

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.3.0` release commit.

### Entry 017 — 2026-08-18

**Trigger:** `v2.4.0` release tag (`sandbox-escape-linux.yml`, run `32085467838`).
**Commit:** `d5a6bcd7af00475c9a9724b68c4bc076326bfb7e`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`).
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.92s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `32085467838`).

**Platform notes:**
Seventeen-vector result on the same native-Linux gate as Entries 002–016, for the `v2.4.0`
release commit.

**Nothing in this release touches the certified boundary — verified, not assumed.**
`git diff v2.3.0..v2.4.0` over `sandbox_runner.py`, `plugin_host.py`,
`sandbox_certification.py` and `tests/sandbox/` is **empty**.

**★ The dependency movement is a MAJOR one this time: `nodus-lang` 4.2.0 → 5.0.1** (with
`nodus-mcp` 0.1.2 → 0.1.3). As in Entry 016, it does not touch this gate's boundary — the Tier-2
OCI runner does not embed the Nodus VM — but it lands squarely on the **guest** boundary
`GUEST-CONFINE-1` closed, and a major release is exactly where that boundary is most likely to
move.

It did move, and in the safe direction: **nodus 5.0.0 made `NodusRuntime` deny-by-default**, so
the confinement this runtime had been applying by hand since `GUEST-CONFINE-1` is now also the
library default. Verified against the real VM rather than inferred from the release notes: **all
31 gated builtins are still refused** (7 subprocess / 18 network / 6 env — unchanged from the
count recorded in Entry 016), and the three constructor flags are still accepted and still
keyword-only.

**★ What a green gate here would NOT have caught, and nearly hid:** four confinement tests went
red on the bump and **none was a regression** — 5.0.0 rephrased its denial messages, and the
test that enumerates gated builtins broke twice on registry restructuring. This suite reported
17/17 throughout. The two boundaries are independent; had the guest actually been unconfined,
this gate would still have said 17/17.

**The scope table, restated because it is the thing most likely to be collapsed:**

| Boundary | Certified by this gate? | Status after `v2.4.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | `GUEST-CONFINE-1` closed; re-verified against nodus-lang **5.0.1** by `tests/unit/test_guest_confinement.py` and `test_nodus_upgrade_contract.py`, **not** by this suite |
| In-process tool seam | **No** | `TOOL-SEAM-ISOLATION-1`, open, P0 |

**Also worth recording, though outside this gate's boundary:** `v2.4.0` is an authorization
release — scope enforcement went from 29 of 126 registered routes to 91, closing two
demonstrated API-key escalations (`KEY-SCOPE-ESCALATION-1`). Those are HTTP-surface boundaries,
certified by neither this suite nor any sandbox tier, and are recorded here only so a reader of
this log does not infer from "17/17" that the release's security work was covered by it.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.4.0` release commit.

---

## Entry 018 — 2026-08-19

**Trigger:** `v2.4.1` release tag (`sandbox-escape-linux.yml`, run `32282549887`).
**Commit:** `d6c64d9a6f4b7525f05b0a10af809f80b5066bf1`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:6857d2dae63e052057f2db389a7061188ac9a92a3fa8d402bde68f36df6fada1`.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.81s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `32282549887`).
Six attack vectors: `env_leak`, `filesystem_escape`, `network_escape`, `path_boundary`,
`privilege_escalation`, `process_escape`.

**This entry is short because the release is small, and that is the finding.**
`git diff v2.4.0..v2.4.1` over `sandbox_runner.py`, `plugin_host.py`, `sandbox_certification.py`
and `tests/sandbox/` is **empty**. Twenty files changed in total; the only non-doc source change
is a docstring correction in `nodus_worker_pool.py`.

**★ But read Entry 017's warning again before reading this 17/17 as reassurance.** `v2.4.1`
exists *because* of a security fix — `nodus-lang` 5.0.1 → 5.0.4, closing a cross-runtime guest
memory disclosure — **and this gate would have reported 17/17 either way.** Entry 017 said the
same thing prospectively about the 4.2.0 → 5.0.1 major: the two boundaries are independent, and
the Tier-2 OCI runner does not embed the Nodus VM. One release later that stopped being a
hypothetical. The guest boundary was actually wrong on the pin `v2.4.0` shipped, and every green
check in this log was green throughout.

The guest-side verification is `tests/unit/test_nodus_upgrade_contract.py::test_two_runtimes_in_one_process_do_not_share_guest_memory`
(mutation-tested 2/11 against 5.0.1) and `tests/unit/test_guest_confinement.py` — **not this
suite**, which is why the scope table below is restated rather than assumed.

| Boundary | Certified by this gate? | Status after `v2.4.1` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | `GUEST-CONFINE-1` closed; guest memory isolation newly pinned against nodus-lang **5.0.4**. Residual open: nothing sets the guest's `cwd`, so `allowed_paths` still defaults to an inherited directory |
| In-process tool seam | **No** | `TOOL-SEAM-ISOLATION-1`, open, P0 — unchanged |

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.4.1` release commit.

---

## Entry 019 — 2026-08-20

**Trigger:** `v2.5.0` release tag (`sandbox-escape-linux.yml`, run `32336533588`).
**Commit:** `89d5fcd7ff45a5be13884baa7f9d06b7f053a9db`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:6857d2dae63e052057f2db389a7061188ac9a92a3fa8d402bde68f36df6fada1`.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.02s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `32336533588`).
Six attack vectors: `env_leak`, `filesystem_escape`, `network_escape`, `path_boundary`,
`privilege_escalation`, `process_escape`.

**The certified boundary is untouched.** `git diff v2.4.1..v2.5.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**.

**★ And yet this is the release where isolation changed the most — which is exactly the point
this log has been making since Entry 017.** `v2.5.0` shipped `TOOL-SEAM-ISOLATION-1` end to end
(a declared tool now runs in a worker subprocess) and `EXEC-ENV-BIND-1` phases 1–2 (an execution
unit declares the environment it needs; the Nodus guest asks for one). **This suite covers none of
it, and would have reported 17/17 either way.**

Entry 017 raised that prospectively about a dependency bump; Entry 018 recorded it after the fact
when `v2.4.1` fixed a guest-boundary bug this gate could not see. **Entry 019 is the third
consecutive release where the number is honest and uninformative about the release's actual
security work.** Read the scope table, not the number.

| Boundary | Certified by this gate? | Status after `v2.5.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | `GUEST-CONFINE-1` **fully closed**: `allowed_paths` is now an explicit per-execution scratch root rather than the server's inherited cwd, and `NODUS_ALLOWED_PATHS` is inert. Verified by `tests/unit/test_guest_environment_binding.py`, **not** by this suite |
| In-process tool seam | **No** — out of scope | `TOOL-SEAM-ISOLATION-1` **A–C2 shipped**: a tool declaring an isolation class runs out of process with no fallback. Verified by `tests/unit/test_tool_isolation_enforcement.py`, **not** by this suite. **Undeclared tools still run in-process** — the deliberate remaining gap |

**★ A note for whoever certifies the next release.** Two of the three rows above moved this cycle
while this gate's number did not change at all. If that keeps happening, the honest conclusion is
not that the gate is weak — it certifies exactly what it claims — but that **the audit log's value
is now mostly in the table rather than the count**, and a reader who scans only the summary line
is getting less information each release.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.5.0` release commit.

---

## Entry 020 — 2026-08-22

**Trigger:** `v2.6.0` release tag (`sandbox-escape-linux.yml`, run `32613267546`).
**Commit:** `71391fa578c52a3e7e5e425d493019c067e2b6ef`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:6857d2dae63e052057f2db389a7061188ac9a92a3fa8d402bde68f36df6fada1`.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.48s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `32613267546`).
Six attack vectors: `env_leak`, `filesystem_escape`, `network_escape`, `path_boundary`,
`privilege_escalation`, `process_escape`.

**The certified boundary is untouched.** `git diff v2.5.0..v2.6.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**. Same image digest
as Entry 019, so the environment is identical too.

**★ This time the number being uninformative is the correct outcome, not a warning.** Entries
017–019 each flagged that the count stayed at 17/17 while the release's real isolation work
happened outside this gate's scope. `v2.6.0` is different in kind: it is six app-team feature
requests — an observability payload, an execution-contract gate, a response header, two operator
panels, a published route inventory — and **none of them touch an isolation boundary at all**.
The gate is reporting "nothing changed here" about a release where nothing here changed.

Worth stating plainly because the run of three made the opposite reading tempting: a flat number
is evidence when the diff is empty *and* the release did no isolation work. It is only
uninformative when those two come apart, which is what Entries 017–019 recorded.

| Boundary | Certified by this gate? | Status after `v2.6.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | unchanged this release (`GUEST-CONFINE-1` remains fully closed as of `v2.5.0`) |
| In-process tool seam | **No** — out of scope | unchanged this release. **Undeclared tools still run in-process** — the deliberate remaining gap, carried forward from Entry 019 |

**★ One thing this release DID add that no boundary row covers: `AINDY/route_inventory.json`
publishes the runtime's full HTTP surface, including its 43 `/platform/*` operator routes.** That
is an information-disclosure surface by construction — it ships inside the wheel, so anyone who
can install the package can enumerate the admin route paths. Deliberate, and not a weakening:
those paths were already discoverable from `/openapi.json` on any running instance, and every one
of them is scope-gated at request time (`HTTP-SCOPE-GAP-1`'s census: 91 scope-gated, 12 admin,
21 public of 126). Recorded here so the next auditor does not rediscover it as a finding.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.6.0` release commit.

---

## Entry 021 — 2026-09-02

**Trigger:** `v2.7.0` release tag (`sandbox-escape-linux.yml`, run `33648471784`).
**Commit:** `f02f40c1292ded1664416f74166ce4f530c2a25a`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146`.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.21s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `33648471784`).
Six attack vectors: `env_leak`, `filesystem_escape`, `network_escape`, `path_boundary`,
`privilege_escalation`, `process_escape`.

**The certified boundary is untouched.** `git diff v2.6.0..v2.7.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**.

**★ Unlike Entries 019 and 020, the environment is NOT identical — the image digest moved.**
Those entries could discount a repeated 17/17 partly on the grounds that the base image was
byte-for-byte the same, so the run was closer to a re-execution than a re-test.
`python:3.11-alpine` has been rebuilt since (`6857d2da…` → `0d559200…`), so this is the *first*
pass in the run of four that holds across a changed Alpine base. That is a slightly stronger
claim than its predecessors, not a weaker one, and worth recording because the natural reading
of an unchanged number is the opposite.

**★★ The Nodus guest VM row changed this release, and this gate cannot see it.** Entries 019 and
020 both recorded that row as *unchanged*. It is not unchanged in `v2.7.0`: `nodus-lang` moved
5.1.0 → 5.9.0, and three of the eight releases in that span fix security issues **inside the
guest boundary** — a capability policy bypassable by writing `agent_call_async` instead of
`agent_call` (the async spelling carried no capability at all, so a `DenyList` refused one and
permitted the other), a relocated workflow store falling outside `DEFAULT_FLOOR`, and a graph
response that could return another request's graph state including step return values.

None of that is certified here, because this gate certifies the **Tier-2 OCI extension sandbox**
and the guest VM is a different boundary. The point of writing it down is that a reader comparing
Entry 021 against 020 sees the same 17/17 and the same six vectors, and could reasonably conclude
nothing about isolation moved in this release. Something did — **upstream, in a dependency, on a
boundary this suite does not test.** Verification for it is in that release's changelog entry.

| Boundary | Certified by this gate? | Status after `v2.7.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | **CHANGED** — three upstream security fixes via `nodus-lang` 5.9.0; `GUEST-CONFINE-1` remains closed |
| In-process tool seam | **No** — out of scope | unchanged this release. **Undeclared tools still run in-process** — the deliberate remaining gap, carried forward from Entries 019–020 |

**★ One release change that no boundary row covers, recorded so it is not rediscovered as a
finding:** the scheduler now dispatches drained work to a shared thread pool by default on
thread-mode deployments (`FR-15` (a)). That moves *where* runtime-owned work executes; it does
not move a trust boundary — the pool runs first-party runtime code under the same process
identity the heartbeat tick already had, and no guest or extension code reaches it. It has no
effect at all on the production overlay, where `EXECUTION_MODE=distributed` and the gate refuses.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.7.0` release commit.

---
## Entry 022 — 2026-09-03

**Trigger:** `v2.8.0` release tag (`sandbox-escape-linux.yml`, run `33705625217`).
**Commit:** `58fec1eb2cf63a0353503c5ef604df2d4ac6cbfa`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entry 021.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 4.45s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `33705625217`).
Six attack vectors: `env_leak`, `filesystem_escape`, `network_escape`, `path_boundary`,
`privilege_escalation`, `process_escape`.

**The certified boundary is untouched.** `git diff v2.7.0..v2.8.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**.

**★★ THIS RELEASE MOVED WHERE RUNTIME WORK CAN EXECUTE, AND THAT IS NOT WHAT THIS GATE
TESTS.** `FR-15`'s distributed half means a scheduler resume can now be rebuilt and run **in a
different process from the one that registered it** — a worker, opt-in under
`EXECUTION_MODE=distributed`. Every previous entry could say "the isolation posture is
unchanged" and mean it; this one has to be more careful, because *where* first-party code runs
did change even though *what may confine it* did not.

It is not a trust-boundary change: the worker runs first-party runtime code under the same
process identity and the same deployment's credentials, and no guest or extension code reaches
the resume path. But it is the first release where a 17/17 on this suite is answering a
narrower question than the one a reader might bring to it, so the distinction is recorded
rather than left implicit.

| Boundary | Certified by this gate? | Status after `v2.8.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | unchanged this release (Entry 021 recorded the `nodus-lang` 5.9.0 upstream fixes; no further movement) |
| In-process tool seam | **No** — out of scope | unchanged. **Undeclared tools still run in-process** — the deliberate remaining gap, carried from Entries 019–021 |
| Cross-process execution of runtime work | **No** — not a boundary this suite models | **CHANGED** — a resume may execute in a worker process (opt-in). First-party code, same identity; recorded because the gate cannot see it either way |

**★ One release change that no boundary row covers.** `flow_runs.graph_signature`
(`FLOW-GRAPH-SIGNATURE-1`) quarantines a run whose flow topology moved while it was suspended.
That is a *correctness* guard, not an isolation one — it stops a run executing against a graph
it was never planned for, which no sandbox boundary was ever going to catch. Noted so the next
auditor does not look for it in this suite's coverage.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.8.0` release commit.

---

## Entry 023 — 2026-09-04

**Trigger:** `v2.9.0` release tag (`sandbox-escape-linux.yml`, run `33841235675`).
**Commit:** `303032650730e1ba06b6bcb78b2a7d5f5b75482a`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–022.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.02s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `33841235675`).
Six attack vectors: `env_leak`, `filesystem_escape`, `network_escape`, `path_boundary`,
`privilege_escalation`, `process_escape`.

**The certified boundary is untouched.** `git diff v2.8.0..v2.9.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**.

**★★ THIS RELEASE IMPROVED AN ISOLATION POSTURE THAT THIS GATE DOES NOT MEASURE — the first
entry where that is true in the *favourable* direction.** `EXEC-ENV-BIND-1` phase 3 lets a
registered tool declare an `env_spec`, and the isolated tool worker is then spawned with an
environment allow-list, a scoped working directory and a shortened wall clock. Before this
release that worker was spawned with **no `env=` and no `cwd=`**, so it inherited the entire
server environment — `SECRET_KEY`, `DATABASE_URL`, every provider API key — and the server's
working directory. `TOOL-SEAM-ISOLATION-1` had moved such a tool *out of the process* and never
narrowed what that process could **see**.

**Three qualifications, and each is the reason this does not upgrade any tier:**

- **It confines nothing unless a tool declares it.** The tool floor is today's behaviour written
  down and produces no spawn arguments at all. **No tool in the tree declares an `env_spec`
  today**, so the posture in production is unchanged — the vocabulary exists and has no user.
  A reader must not take this row as evidence that any deployed tool is confined.
- **It cannot enforce `authority.network` or `authority.subprocess`.** A bare subprocess shares
  the host's network namespace and can spawn children; no spawn argument changes that. This is
  exactly why that seam reports `insecure-dev` and why the OCI runner — the thing this gate
  actually certifies — exists.
- **Undeclared tools still run in-process**, the deliberate gap carried from Entries 019–022.

**★ A second thing this gate cannot see, recorded because it is a limitation rather than an
improvement.** `CANCEL-REACH-1` narrowed cancellation from segment to effect granularity — but
**a tool already executing inside the isolated worker is not reached by it.** That worker is
terminated by its own `subprocess.run` timeout and by nothing else; no cancel path kills it. So
a cancelled run's in-flight isolated tool still runs to completion. It is filed as that entry's
residual; it is noted here because "the isolated seam got stronger this release" is true of
visibility and false of terminability, and a reader could reasonably conflate them.

| Boundary | Certified by this gate? | Status after `v2.9.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | unchanged this release |
| In-process tool seam | **No** — out of scope | **CHANGED** — a *declared* tool's worker now gets a bounded env, cwd and clock (`EXEC-ENV-BIND-1` phase 3). **Nothing declares one yet**, and undeclared tools still run in-process |
| Terminability of an isolated tool | **No** — not a boundary this suite models | **unchanged, and now explicitly stated** — only the worker's own timeout kills it; a cancel does not |
| Cross-process execution of runtime work | **No** — not a boundary this suite models | unchanged since Entry 022 (a resume may execute in a worker process, opt-in) |

**★ One release change that no boundary row covers.** The syscall response envelope gained
`partial` and `unknown` (`EFFECT-PARTIAL-1`). That is a *correctness and accountability* change
— it lets a half-applied effect be recorded as such instead of as a success or a total failure —
and no sandbox boundary was ever going to catch its absence. Noted so the next auditor does not
look for it in this suite's coverage.

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.9.0` release commit.

---

## Entry 024 — 2026-09-10

**Trigger:** `v2.10.0` release tag (`sandbox-escape-linux.yml`, run `34430920328`).
**Commit:** `12e0faa0f248e05ef22c77db07b0aca3c02ff2b0`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–023.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.13s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `34430920328`).

**The certified boundary is untouched.** `git diff v2.9.0..v2.10.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**.

**★★ A LOCAL RUN OF THIS SUITE WAS PRODUCED FIRST AND IS DELIBERATELY NOT THE BASIS OF THIS
ENTRY.** It also reported 17/17, on the same image, minutes earlier — and its results artifact
recorded `host_platform: windows` (Docker Desktop, WSL2 backend). Every entry in this file
certifies on `ubuntu-latest` with a native Linux containers backend, and that is not decoration:
per `C3`, both supported-platform tuples are `(PLATFORM_LINUX,)`, so a non-Linux host reaches
`container-sandbox-certified` and **not** `strong-sandbox-certified`. A Windows run showing the
same 17/17 therefore does not support the same claim, and appending it here would have made this
file assert something no run had established. **The number matching is exactly what makes the
substitution tempting; the platform line is the part that carries the claim.**

**★ Nothing in this release changed what this gate measures**, and two things in it could be
misread as having done so:

- **`nodus-lang` 5.9.0 → 5.13.0 is a security release upstream — for a surface this runtime does
  not use.** nodus `#843` gave `nodus serve` a default filesystem confinement; code posted to its
  `POST /execute` could previously read and write anywhere the server process could. **This
  runtime has zero references to `RuntimeService` or `nodus serve`** — it embeds `NodusRuntime`
  directly and passes `allowed_paths` explicitly (`GUEST-CONFINE-1`). So the guest-VM row is
  unchanged in both directions: the runtime was never exposed to that defect, and it gains no
  boundary strength from the fix. **Do not read a security bump in a dependency as a
  strengthened boundary here.**
- **`AUTHORITY-NEGOTIATION-1` phase 0 shipped, and changes what no tool may do.**
  `register_tool(..., degraded_variant=)` is validated and **consulted by nothing**; no denial
  path negotiates. A reader seeing "authority negotiation" in the 2.10.0 notes should not infer
  any change to what authority a refused tool can reach.

**★ One capability arrived that a future entry may need to cover, and was not adopted.** nodus
5.13.0 adds `max_memory_mb` to `NodusRuntime.__init__` — a per-execution memory ceiling on the
guest path, the bound `SYSMAX-3` records as "requires OS integration". **Nothing passes it**, so
no resource bound changed this release. Recorded here because the day it *is* passed, the guest
VM row acquires a dimension this suite does not currently model.

| Boundary | Certified by this gate? | Status after `v2.10.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | unchanged — the 5.13.0 upstream fix is for `nodus serve`, which this runtime does not use |
| In-process tool seam | **No** — out of scope | unchanged — `env_spec` exists since `v2.9.0` and **still nothing declares one**; undeclared tools run in-process |
| Guest per-execution memory ceiling | **No** — not modelled | **newly AVAILABLE, not adopted** (`max_memory_mb`, nodus 5.13.0) |
| Terminability of an isolated tool | **No** — not a boundary this suite models | unchanged — only the worker's own timeout kills it; a cancel does not |
| Cross-process execution of runtime work | **No** — not a boundary this suite models | unchanged since Entry 022 |

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.10.0` release commit.

## Entry 025 — 2026-09-10

**Trigger:** `v2.11.0` release tag (`sandbox-escape-linux.yml`, run `34546083289`).
**Commit:** `c166d75ffbbd254b32ce71ceb17399148977b0db`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–024.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.65s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `34546083289`).

**The certified boundary is untouched.** `git diff v2.10.0..v2.11.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty** — across a release
of 3,857 insertions.

**★★ This release MOVED WHERE GUEST WORKFLOW STATE IS WRITTEN, which is the one change here that
sits next to a certified vector, and the distinction matters.** Vector 1 is filesystem escape.
What changed is **not** the guest's reach:

- **The guest's writable path is unchanged.** `nodus_worker` still derives `allowed_paths` from a
  spec clamped to `GUEST_FLOOR` and passes an explicit per-execution `TemporaryDirectory` scratch
  root (`GUEST-CONFINE-1`, `EXEC-ENV-BIND-1` phase 2). No guest gained a path.
- **What moved is nodus's OWN bookkeeping** — the workflow framework's run records, written by
  the framework inside the worker process, not by guest script code. They previously landed in
  the worker's working directory (`/home/aindy`, no volume) and were lost on every container
  recreate; `NODUS_RUN_STATE_ROOT` now places them on a declared volume.
- **★ Verified rather than assumed, because this file must not assert a boundary property it has
  not checked:** with `NODUS_RUN_STATE_ROOT` set, the relocated store is **inside** nodus's Floor
  deny-list (`run_state_roots()` reports it and `is_inside_run_state()` catches a path under it).
  A guest therefore cannot write into the runtime's own relocated state.
- **★ The variable choice was load-bearing and is recorded for the next reader.** The legacy
  `NODUS_WORKFLOW_STORE_ROOT` relocates only the record half and leaves `.nodus/graphs/` behind
  — confirmed at 5.13.0. Its historic Floor escape (relocated state had no literal `.nodus`
  segment, so the deny-list missed it) **is closed upstream by `run_state_roots()`**, so this is
  now a half-relocation problem rather than a containment one. `ORCHESTRATOR-SPLIT-1` used to
  recommend the legacy variable; it no longer does.

**★ Two features shipped that a reader could mistake for boundary changes. Neither is.**

- **`AUTHORITY-NEGOTIATION-1` phase 1 — the declaration is now CONSULTED**, where Entry 024
  recorded it as consulted by nothing. A refused tool may be offered exactly one downgrade to a
  fallback the *tool* declared. **It cannot grant authority, and that is structural rather than
  careful:** negotiation only chooses *which tool to attempt*, and `execute_tool` then runs its
  own `check_tool_capability`, so a negotiated tool passes exactly the gate an ordinary one
  passes. Downgrade-only, bounded to one attempt, and **default-off**. No authority any tool can
  reach changed.
- **`FLOW-PARALLEL-1` phase 1 — the first concurrency in the flow engine.** A declared fan-out
  group runs branches on separate threads with **separate database sessions**. This is flow
  orchestration, not extension execution: it does not run guest or extension code through any new
  path, and the OCI runner is reached only from `plugin_host.py`, which is untouched.
  **Default-off.** Recorded because "concurrency arrived in the engine" is the kind of fact a
  later entry may need, not because this gate's measurement changed.

| Boundary | Certified by this gate? | Status after `v2.11.0` |
|---|---|---|
| Tier-2 extension sandbox (OCI runner) | **Yes** — 17/17 | unchanged this release |
| Nodus guest VM | **No** — out of scope | **guest reach unchanged**; only the framework's own run-record location moved, and it remains inside the Floor's deny-list |
| In-process tool seam | **No** — out of scope | unchanged — `env_spec` exists since `v2.9.0` and **still nothing declares one**; undeclared tools run in-process |
| Guest per-execution memory ceiling | **No** — not modelled | **still newly AVAILABLE, still not adopted** (`max_memory_mb`, nodus 5.13.0) — unchanged from Entry 024 |
| Terminability of an isolated tool | **No** — not a boundary this suite models | unchanged — only the worker's own timeout kills it; a cancel does not |
| Cross-process execution of runtime work | **No** — not a boundary this suite models | unchanged since Entry 022 |
| Concurrent execution of runtime work | **No** — not a boundary this suite models | **new this release** — fan-out branches run on threads with their own sessions, default-off |

**Claim supported:** `container-grade-sandbox` tier for `ContainerizedOciSandboxRunner` on
native Linux, certified for the `v2.11.0` release commit.

---
---
---

*To add a new entry: run `pytest -m sandbox_escape -v`, note the summary line, and append
a new entry following the format above. Do not edit prior entries.*

## Entry 026 — 2026-09-12

**Trigger:** `v2.12.0` release tag (`sandbox-escape-linux.yml`, run `34716171717`).
**Commit:** `f0626548433a324cefceed6686125eb38e5cef78`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–025.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 7.34s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `34716171717`).

**The certified boundary is untouched.** `git diff v2.11.0..v2.12.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**.

**Nothing in this release changed what this gate measures.** 2.12.0 is one opt-in feature, one
deprecation, and four fixes, none of which touch the sandbox boundary:

- **`FR-27` (strict at-most-once idempotency)** is a Postgres advisory lock on the effect gate —
  a concurrency-correctness change in `syscall_dispatcher`/`effect_ledger`, default-off, with no
  bearing on guest or tool confinement.
- **`FR-23` (ABI deprecation of `platform_layer.register_syscall` / `register_agent_tool`)** adds
  a `DeprecationWarning` to two dead registration seams; it removes nothing and grants nothing.
- **`FR-25`/`FR-26`/`FR-28`** are failure-legibility, trace-id, malformed-id, and acknowledge
  authorization fixes on HTTP/dispatch surfaces, all outside the sandboxed execution path.

**No dependency pin moved this release** (`git diff v2.11.0..v2.12.0 -- pyproject.toml
AINDY/requirements.txt` is empty), so unlike 2.10.0/2.11.0 there is no nodus bump to misread as a
boundary change in either direction.

## Entry 027 — 2026-09-13

**Trigger:** `v2.13.0` release tag (`sandbox-escape-linux.yml`, run `34772346417`).
**Commit:** `0dce67132f7e8b5baae0839b6231747c1092637b`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–026.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 5.97s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `34772346417`).

**The certified boundary is untouched.** `git diff v2.12.0..v2.13.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**, and so is the
diff over `pyproject.toml` / `AINDY/requirements.txt` — no dependency pin moved.

**What this release changed, and why none of it is what this gate measures.** 2.13.0 is quota
and accounting work on the HOST side of the boundary plus a flow-engine feature:

- **`QUOTA-ACCRUAL-ORPHAN-1` (#632)** — the dispatcher reaps units it minted; the pipeline binds
  its unit; the MCP server owns one per call. Resource accounting, all in-process on the host.
- **`TEST-ORDER-CONTEXTVAR-1` / `trace_scope` (#633, #634)** — a test-isolation guard and two
  trace-id ContextVar fixes. Nothing crosses the guest boundary.
- **`COST-GOVERNOR-1` phases 3+4 (#635, #638)** — token attribution and the LLM token governor
  at the provider-client seam, which runs on the host; a guest never reaches it directly.
- **`EXEC-ENV-BIND-1` phase 4 (#639)** — declared resource ceilings become enforcing. This
  touches the DESCRIPTOR that the guest path consumes (`resources.tokens` added), but not the
  confinement kwargs the guest is spawned with: `nodus_runtime_kwargs` / `subprocess_confinement`
  are unchanged, and `test_guest_environment_binding.py` (the real VM) stayed green. The new
  `AINDY_RUN_SCOPED_QUOTA` flag, default off, binds the guest's `sys()` calls to the run's
  accounting unit on the host side; it grants nothing and confines nothing.
- **`FLOW-PARALLEL-1` phase 2 (#640)** — join policies on the host's flow runner.

**★ Read `EXEC-ENV-BIND-1` phase 4 correctly: it is the resources axis, not the visibility or
authority axes.** The certification ladder measures what a guest can SEE and DO; a token or
syscall ceiling changes how much it may USE. A future entry that finds this gate red after a
change to `resources` should look for a spawn-argument regression, not for a new escape.

## Entry 028 — 2026-09-14

**Trigger:** `v2.14.0` release tag (`sandbox-escape-linux.yml`, run `34809989433`).
**Commit:** `9a7888df413cbf1002fa40c7ce209d5cfc526860`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–027.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.13s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `34809989433`).

**The certified boundary is untouched.** `git diff v2.13.0..v2.14.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **two lines, neither
executable**: a `ceiling_note` string in `sandbox_runner.py:111` now cites
`docs/archive/ISOLATION_MODEL_PLAN.md` (#643, the doc moved), and `pyproject.toml`'s
`Documentation` URL points at `docs/` (#649). No dependency pin moved.

**What this release changed, and why none of it is what this gate measures.** 2.14.0 is four
host-side runtime fixes found by running the tutorials live, plus a docs restructuring:

- **`NODUS-RESUME-BRIDGE-1` (#654)** — the flow runner merges WAIT patches into run state, so a
  guest script's second run receives the resume payload. The guest is spawned with the same
  confinement kwargs; what changed is which keys of the HOST's flow state the adapter seeds into
  the guest namespace (`nodus_received_events`, as it was always meant to). The re-run test
  drives the real interpreter through `run_one` in-process — the process boundary is removed by
  the test, not by the change.
- **`RESUME-FANOUT-UNSCOPED-1` (#655)** — the per-run resume route scopes its wake by run id,
  on the scheduler, the Redis message and the cross-instance fallback. Host-only.
- **`ACTIVE-COUNT-WAIT-LEAK-1` (#656)** — tenant concurrency slots are held only while a run
  executes. `ResourceManager` accounting, host-only.
- **`ASYNC-JOB-UNREGISTERED-STORM-1` (#657)** — an unregistered job handler fails terminally;
  thread-mode retries back off. Host-only.
- **Docs (#643–#653)** — `docs/` split three ways; `examples/openclaw/` REMOVED because it ran
  `NodusRuntime(allowed_paths=None)` in-process and unconfined — the bypass `GUEST-CONFINE-1`
  closed. That removal is the one change in this release that is ABOUT the boundary, and it is
  a deletion of an example that stepped around it, not a change to the boundary itself.

**★ Read the guest-facing change correctly.** `nodus_adapter.py`'s WAIT patch now carries
`nodus_output_state` and its bridge clears `nodus_wait_event_type` on completion; both are
host-side flow-state bookkeeping. Nothing new is seeded into the guest namespace beyond
`nodus_received_events`, which the pre-2.14.0 code already seeded whenever it had it (it never
did — that was the defect). A future entry that finds this gate red after a change to the
adapter's seeding should look at what reaches `nodus_initial_state`, not at the runner.

---

## Entry 029 — 2026-09-15

**Trigger:** `v2.15.0` release tag (`sandbox-escape-linux.yml`, run `34930370105`).
**Commit:** `946aa4e702f6f08ef7ce364c0d634dcfc82a83de`
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–028.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.75s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `34930370105`).

**The certified boundary is untouched.** `git diff v2.14.0..v2.15.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**. No dependency
pin that reaches the sandbox path moved (#669 bumps `click`, `jiter`, `psycopg2`, `tqdm`,
`ruff`, the Rust `uuid` crate, and the SPA's `react`/`vite` — none is imported by the runner or
the host).

**What this release changed, and why it is not what this gate measures.** 2.15.0 is one
host-side pipeline fix — `WAIT-DETECT-SHAPE-1` (#670, the app team's FR-29): the execution
pipeline no longer parks a *request's* execution unit on a `WAITING`-shaped handler result, and
the scheduler's `waiting_flow_runs` backup write refuses an id that is not a flow run. Neither
touches how a guest is spawned or what reaches its namespace; the change is in what the HOST
records about a request after the handler has already returned.

**★ Release-process note, recorded here because the gate is where it would have been
missed.** `publish.yml`'s Boot Smoke on the published wheel FAILED on its first run for this
tag — `No matching distribution found for aindy-runtime==2.15.0` — while PyPI's JSON API had
already answered 200 for the version. The check that gates Boot Smoke asks the JSON API at the
origin; `pip install` resolves through the simple index behind Fastly, which lagged by minutes.
A `--failed` rerun passed and created the release. The sandbox gate was unaffected (it runs on
the tag, from source), and this entry is written from its first and only run.

---

## Entry 034 — 2026-09-17

**Trigger:** `v2.20.0` release tag (`sandbox-escape-linux.yml`, run `35173672225`).
**Commit:** `f7e033f2a92f` (release PR #714's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–033.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.10s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `35173672225`).

**Nothing inside the certified boundary moved.** `git diff v2.19.0..v2.20.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.
The 17 escape tests measure what they always measured, and nothing they measure moved.

**Two things in this release sit NEAR the boundary and are recorded so nobody reads them as
inside it:**

- **`nodus_worker.py` (#712, FR-35)** — the guest worker now enters an LLM-usage deferral scope
  and an attribution scope around each script, and relays `failure_class` / `cancelled` on every
  tool result. Both are accounting and classification on the *host's* side of the worker seam;
  neither widens what a guest can reach. `nodus_worker.py` is not on this gate's path (Entry 033
  said the same of `AINDY_NODUS_MAX_MEMORY_MB`).
- **`tool_registry.execute_tool` (#703, #706, #709)** — every refusal now carries a
  `failure_class`, a `execute_tool {tool}` OTel span brackets the invocation, and a declared
  `args_schema` is checked before dispatch. All three run *after* the capability check and the
  cancellation check that this gate's admission story depends on, and none of them changes what
  a refused call can do: a refusal is still an error envelope, now a typed one.

**Schema:** Alembic `0019` (`background_task_leases.fence`) — a coordination column on the host,
nothing the guest sees. No dependency pin moved.

**Release-process note:** Boot Smoke on the published wheel installed `aindy-runtime==2.20.0`
**on attempt 2** (the JSON API answered 200 while the simple index lagged, exactly the #672
shape). Series since the retry shipped: `v2.16.0`: 2, `v2.17.0`: 2, `v2.18.0`: 3, `v2.19.0`: 1,
`v2.20.0`: 2. The one-attempt tag was the outlier; the retry is load-bearing.

## Entry 033 — 2026-09-16

**Trigger:** `v2.19.0` release tag (`sandbox-escape-linux.yml`, run `35145094765`).
**Commit:** `29731fa3a467` (release PR #700's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–032.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 5.85s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `35145094765`).

**One file inside the certified boundary moved, and it is the one this audit should read
closely: `plugin_host.py` (#694, `SANDBOX-EVIDENCE-1`).** `git diff v2.18.0..v2.19.0` over
`sandbox_runner.py`, `sandbox_certification.py` and `tests/sandbox/` is empty; `plugin_host.py`
is +38/−18, all in `_start_record`. What changed is the FAILURE path after a worker is launched:
every post-launch check — the hostile-third-party attestation AND the strong-sandbox live
verification — now takes one path (mark the record with the failure's kind, force-kill the
worker, re-raise) for every caller. Before, a failed live verification through
`restart_plugin_host` or an `execute_plugin_host` restart raised without killing, leaving an
UNVERIFIED worker running as `running`; and `start_plugin_host` marked one attestation
violation twice. **This tightens invariant 11 (`SANDBOX_CONTRACT.md`), and for the first time
the post-launch kill has a witness** — `tests/unit/test_plugin_host_attestation_kill.py`
launches the real `StrongSandboxVmRunner` over a fake process, breaks one attestation field,
and asserts the process is dead through both entry points (mutation 5/5). That suite runs in
`Runtime Contracts`, not here: this gate targets `containerized_oci` escape attempts from
inside the container, and the admission/kill logic sits on the host side of that boundary.
The 17 escape tests measure what they always measured, and nothing they measure moved.

**Also in this release, outside the boundary:** `AINDY_NODUS_MAX_MEMORY_MB` (#697) — a
per-execution RSS-growth ceiling for the Nodus guest VM, enforced by nodus-lang 5.13 inside
`nodus_worker.py`, unset by default. It is a resource bound on the guest, not an isolation
control, and `nodus_worker.py` is not on this gate's path. No dependency pin moved.

**Release-process note:** Boot Smoke on the published wheel installed `aindy-runtime==2.19.0`
**on attempt 1** — the first tag since #672 to need no retry (`v2.16.0`: 2, `v2.17.0`: 2,
`v2.18.0`: 3). One data point; Entry 032's budget note stands.

## Entry 032 — 2026-09-16

**Trigger:** `v2.18.0` release tag (`sandbox-escape-linux.yml`, run `35111941901`).
**Commit:** `482c3da9aee3` (release PR #690's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–031.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 9.61s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `35111941901`).

**The certified boundary is untouched.** `git diff v2.17.0..v2.18.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**. No dependency pin
moved.

**What this release changed, and why it is not what this gate measures.** Four runtime items
(#685, #686, #688, #689) plus the docs-only decisions register (#687). **One touches the guest
worker and is worth naming here: #688 replaced the guest wait.** `nodus_worker.py` registers a
new host function, `await_event`, which sets the three wait state keys and raises inside the
guest to halt the script; `nodus_builtins.py` (the never-wired `event.wait()` design) and
`WorkerWaitSignal` were deleted. That is the HOST-FUNCTION surface inside the guest VM — what a
script may call — not the confinement around the VM (`allowed_paths`, the deny flags, the scratch
root, the subprocess boundary), which `GUEST-CONFINE-1` pinned and which did not change. The
escape suite targets `containerized_oci` via `sandbox_runner.py`; `nodus_worker.py` is not on its
path. The other three are host-side: boot registration of the runtime's flows, the cross-instance
resume callback, the EU-level rehydration step.

**★ Release-process note — the CDN lag is getting longer, not shorter.** Boot Smoke on the
published wheel installed `aindy-runtime==2.18.0` **on attempt 3** (`v2.16.0`: attempt 2;
`v2.17.0`: attempt 2; `v2.15.0`: failed outright, pre-#672). The #672 retry (10 × 30 s) absorbed
it with headroom; if a tag ever needs more than ~5 attempts the retry budget, not the release, is
the thing to revisit. Written from this entry's first and only run.

## Entry 031 — 2026-09-16

**Trigger:** `v2.17.0` release tag (`sandbox-escape-linux.yml`, run `35062082818`).
**Commit:** `c9b6103c9a54` (release PR #683's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–030.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.96s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `35062082818`).

**The certified boundary is untouched.** `git diff v2.16.0..v2.17.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**. No dependency pin
moved.

**What this release changed, and why it is not what this gate measures.** Six host-side items
(#677–#682): typed resume payloads, one correlation rule for waking a wait, the removal of
`ExecutionWaitSignal`, named flow predicates in the graph signature, the authority WAIT gate, and
`CANCEL-REACH-1`'s two residuals. **One of those touches process isolation and is worth naming
here: #682 changed how the isolated TOOL worker is driven** — `Popen` + a polling `communicate`
that terminates → kills the child when its run is cancelled, replacing `subprocess.run(timeout=)`.
That is the *tool* seam (`TOOL-SEAM-ISOLATION-1`'s one-shot worker, `AINDY/agents/tool_worker.py`),
not the guest sandbox this gate certifies: the escape suite targets `containerized_oci` via
`sandbox_runner.py`, which did not change. The worker's spawn kwargs (`_worker_confinement`) are
passed through unchanged; only the wait loop around the child differs. `SANDBOX_CONTRACT.md` §7.1
was corrected in the same PR — it had claimed the worker was "hard-killable by its isolation
class" when nothing but the timeout killed it.

**★ Release-process note — the CDN lag is now the norm, three tags running.** Boot Smoke on the
published wheel installed `aindy-runtime==2.17.0` **on attempt 2** (`is on PyPI (JSON API 200)
but pip cannot resolve it yet (attempt 1/10)`), exactly as on `v2.16.0`. The #672 retry absorbed
it again. Written from this entry's first and only run.

## Entry 030 — 2026-09-16

**Trigger:** `v2.16.0` release tag (`sandbox-escape-linux.yml`, run `34977777990`).
**Commit:** `726e184a359e` (release PR #674's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0d55920083f1ce1e38ac292e2772f924b4f8bb4188d336c79bf66963039e6146` — same as Entries
021–029.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.27s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `34977777990`).

**The certified boundary is untouched.** `git diff v2.15.0..v2.16.0` over `sandbox_runner.py`,
`plugin_host.py`, `sandbox_certification.py` and `tests/sandbox/` is **empty**. No dependency pin
moved.

**What this release changed, and why it is not what this gate measures.** 2.16.0 is one
host-side pipeline fix — `EU-FINALIZE-UNCOMMITTED-1` (#673, the app team's FR-30): the execution
pipeline now COMMITS a request's terminal `execution_units` status instead of flushing it into a
session that closes without committing, and the boot-time `waiting_flow_runs` seed skips an id
that is not a flow run. Both are host-side bookkeeping about a request after its handler has
returned; neither touches how a guest is spawned or what reaches its namespace.

**★ Release-process note — Entry 029's fix was exercised, and it held.** `publish.yml`'s Boot
Smoke on the published wheel installed `aindy-runtime==2.16.0` **on attempt 2**: the PyPI CDN's
simple index lagged behind the JSON API again, exactly as on `v2.15.0`, and the retry added in
#672 absorbed it. Without it this release would have failed Boot Smoke and skipped the GitHub
release for the second tag running. The check that was at its least proven the day it shipped
was proven by the very next tag. The sandbox gate was unaffected (it runs on the tag, from
source); this entry is written from its first and only run.

---

## Entry 035 — 2026-09-18

**Trigger:** `v2.21.0` release tag (`sandbox-escape-linux.yml`, run `35309801532`).
**Commit:** `85cedb0a87f9` (release PR #724's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0495f5559318affa673172ec7e35cd0a5213e4aaf4c76d0a66554c0af97b157e` — **★ NOT the digest
Entries 021–034 ran on** (`0d55920083f1…`). The upstream tag moved between `v2.20.0` and
`v2.21.0`; nothing in this repository selects a digest. Recorded, not hidden: the 17 tests
measure the boundary against whatever `python:3.11-alpine` resolves to on the day, and a tag
that moves is an input this gate does not pin (the same class as `pip-audit`'s external input —
the answer is dated). They pass on the new image.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 5.06s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `35309801532`).

**Nothing inside the certified boundary moved.** `git diff v2.20.0..v2.21.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Four things in this release sit NEAR the boundary and are recorded so nobody reads them as
inside it:**

- **`egress_guard.py` + `tool_worker.py` (#718, `EGRESS-INPROC-1`)** — the socket-level egress
  guard gained a process-global install that the isolated TOOL worker applies from its request
  payload. This narrows what a distrusted tool can reach when `AINDY_EGRESS_ENFORCEMENT` is on
  (it was never enforced for that tool before); it widens nothing, and the flag is off by
  default. The tool worker is `TOOL-SEAM-ISOLATION-1`'s boundary, not this gate's: this gate
  certifies the plugin-host container runner, and no tool worker runs inside it.
- **`nodus_worker.py` (#722, `RECOVERY-GRANULARITY-1`)** — the guest worker's `call_tool` host
  function now writes `agent_steps` rows on its own session and replays recorded steps on a
  continued run. Host-side accounting at the seam; the guest's reach is unchanged (Entries 033
  and 034 said the same of `AINDY_NODUS_MAX_MEMORY_MB` and FR-35).
- **`capability_service.check_tool_capability` (#720, `AUTHORITY-LIFETIME-1`)** — refuses a
  token whose run has ended, before the HMAC check. A refusal is an error envelope; nothing a
  refused call can do changed.
- **`execution_pipeline` (#721, `EVENT-OUTBOX-1`)** — a raising route handler is rolled back.
  Request-side transaction discipline, nothing the sandbox sees.

**Schema:** none. No dependency pin moved. Boot Smoke installed the published wheel on attempt 1.

---

## Entry 068 — 2026-11-29

**Trigger:** `v2.42.0` release tag (`sandbox-escape-linux.yml`, run `46229572968`).
**Commit:** `729acef` (release PR #1014's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 to 067**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.29s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `46229572968`).

**Nothing inside the certified boundary moved.** `git diff v2.41.1..v2.42.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside.** #1013 moves `nodus-lang` 5.21.0 → 6.0.1, a nodus
major, in the Nodus guest VM, which runs in the worker process, not in the certified container sandbox:
- 6.0.0 turns its staged warnings into refusals (unknown type names, unordered steps losing a `state` update,
  `worker:` with no dispatcher, `run_loop()` from a module, a resumed nodus run repeating a top-level effect), makes
  records compare by value, and removes `.tl` files and `NodusRuntime._last_vm`. Each refusal reaches the runtime as
  a guest `failure`. Every refusal narrows what a guest can do; none widens it.
- The default workflow store became SQLite and refuses to open beside JSON run records. The worker declares
  `sqlite` explicitly (since #611), which nodus honours, so the guest's state root is unchanged. Pinned by
  `test_a_stranded_json_store_does_not_stop_a_declared_sqlite_guest`, with a control.
- The guest's confinement arguments (`allowed_paths`, subprocess, network, env, `max_memory_mb`) are passed exactly as
  before; the guest-bounds and confinement unit tests pass unchanged on 6.0.1.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `729acef` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit, each on attempt 1. No Dependabot alert was open on the day of the tag.

**Publish (run `46229572955`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `09a77aa19116a078…`) carries `Version: 2.42.0`, `Requires-Dist:
  nodus-lang==6.0.1`, `nodus-mcp>=0.1.6` (the `mcp` extra), `AINDY/nodus/stdlib/memory.nd`, no `.nodus/` entry, and
  the worker's `NODUS_WORKFLOW_STORE_BACKEND=sqlite` declaration.
- Boot Smoke on the published wheel installed on **attempt 2** (PyPI's simple index lagged the JSON API; the retry
  waited it out).
- The GitHub release is non-draft (05:40Z on 2026-11-29).

---

## Entry 067 — 2026-11-29

**Trigger:** `v2.41.1` release tag (`sandbox-escape-linux.yml`, run `46221487530`).
**Commit:** `3a92463` (release PR #1010's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 to 066**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.19s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `46221487530`).

**Nothing inside the certified boundary moved.** `git diff v2.41.0..v2.41.1` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside.** The security fix in this release is to the Nodus guest
VM, which runs in the worker process, not in the certified container sandbox:
- #1009 moves `nodus-lang` 5.17.0 → 5.21.0. Through 5.17.0 the guest memory ceiling (`AINDY_NODUS_MAX_MEMORY_MB` /
  `resources.memory_bytes`, SYSMAX-3 guest half) was sampled every 256 instructions and nowhere else, so a guest that
  grew past it in a few instructions and then ended reported `success`. 5.18.0 checks once more on every exit from
  guest code. Only deployments that set a ceiling were exposed; an OS or container limit still bounded them. Pinned by
  `test_a_burst_past_the_ceiling_that_ends_at_once_is_still_refused` (`tests/unit/test_guest_memory_ceiling.py`),
  mutation-checked against 5.17.0. `test_nodus_guest_bounds_in_stdlib.py` moved its slow call to
  `std:collections.list_sum` and still fails on 5.16.0.
- Also in that span: hot guest functions run as generated Python by default (nodus's contract: same results, errors,
  instruction counts and limits). The guest's confinement arguments (`allowed_paths`, subprocess, network, env) are
  passed exactly as before.
- #1008 is a dependency batch with no security fix.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `3a92463` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit, each on attempt 1. No Dependabot alert was open on the day of the tag.

**Publish (run `46221487480`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `aebe3bb8a945cdf1…`) carries `Version: 2.41.1`, `Requires-Dist:
  nodus-lang==5.21.0`, `pydantic==2.14.4`, `AINDY/nodus/stdlib/memory.nd`, no `.nodus/` entry, and the updated
  ceiling comments in `execution_environment.py`.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (03:52Z on 2026-11-29).

---

## Entry 066 — 2026-11-23

**Trigger:** `v2.41.0` release tag (`sandbox-escape-linux.yml`, run `45097377221`).
**Commit:** `3fad2e6` (release PR #996's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 to 065**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.14s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `45097377221`).

**Nothing inside the certified boundary moved.** `git diff v2.40.0..v2.41.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside.** Both changes are to the Nodus guest VM, which runs in the
worker process, not in the certified container sandbox:
- #994 moves `nodus-lang` 5.16.0 → 5.17.0. Through 5.16.0 a call into a stdlib or imported module ran on a child VM
  without the guest's bounds, so the inner script clock (`AINDY_NODUS_MAX_EXECUTION_MS`) and the guest memory ceiling
  did not reach work done there; the worker's outer subprocess timeout still applied. 5.17.0 carries the bounds into
  every child VM. Pinned by `tests/unit/test_nodus_guest_bounds_in_stdlib.py`, mutation-checked against 5.16.0.
- #995 (DEC-139, NODUS-STDLIB-ROOT-1) moves the guest's nodus `project_root` out of the installed package into a
  per-process temp directory, because nodus writes its bytecode cache there on every import (in the image every guest
  `import` failed with `Errno 13` for the non-root user). The guest's filesystem bound is unchanged: its
  `allowed_paths` is its own scratch directory, which does not include the new root. `memory.nd` now ships.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `3fad2e6` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit, each on attempt 1.

**Publish (run `45097377231`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `1ab444bcd023390f…`) carries `Version: 2.41.0`, `Requires-Dist:
  nodus-lang==5.17.0`, `openai==3.57.0`, `httpx2==2.16.2`, `AINDY/nodus/stdlib/memory.nd`, no `.nodus/` entry, the
  per-process root in `nodus_worker.py`, and Alembic head `0022`.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (02:03Z on 2026-11-23).
- The image built from the release Dockerfile (`aindy-runtime==2.41.0` from PyPI), run as `aindy`, imported
  `std:strings` and `std:json` with the installed stdlib read-only, and resolved `import "memory"` to the runtime's
  module; on 2.40.0 the same check failed.

---

## Entry 065 — 2026-11-20

**Trigger:** `v2.40.0` release tag (`sandbox-escape-linux.yml`, run `44680290998`).
**Commit:** `ba73bd5` (release PR #992's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 to 064**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 8.06s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `44680290998`).

**Nothing inside the certified boundary moved.** `git diff v2.39.0..v2.40.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #991 (DEC-138) moves `openai` 2.54.0 → 3.57.0, whose transport is `httpx2` (new pins `httpx2`, `httpcore2`,
  `truststore`). TLS for the OpenAI, DeepSeek and Azure calls now trusts the OS store instead of `certifi`. This is how
  the runtime reaches model providers, not isolation of guest code; the sandbox suite makes no provider call.
- #990 (DEC-137) changes which edges a user-scoped trace graph returns. It reads the caller's own events only.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `ba73bd5` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit, each on attempt 1.

**Publish (run `44680291022`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `8a41b22d0f3ab282…`) carries `Version: 2.40.0`, `Requires-Dist: openai==3.57.0`,
  `httpx2==2.16.2`, `httpcore2==2.16.2`, `truststore==0.10.5`, the DEC-137 change in `event_trace_service.py`, and the
  prebuilt SPA (`platform/dist`).
- Boot Smoke on the published wheel installed on **attempt 2** (PyPI's simple index lagged the JSON API; the retry
  exists for this).
- The GitHub release is non-draft (05:25Z on 2026-11-20).
- `publish.yml` is unchanged from `v2.39.0`.

---

## Entry 064 — 2026-11-19

**Trigger:** `v2.39.0` release tag (`sandbox-escape-linux.yml`, run `44475996149`).
**Commit:** `7bc592f` (release PR #988's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 to 063**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 8.55s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `44475996149`).

**Nothing inside the certified boundary moved.** `git diff v2.38.0..v2.39.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #986 (DEC-135) adds the guest function `prior_state(key)` to the Nodus worker: a read-only copy of what the same
  node saved before it parked. It hands the guest its own earlier state, never another run's, and grants no
  capability.
- #987 (DEC-136) adds `await_event_for(event_type, schema, seconds)` and a leader-only scheduler job that resumes a
  run at its own deadline. This is when a parked run wakes, not what guest code may do once it runs.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `7bc592f` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit, each on attempt 1.

**Publish (run `44475996053`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `33702734d4c8a8d3…`) carries `Version: 2.39.0`, `AINDY/core/wait_on_timeout.py`,
  and `await_event_for` and `prior_state` in `nodus_worker.py`.
- Boot Smoke on the published wheel installed on **attempt 2** (PyPI's simple index lagged the JSON API; the retry
  exists for this).
- The GitHub release is non-draft (13:17Z on 2026-11-19).
- `publish.yml` is unchanged from `v2.38.0`.

---

## Entry 063 — 2026-11-18

**Trigger:** `v2.38.0` release tag (`sandbox-escape-linux.yml`, run `44376796250`).
**Commit:** `482142e` (release PR #984's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 and 062**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.53s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `44376796250`).

**Nothing inside the certified boundary moved.** `git diff v2.37.0..v2.38.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #981 (DEC-134) moves SQLAlchemy 2.0.52 → 2.1.8 and adds `AINDY.config.normalize_database_url`, which names the
  psycopg2 driver at every engine the runtime creates. This is how the runtime reaches its own database, not
  isolation of what guest code may do; the sandbox suite needs no database.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `482142e` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit, each on attempt 1.

**Publish (run `44376797105`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `95aa1308f46963f8…`) carries `Version: 2.38.0`,
  `Requires-Dist: SQLAlchemy==2.1.8`, `normalize_database_url`, and the prebuilt SPA (`platform/dist`).
- Boot Smoke on the published wheel installed on **attempt 3** (PyPI's simple index lagged the JSON API twice; the
  retry exists for this).
- The GitHub release is non-draft (19:12Z on 2026-11-18).
- `publish.yml` is unchanged from `v2.37.0`.

---

## Entry 062 — 2026-11-17

**Trigger:** `v2.37.0` release tag (`sandbox-escape-linux.yml`, run `44240631003`).
**Commit:** `3aea846` (release PR #979's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entry 061**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 5.36s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `44240631003`).

**Nothing inside the certified boundary moved.** `git diff v2.36.1..v2.37.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #978 (FR-70, DEC-133) adds `auth_service.get_activity_caller`, an HTTP auth dependency an app route can use to
  admit the user's watcher-only key; the key is still refused on every route that doesn't name it (DEC-117). This is
  authentication of who is calling, not isolation of what code may do. No dependency pin moved.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `3aea846` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit.

**Publish (run `44240630052`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `0a594622754f6720…`) carries `Version: 2.37.0`, `get_activity_caller`, and
  the prebuilt SPA (`platform/dist`).
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (05:00Z on 2026-11-18).
- `publish.yml` is unchanged from `v2.36.1`.

---

## Entry 061 — 2026-11-16

**Trigger:** `v2.36.1` release tag (`sandbox-escape-linux.yml`, run `44022973869`).
**Commit:** `dd477fb` (release PR #976's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`. **★ The digest MOVED**
(`Downloaded newer image`): Entries 059 and 060 ran on `bb1d70c1df30…`. Nothing in this repository selects a
digest, and the 17 tests pass on the new image. Compare future entries against 061.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 8.57s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `44022973869`).

**Nothing inside the certified boundary moved.** `git diff v2.36.0..v2.36.1` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #975 is a dependency batch: `dnspython` 2.9.0 → 2.9.2 (CVE-2026-128089 / GHSA-vvf4-9x63-8xvv, FR-69; nothing in
  `AINDY/` imports `dns`), `python-dateutil` 4.0.0, `idna` 3.20, `regex`, `tzlocal`, two native-crate build deps and
  three SPA dev deps. None is isolation code. SQLAlchemy 2.1 was not taken.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `dd477fb` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit.

**Publish (run `44022973977`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `0a77e41aae99a8e4…`) carries `Version: 2.36.1`, `dnspython==2.9.2` and the
  prebuilt SPA (`platform/dist`).
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (05:28Z on 2026-11-17).
- `publish.yml` is unchanged from `v2.36.0`.

---

## Entry 060 — 2026-11-11

**Trigger:** `v2.36.0` release tag (`sandbox-escape-linux.yml`, run `43142781100`).
**Commit:** `5f9a11d` (release PR #960's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 059**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.45s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `43142781100`).

**Nothing inside the certified boundary moved.** `git diff v2.35.0..v2.36.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #959 moves nodus-lang 5.15.1 → 5.16.0, the language guest scripts run in. Not a security release. It adds durable
  coroutines (opt-in, unused here), a faster dispatch loop, changed error columns, and a warning when a Nodus rebuild
  re-runs a top-level effect. The runtime never asks Nodus to rebuild a run. Guest confinement is the runtime's
  `NodusRuntime` configuration, which did not change; this gate does not run Nodus.
- #957 (FR-67, DEC-131) changes how a memory node's id is chosen; #958 (FR-68, DEC-132) is docs and tests for the MCP
  consent page behind a proxy. Neither is isolation.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `5f9a11d` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit.

**Publish (run `43142781117`):**
- The owner approved the `production` environment gate.
- `pip` resolved `2.36.0` from PyPI's simple index (wheel sha256 `4568c4b7b2228533…`).
- Boot Smoke on the published wheel installed on **attempt 2** (the simple index lagged the JSON API by one try).
- The GitHub release is non-draft (02:53Z on 2026-11-12).
- `publish.yml` is unchanged from `v2.35.0`.
- The published wheel was read: version 2.36.0, `Requires-Dist: nodus-lang==5.16.0`, Alembic head `0022`,
  `node_id_from_path` in the address space and the DAO, and `_repair_leaves` in the path backfill.

## Entry 059 — 2026-11-10

**Trigger:** `v2.35.0` release tag (`sandbox-escape-linux.yml`, run `42932214451`).
**Commit:** `4bcdf9d` (release PR #954's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 058**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.69s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42932214451`).

**Nothing inside the certified boundary moved.** `git diff v2.34.0..v2.35.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- FR-66 (#951, #952, #953) adds a network surface: `mcp-server --transport http` at `/mcp`, and an OAuth authorization
  server for it. Both are off by default. It is authentication and authorization at the MCP edge:
  - platform keys held to their scopes (DEC-126);
  - a fail-closed `Host` check (DEC-127);
  - writes refused without a `read_only` declaration (DEC-128);
  - OAuth tokens (DEC-129, DEC-130).

  What a dispatched syscall can reach is unchanged, and this gate does not test any of it. Its own suites are
  `test_mcp_*`.
- #947 changes a failure classification; #950 moves FastAPI to 0.162. Neither is isolation.

**Schema:** Alembic `0021` → `0022` (`mcp_oauth_clients`, `mcp_oauth_grants`), contract `2026-11-09`. The `Upgrade Path
Guard` ran a real upgrade from the previous release: exit `3`, then
`stamped … from revision 0021 to 0022 (the schema report matched the packaged models)`. It passed on `4bcdf9d` before
the tag, along with Runtime CI (all eight jobs), Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42932214447`):**
- The owner approved the `production` environment gate.
- `pip` resolved `2.35.0` from PyPI's simple index (wheel sha256 `39bfc2ed817ceeb7…`).
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (00:45Z on 2026-11-11).
- `publish.yml` is unchanged from `v2.34.0`.
- The published wheel was read: version 2.35.0, Alembic head `0022`, `mcp_oauth.py`, `mcp_grants_router.py`, the
  `mcp_grant.*` event types, and the Connected Apps panel in the SPA bundle.

## Entry 058 — 2026-11-08

**Trigger:** `v2.34.0` release tag (`sandbox-escape-linux.yml`, run `42520421244`).
**Commit:** `a89d102` (release PR #934's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 057**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.72s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42520421244`).

**Nothing inside the certified boundary moved.** `git diff v2.33.0..v2.34.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #933 (DEC-124) changes how a runtime syscall handler finishes a caller's database session: a savepoint, not a rollback.
  #931 (DEC-123) records a user on outbound-call events. #930 and #932 fix a CLI import and a flow error message. None
  of it is isolation, and this gate does not test it.

**Schema:** no migration (Alembic `0021`, contract `2026-11-08`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `a89d102` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit.

**Publish (run `42520421241`):**
- The owner approved the `production` environment gate.
- PyPI's version JSON reported `2.34.0` (wheel + sdist), and `pip` resolved it through the simple index.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (20:39Z on 2026-11-08).
- `publish.yml` is unchanged from `v2.33.0`.
- The published wheel was read: version 2.34.0, with `events backfill-call-users` and its module, the model loader in
  all eight database commands, the handler savepoint, the retry message, call attribution, and `count_key_source`.

## Entry 057 — 2026-11-08

**Trigger:** `v2.33.0` release tag (`sandbox-escape-linux.yml`, run `42506061811`).
**Commit:** `4ba9c8a` (release PR #928's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 056**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 9.32s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42506061811`).

**Nothing inside the certified boundary moved.** `git diff v2.32.0..v2.33.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #927 (DEC-122) moves `pgvector` 0.4.2 → 0.5.1 and puts memory expansion's similar half behind
  `AINDY_MEMORY_EXPAND_SIMILAR` (off). That is the runtime's own install and a memory read, not the sandbox image or
  isolation, and this gate does not test it.

**Schema:** no migration (Alembic `0021`, contract `2026-11-08`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. It passed on `4ba9c8a` before the tag, along with Runtime CI, Boot Smoke
(PostgreSQL) and the auth CVE audit.

**Publish (run `42506061874`):**
- The owner approved the `production` environment gate.
- PyPI's version JSON and simple index both reported `2.33.0` (wheel + sdist). The project JSON lagged when first checked.
- Boot Smoke on the published wheel installed on **attempt 2**, the known CDN lag the retry exists for.
- The GitHub release is non-draft (17:45Z on 2026-11-08).
- `publish.yml` is unchanged from `v2.32.0`.
- The published wheel was read: version 2.33.0, it requires `pgvector==0.5.1`, and it holds the switch, the floor, the
  batched fetch, and `find_similar()` without its two counts.

## Entry 056 — 2026-11-08

**Trigger:** `v2.32.0` release tag (`sandbox-escape-linux.yml`, run `42454229858`).
**Commit:** `bd30a7d` (release PR #924's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 055**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.15s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42454229858`).

**Nothing inside the certified boundary moved.** `git diff v2.31.6..v2.32.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #922 (DEC-121) adds an encrypted per-user provider key store and its routes. #923 lets a user's own key pay for the
  runtime's model calls, through a client and circuit breaker per key. Both are default off (`AINDY_PROVIDER_KEYS=server`)
  and are about who pays an outbound provider, not isolation. A sandboxed plugin can't reach the store, and this gate
  does not test it.

**Schema:** ★ Alembic `0020` → `0021` (one new table, `user_provider_keys`), contract `2026-09-20` → `2026-11-08`. This is the
first migration since Entry 036, so the `Upgrade Path Guard` did real work: on a database built by 2.31.6,
`bootstrap-schema` exited 3, `--reconcile` stamped `0020` → `0021`, and a re-run was clean. It passed on `bd30a7d` before the
tag, along with its negative control, Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42454229873`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.32.0` (wheel + sdist).
- Boot Smoke on the published wheel installed on **attempt 2**, the known CDN lag the retry exists for.
- The GitHub release is non-draft (06:24Z on 2026-11-08).
- `publish.yml` is unchanged from `v2.31.6`.
- The published wheel was read: version 2.32.0, head constant `0021`, contract `2026-11-08`, the key store, its model and
  router, and the per-key clients in `llm_client`. As always, `alembic/` is not in the wheel.

## Entry 055 — 2026-11-08

**Trigger:** `v2.31.6` release tag (`sandbox-escape-linux.yml`, run `42441712293`).
**Commit:** `6743bd4` (release PR #919's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 054**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 9.53s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42441712293`).

**Nothing inside the certified boundary moved.** `git diff v2.31.5..v2.31.6` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #917 (DEC-119) stores memory paths at save and adds an operator backfill. #918 (DEC-120) adds `AINDY_REGISTRATION`, puts
  `/db/verify` behind an operator and scopes the trace helpers. None of it is tested here.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. It passed on `6743bd4` before the tag, along with
Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42441712241`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.31.6` (wheel + sdist).
- Boot Smoke on the published wheel installed on **attempt 2**, the known CDN lag the retry exists for.
- The GitHub release is non-draft (03:20Z on 2026-11-08).
- `publish.yml` is unchanged from `v2.31.5`.
- The published wheel was read: version 2.31.6, with the backfill module and command, path storage at save, the
  registration switch, the operator check on `/db` and the trace scoping.

## Entry 054 — 2026-11-08

**Trigger:** `v2.31.5` release tag (`sandbox-escape-linux.yml`, run `42429430463`).
**Commit:** `671202a` (release PR #914's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 053**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 9.81s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42429430463`).

**Nothing inside the certified boundary moved.** `git diff v2.31.4..v2.31.5` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #913 picks up nodus-lang 5.15.1, which validates run-state ids so a guest's `resume_workflow` can't traverse out of the
  state directory. That is the Nodus guest VM, not the OCI sandbox this gate certifies, and this gate does not test it.
- #912 (DEC-118) changes HTTP answers and the effect ledger. Neither is tested here.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. It passed on `671202a` before the tag, along with
Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42429430472`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API reported `2.31.5` (wheel + sdist). The simple index lagged when first checked.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (00:26Z on 2026-11-08).
- `publish.yml` is unchanged from `v2.31.4`.
- The published wheel was read: version 2.31.5, it requires `nodus-lang==5.15.1`, and it holds both #912 changes.

## Entry 053 — 2026-11-07

**Trigger:** `v2.31.4` release tag (`sandbox-escape-linux.yml`, run `42415276493`).
**Commit:** `9973b26` (release PR #909's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 052**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 8.04s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42415276493`).

**Nothing inside the certified boundary moved.** `git diff v2.31.3..v2.31.4` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #907 (DEC-116) puts owners on webhook delivery and on shared script and workflow names. #908 (DEC-117) adds per-user watcher
  keys, confined to the watcher routes. Both are HTTP authority, and this gate does not test them.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. It passed on `9973b26` before the tag, along with
Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42415276617`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.31.4` (wheel + sdist). The simple index lagged at first.
- Boot Smoke on the published wheel installed on **attempt 2**, after `pip` could not yet resolve the version on attempt 1. This is
  the known CDN lag, which the retry exists for.
- The GitHub release is non-draft (21:26Z).
- `publish.yml` is unchanged from `v2.31.3`.

## Entry 052 — 2026-11-07

**Trigger:** `v2.31.3` release tag (`sandbox-escape-linux.yml`, run `42352332668`).
**Commit:** `0bd7e61` (release PR #904's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 051**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.63s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42352332668`).

**Nothing inside the certified boundary moved.** `git diff v2.31.2..v2.31.3` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #903 (DEC-114) puts an operator gate on the agent registry's routes. That is HTTP authority, and this gate does not
  test it.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. It passed on `0bd7e61` before the tag, along with
Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42352332695`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.31.3` (wheel + sdist).
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (07:46Z).
- `publish.yml` is unchanged from `v2.31.2`.

## Entry 051 — 2026-11-06

**Trigger:** `v2.31.2` release tag (`sandbox-escape-linux.yml`, run `42347398478`).
**Commit:** `1dfdc7a` (release PR #901's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **the same as Entry 050**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 8.02s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42347398478`).

**Nothing inside the certified boundary moved.** `git diff v2.31.1..v2.31.2` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #900 (DEC-113) changes what the Nodus worker's tool seam accepts and what a flow node takes from state. That is
  identity, not containment, and this gate does not test it.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. It passed on `1dfdc7a` before the tag, along with
Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42347398526`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API reported `2.31.2` (wheel + sdist). The simple index lagged it for a local check minutes later.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (06:36Z on 2026-11-07).
- `publish.yml` is unchanged from `v2.31.1`.

## Entry 050 — 2026-11-06

**Trigger:** `v2.31.1` release tag (`sandbox-escape-linux.yml`, run `42339269780`).
**Commit:** `e74755b` (release PR #898's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:bb1d70c1df30d8ee1e05214dbe82d6cdfd29833c1f47ce917f20991aca93acaa`, **which MOVED from Entry 049's
`09d17d5e`**. The tag is not pinned, so this is the upstream image changing, and the suite passed against it.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 10.29s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `42339269780`).

**Nothing inside the certified boundary moved.** `git diff v2.31.0..v2.31.1` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #896 (DEC-112) makes the MCP server grant the capability a syscall declares. That is host-side authority for
  an outside AI, and this gate does not test it.
- #897 (`MEM-TRACE-SCOPE-1`) scopes each `causal_trace` hop to the caller. That is tenant isolation in the DAO,
  and this gate does not test that either.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. It passed on `e74755b` before the tag, along with
Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `42339269914`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.31.1` (wheel + sdist).
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (04:48Z on 2026-11-07).
- `publish.yml` is unchanged from `v2.31.0`.

## Entry 049 — 2026-11-04

**Trigger:** `v2.31.0` release tag (`sandbox-escape-linux.yml`, run `41884879519`).
**Commit:** `4f6400f` (release PR #893's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:09d17d5e4c16d0a7a1eea690bcb7c6ab8616b211f8421e429e97c1bef5bd0ed2`, **the same as Entry 048**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.83s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `41884879519`).

**Nothing inside the certified boundary moved.** `git diff v2.30.0..v2.31.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #891 (DEC-108..110) makes `sys.v1.agent.undo` reverse real effects. The effect ledger now links each
  row to its execution unit, `execute_tool` binds the run around a tool call, and
  `sys.v1.memory.write` gains a compensator that deletes the node it wrote. None of it changes
  isolation, and the compensator runs in the API process under undo's session, not in a sandbox.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `4f6400f` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `41884879873`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.31.0` (wheel + sdist), and the simple index lagged
  the JSON API.
- Boot Smoke on the published wheel installed on **attempt 3**. Attempts 1 and 2 hit that lag (`No
  matching distribution found`, JSON API 200), and the job's retry waited 30 s each time, as designed.
- The GitHub release is non-draft (18:20Z).
- `publish.yml` is unchanged from `v2.30.0`.

## Entry 048 — 2026-11-04

**Trigger:** `v2.30.0` release tag (`sandbox-escape-linux.yml`, run `41783230461`).
**Commit:** `7590efa` (release PR #887's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:09d17d5e4c16d0a7a1eea690bcb7c6ab8616b211f8421e429e97c1bef5bd0ed2`, **the same as Entry 047**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.24s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `41783230461`).

**Nothing inside the certified boundary moved.** `git diff v2.29.2..v2.30.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #885 (DEC-106) makes memory recall use its own session by default. It changes which database session
  a read runs on, not isolation.
- #886 (DEC-107) adds the operator CLI `jobs settle-stale-units`. It touches execution unit rows.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `7590efa` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `41783230737`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.30.0` (wheel + sdist). The simple index lagged the
  JSON API by about a minute after publish.
- Boot Smoke on the published wheel installed on **attempt 2**. Attempt 1 hit that lag (`No matching
  distribution found`, JSON API 200), and the job's retry waited 30 s, as designed.
- The GitHub release is non-draft (06:26Z).
- `publish.yml` is unchanged from `v2.29.2`.

## Entry 047 — 2026-11-03

**Trigger:** `v2.29.2` release tag (`sandbox-escape-linux.yml`, run `41774750576`).
**Commit:** `ec1e40d` (release PR #883's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:09d17d5e4c16d0a7a1eea690bcb7c6ab8616b211f8421e429e97c1bef5bd0ed2`, **the same as Entry 046**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.08s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `41774750576`).

**Nothing inside the certified boundary moved.** `git diff v2.29.1..v2.29.2` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #882 (DEC-105) has the stale-log cleanup close the execution unit and fire `job_log.written`. It
  touches async job rows and an app event, not isolation.
- #881 moves dependency pins in the runtime's own install, including `pydantic` 2.14.2 for
  GHSA-qpmf-fgh3-ff25 and GHSA-3r8g-cqwr-jr29, which are validation bypasses, not sandbox controls.
  The sandbox image is the alpine digest above, not this install.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `ec1e40d` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `41774750851`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.29.2` (wheel + sdist).
- Boot Smoke on the published wheel installed on attempt 1.
- The GitHub release is non-draft (04:49Z on 2026-11-04).
- `publish.yml` is unchanged from `v2.29.1`.

## Entry 046 — 2026-11-02

**Trigger:** `v2.29.1` release tag (`sandbox-escape-linux.yml`, run `41382681561`).
**Commit:** `c767c9f` (release PR #872's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:09d17d5e4c16d0a7a1eea690bcb7c6ab8616b211f8421e429e97c1bef5bd0ed2`, **the same as Entry 045**.
The log's `Downloaded newer image` line is a fresh runner pulling the tag, not a moved digest.
After three releases in a row with a new digest, this one is unchanged.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.45s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `41382681561`).

**Nothing inside the certified boundary moved.** `git diff v2.29.0..v2.29.1` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- FR-56 (#871, DEC-104) changes how memory embedding jobs are submitted and adds the operator CLI
  `memory settle-embedding-logs`. It touches async job rows, not isolation.
- #870 upgrades setuptools in the runtime's own `Dockerfile`, which is not the sandbox image.
- #869 is a documentation correction.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `c767c9f` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit.

**Publish (run `41382681552`):**
- The owner approved the `production` environment gate.
- PyPI's JSON API and simple index both reported `2.29.1` (wheel + sdist).
- Boot Smoke on the published wheel installed on attempt 1.
- The GitHub release is non-draft (03:39Z).
- `publish.yml` is unchanged from `v2.29.0`.

## Entry 045 — 2026-10-29

**Trigger:** `v2.29.0` release tag (`sandbox-escape-linux.yml`, run `40999308738`).
**Commit:** `d4a3557` (release PR #867's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:09d17d5e4c16d0a7a1eea690bcb7c6ab8616b211f8421e429e97c1bef5bd0ed2`. **★ The digest MOVED
a third release in a row** (`Downloaded newer image`): Entry 044 ran on `79440cc1dfa8…`. Nothing in
this repository selects a digest, and the 17 tests pass on the new image. Compare future entries
against 045.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.76s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `40999308738`).

**Nothing inside the certified boundary moved.** `git diff v2.28.2..v2.29.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty
(all four paths exist at both tags).

**Near the boundary, recorded so nobody reads it as inside:** the behaviour change of this release
is in the kernel, not the sandbox. `syscall_dispatcher._check_payload_identity` (#866, DEC-103) now
refuses a payload `user_id` that is not the caller's. That is a tenant-identity rule on dispatch,
and no sandbox control reads it. `setuptools` 84.1.0 (#865) fixes two Windows-only path escapes in
setuptools' own legacy install and archive code, which neither the runtime nor the sandbox runner
calls.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `d4a3557` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit. Publish (run `40999308751`):
the `production` environment gate was approved by the owner. PyPI's JSON API and simple index both
reported `2.29.0` (wheel + sdist; `requires_dist` names `setuptools>=84.1.0` under the `security`
extra). Boot Smoke on the published wheel installed on attempt 1, and the GitHub release is
non-draft (03:52Z). `publish.yml` is unchanged from `v2.28.2`.

## Entry 044 — 2026-10-27

**Trigger:** `v2.28.2` release tag (`sandbox-escape-linux.yml`, run `40628098863`).
**Commit:** `efcaa7d` (release PR #863's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:79440cc1dfa86a5f98d67efcd219726a8e9d8083cc0aafd27c7bef5976c38868`. **★ The digest MOVED
again** (`Downloaded newer image`): Entry 043 ran on `5fb4bc53dd01…`. As there, nothing in this
repository selects a digest, and the 17 tests pass on the new image. Compare future entries
against 044.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.39s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `40628098863`).

**Nothing inside the certified boundary moved.** `git diff v2.28.1..v2.28.2` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:** `pymongo` 4.18.3 (CVE-2026-106435,
#862) and `dnspython` 2.9.0 (CVE-2026-114605, #860) are the security content of this release. Both
are availability bugs in the Mongo / DNS client path; no sandbox control reads either. The rest is
the 2026-10-26 dependency batch (#860), including `python-dateutil` 3.0.0 and `cc` / `uuid` for the
native memory crate, which is a build-time scorer and not part of the plugin boundary.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `efcaa7d` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit. Publish (run `40628098873`):
the `production` environment gate was approved by the owner. PyPI's JSON API and simple index both
reported `2.28.2` (`requires_dist` names `pymongo==4.18.3`, `dnspython==2.9.0`). Boot Smoke on the
published wheel passed on attempt 1, and the GitHub release is non-draft. **`publish.yml` changed
from `v2.28.1`, by action SHA pins only** (`actions/setup-python` 7.1.0,
`pypa/gh-action-pypi-publish` 1.14.3, #860); no job was renamed and the gate is unchanged, and this
run is the first to publish through the new pins.

## Entry 043 — 2026-10-22

**Trigger:** `v2.28.1` release tag (`sandbox-escape-linux.yml`, run `39831833474`).
**Commit:** `1ee1660` (release PR #847's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:5fb4bc53dd0180955e31e5245b648bbb24a4ac4ab03a1de81513642325220bcd`. **★ NOT the digest
Entries 040–042 ran on** (`d9368b3a5ac5…`): the upstream tag moved between `v2.28.0` and
`v2.28.1` (`Downloaded newer image`). Nothing in this repository selects a digest. The 17 tests
measure the boundary against whatever `python:3.11-alpine` resolves to on the day, and they pass on
the new image. Compare future entries against 043. (`docker-compose.fr15-evidence.yml` keeps its
own pin on purpose and is not chased.)
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 7.62s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `39831833474`).

**Nothing inside the certified boundary moved.** `git diff v2.28.0..v2.28.1` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:** `certifi` moved from `==2026.7.22`
to `>=2026.10.19` (FR-54, #846, DEC-102; PYSEC-2026-4320, emSign roots with compromised
intermediates). That is the trust store for OUTBOUND TLS, not isolation; no sandbox control reads
it. The rest is dependency bumps (#845), including `pyo3` 0.30.1 for the native memory crate,
which is a build-time scorer and not part of the plugin boundary.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `1ee1660` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit. Publish (run `39831833603`): the
`production` environment gate was approved by the owner. PyPI's JSON API and simple index both
reported `2.28.1` (wheel and sdist; `requires_dist` names `certifi>=2026.10.19`). Boot Smoke on the
published wheel passed on attempt 1, and the GitHub release is non-draft. `publish.yml` was
unchanged from `v2.28.0`.

## Entry 042 — 2026-10-14

**Trigger:** `v2.28.0` release tag (`sandbox-escape-linux.yml`, run `38685995797`).
**Commit:** `ba7ee24` (release PR #834's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:d9368b3a5ac59afea7b5d4f2e2aea0941dbf9fdee9c369c5bec00b98244bc929`. This is the **same** digest as
Entries 040 and 041; the upstream tag did not move between `v2.27.0` and `v2.28.0`.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.15s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `38685995797`).

**Nothing inside the certified boundary moved.** `git diff v2.27.0..v2.28.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:** FR-53 (#831, DEC-099) changed what
three transports send to the dispatcher. A payload `user_id` written outside the runtime is
filled when absent and refused when it names anyone but the caller. The transports are MCP, the Nodus
`sys()` seam in `nodus_worker.py`, and `POST /platform/syscall`. That is tenant authorisation at
dispatch, not isolation. The Nodus worker's process boundary, and what the strong runner certifies,
are unchanged. `mcp-server` now runs `load_plugins()` in its own process (DEC-101), which is the same
in-process plugin trust the API server's boot already has, not a new sandbox surface.
#832 adds an observe-only counter in the dispatcher.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both passed on `ba7ee24` before the tag,
along with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit. Publish (run `38685995717`): the
`production` environment gate was approved by the owner. PyPI's JSON API and simple index both
reported `2.28.0` (wheel and sdist). Boot Smoke on the published wheel passed on attempt 1, and the
GitHub release is non-draft. This is the first publish the app's release-handoff watcher followed
(A.I.N.D.Y. #471); `publish.yml` was unchanged from `v2.27.0` apart from #830's action pin bumps.

## Entry 041 — 2026-10-10

**Trigger:** `v2.27.0` release tag (`sandbox-escape-linux.yml`, run `38025672648`).
**Commit:** `d5b1b46` (release PR #815's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:d9368b3a5ac59afea7b5d4f2e2aea0941dbf9fdee9c369c5bec00b98244bc929` — the **same** digest as
Entry 040; the upstream tag did not move between `v2.26.0` and `v2.27.0`.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 4 warnings in 6.25s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `38025672648`).

**Nothing inside the certified boundary moved.** `git diff v2.26.0..v2.27.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Near the boundary, recorded so nobody reads it as inside:** the JWT library changed (#810, #814:
python-jose → `PyJWT[crypto]`; CVE-2026-85394) and `ecdsa` / `rsa` / `pyasn1` left the install. That
is the authentication path, not isolation; no sandbox control reads a token. FR-52 (#814) changed
when the plugin-load version check runs, not what loads.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both were green on `d5b1b46` before the tag,
with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit. Publish: the `production`
environment gate was approved by the owner; PyPI's JSON API and simple index both reported `2.27.0`,
Boot Smoke on the published wheel passed on attempt 1, and the GitHub release is non-draft.

## Entry 040 — 2026-10-04

**Trigger:** `v2.26.0` release tag (`sandbox-escape-linux.yml`, run `37231274876`).
**Commit:** `153e383` (release PR #799's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:d9368b3a5ac59afea7b5d4f2e2aea0941dbf9fdee9c369c5bec00b98244bc929`. **★ NOT Entry 039's
digest** (`9a725b14f2ae…`): the upstream tag moved again between `v2.25.0` and `v2.26.0`. Nothing in
this repository selects a digest. The 17 tests measure the boundary against whatever
`python:3.11-alpine` resolves to on the day, and they pass on the new image. Compare future entries
against 040.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 4.47s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `37231274876`).

**Nothing inside the certified boundary moved.** `git diff v2.25.0..v2.26.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Three things in this release sit NEAR the boundary. They are recorded here so nobody reads them as
inside it:**

- **Filesystem scope at the tool seam (#795, FS-SCOPE-1, DEC-092).** An isolated tool that declares
  `visibility.filesystem` gets a Python audit hook in its worker, reported as `audit_hook:worker`.
  This is NOT a kernel boundary: C extensions, `ctypes` and child processes bypass it, and the
  deployment's assurance is unchanged (`insecure-dev` for that tier). The container runner remains
  the boundary, and it is still unreachable from the tool seam.
- **Guest filesystem roots clamped, and `readonly` enforced (#794).** These narrow the guest's
  nodus-level `allowed_paths` / `writable_paths`. That is the VM's own jail, not the container's.
- **Fan-out concurrency ON by default (#797).** Branches are threads in the same process, each on
  its own DB connection. No isolation class changes.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning. Both were green on `153e383` before the tag,
with Runtime CI, Boot Smoke (PostgreSQL) and the auth CVE audit. Publish: PyPI and the JSON API both
reported `2.26.0` when checked, Boot Smoke on the published wheel passed on attempt 1, and the
GitHub release is non-draft.

## Entry 039 — 2026-10-01

**Trigger:** `v2.25.0` release tag (`sandbox-escape-linux.yml`, run `36961040957`).
**Commit:** `2155d5d` (release PR #784's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:9a725b14f2ae4e1b92ae4c7a8f575c7bf0f451276b5d38c9ec20bb005d0063a8`. **★ NOT the digest
Entries 037–038 ran on** (`cd04730b8511…`). The upstream tag moved between `v2.24.0` and `v2.25.0`;
nothing in this repository selects a digest. As at Entry 035, this is recorded rather than hidden:
the 17 tests measure the boundary against whatever `python:3.11-alpine` resolves to on the day, and
they pass on the new image. Compare future entries against 039.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.49s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `36961040957`).

**Nothing inside the certified boundary moved.** `git diff v2.24.0..v2.25.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Two things in this release sit NEAR the boundary, recorded so nobody reads them as inside it:**

- **Authority negotiation ON by default (#771, DEC-081).** A denied tool that declared a
  `degraded_variant` gets one attempt at it, and one that declared `on_denial="wait"` parks for an
  operator. Neither can widen authority: negotiation chooses WHICH tool to attempt, and
  `execute_tool` runs its own `check_tool_capability` on whatever is attempted. The `nodus_vm`
  worker now pre-checks only a tool that declared a recovery. Where a tool runs, its isolation
  branch and its token are unchanged.
- **`nltk` / `textstat` removed (#784, PACK-DEBT-6).** This shrinks the installed surface: the four
  nltk advisories accepted as unreachable are closed by the package's absence rather than by an
  exemption.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`), so the `Upgrade Path Guard` passed
trivially and its negative control carried the meaning; both were green on `2155d5d` before the
tag. **PyPI propagation ran in the opposite order to the checklist's warning:** the simple index
served `2.25.0` while the JSON API still reported `2.24.0`, and the JSON API caught up within
minutes. Boot Smoke on the published wheel passed on attempt 1.

## Entry 038 — 2026-09-26

**Trigger:** `v2.24.0` release tag (`sandbox-escape-linux.yml`, run `36258569993`).
**Commit:** `4eb4cbb` (release PR #766's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:cd04730b8511def3fbf14204d66a0c1536f290b8e896ed5a94cd64cb15ac1356`. This is the **same
digest Entry 037 ran on**; the upstream tag did not move between `v2.23.0` and `v2.24.0`. (The log's
`Downloaded newer image` means the fresh runner had no local copy. The digest is the fact.)
Compare future entries against 037/038.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 5.97s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `36258569993`).

**Nothing inside the certified boundary moved.** `git diff v2.23.0..v2.24.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Three things in this release sit NEAR the boundary, recorded so nobody reads them as inside it:**

- **`nodus-lang` 5.14.0 → 5.15.0 (#758)** — the guest runtime. Two upstream fixes TIGHTEN guest
  confinement across a park/resume: a resume now inherits the caller's instruction and time bounds
  (nodus #873; a guest could escape both by parking), and a derived VM keeps the host state it
  works for, so a module function's `agent_call` no longer reaches the process-global registry
  (nodus #868). The `NodusRuntime` surface the runtime constructs guests through was diffed
  between the two versions and is identical; the guest confinement suites
  (`test_guest_confinement.py`, `test_guest_memory_ceiling.py`, `test_nodus_execution_budget.py`)
  passed on 5.15.0. It narrows what a guest can do; it widens nothing.
- **`nodus_worker.run_agent_tool` (#764, FR-46; #763, IDEM-14)** — the worker seam now resolves a
  plan step's `{"$from_step": N}` argument from the run's own `agent_steps` rows before
  `execute_tool`, and passes the step index into the idempotency key. Both change the ARGS a tool
  receives or the KEY its effect is recorded under; neither changes where the tool runs, the
  isolation branch, or the authority it runs with. Every call still passes `execute_tool`'s
  `check_tool_capability`. A reference resolves only from the same run's rows (the lookup is keyed
  on this run's id), so it cannot read another run's results. Default off
  (`AINDY_PLAN_STEP_REFERENCES`).
- **`tool_registry.execute_tool` (#763)** — gains an optional `step_index` that narrows the
  effect key's scope to one step. It is a ledger key, not a permission.

**Schema:** no migration (Alembic `0020`, contract `2026-09-20`). But this release's `Upgrade Path
Guard` carries more meaning than 037's: FR-43 (#761) gave it an independent `information_schema`
width check in the main job and a widening case in the negative control, and both ran green on
`4eb4cbb` before the tag. PyPI propagation was immediate: the JSON API and the simple index both
served `2.24.0` on the first check, and Boot Smoke on the published wheel passed on attempt 1.

## Entry 037 — 2026-09-23

**Trigger:** `v2.23.0` release tag (`sandbox-escape-linux.yml`, run `35903599279`).
**Commit:** `1a18046` (release PR #756's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:cd04730b8511def3fbf14204d66a0c1536f290b8e896ed5a94cd64cb15ac1356` — ★ **the upstream tag
MOVED** (`Status: Downloaded newer image`); Entries 035 and 036 both ran on
`sha256:0495f5559318affa673172ec7e35cd0a5213e4aaf4c76d0a66554c0af97b157e`. A moving floating tag
is the normal case, not an incident — it is recorded because a digest is the only thing that makes
"the same image" a fact, and because `docker-compose.fr15-evidence.yml` pins the OLD digest as
"the digest the sandbox gate certified on" (updated in the same PR as this entry).
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.04s`)
**Artifact:** `linux-sandbox-escape-results` (run `35903599279`).

**Nothing inside the certified boundary moved.** `git diff v2.22.0..v2.23.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**One thing in this release sits NEAR the boundary, and one thing OUTSIDE it is worth naming:**

- **`tool_registry.py` (#755, `IDEM-13`)** — `execute_tool` now takes a PostgreSQL advisory lock
  around `reserve → tool → complete` when `AINDY_TOOL_IDEMPOTENCY_STRICT=1` (default off). It is
  a database lock on a dedicated connection; it changes *whether a tool runs*, never *where* or
  *with what authority*. The isolation branch, the worker spawn and every capability check are
  untouched — a loser that blocks and replays never reaches the tool body at all, which is
  strictly less execution than before, not more.
- **★ `docker-compose.fr15-evidence.yml` (#751, DEC-072) mounts the host's Docker socket into the
  api and worker containers** — root-equivalent on the host. It is a **dev-host evidence
  instrument**, deliberately NOT a deployment profile, and it is the one file in this repo that
  would fail every principle this audit exists to enforce. Recorded here so that a future reader
  grepping for socket mounts finds the decision beside it rather than the file alone. It must
  never be copied into `docker-compose.yml`, `docker-compose.prod.yml`, or an operator document.

**Schema:** none. Alembic head stays `0020`, schema contract `2026-09-20`. The `Upgrade Path
Guard`'s main job therefore passed trivially; its **negative control** is the half that carried
meaning. PyPI propagation was immediate — the simple index and the JSON API both served `2.23.0`
on the first check, so the usual Boot Smoke re-run was not needed.

## Entry 036 — 2026-09-21

**Trigger:** `v2.22.0` release tag (`sandbox-escape-linux.yml`, run `35552550239`).
**Commit:** `509f7ae` (release PR #736's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:0495f5559318affa673172ec7e35cd0a5213e4aaf4c76d0a66554c0af97b157e` — the same digest
Entry 035 ran on (the upstream tag did not move between `v2.21.0` and `v2.22.0`). Compare
future entries against 035/036, not 021–034.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 5 warnings in 6.15s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `35552550239`).

**Nothing inside the certified boundary moved.** `git diff v2.21.0..v2.22.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py` and `tests/sandbox/` is empty.

**Three things in this release sit NEAR the boundary and are recorded so nobody reads them as
inside it:**

- **`nodus_worker.py` (#734, FR-38)** — the guest worker's `call_tool` host function can now
  raise the guest wait on a capability denial (the authority gate) and negotiate a declared
  downgrade first. Negotiation grants nothing: the variant passes `execute_tool`'s own
  `check_tool_capability`, the chokepoint this audit has always measured against. A
  `skipped` `agent_steps` row (an operator's decision) replays on a continued run. Agent-run
  control flow, not the process boundary.
- **`nodus_worker.py` + `tool_registry.py` (#731, FR-40)** — a fifth deferred collection rides
  the worker reply (`args_validation`, a tally); the parent records it. Observability crossing
  the frame channel, the same shape as `llm_usage`; nothing the guest can reach.
- **`nodus-lang` 5.13.0 → 5.14.0 (#727)** — `NodusRuntime`'s public surface is identical
  (diffed); the release's fixes are `nodus serve` / CLI paths this runtime does not run, plus a
  per-process TLS trust store. `GUEST-CONFINE-1`'s `allowed_paths` is still passed explicitly.
  The `mcp<2` cap was lifted — the `[mcp]` extra, not the sandbox.

**Schema:** ★ Alembic `0020` (`system_events.source` 32 → 128, FR-41) — a width, not a
boundary. Boot Smoke installed the published wheel on attempt 1.

## Entry 070 — 2026-12-07

**Trigger:** `v2.44.0` release tag (`sandbox-escape-linux.yml`, run `47749116677`).
**Commit:** `bbbb43d` (release PR #1047's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 to 069**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 2 warnings in 8.86s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `47749116677`).

**The boundary files moved, but only the strong runner's reporting changed.** `git diff v2.43.0..v2.44.0` touches
`sandbox_runner.py` and `sandbox_certification.py` (#1028, DEC-143). The strong runner's launch attestation now
reports argv-derived controls as `requested_in_argv` with `verified: false`. Certification and hostile admission now
require the live post-launch probe results. No deployment can select that runner: its launcher does not exist
(SANDBOX-LAUNCHER-1). The containerized (OCI) runner that this suite exercises is unchanged, and so are
`plugin_host.py`, `tests/sandbox/` and `publish.yml`.

**Near the boundary, recorded so nobody reads it as inside.** nodus-lang 6.1.0 → 6.4.0 (#1046) hardens the Nodus
guest VM. That is the guest confinement layer (GUEST-CONFINE-1), not the certified container sandbox.
`AINDY_TOOL_IDEMPOTENCY_STRICT` defaulting on (#1045, DEC-148) changes the effect ledger, not process isolation.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `bbbb43d`'s. No Dependabot alert was open on the day of the tag.

**Publish (run `47749116665`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `dc36b8965ab0145c…`) carries `Version: 2.44.0`, `Requires-Dist:
  nodus-lang==6.4.0`, `bcrypt==5.1.0`, `passlib==1.9.5`, no `.nodus/` entry, and the tool-seam strict default
  (`0`/`false`/`no`/`off` opt out).
- Boot Smoke on the published wheel installed on **attempt 2** (PyPI's simple index lagged the JSON API, as in Entry
  069).
- The GitHub release is non-draft (04:37Z on 2026-12-07).

---

## Entry 069 — 2026-11-30

**Trigger:** `v2.43.0` release tag (`sandbox-escape-linux.yml`, run `46329663929`).
**Commit:** `0e146b8` (release PR #1024's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, **the same as Entries 061 to 068**.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.20s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `46329663929`).

**Nothing inside the certified boundary moved.** `git diff v2.42.0..v2.43.0` over
`sandbox_runner.py`, `sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside.**
- #1019 (CAPABILITY-PROVIDER-HERD-1) changes how often the runtime-callback subprocess is started for a cold
  capability-provider load: once per burst instead of once per caller. The subprocess, its payload and its
  isolation are unchanged, and it is not the certified container sandbox.
- #1017 / #1022 (DEC-140, DEC-141) change the effect ledger's strict lock and its default; #1020 changes when
  `auth_service` installs its SIGHUP handler. None of the three touches process isolation.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `0e146b8`'s. No Dependabot alert was open on the day of the tag.

**Publish (run `46329663779`):**
- The owner approved the `production` environment gate.
- The wheel read back from PyPI (sha256 `9219d2874fcf9c94…`) carries `Version: 2.43.0`, `Requires-Dist:
  nodus-lang==6.0.1`, `AINDY/nodus/stdlib/memory.nd`, no `.nodus/` entry, and the strict default (`0`/`false`/`no`/`off`
  opt out).
- Boot Smoke on the published wheel installed on **attempt 2** (PyPI's simple index lagged the JSON API; the retry
  waited it out).
- The GitHub release is non-draft (00:48Z on 2026-11-30).

---

---

## Entry 071 — 2026-12-11

**Trigger:** `v2.45.0` release tag (`sandbox-escape-linux.yml`, run `48726524337`).
**Commit:** `d60601c` (release PR #1067's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:a10f809ab1427854290907316e1b8a76e4e2ab781cbf1138f42cdeb70f4c665c`. **★ The digest changed:** Entries 061 to
070 ran on `sha256:7fbad8e4…`. The tag floats, so upstream's rebuild was pulled; nothing here selected it.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.93s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `48726524337`).

**Nothing inside the certified boundary moved.** `git diff v2.44.0..v2.45.0` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/` and `sandbox-escape-linux.yml` is empty.
`publish.yml` changed by one line, the `actions/setup-node` pin (7.1.0 → 7.2.0, #1061).

**Near the boundary, recorded so nobody reads it as inside.** nodus-lang 6.4.0 → 6.7.0 (#1063) and the failed-step
check on `flow-graph` workflows (#1064, DEC-149) change the Nodus guest layer, not the certified container sandbox.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `d60601c`'s. No Dependabot alert was open just before the tag.

**Publish (run `48726524398`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `c3e9b17be57231db…`) carries `Version: 2.45.0`, `Requires-Dist:
  nodus-lang==6.7.0`, no `.nodus/` entry, and the code for #1064 and #1066.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (06:17Z on 2026-12-11).

## Entry 072 — 2026-12-22

**Trigger:** `v2.45.1` release tag (`sandbox-escape-linux.yml`, run `50972221721`).
**Commit:** `7055d0e` (release PR #1094's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`. **★ The digest changed:** Entry 071 ran on
`sha256:a10f809a…`. The tag floats, so upstream's rebuild was pulled; nothing here selected it.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.49s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `50972221721`).

**Nothing inside the certified boundary moved.** `git diff v2.45.0..v2.45.1` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/` and `sandbox-escape-linux.yml` is empty.
`publish.yml` changed only in the lint job's `Install Ruff` step, which now reads the pin from `requirements.txt`
(#1081); it installed ruff 0.17.8 and passed.

**Near the boundary, recorded so nobody reads it as inside.** This is a dependency release (#1080, #1093). pymongo
4.19.0 → 4.20.3 carries four upstream CVE fixes, cryptography moved 50 → 51; neither touches the container sandbox.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `7055d0e`'s. No Dependabot alert was open just before the tag.

**Publish (run `50972221709`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `f480f6ec3a9b9d5a…`) carries `Version: 2.45.1`, `Requires-Dist:
  pymongo==4.20.3`, `cryptography==51.0.1`, `opentelemetry-api==1.46.2`, `nodus-lang==6.7.0`, and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (04:38Z on 2026-12-22).

## Entry 073 — 2026-12-25

**Trigger:** `v2.46.0` release tag (`sandbox-escape-linux.yml`, run `51854343086`).
**Commit:** `8abed5b` (release PR #1101's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`, unchanged from Entry 072.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 10.81s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `51854343086`).

**Nothing inside the certified boundary moved.** `git diff v2.45.1..v2.46.0` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/`, `sandbox-escape-linux.yml` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside.** DEC-150 turns memory expansion's similar half on by
default (#1098). FR-72 / DEC-151 (#1100) changes how a circuit-refused outbound call is recorded and stops the
embedding sweep on an open circuit. Both are in-process kernel and memory paths. Neither touches the container sandbox.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `8abed5b`'s. No Dependabot alert was open just before the tag.

**Publish (run `51854343082`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `5e3e059626adcc1b…`) carries `Version: 2.46.0`, `Requires-Dist:
  nodus-lang==6.7.0`, `pymongo==4.20.3`, the FR-72 `external.call.rejected` path, the platform SPA (24 files under
  `AINDY/platform/dist/`), and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (22:08Z on 2026-12-25).

## Entry 074 — 2026-12-27

**Trigger:** `v2.47.0` release tag (`sandbox-escape-linux.yml`, run `52175450896`).
**Commit:** `af7dfc4` (release PR #1189's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`, unchanged from Entry 073.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 4.60s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `52175450896`).

**Nothing inside the certified boundary moved.** `git diff v2.46.0..v2.47.0` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/`, `sandbox-escape-linux.yml` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside.** DEC-155 (#1188) refuses an LLM provider call locally when
the provider has no API key configured. #1187 removes the undocumented `ENV=dev` startup API-key step. DEC-152 (#1106)
changes `platform_layer.__all__`. All three are in-process provider, startup and import paths. None touches the
container sandbox.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `af7dfc4`'s. No Dependabot alert was open just before the tag.

**Publish (run `52175450870`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `30fdf29c0641e4d1…`) carries `Version: 2.47.0`, `Requires-Dist:
  nodus-lang==6.7.0`, `pymongo==4.20.3`, `LLMProviderNotConfiguredError` (DEC-155), no `ENV=dev` key step, the
  platform SPA (24 files under `AINDY/platform/dist/`), and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 2**: the simple index lagged the JSON API by one 30-second
  wait.
- The GitHub release is non-draft (21:49Z on 2026-12-27).
- The tag is lightweight, unlike every earlier release tag (annotated). Nothing depends on the type; it was left as is
  rather than force-pushed, which would have re-triggered `publish.yml`.

## Entry 075 — 2026-12-27

**Trigger:** `v2.48.0` release tag (`sandbox-escape-linux.yml`, run `52199247849`).
**Commit:** `b7d50bf` (release PR #1198's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`, unchanged from Entry 074.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.41s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `52199247849`).

**Nothing inside the certified boundary moved.** `git diff v2.47.0..v2.48.0` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/`, `sandbox-escape-linux.yml` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- DEC-156 (#1197) adds a readiness check on the syscall registry and an opt-in fail-closed quota admission.
- #1196 reads a deployment profile's requirements from its contract. That includes `hostile-third-party`, which stays
  unsatisfiable without a strong-sandbox launcher (SANDBOX-LAUNCHER-1).
- #1193 counts a Nodus guest's `sys()` effects in the worker. It changes counters only, not the guest's confinement.

None touches the container sandbox.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `b7d50bf`'s. No Dependabot alert was open just before the tag.

**Publish (run `52199247840`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `1c879163d43647fc…`) carries `Version: 2.48.0`, `Requires-Dist:
  nodus-lang==6.7.0`, `pymongo==4.20.3`, `model_registry.runtime_owned_table_names`, the DEC-156 `quota_backend`
  blocker, the platform SPA (24 files under `AINDY/platform/dist/`), and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (01:09Z on 2026-12-28).
- The tag is annotated again; v2.47.0's was the one lightweight exception.

## Entry 076 — 2026-12-27

**Trigger:** `v2.49.0` release tag (`sandbox-escape-linux.yml`, run `52220586219`).
**Commit:** `f8efc6f` (release PR #1204's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`, unchanged from Entry 075.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.19s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `52220586219`).

**Nothing inside the certified boundary moved.** `git diff v2.48.0..v2.49.0` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/`, `sandbox-escape-linux.yml` and `publish.yml` is empty.

**Near the boundary, recorded so nobody reads it as inside:**
- #1201 makes plugin-bundle signing usable: an operator trust source, enforcement on the active deployment profile, and
  the signature-required profiles read from the deployment contract.
- #1203 refuses an external Python extension whose declared integrity has no local bytes to check, and splits the
  provenance summary.

Both act on plugin admission (provenance), before any sandbox launch; neither changes the container sandbox.
DEC-158 (#1202) changes which transaction an in-request event rides.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `f8efc6f`'s. No Dependabot alert was open just before the tag.

**Publish (run `52220586341`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `b4182dfb4394fc42…`) carries `Version: 2.49.0`, `Requires-Dist:
  nodus-lang==6.7.0`, `pymongo==4.20.3`, DEC-158's `independent` emit, `AINDY_TRUSTED_SIGNING_KEYS`, the platform SPA
  (24 files under `AINDY/platform/dist/`), and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 2**: the simple index lagged one retry.
- The GitHub release is non-draft (04:04Z on 2026-12-28).
- The tag is annotated.

## Entry 077 — 2026-12-29

**Trigger:** `v2.49.1` release tag (`sandbox-escape-linux.yml`, run `52448700328`).
**Commit:** `b9a3dfa` (release PR #1218's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`, unchanged from Entry 076.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 7.23s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `52448700328`).

**Nothing inside the certified boundary moved.** `git diff v2.49.0..v2.49.1` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/`, `sandbox-escape-linux.yml` and `publish.yml` is empty.

**Outside the boundary:** starlette 1.11.2 (#1216, four upstream advisories) and the MCP OAuth token check attached to
the endpoint (#1217). Both act on HTTP serving, not on the container sandbox.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `b9a3dfa`'s.

**Publish (run `52448700325`):**
- The `production` environment gate was passed.
- The wheel read back from PyPI (sha256 `c5764cdbe5839b9e…`) carries `Version: 2.49.1`, `Requires-Dist:
  starlette==1.11.2`, `nodus-lang==6.7.0`, `pymongo==4.20.3`, `require_token_on_endpoint` and its call, the platform
  SPA (24 files under `AINDY/platform/dist/`), and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (04:32Z on 2026-12-29).
- The tag is annotated.

## Entry 078 — 2027-01-02

**Trigger:** `v2.49.2` release tag (`sandbox-escape-linux.yml`, run `53252653836`).
**Commit:** `38282e3` (release PR #1222's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`, unchanged from Entry 077.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 6.80s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `53252653836`).

**Nothing inside the certified boundary moved.** `git diff v2.49.1..v2.49.2` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/`, `sandbox-escape-linux.yml` and `publish.yml` is empty.

**Outside the boundary:** nodus-lang 6.8.0 (#1220) and the memory owner checks (#1221). Neither changes the container
sandbox, and this suite does not exercise either one.

**Schema:** no migration (Alembic `0022`, contract `2026-11-09`), so the `Upgrade Path Guard` passed trivially and its
negative control carried the meaning. All 12 required checks passed on the release PR's head, whose tree is identical
to `38282e3`'s.

**Publish (run `53252654017`):**
- The `production` environment gate was passed after this suite had finished (suite 05:13Z, PyPI upload 05:23Z).
- The wheel read back from PyPI (sha256 `d12b516ed0076b52…`) is version 2.49.2 with `Requires-Dist:
  nodus-lang==6.8.0`. All 375 of its Python files match the tag. It carries the platform SPA (24 files under
  `AINDY/platform/dist/`) and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 1**.
- The GitHub release is non-draft (05:25Z on 2027-01-02).
- The tag is annotated.

## Entry 079 — 2027-01-02

**Trigger:** `v2.50.0` release tag (`sandbox-escape-linux.yml`, run `53279467945`).
**Commit:** `e821ea9` (release PR #1229's merge commit).
**Platform:** GitHub `ubuntu-latest`, native Linux containers backend.
**Image:** `python:3.11-alpine` (`SANDBOX_ESCAPE_IMAGE`), digest
`sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586`, unchanged from Entry 078.
**Summary:** 17 / 17 PASS — 0 FAIL — 0 SKIP (`17 passed, 3 warnings in 5.07s`)
**Artifact:** `linux-sandbox-escape-results` (`sandbox_escape_results.json`, run `53279467945`).

**Nothing inside the certified boundary moved.** `git diff v2.49.2..v2.50.0` over `sandbox_runner.py`,
`sandbox_certification.py`, `plugin_host.py`, `tests/sandbox/`, `sandbox-escape-linux.yml` and `publish.yml` is empty.

**Outside the boundary:** script scopes (DEC-161, DEC-162), MCP caller authentication (DEC-159, DEC-160) and
nodus-lang 6.9.0 (#1228). They act on the Nodus guest and on MCP serving, not on the container sandbox, and this suite
does not exercise them.

**Schema:** Alembic `0022` → `0023`, contract `2026-11-09` → `2027-01-02` (three nullable `caller_limit` columns), so the
`Upgrade Path Guard` carried meaning this time: it refused the 2.49.2 schema and reconciled it to `0023`. That path is
`bootstrap-schema`. CI runs the migration itself only on a blank database, where it skips absent tables, so its `ALTER`
statements were run by hand against a 2.49.2 schema on PostgreSQL 16: upgrade, downgrade and a repeated upgrade all
passed. All 12 required checks passed on the release PR's head, whose tree is identical to `e821ea9`'s.

**Publish (run `53279467930`):**
- The `production` environment gate was passed after this suite had finished (suite 09:39Z, PyPI upload 09:42Z).
- The wheel read back from PyPI (sha256 `21c2016644f7bb1a…`) is version 2.50.0 with `Requires-Dist:
  nodus-lang==6.9.0`. All 376 of its Python files match the tag. It carries the platform SPA (24 files under
  `AINDY/platform/dist/`) and no `.nodus/` entry.
- Boot Smoke on the published wheel installed on **attempt 2**: the simple index lagged one retry.
- The GitHub release is non-draft (09:44Z on 2027-01-02).
- The tag is annotated.
