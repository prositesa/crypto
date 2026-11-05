"""Produce cache-only files from exact published PR48 bytes; never execute product."""
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
out=Path(__file__).parent/'high3-repair'
base='4c1386f1efd689b21a1f80d6f506fc2323129d60'
for rel in ['src/trader/admin/audit/replay.py','src/trader/sys/service/app.py','src/trader/sys/service/admin_composition.py']:
    raw=subprocess.check_output(['git','show',base+':'+rel],cwd=root)
    for group in ['originals','files']:
        p=out/group/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)

rel='src/trader/admin/audit/replay.py'
p=out/'files'/rel;s=p.read_text(encoding='utf-8')
s=s.replace('    from pathlib import Path\n','    from pathlib import Path\n    from collections.abc import Callable\n')
anchor='    def _check(\n'
assert s.count(anchor)==1
method='''    def recover_existing(
        self,
        *,
        spare_files: int,
        validate_companions: Callable[[StateDirectory], None],
    ) -> tuple[ArchiveReceipt, ...]:
        """Whole existing inventory/replay checkpoint; no current creation or pruning.

        The callback can only abort and checks native companion files under this
        owner's existing journal flock. It supplies no permission or expected fact.
        Unknown or unreceipted artifacts remain preserved and refuse recovery.
        """
        if type(spare_files) is not int or spare_files < 0:
            raise ValueError("native spare count required")
        with self._mutex:
            self._root.check()
            self._root.file_check(".journal.lock", self._lock)
            fixed = {
                ".journal.lock", "archive", "control-notes.ejc",
                ".control-notes.head", ".control-notes.lock",
                *(f".spare-{i}.ejl" for i in range(spare_files)),
            }
            names = set(os.listdir(self._root.fd))
            if not fixed <= names:
                raise SinkFailureError("BOOT_EXISTING_INVENTORY_REQUIRED")
            journals = names - fixed
            for name in journals:
                _archive_name(name)
            archived = set(os.listdir(self.directory.fd))
            historical = {name for name in journals if name != self.current_boot_id + ".ejl"}
            for name in archived:
                if name.endswith(".merged.ejl"):
                    historical.add(_archive_name(name, suffix=".merged.ejl") + ".ejl")
                elif ".raw-" not in name and not (
                    name.startswith(".copy-") and name.endswith(".pending")
                ):
                    raise SinkFailureError("BOOT_ARCHIVE_INVENTORY_REFUSED")
            if not journals and not historical:
                raise SinkFailureError("BOOT_HISTORY_REQUIRED")
            for i in range(spare_files):
                name = f".spare-{i}.ejl"
                fd = self._root.file(name, os.O_RDONLY)
                try:
                    data = os.pread(fd, self.capacity + 1, 0)
                    self._root.file_check(name, fd)
                    if len(data) != self.capacity or any(data):
                        raise SinkFailureError("BOOT_SPARE_REFUSED")
                finally:
                    os.close(fd)
            validate_companions(self._root)
            # Validate every available source before any archive mutation. The
            # actual SQL verifier records lineage/fences; unknown keys stay held.
            for name in sorted(journals):
                fd = self._open(self._root, name, writing=False)
                if fd is None:
                    raise SinkFailureError("BOOT_HISTORY_CHANGED")
                try:
                    data = self._read(self._root, name, fd, readonly=False, links=(1, 2))
                    original, _marker = self._original(name, data)
                    if not ej_chain_verify(original).verified:
                        raise SinkFailureError("BOOT_CHAIN_REFUSED")
                    replay = self.replay.merge(name, original)
                    if not replay.verified or replay.unresolved_keys:
                        raise SinkFailureError("BOOT_REPLAY_REFUSED")
                finally:
                    os.close(fd)
            receipts_list = []
            for name in sorted(historical):
                self._root.file_check(".journal.lock", self._lock)
                receipts_list.append(self.finish(name))
            receipts = tuple(receipts_list)
            expected = {receipt.archive_name for receipt in receipts}
            expected.update(receipt.raw_artifact for receipt in receipts if receipt.raw_artifact)
            if set(os.listdir(self.directory.fd)) != expected:
                raise SinkFailureError("BOOT_UNRECEIPTED_ARTIFACT")
            validate_companions(self._root)
            self._root.file_check(".journal.lock", self._lock)
            return receipts

'''
s=s.replace(anchor,method+anchor);p.write_text(s,encoding='utf-8')

