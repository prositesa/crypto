# Standalone deploy test namespace, matching existing deploy tests.
# ruff: noqa: INP001
"""Actual sbox role declarations and bounded DATA lifecycle controls.

Ordinary monkeypatch cases are DATA only. The explicit Root entry below requires
an actually installed bootstrap IMAGE and native UID0; it is not an ordinary pass.
"""

from __future__ import annotations

import ast
import errno
import importlib.util
import json
import os
import signal
import socket
import struct
import subprocess
import sys
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING

import pytest

from trader_safebox import bootstrap
from trader_safebox import sbx as sbox
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.init_owner import InitOwner
from trader_safebox.vault.tls_owner import TlsInitOwner
from trader_safebox.vault.vaultkey import KeyIntake, VaultKey

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]


def kernel() -> ModuleType:
    name = "_test_sbox_native_kernel"
    spec = importlib.util.spec_from_file_location(name, ROOT / "deploy/router/supervisor.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_sbox_declaration_is_real_1010_without_core_groups_or_capabilities() -> None:
    module = kernel()
    spec = module.ServiceSpec(
        "sbox",
        ("/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "-m", "trader_safebox.bootstrap"),
        Path("/"),
    )
    words = spec.command()
    assert "--reuid=1010" in words
    assert "--regid=1010" in words
    assert "--clear-groups" in words
    assert "--bounding-set=-all" in words
    assert "--inh-caps=-all" in words
    assert "--ambient-caps=-all" in words
    assert "--no-new-privs" in words
    assert spec.environment()["HOME"] == "/"
    assert not any("VAULT" in name for name in spec.environment())
    assert not any("trader.sys.service" in word for word in words)


@pytest.mark.parametrize("groups", [(0,), (1004,), (1110,), (1010,)])
def test_sbox_cannot_borrow_root_coresock_or_brain_groups(groups: tuple[int, ...]) -> None:
    module = kernel()
    with pytest.raises(module.SupervisorError, match="sbox groups refused"):
        module.ServiceSpec("sbox", ("/usr/local/bin/python3",), Path("/"), groups)


def test_entrypoint_mount_observation_precedes_keys_and_child_and_has_closed_role_dispatch() -> (
    None
):
    text = (ROOT / "deploy/router/entrypoint.sh").read_text(encoding="utf-8")
    branch = text.split('if [ "$ROLE" = sbox ]; then', 1)[1].split(
        'if [ "$ROLE" = brain ]; then', 1
    )[0]
    assert branch.index("/proc/self/mountinfo") < branch.index(
        "_trader_current=${TRADER_VAULT_KEY-}"
    )
    assert branch.index("unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT") < branch.index(
        "env --default-signal"
    )
    assert "--serve-sbox" in branch
    assert "3<<SBOX_KEY_PAYLOAD" in branch
    assert "env --default-signal=INT,QUIT -i" in branch
    assert "vps | brain | sbox)" in text
    assert "mkdir" not in branch
    assert "chown" not in branch


def test_image_installs_actual_bootstrap_and_locked_deps_without_a_slot_or_private_state() -> None:
    text = (ROOT / "deploy/router/Dockerfile").read_text(encoding="utf-8")
    assert "--uid 1010 --gid 1010" in text
    assert "--require-hashes" in text
    assert "--no-index --no-deps --no-compile" in text
    assert "trader_safebox_bootstrap-0-py3-none-any.whl" in text
    assert "/opt/sbox-bootstrap/venv" in text
    assert "STATE.confirmed" not in text
    assert "mkdir /data/sb" not in text


def test_bootstrap_reaches_normal_serve_only_via_the_bound_selector_and_no_env_key() -> None:
    """SI9: normal serve only via the one verified-binding call (guard: test_bound_start)."""
    source = (ROOT / "src/trader_safebox/bootstrap.py").read_text(encoding="utf-8")
    syntax = ast.parse(source)
    calls = [ast.unparse(node.func) for node in ast.walk(syntax) if isinstance(node, ast.Call)]
    assert "read_key_intake" in calls
    assert "sbx.bootstrap_maintenance" in calls
    assert calls.count("sbx.bootstrap_bound") == 1  # the verified selector's single call
    assert "sbx.serve" not in calls
    assert "sbx.main" not in calls
    assert "os.environ" not in source
    assert "getenv" not in source
    assert "key.wipe" in calls


def test_data_stop_before_pipe_never_starts_child_and_wipes_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Signal schedule DATA, not a native Root/UID approval."""
    module = kernel()
    keys = module.KeyPayload(bytearray(b"public test data"))
    monkeypatch.setattr(module.os, "geteuid", lambda: 0)

    def install(_number: int, handler: object) -> signal.Handlers:
        if callable(handler):
            handler(signal.SIGTERM, None)
        return signal.SIG_DFL

    def forbidden_pipe(*_args: object, **_kwargs: object) -> None:
        pytest.fail("stop before start must not create a key pipe")

    monkeypatch.setattr(module.signal, "signal", install)
    monkeypatch.setattr(module.KeyPayload, "pipe", forbidden_pipe)
    assert module.run_sbox_bootstrap(keys) == 0
    assert keys._closed
    assert not any(keys._payload)


def test_data_fork_failure_preserves_error_and_closes_key_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Error propagation DATA; no child or native Root admission is fabricated."""
    module = kernel()
    keys = module.KeyPayload(bytearray(b"public test data"))
    monkeypatch.setattr(module.os, "geteuid", lambda: 0)

    def failed(*_args: object, **_kwargs: object) -> None:
        raise OSError("public data fork failure")

    reader, writer = os.pipe()
    os.close(writer)

    def data_pipe(_owner: object, *, uid: int) -> int:
        assert uid == 1010  # DATA correlation only; this unprivileged test pipe is not UID proof.
        return reader

    monkeypatch.setattr(module.KeyPayload, "pipe", data_pipe)
    monkeypatch.setattr(module, "_fork_exec", failed)
    with pytest.raises(OSError, match=r"^public data fork failure$"):
        module.run_sbox_bootstrap(keys)
    with pytest.raises(OSError) as error:  # noqa: PT011 -- Exact native errno asserted below.
        os.fstat(reader)
    assert error.value.errno == errno.EBADF
    assert keys._closed
    assert not any(keys._payload)


def test_data_native_clock_rollback_refuses_without_renewing_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = kernel()
    monkeypatch.setattr(module.NativeClock, "mono_ns", lambda: 10)
    assert module._sbox_now(10) == 10
    with pytest.raises(module.SupervisorError, match="sbox native clock rollback"):
        module._sbox_now(11)


def test_data_key_holder_wipes_when_maintenance_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Actual public key holder cleanup; mocked native guard is DATA only."""
    vector = json.loads(
        (ROOT / "tests/fixtures/vault/linux_vault_v1.json").read_text(encoding="utf-8")
    )
    key = VaultKey.parse(vector["tvk1"]["text"])
    monkeypatch.setattr(bootstrap, "_native_process", lambda: None)
    monkeypatch.setattr(bootstrap, "read_key_intake", lambda _fd: KeyIntake(key, None, ()))
    monkeypatch.setattr(sys, "argv", ["bootstrap.py"])

    def failed(*, import_owner: object, init_owner: object, tls_owner: object) -> int:
        assert type(import_owner) is ImportOwner
        assert type(init_owner) is InitOwner
        assert type(tls_owner) is TlsInitOwner
        raise RuntimeError("public data maintenance failure")

    monkeypatch.setattr(sbox, "bootstrap_maintenance", failed)
    with pytest.raises(RuntimeError, match=r"^public data maintenance failure$"):
        bootstrap.main()
    assert key.is_wiped


def _root_sbox_role() -> None:  # noqa: PLR0915 -- One complete native Root process/FD/socket custody lifetime.
    """Requires the actual candidate IMAGE, never installs a fake source-path module."""
    assert sys.platform == "linux"
    assert os.geteuid() == 0
    assert os.getpid() > 0
    image = Path("/usr/local/lib/trader-vps/supervisor_image.py")
    python = Path("/opt/sbox-bootstrap/venv/bin/python")
    target = Path("/run/sbox-local/root.sock")
    assert image.is_file()
    assert python.is_file()
    assert not target.exists()
    assert not target.is_symlink()
    subprocess.run(  # guard-ok: role metadata only; no service start
        (sys.executable, "-I", "-B", str(image), "--prepare-role", "sbox"),
        env={"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/"},
        check=True,
        timeout=kernel().APPLICATION_GRACE,
        capture_output=True,
    )
    # Public KAT input only; no credential file or environment is read.
    vector = json.loads(
        (ROOT / "tests/fixtures/vault/linux_vault_v1.json").read_text(encoding="utf-8")
    )
    data = ("current=" + vector["tvk1"]["text"] + "\nnext=\n").encode("ascii")
    reader, writer = os.pipe()
    try:
        os.write(writer, data)
    finally:
        os.close(writer)
    child_pid = os.fork()
    if child_pid == 0:
        os.dup2(reader, 3, inheritable=True)
        before_fix_inheritable = os.get_inheritable(3)
        os.set_inheritable(3, True)  # noqa: FBT003 -- Positional-only native flag; dup2(3,3) keeps CLOEXEC.
        os.write(
            1,
            (
                "SBOX-FIXTURE-FD3 "
                + json.dumps(
                    {
                        "reader": reader,
                        "before_fix_inheritable": before_fix_inheritable,
                        "after_fix_inheritable": os.get_inheritable(3),
                    }
                )
                + "\n"
            ).encode("ascii"),
        )
        if reader != 3:
            os.close(reader)
        os.execve(  # noqa: S606 -- Closed native Root IMAGE test command, no shell/input command.
            sys.executable,
            (sys.executable, "-I", "-B", str(image), "--serve-sbox"),
            {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/"},
        )
    os.close(reader)
    try:
        native = kernel()
        until = native.NativeClock.mono_ns() + native.APPLICATION_GRACE * native.NS
        while not target.exists():
            assert native.NativeClock.mono_ns() < until
            Event().wait(0.02)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(5)
            peer.connect(str(target))
            pid, uid, gid = struct.unpack(
                "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            assert pid > 0
            assert (uid, gid) == (1010, 1010)
            status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
            assert "NoNewPrivs:\t1" in status
            assert "CapEff:\t0000000000000000" in status
            assert "CapBnd:\t0000000000000000" in status
            group_fields = [
                line.partition(":")[2]
                for line in status.splitlines()
                if line.partition(":")[0] == "Groups"
            ]
            sys.stdout.write(
                "SBOX-FIXTURE-GROUPS "
                + json.dumps(
                    {
                        "count": len(group_fields),
                        "fields": [part[:256] for part in group_fields[:2]],
                    }
                )
                + "\n"
            )
            assert [part.split() for part in group_fields] == [[]]
            body = b'{"payload":{},"v":1,"verb":"init"}'
            peer.sendall(len(body).to_bytes(4, "big") + body)
            assert peer.recv(1) == b""  # Still unavailable, never a fabricated init ACK.
    finally:
        os.kill(child_pid, signal.SIGTERM)
        waited, wait_status = os.waitpid(child_pid, 0)
        assert waited == child_pid
        assert os.waitstatus_to_exitcode(wait_status) == 0
    assert not target.exists()
    sys.stdout.write(
        '{"status":"ROOT_SBOX_BOOTSTRAP_ONLY_PASS","slot_or_initialization_accepted":false}\n'
    )


if __name__ == "__main__":
    assert sys.argv[1:] == ["--root-sbox-role"]
    _root_sbox_role()


def test_first_external_sbox_boundary_cannot_inherit_public_key_sentinels(tmp_path: Path) -> None:
    text = (ROOT / "deploy/router/entrypoint.sh").read_text(encoding="utf-8")
    prefix = text.split("    _sbox_nl=", 1)[0] + "fi\n"
    sentinel = tmp_path / "env"
    sentinel.write_text(
        "#!" + sys.executable + "\n"
        "import json, os\n"
        "print(json.dumps({name: name in os.environ for name in "
        "('TRADER_VAULT_KEY','TRADER_VAULT_KEY_NEXT','_trader_current','_trader_next')}))\n"
        "raise SystemExit(73)\n",
        encoding="utf-8",
    )
    sentinel.chmod(0o700)
    result = subprocess.run(
        ["/bin/sh", "-c", prefix],
        env={
            "PATH": str(tmp_path),
            "ROLE": "sbox",
            "TRADER_VAULT_KEY": "PUBLIC_CURRENT",
            "TRADER_VAULT_KEY_NEXT": "PUBLIC_NEXT",
            "_trader_current": "PUBLIC_OLD_EXPORT",
            "_trader_next": "PUBLIC_OLD_EXPORT",
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 78
    assert json.loads(result.stdout) == {
        "TRADER_VAULT_KEY": False,
        "TRADER_VAULT_KEY_NEXT": False,
        "_trader_current": False,
        "_trader_next": False,
    }
    assert result.stderr == ""
