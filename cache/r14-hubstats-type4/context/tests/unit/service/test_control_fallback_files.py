"""Actual private-file custody under tester UID; seeded record bytes are DATA.

Uses native stats/flock/fork, never synthetic kernel metadata or Core1001 proof.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.control.support import RecordingAudit, clock
from trader.execution.ejournal import EmergencyJournal
from trader.sys.service.control_fallback_codec import encode_note
from trader.sys.service.control_fallback_files import ControlFiles
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

LOG, HEAD, TEMP = "control-notes.ejc", ".control-notes.head", ".control-notes.pending"
ACTION = "control.stop_live"


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[tuple[EmergencyJournal, ControlFiles, RecordingAudit]]:
    directory = tmp_path / "actual-ej"
    directory.mkdir(mode=0o700)
    owner = EmergencyJournal(
        directory, "test-boot", clock(), owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    ControlFiles.create(  # guard-ok: ManualClock fsync budget
        owner, timeout_ms=500
    )
    # Initialize one valid codec record on real files before the held reader opens.
    # This is fixture DATA, not an assertion about append/commit durability.
    head = cast("dict[str, object]", loads_strict((directory / HEAD).read_bytes()))
    row, raw = encode_note(
        head,
        ACTION,
        {"at_utc_ns": owner.clock.now_utc_ns(), "reason": "STOP_LIVE"},
        "HUMAN",
        owner.clock.now_utc_ns(),
    )
    with (directory / LOG).open("r+b") as stream:
        assert stream.write(raw) == len(raw)
        stream.flush()
        os.fsync(stream.fileno())
    (directory / HEAD).write_bytes(
        canonical_bytes({**head, "seq": 1, "head": row["hash"], "end": len(raw)}) + b"\n"
    )
    fallback = ControlFiles(  # guard-ok: ManualClock fsync budget
        owner, timeout_ms=500
    )
    try:
        yield owner, fallback, RecordingAudit()
    finally:
        fallback.close()
        owner.close()


@pytest.mark.parametrize(
    "damage",
    [
        "log-truncate",
        "log-byte",
        "anchor-loss",
        "anchor-seq",
        "pending",
        "hardlink",
        "symlink",
        "mode",
        "replacement",
    ],
)
def test_corrupt_partial_or_unsafe_files_refuse_without_repair(
    storage: tuple[EmergencyJournal, ControlFiles, RecordingAudit],
    damage: str,
) -> None:
    owner, fallback, _audit = storage
    directory = fallback.directory.path
    fallback.close()
    log, head = directory / LOG, directory / HEAD
    if damage == "log-truncate":
        os.truncate(log, 1)
    elif damage == "log-byte":
        with log.open("r+b") as stream:
            stream.write(b"!")
    elif damage == "anchor-loss":
        head.unlink()
    elif damage == "anchor-seq":
        value = cast("dict[str, object]", loads_strict(head.read_bytes()))
        head.write_bytes(canonical_bytes({**value, "seq": 0}) + b"\n")
    elif damage == "pending":
        (directory / TEMP).write_bytes(b"uncommitted DATA")
    elif damage == "hardlink":
        os.link(log, directory / "foreign-alias")
    elif damage == "symlink":
        log.rename(directory / "held-old")
        log.symlink_to("held-old")
    elif damage == "mode":
        log.chmod(0o400)
    else:
        old = log.read_bytes()
        log.rename(directory / "held-old")
        log.write_bytes(old)
        log.chmod(0o600)
        assert log.stat().st_ino != (directory / "held-old").stat().st_ino

    def inventory() -> dict[str, tuple[int, ...]]:
        result: dict[str, tuple[int, ...]] = {}
        for entry in directory.iterdir():
            info = entry.lstat()
            result[entry.name] = (
                info.st_dev,
                info.st_ino,
                info.st_uid,
                info.st_gid,
                info.st_mode,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )
        return result

    before = inventory()
    with pytest.raises(SinkFailureError, match="CONTROL_FALLBACK_UNAVAILABLE"):
        ControlFiles(  # guard-ok: ManualClock fsync budget
            owner, timeout_ms=500
        )
    assert inventory() == before
    with pytest.raises(SinkFailureError, match="CONTROL_PROVISION_REFUSED"):
        ControlFiles.create(  # guard-ok: ManualClock fsync budget
            owner, timeout_ms=500
        )


def test_lifetime_flock_refuses_a_distinct_process_and_releases_after_close(
    storage: tuple[EmergencyJournal, ControlFiles, RecordingAudit],
) -> None:
    owner, fallback, _audit = storage
    pid = os.fork()
    if pid == 0:
        try:
            ControlFiles(  # guard-ok: ManualClock fsync budget
                owner, timeout_ms=500
            )
        except SinkFailureError:
            os._exit(0)
        os._exit(1)
    waited, status = os.waitpid(pid, 0)
    assert waited == pid
    assert os.waitstatus_to_exitcode(status) == 0
    fallback.close()
    subsequent = ControlFiles(  # guard-ok: ManualClock fsync budget
        owner, timeout_ms=500
    )
    subsequent.close()


def test_closed_owner_cannot_read_control_history_as_empty(
    storage: tuple[EmergencyJournal, ControlFiles, RecordingAudit],
) -> None:
    owner, fallback, _audit = storage
    owner.close()
    with pytest.raises(SinkFailureError):
        fallback.read()
