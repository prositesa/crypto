# Standalone IMAGE tests follow the existing deploy namespace convention.
# ruff: noqa: INP001
"""B10 role/custody declarations and poisoned-name refusal, no image acceptance.

All inputs are synthetic. These tests cannot prove native UID permissions,
read-only mounts, cross-container peers, signed-export production or CLI pins.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_release as release_owner
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from scripts import container_checks as checks
from tests.unit.deploy import test_brain_helper_barrier as marker_observer

if TYPE_CHECKING:
    import selectors

ROOT = Path(__file__).resolve().parents[3]
FORBIDDEN_NAMES = (
    "TRADER_VAULT_KEY",
    "TRADER_VAULT_KEY_NEXT",
    "TRADER_VAULT_KEY_UNKNOWN",
    "AUTHORIZED_KEY",
    "NOVEL_API_KEY",
    "NOVEL_AUTH_TOKEN",
    "NOVEL_OAUTH_TOKEN",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "COPILOT_GITHUB_TOKEN",
    "DBUS_SESSION_BUS_ADDRESS",
    "ANTHROPIC_BASE_URL",
    "OPENAI_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "NODE_OPTIONS",
    "LD_PRELOAD",
    "LD_LIBRARY_PATH",
    "PYTHONPATH",
    "SSH_AUTH_SOCK",
    "DISPLAY",
    "XDG_RUNTIME_DIR",
)


@pytest.mark.parametrize("name", FORBIDDEN_NAMES)
def test_brain_refuses_exported_forbidden_name_even_with_empty_value(name: str) -> None:
    with pytest.raises(image.ImageError, match="environment"):
        image.brain_environment({"PATH": "/usr/bin:/bin", name: ""})


@pytest.mark.parametrize("name", FORBIDDEN_NAMES)
def test_pid1_builtin_gate_refuses_before_copy_or_external_command(name: str) -> None:
    text = (ROOT / "deploy/router/entrypoint.sh").read_text(encoding="utf-8")
    boundary = "\n    unset brain_export brain_name brain_old_ifs\nfi\n"
    assert text.count(boundary) == 1
    prefix = text[: text.index(boundary) + len(boundary)]
    result = subprocess.run(
        # This witness starts at the shell-builtin gate. Ingesting LD_PRELOAD
        # in the dynamic loader before dash starts is a separate trust boundary.
        ("/bin/dash", "-c", f"{name}=synthetic-only\nexport {name}\n" + prefix + "\nexit 0\n"),
        env={"ROLE": "brain"},
        capture_output=True,
        check=False,
    )
    assert result.returncode == 78
    assert result.stdout == result.stderr == b""


def test_public_deploy_key_allowed_but_no_environment_inheritance() -> None:
    image.brain_environment({"ROLE": "brain", "DEPLOY_KEY": "public-synthetic", "LANG": "C.UTF-8"})
    spec = kernel.ServiceSpec("attestd", ("/trusted/python",), Path("/"), (1110,))
    assert set(spec.environment()) == {"PATH", "LANG", "TZ", "PYTHONUTF8", "HOME"}
    assert spec.environment()["HOME"] == "/home/attestd"


def test_fixed_uid_split_keeps_removed_provider_hole_and_no_ai_service() -> None:
    assert kernel.PROVIDER_UIDS == {
        "claude_cli": 1101,
        "agy_cli": 1102,
        "codex_cli": 1103,
        "grok_cli": 1104,
        "copilot_cli": 1105,
        "kimi_cli": 1106,
        "vibe_cli": 1107,
        "ollama": 1109,
    }
    for provider, uid in kernel.PROVIDER_UIDS.items():
        service = kernel.ServiceSpec("runner@" + provider, ("/trusted/python",), Path("/"), (1110,))
        argv = service.command()
        assert f"--reuid={uid + 30}" in argv
        assert f"--regid={uid + 30}" in argv
        assert "--groups=1110" in argv
        assert "--no-new-privs" in argv
        assert "--bounding-set=-all" in argv
        assert "--inh-caps=-all" in argv
        assert "--ambient-caps=-all" in argv
        assert "--core=0" in argv
        assert "--nproc=512" in argv
        assert service.environment()["HOME"] == "/home/brn/" + provider.removesuffix("_cli")
    with pytest.raises(kernel.SupervisorError, match="declaration"):
        kernel.ServiceSpec("ai-claude", ("/untrusted/program",), Path("/"))


@pytest.mark.parametrize("groups", [(), (0,), (1110, 1004), (1110, 1110)])
def test_runner_cannot_acquire_core_or_privileged_groups(groups: tuple[int, ...]) -> None:
    with pytest.raises(kernel.SupervisorError, match="groups"):
        kernel.ServiceSpec("runner@codex_cli", ("/trusted/python",), Path("/"), groups)


def test_brain_service_table_uses_only_trusted_entries_and_real_uid_domains() -> None:
    trusted = image.BrainRelease(Path("/opt/brain-sb/1.2.3"), "1.2.3", 4, "a" * 64, "b" * 64)
    program = image.ActiveRelease(Path("/data/releases/9.8.7"), 1700000000 * image.NS)
    table = image.brain_services(cast("image.Kernel", kernel), program, trusted, ("codex_cli",))
    assert tuple(spec.name for spec in table.specs) == (
        "sshd",
        "brain-helper",
        "attestd",
        "runner@codex_cli",
    )
    ssh, helper, attestd, runner = table.specs
    assert ssh.argv == ("/usr/sbin/sshd", "-D", "-e", "-o", "AllowUsers=deploy")
    assert helper.argv == (
        "/usr/local/bin/python3",
        "-I",
        "-B",
        str(image.SPAWN_HELPER),
        "--serve",
        "--trusted-release",
        str(trusted.path),
        "--ready-fd",
        "4",
    )
    assert helper.command()[:4] == ("/usr/bin/prlimit", "--core=0", "--nproc=128", "--")
    assert attestd.argv[0] == "/opt/brain-sb/1.2.3/venv/bin/python"
    assert "trader_safebox.attestd" in attestd.argv
    assert attestd.argv[-2:] == ("--listen-fd", "3")
    assert "--reuid=1120" in attestd.command()
    assert "--reuid=1133" in runner.command()
    assert runner.argv[0] == "/data/releases/9.8.7/venv/bin/python"
    assert table.watchdog_poll_s is None
    assert table.built_utc_ns == program.built_utc_ns


@pytest.mark.parametrize("providers", [("unknown",), ("codex_cli", "codex_cli"), ("dsh_cli",)])
def test_unknown_or_duplicate_provider_selection_is_closed(
    providers: tuple[str, ...],
) -> None:
    trusted = image.BrainRelease(Path("/opt/brain-sb/1"), "1", 1, "a" * 64, "b" * 64)
    with pytest.raises(image.ImageError, match="provider"):
        image.brain_services(
            cast("image.Kernel", kernel),
            image.ActiveRelease(Path("/release"), 0),
            trusted,
            providers,
        )


@pytest.mark.parametrize("flags", ["rw,relatime", "rw", "rwx", "rofoo"])
def test_writable_or_ambiguous_mount_is_not_read_only(flags: str) -> None:
    row = f"1 2 0:3 / /run/trader-sbrel {flags} - ext4 /dev/synthetic ro\n"
    assert not image.read_only_mount(image.SBREL, row)


def test_exact_mount_required_and_duplicate_mounts_refused() -> None:
    row = "1 2 0:3 / /run/trader-sbrel ro,relatime - ext4 /dev/synthetic rw\n"
    assert image.read_only_mount(image.SBREL, row)
    assert not image.read_only_mount(image.SBREL, row.replace("/run/trader-sbrel", "/run"))
    assert not image.read_only_mount(image.SBREL, row + row)
    assert not image.read_only_mount(image.SBREL, "malformed")


def test_receipt_never_substitutes_for_actual_signed_export_installer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def absent(_path: Path, _name: str) -> None:
        raise FileNotFoundError("missing signed export installer")

    monkeypatch.setattr(image, "_image_module", absent)
    with pytest.raises(FileNotFoundError, match="missing signed export installer"):
        image.verified_brain_release()


@pytest.mark.parametrize("name", ["sshd", "core", "portal", "brain-helper", "runner@codex_cli"])
def test_extra_descriptor_cannot_be_granted_to_any_other_service(name: str) -> None:
    groups = (1110,) if name.startswith("runner@") else ()
    with pytest.raises(kernel.SupervisorError, match="listener"):
        kernel.ServiceSpec(name, ("/trusted/python",), Path("/"), groups, listener_fd=3)


@pytest.mark.parametrize("descriptor", [-1, 0, 1, 2, True])
def test_attestd_inherited_descriptor_must_be_explicit_native_fd(descriptor: int) -> None:
    with pytest.raises(kernel.SupervisorError, match="listener"):
        kernel.ServiceSpec(
            "attestd", ("/trusted/python",), Path("/"), (1110,), listener_fd=descriptor
        )


def _accept_listener_installation_data(instance: kernel.Supervisor, source: object) -> kernel.Child:
    """Existing DATA owner, with real helper/observer fork and Kernel acceptance."""
    from tests.unit.deploy.test_brain_version_cold_start import (  # noqa: PLC0415 -- Narrow named-test DATA producer.
        DataOwner,
        _complete,
        _ready,
    )

    assert type(source) is DataOwner
    child = _ready(instance)
    instance._installation_tick(instance.clock.mono_ns())
    _complete(instance, source)
    instance._require_installation("attestd", instance.clock.mono_ns())
    return child


@pytest.fixture
def marker_diagnostic_output(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def report_marker(row: dict[str, object]) -> None:
        with capsys.disabled():
            sys.stdout.write("IMAGE67_MARKER_DIAG " + json.dumps(row, sort_keys=True) + "\n")
            sys.stdout.flush()

    monkeypatch.setattr(marker_observer, "_MARKER_DIAG_SINK", report_marker)


@pytest.mark.usefixtures("marker_diagnostic_output")
def test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import contextmanager  # noqa: PLC0415 -- Reuse the sealed native-files fixture locally.
    from inspect import unwrap  # noqa: PLC0415 -- Standard wrapper unwrapping, no fixture mock.

    from tests.unit.deploy.test_brain_helper_barrier import (  # noqa: PLC0415 -- Existing native pipe oracle, unchanged there.
        _fixture_line,
    )
    from tests.unit.deploy.test_brain_version_cold_start import (  # noqa: PLC0415 -- Existing explicit DATA owner and real Kernel producer.
        DataOwner,
        native_owner,
    )

    unit_profile = SimpleNamespace(uid=os.geteuid(), gid=os.getegid())
    real_spawn = kernel._fork_exec
    observed: list[tuple[tuple[str, ...], Path, object, int | None]] = []

    def spawn(argv: tuple[str, ...], cwd: Path, env: object, incoming: int | None) -> kernel.Child:
        observed.append((argv, cwd, env, incoming))
        # Only the consumer command is DATA. Fork/exec/FD3 transfer and child
        # lifetime are real; no dummy PID or readiness predicate is supplied.
        import sys  # noqa: PLC0415 -- Local synthetic child interpreter only.

        program = (
            "import os,socket; s=socket.socket(fileno=os.dup(3)); "
            "print(s.family==socket.AF_UNIX and s.type==socket.SOCK_STREAM "
            "and s.getsockopt(socket.SOL_SOCKET,socket.SO_ACCEPTCONN)==1,flush=True)"
        )
        return real_spawn(
            (sys.executable, "-I", "-c", program),
            cwd,
            kernel.ServiceSpec("sshd", (sys.executable,), cwd).environment(),
            incoming,
        )

    def forbidden_key(*, uid: int) -> int:
        del uid
        raise AssertionError("attestd must never consume a vault pipe")

    # Invoke the actual non-autouse fixture generator with real native files;
    # its real Kernel observes/accepts DATA metadata and solely reaps owned children.
    # This remains ordinary-UID DATA, not native Root/UID1120/P0 acceptance.
    with contextmanager(unwrap(native_owner))(monkeypatch) as resource:
        instance, source = cast("tuple[kernel.Supervisor, DataOwner]", resource)
        name = instance.run_dir.path.parent
        child = _accept_listener_installation_data(instance, source)
        assert child.pid_fd is not None
        assert child.ready_fd is None
        assert instance._helper_allows("attestd", 0)

        def native_endpoint() -> tuple[int, tuple[int, ...]]:
            # Capture native unit UID before the existing launch-privilege
            # shim. Neither stat/fstat nor the helper admission is faked.
            import stat  # noqa: PLC0415 -- Local actual socket custody oracle.

            endpoint = Path(name) / "helper.sock"
            info = endpoint.lstat()
            assert (info.st_uid, info.st_gid) == (unit_profile.uid, unit_profile.gid)
            assert stat.S_ISSOCK(info.st_mode)
            assert stat.S_IMODE(info.st_mode) == 0o660
            descriptor = os.open(endpoint, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
            stamp = kernel._helper_file_identity(info)
            assert kernel._helper_file_identity(os.fstat(descriptor)) == stamp
            return descriptor, stamp

        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(Path(name) / "attestd.sock"))
            listener.listen(1)
            runtime = instance.services["attestd"]
            runtime.spec = kernel.ServiceSpec(
                "attestd",
                ("/trusted/python",),
                Path("/"),
                (1110,),
                listener_fd=listener.fileno(),
            )
            with monkeypatch.context() as launch:
                launch.setattr(instance.keys, "pipe", forbidden_key)
                launch.setattr(kernel, "_fork_exec", spawn)
                launch.setattr(kernel, "_helper_endpoint", native_endpoint)
                launch.setattr(os, "geteuid", lambda: 0)  # Launch plumbing DATA only.
                instance.start(runtime, 0)
                assert len(observed) == 1
                assert observed[0][3] == listener.fileno()
                assert listener.fileno() >= 0
                os.fstat(listener.fileno())
                assert runtime.child is not None
                selector: selectors.DefaultSelector = instance.selector
                assert selector.get_key(runtime.child.log_fd).data is runtime
                assert _fixture_line(runtime.child.log_fd) == b"True\n"


def test_unmeasured_brain_checks_remain_unqualified_and_cannot_alias_old_c1() -> None:
    assert len(checks.brain_cases({})) == 10
    assert all(case.outcome is checks.Outcome.UNQUALIFIED for case in checks.brain_cases({}))
    with pytest.raises(checks.ControlError, match="BRAIN_CASE_SCOPE"):
        checks.brain_cases({"C1": {"complete": True}})
    observed = dict.fromkeys(checks.BRAIN_CASE_FIELDS["C12"], True)
    assert (
        checks.brain_cases({"C12": {"complete": False, **observed}})[4].outcome
        is checks.Outcome.UNQUALIFIED
    )
    assert (
        checks.brain_cases({"C12": {"complete": True, **observed, "parent_death_no_cli": False}})[
            4
        ].outcome
        is checks.Outcome.FAIL
    )


def test_kernel_source_identity_pin_tracks_final_image_bytes() -> None:
    assert (
        hashlib.sha256((ROOT / "deploy/router/supervisor.py").read_bytes()).hexdigest()
        == image.KERNEL_SHA
    )


class InfoDocker:
    def __init__(self, architecture: object) -> None:
        self.architecture = architecture
        self.calls: list[tuple[str, ...]] = []

    def call(self, words: tuple[str, ...]) -> bytes:
        self.calls.append(words)
        return json.dumps({"OSType": "linux", "Architecture": self.architecture}).encode()


@pytest.mark.parametrize("architecture", ["x86_64", "amd64", None, [], 1])
def test_local_arm_control_runner_refuses_emulation_before_creating_any_resource(
    architecture: object,
) -> None:
    docker = InfoDocker(architecture)
    with pytest.raises(checks.ControlError, match="NATIVE_ARCHITECTURE_REQUIRED"):
        checks.native_architecture(cast("checks.Docker", docker), "arm64")
    assert docker.calls == [("info", "--format", "{{json .}}")]


def test_native_architecture_alias_is_measured_without_running_an_image() -> None:
    docker = InfoDocker("aarch64")
    checks.native_architecture(cast("checks.Docker", docker), "arm64")
    assert len(docker.calls) == 1


def test_core_gets_brain_group_only_for_valid_existing_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    link = tmp_path / "link"
    monkeypatch.setattr(image, "CORE_BRAIN_LINK", link)
    assert image.core_groups() == (image.CORESOCK_GID,)
    link.mkdir(mode=image.CORE_BRAIN_LINK_MODE)
    monkeypatch.setattr(image, "CORE_UID", os.getuid())
    monkeypatch.setattr(image, "BRAINRUN_GID", os.getgid())
    assert image.core_groups() == (image.CORESOCK_GID, os.getgid())
    link.chmod(0o755)
    with pytest.raises(image.ImageError, match="Core brain link"):
        image.core_groups()


def test_core_refuses_a_symlink_in_place_of_its_shared_brain_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "real").mkdir(mode=image.CORE_BRAIN_LINK_MODE)
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "real", target_is_directory=True)
    monkeypatch.setattr(image, "CORE_BRAIN_LINK", link)
    with pytest.raises(image.ImageError, match="Core brain link"):
        image.core_groups()


@pytest.mark.parametrize("sv", ["offline-fixture-1", "sv-1", "a" * 64, "1" * 64])
def test_brain_release_data_preserves_actual_loader_slot_grammar(sv: str) -> None:
    """Producer grammar DATA only; a constructed record never verifies an export."""
    assert release_owner._VERSION.fullmatch(sv) is not None
    result = image.BrainRelease(Path("/opt/brain-sb") / sv, sv, 1, "a" * 64, "b" * 64)
    assert result.sv == sv


@pytest.mark.parametrize("sv", ["../escape", "nested/slot", "space slot", "1" * 65, ""])
def test_brain_release_data_refuses_slots_the_actual_loader_refuses(sv: str) -> None:
    assert release_owner._VERSION.fullmatch(sv) is None
    with pytest.raises(image.ImageError):
        image.BrainRelease(Path("/opt/brain-sb") / sv, sv, 1, "a" * 64, "b" * 64)
