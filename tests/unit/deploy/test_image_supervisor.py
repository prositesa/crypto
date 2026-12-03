# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Synthetic IMAGE API tests; no actual PID1 environ, TLS execution, services or accounts."""

from __future__ import annotations

import errno
import json
import os
import select
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Literal, cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as native_release
from tests.unit.control import support

from trader.sys.control.authority import VoidReason
from trader.sys.service import admin_reads
from trader_domain import admin_wire

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize("words", [("list",), ("exchange", "ping"), ("market", "status")])
def test_trusted_ctl_wrapper_api_is_keyless_for_every_command(
    tmp_path: Path, words: tuple[str, ...]
) -> None:
    # P6R-08: Core holds no key, so no ctl command is declared with a key descriptor.
    k = cast("image.Kernel", kernel)
    spec = image.wrapper_command(k, "ctl", tmp_path, words)
    assert spec.argv == (str(tmp_path / "venv/bin/python"), "-I", "-m", "trader.admin.ctl", *words)
    assert "--vault-key-fd" not in spec.argv
    assert spec.supplementary_groups == (1004,)
    command = spec.command()
    assert command[0] == "/usr/bin/setpriv"
    assert "--reuid=1001" in command
    assert "--groups=1004" in command
    assert "--no-new-privs" in command
    assert all(not name.startswith("TRADER_VAULT_KEY") for name in spec.environment())


@pytest.mark.parametrize("kind", ["vault", "safebox"])
def test_retired_vault_or_foreign_wrapper_kind_is_refused(kind: str) -> None:
    with pytest.raises(image.ImageError, match="arguments"):
        image.wrapper_command(
            cast("image.Kernel", kernel), cast("Literal['ctl']", kind), Path("/release"), ()
        )


def test_wrapper_rejects_second_key_fd_and_no_native_routes_are_called() -> None:
    with pytest.raises(image.ImageError, match="arguments"):
        image.wrapper_command(
            cast("image.Kernel", kernel), "ctl", Path("/release"), ("--vault-key-fd=9",)
        )


def test_retired_vault_import_and_source_preparation_routes_are_absent() -> None:
    # P6R-08 keyless route (V0: no legacy vault): no trader-vault wrapper, PID1 key read,
    # legacy import or interim source preparation remains in the IMAGE composition.
    assert set(image._WRAPPERS) == {"--wrapper-ctl", "--wrapper-safebox"}
    for retired in (
        "read_pid1_payload",
        "payload_from_initial_environment",
        "_import_legacy",
        "_source_control",
        "_source_inputs",
        "_bind_source",
    ):
        assert not hasattr(image, retired), retired
    assert not hasattr(kernel, "bind_sbox_source")
    assert not hasattr(kernel, "_SourceMigration")


def test_cli_wrapper_is_honestly_held_before_release_exec(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)

    def forbidden() -> None:
        raise AssertionError("held wrapper must not load a release")

    monkeypatch.setattr(image, "load_kernel", forbidden)
    assert image.main(("--wrapper-ctl", "synthetic-untrusted-word")) == 78
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "verified release declaration unavailable; wrapper held\n"
    assert "synthetic-untrusted-word" not in output.err


def test_retired_vault_wrapper_mode_is_refused_before_any_wrapper_or_release(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)

    def refused() -> None:
        raise image.ImageError("IMAGE kernel DATA refusal")

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the retired vault wrapper has no wrapper or release path")

    monkeypatch.setattr(image, "load_kernel", refused)
    monkeypatch.setattr(image, "_wrapper", forbidden)
    monkeypatch.setattr(image, "execute_wrapper", forbidden)
    assert image.main(("--wrapper-vault", "import-legacy", "/mnt/oldvault")) == 78
    assert capsys.readouterr().err == "IMAGE operation refused\n"


def test_nonroot_is_refused_before_files(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert image.main(("--health",)) == 78
    assert capsys.readouterr().err == "IMAGE operation refused\n"


def test_deploy_forcecommand_is_fixed_hold_without_root_or_argv_echo(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "argv", ["/usr/local/sbin/trader-release", "ignored"])
    monkeypatch.setattr(os, "geteuid", lambda: 1003)
    assert image.main(("arbitrary-shell-command",)) == 78
    assert capsys.readouterr().err == "release channel integration required\n"


def test_regular_reader_refuses_symlink_hardlink_mode_and_foreign_owner(tmp_path: Path) -> None:
    path = tmp_path / "synthetic"
    path.write_bytes(b"safe-metadata")
    path.chmod(0o600)
    assert image._regular(path, os.geteuid(), 0o600) == b"safe-metadata"
    with pytest.raises(image.ImageError, match="file refused"):
        image._regular(path, os.geteuid() + 1, 0o600)
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(OSError, match="symbolic links"):
        image._regular(link, os.geteuid())
    os.link(path, tmp_path / "hardlink")
    with pytest.raises(image.ImageError, match="file refused"):
        image._regular(path, os.geteuid(), 0o600)


class Directory:
    def __init__(self, identity: bytes, status: bytes) -> None:
        self.identity, self.status = identity, status
        self.closed = False

    def read(self, name: str, limit: int) -> bytes:
        assert limit == 65536
        return self.identity if name == "supervisor.pid" else self.status

    def close(self) -> None:
        self.closed = True


def test_liveness_requires_fresh_status_real_identity_and_direct_ssh_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)
    directory = Directory(
        b'{"pid":20,"start_ticks":100}',
        b'{"ts_mono_ns":50000000000,"stopping":false,"services":{"sshd":{"pid":21,"state":"RUNNING"}}}',
    )
    fake = SimpleNamespace(
        SafeDirectory=lambda _path, _uid: directory,
        NativeClock=SimpleNamespace(mono_ns=lambda: 60_000_000_000),
    )
    calls = []
    monkeypatch.setattr(image, "_proc", lambda pid: ("S", 1 if pid == 20 else 20, 100))
    monkeypatch.setattr(os, "kill", lambda pid, number: calls.append((pid, number)))
    assert image.liveness(cast("image.Kernel", fake)) == (20, 21)
    assert calls == [(20, 0), (21, 0)]
    assert directory.closed


