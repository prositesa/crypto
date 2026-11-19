# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Synthetic IMAGE API tests; no actual PID1 environ, TLS execution, services or accounts."""

from __future__ import annotations

import errno
import json
import os
import platform
import select
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Literal, cast

import pytest
from deploy.router import adv12_keyowner as keyowner
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from deploy.router import trader_release as native_release
from tests.unit.control import support

from trader.sys.control.authority import VoidReason
from trader.sys.service import admin_reads
from trader_domain import admin_wire

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence


def test_initial_environment_projection_exact_l6_current_next() -> None:
    current = b"tvk1." + b"A" * 43 + b"." + b"B" * 6
    next_key = b"tvk1." + b"C" * 43 + b"." + b"D" * 6
    block = bytearray(
        b"UNRELATED=synthetic\0TRADER_VAULT_KEY="
        + current
        + b"\0TRADER_VAULT_KEY_NEXT="
        + next_key
        + b"\0"
    )
    assert image.payload_from_initial_environment(block) == (
        b"current=" + current + b"\nnext=" + next_key + b"\n"
    )
    assert image.payload_from_initial_environment(bytearray()) == b"current=\nnext=\n"


@pytest.mark.parametrize(
    "block",
    [
        b"TRADER_VAULT_KEY=x\0TRADER_VAULT_KEY=y\0",
        b"TRADER_VAULT_KEY=" + b"x" * 56 + b"\0",
        b"TRADER_VAULT_KEY=wrong\nline\0",
        b"TRADER_VAULT_KEY_NEXT=wrong\rline\0",
        b"x" * (1024 * 1024 + 1),
    ],
)
def test_malformed_transport_is_fixed_bounded_and_never_echoes_value(block: bytes) -> None:
    assert (
        image.payload_from_initial_environment(bytearray(block)) == b"current=invalid-key\nnext=\n"
    )


@pytest.mark.parametrize("kind", ["vault", "ctl"])
def test_trusted_wrapper_api_uses_actual_native_leading_fd_option(
    tmp_path: Path,
    kind: str,
) -> None:
    k = cast("image.Kernel", kernel)
    spec = image.wrapper_command(k, cast("Literal['vault', 'ctl']", kind), tmp_path, ("list",))
    assert spec.argv == (
        str(tmp_path / "venv/bin/python"),
        "-I",
        "-m",
        "trader.admin." + kind,
        "--vault-key-fd",
        "3",
        "list",
    )
    assert spec.supplementary_groups == (1004,)
    command = spec.command()
    assert command[0] == "/usr/bin/setpriv"
    assert "--reuid=1001" in command
    assert "--groups=1004" in command
    assert "--no-new-privs" in command
    assert all(not name.startswith("TRADER_VAULT_KEY") for name in spec.environment())


def test_wrapper_rejects_second_key_fd_and_no_native_routes_are_called() -> None:
    with pytest.raises(image.ImageError, match="arguments"):
        image.wrapper_command(
            cast("image.Kernel", kernel), "vault", Path("/release"), ("--vault-key-fd=9",)
        )


@pytest.mark.parametrize("mode", ["--wrapper-vault", "--wrapper-ctl"])
def test_cli_wrapper_is_honestly_held_before_credentials_or_release_exec(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    mode: str,
) -> None:
    monkeypatch.setattr(image, "require_root", lambda: None)

    def forbidden() -> None:
        raise AssertionError("held wrapper must not read credentials or load a release")

    monkeypatch.setattr(image, "read_pid1_payload", forbidden)
    monkeypatch.setattr(image, "load_kernel", forbidden)
    assert image.main((mode, "synthetic-untrusted-word")) == 78
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "verified release declaration unavailable; wrapper held\n"
    assert "synthetic-untrusted-word" not in output.err


