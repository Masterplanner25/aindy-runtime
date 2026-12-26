from __future__ import annotations

import json
import queue

import pytest


pytestmark = pytest.mark.runtime_only


@pytest.fixture(autouse=True)
def _no_real_kernel_evidence_for_fake_pid(monkeypatch):
    """The fake host process reports a made-up PID (4242). On a Linux host the post-launch
    verifier then reads the REAL ``/proc/4242``: when an unrelated process happens to hold that
    PID it is "kernel observable", has no seccomp and shares our namespaces, so all three guard
    fields read False and the verification fails. That made these tests depend on the CI
    runner's process table (a docs-only PR failed Runtime Contracts on 2026-12-26). Report
    "not observable", which is what a non-Linux host already sees, so the worker's
    self-report is the verification method, as the fake intends.
    """
    import AINDY.platform_layer.plugin_host as plugin_host

    monkeypatch.setattr(
        plugin_host,
        "read_all_kernel_evidence",
        lambda pid, runtime_pid: {"kernel_observable": False, "pid": pid},
    )


@pytest.fixture
def clean_plugin_hosts():
    from AINDY.platform_layer.plugin_host import reset_plugin_hosts

    reset_plugin_hosts()
    try:
        yield
    finally:
        reset_plugin_hosts()


class _FakeReadablePipe:
    def __init__(self) -> None:
        self._queue: queue.Queue[str] = queue.Queue()

    def put_line(self, line: str) -> None:
        self._queue.put(line)

    def readline(self) -> str:
        return self._queue.get()


class _FakeWritablePipe:
    def __init__(self, on_line) -> None:
        self._on_line = on_line
        self._buffer = ""

    def write(self, chunk: str) -> int:
        self._buffer += chunk
        return len(chunk)

    def flush(self) -> None:
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            if line:
                self._on_line(line)


class _FakeHostProcess:
    def __init__(self, args, **kwargs) -> None:
        self.args = list(args)
        self.kwargs = kwargs
        self.pid = 4242
        self.returncode = None
        self._started_handler = None
        self._started_plugin_root = None
        self._extension_name = None
        self._owner_class = None
        self._sandbox_instance_id = None
        self.stdout = _FakeReadablePipe()
        self.stderr = _FakeReadablePipe()
        self.stdin = _FakeWritablePipe(self._handle_line)

    def _handle_line(self, raw: str) -> None:
        payload = json.loads(raw)
        command = payload["command"]
        context = dict(payload.get("context") or {})
        plugin_context = dict(context.get("plugin_context") or {})
        runtime_api = dict(plugin_context.get("runtime_api") or {})
        if command == "start":
            self._started_handler = payload.get("handler")
            self._started_plugin_root = payload.get("plugin_root")
            self._extension_name = str(plugin_context.get("extension_name") or "")
            self._owner_class = str(plugin_context.get("owner_class") or "")
            self._sandbox_instance_id = str(runtime_api.get("sandbox_instance_id") or "")
            response = {
                "ok": True,
                "provenance": {
                    "module_name": "sample_plugin",
                    "source_path": payload.get("plugin_root"),
                },
            }
        elif command == "heartbeat":
            response = {"ok": True, "pid": 999, "request_count": 1, "started": True}
        elif command == "probe":
            response = {
                "ok": True,
                "pid": 999,
                "started": True,
                "probe": {
                    "worker_instance_id": "worker-fake-1",
                    "verification_scope": "live-worker-self-report-over-authenticated-rpc",
                    "session_continuity": {
                        "started": True,
                        "started_at": "2026-05-22T00:00:00+00:00",
                        "request_count": 1,
                        "handler": self._started_handler or "sample_plugin:handler",
                        "plugin_root": self._started_plugin_root,
                        "extension_name": self._extension_name,
                        "owner_class": self._owner_class,
                        "sandbox_instance_id": self._sandbox_instance_id,
                    },
                    "isolation_state": {
                        "import_guard_active": True,
                        "filesystem_guard_active": True,
                        "network_guard_active": True,
                        "guards_installed": True,
                        "environment_stripped": True,
                        "runtime_modules_pruned": True,
                    },
                    "boundary_metadata": {
                        "runtime_api_channel_hidden": True,
                        "private_targets_allowed": False,
                        "provenance": {"module_name": "sample_plugin"},
                    },
                    "mount_network_state": {
                        "artifact_read_access": {"status": "passed", "verified": True},
                        "artifact_write_blocked": {"status": "passed", "verified": True},
                        "writable_temp_scope": {"status": "passed", "verified": True},
                        "host_path_access_blocked": {"status": "passed", "verified": True},
                        "network_policy": {
                            "socket_guard_active": {"status": "passed", "verified": True},
                            "deny_by_default_outbound": {"status": "passed", "verified": True},
                            "private_target_blocking": {"status": "passed", "verified": True},
                            "expected_boundary_mode": {"status": "passed", "verified": True},
                        },
                    },
                },
            }
        elif command == "execute":
            response = {"ok": True, "result": {"status": "SUCCESS", "output_patch": {"mode": "container"}}}
        elif command == "shutdown":
            response = {"ok": True, "status": "shutting_down"}
            self.returncode = 0
        else:
            response = {"ok": False, "error": f"unsupported command {command!r}"}
        self.stdout.put_line(json.dumps(response) + "\n")

    def poll(self):
        return self.returncode

    def terminate(self) -> None:
        if self.returncode is None:
            self.returncode = 0

    def kill(self) -> None:
        self.returncode = 1

    def wait(self, timeout=None) -> int:
        _ = timeout
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


class _FakeCompletedProcess:
    def __init__(self, returncode: int, stdout: str, stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _FakeStrongProbeFailureProcess(_FakeHostProcess):
    def _handle_line(self, raw: str) -> None:
        payload = json.loads(raw)
        if payload["command"] == "probe":
            response = {
                "ok": True,
                "pid": 1001,
                "started": True,
                "probe": {
                    "worker_instance_id": "",
                    "verification_scope": "live-worker-self-report-over-authenticated-rpc",
                    "session_continuity": {
                        "started": True,
                        "started_at": "2026-05-22T00:00:00+00:00",
                        "request_count": 0,
                        "handler": "sample_plugin:handler",
                        "plugin_root": payload.get("plugin_root"),
                        "extension_name": "wrong-extension",
                        "owner_class": "external-third-party",
                        "sandbox_instance_id": "wrong-sandbox",
                    },
                    "isolation_state": {
                        "import_guard_active": False,
                        "filesystem_guard_active": True,
                        "network_guard_active": False,
                        "guards_installed": True,
                        "environment_stripped": True,
                        "runtime_modules_pruned": True,
                    },
                    "boundary_metadata": {
                        "runtime_api_channel_hidden": False,
                        "private_targets_allowed": False,
                        "provenance": {"module_name": "sample_plugin"},
                    },
                    "mount_network_state": {
                        "artifact_read_access": {"status": "passed", "verified": True},
                        "artifact_write_blocked": {"status": "failed", "verified": False},
                        "writable_temp_scope": {"status": "passed", "verified": True},
                        "host_path_access_blocked": {"status": "failed", "verified": False},
                        "network_policy": {
                            "socket_guard_active": {"status": "passed", "verified": True},
                            "deny_by_default_outbound": {"status": "failed", "verified": False},
                            "private_target_blocking": {"status": "failed", "verified": False},
                            "expected_boundary_mode": {"status": "passed", "verified": True},
                        },
                    },
                },
            }
            self.stdout.put_line(json.dumps(response) + "\n")
            return
        super()._handle_line(raw)


def test_auto_runner_selection_prefers_container_for_distributed(monkeypatch):
    from AINDY.config import settings
    from AINDY.platform_layer.sandbox_runner import resolve_sandbox_runner_type

    monkeypatch.setattr(settings, "AINDY_PLUGIN_SANDBOX_RUNNER", "auto")
    monkeypatch.setattr(settings, "EXECUTION_MODE", "distributed")
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "distributed-api")

    assert resolve_sandbox_runner_type() == "containerized_oci"