@pytest.mark.parametrize(
    "fault", ["stale", "future", "bool-pid", "zombie", "wrong-parent", "stopping"]
)
def test_liveness_fails_closed_for_partial_or_stale_process_facts(
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)
    identity = {"pid": 20, "start_ticks": 100}
    status = {
        "ts_mono_ns": 50_000_000_000,
        "stopping": False,
        "services": {"sshd": {"pid": 21, "state": "RUNNING"}},
    }
    if fault == "stale":
        status["ts_mono_ns"] = 0
    elif fault == "future":
        status["ts_mono_ns"] = 70_000_000_000
    elif fault == "bool-pid":
        identity["pid"] = True
    elif fault == "stopping":
        status["stopping"] = True
    directory = Directory(json.dumps(identity).encode(), json.dumps(status).encode())
    fake = SimpleNamespace(
        SafeDirectory=lambda _path, _uid: directory,
        NativeClock=SimpleNamespace(mono_ns=lambda: 60_000_000_000),
    )
    monkeypatch.setattr(
        image,
        "_proc",
        lambda pid: (
            "Z" if fault == "zombie" else "S",
            999 if fault == "wrong-parent" and pid == 21 else 20,
            100,
        ),
    )

    def forbidden_kill(_pid: int, _number: int) -> None:
        raise AssertionError("invalid facts must fail before signal check")

    monkeypatch.setattr(os, "kill", forbidden_kill)
    with pytest.raises(image.ImageError, match="IMAGE"):
        image.liveness(cast("image.Kernel", fake))
    assert directory.closed


