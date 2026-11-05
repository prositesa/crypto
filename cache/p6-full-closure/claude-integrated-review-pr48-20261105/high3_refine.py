from pathlib import Path
root=Path(__file__).parent/'high3-repair/files'
p=root/'src/trader/admin/audit/replay.py';s=p.read_text(encoding='utf-8')
a=s.index('    def recover_existing(');z=s.index('    def _check(',a)
new='''    def _boot_inventory(self, spare_files: int) -> tuple[set[str], set[str]]:
        if type(spare_files) is not int or spare_files < 0:
            raise ValueError("native spare count required")
        self._root.check()
        self._root.file_check(".journal.lock", self._lock)
        fixed = {
            ".journal.lock", "archive", "control-notes.ejc", ".control-notes.head",
            ".control-notes.lock", *(f".spare-{i}.ejl" for i in range(spare_files)),
        }
        names = set(os.listdir(self._root.fd))  # noqa: PTH208 -- Pinned native FD.
        if not fixed <= names:
            raise SinkFailureError("BOOT_EXISTING_INVENTORY_REQUIRED")
        journals = names - fixed
        for name in journals:
            _archive_name(name)
        historical = {name for name in journals if name != self.current_boot_id + ".ejl"}
        for name in os.listdir(self.directory.fd):  # noqa: PTH208 -- Pinned native FD.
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
        return journals, historical

    def _verify_boot_sources(self, journals: set[str]) -> None:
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

    def recover_existing(
        self, *, spare_files: int, validate_companions: Callable[[StateDirectory], None],
    ) -> tuple[ArchiveReceipt, ...]:
        """Whole existing inventory/replay checkpoint; no current creation or pruning.

        The mandatory callback only aborts on actual companion custody/codec failure;
        it supplies no permission. Unknown artifacts stay preserved and refuse.
        """
        with self._mutex:
            journals, historical = self._boot_inventory(spare_files)
            validate_companions(self._root)
            self._verify_boot_sources(journals)
            receipts = []
            for name in sorted(historical):
                self._root.file_check(".journal.lock", self._lock)
                receipts.append(self.finish(name))
            expected = {receipt.archive_name for receipt in receipts}
            expected.update(receipt.raw_artifact for receipt in receipts if receipt.raw_artifact)
            if set(os.listdir(self.directory.fd)) != expected:  # noqa: PTH208 -- Held native FD.
                raise SinkFailureError("BOOT_UNRECEIPTED_ARTIFACT")
            validate_companions(self._root)
            self._root.file_check(".journal.lock", self._lock)
            return tuple(receipts)

'''
p.write_text(s[:a]+new+s[z:],encoding='utf-8')

p=root/'src/trader/sys/service/safety_boot.py';s=p.read_text(encoding='utf-8')
s=s.replace('from contextlib import closing','from contextlib import closing, suppress').replace('from pathlib import Path\n','from typing import TYPE_CHECKING\n').replace('from trader.config.settings import Settings\n','')
start=s.index('    def companions(native: StateDirectory) -> None:');end=s.index('    # Refuse missing lock/state',start)
s=s[:start]+'''    def companions(native: StateDirectory) -> None:
        if (
            store.core_writer is not owner or store.clock is not clock
            or owner.clock is not clock or _bound(settings, store) != limits
        ):
            raise SinkFailureError("BOOT_OWNER_CHANGED")
        _read_companions(native, limits[0] * MIB, clock)

'''+s[end:]
start=s.index('        try:\n            os.mkdir(');end=s.index('        os.fsync(parent.fd)',start)
s=s[:start]+'''        with suppress(FileExistsError):
            # Explicit commissioning still requires an observed empty directory.
            os.mkdir(directory.name, mode=0o700, dir_fd=parent.fd)
'''+s[end:]
anchor='\n\ndef _bound('
helper='''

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
                decode(raw, data, device=info.st_dev, inode=info.st_ino,
                       capacity=capacity, now=clock.now_utc_ns())
                native.file_check(LOCK, lock)
            finally:
                os.close(log)
        finally:
            os.close(head)
    finally:
        os.close(lock)
'''
s=s.replace(anchor,helper+anchor);p.write_text(s,encoding='utf-8')

p=root/'src/trader/sys/service/app.py';s=p.read_text(encoding='utf-8')
a=s.index('    if "--provision-safety" in tuple(arguments):');z=s.index('    if EMERGENCY_FLAG',a)
helper='''def _provision_entry(arguments: Sequence[str]) -> int:
    """Called only after guarded entry; no key descriptor or network is accepted."""
    from trader.sys.service.safety_boot import provision  # noqa: PLC0415

    words = tuple(arguments)
    if words[:2] != ("--provision-safety", "--bootstrap") or len(words) != _PROVISION_WORDS:
        return EXIT_CONFIG
    log = JsonLog(sys.stdout)
    try:
        settings = _load_configuration(parse_arguments(words[1:]))
        budget = _journal_timeout_ms(settings)
        with closing(ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=budget)) as store:
            store.open_writer(
                core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
            )
            provision(settings, store, settings.bootstrap.data_path() / "emergency")
    except (ConfigError, OSError, ValueError, RuntimeError):
        log.emit("service", state="SAFETY_PROVISION_REFUSED")
        return EXIT_TEMPORARY
    else:
        return EXIT_OK


'''
s=s[:a]+'''    if "--provision-safety" in tuple(arguments):
        return _provision_entry(arguments)
'''+s[z:]
s=s.replace('def main(arguments: Sequence[str]) -> int:',helper+'def main(arguments: Sequence[str]) -> int:')
s=s.replace('HEARTBEAT_NAME: Final', '_PROVISION_WORDS: Final = 3\nHEARTBEAT_NAME: Final')
p.write_text(s,encoding='utf-8')

p=root/'tests/unit/service/test_safety_boot.py';s=p.read_text(encoding='utf-8').replace('assert PRIOR != kernel_boot_id()','assert kernel_boot_id() != PRIOR').replace('assert type(prealloc) is int and type(spares) is int','assert type(prealloc) is int\n    assert type(spares) is int').replace('assert len(raw) == 1 and raw[0].read_bytes() == original','assert len(raw) == 1\n            assert raw[0].read_bytes() == original');p.write_text(s,encoding='utf-8')