def test_auto_runner_selection_prefers_dev_subprocess_for_single_instance(monkeypatch):
    from AINDY.config import settings
    from AINDY.platform_layer.sandbox_runner import resolve_sandbox_runner_type

    monkeypatch.setattr(settings, "AINDY_PLUGIN_SANDBOX_RUNNER", "auto")
    monkeypatch.setattr(settings, "EXECUTION_MODE", "thread")
    monkeypatch.delenv("AINDY_DEPLOYMENT_PROFILE", raising=False)

    assert resolve_sandbox_runner_type() == "insecure_dev_subprocess"


def test_explicit_strong_runner_selection_is_supported(monkeypatch):
    from AINDY.config import settings
    from AINDY.platform_layer.sandbox_runner import resolve_sandbox_runner_type

    monkeypatch.setattr(settings, "AINDY_PLUGIN_SANDBOX_RUNNER", "strong_sandbox_vm")

    assert resolve_sandbox_runner_type() == "strong_sandbox_vm"


def test_container_runner_runtime_identity_reports_pinned_digest(monkeypatch):
    from AINDY.config import settings
    from AINDY.platform_layer.sandbox_runner import ContainerizedOciSandboxRunner

    digest = "sha256:" + ("c" * 64)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE", "ghcr.io/example/aindy-runtime:test")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE_DIGEST", digest)

    metadata = ContainerizedOciSandboxRunner().metadata()

    assert metadata["runtime_identity"]["pinned"] is True
    assert metadata["runtime_identity"]["verification"] == "configured-digest"
    assert metadata["runtime_identity"]["digest"] == digest
    assert metadata["runtime_identity"]["trust_chain"]["verification_status"] == "trusted-pinned-compatible"
    assert metadata["runtime_identity"]["trust_chain"]["accepted_for_production_safe_profiles"] is True
    assert metadata["runtime_identity"]["launch_reference"] == (
        f"ghcr.io/example/aindy-runtime:test@{digest}"
    )
    assert metadata["launch_attestation"]["status"] == "not-started"
    assert metadata["launch_attestation"]["runtime_identity"]["verified"] is False


def test_container_runner_runtime_identity_reports_mutable_reference(monkeypatch):
    from AINDY.config import settings
    from AINDY.platform_layer.sandbox_runner import ContainerizedOciSandboxRunner

    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE", "ghcr.io/example/aindy-runtime:test")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE_DIGEST", "")

    metadata = ContainerizedOciSandboxRunner().metadata()

    assert metadata["runtime_identity"]["pinned"] is False
    assert metadata["runtime_identity"]["verification"] == "mutable-reference"
    assert metadata["runtime_identity"]["mutable_reference"] is True
    assert metadata["launch_attestation"]["status"] == "not-started"


def test_container_runner_runtime_identity_can_report_trusted_signed_policy(monkeypatch):
    from AINDY.config import settings
    from AINDY.platform_layer.sandbox_runner import ContainerizedOciSandboxRunner

    digest = "sha256:" + ("e" * 64)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE", "ghcr.io/example/aindy-runtime:test")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE_DIGEST", digest)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_SOURCE", "ghcr.io/example")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_TRUST_ISSUER", "example-ci")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_SIGNING_STATUS", "signature-verified")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_REQUIRED_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_TRUSTED_SOURCES", "ghcr.io/example")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_TRUSTED_ISSUERS", "example-ci")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_REQUIRE_SIGNATURE_VERIFICATION", True)

    metadata = ContainerizedOciSandboxRunner().metadata()

    assert metadata["runtime_identity"]["trust_chain"]["verification_status"] == "trusted-signed-pinned-compatible"
    assert metadata["runtime_identity"]["trust_chain"]["source_trusted"] is True
    assert metadata["runtime_identity"]["trust_chain"]["issuer_trusted"] is True
    assert metadata["runtime_identity"]["trust_chain"]["signature_verified"] is True


def test_container_runner_executes_through_plugin_host(monkeypatch, tmp_path, clean_plugin_hosts):
    from AINDY.config import settings
    from AINDY.platform_layer.plugin_host import (
        execute_plugin_host,
        shutdown_plugin_host,
        start_plugin_host,
    )
    from AINDY.platform_layer import sandbox_runner

    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE", "ghcr.io/example/aindy-runtime:test")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE_DIGEST", "sha256:" + ("d" * 64))
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME", "docker")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_SOURCE", "ghcr.io/example")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_TRUST_ISSUER", "example-ci")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_SIGNING_STATUS", "signature-verified")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_RUNTIME_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_REQUIRED_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_TRUSTED_SOURCES", "ghcr.io/example")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_TRUSTED_ISSUERS", "example-ci")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_REQUIRE_SIGNATURE_VERIFICATION", True)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_WRITABLE_TMP", True)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_NO_NEW_PRIVILEGES", True)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_DROP_ALL_CAPABILITIES", True)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_DISABLE_NETWORK", True)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_READ_ONLY_ROOTFS", True)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_PIDS_LIMIT", 64)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_MEMORY_LIMIT", "512m")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_CPU_LIMIT", 1.5)
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_CPU_SHARES", 512)
    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sandbox_runner.subprocess, "Popen", _FakeHostProcess)

    plugin_dir = tmp_path / "plugins" / "nodes"
    plugin_dir.mkdir(parents=True, exist_ok=True)

    snapshot = start_plugin_host(
        name="container-plugin",
        handler="sample_plugin:handler",
        plugin_root=plugin_dir,
        owner_class="external-third-party",
        granted_capabilities=[],
        runner_type="containerized_oci",
    )
    result = execute_plugin_host(
        name="container-plugin",
        state={"value": 1},
        runtime_context={"user_id": "u-1"},
    )

    assert snapshot["runner_type"] == "containerized_oci"
    assert snapshot["runner"]["container_runtime"] == "docker"
    assert snapshot["runner"]["image"] == "ghcr.io/example/aindy-runtime:test"
    assert snapshot["runner"]["runtime_identity"]["pinned"] is True
    assert snapshot["runner"]["runtime_identity"]["trust_chain"]["verification_status"] == "trusted-signed-pinned-compatible"
    assert snapshot["runner"]["runtime_identity"]["launch_reference"].endswith(
        "@sha256:" + ("d" * 64)
    )
    assert snapshot["runner"]["launch_attestation"]["status"] == "launch-observed"
    assert snapshot["runner"]["launch_attestation"]["backend_identity"]["active"] == "docker"
    assert snapshot["runner"]["launch_attestation"]["runtime_identity"]["verified"] is True
    assert snapshot["runner"]["launch_attestation"]["mount_mode"]["verified"] is True
    assert snapshot["runner"]["launch_attestation"]["writable_temp"]["active"] == "tmpfs:/tmp"
    assert snapshot["runner"]["launch_attestation"]["writable_temp"]["verified"] is True
    assert snapshot["runner"]["launch_attestation"]["host_path_access"]["active"] == "plugin-root-bind-only"
    assert snapshot["runner"]["launch_attestation"]["host_path_access"]["verified"] is True
    assert snapshot["runner"]["launch_attestation"]["network_mode"]["active"] == "none"
    assert snapshot["runner"]["launch_attestation"]["network_mode"]["verified"] is True
    assert snapshot["runner"]["launch_attestation"]["resource_limit_mode"]["verified"] is True
    assert set(snapshot["runner"]["launch_attestation"]["resource_limit_mode"]["verified_limits"]) == {
        "memory_limit",
        "cpu_limit",
        "cpu_shares",
        "process_limit",
    }
    assert "no_new_privileges" in snapshot["runner"]["launch_attestation"]["hardening_profiles"]["verified_controls"]
    assert snapshot["runner"]["plugin_mount_mode"] == "read-only"
    assert snapshot["runner"]["writable_tmp"] is True
    assert "no_new_privileges" in snapshot["runner"]["kernel_controls"]["active_controls"]
    assert "drop_all_capabilities" in snapshot["runner"]["kernel_controls"]["active_controls"]
    assert "disable_network" in snapshot["runner"]["kernel_controls"]["active_controls"]
    assert "read_only_rootfs" in snapshot["runner"]["kernel_controls"]["active_controls"]
    assert "pids_limit" in snapshot["runner"]["kernel_controls"]["active_controls"]
    assert snapshot["resource_limits"]["enforcement"] == "container-runtime-hard-limits"
    assert snapshot["resource_limits"]["effective_limits"]["memory_limit"] == "512m"
    assert snapshot["resource_limits"]["effective_limits"]["cpu_limit"] == 1.5
    assert snapshot["resource_limits"]["effective_limits"]["cpu_shares"] == 512
    assert snapshot["resource_limits"]["effective_limits"]["process_limit"] == 64
    assert snapshot["resource_limits"]["effective_limits"]["wall_clock_timeout_seconds"] == 30.0
    assert snapshot["sandbox_attestation"]["runtime_identity"]["pinned"] is True
    assert snapshot["sandbox_attestation"]["runtime_identity"]["trust_chain"]["accepted_for_production_safe_profiles"] is True
    assert snapshot["sandbox_attestation"]["mount_isolation"]["artifact_mount"]["verified"] is True
    assert snapshot["sandbox_attestation"]["mount_isolation"]["writable_temp"]["verified"] is True
    assert snapshot["sandbox_attestation"]["mount_isolation"]["host_path_access"]["verified"] is True
    assert snapshot["sandbox_attestation"]["network_isolation"]["deny_by_default"] is True
    assert snapshot["sandbox_attestation"]["network_isolation"]["boundary"]["active"] == "none"
    assert "no_new_privileges" in snapshot["sandbox_attestation"]["verified_hardening_controls"]
    assert snapshot["sandbox_attestation"]["launch_attestation"]["status"] == "launch-observed"
    assert result["status"] == "SUCCESS"
    assert result["output_patch"]["mode"] == "container"
    assert shutdown_plugin_host("container-plugin") is True


