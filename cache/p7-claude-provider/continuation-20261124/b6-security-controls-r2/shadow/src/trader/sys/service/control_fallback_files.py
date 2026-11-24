"""Fixed native companion custody, not a SafetyFallback or permission producer.

Real lifetime flock serializes cooperating owners, not hostile-root kernel CAS.
The required timeout detects late fsync returns, not preemption of a stuck syscall.
"""

# ruff: noqa: SLF001 -- Reuse the actual EJ's held directory, lock and registered capacity.
from __future__ import annotations

import fcntl
import json
import os
import threading
from typing import TYPE_CHECKING

from trader.execution.ejournal import EmergencyJournal, _read_file
from trader.sys.service.control_fallback_codec import decode, initial
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from trader.execution.ejournal import StateDirectory
    from trader.sys.control.authority import ControlRow

LOG, HEAD = "control-notes.ejc", ".control-notes.head"
TEMP, LOCK = ".control-notes.pending", ".control-notes.lock"
_ANCHOR_MAX_BYTES = 4096
_PENDING_POISON = b"true "


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (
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


class ControlFiles:
    def __init__(self, owner: EmergencyJournal, *, timeout_ms: int) -> None:
        if type(owner) is not EmergencyJournal or type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("actual EmergencyJournal and registered finite wait required")
        self.owner, self.timeout_ns = owner, timeout_ms * 1_000_000
        self._mutex, self._failed = threading.RLock(), False
        self._lock = self._file = self._anchor_fd = -1
        try:
            self._guard()
            self._lock = self.directory.file(LOCK, os.O_RDWR)
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._file = self.directory.file(LOG, os.O_RDWR)
            self._anchor_fd = self.directory.file(HEAD, os.O_RDWR)
            self.read()
        except (OSError, ValueError, SinkFailureError):
            self.close()
            raise SinkFailureError("CONTROL_FALLBACK_UNAVAILABLE") from None

    @property
    def directory(self) -> StateDirectory:
        return self.owner._directory

    @classmethod
    def create(cls, owner: EmergencyJournal, *, timeout_ms: int) -> None:
        """Fresh actual EJ storage only; the SafetyFallback owner checks readable empty audit."""
        if type(owner) is not EmergencyJournal or type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("actual EmergencyJournal and registered finite wait required")
        with owner._mutex:
            if owner._closed or owner._broken:
                raise SinkFailureError("CONTROL_PROVISION_REFUSED")
            owner._reload()
            directory = owner._directory
            allowed = {
                owner.file_name,
                ".journal.lock",
                *(f".spare-{n}.ejl" for n in range(owner.spare_files)),
            }
            # Keep the native FD and the original refusal short circuit.
            if (
                owner._sequence or owner._end or set(os.listdir(directory.fd)) != allowed  # noqa: PTH208
            ):
                raise SinkFailureError("CONTROL_PROVISION_REFUSED")
            started = owner.clock.monotonic_ns()
            if type(started) is not int or started < 0:
                raise SinkFailureError("CONTROL_CLOCK_REFUSED")
            lock = directory.acquire(LOCK)
            try:
                fd = directory.file(LOG, os.O_RDWR | os.O_CREAT | os.O_EXCL)
                try:
                    os.posix_fallocate(fd, 0, owner.capacity)
                    os.fsync(fd)
                    info = os.fstat(fd)
                    head = initial(info.st_dev, info.st_ino, owner.capacity)
                    anchor = directory.file(HEAD, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                    try:
                        raw = canonical_bytes(head) + b"\n"
                        if os.write(anchor, raw) != len(raw):
                            raise SinkFailureError("CONTROL_PROVISION_REFUSED")
                        os.fsync(anchor)
                        directory.file_check(HEAD, anchor)
                    finally:
                        os.close(anchor)
                    os.fsync(directory.fd)
                    now = owner.clock.monotonic_ns()
                    if (
                        type(now) is not int
                        or not started <= now <= started + timeout_ms * 1_000_000
                    ):
                        raise SinkFailureError("CONTROL_FSYNC_LATE")
                    directory.file_check(LOG, fd)
                finally:
                    os.close(fd)
            finally:
                os.close(lock)

    def _guard(self) -> None:
        if self._failed or self.owner._closed or self.owner._broken:
            raise SinkFailureError("CONTROL_FALLBACK_HELD")
        self.directory.file_check(".journal.lock", self.owner._lock)
        if self._lock >= 0:
            self.directory.file_check(LOCK, self._lock)

    def _read(self, name: str, fd: int, maximum: int) -> bytes:
        before = _identity(os.fstat(fd))
        data = _read_file(self.directory, name, fd, maximum)
        self.directory.file_check(name, fd)
        if _identity(os.fstat(fd)) != before:
            raise SinkFailureError("CONTROL_FILE_CHANGED")
        return data

    def _sync(self, fd: int, started: int) -> None:
        os.fsync(fd)
        now = self.owner.clock.monotonic_ns()
        if type(now) is not int or not started <= now <= started + self.timeout_ns:
            raise SinkFailureError("CONTROL_FSYNC_LATE")

    def poison(self, expected: bytes, started: int) -> bytes:
        """Overwrite the existing false slot; poison is deliberately noncanonical.

        Every positive short write changes false's first byte, so cannot leave a
        valid old anchor. No inode/size growth or TEMP creation is used.
        """
        self._guard()
        token = b'"pending":false'
        if expected.count(token) != 1:
            raise SinkFailureError("CONTROL_ANCHOR_CHANGED")
        if (
            len(expected) > _ANCHOR_MAX_BYTES
            or self._read(HEAD, self._anchor_fd, _ANCHOR_MAX_BYTES) != expected
        ):
            raise SinkFailureError("CONTROL_ANCHOR_CHANGED")
        before = _identity(os.fstat(self._anchor_fd))
        offset = expected.index(token) + len(b'"pending":')
        poisoned = expected[:offset] + _PENDING_POISON + expected[offset + len(_PENDING_POISON) :]
        count = os.pwrite(self._anchor_fd, _PENDING_POISON, offset)
        self._sync(self._anchor_fd, started)
        if count != len(_PENDING_POISON):
            raise SinkFailureError("CONTROL_POISON_FAILED")
        after = _identity(os.fstat(self._anchor_fd))
        if (
            before[:7] != after[:7]
            or self._read(HEAD, self._anchor_fd, _ANCHOR_MAX_BYTES) != poisoned
        ):
            raise SinkFailureError("CONTROL_ANCHOR_CHANGED")
        self._sync(self.directory.fd, started)
        return poisoned

    def _anchor(self, raw: bytes, expected: bytes, started: int) -> None:
        if len(raw) > _ANCHOR_MAX_BYTES or len(expected) > _ANCHOR_MAX_BYTES:
            raise SinkFailureError("CONTROL_ANCHOR_SIZE")
        fd = self.directory.file(TEMP, os.O_RDWR | os.O_CREAT | os.O_EXCL)
        try:
            if os.write(fd, raw) != len(raw):
                raise SinkFailureError("CONTROL_FSYNC_FAILED")
            self._sync(fd, started)
            self.directory.file_check(TEMP, fd)
            if self._read(HEAD, self._anchor_fd, _ANCHOR_MAX_BYTES) != expected:
                raise SinkFailureError("CONTROL_ANCHOR_CHANGED")
            # Cooperating-owner flock, not an atomic compare-and-replace against hostile root.
            os.replace(TEMP, HEAD, src_dir_fd=self.directory.fd, dst_dir_fd=self.directory.fd)
            self.directory.file_check(HEAD, fd)
            old, self._anchor_fd, fd = self._anchor_fd, fd, -1
            os.close(old)
            self._sync(self.directory.fd, started)
        finally:
            if fd >= 0:
                os.close(fd)

    def close(self) -> None:
        with self._mutex:
            self._failed = True
            for field in ("_anchor_fd", "_file", "_lock"):
                fd = getattr(self, field, -1)
                if fd >= 0:
                    os.close(fd)
                    setattr(self, field, -1)

    def read(
        self, previous_head: dict[str, object] | None = None
    ) -> tuple[dict[str, object], tuple[ControlRow, ...]]:
        self._guard()
        # Inspect the held FD, retaining descriptor-relative custody.
        if TEMP in os.listdir(self.directory.fd):  # noqa: PTH208
            raise SinkFailureError("CONTROL_FALLBACK_INCOMPLETE")
        head = self._read(HEAD, self._anchor_fd, _ANCHOR_MAX_BYTES)
        data = self._read(LOG, self._file, self.owner.capacity)
        info = os.fstat(self._file)
        return decode(
            head,
            data,
            device=info.st_dev,
            inode=info.st_ino,
            capacity=self.owner.capacity,
            now=self.owner.clock.now_utc_ns(),
            previous_head=previous_head,
        )

    def verified_prefix(self, sequence: int | None = None) -> dict[str, object]:
        """Expose only an actual fully decoded native prefix, never an expected DTO."""
        head, _rows = self.read()
        count = head["seq"]
        if type(count) is not int:
            raise SinkFailureError("CONTROL_PREFIX_REFUSED")
        if sequence is None:
            sequence = count
        if type(sequence) is not int or not 0 <= sequence <= count:
            raise SinkFailureError("CONTROL_PREFIX_REFUSED")
        raw = self._read(LOG, self._file, self.owner.capacity)
        end = head["end"]
        if type(end) is not int:
            raise SinkFailureError("CONTROL_PREFIX_REFUSED")
        lines = raw[:end].splitlines(keepends=True)
        selected = lines[:sequence]
        digest = "0" * 64 if sequence == 0 else json.loads(selected[-1])["hash"]
        # A second complete verification must match before exposing derived fields.
        self.read(head)
        return {
            "format": "control.fallback.prefix.v1",
            "device": head["device"],
            "inode": head["inode"],
            "capacity": head["capacity"],
            "seq": sequence,
            "head": digest,
            "end": sum(map(len, selected)),
        }

    def start(self) -> int:
        started = self.owner.clock.monotonic_ns()
        if type(started) is not int or started < 0:
            raise ValueError("CONTROL_CLOCK_REFUSED")
        return started

    def append(self, raw: bytes, end: int, started: int) -> None:
        self._guard()
        if type(end) is not int or end < 0 or end + len(raw) > self.owner.capacity:
            raise SinkFailureError("CONTROL_NOTES_FULL")
        if os.pwrite(self._file, raw, end) != len(raw):
            raise SinkFailureError("CONTROL_WRITE_FAILED")
        self._sync(self._file, started)
        self.directory.file_check(LOG, self._file)
