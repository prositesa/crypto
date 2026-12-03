"""Read-only original IMAGE owner and cgroup observation, with no cleanup authority."""

from __future__ import annotations

import ast
import base64
import hashlib
import json
import os
import select
import shlex
import subprocess
import sys
import zlib
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest
from scripts import linux_gate as gate

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_p6_image_retired_observer import _root_stat

_RUN = "DIAG-P6-IMAGE-OWNER--role-" + "a" * 32
_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def _public_identity(path: Path) -> list[int]:
    info = path.stat()
    return [info.st_dev, info.st_ino, info.st_mode, 0, 0]


@pytest.mark.parametrize(
    "case",
    [
        "matched",
        "pid-reused",
        "pid-absent",
        "pidfd-ready",
        "boot-mismatch",
        "namespace-mismatch",
        "changed-ancestor",
        "foreign-run",
        "symlink-owner",
        "noncanonical-owner",
        "partial-cgroup",
        "changed-cgroup",
        "bad-payload",
    ],
)
def test_owner_observer_never_grants_cleanup(  # noqa: C901, PLR0912, PLR0915 -- Parameterized owner lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    root = tmp_path / "root"
    base = root / "scratch/linux-gate-installed-role" / _RUN
    base.mkdir(parents=True, mode=0o700)
    base.parent.chmod(0o700)
    cgroup = tmp_path / "cgroup"
    parent = cgroup / "init"
    group = parent / ("p6-engine-" + _RUN[-32:])
    group.mkdir(parents=True)
    (group / "cgroup.procs").write_text("", encoding="ascii")
    (group / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="ascii")
    payload = {"format": "linux-gate.p6-native-image-build-payload.v1", "head": "b" * 40}
    if case == "bad-payload":
        payload["format"] = "foreign"
    payload_file = base / "role-payload.json"
    payload_file.write_bytes(_json(payload))
    payload_file.chmod(0o444)
    command = "import signal; signal.pause()"
    compile(command, "<owned-test-child>", "exec")
    process = subprocess.Popen([sys.executable, "-I", "-c", command], start_new_session=True)
    try:
        fields = (
            Path(f"/proc/{process.pid}/stat")
            .read_text(encoding="ascii")
            .rpartition(") ")[2]
            .split()
        )
        info = base.stat()
        namespaces = gate._root_role_native_namespaces()
        if case == "namespace-mismatch":
            namespaces["mandatory"]["mnt"]["ino"] += 1
        owner = {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": "other" if case == "foreign-run" else _RUN,
            "dev": info.st_dev,
            "ino": info.st_ino,
            "pid": process.pid,
            "pgid": os.getpgid(process.pid),
            "session": os.getsid(process.pid),
            "start_ticks": int(fields[19]) + (case == "pid-reused"),
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip(),
            "namespaces": namespaces,
        }
        if case == "boot-mismatch":
            owner["boot_id"] = "foreign"
        owner_file = base / "bootstrap-owner.json"
        owner_file.write_bytes(_json(owner) + (b" " if case == "noncanonical-owner" else b""))
        owner_file.chmod(0o444)
        if case == "symlink-owner":
            original = base / "owner-target"
            owner_file.rename(original)
            owner_file.symlink_to(original.name)
        common = {
            "run": _RUN,
            "name": group.name,
            "parent": _public_identity(parent),
            "parent_components": ["init"],
        }
        intent = {"format": "p6.engine-cgroup-intent.v2", **common}
        group_identity = _public_identity(group)
        cgroup_owner = {
            "format": "p6.engine-cgroup-owner.v2",
            **common,
            "group": group_identity,
        }
        if case == "changed-cgroup":
            group_identity[1] += 1
        for name, record in (("intent", intent), ("owner", cgroup_owner)):
            if case == "partial-cgroup" and name == "owner":
                continue
            path = base / f"p6-engine-cgroup-{name}.json"
            path.write_bytes(_json(record))
            path.chmod(0o444)
        if case in {"pid-absent", "pidfd-ready"}:
            pidfd = os.pidfd_open(process.pid)
            try:
                process.terminate()
                assert select.select([pidfd], [], [], _WAIT)[0]
            finally:
                os.close(pidfd)
            if case == "pid-absent":
                process.wait(timeout=_WAIT)
        actual_open, actual_fstat, actual_stat = os.open, os.fstat, os.stat
        actual_pidfd_open = os.pidfd_open
        mutation_attempts: list[str] = []
        pidfd_attempts: list[int] = []
        kernel_attempts: list[str] = []
        ancestor_checks: list[int] = []

        def scoped_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            if path in ("/sys/fs/cgroup", f"/proc/{process.pid}") or str(path).startswith(
                "p6-engine-cgroup-"
            ):
                kernel_attempts.append(str(path))
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                mutation_attempts.append("write-open")
                raise AssertionError("observation attempted write-open")
            mapped = root if path == "/" else cgroup if path == "/sys/fs/cgroup" else path
            return actual_open(mapped, flags, *args, **kwargs)

        def observed_pidfd(pid: int, *args: Any, **kwargs: Any) -> int:
            pidfd_attempts.append(pid)
            return actual_pidfd_open(pid, *args, **kwargs)

        def scoped_stat(path: Any, *args: Any, **kwargs: Any) -> Any:
            if path in ("/sys/fs/cgroup", f"/proc/{process.pid}"):
                kernel_attempts.append(str(path))
            mapped = cgroup if path == "/sys/fs/cgroup" else path
            info = _root_stat(actual_stat(mapped, *args, **kwargs))
            if case == "changed-ancestor" and path == "init":
                ancestor_checks.append(info.st_ino)
                if len(ancestor_checks) > 1:
                    info.st_ino += 1
            return info

        def forbidden(*_args: object, **_kwargs: object) -> None:
            mutation_attempts.append("mutation")
            raise AssertionError("observation attempted mutation")

        program = compile(gate._p6_image_owner_observer_program(), "<image-owner-reader>", "exec")
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", scoped_open)
            patch.setattr(os, "pidfd_open", observed_pidfd)
            patch.setattr(os, "fstat", lambda fd: _root_stat(actual_fstat(fd)))
            patch.setattr(os, "stat", scoped_stat)
            patch.setattr(os, "getresuid", lambda: (0, 0, 0))
            patch.setattr(os, "getresgid", lambda: (0, 0, 0))
            for name in ("unlink", "rmdir", "fchmod", "fsync", "kill", "killpg"):
                patch.setattr(os, name, forbidden)
            patch.setattr(
                sys,
                "argv",
                [
                    "reader",
                    _RUN,
                    str(info.st_dev),
                    str(info.st_ino),
                    "0" * 64,
                    "observe-p6-image-owner",
                ],
            )
            with pytest.raises((SystemExit, Exception)) as ended:
                exec(program, {})  # noqa: S102 -- Fixed production observer compiled above.
        assert not mutation_attempts
        if case in {
            "matched",
            "pid-reused",
            "pid-absent",
            "pidfd-ready",
            "boot-mismatch",
            "namespace-mismatch",
        }:
            assert isinstance(ended.value, SystemExit)
            assert ended.value.code == 0
            [line] = [
                line
                for line in capsys.readouterr().out.splitlines()
                if line.startswith("P6-IMAGE-OWNER ")
            ]
            result = json.loads(line.removeprefix("P6-IMAGE-OWNER "))
            assert result["qualification"] == "OBSERVATION_ONLY"
            assert result["namespace_removed"] == "UNPROVEN"
            if case in {"boot-mismatch", "namespace-mismatch"}:
                assert result["bootstrap"] == {
                    "pid": process.pid,
                    "status": "BOOT_NAMESPACE_MISMATCH",
                }
                assert result["payload_head"] == payload["head"]
                assert result["payload_sha256"] == hashlib.sha256(_json(payload)).hexdigest()
                assert result["boot_matches"] is (case != "boot-mismatch")
                assert result["ns_matches"] is (case != "namespace-mismatch")
                assert result["namespace_components_match"] == {
                    "pid": True,
                    "user": True,
                    "mnt": case != "namespace-mismatch",
                    "time": True,
                }
                assert all(
                    result[name] is None for name in ("cgroup_owner", "procs", "events", "children")
                )
                assert not pidfd_attempts
                assert not kernel_attempts
            else:
                assert (
                    result["bootstrap"]["status"]
                    == {
                        "matched": "MATCHED_ALIVE",
                        "pid-reused": "PID_IDENTITY_MISMATCH",
                        "pid-absent": "PID_ABSENT",
                        "pidfd-ready": "PIDFD_READY",
                    }[case]
                )
                assert result["events"] == "populated 1\nfrozen 0\n"
        else:
            assert not isinstance(ended.value, SystemExit) or ended.value.code != 0
        assert base.is_dir()
        assert group.is_dir()
        if case not in {"pid-absent", "pidfd-ready"}:
            assert process.poll() is None
    finally:
        if process.poll() is None:
            with suppress(ProcessLookupError):
                process.terminate()
            process.wait(timeout=_WAIT)


def test_image_owner_command_preserves_program_and_fits_windows_ssh() -> None:
    """Compression transports the same reader and its exact original arguments."""
    run = _RUN
    dev, ino = 19, 46792705
    command = gate.root_role_observe_p6_image_owner_command(run, dev, ino)
    argv = shlex.split(command)
    assert argv[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    assert argv[7:] == [run, str(dev), str(ino), "0" * 64, "observe-p6-image-owner"]
    wrapper = ast.parse(argv[6])
    [decode] = [
        call
        for call in ast.walk(wrapper)
        if isinstance(call, ast.Call) and ast.unparse(call.func) == "base64.b64decode"
    ]
    packed = ast.literal_eval(decode.args[0])
    original = zlib.decompress(base64.b64decode(packed, validate=True))
    assert original == gate._p6_image_owner_observer_program().encode("utf-8")
    compile(original, "<p6-image-owner-observer>", "exec")
    compile(argv[6], "<p6-image-owner-courier>", "exec")
    target = gate.RouterTarget("root@172.31.0.3", 22, "")
    ssh = gate.ssh_argv(target, "ssh.exe", gate.remote_command(command))
    assert len(subprocess.list2cmdline(ssh)) < 32000