def test_container_runner_unavailable_fails_closed_without_fallback(monkeypatch, tmp_path, clean_plugin_hosts):
    """The container runner, with no image, refuses: no fallback to a weaker runner.

    TEST-ORDER-RUNTIME-STATE-1: this used to set the runner to `auto` and the profile by env only.
    The policy reads the PUBLISHED profile first, so it ran under `single-instance` and got the
    image error. Under its own `distributed-api`, `auto` is refused first, for a different reason.
    It now names the runner it means and publishes the profile it declares, through
    `monkeypatch.setitem` so it is given back (the conftest guard fails a test that does not).
    """
    from AINDY.config import settings
    from AINDY.platform_layer import deployment_contract as dc
    from AINDY.platform_layer.plugin_host import start_plugin_host

    monkeypatch.setattr(settings, "AINDY_PLUGIN_SANDBOX_RUNNER", "containerized_oci")
    monkeypatch.setattr(settings, "EXECUTION_MODE", "distributed")
    monkeypatch.setenv("AINDY_DEPLOYMENT_PROFILE", "distributed-api")
    monkeypatch.setitem(dc._api_runtime_state, "deployment_profile", "distributed-api")
    monkeypatch.setitem(dc._api_runtime_state, "deployment_profile_source", "test")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_CONTAINER_IMAGE", "")
    assert dc.get_api_runtime_state()["deployment_profile"] == "distributed-api"

    plugin_dir = tmp_path / "plugins" / "nodes"
    plugin_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(RuntimeError, match="AINDY_PLUGIN_CONTAINER_IMAGE"):
        start_plugin_host(
            name="missing-container-runner",
            handler="sample_plugin:handler",
            plugin_root=plugin_dir,
            owner_class="external-third-party",
            granted_capabilities=[],
        )


def test_strong_runner_reports_assurance_class_and_fails_closed_when_unavailable(monkeypatch, tmp_path, clean_plugin_hosts):
    from AINDY.config import settings
    from AINDY.platform_layer.plugin_host import start_plugin_host
    from AINDY.platform_layer.sandbox_runner import StrongSandboxVmRunner
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_LAUNCHER", "aindy-sandbox-vm")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_IMAGE", "")
    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: None)
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

    metadata = StrongSandboxVmRunner().metadata()
    plugin_dir = tmp_path / "plugins" / "nodes"
    plugin_dir.mkdir(parents=True, exist_ok=True)

    assert metadata["runner_type"] == "strong_sandbox_vm"
    assert metadata["assurance_class"] == "strong-sandbox-tier"
    assert metadata["resource_limits"]["enforcement"] == "unavailable"
    assert metadata["hardening_controls"]["active_controls"] == []

    with pytest.raises(RuntimeError, match="AINDY_PLUGIN_STRONG_SANDBOX_IMAGE|launcher 'aindy-sandbox-vm' was not found on PATH"):
        start_plugin_host(
            name="missing-strong-runner",
            handler="sample_plugin:handler",
            plugin_root=plugin_dir,
            owner_class="external-third-party",
            granted_capabilities=[],
            runner_type="strong_sandbox_vm",
        )