def test_tls_subprocess_arguments_are_portal_fixed_env_caps_and_private_umask(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured: dict[str, object] = {}

    def run(argv: tuple[str, ...], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        captured["argv"] = argv
        captured.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, stdout=b"public-fingerprint", stderr=b"")

    monkeypatch.setattr(subprocess, "run", run)
    assert (
        image._portal_command(
            cast("image.Kernel", kernel),
            ("/usr/bin/openssl", "x509"),
            tmp_path,
        )
        == b"public-fingerprint"
    )
    argv = cast("tuple[str, ...]", captured["argv"])
    assert "--reuid=1002" in argv
    assert "--clear-groups" in argv
    assert "--no-new-privs" in argv
    assert captured["umask"] == 0o077
    assert captured["timeout"] == 30
    env = cast("dict[str, str]", captured["env"])
    assert set(env) == {"PATH", "LANG", "TZ", "PYTHONUTF8", "HOME"}
    assert env["HOME"] == "/home/portal"


def test_retired_synchronous_tls_bootstrap_requires_the_native_owner() -> None:
    with pytest.raises(image.ImageError, match="TLS requires its native Root owner"):
        image.ensure_tls(cast("image.Kernel", object()))


@pytest.mark.parametrize("group", ["market", "risk"])
def test_public_native_ctl_routes_never_receive_a_vault_key_descriptor(
    tmp_path: Path, group: str
) -> None:
    spec = image.wrapper_command(cast("image.Kernel", kernel), "ctl", tmp_path, (group, "status"))
    assert spec.argv == (
        str(tmp_path / "venv/bin/python"),
        "-I",
        "-m",
        "trader.admin.ctl",
        group,
        "status",
    )
    assert "--vault-key-fd" not in spec.argv


def test_actual_owned_process_identity_matches_parent_and_self_kernel_views() -> None:
    program = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
from deploy.router import supervisor_image as module
state, parent, ticks = module._proc(os.getpid())
print(json.dumps({"pid": os.getpid(), "parent": parent, "ticks": ticks}), flush=True)
sys.stdin.readline()
"""
    with subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", program, str(Path(image.__file__).resolve().parents[2])],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as child:
        assert child.stdout is not None
        try:
            readable, _, _ = select.select([child.stdout], [], [], 5)
            assert readable, "owned process did not report its identity"
            packet = json.loads(child.stdout.readline())
            _, parent, ticks = image._proc(child.pid)
            assert packet["pid"] == child.pid
            assert packet["parent"] == parent == os.getpid()
            assert type(packet["ticks"]) is int
            assert packet["ticks"] == ticks > 0
        finally:
            child.communicate(input="\n", timeout=5)
        assert child.returncode == 0


@pytest.mark.parametrize("occupied_fd3", [False, True])
def test_keyless_ctl_wrapper_exec_never_passes_a_descriptor_on_fd3(
    tmp_path: Path, occupied_fd3: bool
) -> None:
    # P6R-08: an inheritable fd3 is closed before the keyless ctl exec, and no key is read.
    code = r"""
import errno, os, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
release = Path(sys.argv[2])
(release / 'venv/bin').mkdir(parents=True, mode=0o755)
if sys.argv[3] == 'occupied':
    assert os.open('/dev/null', os.O_RDONLY) == 3
    os.set_inheritable(3, True)
image.require_root = lambda: None
image.RELEASES = release.parent
image.DEPLOY_UID = os.geteuid()
image.CORE_UID = os.geteuid()
k = SimpleNamespace(harden_root=lambda: None, ServiceSpec=kernel.ServiceSpec)
original_exec = os.execve
def native_exec(_path, argv, env):
    assert argv[:3] == ('/usr/bin/setpriv', '--reuid=1001', '--regid=1001')
    assert '--no-new-privs' in argv and '--bounding-set=-all' in argv
    assert '--vault-key-fd' not in argv
    assert argv[-4:] == ('-m', 'trader.admin.ctl', 'exchange', 'ping')
    check = (
        'import errno, os\n'
        'try:\n    os.fstat(3)\n'
        'except OSError as error:\n'
        '    assert error.errno == errno.EBADF\n'
        "    print('NO_KEY_DESCRIPTOR')\n"
    )
    original_exec(sys.executable, (sys.executable, '-I', '-c', check), env)
os.execve = native_exec
image.execute_wrapper(k, 'ctl', release, ('exchange', 'ping'))
"""
    result = subprocess.run(  # guard-ok: same-process exec/FIFO; no fork
        (
            sys.executable,
            "-I",
            "-c",
            code,
            str(Path(image.__file__).resolve().parents[2]),
            str(tmp_path / "release"),
            "occupied" if occupied_fd3 else "free",
        ),
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8")
    assert result.stdout == b"NO_KEY_DESCRIPTOR\n"


@pytest.mark.parametrize("fault", ["state", "heartbeat", "core", "core-logs", "logs", "pid"])
def test_product_data_or_pid_io_refusal_selects_only_maintenance(  # noqa: C901 -- One whole public IMAGE frontier witness.
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """DATA call-order witness through real IMAGE; not native Root/SSH proof."""
    calls: list[str] = []

    class DirectoryData:
        def __init__(self, path: Path, _uid: int) -> None:
            self.path = path
            named = {image.STATE: "state", image.CORE_RUN: "heartbeat", image.LOGS: "logs"}
            name = named.get(path, path.name)
            if name == fault:
                raise OSError("DATA directory refusal")

        def retire_supervisor_pid(self) -> None:
            calls.append("pid-retired")

        def write(self, _name: str, _data: bytes) -> None:
            calls.append("pid-write")
            if fault == "pid":
                raise OSError("DATA pid refusal")

        def close(self) -> None:
            if self.path in {image.STATE / "core", image.STATE / "core-logs"}:
                calls.append("probe-directory-closed")
            else:
                calls.append("directory-closed")

    class SinkData:
        def __init__(self, *_args: object) -> None:
            pass

        @classmethod
        def for_unpersisted_output(cls, *_args: object) -> SinkData:
            calls.append("unpersisted")
            return cls()

        def emit(self, *_args: object, **_kwargs: object) -> None:
            pass

    class SupervisorData:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            calls.append("ordinary")

        @classmethod
        def for_maintenance(cls, spec: kernel.ServiceSpec, **_kwargs: object) -> SupervisorData:
            assert spec.name == "sshd"
            assert spec.argv == ("/usr/sbin/sshd", "-D", "-e")
            calls.append("maintenance")
            return object.__new__(cls)

        def refuse_pid_receipt(self) -> None:
            calls.append("pid-unconfirmed")

        def listen(self, _gid: int) -> None:
            calls.append("listen")

        def serve(self) -> None:
            calls.append("serve")

        def close(self) -> None:
            calls.append("closed")

    key_data = SimpleNamespace(close=lambda: calls.append("keys-closed"))

    def empty_payload_data(payload: bytearray) -> SimpleNamespace:
        assert payload == bytearray()  # P6R-08: the VPS role carries no key material.
        calls.append("empty-keys")
        return key_data

    def forbidden_fd3(_fd: int) -> None:
        raise AssertionError("the keyless VPS role never takes FD3")

    api = SimpleNamespace(
        take_root_key=forbidden_fd3,
        KeyPayload=empty_payload_data,
        SafeDirectory=DirectoryData,
        ServiceSpec=kernel.ServiceSpec,
        Supervisor=SupervisorData,
        LogSink=SinkData,
        NativeClock=object,
    )
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "ensure_tls", lambda _api: "DATA")
    monkeypatch.setattr(image, "_proc", lambda _pid: ("S", 1, 2))
    image.run_services(cast("image.Kernel", api), None, strict_modes_no=False)
    assert "ordinary" not in calls
    assert calls.index("empty-keys") < calls.index("pid-retired")
    assert calls.count("maintenance") == calls.count("serve") == 1
    assert calls.index("pid-retired") < calls.index("pid-write") < calls.index("maintenance")
    assert ("unpersisted" in calls) == (fault == "logs")
    assert ("pid-unconfirmed" in calls) == (fault == "pid")
    assert calls.count("keys-closed") == 1
    assert calls.index("closed") < calls.index("keys-closed") < calls.index("directory-closed")


def test_liveness_never_accepts_a_failed_pid_receipt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explicit negative metadata DATA, no fake healthy process."""

    class DirectoryData:
        def __init__(self, *_args: object) -> None:
            pass

        def read(self, name: str, _limit: int) -> bytes:
            value = (
                {"pid": 1, "start_ticks": 2}
                if name == "supervisor.pid"
                else {
                    "pid_receipt": "UNCONFIRMED",
                    "ts_mono_ns": 1,
                }
            )
            return json.dumps(value).encode()

        def close(self) -> None:
            pass

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(
        image, "_proc", lambda _pid: pytest.fail("no process proof after failed PID receipt")
    )
    with pytest.raises(image.ImageError, match="PID receipt unconfirmed"):
        image.liveness(cast("image.Kernel", SimpleNamespace(SafeDirectory=DirectoryData)))


@pytest.mark.parametrize("fault", ["run", "retire"])
def test_unavailable_root_control_never_uses_a_maintenance_fallback(
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """DATA early-exit control only; no alternative Root directory or authority."""
    closed: list[bool] = []

    class DirectoryData:
        def __init__(self, path: Path, _uid: int) -> None:
            if fault == "run" and path == image.RUN:
                raise OSError("DATA Root control unavailable")

        def close(self) -> None:
            pass

        def retire_supervisor_pid(self) -> None:
            raise OSError("DATA Root retirement unconfirmed")

    class SupervisorData:
        @classmethod
        def for_maintenance(cls, *_args: object, **_kwargs: object) -> None:
            pytest.fail("no maintenance before genuine Root control")

    api = SimpleNamespace(
        KeyPayload=lambda _payload: SimpleNamespace(close=lambda: closed.append(True)),
        SafeDirectory=DirectoryData,
        LogSink=lambda *_args: object(),
        ServiceSpec=kernel.ServiceSpec,
        Supervisor=SupervisorData,
    )
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "ensure_tls", lambda _api: "DATA")
    monkeypatch.setattr(image, "_proc", lambda _pid: ("S", 1, 2))
    with pytest.raises(OSError, match="DATA Root"):
        image.run_services(cast("image.Kernel", api), None, strict_modes_no=False)
    assert closed == [True]


def role_data() -> dict[str, object]:
    """Closed record DATA, never native Root role authority."""
    return {
        "format": "trader.image-role.v1",
        "role": "vps",
        "stage": "LIVE",
        "boot_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        "namespace": "pid:[77]",
        "pid": os.getpid() + 10000,
        "start_ticks": 123,
        "parent_pid": os.getpid() + 20000,
        "parent_start_ticks": 456,
        "generation": "b" * 32,
    }


def role_bytes(record: dict[str, object]) -> bytes:
    return (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("pid", True),
        ("start_ticks", "123"),
        ("parent_pid", 0),
        ("role", "core"),
        ("stage", "APPROVED"),
        ("namespace", "kernel-global"),
        ("generation", "caller-approved"),
        ("boot_id", ""),
    ],
)
def test_role_codec_refuses_malformed_or_caller_approval_data(field: str, value: object) -> None:
    record = role_data()
    record[field] = value
    with pytest.raises(image.ImageError):
        image._role_record(role_bytes(record))


