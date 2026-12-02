"""Native descriptor retirement and no disk mutation after a power-record fsync failure."""

import errno
import os
import sys
from functools import partial
from pathlib import Path

import pytest

from trader.sys.power import alive, private_record

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="native directory descriptors")
BOOT = "11111111-2222-3333-4444-555555555555"
SPEC = private_record.RecordSpec(name="proof.json", max_bytes=100)


@pytest.mark.parametrize("generic", [False, True])
def test_original_fsync_and_close_failures_survive_without_unlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generic: bool
) -> None:
    tmp_path.chmod(0o700)
    writer = (
        private_record.PrivateRecordWriter(tmp_path, SPEC)
        if generic
        else alive.AliveRecorder(tmp_path)
    )
    record = (
        b"proof" if generic else alive.PowerAlive(v=1, boot_id=BOOT, ts_utc_ns=100, ts_mono_ns=100)
    )
    failure = OSError(errno.EIO, "fsync failed")
    cleanup = OSError(errno.EIO, "close failed after closing the descriptor")
    real_close = os.close
    closed: list[int] = []

    def refuse_sync(_descriptor: int) -> None:
        raise failure

    def close_then_fail(descriptor: int) -> None:
        real_close(descriptor)
        closed.append(descriptor)
        raise cleanup

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", refuse_sync)
            patch.setattr(os, "close", close_then_fail)
            with pytest.raises(BaseExceptionGroup) as caught:
                writer.write(record)  # type: ignore[arg-type]
        assert caught.value.exceptions == (failure, cleanup)
        assert len(closed) == 1
        with pytest.raises(OSError, match=r"[Bb]ad file descriptor") as retired:
            os.fstat(closed[0])
        assert retired.value.errno == errno.EBADF
        names = sorted(path.name for path in tmp_path.iterdir())
        assert len(names) == 1
        assert names[0].startswith(".")
        error_type = private_record.PrivateRecordError if generic else alive.PowerAliveError
        with pytest.raises(error_type, match="failed fsync"):
            writer.write(record)  # type: ignore[arg-type]
        assert sorted(path.name for path in tmp_path.iterdir()) == names
    finally:
        writer.close()


@pytest.mark.parametrize("generic", [False, True])
def test_constructor_failure_closes_its_directory_and_preserves_close_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generic: bool
) -> None:
    tmp_path.chmod(0o700)
    writer_type = private_record.PrivateRecordWriter if generic else alive.AliveRecorder
    failure = OSError(errno.EIO, "stale record lookup failed")
    cleanup = OSError(errno.EIO, "directory close failed after closing it")
    real_close = os.close
    opened: list[int] = []

    def refuse_stale(descriptor: int, *_args: object) -> None:
        opened.append(descriptor)
        raise failure

    def close_then_fail(descriptor: int) -> None:
        real_close(descriptor)
        raise cleanup

    construct = (
        partial(private_record.PrivateRecordWriter, tmp_path, SPEC)
        if generic
        else partial(alive.AliveRecorder, tmp_path)
    )
    with monkeypatch.context() as patch:
        patch.setattr(writer_type, "_remove_stale", staticmethod(refuse_stale))
        patch.setattr(os, "close", close_then_fail)
        with pytest.raises(BaseExceptionGroup) as caught:
            construct()
    assert caught.value.exceptions == (failure, cleanup)
    assert len(opened) == 1
    with pytest.raises(OSError, match=r"[Bb]ad file descriptor") as retired:
        os.fstat(opened[0])
    assert retired.value.errno == errno.EBADF