def test_nonroot_is_refused_before_pid1_or_files(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with pytest.raises(image.ImageError, match="root"):
        image.read_pid1_payload()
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


def test_tls_configuration_uses_p256_ip_san_atomic_pair_and_fingerprint_only() -> None:
    text = Path(image.__file__).read_text(encoding="utf-8")
    assert '"ec_paramgen_curve:P-256"' in text
    assert '"subjectAltName=IP:172.31.0.2"' in text
    assert '"-fingerprint"' in text
    assert '"-sha256"' in text
    assert "Path(temporary).rename(target)" in text
    assert "result.stderr" not in text
    assert "result.stdout" in text
    assert "HELD_RELEASE_DECLARATION_UNAVAILABLE" in text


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
def test_wrapper_owned_fifo_survives_native_exec_when_fd3_is_free_or_occupied(
    tmp_path: Path, occupied_fd3: bool
) -> None:
    code = r"""
import os, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
release = Path(sys.argv[2])
(release / 'venv/bin').mkdir(parents=True, mode=0o755)
if sys.argv[3] == 'occupied':
    assert os.open('/dev/null', os.O_RDONLY | os.O_CLOEXEC) == 3
image.require_root = lambda: None
image.RELEASES = release.parent
image.DEPLOY_UID = os.geteuid()
image.CORE_UID = os.geteuid()
# This port is DATA only; the old oracle proves native FIFO exec, not Root registration.
order = []
def register_data(_kernel, verb):
    assert verb == 'core-key-borrow'
    order.append('registered-DATA')
    return {'format':'trader.vps.sbox-source.v1','operation_id':None,
            'stage':'UNARMED','generation':None,'accepted':True}
def key_data():
    assert order == ['registered-DATA']
    order.append('key-DATA')
    return bytearray(b'current=innocent-native-fixture\nnext=\n')
image._source_control = register_data
image.read_pid1_payload = key_data
k = SimpleNamespace(
    harden_root=lambda: None, KeyPayload=kernel.KeyPayload, ServiceSpec=kernel.ServiceSpec
)
original_exec = os.execve
def native_exec(_path, argv, env):
    assert order == ['registered-DATA', 'key-DATA']
    assert argv[:3] == ('/usr/bin/setpriv', '--reuid=1001', '--regid=1001')
    assert '--no-new-privs' in argv and '--bounding-set=-all' in argv
    assert '--vault-key-fd' in argv and argv[-4:] == ('--vault-key-fd', '3', 'vault', 'status')
    check = (
        'import os; assert os.read(3, 128) == '
        "b'current=innocent-native-fixture\\nnext=\\n'; "
        "print('NATIVE_FIFO_TRANSFERRED')"
    )
    original_exec(sys.executable, (sys.executable, '-I', '-c', check), env)
os.execve = native_exec
image.execute_wrapper(k, 'vault', release, ('vault', 'status'))
"""
    result = subprocess.run(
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
    assert result.stdout == b"NATIVE_FIFO_TRANSFERRED\n"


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

    def source_unavailable_data() -> bool:
        calls.append("source-unavailable-DATA")
        return False  # Explicit missing private mount; never a native Root approval.

    key_data = SimpleNamespace(close=lambda: calls.append("keys-closed"))
    api = SimpleNamespace(
        take_root_key=lambda _fd: key_data,
        SafeDirectory=DirectoryData,
        ServiceSpec=kernel.ServiceSpec,
        Supervisor=SupervisorData,
        LogSink=SinkData,
        NativeClock=object,
        source_private_mount=source_unavailable_data,
    )
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "ensure_tls", lambda _api: "DATA")
    monkeypatch.setattr(image, "_proc", lambda _pid: ("S", 1, 2))
    image.run_services(cast("image.Kernel", api), None, strict_modes_no=False)
    assert "ordinary" not in calls
    assert calls.index("source-unavailable-DATA") < calls.index("pid-retired")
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
        take_root_key=lambda _fd: SimpleNamespace(close=lambda: closed.append(True)),
        SafeDirectory=DirectoryData,
        LogSink=lambda *_args: object(),
        ServiceSpec=kernel.ServiceSpec,
        Supervisor=SupervisorData,
        source_private_mount=lambda: False,  # DATA prerequisite only; original Root failure stays.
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


def test_legacy_wrapper_stops_at_role_refusal_before_any_core_or_key_io(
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
    monkeypatch.setattr(image, "read_pid1_payload", forbidden)
    monkeypatch.setattr(image, "execute_wrapper", forbidden)
    with pytest.raises(image.ImageError, match="IMAGE role unavailable"):
        image._wrapper("vault", ("status",))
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


def test_sbox_import_wrapper_routes_only_literal_command_without_core_release_or_key_io(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Route DATA only; a stubbed return does not prove Root role or import authority."""
    observed: list[tuple[str, ...]] = []

    def import_data(arguments: Sequence[str]) -> int:
        observed.append(tuple(arguments))
        return 78

    def forbidden_release() -> bool:
        raise AssertionError("Core activation must not be consulted for sbox import")

    monkeypatch.setattr(image, "_import_legacy", import_data)
    monkeypatch.setattr(image, "release_declared", forbidden_release)
    assert image._wrapper("vault", ("import-legacy", "/mnt/oldvault")) == 78
    assert observed == [("import-legacy", "/mnt/oldvault")]


@pytest.mark.parametrize(
    "arguments",
    [
        ("import-legacy",),
        ("import-legacy", "/another/source"),
        ("import-legacy", "/mnt/oldvault", "extra"),
    ],
)
def test_sbox_import_wrapper_refuses_alternate_shapes_before_core_or_import_io(
    monkeypatch: pytest.MonkeyPatch, arguments: tuple[str, ...]
) -> None:
    def forbidden(*_args: object) -> bool:
        raise AssertionError("malformed sbox import must have no effect path")

    monkeypatch.setattr(image, "_import_legacy", forbidden)
    monkeypatch.setattr(image, "release_declared", forbidden)
    with pytest.raises(image.ImageError, match=r"^IMAGE sbox import command refused$"):
        image._wrapper("vault", arguments)


# These are closed DATA codec witnesses, not native Root admission or deployment proof.
def _source_response_data() -> dict[str, object]:
    return {
        "format": "trader.vps.sbox-source.v1",
        "operation_id": "a" * 32,
        "stage": "UNKNOWN_HELD",
        "generation": None,
        "accepted": True,
    }


def test_source_response_unknown_is_metadata_not_prepared_success() -> None:
    value = _source_response_data()
    assert image._source_reply(json.dumps(value).encode()) == value
    value.update(stage="PREPARED", generation=2**64 - 1)
    assert image._source_reply(json.dumps(value).encode()) == value


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("accepted", 1),
        ("accepted", False),
        ("generation", True),
        ("generation", -1),
        ("generation", 2**64),
        ("operation_id", "A" * 32),
        ("operation_id", "a" * 31),
        ("stage", "READY"),
        ("stage", []),
        ("format", "helper.account-operation.ready.v1"),
        ("caller_ready", True),
    ],
)
def test_source_response_closed_data_rejects_wrong_types_and_authority_fields(
    field: str,
    value: object,
) -> None:
    data = _source_response_data()
    data[field] = value
    with pytest.raises(image.ImageError, match="response refused"):
        image._source_reply(json.dumps(data).encode())


@pytest.mark.parametrize("field", ["format", "operation_id", "stage", "generation", "accepted"])
def test_source_response_all_fields_are_required(field: str) -> None:
    data = _source_response_data()
    del data[field]
    with pytest.raises(image.ImageError, match="response refused"):
        image._source_reply(json.dumps(data).encode())


# --- ROLE=workshop: the closed role set, the serve order, idle and health (ROOT_BENCH_LEAF_ACK) ---


def test_workshop_role_is_in_every_closed_role_set_and_nothing_else_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record = role_data()
    for role in ("vps", "brain", "sbox", "workshop"):
        assert image._role_record(role_bytes(record | {"role": role}))["role"] == role
    for role in ("bench", "workshop2", "Workshop", "si", "workshop "):
        with pytest.raises(image.ImageError, match=r"^IMAGE role schema refused$"):
            image._role_record(role_bytes(record | {"role": role}))
    seen: list[int] = []

    def identity(pid: int) -> tuple[str, int, int, int, str]:
        seen.append(pid)
        raise RuntimeError("DATA stop: the native role identity was reached")

    # No mount observer on this kernel: a workshop preparation must not call any (Q-B4/S3.2).
    api = SimpleNamespace(image_role_identity=identity)
    monkeypatch.setattr(image, "load_kernel", lambda: api)
    with pytest.raises(image.ImageError, match=r"^IMAGE role refused$"):
        image._prepare_role("bench")
    assert seen == []
    with pytest.raises(RuntimeError, match="DATA stop"):
        image._prepare_role("workshop")
    assert seen == [os.getpid()]


@pytest.mark.parametrize("words", [("--serve-workshop",), ("--serve-sbox",)])
def test_main_serves_workshop_only_under_its_own_live_role(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], words: tuple[str, ...]
) -> None:
    seen: list[object] = []

    class Lease:
        def close(self) -> None:
            seen.append("retire")

    def lease(role: str) -> Lease:
        seen.append(("role", role))
        return Lease()

    def serving(name: str) -> Callable[[], int]:
        def serve() -> int:
            seen.append(name)
            return 0

        return serve

    api = SimpleNamespace(SupervisorError=RuntimeError, sbox_mount_observation=lambda: None)
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: api)
    monkeypatch.setattr(image, "_role_live", lease)
    monkeypatch.setattr(image, "_serve_workshop", serving("workshop"))
    monkeypatch.setattr(image, "_serve_sbox", serving("sbox"))
    assert image.main(words) == 0
    if words == ("--serve-workshop",):
        assert seen == [("role", "workshop"), "workshop", "retire"]
    else:
        assert seen == [("role", "sbox"), "sbox", "retire"]
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("name", ["TRADER_VAULT_KEY", "TRADER_VAULT_KEY_NEXT"])
@pytest.mark.parametrize("value", ["", "tvk1.PUBLIC_SENTINEL"])
def test_serve_workshop_refuses_a_vault_key_before_any_kernel_or_effect(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str, value: str
) -> None:
    def forbidden(*_args: object) -> object:
        raise AssertionError("no kernel, mount, census or owner with a vault key present")

    for other in ("TRADER_VAULT_KEY", "TRADER_VAULT_KEY_NEXT"):
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv(name, value)
    monkeypatch.setattr(image, "load_kernel", forbidden)
    monkeypatch.setattr(image, "_sbox_program", forbidden)
    monkeypatch.setattr(image, "_bench_identity", forbidden)
    assert image._serve_workshop() == 78
    output = capsys.readouterr()
    assert output.err == "WORKSHOP_VAULT_KEY_REFUSED\n"  # the name's presence, never its value
    assert "PUBLIC_SENTINEL" not in output.out + output.err


@pytest.mark.parametrize(
    "state", ["unmounted", "mount-refused", "census-refused", "held", "exported"]
)
def test_serve_workshop_order_is_mount_census_identity_then_idle(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], state: str
) -> None:
    events: list[str] = []
    for name in ("TRADER_VAULT_KEY", "TRADER_VAULT_KEY_NEXT"):
        monkeypatch.delenv(name, raising=False)

    def mounted() -> bool:
        events.append("mount")
        if state == "mount-refused":
            raise kernel.SupervisorError("census text")
        return state != "unmounted"

    api = SimpleNamespace(
        SupervisorError=kernel.SupervisorError, workshop_mount_observation=mounted
    )
    monkeypatch.setattr(image, "load_kernel", lambda: api)

    def census() -> bytes:
        events.append("census")
        if state == "census-refused":
            raise image.ImageError("IMAGE sbox bootstrap census differs")
        return b"{}"

    def identity(k: object) -> str | None:
        assert k is api
        events.append("identity")
        return "FROZEN_KEY_CHANGED" if state == "held" else None

    def idle() -> int:
        events.append("idle")
        return 0

    monkeypatch.setattr(image, "_sbox_program", census)
    monkeypatch.setattr(image, "_bench_identity", identity)
    monkeypatch.setattr(image, "_workshop_idle", idle)
    if state == "census-refused":
        with pytest.raises(image.ImageError):
            image._serve_workshop()
        assert events == ["mount", "census"]  # no owner effect without the authenticated venv
        return
    code = image._serve_workshop()
    err = capsys.readouterr().err
    if state in {"unmounted", "mount-refused"}:
        assert (code, events, err) == (78, ["mount"], "WORKSHOP_UNRESTORED_MOUNT\n")
    elif state == "held":
        assert (code, err) == (78, "WORKSHOP_BENCH_FROZEN_KEY_CHANGED\n")
        assert events == ["mount", "census", "identity"]  # a HOLD never idles (Q-B4)
    else:
        assert (code, err) == (0, "WORKSHOP_BENCH_EXPORTED\n")  # EXPORTED, never READY
        assert events == ["mount", "census", "identity", "idle"]
    assert "READY" not in err


_RT_SIGTIMEDWAIT = {"x86_64": 128, "aarch64": 137}  # the 64-bit syscall numbers


def test_workshop_idle_returns_0_on_term_without_any_child() -> None:
    """A real TERM to a real idle process: TERM, INT and HUP are blocked, then waited for.

    While a thread sleeps in rt_sigtimedwait the kernel removes the awaited signals from the
    mask /proc reports as SigBlk (measured: SigBlk 0 with wchan do_sigtimedwait), so the wait
    is recognised by its syscall number and the block by the mask the child reads back after
    the wait returned.
    """
    number = _RT_SIGTIMEDWAIT.get(platform.machine())
    if number is None:
        pytest.fail(f"no rt_sigtimedwait number for {platform.machine()}")
    root = Path(__file__).resolve().parents[3]
    code = (
        "import os, signal, sys\n"
        f"sys.path[:0] = [{str(root / 'src')!r}, {str(root)!r}]\n"
        "from deploy.router import supervisor_image as image\n"
        "sys.stdout.write('ready\\n')\n"
        "sys.stdout.flush()\n"
        "result = image._workshop_idle()\n"
        "mask = sorted(int(s) for s in signal.pthread_sigmask(signal.SIG_BLOCK, ()))\n"
        "sys.stdout.write('mask %r\\n' % (mask,))\n"
        "try:\n"
        "    os.waitpid(-1, os.WNOHANG)\n"
        "except ChildProcessError:\n"
        "    sys.stdout.write('no-child\\n')\n"
        "raise SystemExit(result)\n"
    )
    child = subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline() == b"ready\n"
        syscall = Path(f"/proc/{child.pid}/syscall")
        for _attempt in range(1000):
            if syscall.read_text(encoding="utf-8").split()[0] == str(number):
                break
            select.select([], [], [], 0.01)
        else:
            pytest.fail("the idle never waited in rt_sigtimedwait")
        # During the wait the reported mask is the real mask minus the awaited set, so all three
        # being absent here (and present again after the wait) proves all three are awaited.
        status = Path(f"/proc/{child.pid}/status").read_text(encoding="utf-8")
        masks = [line for line in status.splitlines() if line.startswith("SigBlk:")]
        wanted = sum(1 << (int(s) - 1) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP))
        assert int(masks[0].split()[1], 16) & wanted == 0
        child.send_signal(signal.SIGTERM)
        out, err = child.communicate(timeout=10)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()  # never leave a pipe for a later test's garbage collection
    blocked = sorted(int(s) for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM))
    assert child.returncode == 0
    assert out == f"mask {blocked!r}\nno-child\n".encode()
    assert err == b""


def test_health_workshop_refuses_without_a_live_workshop_role(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[object] = []

    def forbidden(*_args: object) -> object:
        raise AssertionError("no mount observation or owner read without the live role")

    api = SimpleNamespace(workshop_mount_observation=forbidden)
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: api)

    def refused(k: object, role: str) -> None:
        seen.append((k, role))
        raise image.ImageError("IMAGE role unavailable")

    monkeypatch.setattr(image, "_require_live_role", refused)
    monkeypatch.setattr(image, "_image_module", forbidden)
    assert image.main(("--health-workshop",)) == 78
    assert seen == [(api, "workshop")]
    assert capsys.readouterr().err == "IMAGE operation refused\n"


def _health_route(monkeypatch: pytest.MonkeyPatch, observed: object, owner: object) -> list[object]:
    seen: list[object] = []

    def mounted() -> bool:
        seen.append("mount")
        if isinstance(observed, Exception):
            raise observed
        return bool(observed)

    def health() -> str:
        seen.append("health")
        if isinstance(owner, Exception):
            raise owner
        return str(owner)

    def route(path: Path, name: str) -> object:
        seen.append(("module", path, name))
        return keyowner

    api = SimpleNamespace(
        SupervisorError=kernel.SupervisorError, workshop_mount_observation=mounted
    )
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "load_kernel", lambda: api)
    monkeypatch.setattr(image, "_require_live_role", lambda _k, role: seen.append(("role", role)))
    monkeypatch.setattr(image, "_image_module", route)
    monkeypatch.setattr(keyowner, "workshop_health", health)
    return seen


def test_health_workshop_reports_the_export_after_the_role_and_the_mounts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = _health_route(monkeypatch, observed=True, owner="ab" * 32)
    assert image.main(("--health-workshop",)) == 0
    assert seen == [
        ("role", "workshop"),
        "mount",
        ("module", image.ADV12_KEYOWNER, "_trader_adv12_keyowner"),
        "health",
    ]
    output = capsys.readouterr()
    assert (output.out, output.err) == ("WORKSHOP_BENCH_EXPORTED\n", "")
    assert "ab" * 32 not in output.out  # exported metadata only, no key in the health line


def _owner_hold(word: str) -> Exception:
    return keyowner.KeyOwnerHold(word)


@pytest.mark.parametrize(
    ("observed", "owner", "line", "reached"),
    [
        (False, None, "WORKSHOP_UNRESTORED_MOUNT\n", ["mount"]),
        (kernel.SupervisorError("census text"), None, "WORKSHOP_UNRESTORED_MOUNT\n", ["mount"]),
        (
            True,
            "FROZEN_KEY_MISSING",
            "WORKSHOP_HEALTH_FROZEN_KEY_MISSING\n",
            ["mount", "module", "health"],
        ),
        (
            True,
            "MISSING_IDENTITY",
            "WORKSHOP_HEALTH_MISSING_IDENTITY\n",
            ["mount", "module", "health"],
        ),
        (
            True,
            OSError(5, "native text"),
            "WORKSHOP_HEALTH_HELD_CUSTODY_REFUSED\n",
            ["mount", "module", "health"],
        ),
    ],
)
def test_health_workshop_answers_one_fixed_word_and_78(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    observed: object,
    owner: object,
    line: str,
    reached: list[str],
) -> None:
    failure = _owner_hold(owner) if isinstance(owner, str) else owner
    seen = _health_route(monkeypatch, observed=observed, owner=failure)
    assert image.main(("--health-workshop",)) == 78
    kinds = [item[0] if isinstance(item, tuple) else item for item in seen[1:]]
    assert kinds == reached
    output = capsys.readouterr()
    assert (output.out, output.err) == ("", line)
    assert "native text" not in output.err


def test_image_supervisor_pins_its_subject_constants() -> None:
    assert Path("/usr/local/lib/trader-vps/adv12_keyowner.py") == image.ADV12_KEYOWNER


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


@pytest.mark.parametrize("name", ["_object", "_release_bytes", "require_root", "core_groups"])
def test_release_image_source_substitution_refuses_before_foreign_parser_or_callback(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    payload, request_id, stamp = _release_genuine_live_body(authorized=False)
    assert image._release_live_reply(payload, request_id) == (False, stamp)
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append(name)
        raise AssertionError("foreign image release callback executed")

    with monkeypatch.context() as patch:
        patch.setattr(image, name, foreign)
        with pytest.raises(image.ImageError, match="declaring source"):
            image._release_live_reply(payload, request_id)
    assert calls == []
    assert image._release_live_reply(payload, request_id) == (False, stamp)


def _release_foreign_image_code(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("foreign IMAGE release declaring code executed")


@pytest.mark.parametrize("name", ["_release_current", "_object"])
def test_release_image_retained_function_code_change_is_refused_before_decode(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    payload, request_id, stamp = _release_genuine_live_body(authorized=False)
    assert image._release_live_reply(payload, request_id) == (False, stamp)
    function = image._release_current if name == "_release_current" else image._object
    with monkeypatch.context() as patch:
        patch.setattr(function, "__code__", _release_foreign_image_code.__code__)
        with pytest.raises(image.ImageError, match="declaring source"):
            image._release_live_reply(payload, request_id)
    assert image._release_live_reply(payload, request_id) == (False, stamp)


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


@pytest.mark.parametrize("name", ["_release_file_identity", "_release_exec_probe"])
@pytest.mark.parametrize("fault", ["namespace", "same_object_code"])
def test_release_image_checks_original_kernel_proof_helpers_before_first_identity_dispatch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, fault: str
) -> None:
    # Actual public mechanics reach the declaration fence; healthy DATA is still deploy-UID refused.
    assert os.geteuid() != image.DEPLOY_UID
    binary_dir = tmp_path / "venv/bin"
    binary_dir.mkdir(parents=True, mode=0o700)
    executable = binary_dir / "python"
    executable.write_bytes(b"ordinary unit-owned non-native executable DATA")
    executable.chmod(0o500)
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append(name)
        raise AssertionError("foreign kernel proof helper executed")

    candidate = native_release.Directory(tmp_path, os.geteuid(), os.getegid())
    try:
        with pytest.raises(image.ImageError, match="candidate interpreter refused"):
            image._release_candidate_executable(cast("image.Kernel", kernel), candidate)
        original = getattr(kernel, name)
        with monkeypatch.context() as patch:
            if fault == "namespace":
                patch.setattr(kernel, name, foreign)
            else:
                patch.setattr(original, "__code__", _release_foreign_image_code.__code__)
            with pytest.raises(kernel.SupervisorError, match="declaring source"):
                image._release_candidate_executable(cast("image.Kernel", kernel), candidate)
        candidate.check()
        assert calls == []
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