def test_role_codec_is_canonical_and_has_no_native_authority_from_data() -> None:
    record = role_data()
    assert image._role_record(role_bytes(record)) == record
    with pytest.raises(image.ImageError):
        image._role_record(json.dumps(record).encode("ascii"))
    with pytest.raises(image.ImageError):
        image._role_record(role_bytes(record | {"approved": True}))


@pytest.mark.parametrize("damage", ["boot", "namespace", "start", "parent-start", "missing"])
def test_role_native_relation_data_rejects_stale_or_foreign_generations(damage: str) -> None:
    """Relation DATA only; the real Kernel owns native UID/procfs/pidfd observations."""
    record = role_data()
    pid = int(str(record["pid"]))
    parent = int(str(record["parent_pid"]))
    boot = str(record["boot_id"])
    namespace = str(record["namespace"])

    def observed(number: int) -> tuple[str, int, int, int, str]:
        if number == os.getpid():
            return boot, number, 999, parent, namespace
        if number == pid:
            if damage == "missing":
                raise FileNotFoundError("DATA vanished")
            return boot, pid, 123, parent, namespace
        assert number == parent
        return boot, parent, 456, 1, namespace

    api = SimpleNamespace(image_role_identity=observed, ImageRoleNotLiveError=RuntimeError)
    if damage == "boot":
        record["boot_id"] = "cccccccc-cccc-cccc-cccc-cccccccccccc"
    elif damage == "namespace":
        record["namespace"] = "pid:[88]"
    elif damage == "start":
        record["start_ticks"] = 124
    elif damage == "parent-start":
        record["parent_start_ticks"] = 457
    assert not image._role_owner_live(cast("image.Kernel", api), record)


