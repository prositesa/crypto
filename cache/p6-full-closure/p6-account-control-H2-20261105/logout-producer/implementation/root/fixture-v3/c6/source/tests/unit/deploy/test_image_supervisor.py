# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Synthetic IMAGE API tests; no actual PID1 environ, TLS execution, services or accounts."""

from __future__ import annotations

import json
import os
import select
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Literal, cast

import pytest
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image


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
import importlib.util, json, os, sys
spec = importlib.util.spec_from_file_location("owned_image_probe", sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
state, parent, ticks = module._proc(os.getpid())
print(json.dumps({"pid": os.getpid(), "parent": parent, "ticks": ticks}), flush=True)
sys.stdin.readline()
"""
    with subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", program, str(Path(image.__file__).resolve())],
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
image.read_pid1_payload = lambda: bytearray(b'current=innocent-native-fixture\nnext=\n')
k = SimpleNamespace(
    harden_root=lambda: None, KeyPayload=kernel.KeyPayload, ServiceSpec=kernel.ServiceSpec
)
original_exec = os.execve
def native_exec(_path, argv, env):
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