boot='''"""Explicit first install and verified per-boot preparation; never authority."""

from __future__ import annotations

import fcntl
import os
from contextlib import closing
from pathlib import Path

from trader.admin.audit.replay import JournalArchive
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.execution.ejournal import MIB, EmergencyJournal, StateDirectory, _read_file
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.control_fallback_codec import decode
from trader.sys.service.control_fallback_files import HEAD, LOCK, LOG, TEMP, _ANCHOR_MAX_BYTES
from trader.sys.service.kernel_boot import kernel_boot_id
from trader.sys.service.safety_runtime import SafetyRuntime, _limits
from trader_domain.exec_journal import SinkFailureError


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
        try:
            os.mkdir(directory.name, mode=0o700, dir_fd=parent.fd)
        except FileExistsError:
            pass  # Explicit commissioning still requires the native directory empty.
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
            store.core_writer is not owner or store.clock is not clock
            or owner.clock is not clock or _bound(settings, store) != limits
            or TEMP in os.listdir(native.fd)
        ):
            raise SinkFailureError("BOOT_OWNER_OR_COMPANION_CHANGED")
        lock = native.file(LOCK, os.O_RDWR)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            head = native.file(HEAD, os.O_RDONLY)
            try:
                log = native.file(LOG, os.O_RDONLY)
                try:
                    raw = _read_file(native, HEAD, head, _ANCHOR_MAX_BYTES)
                    data = _read_file(native, LOG, log, limits[0] * MIB)
                    info = os.fstat(log)
                    decode(raw, data, device=info.st_dev, inode=info.st_ino,
                           capacity=limits[0] * MIB, now=clock.now_utc_ns())
                finally:
                    os.close(log)
            finally:
                os.close(head)
        finally:
            os.close(lock)

    # Refuse missing lock/state before JournalArchive's legacy creating constructor.
    with closing(StateDirectory(directory, os.geteuid())) as native:
        fd = native.file(".journal.lock", os.O_RDONLY)
        os.close(fd)
        companions(native)
        identity = native.identity
    # Existing archive owner supplies SQL lineage, torn-tail forensic capture and
    # final MERGED witnesses. No retention deletion is activated by boot startup.
    retention_key = tuple(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.ejournal.retain_days")
    if len(retention_key) != 1:
        raise ValueError("SAFETY_RETENTION_REGISTRATION")
    retain_days = settings.get(retention_key[0])
    if type(retain_days) is not int or retain_days <= 0:
        raise ValueError("SAFETY_RETENTION_REFUSED")
    with closing(JournalArchive(
        directory, owner, owner_uid=os.geteuid(), prealloc_mb=limits[0],
        current_boot_id=boot, retain_days=retain_days,
        db_timeout_ms=limits[2],
    )) as archive:
        archive.recover_existing(spare_files=limits[1], validate_companions=companions)
    with closing(StateDirectory(directory, os.geteuid())) as native:
        if native.identity != identity:
            raise SinkFailureError("BOOT_DIRECTORY_CHANGED")
        companions(native)
    if kernel_boot_id() != boot:
        raise SinkFailureError("BOOT_ID_CHANGED")
    with closing(EmergencyJournal(
        directory, boot, clock, owner_uid=os.geteuid(),
        prealloc_mb=limits[0], spare_files=limits[1],
    )):
        pass
    if store.core_writer is not owner or store.clock is not clock or _bound(settings, store) != limits:
        raise SinkFailureError("BOOT_OWNER_CHANGED")
    if kernel_boot_id() != boot:
        raise SinkFailureError("BOOT_ID_CHANGED")
'''
p=out/'files/src/trader/sys/service/safety_boot.py';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(boot,encoding='utf-8')

p=out/'files/src/trader/sys/service/admin_composition.py';s=p.read_text(encoding='utf-8')
s=s.replace('from trader.sys.service.admin_wiring import StoreControlAudit\n','from trader.sys.service.admin_wiring import StoreControlAudit\nfrom trader.sys.service.safety_boot import prepare_existing\nfrom trader_domain.exec_journal import SinkFailureError\n')
s=s.replace('from collections.abc import Callable\n','import sqlite3\nfrom collections.abc import Callable\nfrom trader.store.errors import StoreError\nfrom trader.store.migrate import MigrationError\n')
old='''        safety = (
            None
            if self._settings is None
            else SafetyRuntime.open_existing(self._settings, self._store, EMERGENCY_DIRECTORY)
        )'''
new='''        safety = None
        if self._settings is not None:
            try:
                prepare_existing(self._settings, self._store, EMERGENCY_DIRECTORY)
                safety = SafetyRuntime.open_existing(self._settings, self._store, EMERGENCY_DIRECTORY)
            except (OSError, ValueError, SinkFailureError, sqlite3.Error, StoreError, MigrationError):
                # Public health/reads survive; no safety authority is composed.
                observed_health = health

                def held_health() -> CoreHealth:
                    return observed_health().model_copy(update={"preflight_state": "SAFETY_HELD"})

                health = held_health'''
assert old in s;s=s.replace(old,new);p.write_text(s,encoding='utf-8')

p=out/'files/src/trader/sys/service/app.py';s=p.read_text(encoding='utf-8')
s=s.replace('from contextlib import AsyncExitStack, suppress','from contextlib import AsyncExitStack, closing, suppress')
anchor='    if EMERGENCY_FLAG in tuple(arguments):\n'
new='''    if "--provision-safety" in tuple(arguments):
        from trader.sys.service.safety_boot import provision  # noqa: PLC0415

        log = JsonLog(sys.stdout)
        try:
            words = tuple(arguments)
            if len(words) != 3 or words[0] != "--provision-safety" or words[1] != "--bootstrap":
                return EXIT_CONFIG
            settings = _load_configuration(parse_arguments(words[1:]))
            budget = _journal_timeout_ms(settings)
            with closing(ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=budget)) as store:
                store.open_writer(
                    core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
                )
                provision(settings, store, settings.bootstrap.data_path() / "emergency")
            return EXIT_OK
        except (ConfigError, OSError, ValueError, RuntimeError):
            log.emit("service", state="SAFETY_PROVISION_REFUSED")
            return EXIT_TEMPORARY
'''
assert anchor in s;s=s.replace(anchor,new+anchor);p.write_text(s,encoding='utf-8')
print(out)