def test_strong_runner_reports_post_launch_verification(monkeypatch, tmp_path, clean_plugin_hosts):
    from AINDY.config import settings
    from AINDY.platform_layer.plugin_host import shutdown_plugin_host, start_plugin_host
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_LAUNCHER", "aindy-sandbox-vm")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_IMAGE", "ghcr.io/example/aindy-strong-sandbox:test")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_IMAGE_DIGEST", "sha256:" + ("f" * 64))
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_RUNTIME_SIGNING_STATUS", "signature-verified")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_RUNTIME_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_REQUIRED_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "aindy-sandbox-vm")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sandbox_runner.subprocess, "Popen", _FakeHostProcess)

    plugin_dir = tmp_path / "plugins" / "nodes"
    plugin_dir.mkdir(parents=True, exist_ok=True)

    snapshot = start_plugin_host(
        name="strong-plugin",
        handler="sample_plugin:handler",
        plugin_root=plugin_dir,
        owner_class="external-third-party",
        granted_capabilities=[],
        runner_type="strong_sandbox_vm",
    )

    assert snapshot["runner_type"] == "strong_sandbox_vm"
    assert snapshot["sandbox_attestation"]["assurance_class"] == "strong-sandbox-tier"
    assert snapshot["runner"]["assurance_properties"]["boundary_type"] == "dedicated-vm-sandbox"
    assert snapshot["runner"]["assurance_properties"]["network_mediation_model"] == "sandbox-launcher-deny-default"
    assert snapshot["runner"]["launch_attestation"]["assurance_properties"]["active"]["boundary_type"] == "dedicated-vm-sandbox"
    # SANDBOX-EVIDENCE-2: the launch argv is a request, never verification of itself.
    launch = snapshot["runner"]["launch_attestation"]
    assert launch["assurance_properties"]["verified"]["network_mediation_model"] is False
    assert launch["assurance_properties"]["requested_in_argv"]["network_mediation_model"] is True
    for field in ("mount_mode", "writable_temp", "host_path_access", "network_mode", "resource_limit_mode"):
        assert launch[field]["verified"] is False, field
        assert launch[field]["requested_in_argv"] is True, field
    assert launch["hardening_profiles"]["verified_controls"] == []
    assert "read_only_plugin_mount" in launch["hardening_profiles"]["requested_controls_in_argv"]
    assert snapshot["sandbox_attestation"]["post_launch_verification"]["status"] == "passed"
    assert snapshot["sandbox_attestation"]["post_launch_verification"]["worker_instance_id"] == "worker-fake-1"
    assert {
        "session_continuity.worker_instance_id",
        "session_continuity.sandbox_instance_id",
        "isolation_state.import_guard_active",
        "isolation_state.filesystem_guard_active",
        "isolation_state.network_guard_active",
        "boundary_metadata.runtime_api_channel_hidden",
        "mount_network_state.artifact_read_access",
        "mount_network_state.artifact_write_blocked",
        "mount_network_state.writable_temp_scope",
        "mount_network_state.host_path_access_blocked",
        "mount_network_state.network_policy.socket_guard_active",
        "mount_network_state.network_policy.deny_by_default_outbound",
        "mount_network_state.network_policy.private_target_blocking",
        "mount_network_state.network_policy.expected_boundary_mode",
    }.issubset(set(snapshot["sandbox_attestation"]["post_launch_verification"]["verified_fields"]))
    assert snapshot["sandbox_attestation"]["mount_isolation"]["live_verification"]["artifact_write_blocked"]["verified"] is True
    assert snapshot["sandbox_attestation"]["mount_isolation"]["live_verification"]["host_path_access_blocked"]["verified"] is True
    assert snapshot["sandbox_attestation"]["network_isolation"]["live_verification"]["deny_by_default_outbound"]["verified"] is True
    assert snapshot["sandbox_attestation"]["network_isolation"]["live_verification"]["expected_boundary_mode"]["verified"] is True
    assert snapshot["sandbox_attestation"]["certification"]["certification_tier"] == "strong-sandbox-certified"
    assert snapshot["sandbox_attestation"]["assurance_properties"]["session_verification_model"] == "launch-plus-post-launch-runtime-probe"

    assert shutdown_plugin_host("strong-plugin") is True


def test_strong_runner_fails_closed_on_post_launch_verification_failure(monkeypatch, tmp_path, clean_plugin_hosts):
    from AINDY.config import settings
    from AINDY.platform_layer.plugin_host import start_plugin_host
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_LAUNCHER", "aindy-sandbox-vm")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_IMAGE", "ghcr.io/example/aindy-strong-sandbox:test")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_IMAGE_DIGEST", "sha256:" + ("1" * 64))
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_RUNTIME_SIGNING_STATUS", "signature-verified")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_RUNTIME_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(settings, "AINDY_PLUGIN_STRONG_SANDBOX_REQUIRED_BASE_COMPATIBILITY", "aindy-sandbox-runtime/v1")
    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "aindy-sandbox-vm")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sandbox_runner.subprocess, "Popen", _FakeStrongProbeFailureProcess)

    plugin_dir = tmp_path / "plugins" / "nodes"
    plugin_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(RuntimeError, match="strong sandbox post-launch verification failed"):
        start_plugin_host(
            name="strong-plugin-fail",
            handler="sample_plugin:handler",
            plugin_root=plugin_dir,
            owner_class="external-third-party",
            granted_capabilities=[],
            runner_type="strong_sandbox_vm",
        )


def test_container_kernel_controls_report_supported_and_unsupported(monkeypatch):
    from AINDY.platform_layer.sandbox_runner import inspect_container_kernel_controls
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

    report = inspect_container_kernel_controls(
        container_runtime="docker",
        requested_controls={
            "no_new_privileges": True,
            "drop_all_capabilities": True,
            "disable_network": True,
            "read_only_rootfs": True,
            "pids_limit": True,
            "seccomp_profile": True,
            "apparmor_profile": True,
            "selinux_label": True,
        },
    )

    assert report["platform"] == "linux"
    assert report["runtime_available"] is True
    assert "no_new_privileges" in report["active_controls"]
    assert "seccomp_profile" in report["active_controls"]
    assert "apparmor_profile" in report["active_controls"]
    assert "selinux_label" in report["active_controls"]
    assert report["unsupported_controls"] == []


def test_container_kernel_controls_report_unsupported_explicitly_on_non_linux(monkeypatch):
    from AINDY.platform_layer.sandbox_runner import inspect_container_kernel_controls
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")

    report = inspect_container_kernel_controls(
        container_runtime="docker",
        requested_controls={
            "no_new_privileges": True,
            "seccomp_profile": True,
            "apparmor_profile": True,
            "selinux_label": True,
        },
    )

    assert report["platform"] == "windows"
    assert report["active_controls"] == []
    unsupported = {entry["control"]: entry["reason"] for entry in report["unsupported_controls"]}
    assert "no_new_privileges" in unsupported
    assert "seccomp_profile" in unsupported
    assert "apparmor_profile" in unsupported
    assert "selinux_label" in unsupported


def test_container_resource_limits_report_unavailable_runtime_explicitly(monkeypatch):
    from AINDY.platform_layer.sandbox_runner import inspect_container_resource_limits
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: None)
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

    report = inspect_container_resource_limits(
        container_runtime="docker",
        requested_limits={
            "memory_limit": "256m",
            "cpu_limit": 1.0,
            "cpu_shares": 256,
            "process_limit": 32,
            "wall_clock_timeout_seconds": 30.0,
        },
    )

    assert report["enforcement"] == "unavailable"
    assert report["runtime_available"] is False
    assert report["effective_limits"]["memory_limit"] == "256m"
    assert report["effective_limits"]["cpu_limit"] == 1.0
    assert report["effective_limits"]["process_limit"] == 32
    unsupported = {entry["limit"]: entry["reason"] for entry in report["unsupported_limits"]}
    assert "memory_limit" in unsupported
    assert "cpu_limit" in unsupported
    assert "process_limit" in unsupported


def test_sandbox_platform_matrix_reports_linux_hardened_support(monkeypatch):
    from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

    matrix = sandbox_platform_capability_matrix()

    assert matrix["schema_version"] == "2026-05-21"
    assert matrix["current_platform"] == "linux"
    assert matrix["support_contract"]["strong_sandbox_supported_host_platforms"] == [
        "linux"
    ]
    assert matrix["support_contract"]["hostile_third_party_supported_host_platforms"] == [
        "linux"
    ]
    assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is True
    assert matrix["current_environment"]["support_levels"]["contained_process"]["support"] == "supported"
    assert matrix["current_environment"]["support_levels"]["container_sandbox"]["support"] == "supported"
    assert matrix["current_environment"]["support_levels"]["strong_sandbox"]["support"] == "supported"
    assert matrix["current_environment"]["equivalence_status"] == "full-strong-sandbox-support"
    assert matrix["current_environment"]["highest_supported_assurance_class"] == "strong-sandbox-tier"
    assert matrix["current_environment"]["high_assurance_hostile_workload_support"] is True
    assert "containerized_oci" in matrix["current_environment"]["available_runner_types"]
    assert "strong_sandbox_vm" in matrix["current_environment"]["available_runner_types"]
    assert "seccomp_profile" in matrix["current_environment"]["available_hardening_controls"]["containerized_oci"]
    assert "sandbox-runtime-hard-limits" in matrix["current_environment"]["available_hardening_controls"]["strong_sandbox_vm"]


