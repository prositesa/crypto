"""E5/E16 owned lifetime, no automatic state repair, grant or recovery.

Production caller supplies PLAN1278 /data/state/emergency; tests supply private
owned directories explicitly. Fixed proc boot read is kernel-path custody, not
privileged-mount attestation or LIVE/Root/HUMAN approval. Quiesce consumers first.
"""

# ruff: noqa: SLF001 -- Actual borrowed/owned native lifetime fields, never metadata substitutes.
from __future__ import annotations

import os
import re
import stat
import sys
from contextlib import ExitStack, closing
from pathlib import Path

from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.execution.ejournal import MIB, EmergencyJournal, StateDirectory
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.control_fallback import ControlFallback
from trader.sys.service.control_fallback_files import HEAD, LOCK, LOG
from trader.sys.service.control_runtime import ControlRuntime
from trader_domain.exec_journal import SinkFailureError

EMERGENCY_DIRECTORY = Path("/data/state/emergency")
_BOOT = re.compile(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\n")
_BOOT_BYTES = 37
_BOOT_MODE = 0o444
_KEYS = ("exec.ejournal.prealloc_mb", "exec.ejournal.spare_files", "exec.journal.db_timeout_ms")


def _boot_stamp(info: os.stat_result) -> tuple[int, ...]:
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


def _boot_id() -> str:
    """Native fixed no-follow root-owned proc path; no caller UUID or P6 import."""
    if sys.platform != "linux":
        raise SinkFailureError("SAFETY_LINUX_REQUIRED")
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    parent = os.open("/", flags | os.O_DIRECTORY)
    try:
        for part in ("proc", "sys", "kernel", "random"):
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
            info = os.fstat(parent)
            if info.st_uid != 0 or info.st_mode & 0o022:
                raise SinkFailureError("SAFETY_BOOT_CUSTODY")
        fd = os.open("boot_id", flags, dir_fd=parent)
        try:
            before = os.fstat(fd)
            raw = os.read(fd, _BOOT_BYTES + 1)
            current = os.stat("boot_id", dir_fd=parent, follow_symlinks=False)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != 0
                or stat.S_IMODE(before.st_mode) != _BOOT_MODE
                or before.st_nlink != 1
                or _boot_stamp(before) != _boot_stamp(os.fstat(fd))
                or _boot_stamp(before) != _boot_stamp(current)
                or _BOOT.fullmatch(raw) is None
            ):
                raise SinkFailureError("SAFETY_BOOT_CUSTODY")
            return raw[:-1].decode("ascii")
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def _limits(settings: Settings) -> tuple[int, int, int]:
    if type(settings) is not Settings:
        raise TypeError("NATIVE_SAFETY_SETTINGS_REQUIRED")
    values = []
    for index, name in enumerate(_KEYS):
        keys = tuple(key for key in PHASE_5_JOURNAL_KEYS if key.name == name)
        if len(keys) != 1:
            raise ValueError("SAFETY_KEY_REGISTRATION")
        value = settings.get(keys[0])
        if type(value) is not int or value < (0 if index == 1 else 1):
            raise ValueError("SAFETY_CONFIGURATION_REFUSED")
        values.append(value)
    return values[0], values[1], values[2]


def _preflight(directory: Path, boot: str, limits: tuple[int, int, int], *, fresh: bool) -> None:
    with closing(StateDirectory(directory, os.geteuid())) as native:
        if fresh:
            if os.listdir(native.fd):  # noqa: PTH208 -- Inspect the pinned directory FD.
                raise SinkFailureError("SAFETY_FRESH_DIRECTORY_REQUIRED")
            return
        required: dict[str, int | None] = {
            boot + ".ejl": limits[0] * MIB,
            LOG: limits[0] * MIB,
            HEAD: None,
            LOCK: None,
            ".journal.lock": None,
            **{f".spare-{i}.ejl": limits[0] * MIB for i in range(limits[1])},
        }
        for name, size in required.items():
            fd = native.file(name, os.O_RDONLY)
            try:
                if size is not None and os.fstat(fd).st_size != size:
                    raise SinkFailureError("SAFETY_EXISTING_STATE_REQUIRED")
            finally:
                os.close(fd)


