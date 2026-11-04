"""E16 reducing notes, separate from unchanged E5 dispatch records.

Both fixed files are mandatory. A real lifetime flock serializes cooperating
owners; log/anchor disagreement is HELD. This detects isolated truncation, not
rollback by a privileged owner restoring BOTH files. No durable LIVE permission.
The registered timeout detects late fsync returns; it cannot preempt a stuck
syscall. Composition must own any required external worker/timeout boundary.
"""

# ruff: noqa: SLF001 -- Reuse the actual EJ's held directory, owner lock and registered capacity.
from __future__ import annotations

import fcntl
import os
import re
import threading
from collections.abc import Mapping
from typing import TYPE_CHECKING, cast

from trader.execution.ejournal import EmergencyJournal, StateDirectory, _read_file
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from trader.sys.control.authority import ControlAudit, ControlRow

_LOG, _HEAD = "control-notes.ejc", ".control-notes.head"
_TEMP, _LOCK = ".control-notes.pending", ".control-notes.lock"
_FORMAT, _ZERO = "control-notes.v1", "0" * 64
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
_ACTIONS = frozenset(
    {
        "control.lva_void",
        "control.vau_void",
        "control.stop_live",
        "control.user_stop_trip",
        "control.emergency_stop",
        "control.emergency_close_all",
        "control.emergency_cancel_entries",
        "control.emergency_mode",
    }
)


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


