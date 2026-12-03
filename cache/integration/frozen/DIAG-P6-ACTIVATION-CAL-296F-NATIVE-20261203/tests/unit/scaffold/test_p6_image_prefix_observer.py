"""The original cleanup program reads stable public IMAGE prefixes without mutation."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from pathlib import Path

_RUN = "DIAG-P6-IMAGE-PREFIX--role-" + "a" * 32


@pytest.mark.parametrize(
    "case",
    [
        "ok600",
        "ok444",
        "empty",
        "missing",
        "symlink",
        "hardlink",
        "foreign",
        "mode",
        "large",
        "changed",
    ],
)
def test_prefix_reader_uses_owned_fd_without_retirement_or_mutation(  # noqa: C901, PLR0915 -- One real descriptor lifetime.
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
    data = b"" if case == "empty" else b"public failure output"
    if case == "large":
        data = b"x" * (2 * 1024 * 1024 + 1)
    if case == "symlink":
        outside = tmp_path / "outside"
        outside.write_bytes(data)
        log.symlink_to(outside)
    elif case != "missing":
        log.write_bytes(data)
        log.chmod(0o444 if case == "ok444" else 0o666 if case == "mode" else 0o600)
        if case == "hardlink":
            os.link(log, tmp_path / "second-link")
    info = base.stat()
    actual_open, actual_fstat, actual_stat = os.open, os.fstat, os.stat

    def scoped_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        return actual_open(root if path == "/" else path, flags, *args, **kwargs)

    def root_stat(value: os.stat_result) -> Any:
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        return SimpleNamespace(
            **{field: getattr(value, field) for field in fields}, st_uid=0, st_gid=0
        )

    def fstat(fd: int) -> Any:
        value = actual_fstat(fd)
        result = root_stat(value)
        if case == "foreign" and value.st_ino == log.lstat().st_ino:
            result.st_uid = 1000
        return result

    def named_stat(path: Any, *args: Any, **kwargs: Any) -> Any:
        return root_stat(actual_stat(path, *args, **kwargs))

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("prefix observer attempted mutation")

    program = compile(gate._ROOT_ROLE_CLEAN, "<actual-image-prefix-reader>", "exec")
    with monkeypatch.context() as patch:
        patch.setattr(os, "open", scoped_open)
        patch.setattr(os, "fstat", fstat)
        patch.setattr(os, "stat", named_stat)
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
                str(info.st_dev),
                str(info.st_ino + (case == "changed")),
                "0" * 64,
                "observe-p6-image-prefix",
            ],
        )
        with pytest.raises((SystemExit, OSError, ValueError)) as exited:
            exec(program, {})  # noqa: S102 -- The actual cleanup program, compiled above.
    if case in {"ok600", "ok444", "empty", "missing"}:
        assert isinstance(exited.value, SystemExit)
        assert exited.value.code == 0
        [line] = [
            line
            for line in capsys.readouterr().out.splitlines()
            if line.startswith("P6-IMAGE-PREFIX ")
        ]
        body = json.loads(line.removeprefix("P6-IMAGE-PREFIX "))
        assert body["namespace_removed"] == "UNPROVEN"
        if case == "missing":
            assert body["logs"] == {}
        else:
            assert body["logs"]["p6-image-build.log"]["size"] == len(data)
            assert body["logs"]["p6-image-build.log"]["sha256"] == hashlib.sha256(data).hexdigest()
    else:
        assert not isinstance(exited.value, SystemExit) or exited.value.code != 0
    assert base.is_dir()