def test_sandbox_platform_matrix_reports_windows_degraded_support(monkeypatch):
    from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        sandbox_runner.subprocess, "run",
        lambda *a, **k: _FakeCompletedProcess(1, "", ""),
    )

    matrix = sandbox_platform_capability_matrix()

    assert matrix["current_platform"] == "windows"
    assert matrix["support_contract"]["strong_sandbox_supported_host_platforms"] == [
        "linux"
    ]
    assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is False
    assert matrix["current_environment"]["support_levels"]["contained_process"]["support"] == "supported"
    assert matrix["current_environment"]["support_levels"]["container_sandbox"]["support"] == "supported"
    assert matrix["current_environment"]["support_levels"]["strong_sandbox"]["support"] == "unsupported"
    assert matrix["current_environment"]["equivalence_status"] == "non-equivalent-container-grade-only"
    assert matrix["current_environment"]["highest_supported_assurance_class"] == "container-grade-sandbox"
    assert matrix["current_environment"]["high_assurance_hostile_workload_support"] is False
    assert "containerized_oci" in matrix["current_environment"]["available_runner_types"]
    assert "strong_sandbox_vm" not in matrix["current_environment"]["available_runner_types"]
    assert any(
        "linux-only kernel controls" in entry.lower()
        for entry in matrix["current_environment"]["degraded_modes"]
    )
    assert any(
        "strong_sandbox_vm" in entry.lower()
        for entry in matrix["current_environment"]["degraded_modes"]
    )


def test_sandbox_platform_matrix_reports_macos_without_strong_sandbox_support(monkeypatch):
    from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix
    import AINDY.platform_layer.sandbox_runner as sandbox_runner

    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        sandbox_runner.subprocess, "run",
        lambda *a, **k: _FakeCompletedProcess(1, "", ""),
    )

    matrix = sandbox_platform_capability_matrix()

    assert matrix["current_platform"] == "darwin"
    assert matrix["support_contract"]["hostile_third_party_supported_host_platforms"] == [
        "linux"
    ]
    assert matrix["current_environment"]["support_levels"]["container_sandbox"]["support"] == "supported"
    assert matrix["current_environment"]["support_levels"]["strong_sandbox"]["support"] == "unsupported"
    assert matrix["current_environment"]["equivalence_status"] == "non-equivalent-container-grade-only"
    assert matrix["current_environment"]["highest_supported_assurance_class"] == "container-grade-sandbox"
    assert matrix["current_environment"]["high_assurance_hostile_workload_support"] is False
    assert any(
        "native macos kernel policy enforcement" in entry.lower()
        for entry in matrix["current_environment"]["degraded_modes"]
    )