def test_role_uncertain_native_observation_never_becomes_dead_or_approved() -> None:
    def unavailable(_pid: int) -> tuple[str, int, int, int, str]:
        raise PermissionError("public DATA permission refusal")

    api = SimpleNamespace(image_role_identity=unavailable, ImageRoleNotLiveError=RuntimeError)
    with pytest.raises(PermissionError):
        image._role_owner_live(cast("image.Kernel", api), role_data())


def test_ctl_wrapper_stops_at_role_refusal_before_any_core_release_io(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Required Root-control port DATA, not an authenticated native marker."""
    called: list[str] = []
    api = SimpleNamespace()
    monkeypatch.setattr(image, "release_declared", lambda: True)
    monkeypatch.setattr(image, "load_kernel", lambda: api)

    def refused(_api: object, role: str) -> None:
        assert role == "vps"
        called.append("role-refused")
        raise image.ImageError("IMAGE role unavailable")

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("role refusal cannot reach Core release or key consumption")

    monkeypatch.setattr(image, "_require_live_role", refused)
    monkeypatch.setattr(image, "active_release", forbidden)
    monkeypatch.setattr(image, "execute_wrapper", forbidden)
    with pytest.raises(image.ImageError, match="IMAGE role unavailable"):
        image._wrapper("ctl", ("status",))
    assert called == ["role-refused"]


@pytest.mark.parametrize("dispatch_code", [0, 78])
@pytest.mark.parametrize("retirement_fails", [False, True])
def test_main_role_retirement_refuses_without_finally_return_or_suppressing_cleanup(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dispatch_code: int,
    retirement_fails: bool,
) -> None:
    """Control-flow DATA only; no native Root identity or role marker approval."""
    seen: list[str] = []

    class RoleData:
        def close(self) -> None:
            seen.append("retire")
            if retirement_fails:
                raise image.ImageError("PUBLIC_ERROR_SENTINEL")

    def role_data(_role: str) -> RoleData:
        seen.append("role")
        return RoleData()

    def dispatch() -> int:
        seen.append("dispatch")
        return dispatch_code

    api = SimpleNamespace(SupervisorError=RuntimeError, sbox_mount_observation=lambda: None)
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: api)
    monkeypatch.setattr(image, "_role_live", role_data)
    monkeypatch.setattr(image, "_serve_sbox", dispatch)
    assert image.main(("--serve-sbox",)) == (78 if retirement_fails else dispatch_code)
    assert seen == ["role", "dispatch", "retire"]
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == ("IMAGE role retirement unconfirmed\n" if retirement_fails else "")
    assert "PUBLIC_ERROR_SENTINEL" not in output.err


@pytest.mark.parametrize("role", ["workshop", "bench", "sbgk", "workshop2"])
def test_retired_roles_are_refused_before_kernel_io(
    monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    def forbidden() -> object:
        raise AssertionError("retired roles must refuse before kernel observation")

    monkeypatch.setattr(image, "load_kernel", forbidden)
    with pytest.raises(image.ImageError, match="role refused"):
        image._prepare_role(role)


def _release_genuine_live_body(authorized: bool) -> tuple[bytes, str, int]:

    audit, fallback = support.RecordingAudit(), support.RecordingFallback()
    state = support.authority(audit, fallback)
    if authorized:
        package = support.package()
        state.go_live(consent=support.consent(package), package=package, actor="HUMAN")
    before = tuple(audit.rows), tuple(fallback.rows)
    row = admin_reads._authority(state)
    assert row is not None
    assert row[0] == ("live_authorized", authorized)
    assert (tuple(audit.rows), tuple(fallback.rows)) == before
    request_id = "release-" + "a" * 32
    reply = admin_wire.ReadReply(
        v=1, request_id=request_id, verb="live.status", as_of_utc_ns=support.START_NS, rows=(row,)
    )
    frame = admin_wire.encode_reply(reply)
    assert admin_wire.decode_reply(frame) == reply
    return frame[4:], request_id, support.START_NS


@pytest.mark.parametrize("authorized", [False, True])
def test_release_live_decoder_reads_actual_authority_projection_and_original_wire(
    authorized: bool,
) -> None:
    payload, request_id, stamp = _release_genuine_live_body(authorized=authorized)
    assert image._release_live_reply(payload, request_id) == (authorized, stamp)


def test_release_live_projection_reads_current_original_authority_lifetime_after_stop() -> None:

    state = support.authority()
    package = support.package()
    state.go_live(consent=support.consent(package), package=package, actor="HUMAN")
    request_id = "release-" + "a" * 32

    def payload() -> bytes:
        row = admin_reads._authority(state)
        assert row is not None
        return admin_wire.encode_reply(
            admin_wire.ReadReply(
                v=1,
                request_id=request_id,
                verb="live.status",
                as_of_utc_ns=support.START_NS,
                rows=(row,),
            )
        )[4:]

    assert image._release_live_reply(payload(), request_id)[0] is True
    state.void(VoidReason.EMERGENCY_STOP, actor="HUMAN")
    stopped = payload()
    assert image._release_live_reply(stopped, request_id)[0] is False
    assert b'["stop_live_this_process",true]' in stopped
    assert b'["emergency_this_process",true]' in stopped
    state.end_lifetime()
    assert image._release_live_reply(payload(), request_id)[0] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("v", True),
        ("v", 2),
        ("request_id", "foreign-request"),
        ("verb", "risk.status"),
        ("as_of_utc_ns", True),
        ("as_of_utc_ns", -1),
        ("as_of_utc_ns", 2**63),
        ("rows", []),
        ("rows", [[]]),
        (
            "rows",
            [
                [
                    ["live_authorized", 0],
                    ["stop_live_this_process", False],
                    ["emergency_this_process", False],
                ]
            ],
        ),
        (
            "rows",
            [
                [
                    ["live_authorized", None],
                    ["stop_live_this_process", False],
                    ["emergency_this_process", False],
                ]
            ],
        ),
        (
            "rows",
            [
                [
                    ["live_authorized", False],
                    ["live_authorized", False],
                    ["emergency_this_process", False],
                ]
            ],
        ),
        (
            "rows",
            [
                [
                    ["live_authorized", False],
                    ["emergency_this_process", False],
                    ["stop_live_this_process", False],
                ]
            ],
        ),
    ],
)
def test_release_live_wire_fault_refuses_after_healthy_original_projection(
    field: str, value: object
) -> None:
    payload, request_id, stamp = _release_genuine_live_body(authorized=False)
    assert image._release_live_reply(payload, request_id) == (False, stamp)
    document = json.loads(payload)
    document[field] = value
    altered = json.dumps(
        document, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    with pytest.raises(image.ImageError, match="IMAGE LIVE"):
        image._release_live_reply(altered, request_id)
    assert image._release_live_reply(payload, request_id) == (False, stamp)


@pytest.mark.parametrize(
    "fault", ["extra", "missing", "duplicate", "noncanonical", "trailing", "duplicate-row"]
)
def test_release_live_closed_original_wire_rejects_ambiguous_or_extra_fields(fault: str) -> None:
    payload, request_id, stamp = _release_genuine_live_body(authorized=False)
    assert image._release_live_reply(payload, request_id) == (False, stamp)
    document = json.loads(payload)
    if fault == "extra":
        document["authority"] = True
    elif fault == "missing":
        del document["as_of_utc_ns"]
    elif fault == "duplicate-row":
        document["rows"].append(document["rows"][0])
    if fault == "duplicate":
        altered = payload.replace(b'"v":1', b'"v":1,"v":1', 1)
    elif fault == "noncanonical":
        altered = json.dumps(document, sort_keys=True).encode("utf-8")
    elif fault == "trailing":
        altered = payload + b"\n"
    else:
        altered = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with pytest.raises(image.ImageError):
        image._release_live_reply(altered, request_id)
    assert image._release_live_reply(payload, request_id) == (False, stamp)


def test_release_actual_unavailable_reply_stays_unknown_and_never_becomes_false() -> None:

    request_id = "release-" + "a" * 32
    original = admin_wire.RefusedReply(
        v=1, request_id=request_id, verb="refused", code=admin_wire.RefusalCode.UNAVAILABLE
    )
    frame = admin_wire.encode_reply(original)
    assert admin_wire.decode_reply(frame) == original
    assert image._release_live_reply(frame[4:], request_id) == (None, None)
    healthy, actual_id, stamp = _release_genuine_live_body(authorized=False)
    assert image._release_live_reply(healthy, actual_id) == (False, stamp)


@pytest.mark.parametrize("code", ["FOREIGN", True, None, "unavailable", "UNAVAILABLE\n"])
def test_release_live_foreign_refusal_grammar_is_not_treated_as_original_unknown(
    code: object,
) -> None:

    request_id = "release-" + "a" * 32
    frame = admin_wire.encode_reply(
        admin_wire.RefusedReply(
            v=1, request_id=request_id, verb="refused", code=admin_wire.RefusalCode.UNAVAILABLE
        )
    )
    assert image._release_live_reply(frame[4:], request_id) == (None, None)
    document = json.loads(frame[4:])
    document["code"] = code
    altered = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(image.ImageError, match="refusal"):
        image._release_live_reply(altered, request_id)


def test_release_live_old_timestamp_is_preserved_as_metadata_and_never_relabelled_fresh() -> None:
    payload, request_id, stamp = _release_genuine_live_body(authorized=False)
    assert image._release_live_reply(payload, request_id) == (False, stamp)
    document = json.loads(payload)
    document["as_of_utc_ns"] = 0
    old = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
    # The transport must compare this original stamp with its actual request window.
    # This pure decoder test establishes no native freshness or Root/peer witness.
    assert image._release_live_reply(old, request_id) == (False, 0)
    assert image._release_live_reply(payload, request_id) == (False, stamp)


def test_release_public_root_owned_file_cleanup_only_failure_never_returns_read_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Public coreutils bytes, actual root-owned ancestry: DATA IO mechanics, no native IMAGE facts.
    path = Path("/usr/bin/true")
    healthy = image._release_bytes(path, image.MAX_ENV)
    assert healthy == path.read_bytes()
    identity = path.stat()
    original_close = os.close
    close_error = OSError("injected public-file close failure after actual retirement")
    attempts: list[int] = []
    all_attempts: list[int] = []
    primaries: list[BaseException | None] = []

    def close_once(descriptor: int) -> None:
        all_attempts.append(descriptor)
        info = os.fstat(descriptor)
        original_primary = sys.exception()
        _release_assert_actual_test_close(original_close, descriptor)
        if (info.st_dev, info.st_ino) == (identity.st_dev, identity.st_ino):
            primaries.append(original_primary)
            attempts.append(descriptor)
            raise close_error

    with monkeypatch.context() as patch:
        patch.setattr(os, "close", close_once)
        with pytest.raises(OSError, match="injected public-file close failure") as caught:
            image._release_bytes(path, image.MAX_ENV)
    errors = vars(caught.value).get("release_cleanup_errors")
    assert caught.value is close_error
    assert primaries == [None]
    assert len(attempts) == 1
    assert all_attempts == attempts
    assert errors == (("release file", attempts[0], close_error),)
    assert image._release_bytes(path, image.MAX_ENV) == healthy


def test_release_public_file_retains_actual_validation_primary_when_its_close_also_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = Path("/usr/bin/true")
    healthy = image._release_bytes(path, image.MAX_ENV)
    assert path.stat().st_mode & 0o777 != 0o444
    with pytest.raises(image.ImageError, match="release file refused"):
        image._release_bytes(path, image.MAX_ENV, mode=0o444)
    original_close = os.close
    identity = path.stat()
    close_error = OSError("injected secondary public-file close failure")
    primaries: list[BaseException | None] = []
    attempts: list[int] = []
    all_attempts: list[int] = []

    def close_once(descriptor: int) -> None:
        all_attempts.append(descriptor)
        info = os.fstat(descriptor)
        original_primary = sys.exception()
        _release_assert_actual_test_close(original_close, descriptor)
        if (info.st_dev, info.st_ino) == (identity.st_dev, identity.st_ino):
            primaries.append(original_primary)
            attempts.append(descriptor)
            raise close_error

    with monkeypatch.context() as patch:
        patch.setattr(os, "close", close_once)
        with pytest.raises(image.ImageError, match="release file refused") as caught:
            image._release_bytes(path, image.MAX_ENV, mode=0o444)
    errors = vars(caught.value).get("release_cleanup_errors")
    assert len(primaries) == 1
    assert caught.value is primaries[0]
    assert len(attempts) == 1
    assert all_attempts == attempts
    assert errors == (("release file", attempts[0], close_error),)
    assert image._release_bytes(path, image.MAX_ENV) == healthy


@pytest.mark.parametrize("fault_name", ["python", "bin", "venv"])
def test_release_interpreter_validation_primary_survives_all_independent_real_handle_closes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fault_name: str
) -> None:
    # Genuine ordinary-UID directories/file, not a fake deploy1003 or Root observation.
    assert os.geteuid() != image.DEPLOY_UID
    binary_dir = tmp_path / "venv/bin"
    binary_dir.mkdir(parents=True, mode=0o700)
    executable = binary_dir / "python"
    executable.write_bytes(b"ordinary unit-owned non-native executable DATA")
    executable.chmod(0o500)
    paths = {"python": executable, "bin": binary_dir, "venv": binary_dir.parent}
    identities = {name: (path.stat().st_dev, path.stat().st_ino) for name, path in paths.items()}
    original_close = os.close
    close_error = OSError("injected selected owned-handle close failure")
    attempts: list[tuple[int, int]] = []
    all_attempts: list[int] = []
    descriptors: dict[tuple[int, int], int] = {}
    primaries: list[BaseException | None] = []
    candidate = native_release.Directory(tmp_path, os.geteuid(), os.getegid())
    try:
        with pytest.raises(image.ImageError, match="candidate interpreter refused"):
            image._release_candidate_executable(cast("image.Kernel", kernel), candidate)

        def close_once(descriptor: int) -> None:
            all_attempts.append(descriptor)
            info = os.fstat(descriptor)
            identity = info.st_dev, info.st_ino
            original_primary = sys.exception()
            _release_assert_actual_test_close(original_close, descriptor)
            if identity in identities.values():
                attempts.append(identity)
                descriptors[identity] = descriptor
            if identity == identities[fault_name]:
                primaries.append(original_primary)
                raise close_error

        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close_once)
            with pytest.raises(image.ImageError, match="candidate interpreter refused") as caught:
                image._release_candidate_executable(cast("image.Kernel", kernel), candidate)
        errors = vars(caught.value).get("release_cleanup_errors")
        candidate.check()
        assert len(primaries) == 1
        assert caught.value is primaries[0]
        assert set(attempts) == set(identities.values())
        assert len(attempts) == len(identities)
        assert len(all_attempts) == len(identities)
        assert len(set(all_attempts)) == len(identities)
        stage = "candidate executable" if fault_name == "python" else "interpreter directory"
        assert errors == ((stage, descriptors[identities[fault_name]], close_error),)
        with pytest.raises(image.ImageError, match="candidate interpreter refused"):
            image._release_candidate_executable(cast("image.Kernel", kernel), candidate)
    finally:
        candidate.close()


def _release_assert_actual_test_close(close: Callable[[int], None], descriptor: int) -> None:
    """Real one-attempt retirement before the selected secondary failure, DATA only."""
    close(descriptor)
    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as retired:
        os.fstat(descriptor)
    assert retired.value.errno == errno.EBADF


def test_image_supervisor_pins_its_subject_constants_2() -> None:
    assert image.DEPLOY_UID == 1003


def test_clock_parent_is_fixed_private_read_path_without_group_adoption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)  # Ordinary role DATA, no IMAGE proof.
    monkeypatch.setattr(image, "_CLOCK_RUN", tmp_path / "clock-read")
    monkeypatch.setattr(image, "_CLOCK_OWNER_UID", os.geteuid())
    monkeypatch.setattr(image, "CORE_UID", os.getegid())
    owner = image._prepare_clock_parent(cast("image.Kernel", kernel))
    try:
        info = os.fstat(owner.fd)
        assert (info.st_uid, info.st_gid, info.st_mode & 0o777) == (
            os.geteuid(),
            os.getegid(),
            0o750,
        )
    finally:
        owner.close()
    (tmp_path / "clock-read").chmod(0o700)
    with pytest.raises(image.ImageError, match="directory refused"):
        image._prepare_clock_parent(cast("image.Kernel", kernel))
    assert (tmp_path / "clock-read").stat().st_mode & 0o777 == 0o700


def test_clock_parent_sync_and_actual_close_failures_are_both_visible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_CLOCK_RUN", tmp_path / "clock-read")
    monkeypatch.setattr(image, "_CLOCK_OWNER_UID", os.geteuid())
    monkeypatch.setattr(image, "CORE_UID", os.getegid())
    real_open, real_close, real_sync = os.open, os.close, os.fsync
    opened: list[int] = []
    closed: list[int] = []

    def observed_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        fd = real_open(path, flags, mode, dir_fd=dir_fd)
        opened.append(fd)
        return fd

    def sync_then_fail(fd: int) -> None:
        real_sync(fd)
        raise OSError(errno.EIO, "clock parent fsync")

    def close_then_fail(fd: int) -> None:
        real_close(fd)
        closed.append(fd)
        raise OSError(errno.EIO, "clock parent actual close")

    monkeypatch.setattr(os, "open", observed_open)
    monkeypatch.setattr(os, "fsync", sync_then_fail)
    monkeypatch.setattr(os, "close", close_then_fail)
    with pytest.raises(BaseExceptionGroup) as failure:
        image._prepare_clock_parent(cast("image.Kernel", kernel))
    assert "clock parent fsync" in str(failure.value.exceptions[0])
    assert len(failure.value.exceptions) == 3
    assert sorted(opened) == sorted(closed)
    assert len(closed) == len(set(closed))
    for fd in opened:
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(fd)


def test_clock_provision_retires_only_managed_dead_socket_and_preserves_live_or_foreign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_CLOCK_RUN", tmp_path / "clock-read")
    monkeypatch.setattr(image, "_CLOCK_OWNER_UID", os.geteuid())
    monkeypatch.setattr(image, "CORE_UID", os.getegid())
    k = cast("image.Kernel", kernel)
    parent = image._prepare_clock_parent(k)
    parent.close()
    path = tmp_path / "clock-read" / "clock.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as dead:
        dead.bind(str(path))
        path.chmod(0o660)
    parent = image._prepare_clock_parent(k)
    parent.close()
    assert not path.exists()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as live:
        live.bind(str(path))
        path.chmod(0o660)
        live.listen(1)
        identity = path.stat().st_ino
        with pytest.raises(image.ImageError, match="still live"):
            image._prepare_clock_parent(k)
        assert path.stat().st_ino == identity
    path.chmod(0o600)
    with pytest.raises(image.ImageError, match="existing clock object"):
        image._prepare_clock_parent(k)
    assert path.stat().st_ino == identity