class SafetyRuntime:
    @classmethod
    def open_existing(
        cls, settings: Settings, store: ExecutionStoreRuntime, directory: Path
    ) -> SafetyRuntime:
        return cls(settings, store, directory, fresh=False)

    @classmethod
    def provision_fresh(
        cls, settings: Settings, store: ExecutionStoreRuntime, directory: Path
    ) -> SafetyRuntime:
        return cls(settings, store, directory, fresh=True)

    def __init__(
        self, settings: Settings, store: ExecutionStoreRuntime, directory: Path, *, fresh: bool
    ) -> None:
        if type(fresh) is not bool:
            raise TypeError("NATIVE_SAFETY_OPEN_MODE_REQUIRED")
        limits = _limits(settings)
        if type(store) is not ExecutionStoreRuntime:
            raise TypeError("ACTUAL_SAFETY_STORE_REQUIRED")
        if type(store.journal_timeout_ms) is not int or store.journal_timeout_ms != limits[2]:
            raise ValueError("SAFETY_STORE_BINDING_DIFFERS")
        writer = store.core_writer
        if (
            writer.clock is not store.clock
            or writer.settings.path != settings.bootstrap.data_path() / "core.db"
        ):
            raise ValueError("SAFETY_STORE_BINDING_DIFFERS")
        if fresh and tuple(StoreControlAudit(writer, timeout_ms=limits[2]).control_rows()):
            raise SinkFailureError("SAFETY_FRESH_AUDIT_REQUIRED")
        boot = _boot_id()
        _preflight(directory, boot, limits, fresh=fresh)
        with ExitStack() as owned:
            emergency = EmergencyJournal(
                directory,
                boot,
                store.clock,
                owner_uid=os.geteuid(),
                prealloc_mb=limits[0],
                spare_files=limits[1],
            )
            owned.callback(emergency.close)
            if fresh:
                temporary = ControlFallback.provision(
                    emergency, StoreControlAudit(writer, timeout_ms=limits[2]), timeout_ms=limits[2]
                )
                temporary.close()
            control = ControlRuntime(store, emergency, store.clock)
            owned.callback(control.close)
            self._settings, self._store, self._clock = settings, store, store.clock
            self._limits, self._boot, self._closed = limits, boot, False
            self._emergency, self._control = emergency, control
            self._check()
            self._owned = owned.pop_all()

    def _check(self) -> None:
        if (
            self._closed
            or _limits(self._settings) != self._limits
            or self._store.clock is not self._clock
            or type(self._store.journal_timeout_ms) is not int
            or self._store.journal_timeout_ms != self._limits[2]
            or _boot_id() != self._boot
        ):
            raise SinkFailureError("SAFETY_LIFETIME_CLOSED_OR_CHANGED")
        ej = self._emergency
        if (
            ej._closed
            or ej._broken
            or ej.clock is not self._clock
            or (ej.capacity, ej.spare_files, ej.file_name)
            != (self._limits[0] * MIB, self._limits[1], self._boot + ".ejl")
        ):
            raise SinkFailureError("SAFETY_EJ_BINDING_CHANGED")
        ej._directory.file_check(ej.file_name, ej._file)
        ej._directory.file_check(".journal.lock", ej._lock)

    @property
    def boot_id(self) -> str:
        self._check()
        return self._boot

    @property
    def emergency(self) -> EmergencyJournal:
        self._check()  # Emergency sink stays usable when the borrowed DB is down.
        return self._emergency

    @property
    def control(self) -> ControlRuntime:
        self._check()
        _ = self._control.authority  # Actual borrowed Store/control readback, not readiness.
        return self._control

    def close(self) -> None:
        self._closed = True
        self._owned.close()  # LIFO: end RAM authority + fallback, then owned EJ only.