class TestDetectLinuxContainerBackend:
    def test_linux_host_runtime_available_uses_shutil_which_only(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/usr/bin/docker")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

        subprocess_calls: list[object] = []

        def _must_not_run(*args: object, **kwargs: object) -> object:
            subprocess_calls.append(args)
            raise AssertionError("subprocess.run must not be called on a Linux host")

        monkeypatch.setattr(sandbox_runner.subprocess, "run", _must_not_run)

        result = _detect_linux_container_backend("docker")

        assert result["runtime"] == "docker"
        assert result["runtime_available"] is True
        assert result["linux_container_backend"] is True
        assert result["os_type"] == "linux"
        assert result["detection_method"] == "shutil_which_only"
        assert result["detection_error"] is None
        assert subprocess_calls == []

    def test_linux_host_runtime_not_available(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: None)
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

        result = _detect_linux_container_backend("docker")

        assert result["runtime"] == "docker"
        assert result["runtime_available"] is False
        assert result["linux_container_backend"] is False
        assert result["detection_method"] == "unavailable"

    def test_windows_host_docker_info_reports_linux(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *args, **kwargs: _FakeCompletedProcess(0, '{"OSType":"linux","ServerVersion":"25.0.0"}'),
        )

        result = _detect_linux_container_backend("docker")

        assert result["runtime"] == "docker"
        assert result["runtime_available"] is True
        assert result["linux_container_backend"] is True
        assert result["detection_method"] == "docker_info_json"
        assert result["os_type"] == "linux"
        assert result["detection_error"] is None

    def test_windows_host_docker_info_reports_windows(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *args, **kwargs: _FakeCompletedProcess(0, '{"OSType":"windows","ServerVersion":"25.0.0"}'),
        )

        result = _detect_linux_container_backend("docker")

        assert result["linux_container_backend"] is False
        assert result["os_type"] == "windows"
        assert result["detection_method"] == "docker_info_json"
        assert result["detection_error"] is None

    def test_macos_host_docker_info_reports_linux(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Darwin")
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *args, **kwargs: _FakeCompletedProcess(0, '{"OSType":"linux"}'),
        )

        result = _detect_linux_container_backend("docker")

        assert result["linux_container_backend"] is True
        assert result["detection_method"] == "docker_info_json"
        assert result["os_type"] == "linux"

    def test_windows_host_docker_info_times_out(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")

        def _timeout(*args: object, **kwargs: object) -> object:
            raise sandbox_runner.subprocess.TimeoutExpired(cmd="docker", timeout=3.0)

        monkeypatch.setattr(sandbox_runner.subprocess, "run", _timeout)

        result = _detect_linux_container_backend("docker")

        assert result["linux_container_backend"] is False
        assert result["detection_method"] == "docker_info_json"
        error = result["detection_error"] or ""
        assert "timed out" in error.lower() or "timeout" in error.lower()

    def test_windows_host_docker_info_returns_invalid_json(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *args, **kwargs: _FakeCompletedProcess(0, "not-valid-json{{{"),
        )

        result = _detect_linux_container_backend("docker")

        assert result["linux_container_backend"] is False
        assert result["detection_method"] == "docker_info_json"
        assert "json" in (result["detection_error"] or "").lower()

    def test_windows_host_docker_info_nonzero_exit(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "docker")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *args, **kwargs: _FakeCompletedProcess(1, "", "docker: error connecting to daemon"),
        )

        result = _detect_linux_container_backend("docker")

        assert result["linux_container_backend"] is False
        assert result["detection_method"] == "docker_info_json"
        error = result["detection_error"] or ""
        assert "1" in error or "error" in error.lower()

    def test_non_linux_host_runtime_not_available(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_linux_container_backend

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: None)
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")

        result = _detect_linux_container_backend("docker")

        assert result["linux_container_backend"] is False
        assert result["detection_method"] == "unavailable"
        assert result["runtime_available"] is False


def _make_detection(linux_container_backend: bool, detection_method: str = "docker_info_json") -> dict:
    return {
        "runtime": "docker",
        "runtime_available": True,
        "linux_container_backend": linux_container_backend,
        "os_type": "linux" if linux_container_backend else None,
        "detection_method": detection_method,
        "detection_error": None,
        "operator_note": "mocked",
    }


class TestPlatformMatrixWithLinuxContainerBackend:
    def test_linux_host_runtime_available_production_safe(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

        matrix = sandbox_platform_capability_matrix()

        assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is True
        assert matrix["current_container_backend_detection"]["linux_container_backend"] is True
        assert matrix["current_container_backend_detection"]["detection_method"] == "shutil_which_only"
        assert matrix["support_contract"]["production_safe_container_supported_host_platforms"] == ["linux"]
        assert matrix["support_contract"]["production_safe_third_party_supported_host_platforms"] == ["linux"]

    def test_linux_host_runtime_not_available_production_not_safe(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: None)
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")

        matrix = sandbox_platform_capability_matrix()

        assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is False
        assert matrix["current_container_backend_detection"]["linux_container_backend"] is False
        assert matrix["current_container_backend_detection"]["detection_method"] == "unavailable"
        assert matrix["support_contract"]["production_safe_third_party_supported_host_platforms"] == ["linux"]

    def test_windows_host_linux_backend_production_safe(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(
            sandbox_runner, "_detect_linux_container_backend",
            lambda _: _make_detection(True),
        )

        matrix = sandbox_platform_capability_matrix()

        assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is True
        assert matrix["current_container_backend_detection"]["linux_container_backend"] is True
        assert "windows" in matrix["support_contract"]["production_safe_third_party_supported_host_platforms"]
        assert "linux" in matrix["support_contract"]["production_safe_third_party_supported_host_platforms"]
        assert matrix["support_contract"]["production_safe_container_supported_host_platforms"] == ["linux"]
        assert any(
            "host virtualization" in entry.lower()
            for entry in matrix["current_environment"]["degraded_modes"]
        )

    def test_windows_host_no_linux_backend_production_not_safe(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(
            sandbox_runner, "_detect_linux_container_backend",
            lambda _: _make_detection(False),
        )

        matrix = sandbox_platform_capability_matrix()

        assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is False
        assert matrix["support_contract"]["production_safe_third_party_supported_host_platforms"] == ["linux"]
        assert any(
            "not report a linux-container backend" in entry.lower()
            for entry in matrix["current_environment"]["degraded_modes"]
        )

    def test_macos_host_linux_backend_production_safe(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Darwin")
        monkeypatch.setattr(
            sandbox_runner, "_detect_linux_container_backend",
            lambda _: _make_detection(True),
        )

        matrix = sandbox_platform_capability_matrix()

        assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is True
        assert "darwin" in matrix["support_contract"]["production_safe_third_party_supported_host_platforms"]
        assert "linux" in matrix["support_contract"]["production_safe_third_party_supported_host_platforms"]

    def test_windows_host_runtime_not_available_production_not_safe(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: None)
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")

        matrix = sandbox_platform_capability_matrix()

        assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is False
        assert matrix["current_container_backend_detection"]["linux_container_backend"] is False
        assert matrix["current_container_backend_detection"]["detection_method"] == "unavailable"
        assert matrix["support_contract"]["production_safe_third_party_supported_host_platforms"] == ["linux"]

    def test_static_supported_platforms_unchanged_by_detection(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(
            sandbox_runner, "_detect_linux_container_backend",
            lambda _: _make_detection(True),
        )

        matrix = sandbox_platform_capability_matrix()

        # Linux is natively production-safe.
        assert matrix["supported_platforms"]["linux"]["production_safe_third_party_plugin_execution"] is True
        # Windows and macOS now show production-safe in the static matrix because Docker
        # Desktop on both platforms supports Linux containers (WSL2/Hyper-V, VF/HyperKit).
        assert matrix["supported_platforms"]["windows"]["production_safe_third_party_plugin_execution"] is True
        assert matrix["supported_platforms"]["darwin"]["production_safe_third_party_plugin_execution"] is True
        # PLATFORM_OTHER has no container runtime — not production-safe.
        assert matrix["supported_platforms"]["other"]["production_safe_third_party_plugin_execution"] is False
        assert matrix["current_environment"]["production_safe_third_party_plugin_execution"] is True


# ── Tests: sandbox_runner_assurance_posture operator_note ────────────────────

def test_assurance_posture_containerized_oci_has_operator_note_mentioning_ceiling_and_method():
    from AINDY.platform_layer.sandbox_runner import (
        ASSURANCE_CEILING_WORKER_SELF_REPORT_VERIFIED,
        RUNNER_CONTAINERIZED_OCI,
        VERIFICATION_METHOD_NONE,
        sandbox_runner_assurance_posture,
    )

    posture = sandbox_runner_assurance_posture(RUNNER_CONTAINERIZED_OCI)

    assert "operator_note" in posture
    note = posture["operator_note"]
    assert "assurance_ceiling" in note
    assert "verification_method" in note
    assert posture["assurance_ceiling"] == ASSURANCE_CEILING_WORKER_SELF_REPORT_VERIFIED
    assert posture["verification_method"] == VERIFICATION_METHOD_NONE


def test_assurance_posture_strong_sandbox_worker_self_report_branch_has_operator_note(monkeypatch):
    import AINDY.platform_layer.sandbox_runner as sandbox_runner
    from AINDY.platform_layer.sandbox_runner import (
        ASSURANCE_CEILING_WORKER_SELF_REPORT_VERIFIED,
        RUNNER_STRONG_SANDBOX_VM,
        VERIFICATION_METHOD_WORKER_SELF_REPORT,
        sandbox_runner_assurance_posture,
    )

    monkeypatch.setattr(sandbox_runner, "strong_sandbox_kernel_observable_evidence_seen", lambda: False)

    posture = sandbox_runner_assurance_posture(RUNNER_STRONG_SANDBOX_VM)

    assert "operator_note" in posture
    note = posture["operator_note"]
    assert "assurance_ceiling" in note
    assert "verification_method" in note
    assert posture["assurance_ceiling"] == ASSURANCE_CEILING_WORKER_SELF_REPORT_VERIFIED
    assert posture["verification_method"] == VERIFICATION_METHOD_WORKER_SELF_REPORT


def test_assurance_posture_strong_sandbox_kernel_observable_branch_has_operator_note(monkeypatch):
    import AINDY.platform_layer.sandbox_runner as sandbox_runner
    from AINDY.platform_layer.sandbox_runner import (
        ASSURANCE_CEILING_KERNEL_OBSERVABLE_VERIFIED,
        RUNNER_STRONG_SANDBOX_VM,
        VERIFICATION_METHOD_KERNEL_OBSERVABLE,
        sandbox_runner_assurance_posture,
    )

    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sandbox_runner, "strong_sandbox_kernel_observable_evidence_seen", lambda: True)

    posture = sandbox_runner_assurance_posture(RUNNER_STRONG_SANDBOX_VM)

    assert "operator_note" in posture
    note = posture["operator_note"]
    assert "assurance_ceiling" in note
    assert "verification_method" in note
    assert posture["assurance_ceiling"] == ASSURANCE_CEILING_KERNEL_OBSERVABLE_VERIFIED
    assert posture["verification_method"] == VERIFICATION_METHOD_KERNEL_OBSERVABLE


def test_assurance_posture_insecure_dev_subprocess_has_operator_note():
    from AINDY.platform_layer.sandbox_runner import (
        ASSURANCE_CEILING_NO_ISOLATION_GUARANTEE,
        RUNNER_INSECURE_DEV_SUBPROCESS,
        VERIFICATION_METHOD_NONE,
        sandbox_runner_assurance_posture,
    )

    posture = sandbox_runner_assurance_posture(RUNNER_INSECURE_DEV_SUBPROCESS)

    assert "operator_note" in posture
    note = posture["operator_note"]
    assert "assurance_ceiling" in note
    assert "verification_method" in note
    assert posture["assurance_ceiling"] == ASSURANCE_CEILING_NO_ISOLATION_GUARANTEE
    assert posture["verification_method"] == VERIFICATION_METHOD_NONE


class TestListSupportedSandboxRunnersOperatorNote:
    """Guards against reordering the dict literal so **sandbox_runner_assurance_posture(...)
    comes after the explicit operator_note key. If reordered, the spread would override the
    explicit per-runner value and this test would fail."""

    def test_insecure_dev_subprocess_has_explicit_operator_note(self):
        from AINDY.platform_layer.sandbox_runner import (
            RUNNER_INSECURE_DEV_SUBPROCESS,
            list_supported_sandbox_runners,
        )
        runners = {r["runner_type"]: r for r in list_supported_sandbox_runners()}
        note = runners[RUNNER_INSECURE_DEV_SUBPROCESS]["operator_note"]
        assert note.startswith("This runner launches the extension worker in a local subprocess.")

    def test_containerized_oci_has_explicit_operator_note(self):
        from AINDY.platform_layer.sandbox_runner import (
            RUNNER_CONTAINERIZED_OCI,
            list_supported_sandbox_runners,
        )
        runners = {r["runner_type"]: r for r in list_supported_sandbox_runners()}
        note = runners[RUNNER_CONTAINERIZED_OCI]["operator_note"]
        assert note.startswith("This runner launches the extension worker in an operator-supplied")

    def test_strong_sandbox_vm_has_explicit_operator_note(self):
        from AINDY.platform_layer.sandbox_runner import (
            RUNNER_STRONG_SANDBOX_VM,
            list_supported_sandbox_runners,
        )
        runners = {r["runner_type"]: r for r in list_supported_sandbox_runners()}
        note = runners[RUNNER_STRONG_SANDBOX_VM]["operator_note"]
        assert note.startswith("This runner targets a dedicated VM-grade sandbox launcher that is")


def test_extension_execution_model_production_safe_platforms_populated_on_windows_with_linux_backend(
    monkeypatch,
):
    import AINDY.platform_layer.sandbox_runner as sandbox_runner
    from AINDY.platform_layer.extension_execution_model import extension_execution_model_contract

    monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "runner")
    monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        sandbox_runner, "_detect_linux_container_backend",
        lambda _: _make_detection(True),
    )

    contract = extension_execution_model_contract()
    third_party_surface = next(
        entry
        for entry in contract["surface_matrix"]
        if entry["surface_id"] == "dynamic-plugin-node:external-third-party"
    )

    production_safe_platforms = third_party_surface["platform_support"]["production_safe_host_platforms"]
    assert "windows" in production_safe_platforms
    assert "linux" in production_safe_platforms


# ---------------------------------------------------------------------------
# C3 Phase 1 — WSL2 detection and Linux container backend propagation
# ---------------------------------------------------------------------------


class TestDetectWsl2:
    """Tests for _detect_wsl2() covering all four detection paths."""

    def test_linux_host_with_microsoft_proc_version_is_wsl2(self, monkeypatch, tmp_path):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        # Simulate /proc/version containing Microsoft kernel string
        fake_proc = tmp_path / "version"
        fake_proc.write_text("Linux version 5.15.0-microsoft-standard-WSL2 (gcc) #1 SMP")
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")
        monkeypatch.setattr(sandbox_runner, "Path", lambda p: fake_proc if "/proc/version" in str(p) else type(sandbox_runner.Path)(p))

        # Use a simpler approach: patch Path reads directly
        import builtins
        original_open = builtins.open

        def fake_path_read(path_str, encoding="utf-8", errors="replace"):
            if "/proc/version" in str(path_str):
                return "Linux version 5.15.0-microsoft-standard-WSL2"
            raise FileNotFoundError(str(path_str))

        # Patch at the sandbox_runner module's Path usage
        class FakePath:
            def __init__(self, p):
                self._p = str(p)
            def read_text(self, encoding="utf-8", errors="replace"):
                if "/proc/version" in self._p:
                    return "Linux version 5.15.0-microsoft-standard-WSL2"
                raise FileNotFoundError(self._p)

        monkeypatch.setattr(sandbox_runner, "Path", FakePath)
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/usr/bin/docker")

        result = _detect_wsl2("docker")

        assert result["is_inside_wsl2"] is True
        assert result["docker_wsl2_backend"] is False
        assert result["wsl2_kernel_available"] is True
        assert result["host_platform"] == "linux"
        assert result["detection_method"] == "proc_version"
        assert result["detection_error"] is None

    def test_linux_host_without_microsoft_kernel_not_wsl2(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        class FakePath:
            def __init__(self, p):
                self._p = str(p)
            def read_text(self, encoding="utf-8", errors="replace"):
                if "/proc/version" in self._p:
                    return "Linux version 6.1.0-generic (Ubuntu) #1 SMP"
                raise FileNotFoundError(self._p)

        monkeypatch.setattr(sandbox_runner, "Path", FakePath)
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/usr/bin/docker")

        result = _detect_wsl2("docker")

        assert result["is_inside_wsl2"] is False
        assert result["docker_wsl2_backend"] is False
        assert result["wsl2_kernel_available"] is False
        assert result["detection_method"] == "proc_version"

    def test_linux_host_proc_version_oserror_not_wsl2(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        class FakePath:
            def __init__(self, p):
                self._p = str(p)
            def read_text(self, encoding="utf-8", errors="replace"):
                raise OSError("no such file")

        monkeypatch.setattr(sandbox_runner, "Path", FakePath)
        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Linux")
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/usr/bin/docker")

        result = _detect_wsl2("docker")

        assert result["is_inside_wsl2"] is False
        assert result["wsl2_kernel_available"] is False
        assert result["detection_method"] == "proc_version_unavailable"
        assert result["detection_error"] is not None

    def test_windows_with_linux_container_backend_is_docker_wsl2(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "C:\\docker\\docker.exe")

        docker_info_output = '{"OSType":"linux","OperatingSystem":"Docker Desktop"}'
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *a, **kw: type("R", (), {"returncode": 0, "stdout": docker_info_output, "stderr": ""})(),
        )

        result = _detect_wsl2("docker")

        assert result["is_inside_wsl2"] is False
        assert result["docker_wsl2_backend"] is True
        assert result["wsl2_kernel_available"] is True
        assert result["host_platform"] == "windows"
        assert result["detection_error"] is None

    def test_windows_without_linux_container_backend_not_wsl2(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Windows")
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "C:\\docker\\docker.exe")

        docker_info_output = '{"OSType":"windows","OperatingSystem":"Windows Server"}'
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *a, **kw: type("R", (), {"returncode": 0, "stdout": docker_info_output, "stderr": ""})(),
        )

        result = _detect_wsl2("docker")

        assert result["is_inside_wsl2"] is False
        assert result["docker_wsl2_backend"] is False
        assert result["wsl2_kernel_available"] is False

    def test_macos_with_linux_container_backend_is_docker_macos(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Darwin")
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/usr/local/bin/docker")

        docker_info_output = '{"OSType":"linux","OperatingSystem":"Docker Desktop"}'
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *a, **kw: type("R", (), {"returncode": 0, "stdout": docker_info_output, "stderr": ""})(),
        )

        result = _detect_wsl2("docker")

        assert result["is_inside_wsl2"] is False
        assert result["docker_wsl2_backend"] is False
        assert result["docker_macos_backend"] is True
        assert result["wsl2_kernel_available"] is True
        assert result["host_platform"] == "darwin"
        assert result["detection_error"] is None

    def test_macos_without_linux_container_backend_not_detected(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "Darwin")
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/usr/local/bin/docker")

        docker_info_output = '{"OSType":"linux","OperatingSystem":"Boot2Docker"}'
        monkeypatch.setattr(
            sandbox_runner.subprocess,
            "run",
            lambda *a, **kw: type("R", (), {"returncode": 0, "stdout": docker_info_output, "stderr": ""})(),
        )

        # OSType=linux is still linux backend — should be True
        result = _detect_wsl2("docker")
        assert result["docker_macos_backend"] is True
        assert result["wsl2_kernel_available"] is True

    def test_result_has_required_keys(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _detect_wsl2

        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: "darwin")
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: None)

        result = _detect_wsl2("docker")

        assert set(result.keys()) >= {
            "is_inside_wsl2",
            "docker_wsl2_backend",
            "docker_macos_backend",
            "wsl2_kernel_available",
            "host_platform",
            "detection_method",
            "detection_error",
            "operator_note",
        }


class TestInspectContainerKernelControlsLinuxBackend:
    """
    Tests for the updated inspect_container_kernel_controls() behaviour when
    linux_container_backend=True is passed (the WSL2/Hyper-V path).
    """

    def _call(self, monkeypatch, *, host="windows", linux_container_backend: bool, requested: dict):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import inspect_container_kernel_controls

        monkeypatch.setattr(sandbox_runner.platform, "system", lambda: host.capitalize())
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/path/to/docker")
        return inspect_container_kernel_controls(
            container_runtime="docker",
            requested_controls=requested,
            linux_container_backend=linux_container_backend,
        )

    def test_basic_controls_supported_when_linux_backend_true(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="windows",
            linux_container_backend=True,
            requested={"no_new_privileges": True, "drop_all_capabilities": True, "pids_limit": True},
        )
        supported = result["supported_controls"]
        assert "no_new_privileges" in supported
        assert "drop_all_capabilities" in supported
        assert "pids_limit" in supported

    def test_basic_controls_active_when_linux_backend_true(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="windows",
            linux_container_backend=True,
            requested={"no_new_privileges": True, "drop_all_capabilities": True, "pids_limit": True},
        )
        active = result["active_controls"]
        assert "no_new_privileges" in active
        assert "drop_all_capabilities" in active
        assert "pids_limit" in active

    def test_basic_controls_not_supported_when_linux_backend_false(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="windows",
            linux_container_backend=False,
            requested={"no_new_privileges": True, "drop_all_capabilities": True, "pids_limit": True},
        )
        supported = result["supported_controls"]
        assert "no_new_privileges" not in supported
        assert "drop_all_capabilities" not in supported
        assert "pids_limit" not in supported

    def test_seccomp_not_supported_on_windows_even_with_linux_backend(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="windows",
            linux_container_backend=True,
            requested={"seccomp_profile": True},
        )
        assert "seccomp_profile" not in result["supported_controls"]

    def test_apparmor_not_supported_on_windows_even_with_linux_backend(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="windows",
            linux_container_backend=True,
            requested={"apparmor_profile": True},
        )
        assert "apparmor_profile" not in result["supported_controls"]

    def test_selinux_not_supported_on_windows_even_with_linux_backend(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="windows",
            linux_container_backend=True,
            requested={"selinux_label": True},
        )
        assert "selinux_label" not in result["supported_controls"]

    def test_network_and_rootfs_supported_regardless_of_linux_backend(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="windows",
            linux_container_backend=False,
            requested={"disable_network": True, "read_only_rootfs": True},
        )
        assert "disable_network" in result["supported_controls"]
        assert "read_only_rootfs" in result["supported_controls"]

    def test_native_linux_host_unaffected_by_default_parameter(self, monkeypatch):
        result = self._call(
            monkeypatch,
            host="linux",
            linux_container_backend=False,
            requested={"no_new_privileges": True, "drop_all_capabilities": True, "pids_limit": True},
        )
        # Native Linux already returns True without linux_container_backend flag
        assert "no_new_privileges" in result["supported_controls"]
        assert "drop_all_capabilities" in result["supported_controls"]
        assert "pids_limit" in result["supported_controls"]


class TestPlatformMatrixHardeningControlsWithLinuxBackend:
    """
    Tests for _platform_matrix_entry() hardening controls split and degraded mode
    messages when linux_container_backend_available=True on Windows.
    """

    def _entry(self, monkeypatch, *, platform_name: str, linux_backend: bool):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _platform_matrix_entry

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/path/to/docker")
        return _platform_matrix_entry(
            platform_name=platform_name,
            container_runtime="docker",
            runtime_available=True,
            strong_launcher="aindy-sandbox-vm",
            strong_runtime_available=False,
            linux_container_backend_available=linux_backend,
        )

    def test_windows_linux_backend_includes_basic_controls(self, monkeypatch):
        entry = self._entry(monkeypatch, platform_name="windows", linux_backend=True)
        oci_controls = entry["available_hardening_controls"]["containerized_oci"]
        assert "no_new_privileges" in oci_controls
        assert "drop_all_capabilities" in oci_controls
        assert "pids_limit" in oci_controls

    def test_windows_linux_backend_excludes_profile_controls(self, monkeypatch):
        entry = self._entry(monkeypatch, platform_name="windows", linux_backend=True)
        oci_controls = entry["available_hardening_controls"]["containerized_oci"]
        assert "seccomp_profile" not in oci_controls
        assert "apparmor_profile" not in oci_controls
        assert "selinux_label" not in oci_controls

    def test_windows_no_linux_backend_excludes_all_kernel_controls(self, monkeypatch):
        entry = self._entry(monkeypatch, platform_name="windows", linux_backend=False)
        oci_controls = entry["available_hardening_controls"]["containerized_oci"]
        for ctrl in ["no_new_privileges", "drop_all_capabilities", "pids_limit",
                     "seccomp_profile", "apparmor_profile", "selinux_label"]:
            assert ctrl not in oci_controls

    def test_windows_linux_backend_degraded_mode_mentions_seccomp_not_unavailable(self, monkeypatch):
        entry = self._entry(monkeypatch, platform_name="windows", linux_backend=True)
        degraded = " ".join(entry["degraded_modes"])
        # Profile controls should be called out as requiring native Linux
        assert "seccomp" in degraded.lower() or "apparmor" in degraded.lower()
        # The word "cannot report" must NOT appear — basic controls ARE available
        assert "cannot report Linux-only kernel controls" not in degraded

    def test_windows_no_linux_backend_degraded_mode_mentions_no_new_privileges(self, monkeypatch):
        entry = self._entry(monkeypatch, platform_name="windows", linux_backend=False)
        degraded = " ".join(entry["degraded_modes"])
        assert "no_new_privileges" in degraded

    def test_linux_native_includes_all_controls(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import _platform_matrix_entry

        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda _: "/usr/bin/docker")
        entry = _platform_matrix_entry(
            platform_name="linux",
            container_runtime="docker",
            runtime_available=True,
            strong_launcher="aindy-sandbox-vm",
            strong_runtime_available=True,
            linux_container_backend_available=True,
        )
        oci_controls = entry["available_hardening_controls"]["containerized_oci"]
        for ctrl in ["no_new_privileges", "drop_all_capabilities", "pids_limit",
                     "seccomp_profile", "apparmor_profile", "selinux_label"]:
            assert ctrl in oci_controls


class TestSandboxPlatformCapabilityMatrixWsl2Field:
    """sandbox_platform_capability_matrix() exposes current_wsl2_detection."""

    def test_matrix_includes_wsl2_detection_key(self, monkeypatch):
        import AINDY.platform_layer.sandbox_runner as sandbox_runner
        from AINDY.platform_layer.sandbox_runner import sandbox_platform_capability_matrix

        monkeypatch.setattr(
            sandbox_runner,
            "_detect_linux_container_backend",
            lambda _runtime: {
                "runtime": "docker",
                "runtime_available": True,
                "linux_container_backend": False,
                "os_type": None,
                "detection_method": "docker_info_json",
                "detection_error": None,
                "operator_note": "test",
            },
        )
        monkeypatch.setattr(
            sandbox_runner,
            "_detect_wsl2",
            lambda _runtime: {
                "is_inside_wsl2": False,
                "docker_wsl2_backend": False,
                "wsl2_kernel_available": False,
                "host_platform": "darwin",
                "detection_method": "platform_check_only",
                "detection_error": None,
                "operator_note": "WSL2 not detected",
            },
        )
        monkeypatch.setattr(sandbox_runner.shutil, "which", lambda name: None if name == "aindy-sandbox-vm" else "/usr/bin/docker")

        matrix = sandbox_platform_capability_matrix()

        assert "current_wsl2_detection" in matrix
        assert "wsl2_kernel_available" in matrix["current_wsl2_detection"]
