"""Explicit first install and verified per-boot preparation; never authority."""

from __future__ import annotations

import fcntl
import os
from contextlib import closing, suppress
from typing import TYPE_CHECKING

from trader.admin.audit.replay import JournalArchive
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.execution.ejournal import MIB, EmergencyJournal, StateDirectory, _read_file
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.control_fallback_codec import decode
from trader.sys.service.control_fallback_files import _ANCHOR_MAX_BYTES, HEAD, LOCK, LOG, TEMP
from trader.sys.service.kernel_boot import kernel_boot_id
from trader.sys.service.safety_runtime import SafetyRuntime, _limits
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from pathlib import Path

    from trader.config.settings import Settings
    from trader_domain.clock import Clock


def _read_companions(native: StateDirectory, capacity: int, clock: Clock) -> None:
    if TEMP in os.listdir(native.fd):  # noqa: PTH208 -- Pinned directory FD.
        raise SinkFailureError("CONTROL_FALLBACK_INCOMPLETE")
    lock = native.file(LOCK, os.O_RDWR)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        head = native.file(HEAD, os.O_RDONLY)
        try:
            log = native.file(LOG, os.O_RDONLY)
            try:
                raw = _read_file(native, HEAD, head, _ANCHOR_MAX_BYTES)
                data = _read_file(native, LOG, log, capacity)
                info = os.fstat(log)
                decode(
                    raw,
                    data,
                    device=info.st_dev,
                    inode=info.st_ino,
                    capacity=capacity,
                    now=clock.now_utc_ns(),
                )
                native.file_check(LOCK, lock)
            finally:
                os.close(log)
        finally:
            os.close(head)
    finally:
        os.close(lock)


def _bound(settings: Settings, store: ExecutionStoreRuntime) -> tuple[int, int, int]:
    limits = _limits(settings)
    if type(store) is not ExecutionStoreRuntime:
        raise TypeError("ACTUAL_SAFETY_STORE_REQUIRED")
    owner = store.core_writer
    if (
        owner.clock is not store.clock
        or owner.settings.path != settings.bootstrap.data_path() / "core.db"
        or type(store.journal_timeout_ms) is not int
        or store.journal_timeout_ms != limits[2]
    ):
        raise ValueError("SAFETY_STORE_BINDING_DIFFERS")
    return limits


def provision(settings: Settings, store: ExecutionStoreRuntime, directory: Path) -> None:
    """Explicit commissioning only; missing runtime state never calls this path."""
    _bound(settings, store)
    if directory != settings.bootstrap.data_path() / "emergency":
        raise ValueError("SAFETY_INSTALL_PATH_REFUSED")
    with closing(StateDirectory(directory.parent, os.geteuid())) as parent:
        # No deletion on failure: partial installation is preserved and held.
        with suppress(FileExistsError):
            # Explicit commissioning still requires an observed empty directory.
            os.mkdir(directory.name, mode=0o700, dir_fd=parent.fd)
        os.fsync(parent.fd)
        parent.check()
    SafetyRuntime.provision_fresh(settings, store, directory).close()


def prepare_existing(settings: Settings, store: ExecutionStoreRuntime, directory: Path) -> None:
    """Replay observed history before current allocation, then strict consumer open."""
    limits = _bound(settings, store)
    owner, clock = store.core_writer, store.clock
    boot = kernel_boot_id()

    def companions(native: StateDirectory) -> None:
        if (
            store.core_writer is not owner
            or store.clock is not clock
            or owner.clock is not clock
            or _bound(settings, store) != limits
        ):
            raise SinkFailureError("BOOT_OWNER_CHANGED")
        _read_companions(native, limits[0] * MIB, clock)

    # Refuse missing lock/state before JournalArchive's legacy creating constructor.
    with closing(StateDirectory(directory, os.geteuid())) as native:
        fd = native.file(".journal.lock", os.O_RDONLY)
        os.close(fd)
        companions(native)
        identity = native.identity
    # Existing archive owner supplies SQL lineage, torn-tail forensic capture and
    # final MERGED witnesses. No retention deletion is activated by boot startup.
    retention_key = tuple(
        key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.ejournal.retain_days"
    )
    if len(retention_key) != 1:
        raise ValueError("SAFETY_RETENTION_REGISTRATION")
    retain_days = settings.get(retention_key[0])
    if type(retain_days) is not int or retain_days <= 0:
        raise ValueError("SAFETY_RETENTION_REFUSED")
    with closing(
        JournalArchive(
            directory,
            owner,
            owner_uid=os.geteuid(),
            prealloc_mb=limits[0],
            current_boot_id=boot,
            retain_days=retain_days,
            db_timeout_ms=limits[2],
            existing_only=True,
        )
    ) as archive:
        archive.recover_existing(spare_files=limits[1], validate_companions=companions)
    with closing(StateDirectory(directory, os.geteuid())) as native:
        if native.identity != identity:
            raise SinkFailureError("BOOT_DIRECTORY_CHANGED")
        companions(native)
    if kernel_boot_id() != boot:
        raise SinkFailureError("BOOT_ID_CHANGED")
    with closing(
        EmergencyJournal(
            directory,
            boot,
            clock,
            owner_uid=os.geteuid(),
            prealloc_mb=limits[0],
            spare_files=limits[1],
        )
    ):
        pass
    if (
        store.core_writer is not owner
        or store.clock is not clock
        or _bound(settings, store) != limits
    ):
        raise SinkFailureError("BOOT_OWNER_CHANGED")
    if kernel_boot_id() != boot:
        raise SinkFailureError("BOOT_ID_CHANGED")
