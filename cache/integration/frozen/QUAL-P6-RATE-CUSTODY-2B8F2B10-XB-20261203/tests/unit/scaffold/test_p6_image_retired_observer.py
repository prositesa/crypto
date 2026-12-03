"""Actual FD and owner checks of the original retired IMAGE observer."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

_RUN = "DIAG-P6-IMAGE-RETIRED--role-" + "b" * 32
_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _identity(info: os.stat_result) -> list[int]:
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        0,
        0,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def _root_stat(info: os.stat_result) -> Any:
    fields = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
    return SimpleNamespace(**{field: getattr(info, field) for field in fields}, st_uid=0, st_gid=0)


@pytest.mark.parametrize("case", ["clean", "bad-census", "live-owner", "uncertain", "changed-log"])
def test_original_reader_observes_only_census_bound_retired_image(  # noqa: PLR0915 -- One owned process and FD lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    root = tmp_path / "root"
    base = root / "scratch/linux-gate-installed-role" / _RUN
    base.mkdir(parents=True, mode=0o700)
    base.parent.chmod(0o700)
    manifest = base / "role-payload.json"
    manifest.write_bytes(b'{"format":"linux-gate.p6-native-image-build-payload.v1"}')
    manifest.chmod(0o444)
    log = base / "p6-image-build.log"
    log.write_bytes(b"public build output")
    log.chmod(0o444)
    archive = base / "p6-image.tar"
    archive.write_bytes(b"public image data")
    archive.chmod(0o444)
    partial = base / "p6-image-output.partial.json"
    partial.write_bytes(b'{"head":"public-data"}')
    partial.chmod(0o444)
    if case == "uncertain":
        (base / "uncertainty.json").write_bytes(b"retain")

    process = subprocess.Popen(
        [sys.executable, "-I", "-c", "import signal; signal.pause()"],
        start_new_session=True,
    )
    try:
        fields = (
            Path(f"/proc/{process.pid}/stat")
            .read_text(encoding="ascii")
            .rpartition(") ")[2]
            .split()
        )
        owner = {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": _RUN,
            "dev": base.stat().st_dev,
            "ino": base.stat().st_ino,
            "pid": process.pid,
            "pgid": os.getpgid(process.pid),
            "session": os.getsid(process.pid),
            "start_ticks": int(fields[19]),
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip(),
            "namespaces": gate._root_role_native_namespaces(),
        }
        assert owner["pid"] == owner["pgid"] == owner["session"]
        owner_file = base / "bootstrap-owner.json"
        owner_file.write_bytes(
            json.dumps(owner, sort_keys=True, separators=(",", ":")).encode("ascii")
        )
        owner_file.chmod(0o444)
        if case != "live-owner":
            process.terminate()
            process.wait(timeout=_WAIT)
        entries = {}
        for path in base.iterdir():
            info = path.lstat()
            entries[path.name] = {"stat": _identity(info), "link": None}
        base_info = base.stat()
        census = {
            "format": "linux-gate.role-namespace-census.v1",
            "run": _RUN,
            "dev": base_info.st_dev,
            "ino": base_info.st_ino,
            "entries": entries,
        }
        raw = json.dumps(census, sort_keys=True, separators=(",", ":")).encode("ascii")
        census_file = base / "namespace-census.json"
        census_file.write_bytes(raw)
        census_file.chmod(0o444)
        if case == "changed-log":
            log.chmod(0o600)
            log.write_bytes(b"changed")
            log.chmod(0o444)
        digest = "0" * 64 if case == "bad-census" else hashlib.sha256(raw).hexdigest()
        actual_open, actual_fstat, actual_stat = os.open, os.fstat, os.stat

        def scoped_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            return actual_open(root if path == "/" else path, flags, *args, **kwargs)

        def forbidden(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("retired observer attempted mutation")

        program = compile(gate._ROOT_ROLE_CLEAN, "<actual-retired-image-reader>", "exec")
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", scoped_open)
            patch.setattr(os, "fstat", lambda fd: _root_stat(actual_fstat(fd)))
            patch.setattr(
                os, "stat", lambda *args, **kwargs: _root_stat(actual_stat(*args, **kwargs))
            )
            patch.setattr(os, "getresuid", lambda: (0, 0, 0))
            patch.setattr(os, "getresgid", lambda: (0, 0, 0))
            for name in ("unlink", "rmdir", "fchmod", "fsync"):
                patch.setattr(os, name, forbidden)
            patch.setattr(
                sys,
                "argv",
                [
                    "reader",
                    _RUN,
                    str(base_info.st_dev),
                    str(base_info.st_ino),
                    digest,
                    "observe-p6-image",
                ],
            )
            with pytest.raises((SystemExit, OSError, ValueError)) as ended:
                exec(program, {})  # noqa: S102 -- Actual original cleanup program, compiled above.
        if case == "clean":
            assert isinstance(ended.value, SystemExit)
            assert ended.value.code == 0
            [line] = [
                line
                for line in capsys.readouterr().out.splitlines()
                if line.startswith("P6-IMAGE-OBSERVATION ")
            ]
            body = json.loads(line.removeprefix("P6-IMAGE-OBSERVATION "))
            assert (
                body["logs"]["p6-image-build.log"]["sha256"]
                == hashlib.sha256(b"public build output").hexdigest()
            )
            assert body["archive"]["stat"][6] == len(b"public image data")
            assert body["partial"] == partial.read_text(encoding="ascii")
        else:
            assert not isinstance(ended.value, SystemExit) or ended.value.code != 0
        assert base.is_dir()
        assert archive.read_bytes() == b"public image data"
    finally:
        if process.poll() is None:
            with suppress(ProcessLookupError):
                process.terminate()
            process.wait(timeout=_WAIT)