class ControlFallback:
    def __init__(self, owner: EmergencyJournal, *, timeout_ms: int) -> None:
        if type(owner) is not EmergencyJournal or type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("actual EmergencyJournal and registered finite wait required")
        self.owner, self.timeout_ns = owner, timeout_ms * 1_000_000
        self._mutex, self._failed = threading.RLock(), False
        self._lock = self._file = self._anchor_fd = -1
        self._head: dict[str, object] | None = None
        try:
            self._guard()
            self._lock = self.directory.file(_LOCK, os.O_RDWR)
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._file = self.directory.file(_LOG, os.O_RDWR)
            self._anchor_fd = self.directory.file(_HEAD, os.O_RDONLY)
            self._load()
        except (OSError, ValueError, SinkFailureError):
            self.close()
            raise SinkFailureError("CONTROL_FALLBACK_UNAVAILABLE") from None

    @property
    def directory(self) -> StateDirectory:
        return self.owner._directory

    @classmethod
    def provision(
        cls, owner: EmergencyJournal, audit: ControlAudit, *, timeout_ms: int
    ) -> ControlFallback:
        """First install only: readable empty audit AND actual empty EJ, never reset."""
        if type(owner) is not EmergencyJournal or type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("actual EmergencyJournal and registered finite wait required")
        if tuple(audit.control_rows()):
            raise SinkFailureError("CONTROL_PROVISION_REFUSED")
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
            if owner._sequence or owner._end or set(os.listdir(directory.fd)) != allowed:
                raise SinkFailureError("CONTROL_PROVISION_REFUSED")
            started = owner.clock.monotonic_ns()
            if type(started) is not int or started < 0:
                raise SinkFailureError("CONTROL_CLOCK_REFUSED")
            lock = directory.acquire(_LOCK)
            try:
                fd = directory.file(_LOG, os.O_RDWR | os.O_CREAT | os.O_EXCL)
                try:
                    os.posix_fallocate(fd, 0, owner.capacity)
                    os.fsync(fd)
                    info = os.fstat(fd)
                    head = {
                        "format": _FORMAT,
                        "seq": 0,
                        "head": _ZERO,
                        "end": 0,
                        "device": info.st_dev,
                        "inode": info.st_ino,
                        "capacity": owner.capacity,
                        "pending": False,
                    }
                    anchor = directory.file(_HEAD, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                    try:
                        raw = canonical_bytes(head) + b"\n"
                        if os.write(anchor, raw) != len(raw):
                            raise SinkFailureError("CONTROL_PROVISION_REFUSED")
                        os.fsync(anchor)
                        directory.file_check(_HEAD, anchor)
                    finally:
                        os.close(anchor)
                    os.fsync(directory.fd)
                    now = owner.clock.monotonic_ns()
                    if (
                        type(now) is not int
                        or not started <= now <= started + timeout_ms * 1_000_000
                    ):
                        raise SinkFailureError("CONTROL_FSYNC_LATE")
                    directory.file_check(_LOG, fd)
                finally:
                    os.close(fd)
            finally:
                os.close(lock)
        return cls(owner, timeout_ms=timeout_ms)

    def _guard(self) -> None:
        if self._failed or self.owner._closed or self.owner._broken:
            raise SinkFailureError("CONTROL_FALLBACK_HELD")
        self.directory.file_check(".journal.lock", self.owner._lock)
        if self._lock >= 0:
            self.directory.file_check(_LOCK, self._lock)

    def _read(self, name: str, fd: int, maximum: int) -> bytes:
        before = _identity(os.fstat(fd))
        data = _read_file(self.directory, name, fd, maximum)
        self.directory.file_check(name, fd)
        if _identity(os.fstat(fd)) != before:
            raise SinkFailureError("CONTROL_FILE_CHANGED")
        return data

    def _load(self) -> tuple[ControlRow, ...]:
        self._guard()
        if _TEMP in os.listdir(self.directory.fd):
            raise SinkFailureError("CONTROL_FALLBACK_INCOMPLETE")
        raw = self._read(_HEAD, self._anchor_fd, 4096)
        head = cast("dict[str, object]", loads_strict(raw))
        keys = {"format", "seq", "head", "end", "device", "inode", "capacity", "pending"}
        if type(head) is not dict or set(head) != keys or canonical_bytes(head) + b"\n" != raw:
            raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
        info = os.fstat(self._file)
        if (
            any(type(head[key]) is not int for key in ("seq", "end", "device", "inode", "capacity"))
            or head["format"] != _FORMAT
            or head["pending"] is not False
            or (head["device"], head["inode"], head["capacity"])
            != (info.st_dev, info.st_ino, self.owner.capacity)
        ):
            raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
        data = self._read(_LOG, self._file, self.owner.capacity)
        end = cast("int", head["end"])
        if not 0 <= end <= len(data) == self.owner.capacity or any(data[end:]):
            raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
        rows: list[ControlRow] = []
        previous = _ZERO
        for index, line in enumerate(data[:end].splitlines(keepends=True), 1):
            row = cast("dict[str, object]", loads_strict(line))
            if type(row) is not dict or set(row) != {
                "seq",
                "previous",
                "action",
                "payload",
                "actor",
                "hash",
            }:
                raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
            body = {key: value for key, value in row.items() if key != "hash"}
            if (
                canonical_bytes(row) + b"\n" != line
                or type(row["seq"]) is not int
                or row["seq"] != index
                or row["previous"] != previous
                or canonical_sha256(body) != row["hash"]
            ):
                raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
            self._payload(row["action"], row["payload"], row["actor"])
            rows.append((cast("str", row["action"]), cast("dict[str, object]", row["payload"])))
            previous = cast("str", row["hash"])
        if (
            head["seq"] != len(rows)
            or head["head"] != previous
            or (self._head is not None and self._head != head)
        ):
            raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
        self._head = head
        return tuple(rows)

    def _payload(self, action: object, payload: object, actor: object) -> None:
        if (
            type(action) is not str
            or action not in _ACTIONS
            or type(actor) is not str
            or _TOKEN.fullmatch(actor) is None
        ):
            raise ValueError("CONTROL_NOTE_REFUSED")
        if not isinstance(payload, Mapping):
            raise ValueError("CONTROL_NOTE_REFUSED")
        raw = canonical_bytes(dict(payload))
        at = payload.get("at_utc_ns")
        now = self.owner.clock.now_utc_ns()
        if (
            len(raw) > 4096
            or b'"live_authorized"' in raw
            or type(at) is not int
            or type(now) is not int
            or not 0 <= at <= now
        ):
            raise ValueError("CONTROL_NOTE_REFUSED")

    def _sync(self, fd: int, started: int) -> None:
        os.fsync(fd)
        now = self.owner.clock.monotonic_ns()
        if type(now) is not int or not started <= now <= started + self.timeout_ns:
            raise SinkFailureError("CONTROL_FSYNC_LATE")

    def _anchor(self, value: dict[str, object], expected: dict[str, object], started: int) -> None:
        fd = self.directory.file(_TEMP, os.O_RDWR | os.O_CREAT | os.O_EXCL)
        try:
            raw = canonical_bytes(value) + b"\n"
            if os.write(fd, raw) != len(raw):
                raise SinkFailureError("CONTROL_FSYNC_FAILED")
            self._sync(fd, started)
            self.directory.file_check(_TEMP, fd)
            if self._read(_HEAD, self._anchor_fd, 4096) != canonical_bytes(expected) + b"\n":
                raise SinkFailureError("CONTROL_ANCHOR_CHANGED")
            # Cooperating-owner flock, not an atomic compare-and-replace against hostile root.
            os.replace(_TEMP, _HEAD, src_dir_fd=self.directory.fd, dst_dir_fd=self.directory.fd)
            self.directory.file_check(_HEAD, fd)
            old, self._anchor_fd, fd = self._anchor_fd, fd, -1
            os.close(old)
            self._sync(self.directory.fd, started)
        finally:
            if fd >= 0:
                os.close(fd)

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        with self._mutex, self.owner._mutex:
            try:
                self._load()
                assert self._head is not None
                started = self.owner.clock.monotonic_ns()
                if type(started) is not int or started < 0:
                    raise ValueError("CONTROL_CLOCK_REFUSED")
                pending = {**self._head, "pending": True}
                self._anchor(pending, self._head, started)
                self._payload(action, payload, actor)
                body = {
                    "seq": cast("int", self._head["seq"]) + 1,
                    "previous": self._head["head"],
                    "action": action,
                    "payload": dict(payload),
                    "actor": actor,
                }
                row = {**body, "hash": canonical_sha256(body)}
                raw = canonical_bytes(row) + b"\n"
                end = cast("int", self._head["end"])
                if end + len(raw) > self.owner.capacity:
                    raise SinkFailureError("CONTROL_NOTES_FULL")
                if os.pwrite(self._file, raw, end) != len(raw):
                    raise SinkFailureError("CONTROL_WRITE_FAILED")
                self._sync(self._file, started)
                self.directory.file_check(_LOG, self._file)
                committed = {
                    **self._head,
                    "seq": body["seq"],
                    "head": row["hash"],
                    "end": end + len(raw),
                }
                self._anchor(committed, pending, started)
                self._head = committed
            except (OSError, ValueError, SinkFailureError):
                self._failed = True
                raise SinkFailureError("CONTROL_FALLBACK_HELD") from None

    def control_rows(self) -> tuple[ControlRow, ...]:
        with self._mutex, self.owner._mutex:
            try:
                return self._load()
            except (OSError, ValueError, SinkFailureError):
                self._failed = True
                raise SinkFailureError("CONTROL_FALLBACK_HELD") from None

    def close(self) -> None:
        with self._mutex:
            self._failed = True
            for field in ("_anchor_fd", "_file", "_lock"):
                fd = getattr(self, field, -1)
                if fd >= 0:
                    os.close(fd)
                    setattr(self, field, -1)
